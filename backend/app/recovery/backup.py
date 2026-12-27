"""Offline, owner-only capture and immutable verification of existing stores."""
from contextlib import ExitStack, contextmanager
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from time import monotonic
from uuid import uuid4

from app.local_directory import pinned_directory
from app.research_replay import recovery as vault_recovery

from . import files, journal, venue_journal
from .backup_contract import (
    APPLICATION_VERSION, MAX_BYTES, MAX_FILES, MAX_MANIFEST,
    BackupFile, BackupSeal, Phase19BackupManifest, StoreSnapshot, canonical,
)

DOMAINS = ("research", "venue", "historical")  # Global store lock order.
MANIFEST = "backup.json"
GENERATION = re.compile(r"(backup|restore|rehearsal)-([0-9a-f]{32})")
STAGE = re.compile(r"\.stage-(backup|restore|rehearsal)-[0-9a-f]{32}")
MAX_GENERATIONS = 256
CHUNK = 1024**2
WORK_SECONDS = 180
RESERVE_BYTES = 16 * CHUNK
SCHEMAS = {"research": "research-sqlite-v1", "venue": "venue-sqlite-v1",
           "historical": "phase16-replay-v1+phase193-integrity-v1"}


class RecoveryError(ValueError):
    """Fixed operator-facing reason code."""


def require(condition, code="EVIDENCE_INCONSISTENT"):
    if not condition:
        raise RecoveryError(code)


def configured(settings):
    return {key: Path(value) for key, value in (
        ("research", settings.research_store_root),
        ("venue", settings.venue_intent_store_root),
        ("historical", settings.historical_replay_root),
    ) if value is not None}


def require_active_path(path):
    require(not any(GENERATION.fullmatch(part) or STAGE.fullmatch(part) for part in Path(path).parts),
            "GENERATION_READ_ONLY")


def error_code(exc):
    if isinstance(exc, RecoveryError):
        return str(exc)
    if isinstance(exc, (files.IncompatibleSchema, vault_recovery.ManifestVersionError)):
        return "SCHEMA_INCOMPATIBLE"
    if isinstance(exc, files.CheckpointRequired):
        return "WAL_CHECKPOINT_REQUIRED"
    if isinstance(exc, BlockingIOError):
        return "OWNER_BUSY"
    if isinstance(exc, FileNotFoundError):
        return "EVIDENCE_MISSING"
    if isinstance(exc, OSError):
        return "FILESYSTEM_UNAVAILABLE"
    return "EVIDENCE_INCONSISTENT"


def now():
    return datetime.now(timezone.utc)


def budget(deadline):
    require(monotonic() < deadline, "SCAN_BUDGET_EXCEEDED")


def _inode(info):
    return info.st_dev, info.st_ino


def overlapping_paths(paths, *, tolerate_unavailable=False):
    """Compare configured names and any available directory identities."""
    roots = []
    overlaps = set()
    for path in paths:
        identity = None
        ancestry = set()
        try:
            with pinned_directory(path) as fd:
                identity = _inode(os.fstat(fd))
            ancestry = {_inode(parent.stat(follow_symlinks=False)) for parent in path.parents}
        except FileNotFoundError:
            pass  # A restore may be the only copy left after an original volume is lost.
        except (OSError, ValueError):
            if not tolerate_unavailable:
                raise
        for previous, previous_identity, previous_ancestry in roots:
            if (path == previous or previous in path.parents or path in previous.parents
                    or (identity is not None and identity == previous_identity)
                    or identity in previous_ancestry or previous_identity in ancestry):
                overlaps.update((path, previous))
        roots.append((path, identity, ancestry))
    return overlaps


def disjoint(paths):
    """Reject nesting through either normal paths or aliased directory inodes."""
    require(not overlapping_paths(paths), "ROOTS_OVERLAP")


def _entries(fd, cap):
    names = set()
    with os.scandir(fd) as entries:
        for entry in entries:
            require(len(names) < cap, "INVENTORY_LIMIT")
            names.add(entry.name)
    return names


@contextmanager
def lease(path, *, exclusive=True):
    fd = files.acquire(path, exclusive=exclusive)
    try:
        yield fd
        files.check_root(fd, path)
    finally:
        os.close(fd)


def _binding(settings):
    require(settings.venue_intent_journal_id and settings.venue_intent_account_fingerprint,
            "VENUE_BINDING_REQUIRED")
    return settings.venue_intent_account_fingerprint, settings.venue_intent_journal_id


def _store_names(domain, fd, deadline):
    entries = _entries(fd, MAX_FILES)
    if domain in ("research", "venue"):
        database = journal.DB if domain == "research" else venue_journal.DB
        captured = entries - {database + "-wal", database + "-shm"}
        require({database, "head"} <= captured, "EVIDENCE_MISSING")
        require(all(name in {database, "head"} or domain == "research" and files.BODY.fullmatch(name)
                    for name in captured), "UNEXPECTED_STORE_ENTRY")
        for name in entries:
            budget(deadline)
            files.inspect(fd, name)
        if database + "-wal" in entries:
            if domain == "venue":
                files.check_database(fd, {name: files.inspect(fd, name) for name in entries}, database=database)
                venue_journal._verify_wal(fd)
            require(files.inspect(fd, database + "-wal").st_size == 0, "WAL_CHECKPOINT_REQUIRED")
        return captured
    groups, stages = vault_recovery.inventory(fd)
    require(not stages, "UNEXPECTED_STORE_ENTRY")
    require(groups["required"] == groups["manifest"] <= groups["json"], "HISTORICAL_BUNDLE_INCOMPLETE")
    return entries


def _stat_file(fd, name):
    return files.inspect(fd, name)


def _stream(fd, name, deadline, output=None, *, reserved_size=None):
    budget(deadline)
    source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(source, "rb") as stream:
        before = files.checked(os.fstat(source))
        if reserved_size is not None:
            require(before.st_size == reserved_size, "FILE_SIZE_MISMATCH")
        digest = sha256()
        remaining = before.st_size
        while remaining:
            budget(deadline)
            part = stream.read(min(remaining, CHUNK))
            require(part, "FILE_TRUNCATED")
            digest.update(part)
            if output is not None:
                output.write(part)
            remaining -= len(part)
        after = _stat_file(fd, name)
        require(_inode(before) == _inode(after) and before.st_ctime_ns == after.st_ctime_ns
                and before.st_size == after.st_size and not stream.read(1), "FILE_CHANGED")
    return BackupFile(name=name, size=before.st_size, sha256=digest.hexdigest())


def open_store(domain, path, fd, settings, *, deadline=None):
    check_time = None if deadline is None else lambda: budget(deadline)
    if domain == "research":
        return journal.ResearchJournal(path).open_snapshot(fd, check_time=check_time)
    account, identity = _binding(settings)
    return venue_journal.VenueIntentJournal(path, account, journal_id=identity).open_snapshot(fd, check_time=check_time)


def _describe(domain, path, fd, inventory, settings, deadline):
    if domain == "historical":
        groups, _ = vault_recovery.inventory(fd)
        counts = vault_recovery.validated_counts(path, fd, groups, lambda: budget(deadline))
        identity = sha256(b"".join(canonical(item) for item in inventory)).hexdigest()
        fields = dict(identity=identity, count=counts["datasets"])
    else:
        owner = open_store(domain, path, fd, settings, deadline=deadline)
        try:
            if domain == "research":
                fields = dict(identity=owner.chain[-1], count=len(owner.jobs), sequence=len(owner.chain) - 1)
            else:
                binding = sha256(f"HYPERLIQUID:TESTNET:{owner.account}".encode()).hexdigest()
                fields = dict(identity=owner._head, count=len(owner.snapshot()), sequence=owner._sequence,
                              venue_journal_id=owner.manifest.journal_id, venue_binding_digest=binding)
        finally:
            owner.close()
        budget(deadline)
    return StoreSnapshot(domain=domain, schema_version=SCHEMAS[domain], files=inventory, **fields)


def _inventory(sources, deadline):
    sizes = {}
    for domain, (_, fd) in sources.items():
        sizes[domain] = {name: _stat_file(fd, name).st_size for name in _store_names(domain, fd, deadline)}
        if domain == "historical":
            require(all(size <= vault_recovery.MAX_DATASET_BYTES for size in sizes[domain].values()), "INVENTORY_LIMIT")
    require(sum(map(len, sizes.values())) <= MAX_FILES, "INVENTORY_LIMIT")
    require(sum(sum(entries.values()) for entries in sizes.values()) <= MAX_BYTES, "BYTE_LIMIT")
    return sizes


def _snapshot(sources, sizes, settings, deadline, *, expected=None):
    snapshots = []
    for domain, (path, fd) in sorted(sources.items()):
        inventory = tuple(_stream(fd, name, deadline, reserved_size=sizes[domain][name])
                          for name in sorted(sizes[domain]))
        if expected is not None:
            require(inventory == expected[domain], "BACKUP_FILE_HASH_MISMATCH")
        snapshots.append(_describe(domain, path, fd, inventory, settings, deadline))
    return tuple(snapshots)


def _write(fd, name):
    return os.fdopen(os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=fd), "wb")


def _sync(output):
    output.flush()
    files.checked(os.fstat(output.fileno()))
    os.fsync(output.fileno())


def _copy(sources, destinations, snapshots, deadline):
    for store in snapshots:
        source = sources[store.domain][1]
        destination = destinations[store.domain][1]
        for item in store.files:
            with _write(destination, item.name) as output:
                actual = _stream(source, item.name, deadline, output, reserved_size=item.size)
                require(actual == item, "SOURCE_CHANGED")
                _sync(output)
        os.fsync(destination)


def _load_seal(path, fd):
    raw = files.read(fd, MANIFEST, MAX_MANIFEST)
    try:
        header = json.loads(raw)["manifest"]
        require(header["contract_version"] == "phase194-backup-v1", "BACKUP_VERSION_INCOMPATIBLE")
        require(header["application_version"] == APPLICATION_VERSION, "APPLICATION_VERSION_INCOMPATIBLE")
        seal = BackupSeal.model_validate_json(raw)
    except (KeyError, TypeError) as exc:
        raise RecoveryError("BACKUP_MANIFEST_INVALID") from exc
    match = GENERATION.fullmatch(path.name)
    require(match and match[2] == seal.manifest.backup_id and canonical(seal) == raw
            and seal.manifest.verified_at <= now(), "BACKUP_MANIFEST_INVALID")
    return seal


def _sources(stack, root, fd, domains, *, sealed):
    names = set(domains)
    require(_entries(fd, len(DOMAINS) + 1) == names | ({MANIFEST} if sealed else set()),
            "UNEXPECTED_GENERATION_ENTRY")
    sources = {}
    for domain in DOMAINS:
        if domain in names:
            path = root / domain
            child = stack.enter_context(lease(path, exclusive=False))
            sources[domain] = path, child
    disjoint(path for path, _ in sources.values())
    return sources


def _verify(sources, manifest, settings, deadline):
    sizes = _inventory(sources, deadline)
    expected = {store.domain: {item.name: item.size for item in store.files} for store in manifest.stores}
    require(sizes == expected, "BACKUP_INVENTORY_MISMATCH")
    for _, fd in sources.values():
        # Generations are immutable. Even zero-length SQLite auxiliaries are
        # unexpected here, though a checkpointed original may retain them.
        if any(name.endswith(("-wal", "-shm")) for name in _entries(fd, MAX_FILES)):
            raise RecoveryError("UNEXPECTED_GENERATION_ENTRY")
    inventory = {store.domain: store.files for store in manifest.stores}
    actual = _snapshot(sources, sizes, settings, deadline, expected=inventory)
    require(actual == manifest.stores, "BACKUP_IDENTITY_MISMATCH")


@contextmanager
def verified_generation(root, settings, *, kind=None, deadline=None):
    root = Path(root)
    deadline = deadline if deadline is not None else monotonic() + WORK_SECONDS
    with ExitStack() as stack:
        fd = stack.enter_context(lease(root, exclusive=False))
        seal = _load_seal(root, fd)
        require(kind is None or root.name.startswith(kind + "-"), "GENERATION_KIND_MISMATCH")
        sources = _sources(stack, root, fd, (store.domain for store in seal.manifest.stores), sealed=True)
        _verify(sources, seal.manifest, settings, deadline)
        require(_load_seal(root, fd) == seal, "BACKUP_MANIFEST_CHANGED")
        yield seal, sources


def _rename_no_replace(parent_fd, stage, final):
    # Linux RENAME_NOREPLACE makes collision checking part of the rename.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(parent_fd, os.fsencode(stage), parent_fd, os.fsencode(final), 1):
        raise OSError(ctypes.get_errno(), "generation publication failed")


def _publish(parent_fd, stage, final):
    _rename_no_replace(parent_fd, stage, final)
    try:
        os.fsync(parent_fd)
    except OSError:
        # Keep the failed generation hidden whenever the filesystem still
        # permits renaming. Previously published generations remain untouched.
        _rename_no_replace(parent_fd, final, stage)
        raise


def _stage(parent, parent_fd, kind, manifest, sources, settings, deadline):
    names = _entries(parent_fd, MAX_GENERATIONS)
    require(len(names) < MAX_GENERATIONS and all(GENERATION.fullmatch(n) or STAGE.fullmatch(n) for n in names),
            "DESTINATION_INVENTORY_INVALID")
    usage = os.fstatvfs(parent_fd)
    require(usage.f_bavail * usage.f_frsize >= manifest.total_bytes + RESERVE_BYTES
            and (not usage.f_files or usage.f_favail > manifest.file_count + len(manifest.stores) + 2),
            "DESTINATION_CAPACITY")
    final = kind + "-" + manifest.backup_id
    require(final not in names, "GENERATION_ALREADY_EXISTS")
    stage = ".stage-" + kind + "-" + uuid4().hex
    os.mkdir(stage, 0o700, dir_fd=parent_fd)
    os.fsync(parent_fd)
    with lease(parent / stage) as stage_fd, ExitStack() as stack:
        for store in manifest.stores:
            os.mkdir(store.domain, 0o700, dir_fd=stage_fd)
        destinations = _sources(stack, parent / stage, stage_fd,
                                (store.domain for store in manifest.stores), sealed=False)
        _copy(sources, destinations, manifest.stores, deadline)
        _verify(destinations, manifest, settings, deadline)
        if kind == "backup":
            manifest = Phase19BackupManifest.model_validate(manifest.model_dump() | {"verified_at": now()})
        seal = BackupSeal.for_manifest(manifest)
        with _write(stage_fd, MANIFEST) as output:
            output.write(canonical(seal))
            _sync(output)
        require(files.read(stage_fd, MANIFEST, MAX_MANIFEST) == canonical(seal), "BACKUP_MANIFEST_CHANGED")
        os.fsync(stage_fd)
        # Keep the source and staged store leases through sealing. Close the
        # stage root lease before renaming because it verifies its path on exit.
    files.check_root(parent_fd, parent)
    _publish(parent_fd, stage, final)
    with verified_generation(parent / final, settings, kind=kind, deadline=deadline) as (published, _):
        require(published == seal, "BACKUP_MANIFEST_CHANGED")
    return seal


def create_backup(settings):
    require(settings.recovery_restore_root is None, "RECOVERED_MODE_READ_ONLY")
    require(settings.recovery_backup_root, "BACKUP_ROOT_UNCONFIGURED")
    roots = configured(settings)
    require(roots, "NO_CONFIGURED_STORES")
    for root in roots.values():
        require_active_path(root)
    parent = Path(settings.recovery_backup_root)
    created_at = now()
    deadline = monotonic() + WORK_SECONDS
    with lease(parent) as parent_fd, ExitStack() as stack:
        disjoint((parent, *roots.values()))
        sources = {domain: (roots[domain], stack.enter_context(lease(roots[domain])))
                   for domain in DOMAINS if domain in roots}
        sizes = _inventory(sources, deadline)
        stores = _snapshot(sources, sizes, settings, deadline)
        manifest = Phase19BackupManifest(
            backup_id=uuid4().hex, application_version=APPLICATION_VERSION,
            created_at=created_at, verified_at=now(), stores=stores,
            file_count=sum(len(store.files) for store in stores),
            total_bytes=sum(item.size for store in stores for item in store.files))
        result = _stage(parent, parent_fd, "backup", manifest, sources, settings, deadline)
        return result


def stage_restore(source, destination, settings, *, kind="restore"):
    source, parent = Path(source), Path(destination)
    require(kind in ("restore", "rehearsal"), "GENERATION_KIND_MISMATCH")
    deadline = monotonic() + WORK_SECONDS
    with lease(parent) as parent_fd:
        require(not _entries(parent_fd, MAX_GENERATIONS), "RESTORE_DESTINATION_NOT_EMPTY")
        paths = [source, parent, *configured(settings).values()]
        if settings.recovery_backup_root:
            backup_parent = Path(settings.recovery_backup_root)
            require(backup_parent not in (parent, source), "ROOTS_OVERLAP")
            disjoint((parent, backup_parent))
        if settings.recovery_restore_root:
            paths.append(Path(settings.recovery_restore_root))
        disjoint(paths)
        with verified_generation(source, settings, kind="backup", deadline=deadline) as (seal, sources):
            return _stage(parent, parent_fd, kind, seal.manifest, sources, settings, deadline)


def rollback_evidence(settings, seal):
    """Compare local venue evidence without adopting either journal."""
    retained = next((store for store in seal.manifest.stores if store.domain == "venue"), None)
    root = configured(settings).get("venue")
    if retained is None or root is None:
        return dict(venue_state="BLOCKED", reason="NO_COMPARABLE_VENUE_EVIDENCE")
    try:
        with lease(root, exclusive=False) as fd:
            owner = open_store("venue", root, fd, settings, deadline=monotonic() + WORK_SECONDS)
            try:
                same = (owner.manifest.journal_id == retained.venue_journal_id
                        and owner._sequence == retained.sequence and owner._head == retained.identity)
                return dict(venue_state="BLOCKED",
                            reason="SAME_RETAINED_HEAD" if same else "CURRENT_VENUE_HEAD_DIFFERS",
                            backup_venue_sequence=retained.sequence, current_venue_sequence=owner._sequence)
            finally:
                owner.close()
    except Exception:
        return dict(venue_state="BLOCKED", reason="CURRENT_VENUE_HEAD_UNVERIFIED")
