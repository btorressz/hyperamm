"""Linux local storage. The provisioned directory inode is the writer lease."""
import fcntl
import os
from pathlib import Path
import re
import stat
import sqlite3
from uuid import uuid4

from app.local_directory import pinned_directory

MAX_BODY = 32 * 1024**2
MAX_BYTES = 256 * 1024**2
MAX_JOBS = 256
DB = "research.sqlite"
SYSTEM = {DB, DB + "-shm", DB + "-wal", "head"}
BODY = re.compile(r"[0-9a-f]{64}\.json")
STAGE = re.compile(r"\.stage-[0-9a-f]{32}")


def require(condition):
    if not condition:
        raise ValueError("unsafe or inconsistent research evidence")


def _local_mount(fd):
    # Resolve the actual mount, including nested/bind mounts, without trusting
    # a string prefix or the filesystem of the parent directory.
    info = Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
    mount = next(x.split()[1] for x in info if x.startswith("mnt_id:"))
    with open("/proc/self/mountinfo") as mounts:
        line = next(x for x in mounts if x.startswith(mount + " "))
    require(line.split(" - ")[1].split()[0] in {"ext4", "xfs", "btrfs", "overlay"})


def acquire(root, *, exclusive=True):
    path = Path(root)
    require(path.is_absolute() and ".." not in path.parts and path != Path("/"))
    with pinned_directory(path) as fd:
        for parent in path.parents:
            info = parent.lstat()
            require(stat.S_ISDIR(info.st_mode) and (info.st_uid in (0, os.geteuid()) or
                    (parent == Path("/") and os.statvfs(parent).f_flag & os.ST_RDONLY))
                    and not info.st_mode & 0o022)
        require(not any(part.lower().startswith(("dropbox", "onedrive", "google drive", "icloud drive"))
                        for part in path.parts))
        _local_mount(fd)
        fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        check_root(fd, path)
        return os.dup(fd)


def check_root(fd, path):
    info = os.fstat(fd)
    require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700
            and os.path.samestat(info, os.stat(path, follow_symlinks=False)))


def checked(info):
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1
            and info.st_size <= MAX_BODY)
    return info


def inspect(fd, name):
    return checked(os.stat(name, dir_fd=fd, follow_symlinks=False))


def inventory(fd):
    entries = {}
    total = 0
    with os.scandir(fd) as scan:
        for entry in scan:
            name = entry.name
            require(len(entries) < MAX_JOBS + 20)
            require(name in SYSTEM or BODY.fullmatch(name) or STAGE.fullmatch(name))
            info = entry.stat(follow_symlinks=False)
            # A kill between link and unlink can leave both names. Never
            # accept an extra link on an indexed body or SQLite file.
            if name not in SYSTEM and info.st_nlink == 2:
                require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                        and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= MAX_BODY)
            else:
                checked(info)
            entries[name] = info
            if name not in SYSTEM:
                total += info.st_size
    require(total <= MAX_BYTES)
    return entries, total


def read(fd, name, limit=MAX_BODY):
    file = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(file, "rb") as stream:
        before = checked(os.fstat(file))
        require(before.st_size <= limit)
        raw = stream.read(limit + 1)
        after = inspect(fd, name)
        require(os.path.samestat(before, after) and before.st_ctime_ns == after.st_ctime_ns
                and len(raw) == before.st_size)
        return raw


def publish(fd, name, raw):
    """Only the small rollback witness is mutable. Never replace receipt bytes."""
    require(len(raw) <= MAX_BODY and (name == "head" or BODY.fullmatch(name)))
    stage = ".stage-" + uuid4().hex
    file = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    with os.fdopen(file, "wb") as stream:
        checked(os.fstat(file))
        stream.write(raw)
        stream.flush()
        os.fsync(file)
    if name == "head":
        os.replace(stage, name, src_dir_fd=fd, dst_dir_fd=fd)
    else:
        os.link(stage, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        os.unlink(stage, dir_fd=fd)
    os.fsync(fd)
    require(read(fd, name, len(raw)) == raw)


def check_database(fd, entries, *, database=DB):
    """Check physical format before allowing SQLite to recover or checkpoint."""
    require(database in entries and "head" in entries and entries[database].st_size >= 512)
    with os.fdopen(os.open(database, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd), "rb") as stream:
        header = stream.read(100)
    require(header[:16] == b"SQLite format 3\0" and header[18:20] == b"\x02\x02")
    page = int.from_bytes(header[16:18])
    require(page == 4096 and entries[database].st_size % page == 0)
    wal = database + "-wal"
    if wal in entries and entries[wal].st_size:
        raw = read(fd, wal)
        require(len(raw) >= 32 and (len(raw) - 32) % (page + 24) == 0
                and int.from_bytes(raw[:4]) in (0x377F0682, 0x377F0683)
                and int.from_bytes(raw[4:8]) == 3007000 and int.from_bytes(raw[8:12]) == page)


class IncompatibleSchema(ValueError):
    pass


class CheckpointRequired(ValueError):
    pass


def schema_version(db, app_id, version):
    if (db.execute("PRAGMA application_id").fetchone() != (app_id,)
            or db.execute("PRAGMA user_version").fetchone() != (version,)):
        raise IncompatibleSchema("unsupported SQLite application ID or revision")


def checkpointed_connection(fd, entries, database):
    # An immutable SQLite reader never reads WAL. Prove the WAL is empty or
    # absent first, and independently require the exact head in each owner.
    check_database(fd, entries, database=database)
    wal = entries.get(database + "-wal")
    if wal is not None and wal.st_size:
        raise CheckpointRequired("owner must verify and checkpoint the WAL offline")
    return sqlite3.connect(f"file:/proc/self/fd/{fd}/{database}?mode=ro&immutable=1",
                           uri=True, timeout=0.25, check_same_thread=False)
