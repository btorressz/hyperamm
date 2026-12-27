"""Local write-ahead uncertainty journal. No venue clients or execution hooks."""
from contextlib import ExitStack
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
from struct import iter_unpack, unpack
from threading import RLock
from uuid import uuid4

from pydantic import TypeAdapter

from app.execution.venue_inventory import INVENTORY_MAX_AGE, order_id
from app.risk.authorization import fingerprint
from . import files
from .contracts import Digest, IntentJournalTransition, JournalManifest, validate_intent_history
from app.market_data.models import utcnow as now
from .venue_facts import (
    FINAL, MAX_EVENTS, MAX_INTENTS, IntentFact, InventoryFact, NormalizedIntent,
    OrderEvidence, Token, VenueRecord,
)

DB = "venue.sqlite"
WAL = DB + "-wal"
SHM = DB + "-shm"
APP_ID = 0x48564A31
VERSION = 1
ZERO = "0" * 64
MAX_RECORD = 4096
CHECKPOINT_BYTES = 8 * 1024**2
SCHEMA = {
    "manifest": "CREATE TABLE manifest (id INTEGER PRIMARY KEY CHECK(id=1), fact TEXT NOT NULL CHECK(length(fact)<=1024)) STRICT",
    "events": ("CREATE TABLE events (seq INTEGER PRIMARY KEY, fact TEXT NOT NULL CHECK(length(fact)<=4096), "
               "digest TEXT NOT NULL CHECK(length(digest)=64)) STRICT"),
    "latest": "CREATE TABLE latest (intent TEXT PRIMARY KEY, seq INTEGER NOT NULL REFERENCES events(seq)) STRICT",
}


class VenueJournalError(RuntimeError):
    """Fixed, public-safe storage or ownership failure."""


class VenueSchemaError(VenueJournalError, files.IncompatibleSchema):
    pass


def check(condition):
    if not condition:
        raise VenueJournalError("venue journal facts are inconsistent")


def _wal_checksum(raw, seed, endian):
    first, second = seed
    for left, right in iter_unpack(endian + "II", raw):
        first = (first + left + second) & 0xFFFFFFFF
        second = (second + right + first) & 0xFFFFFFFF
    return first, second


def _verify_wal(fd):
    # SQLite can ignore a malformed tail. Reject it before SQLite opens the DB.
    raw = files.read(fd, WAL)
    if not raw:
        return
    endian = "<" if raw[3] == 0x82 else ">"
    seed = _wal_checksum(raw[:24], (0, 0), endian)
    check(seed == unpack(">II", raw[24:32]))
    for offset in range(32, len(raw), 4120):
        frame = memoryview(raw)[offset:offset + 4120]
        check(frame[8:16] == raw[16:24] and int.from_bytes(frame[:4]) > 0)
        seed = _wal_checksum(frame[24:], _wal_checksum(frame[:8], seed, endian), endian)
        check(seed == unpack(">II", frame[16:24]))


@dataclass(frozen=True)
class RetainedIntent:
    fact: IntentFact
    filled: Decimal = Decimal(0)
    observed_at: datetime | None = None
    submit_fenced_at: datetime | None = None
    cancel_uncertain: bool = False

    @property
    def transition(self):
        return self.fact.transition

    @property
    def needs_accounting(self):
        return bool(self.filled or (self.transition.state in FINAL and self.transition.venue_order_id is not None))


class VenueIntentJournal:
    def __init__(self, root, account, *, journal_id=None):
        self.path = Path(root)
        self.account = TypeAdapter(Digest).validate_python(account)
        self.expected_id = TypeAdapter(Token).validate_python(journal_id) if journal_id is not None else None
        self.generation = uuid4().hex
        self.lock = RLock()
        self.resources = ExitStack()
        self.ready = False
        self.read_only = False
        self._opened = False
        self._intents = {}
        self._by_client = {}
        self._by_cloid = {}
        self._by_oid = {}
        self._evidence = set()
        self._inventory = None
        self._inventory_sequence = None
        self._last_complete_at = None
        self._inventory_invalidated = False
        self._sequence = 0
        self._head = ZERO
        self._recorded_at = None

    def open(self, *, initialize=False):
        # A store instance represents one lease generation and is never reused.
        with self.lock:
            check(not self._opened)
            self._opened = True
            try:
                self._open(initialize)
            except BaseException as exc:
                self.resources.close()
                if not isinstance(exc, Exception):
                    raise
                error = VenueSchemaError if isinstance(exc, files.IncompatibleSchema) else VenueJournalError
                raise error("venue journal unavailable") from None
            self.ready = True
            return self

    def _open(self, initialize):
        self.pid = os.getpid()
        self.fd = files.acquire(self.path)
        self.resources.callback(os.close, self.fd)
        entries = {}
        with os.scandir(self.fd) as scan:
            for entry in scan:
                check(entry.name in {DB, WAL, SHM, "head"} or files.STAGE.fullmatch(entry.name))
                check(len(entries) < 8)
                entries[entry.name] = files.checked(entry.stat(follow_symlinks=False))
        fresh = not entries
        if fresh:
            check(initialize)
            os.close(os.open(DB, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=self.fd))
        else:
            files.check_database(self.fd, entries, database=DB)
            if WAL in entries:
                _verify_wal(self.fd)
        self.inode = files.inspect(self.fd, DB)
        check(hasattr(sqlite3, "SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE"))
        db = self.db = sqlite3.connect(f"file:/proc/self/fd/{self.fd}/{DB}?mode=rw", uri=True,
                                       timeout=0.25, check_same_thread=False)
        self.resources.callback(db.close)
        db.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, True)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA wal_autocheckpoint=0")
        if fresh:
            self._initialize()
        check(db.execute("PRAGMA journal_mode").fetchone() == ("wal",))
        check(db.execute("PRAGMA synchronous").fetchone() == (2,))
        check(db.execute("PRAGMA max_page_count=8192").fetchone() == (8192,))
        self._load()
        self._checkpoint()

    def open_snapshot(self, fd, *, check_time=None):
        """Rebuild the unsigned projection without a SQLite writer or repair."""
        check(not self._opened)
        self._opened = self.read_only = True
        try:
            self.pid = os.getpid()
            self.fd = os.dup(fd)
            self.resources.callback(os.close, self.fd)
            entries = {}
            with os.scandir(self.fd) as scan:
                for entry in scan:
                    check(entry.name in {DB, WAL, SHM, "head"})
                    entries[entry.name] = files.checked(entry.stat(follow_symlinks=False))
            self.inode = files.inspect(self.fd, DB)
            self.db = files.checkpointed_connection(self.fd, entries, DB)
            self.resources.callback(self.db.close)
            self.db.execute("PRAGMA trusted_schema=OFF")
            self._load(check_time=check_time)
            self.ready = True
            return self
        except BaseException:
            self.resources.close()
            raise

    def _load(self, *, check_time=None):
        db = self.db
        files.schema_version(db, APP_ID, VERSION)
        check(db.execute("SELECT name,tbl_name,type,sql FROM sqlite_schema ORDER BY name").fetchall()
              == sorted([(name, name, "table", sql) for name, sql in SCHEMA.items()]
                        + [("sqlite_autoindex_latest_1", "latest", "index", None)]))
        check(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        check(db.execute("PRAGMA foreign_key_check").fetchone() is None)
        self.data_version = db.execute("PRAGMA data_version").fetchone()
        ((manifest,),) = db.execute("SELECT fact FROM manifest WHERE id=1").fetchall()
        self.manifest = JournalManifest.model_validate_json(manifest)
        check(self.manifest.model_dump_json() == manifest and self.manifest.last_sequence == 0
              and not self.manifest.clean_local_shutdown and self.manifest.account_fingerprint == self.account
              and self.manifest.created_at <= now()
              and (self.expected_id is None or self.manifest.journal_id == self.expected_id))
        TypeAdapter(Token).validate_python(self.manifest.journal_id)
        self._recorded_at = self.manifest.created_at
        for seq, raw, digest in db.execute("SELECT seq,fact,digest FROM events ORDER BY seq LIMIT ?", (MAX_EVENTS + 1,)):
            if check_time is not None:
                check_time()
            check(len(raw) <= MAX_RECORD and sha256(raw.encode()).hexdigest() == digest)
            record = VenueRecord.model_validate_json(raw)
            check(record.model_dump_json() == raw and record.sequence == seq)
            projection = self._validate(record)
            self._accept(record, digest, projection)
        check(db.execute("SELECT intent,seq FROM latest ORDER BY intent LIMIT ?", (MAX_INTENTS + 1,)).fetchall()
              == sorted((key, row.transition.journal_sequence) for key, row in self._intents.items()))
        self._check_storage()

    def _initialize(self):
        self.manifest = JournalManifest(journal_id=self.expected_id or uuid4().hex, account_fingerprint=self.account,
                                        created_at=now(), last_sequence=0, last_entry_fingerprint=ZERO)
        self.db.execute("PRAGMA page_size=4096")
        check(self.db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",))
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute(f"PRAGMA application_id={APP_ID}")
            self.db.execute(f"PRAGMA user_version={VERSION}")
            for sql in SCHEMA.values():
                self.db.execute(sql)
            self.db.execute("INSERT INTO manifest VALUES(1,?)", (self.manifest.model_dump_json(),))
        files.publish(self.fd, "head", self._witness())

    def _witness(self):
        head = JournalManifest.model_validate({
            **self.manifest.model_dump(), "last_sequence": self._sequence, "last_entry_fingerprint": self._head,
        })
        return head.model_dump_json().encode()

    def _check_storage(self):
        check(self.pid == os.getpid() and self.db.execute("PRAGMA data_version").fetchone() == self.data_version)
        files.check_root(self.fd, self.path)
        check(os.path.samestat(self.inode, files.inspect(self.fd, DB)))
        if not self.read_only:
            files.inspect(self.fd, WAL)
            files.inspect(self.fd, SHM)
        check(files.read(self.fd, "head", 1024) == self._witness())

    def _checkpoint(self):
        check(self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone() == (0, 0, 0))

    def close(self):
        with self.lock:
            try:
                if self.ready:
                    self._check_storage()
                    if not self.read_only:
                        self._checkpoint()
            finally:
                self.ready = False
                self.resources.close()

    def _validate(self, record):
        check(record.sequence == self._sequence + 1 and record.previous == self._head
              and self._recorded_at <= record.recorded_at <= now())
        fact = record.fact
        if isinstance(fact, InventoryFact):
            check(fact.account_fingerprint == self.account
                  and 0 <= (record.recorded_at - fact.observed_at).total_seconds() <= INVENTORY_MAX_AGE
                  and (self._inventory is None or fact.observed_at > self._inventory.observed_at)
                  and fact.matched_open_count + fact.missing_count <= len(self._intents))
            return None

        event, order, evidence = fact.transition, fact.order, fact.evidence
        TypeAdapter(Token).validate_python(event.intent_id)
        previous = self._intents.get(event.intent_id)
        check(event.contract_version == "phase19-intent-journal-v2"
              and event.journal_id == self.manifest.journal_id and event.account_fingerprint == self.account
              and event.journal_sequence == record.sequence and event.previous_journal_fingerprint == record.previous
              and event.recorded_at == record.recorded_at and event.market == order.market
              and event.client_order_id == order.client_order_id
              and event.source_fingerprint == order.source_fingerprint and event.request_fingerprint == fingerprint(order))
        if previous is None:
            validate_intent_history([event])
            check(len(self._intents) < MAX_INTENTS and order.client_order_id not in self._by_client
                  and order.cloid not in self._by_cloid and evidence is None)
            return RetainedIntent(fact)

        prior = previous.transition
        # The current projection already passed the full history check. Validate
        # the next link using the same immutable identity checks, in constant time.
        check(prior.revision + 1 == event.revision and prior.state == event.previous_state
              and previous.fact.order == order)
        if prior.venue_order_id is not None:
            check(prior.venue_order_id == event.venue_order_id)
        if event.state in {"MAY_HAVE_SENT", "CANCEL_MAY_HAVE_SENT"}:
            check(fact.generation == previous.fact.generation)
        if event.state == "CANCEL_PENDING":
            check(not previous.cancel_uncertain and prior.venue_order_id is not None)
        pending = (previous.cancel_uncertain or event.state in {"CANCEL_PENDING", "CANCEL_MAY_HAVE_SENT"})
        projection = replace(previous, fact=fact, cancel_uncertain=pending and event.state not in FINAL)

        if event.origin == "LOCAL":
            check(evidence is None and prior.venue_order_id == event.venue_order_id
                  and (prior.state != "PREPARED" or event.state in {"MAY_HAVE_SENT", "CANCELLED"}))
            if event.state == "MAY_HAVE_SENT":
                projection = replace(projection, submit_fenced_at=record.recorded_at)
            return projection

        oid = event.venue_order_id
        check(evidence is not None and oid is not None and oid == order_id(int(oid))
              and self._by_oid.get(oid, event.intent_id) == event.intent_id
              and previous.submit_fenced_at is not None
              and previous.submit_fenced_at <= record.recorded_at
              and evidence.observed_at >= previous.submit_fenced_at.replace(
                  microsecond=previous.submit_fenced_at.microsecond // 1000 * 1000)
              and evidence.observed_at <= record.recorded_at
              and (previous.observed_at is None or evidence.observed_at > previous.observed_at)
              and previous.filled <= evidence.filled <= order.size
              and event.venue_evidence_fingerprint == self._evidence_digest(event.model_dump(), evidence)
              and event.venue_evidence_fingerprint not in self._evidence)
        allowed = {
            "SDK_ORDER_RESPONSE": {"ACKNOWLEDGED"},
            "VENUE_ACCOUNT_INVENTORY": {"OPEN", "PARTIALLY_FILLED"},
            "VENUE_ORDER_STATUS": FINAL,
        }
        check(event.state in allowed.get(event.origin, ())
              and (event.state not in {"OPEN", "ACKNOWLEDGED", "REJECTED"} or not evidence.filled)
              and (event.state != "PARTIALLY_FILLED" or 0 < evidence.filled < order.size)
              and (event.state != "FILLED" or evidence.filled == order.size)
              and (event.state != "CANCELLED" or evidence.filled < order.size))
        return replace(projection, filled=evidence.filled, observed_at=evidence.observed_at)

    @staticmethod
    def _evidence_digest(event, evidence):
        keys = ("journal_id", "account_fingerprint", "intent_id", "request_fingerprint",
                "origin", "state", "venue_order_id")
        return fingerprint((*[event[key] for key in keys], evidence))

    def _accept(self, record, digest, projection):
        self._head, self._sequence, self._recorded_at = digest, record.sequence, record.recorded_at
        if projection is None:
            self._inventory = record.fact
            self._inventory_sequence = record.sequence
            if not (record.fact.missing_count or record.fact.unmanaged_count):
                self._last_complete_at = record.fact.observed_at
            return
        event = projection.transition
        self._intents[event.intent_id] = projection
        self._by_client[event.client_order_id] = event.intent_id
        self._by_cloid[projection.fact.order.cloid] = event.intent_id
        if event.venue_order_id is not None:
            self._by_oid[event.venue_order_id] = event.intent_id
        if event.venue_evidence_fingerprint is not None:
            self._evidence.add(event.venue_evidence_fingerprint)

    def _write(self, seq, raw, digest, intent):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            check(self.db.execute("SELECT seq,digest FROM events ORDER BY seq DESC LIMIT 1").fetchone()
                  == ((self._sequence, self._head) if self._sequence else None))
            self.db.execute("INSERT INTO events VALUES(?,?,?)", (seq, raw, digest))
            if intent is not None:
                self.db.execute("INSERT INTO latest VALUES(?,?) ON CONFLICT(intent) DO UPDATE SET seq=excluded.seq",
                                (intent, seq))

    def _append(self, fact, recorded_at):
        check(not self.read_only)
        check(self.ready)
        if self._sequence >= MAX_EVENTS:
            raise VenueJournalError("venue journal capacity exhausted")
        record = VenueRecord(sequence=self._sequence + 1, previous=self._head, recorded_at=recorded_at, fact=fact)
        projection = self._validate(record)
        raw = record.model_dump_json()
        check(len(raw) <= MAX_RECORD)
        digest = sha256(raw.encode()).hexdigest()
        intent = projection.transition.intent_id if projection is not None else None
        try:
            self._check_storage()
            if files.inspect(self.fd, WAL).st_size >= CHECKPOINT_BYTES:
                self._checkpoint()
            self._write(record.sequence, raw, digest, intent)
            check(self.db.execute("SELECT fact,digest FROM events WHERE seq=?", (record.sequence,)).fetchone()
                  == (raw, digest))
            if intent is not None:
                check(self.db.execute("SELECT seq FROM latest WHERE intent=?", (intent,)).fetchone()
                      == (record.sequence,))
            self._accept(record, digest, projection)
            files.publish(self.fd, "head", self._witness())
            self._check_storage()
        except BaseException as exc:
            self.ready = False
            if not isinstance(exc, Exception):
                raise
            raise VenueJournalError("venue journal commit unconfirmed") from None
        return projection

    def prepare(self, intent_id, order):
        with self.lock:
            check(intent_id not in self._intents and self.ready)
            return self._transition(intent_id, "PREPARED", order=NormalizedIntent.model_validate(order))

    def advance_local(self, intent_id, state):
        with self.lock:
            check(self.ready)
            current = self._intents[intent_id]
            check(state in {"MAY_HAVE_SENT", "CANCEL_PENDING", "CANCEL_MAY_HAVE_SENT", "CANCELLED", "UNKNOWN"}
                  and (state != "CANCELLED" or current.transition.state == "PREPARED")
                  and (state != "UNKNOWN" or current.transition.state != "PREPARED")
                  and (state not in {"MAY_HAVE_SENT", "CANCEL_PENDING", "CANCEL_MAY_HAVE_SENT"}
                       or current.fact.generation == self.generation))
            return self._transition(intent_id, state, order=current.fact.order)

    def observe(self, intent_id, state, origin, oid, evidence):
        with self.lock:
            check(self.ready and origin != "LOCAL")
            return self._transition(intent_id, state, order=self._intents[intent_id].fact.order,
                                    origin=origin, oid=oid, evidence=evidence)

    def _transition(self, intent_id, state, *, order, origin="LOCAL", oid=None, evidence=None):
        current = self._intents.get(intent_id)
        prior = current.transition if current else None
        recorded_at = now()
        fields = dict(contract_version="phase19-intent-journal-v2", journal_id=self.manifest.journal_id,
                      journal_sequence=self._sequence + 1, previous_journal_fingerprint=self._head,
                      intent_id=intent_id, revision=prior.revision + 1 if prior else 1,
                      previous_state=prior.state if prior else None, state=state, recorded_at=recorded_at,
                      market=order.market, account_fingerprint=self.account, client_order_id=order.client_order_id,
                      request_fingerprint=fingerprint(order), source_fingerprint=order.source_fingerprint,
                      origin=origin, venue_order_id=oid if oid is not None else prior.venue_order_id if prior else None)
        if evidence is not None:
            evidence = OrderEvidence.model_validate(evidence)
            # Fingerprint before validating the lifecycle so exact late replays
            # are idempotent even after the order reached an immutable terminal.
            digest = self._evidence_digest(fields, evidence)
            if digest in self._evidence:
                return current
            fields["venue_evidence_fingerprint"] = digest
        event = IntentJournalTransition(**fields)
        return self._append(IntentFact(generation=self.generation, transition=event, order=order,
                                       evidence=evidence), recorded_at)

    def record_inventory(self, **fields):
        with self.lock:
            fact = InventoryFact(generation=self.generation, account_fingerprint=self.account, **fields)
            self._append(fact, now())
            self._inventory_invalidated = False

    def invalidate_inventory(self):
        with self.lock:
            self._inventory_invalidated = True

    def snapshot(self):
        with self.lock:
            check(self.ready and self.pid == os.getpid())
            return tuple(self._intents.values())

    def diagnostics(self):
        with self.lock:
            if not self.ready:
                return blocked_status(configured=True)
            rows = self._intents.values()
            receipt = self._inventory
            fresh = (receipt is not None and not self._inventory_invalidated and receipt.generation == self.generation
                     and self._inventory_sequence == self._sequence
                     and 0 <= (now() - receipt.observed_at).total_seconds() <= INVENTORY_MAX_AGE)
            reason = "INDEPENDENT_RECONCILIATION_REQUIRED"
            if receipt and receipt.unmanaged_count:
                reason = "UNMANAGED_ACCOUNT_ORDERS"
            elif fresh and receipt.missing_count:
                reason = "ORDER_STATUS_UNRESOLVED"
            elif fresh:
                reason = "ACCOUNT_EVIDENCE_REQUIRED"
            elif self._inventory_invalidated:
                reason = "RECONCILIATION_UNAVAILABLE"
            return {
                "configured": True, "integrity": "VERIFIED", "state": "BLOCKED", "authority": "NONE",
                "startup_recovery": "QUARANTINED",
                "reason": reason,
                "account_compatibility": "LOCAL_BINDING_VERIFIED",
                "source_compatibility": "FIXTURE_MATCHED" if fresh else "UNVERIFIED",
                "unresolved_intent_count": sum(r.transition.state not in FINAL or r.needs_accounting for r in rows),
                "unknown_exposure_count": sum(r.transition.state in {"MAY_HAVE_SENT", "UNKNOWN"} for r in rows),
                "cancel_uncertainty_count": sum(r.cancel_uncertain for r in rows),
                "pending_accounting_count": sum(r.needs_accounting for r in rows),
                "unmanaged_order_count": receipt.unmanaged_count if receipt else None,
                "missing_order_count": receipt.missing_count if receipt else None,
                "last_inventory_at": receipt.observed_at.isoformat() if receipt else None,
                "last_verified_reconciliation_at": (
                    self._last_complete_at.isoformat() if self._last_complete_at else None
                ),
                "inventory_fresh": fresh,
                "reconciliation_fresh": fresh and self._last_complete_at == receipt.observed_at,
            }


def blocked_status(*, configured):
    return {
        "configured": configured, "integrity": "UNAVAILABLE" if configured else "UNCONFIGURED",
        "state": "BLOCKED", "authority": "NONE",
        "startup_recovery": "UNAVAILABLE" if configured else "UNCONFIGURED",
        "reason": "VENUE_JOURNAL_UNAVAILABLE" if configured else "VENUE_JOURNAL_UNCONFIGURED",
        "account_compatibility": "UNVERIFIED", "source_compatibility": "UNVERIFIED",
        "unresolved_intent_count": None, "unknown_exposure_count": None,
        "cancel_uncertainty_count": None, "pending_accounting_count": None,
        "unmanaged_order_count": None, "missing_order_count": None,
        "last_inventory_at": None, "last_verified_reconciliation_at": None,
        "inventory_fresh": False, "reconciliation_fresh": False,
    }
