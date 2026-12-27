"""One local SQLite writer. The bounded projection is rebuilt from events."""
from contextlib import ExitStack
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3
from threading import RLock

from . import files, receipts
from .contracts import ResearchJobTransition, ResearchReceiptPointer, validate_research_history
from .files import DB, MAX_JOBS, require

APP_ID = 0x48524A31
VERSION = 1
SCHEMA = """CREATE TABLE events (
    seq INTEGER PRIMARY KEY, job TEXT NOT NULL, revision INTEGER NOT NULL,
    fact TEXT NOT NULL CHECK(length(fact) <= 4096), digest TEXT NOT NULL,
    UNIQUE(job, revision)) STRICT"""
ID = re.compile("[0-9a-f]{32}")


def now():
    return datetime.now(timezone.utc)


def chained(previous, fact):
    return sha256((previous + fact).encode()).hexdigest()


class ResearchJournal:
    def __init__(self, root):
        self.path = Path(root)
        self.lock = RLock()
        self.resources = ExitStack()
        self.jobs = {}
        self.chain = ["0" * 64]
        self.orphans = 0
        self.ready = False
        self.read_only = False

    def __enter__(self):
        return self.open()

    def open(self):
        try:
            self.pid = os.getpid()
            self.fd = files.acquire(self.path)
            self.resources.callback(os.close, self.fd)
            entries, _ = files.inventory(self.fd)
            fresh = not entries
            if fresh:
                os.close(os.open(DB, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=self.fd))
            else:
                files.check_database(self.fd, entries)
            self.inode = files.inspect(self.fd, DB)
            db = self.db = sqlite3.connect((self.path / DB).as_uri() + "?mode=rw", uri=True,
                                           timeout=0.25, check_same_thread=False)
            self.resources.callback(db.close)
            # Opening an incompatible store must not checkpoint its WAL on close.
            if hasattr(sqlite3, "SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE"):
                db.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, True)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA synchronous=FULL")
            if fresh:
                db.execute("PRAGMA page_size=4096")
                require(db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",))
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute(f"PRAGMA application_id={APP_ID}")
                    db.execute(f"PRAGMA user_version={VERSION}")
                    db.execute(SCHEMA)
                files.publish(self.fd, "head", self.chain[0].encode())
            files.schema_version(db, APP_ID, VERSION)
            require(db.execute("PRAGMA journal_mode").fetchone() == ("wal",))
            require(db.execute("PRAGMA synchronous").fetchone() == (2,))
            self._validate_schema()
            db.execute("PRAGMA wal_autocheckpoint=0")
            db.execute("PRAGMA max_page_count=4096")
            self.version = db.execute("PRAGMA data_version").fetchone()
            self._load()
            self._checkpoint()
            if hasattr(sqlite3, "SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE"):
                db.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, False)
            self._recover(entries)
            self.ready = True
            return self
        except BaseException:
            self.resources.close()
            raise

    def open_snapshot(self, fd, *, check_time=None):
        """Verify a checkpointed copy under the caller's directory lease."""
        self.read_only = True
        try:
            self.pid = os.getpid()
            self.fd = os.dup(fd)
            self.resources.callback(os.close, self.fd)
            entries, _ = files.inventory(self.fd)
            self.inode = files.inspect(self.fd, DB)
            self.db = files.checkpointed_connection(self.fd, entries, DB)
            self.resources.callback(self.db.close)
            self.db.execute("PRAGMA trusted_schema=OFF")
            files.schema_version(self.db, APP_ID, VERSION)
            self._validate_schema()
            self.version = self.db.execute("PRAGMA data_version").fetchone()
            self._load(check_time=check_time)
            indexed = set()
            for history in self.jobs.values():
                for event in history:
                    if event.receipt:
                        if check_time is not None:
                            check_time()
                        self._read_receipt(event)
                        indexed.add(event.receipt.canonical_body_sha256 + ".json")
            # Only indexed, domain-verified bodies may enter a backup.
            require(entries.keys() - files.SYSTEM == indexed)
            self.ready = True
            return self
        except BaseException:
            self.resources.close()
            raise

    def _validate_schema(self):
        require(self.db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL").fetchall() == [(SCHEMA,)])
        require(self.db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])

    def _checkpoint(self):
        require(self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone() == (0, 0, 0))

    def recovery_counts(self):
        with self.lock:
            require(self.ready)
            self._check()
            states = []
            for history in self.jobs.values():
                event = history[-1]
                states.append(event.state)
                if event.receipt:
                    self._read_receipt(event, summary=True)
            return dict(jobs=len(states), pending=states.count("PREPARED") + states.count("RUNNING"),
                        interrupted=states.count("INTERRUPTED") + states.count("REPLAYABLE"),
                        unverifiable=states.count("UNVERIFIABLE"), unindexed=self.orphans)

    def __exit__(self, *exc):
        self.close()

    def close(self):
        with self.lock:
            try:
                if self.ready:
                    self._check()
                    if not self.read_only:
                        self._checkpoint()
            finally:
                self.ready = False
                self.resources.close()

    def _check(self):
        require(self.pid == os.getpid() and self.db.execute("PRAGMA data_version").fetchone() == self.version)
        files.check_root(self.fd, self.path)
        require(os.path.samestat(self.inode, files.inspect(self.fd, DB)))
        if self.ready:
            require(files.read(self.fd, "head", 64) == self.chain[-1].encode())
        if not self.read_only:
            for name in (DB + "-wal", DB + "-shm"):
                files.inspect(self.fd, name)

    def _load(self, *, check_time=None):
        self._check()
        rows = self.db.execute("SELECT seq,job,revision,fact,digest FROM events ORDER BY seq LIMIT ?",
                               (MAX_JOBS * 5 + 1,))
        for seq, job, revision, fact, digest in rows:
            if check_time is not None:
                check_time()
            require(seq == len(self.chain) and chained(self.chain[-1], fact) == digest)
            event = ResearchJobTransition.model_validate_json(fact)
            require(ID.fullmatch(job) and (event.job_id, event.revision) == (job, revision)
                    and event.model_dump_json() == fact and event.recorded_at <= now())
            history = self.jobs.setdefault(job, [])
            validate_research_history([*history, event])
            if event.receipt:
                require(event.receipt.accepted_at >= history[-1].recorded_at)
            history.append(event)
            self.chain.append(digest)
        # A kill can leave the synced witness one commit behind. Never accept
        # rollback past a witnessed commit, even if SQLite discarded a lost WAL.
        head = files.read(self.fd, "head", 64).decode()
        candidates = self.chain[-1:] if self.read_only else self.chain[-2:]
        require(len(self.jobs) <= MAX_JOBS and head in candidates)
        if head != self.chain[-1]:
            files.publish(self.fd, "head", self.chain[-1].encode())

    def _recover(self, entries):
        indexed = {e.receipt.canonical_body_sha256 + ".json" for history in self.jobs.values()
                   for e in history if e.receipt}
        self.orphans = len(entries.keys() - files.SYSTEM - indexed)
        for history in self.jobs.values():
            event = history[-1]
            if event.state == "PREPARED":
                # No service call is possible before the RUNNING commit.
                self._transition(event, "CANCELED")
            elif event.state == "RUNNING":
                self._transition(event, "INTERRUPTED")
            elif event.state == "COMPLETED":
                self._verified(event)

    def _append(self, event):
        self._check()
        history = self.jobs.get(event.job_id, [])
        validate_research_history([*history, event])
        require(event.recorded_at <= now() and ID.fullmatch(event.job_id))
        if event.receipt:
            require(event.receipt.accepted_at >= history[-1].recorded_at)
            self._read_receipt(event)
        fact = event.model_dump_json()
        digest = chained(self.chain[-1], fact)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            require(self.db.execute("SELECT digest FROM events ORDER BY seq DESC LIMIT 1").fetchone()
                    == ((self.chain[-1],) if len(self.chain) > 1 else None))
            self.db.execute("INSERT INTO events VALUES(?,?,?,?,?)",
                            (len(self.chain), event.job_id, event.revision, fact, digest))
        self.chain.append(digest)
        self.jobs.setdefault(event.job_id, []).append(event)
        try:
            files.publish(self.fd, "head", digest.encode())
        except Exception:
            self.ready = False
            raise
        return event

    def _transition(self, prior, state, receipt=None):
        return self._append(ResearchJobTransition(
            job_id=prior.job_id, operation=prior.operation, request_fingerprint=prior.request_fingerprint,
            revision=prior.revision + 1, previous_state=prior.state, state=state,
            recorded_at=now(), receipt=receipt))

    def _read_receipt(self, event, *, summary=False):
        pointer = event.receipt
        name = pointer.canonical_body_sha256 + ".json"
        files.inspect(self.fd, name)
        raw = files.read(self.fd, name, pointer.receipt_size_bytes)
        require(len(raw) == pointer.receipt_size_bytes and sha256(raw).hexdigest() == pointer.canonical_body_sha256)
        if summary:
            # Previously domain-verified at startup or commit. Check the
            # actual bytes before listing, reparse for every result GET.
            return None
        view, fields = receipts.verify(event, raw)
        require(all(getattr(pointer, key) == value for key, value in fields.items()))
        return view

    def _verified(self, event, *, summary=False):
        try:
            return event, self._read_receipt(event, summary=summary)
        except (ValueError, TypeError, KeyError, ArithmeticError, AttributeError, FileNotFoundError, RecursionError):
            if self.read_only:
                raise
            return self._transition(event, "UNVERIFIABLE"), None

    def lookup(self, job_id, *, summary=False):
        with self.lock:
            require(self.ready)
            self._check()
            if job_id not in self.jobs:
                return None, None
            event = self.jobs[job_id][-1]
            return self._verified(event, summary=summary) if event.receipt else (event, None)

    def recent(self, limit, offset=0):
        with self.lock:
            require(self.ready and 1 <= limit <= 25 and 0 <= offset < MAX_JOBS)
            self._check()
            ids = list(reversed(self.jobs))[offset:offset + limit]
        return [self.lookup(job, summary=True)[0] for job in ids]

    def _complete(self, event, data, result):
        accepted = now()
        raw = receipts.encode(event, data, result)
        _, fields = receipts.verify(event, raw)
        name = fields["canonical_body_sha256"] + ".json"
        with self.lock:
            self._check()
            entries, total = files.inventory(self.fd)
            require(len(entries) < MAX_JOBS + 18 and total + len(raw) <= files.MAX_BYTES)
            files.publish(self.fd, name, raw)
            pointer = ResearchReceiptPointer(job_id=event.job_id, operation=event.operation,
                request_fingerprint=event.request_fingerprint, accepted_at=accepted, committed_at=now(), **fields)
            self._transition(event, "COMPLETED", pointer)

    def run(self, operation, inputs, compute, job_id):
        """Called only inside the admitted local research worker."""
        from app.infrastructure.research import StoreUnavailableError
        data = receipts.capture(operation, inputs)
        try:
            with self.lock:
                require(self.ready and not self.read_only and len(self.jobs) < MAX_JOBS)
                prepared = self._append(ResearchJobTransition(
                    job_id=job_id, operation=operation, revision=1, state="PREPARED",
                    request_fingerprint=receipts.request_digest(operation, data), recorded_at=now()))
                running = self._transition(prepared, "RUNNING")
                # Only a separately admitted identical, source-independent
                # native request proves a prior interrupted input replayable.
                if operation == "run_scenario" and not data.get("market_profile"):
                    for history in self.jobs.values():
                        old = history[-1]
                        if (old.state == "INTERRUPTED" and old.operation == operation
                                and old.request_fingerprint == running.request_fingerprint):
                            self._transition(old, "REPLAYABLE")
        except Exception:
            raise StoreUnavailableError() from None
        try:
            result = compute(operation, inputs)
        except BaseException:
            with self.lock:
                try:
                    self._transition(running, "INTERRUPTED")
                except Exception:
                    self.ready = False
                    raise StoreUnavailableError() from None
            raise
        try:
            self._complete(running, data, result)
        except Exception as exc:
            with self.lock:
                if self.ready and self.jobs[job_id][-1] == running:
                    try:
                        self._transition(running, "INTERRUPTED" if isinstance(exc, (OSError, sqlite3.Error))
                                         else "UNVERIFIABLE")
                    except Exception:
                        self.ready = False
            raise StoreUnavailableError() from None
        return result
