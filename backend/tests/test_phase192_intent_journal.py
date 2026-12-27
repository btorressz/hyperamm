"""Local journal acceptance. All effects belong to the unsigned fixture."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from datetime import timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import sleep

import pytest
from pydantic import ValidationError

from app.execution.venue_inventory import InventoryError, client_cloid
from app.recovery import files
from app.market_data.models import utcnow as now
from app.recovery.venue_facts import OrderEvidence
from app.recovery.venue_journal import DB, WAL, VenueIntentJournal, VenueJournalError
from app.recovery.venue_reconciliation import reconcile_fixture
from phase192_process import (
    ACCOUNT, ADDRESS, CLIENT, INTENT, FixtureVenue, FixtureWorker, binding, cancel, fail_write, order, row,
    submit, terminal,
)


@pytest.fixture
def root():
    with TemporaryDirectory(dir=Path.cwd(), prefix=".venue-test-") as tmp:
        root = Path(tmp) / "venue"
        root.mkdir(mode=0o700)
        yield root


@pytest.fixture
def store(root):
    journal = VenueIntentJournal(root, ACCOUNT).open(initialize=True)
    try:
        yield journal
    finally:
        journal.close()


def process_args(root, boundary):
    return [sys.executable, str(Path(__file__).with_name("phase192_process.py")), boundary, str(root),
            str(root.parent / "fixture.json")]


def child(root, boundary, *, killed=False):
    proc = subprocess.run(process_args(root, boundary), env=os.environ | {"PYTHONPATH": str(Path.cwd())},
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == (-signal.SIGKILL if killed else 0), (proc.returncode, proc.stderr)
    return None if killed else json.loads(proc.stdout)


@pytest.mark.parametrize(("boundary", "before", "after", "calls", "pending", "unmanaged", "missing"), [
    ("before_prepare", None, None, [], 0, 0, 0),
    ("prepared", "PREPARED", "PREPARED", [], 0, 0, 0),
    ("fence", "MAY_HAVE_SENT", "MAY_HAVE_SENT", [], 0, 0, 1),
    ("issued", "MAY_HAVE_SENT", "OPEN", ["submit"], 0, 0, 0),
    ("before_ack_commit", "MAY_HAVE_SENT", "OPEN", ["submit"], 0, 0, 0),
    ("ack", "ACKNOWLEDGED", "OPEN", ["submit"], 0, 0, 0),
    ("inventory_read", "ACKNOWLEDGED", "OPEN", ["submit"], 0, 0, 0),
    ("close_checkpoint", "ACKNOWLEDGED", "OPEN", ["submit"], 0, 0, 0),
    ("cancel_pending", "CANCEL_PENDING", "CANCEL_PENDING", ["submit"], 0, 0, 0),
    ("cancel_fence", "CANCEL_MAY_HAVE_SENT", "OPEN", ["submit"], 0, 0, 0),
    ("cancel_lost", "CANCEL_MAY_HAVE_SENT", "CANCELLED", ["submit", "cancel"], 1, 0, 0),
    ("partial", "PARTIALLY_FILLED", "PARTIALLY_FILLED", ["submit"], 1, 0, 0),
    ("before_partial_commit", "ACKNOWLEDGED", "PARTIALLY_FILLED", ["submit"], 1, 0, 0),
    ("terminal_fill", "PARTIALLY_FILLED", "FILLED", ["submit"], 1, 0, 0),
    ("empty", None, None, [], 0, 1, 0),
])
def test_sigkill_restart(root, boundary, before, after, calls, pending, unmanaged, missing):
    child(root, boundary, killed=True)
    initial = child(root, "restore_unchecked")
    assert initial["states"] == ([before] if before else [])
    assert not initial["status"]["reconciliation_fresh"]
    assert initial["status"]["authority"] == "NONE"
    assert initial["calls"] == calls
    recovered = child(root, "restore")
    assert recovered["states"] == ([after] if after else [])
    status = recovered["status"]
    assert (status["pending_accounting_count"], status["unmanaged_order_count"], status["missing_order_count"]
            ) == (pending, unmanaged, missing)
    assert status["state"] == "BLOCKED"
    assert recovered["calls"] == calls
    assert status["cancel_uncertainty_count"] == int(boundary in {"cancel_fence", "cancel_pending"})
    # Each normal subprocess must release its lease for a new process.
    next_boot = child(root, "restore_unchecked")
    assert next_boot["states"] == recovered["states"]
    assert next_boot["status"]["unmanaged_order_count"] == unmanaged


@pytest.mark.parametrize("fault", ["manifest", "schema", "application", "missing", "duplicate", "hash",
                                   "previous", "tamper_projection", "wal_short", "wal_checksum",
                                   "permissions", "link", "journal_id"])
def test_corrupt_or_foreign_restart_is_blocked(root, fault):
    child(root, "ack", killed=True)
    assert child(root, "wrong_account")["integrity"] == "UNAVAILABLE"
    if fault == "wal_short":
        path = root / WAL
        path.write_bytes(path.read_bytes()[:-1])
    elif fault == "wal_checksum":
        path = root / WAL
        raw = bytearray(path.read_bytes())
        raw[-1] ^= 1
        path.write_bytes(raw)
    elif fault == "permissions":
        root.chmod(0o755)
    elif fault == "link":
        (root / "head").rename(root.parent / "head")
        (root / "head").symlink_to(root.parent / "head")
    elif fault in {"manifest", "journal_id"}:
        path = root / "head"
        data = json.loads(path.read_text())
        data["account_fingerprint" if fault == "manifest" else "journal_id"] = "e" * (
            64 if fault == "manifest" else 32)
        path.write_text(json.dumps(data, separators=(",", ":")))
    else:
        with sqlite3.connect(root / DB) as db:
            commands = {
                "schema": "PRAGMA user_version=2",
                "application": "PRAGMA application_id=4",
                "missing": "DELETE FROM events WHERE seq=2",
                "duplicate": "INSERT INTO events SELECT 4, fact, digest FROM events WHERE seq=3",
                "hash": "UPDATE events SET digest=printf('%064d', 0) WHERE seq=2",
                "previous": "UPDATE events SET fact=replace(fact, 'previous_journal_fingerprint', 'invalid') WHERE seq=2",
                "tamper_projection": "UPDATE latest SET seq=1",
            }
            db.execute(commands[fault])
    before = (root / DB).read_bytes()
    assert child(root, "restore")["unresolved_intent_count"] is None
    assert (root / DB).read_bytes() == before


def test_sigkill_between_sql_commit_and_witness_blocks(root):
    child(root, "before_witness", killed=True)
    assert not (root.parent / "fixture.json").exists()
    assert child(root, "restore_unchecked")["integrity"] == "UNAVAILABLE"


def test_sqlite_writer_conflict_prevents_effect(store, root):
    store.prepare(INTENT, order())
    provider = FixtureVenue()
    db = sqlite3.connect(root / DB)
    try:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(VenueJournalError, match="commit unconfirmed"):
            submit(store, provider.send)
        assert store.diagnostics()["state"] == "BLOCKED" and not provider.read()["calls"]
    finally:
        db.close()


def test_subprocess_lease_and_fence_failure(root):
    assert child(root, "full")["state"] == "BLOCKED"
    assert child(root, "restore_unchecked")["states"] == ["PREPARED"]
    with subprocess.Popen(process_args(root, "locked"), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          env=os.environ | {"PYTHONPATH": str(Path.cwd())}, text=True) as owner:
        try:
            assert owner.stdout.readline().strip() == "locked"
            assert child(root, "locked")["integrity"] == "UNAVAILABLE"
        finally:
            owner.communicate("\n", timeout=10)
        assert owner.returncode == 0
    assert child(root, "restore_unchecked")["states"] == ["PREPARED"]


def test_subprocess_shutdown_drains_held_callback(root):
    with subprocess.Popen(process_args(root, "held"), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          env=os.environ | {"PYTHONPATH": str(Path.cwd())}, text=True) as owner:
        try:
            assert owner.stdout.readline().strip() == "draining"
            assert child(root, "locked")["integrity"] == "UNAVAILABLE"
        finally:
            out, _ = owner.communicate("release\n", timeout=15)
        assert owner.returncode == 0 and json.loads(out) == ["submit"]
    restored = child(root, "restore_unchecked")
    assert restored["states"] == ["ACKNOWLEDGED"] and restored["calls"] == ["submit"]


def test_owned_worker_shutdown_drains_late_response(store, root):
    store.prepare(INTENT, order())
    worker, provider = FixtureWorker(store), FixtureVenue()
    entered, release = Event(), Event()

    def held():
        entered.set()
        assert release.wait(5)
        return provider.send()

    def issue():
        submit(store, held)

    try:
        with pytest.raises(TimeoutError):
            worker.run(issue, timeout=.05)
        assert entered.is_set()
        assert store.snapshot()[0].transition.state == "MAY_HAVE_SENT"
        with pytest.raises(RuntimeError, match="still owned"):
            worker.run(provider.send)
        with ThreadPoolExecutor() as executor:
            closing = executor.submit(worker.close)
            try:
                with pytest.raises(TimeoutError):
                    closing.result(.05)
                with pytest.raises(VenueJournalError):
                    VenueIntentJournal(root, ACCOUNT).open()
            finally:
                release.set()
            closing.result(5)
    finally:
        release.set()
        worker.close()
    reopened = VenueIntentJournal(root, ACCOUNT).open()
    try:
        assert reopened.snapshot()[0].transition.state == "ACKNOWLEDGED"
        assert provider.read()["calls"] == ["submit"]
    finally:
        reopened.close()


@pytest.mark.parametrize("boundary", ["db", "witness", "response"])
def test_fence_or_response_commit_fails_closed(store, root, monkeypatch, boundary):
    store.prepare(INTENT, order())
    provider = FixtureVenue()
    if boundary == "db":
        monkeypatch.setattr(store, "_write", fail_write)
    if boundary == "witness":
        monkeypatch.setattr(files, "publish", fail_write)

    def send():
        answer = provider.send()
        if boundary == "response":
            monkeypatch.setattr(store, "_write", fail_write)
        return answer

    with pytest.raises(VenueJournalError):
        submit(store, send)
    assert not store.ready
    assert provider.read()["calls"] == (["submit"] if boundary == "response" else [])
    store.close()
    recovered = VenueIntentJournal(root, ACCOUNT)
    if boundary == "witness":
        with pytest.raises(VenueJournalError):
            recovered.open()
    else:
        recovered.open()
        try:
            assert recovered.snapshot()[0].transition.state == ("PREPARED" if boundary == "db" else "MAY_HAVE_SENT")
        finally:
            recovered.close()


@pytest.mark.parametrize("changes", [
    {"coin": "BTC"}, {"coin": "xyz:GOLD"}, {"side": "A"}, {"limitPx": "3001"},
    {"origSz": "0.02"}, {"cloid": None}, {"cloid": "0x" + "1" * 32},
    {"user": "0x" + "2" * 40}, {"network": "MAINNET"}, {"reduceOnly": True},
])
def test_retained_oid_cannot_claim_conflicting_inventory(store, changes):
    venue = FixtureVenue()
    store.prepare(INTENT, order())
    submit(store, venue.send)
    venue.save(venue.read() | {"open": [row(**changes)]})
    with pytest.raises(InventoryError):
        reconcile_fixture(store, venue, ADDRESS, binding(venue))
    assert store.snapshot()[0].transition.state == "ACKNOWLEDGED"
    assert store.diagnostics()["state"] == "BLOCKED"
    assert venue.read()["calls"] == ["submit"]


@pytest.mark.parametrize("changes", [
    {"core": {"ETH": {"asset_index": 2, "size_decimals": 4}}},
    {"core": {"BTC": {"asset_index": 1, "size_decimals": 4}}},
    {"source_fingerprint": "d" * 64}, {"account_fingerprint": "1" * 64}, {"scope_counts": {"": 1, "abc": 0, "xyz": 0}}, {"scope_counts": {"": 2, "xyz": 0}},
    {"observed_at": now() - timedelta(seconds=15)},
])
def test_account_source_scope_and_market_bindings(store, changes):
    venue = FixtureVenue()
    store.prepare(INTENT, order())
    submit(store, venue.send)
    with pytest.raises(InventoryError):
        reconcile_fixture(store, venue, ADDRESS, binding(venue, **changes))
    assert store.snapshot()[0].transition.state == "ACKNOWLEDGED"


def test_network_and_native_only():
    with pytest.raises(ValidationError):
        binding(FixtureVenue(), network="MAINNET")
    with pytest.raises(ValidationError):
        order(market="xyz:GOLD")
    with pytest.raises(ValidationError):
        order(asset_index=10000)


def test_duplicate_ids_conflicting_callback_and_fill_order(store):
    store.prepare(INTENT, order())
    with pytest.raises(VenueJournalError):
        store.prepare(INTENT, order())
    with pytest.raises(VenueJournalError):
        store.prepare("e" * 32, order())
    other = "hamm-" + "e" * 20
    store.prepare("e" * 32, order(client_order_id=other, cloid=client_cloid(other)))
    store.advance_local(INTENT, "MAY_HAVE_SENT")
    store.advance_local("e" * 32, "MAY_HAVE_SENT")
    first = OrderEvidence(observed_at=now(), filled="0.004")
    update = (INTENT, "PARTIALLY_FILLED", "VENUE_ACCOUNT_INVENTORY", "12", first)
    accepted = store.observe(*update)
    assert store.observe(*update) == accepted
    for evidence in [
        OrderEvidence(observed_at=first.observed_at, filled="0.005"),
        OrderEvidence(observed_at=first.observed_at - timedelta(microseconds=1), filled="0.005"),
        OrderEvidence(observed_at=now(), filled="0.003"),
    ]:
        with pytest.raises(VenueJournalError):
            store.observe(*update[:-1], evidence)
    with pytest.raises(VenueJournalError):
        store.observe("e" * 32, *update[1:])
    assert store.snapshot()[0].transition.revision == 3
    assert store.diagnostics()["pending_accounting_count"] == 1


@pytest.mark.parametrize("failure", [TimeoutError, ConnectionError, lambda: RuntimeError("429")])
def test_transport_and_provider_losses_do_not_allow_retry(store, failure, monkeypatch):
    store.prepare(INTENT, order())
    venue = FixtureVenue()

    def lost(*args):
        raise failure()

    with pytest.raises(RuntimeError if not isinstance(failure, type) else failure):
        submit(store, lost)
    assert store.snapshot()[0].transition.state == "MAY_HAVE_SENT"
    with pytest.raises(ValidationError):
        submit(store, venue.send)
    monkeypatch.setattr(venue, "frontend_open_orders", lost)
    with pytest.raises(InventoryError):
        reconcile_fixture(store, venue, ADDRESS, binding(venue))
    assert not store.diagnostics()["reconciliation_fresh"]
    assert not venue.read()["calls"]


def test_cancel_ack_then_partial_then_fill_keeps_accounting_pin(store):
    venue = FixtureVenue()
    store.prepare(INTENT, order())
    submit(store, venue.send)
    venue.save(venue.read() | {"open": [row(sz="0.008")]})
    reconcile_fixture(store, venue, ADDRESS, binding(venue))

    def no_terminal(oid):
        assert oid == "12"
        venue.save(venue.read() | {"open": [row(sz="0.004")]})

    cancel(store, venue, transport=no_terminal)
    assert store.snapshot()[0].transition.state == "CANCEL_MAY_HAVE_SENT"
    reconcile_fixture(store, venue, ADDRESS, binding(venue))
    assert store.snapshot()[0].filled == Decimal("0.006")
    assert store.diagnostics()["cancel_uncertainty_count"] == 1
    sleep(.002)
    venue.save(venue.read() | {"open": [], "terminal": {"12": terminal(row(sz="0"), status="filled")}})
    reconcile_fixture(store, venue, ADDRESS, binding(venue))
    assert store.snapshot()[0].transition.state == "FILLED"
    assert store.diagnostics()["cancel_uncertainty_count"] == 0
    assert store.diagnostics()["pending_accounting_count"] == 1


def test_prepared_discard_no_venue_claim_and_no_new_authority(store):
    store.prepare(INTENT, order())
    canceled = store.advance_local(INTENT, "CANCELLED")
    assert canceled.transition.origin == "LOCAL"
    assert canceled.transition.venue_evidence_fingerprint is None
    assert store.diagnostics()["authority"] == "NONE"


def test_unmanaged_owned_and_scope_bounds(store):
    venue = FixtureVenue()
    store.prepare(INTENT, order())
    submit(store, venue.send)
    venue.save(venue.read() | {"open": [row(), row(oid=15, cloid=None), row(oid=16, coin="xyz:GOLD", cloid=None)]})
    status = reconcile_fixture(store, venue, ADDRESS, binding(venue))
    assert status["reason"] == "UNMANAGED_ACCOUNT_ORDERS"
    assert status["unmanaged_order_count"] == 2
    assert store.snapshot()[0].transition.state == "OPEN"
    venue.save(venue.read() | {"open": [row(oid=index + 1, cloid=None) for index in range(2000)]})
    with pytest.raises(InventoryError):
        reconcile_fixture(store, venue, ADDRESS, binding(venue, scope_counts={"": 1999, "xyz": 0}))
    assert store.diagnostics()["unmanaged_order_count"] == 2
    assert venue.read()["calls"] == ["submit"]


def test_point_status_budget_and_unknown_restore(store, root):
    for index in range(20):
        intent = f"{index:032x}"
        client = f"hamm-{index:020x}"
        store.prepare(intent, order(client_order_id=client, cloid=client_cloid(client)))
        store.advance_local(intent, "MAY_HAVE_SENT")
        store.advance_local(intent, "UNKNOWN")
    venue = FixtureVenue()
    status = reconcile_fixture(store, venue, ADDRESS, binding(venue))
    assert status["missing_order_count"] == 20 and venue.point_checks == 16
    store.close()
    restored = child(root, "restore_unchecked")
    assert restored["states"] == ["UNKNOWN"] * 20
    assert restored["status"]["unknown_exposure_count"] == 20


def test_application_risk_diagnostics_are_passive(root, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    from app.config import Settings
    from app.execution.hyperliquid import HyperliquidTestnetExecutionAdapter
    from app.recovery.journal import ResearchJournal

    def forbidden(*args):
        pytest.fail("journal inspection opened the private transport")

    monkeypatch.setattr(HyperliquidTestnetExecutionAdapter, "_exchange_client", forbidden)
    journal = VenueIntentJournal(root, ACCOUNT).open(initialize=True)
    journal.prepare(INTENT, order())
    journal.advance_local(INTENT, "MAY_HAVE_SENT")
    journal.close()
    research = root.parent / "research"
    research.mkdir(mode=0o700)
    settings = Settings(_env_file=None, venue_intent_store_root=str(root), venue_intent_account_fingerprint=ACCOUNT,
                        venue_intent_journal_id=journal.manifest.journal_id, research_store_root=str(research))
    monkeypatch.setattr(main, "settings", settings)
    with TestClient(main.app) as client:
        diagnostics = client.get("/api/v1/risk").json()["venue_intent_journal"]
        assert diagnostics["integrity"] == "VERIFIED" and diagnostics["unknown_exposure_count"] == 1
        assert not main.app.state.runtime.strategy.running
        assert str(root) not in str(diagnostics) and ACCOUNT not in str(diagnostics)
        assert client.post("/api/v1/risk/kill").status_code == 200
        result = client.post("/api/v1/simulation/run", json={"frames": 4})
        assert result.status_code == 200
        job = result.headers["X-Research-Job-Id"]
    foreign = root.parent / "foreign"
    foreign.mkdir(mode=0o700)
    VenueIntentJournal(foreign, ACCOUNT).open(initialize=True).close()
    monkeypatch.setattr(main, "settings", settings.model_copy(update={"venue_intent_store_root": str(foreign)}))
    with TestClient(main.app) as client:
        assert client.get("/api/v1/risk").json()["venue_intent_journal"]["integrity"] == "UNAVAILABLE"
    monkeypatch.setattr(main, "settings", settings.model_copy(update={"venue_intent_store_root": str(research)}))
    with TestClient(main.app) as client:
        assert client.get("/api/v1/risk").json()["venue_intent_journal"]["integrity"] == "UNAVAILABLE"
        assert client.get(f"/api/v1/research-jobs/{job}/result").json()["result"] == result.json()
        assert client.get("/api/v1/recovery/status").json()["stores"]["research"]["code"] == "ROOTS_OVERLAP"
        assert client.post("/api/v1/simulation/run", json={"frames": 4}).status_code == 503
    with ResearchJournal(research):
        assert child(root, "restore_unchecked")["states"] == ["MAY_HAVE_SENT"]


def test_cancel_timeout_replacement_and_stale_receipt(store, monkeypatch):
    venue = FixtureVenue()
    store.prepare(INTENT, order())
    submit(store, venue.send)
    assert reconcile_fixture(store, venue, ADDRESS, binding(venue))["reconciliation_fresh"]
    period = now() + timedelta(seconds=11)
    with monkeypatch.context() as clock:
        clock.setattr("app.recovery.venue_journal.now", lambda: period)
        assert not store.diagnostics()["reconciliation_fresh"]

    def timeout(oid):
        raise TimeoutError(oid)

    with pytest.raises(TimeoutError):
        cancel(store, venue, transport=timeout)
    with pytest.raises(PermissionError, match="replacement"):
        submit(store, venue.send, replaces=INTENT)
    assert store.snapshot()[0].transition.state == "CANCEL_MAY_HAVE_SENT"
    assert store.diagnostics()["cancel_uncertainty_count"] == 1
    assert venue.read()["calls"] == ["submit"]


@pytest.mark.parametrize("fault", ["different_id", "symlink_root", "relative", "owner"])
def test_trusted_root_and_expected_identity(root, monkeypatch, fault):
    journal = VenueIntentJournal(root, ACCOUNT).open(initialize=True)
    journal.close()
    target = root
    options = {}
    if fault == "different_id":
        options["journal_id"] = "d" * 32
    elif fault == "symlink_root":
        target = root.parent / "alias"
        target.symlink_to(root, target_is_directory=True)
    elif fault == "relative":
        target = root.relative_to(Path.cwd())
    elif fault == "owner":
        monkeypatch.setattr(files.os, "geteuid", lambda: -1)
    witness = (root / "head").read_bytes()
    with pytest.raises(VenueJournalError):
        VenueIntentJournal(target, ACCOUNT, **options).open(initialize=True)
    assert (root / "head").read_bytes() == witness


def test_cancel_requires_independent_identity_even_after_ack(store):
    venue = FixtureVenue()
    store.prepare(INTENT, order())
    submit(store, venue.send)
    venue.save(venue.read() | {"open": [row(oid=12, cloid=client_cloid("hamm-" + "a" * 20))]})
    with pytest.raises(InventoryError):
        cancel(store, venue)
    assert venue.read()["calls"] == ["submit"]
    assert store.snapshot()[0].transition.state == "ACKNOWLEDGED"
