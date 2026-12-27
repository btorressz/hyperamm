"""Recovery verify-by-reopening, owner boundaries and real process restart."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import errno
import json
import os
from pathlib import Path
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
from threading import Event
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.execution.venue_inventory import client_cloid
from app.main import app, settings as app_settings
from app.recovery import backup, status
from app.recovery.journal import ResearchJournal
from app.recovery.venue_journal import VenueIntentJournal
from app.recovery.venue_reconciliation import reconcile_fixture
from app.research_replay.storage import HistoricalStorage, _filename
from phase192_process import ACCOUNT, ADDRESS, INTENT, FixtureVenue, binding, cancel, order, row, submit
from test_phase193_vault_integrity import populate_legacy

ROOT = Path(__file__).resolve().parents[1]
PROCESS = ROOT / "tests" / "phase194_process.py"
STATUS = "/api/v1/recovery/status"
JOURNAL = "d" * 32


@pytest.fixture
def private():
    with tempfile.TemporaryDirectory(prefix=".phase194-", dir=ROOT) as directory:
        yield Path(directory)


def provision(parent, name):
    path = parent / name
    path.mkdir(mode=0o700)
    return path


def configure(parent, domains=backup.DOMAINS):
    names = {"research": "research_store_root", "venue": "venue_intent_store_root",
             "historical": "historical_replay_root"}
    return Settings(_env_file=None,
                    **{names[domain]: str(provision(parent, domain)) for domain in domains},
                    recovery_backup_root=str(provision(parent, "backups")),
                    venue_intent_account_fingerprint=ACCOUNT, venue_intent_journal_id=JOURNAL)


def fill_venue(path):
    owner = VenueIntentJournal(path, ACCOUNT, journal_id=JOURNAL).open(initialize=True)
    venue = FixtureVenue()
    try:
        owner.prepare(INTENT, order())
        submit(owner, venue.send)
        venue.save(venue.read() | {"open": [row(sz="0.008"), row(oid=15, cloid=None)]})
        reconcile_fixture(owner, venue, ADDRESS, binding(venue))
        # Cancel fencing requires fully matched current inventory.
        venue.save(venue.read() | {"open": [row(sz="0.008")]})
        reconcile_fixture(owner, venue, ADDRESS, binding(venue))
        cancel(owner, venue, transport=lambda oid: None)
        other_client = "hamm-" + "e" * 20
        other_intent = "e" * 32
        owner.prepare(other_intent, order(client_order_id=other_client, cloid=client_cloid(other_client)))
        owner.advance_local(other_intent, "MAY_HAVE_SENT")
        # Retain a newer unmanaged-inventory fact without mutating that inventory.
        venue.save(venue.read() | {"open": [row(sz="0.008"), row(oid=15, cloid=None)]})
        reconcile_fixture(owner, venue, ADDRESS, binding(venue))
        return owner.diagnostics()
    finally:
        owner.close()


def fill_historical(path):
    vault = HistoricalStorage(path)
    populate_legacy(vault)
    vault.upgrade_manifest("btc-capture")
    return vault


def seed(settings):
    for domain, builder in (("research", ResearchJournal), ("venue", fill_venue), ("historical", fill_historical)):
        if domain in (roots := backup.configured(settings)):
            if domain == "research":
                with builder(roots[domain]):
                    pass
            else:
                builder(roots[domain])


def generation(settings):
    seal = backup.create_backup(settings)
    return Path(settings.recovery_backup_root) / ("backup-" + seal.manifest.backup_id), seal


def checksums(root):
    return {str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file()}


def check_error(call, code):
    with pytest.raises(Exception) as error:
        call()
    assert backup.error_code(error.value) == code


@pytest.mark.parametrize("domains", [backup.DOMAINS, ("research",), ("venue",), ("historical",), ()])
def test_backup_scope_and_restore(private, domains):
    settings = configure(private, domains)
    seed(settings)
    inspected = status.preflight(settings)
    assert {name for name, result in inspected.items() if result["configured"]} == set(domains)
    if not domains:
        check_error(lambda: generation(settings), "NO_CONFIGURED_STORES")
        return
    source_hashes = {domain: checksums(path) for domain, path in backup.configured(settings).items()}
    source, seal = generation(settings)
    staging = provision(private, "staging")
    assert seal.manifest.scope == "ALL_CONFIGURED_STORES"
    assert seal.manifest.barrier == "EXCLUSIVE_STORE_LEASES"
    assert {s.domain for s in seal.manifest.stores} == set(domains)
    assert backup.stage_restore(source, staging, settings) == seal
    assert checksums(source) == checksums(staging / ("restore-" + seal.manifest.backup_id))
    for domain, path in backup.configured(settings).items():
        assert checksums(path) == source_hashes[domain]
        persisted = {name: digest for name, digest in source_hashes[domain].items()
                     if not name.endswith(("-wal", "-shm"))}
        assert checksums(source / domain) == persisted
    for path in source.rglob("*"):
        assert path.stat().st_mode & 0o777 == (0o700 if path.is_dir() else 0o600)
    check_error(lambda: backup.stage_restore(source, staging, settings), "RESTORE_DESTINATION_NOT_EMPTY")


@pytest.mark.parametrize("mutation,code", [
    ("manifest-digest", "EVIDENCE_INCONSISTENT"), ("manifest-added-field", "EVIDENCE_INCONSISTENT"),
    ("missing", "EVIDENCE_MISSING"), ("truncated", "EVIDENCE_INCONSISTENT"),
    ("changed", "BACKUP_FILE_HASH_MISMATCH"), ("extra", "UNEXPECTED_STORE_ENTRY"),
    ("missing-domain", "UNEXPECTED_GENERATION_ENTRY"),
    ("root-extra", "UNEXPECTED_GENERATION_ENTRY"), ("future", "BACKUP_VERSION_INCOMPATIBLE"),
    ("old-app", "APPLICATION_VERSION_INCOMPATIBLE"), ("future-app", "APPLICATION_VERSION_INCOMPATIBLE"),
    ("symlink", "EVIDENCE_INCONSISTENT"), ("unsafe-mode", "EVIDENCE_INCONSISTENT"),
    ("fifo", "EVIDENCE_INCONSISTENT"), ("hardlink", "EVIDENCE_INCONSISTENT"),
    ("secret", "UNEXPECTED_STORE_ENTRY"),
])
def test_declines_altered_generation(private, mutation, code):
    settings = configure(private, ("research",))
    seed(settings)
    root, _ = generation(settings)
    head = root / "research" / "head"
    manifest = root / backup.MANIFEST
    if mutation in ("manifest-digest", "manifest-added-field", "future", "old-app", "future-app", "truncated"):
        data = json.loads(manifest.read_bytes())
        if mutation == "manifest-digest":
            data["sha256"] = "a" * 64
        elif mutation == "manifest-added-field":
            data["credentials"] = "fixture"
        elif mutation == "future":
            data["manifest"]["contract_version"] = "phase194-backup-v2"
        elif mutation in ("old-app", "future-app"):
            data["manifest"]["application_version"] = "0.0.1" if mutation == "old-app" else "99.0.0"
        manifest.write_text("{" if mutation == "truncated" else json.dumps(data, sort_keys=True, separators=(",", ":")))
    elif mutation == "missing":
        head.unlink()
    elif mutation == "changed":
        head.write_bytes(b"1" * 64)
    elif mutation == "missing-domain":
        head.parent.rename(private / "detached-copy")
    elif mutation == "extra":
        (head.parent / "arbitrary.bin").touch(0o600)
    elif mutation == "root-extra":
        (root / "arbitrary.bin").touch(0o600)
    elif mutation == "symlink":
        head.unlink()
        head.symlink_to(Path(settings.research_store_root) / "head")
    elif mutation == "unsafe-mode":
        head.chmod(0o644)
    elif mutation == "fifo":
        head.unlink()
        os.mkfifo(head, 0o600)
    elif mutation == "hardlink":
        os.link(head, private / "linked")
    elif mutation == "secret":
        (head.parent / ".env").write_text("REDIS_URL=secret-fixture")
    destination = provision(private, "empty")
    check_error(lambda: backup.stage_restore(root, destination, settings), code)
    assert not list(destination.iterdir())


@pytest.mark.parametrize("domain,mutation,code", [
    ("research", "application_id", "SCHEMA_INCOMPATIBLE"),
    ("research", "user_version", "SCHEMA_INCOMPATIBLE"),
    ("venue", "application_id", "SCHEMA_INCOMPATIBLE"),
    ("venue", "user_version", "SCHEMA_INCOMPATIBLE"),
    ("research", "corrupt", "EVIDENCE_INCONSISTENT"),
    ("venue", "corrupt", "EVIDENCE_INCONSISTENT"),
    ("research", "head", "EVIDENCE_MISSING"),
    ("venue", "head", "EVIDENCE_MISSING"),
    ("venue", "damaged-wal", "EVIDENCE_INCONSISTENT"),
    ("venue", "missing-wal", "EVIDENCE_INCONSISTENT"),
    ("historical", "manifest", "HISTORICAL_BUNDLE_INCOMPLETE"),
    ("historical", "corrupt", "EVIDENCE_INCONSISTENT"),
])
def test_store_corruption_blocks_capture(private, domain, mutation, code):
    settings = configure(private, (domain,))
    seed(settings)
    root = backup.configured(settings)[domain]
    if domain == "historical":
        body = root / _filename("btc-capture")
        if mutation == "manifest":
            body.with_suffix(".manifest").unlink()
        else:
            body.write_bytes(body.read_bytes()[:-2])
    else:
        database = root / (domain + ".sqlite")
        wal = database.with_name(database.name + "-wal")
        if mutation == "corrupt":
            database.write_bytes(b"\0" * database.stat().st_size)
        elif mutation == "head":
            (root / "head").unlink()
        elif mutation == "damaged-wal":
            wal.touch(0o600)
            wal.write_bytes(b"not a valid WAL")
        elif mutation == "missing-wal":
            # Retain the witnessed newer chain but restore the older DB image.
            owner = VenueIntentJournal(root, ACCOUNT, journal_id=JOURNAL).open()
            owner.advance_local("e" * 32, "UNKNOWN")
            owner.resources.close()  # Deliberately skip checkpoint for this fixture.
            assert wal.stat().st_size > 0
            wal.unlink()
        else:
            with sqlite3.connect(database) as db:
                db.execute(f"PRAGMA {mutation}=99")
            db.close()
    check_error(lambda: generation(settings), code)
    assert not list(Path(settings.recovery_backup_root).iterdir())


@pytest.mark.parametrize("field,value", [
    ("venue_intent_journal_id", "c" * 32), ("venue_intent_account_fingerprint", "f" * 64),
])
def test_venue_binding_mismatch(private, field, value):
    settings = configure(private, ("venue",))
    seed(settings)
    source, _ = generation(settings)
    wrong = settings.model_copy(update={field: value})
    check_error(lambda: backup.stage_restore(source, provision(private, field), wrong), "EVIDENCE_INCONSISTENT")


def test_alias_nested_active_and_racing_owner(private, monkeypatch):
    settings = configure(private, ("research",))
    seed(settings)
    root = Path(settings.research_store_root)
    for target in (root, provision(root, "nested")):
        check_error(lambda: generation(settings.model_copy(update={"recovery_backup_root": str(target)})), "ROOTS_OVERLAP")
    (root / "nested").rmdir()
    with ResearchJournal(root):
        check_error(lambda: generation(settings), "OWNER_BUSY")

    entered, release = Event(), Event()
    copy = backup._copy

    def wait(*args):
        entered.set()
        assert release.wait(10)
        return copy(*args)

    monkeypatch.setattr(backup, "_copy", wait)
    with ThreadPoolExecutor() as executor:
        working = executor.submit(generation, settings)
        try:
            assert entered.wait(10)
            check_error(lambda: generation(settings), "OWNER_BUSY")
            with pytest.raises(BlockingIOError):
                ResearchJournal(root).open()
        finally:
            release.set()
        assert working.result(timeout=20)


@pytest.mark.parametrize("fault", ["full", "fsync", "capacity", "witness", "short-write", "scan-timeout"])
def test_failed_generation_retains_prior_backup(private, monkeypatch, fault):
    settings = configure(private, ("research",))
    seed(settings)
    source, _ = generation(settings)
    before = checksums(source)
    original = backup._copy
    stream = backup._stream

    class ShortWriter:
        def __init__(self, output):
            self.output = output

        def write(self, data):
            return self.output.write(data[:-1])

    def stream_with_short_write(fd, name, deadline, output=None, *, reserved_size=None):
        if output is not None:
            output = ShortWriter(output)
        return stream(fd, name, deadline, output, reserved_size=reserved_size)

    def fail_copy(*args):
        if fault == "full":
            raise OSError(errno.ENOSPC, "fixture")
        (Path(settings.research_store_root) / "head").write_bytes(b"1" * 64)
        return original(*args)

    with monkeypatch.context() as patch:
        if fault in {"full", "witness"}:
            patch.setattr(backup, "_copy", fail_copy)
        elif fault == "fsync":
            patch.setattr(backup, "_sync", lambda _: (_ for _ in ()).throw(OSError(errno.EIO, "fixture")))
        elif fault == "short-write":
            patch.setattr(backup, "_stream", stream_with_short_write)
        elif fault == "scan-timeout":
            patch.setattr(backup, "WORK_SECONDS", 0)
        else:
            patch.setattr(backup, "RESERVE_BYTES", 10**18)
        check_error(lambda: generation(settings), {
            "full": "FILESYSTEM_UNAVAILABLE", "fsync": "FILESYSTEM_UNAVAILABLE",
            "capacity": "DESTINATION_CAPACITY", "witness": "SOURCE_CHANGED",
            "short-write": "BACKUP_INVENTORY_MISMATCH", "scan-timeout": "SCAN_BUDGET_EXCEEDED",
        }[fault])
    assert checksums(source) == before
    assert len(list(source.parent.glob("backup-*"))) == 1
    assert bool(list(source.parent.glob(".stage-*"))) == (fault not in {"capacity", "scan-timeout"})
    with backup.verified_generation(source, settings):
        pass


def environment(settings):
    env = {**os.environ, "PYTHONPATH": str(ROOT), "MARKET_DATA_MODE": "DEMO", "EXECUTION_MODE": "PAPER",
           "ENABLE_HYPERLIQUID_TESTNET_ORDERS": "false", "REDIS_ENABLED": "true",
           "REDIS_REQUIRED": "false", "REDIS_RESEARCH_ENABLED": "false", "REDIS_OPERATION_TIMEOUT_SECONDS": ".1",
           "REDIS_URL": "redis://127.0.0.1:1/0", "CORS_ORIGINS": settings.cors_origins}
    for field in ("research_store_root", "venue_intent_store_root", "historical_replay_root",
                  "venue_intent_account_fingerprint", "venue_intent_journal_id", "recovery_backup_root",
                  "recovery_restore_root"):
        if getattr(settings, field) is not None:
            env[field.upper()] = getattr(settings, field)
        else:
            env.pop(field.upper(), None)
    return env


@contextmanager
def serve(settings, log, *, port_number=0, simulate_redis_failure=True, crash_during_review_cleanup=False):
    if not port_number:
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            port_number = port.getsockname()[1]
    env = environment(settings)
    if not simulate_redis_failure:
        env["REDIS_ENABLED"] = "false"
    with log.open("wb") as output, httpx.Client(base_url=f"http://127.0.0.1:{port_number}", timeout=25) as http:
        action = "serve:review-cleanup" if crash_during_review_cleanup else "serve"
        proc = subprocess.Popen([sys.executable, str(PROCESS), action, str(port_number)],
                                cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and proc.poll() is None:
                try:
                    if http.get("/api/v1/health", timeout=.4).is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.05)
            else:
                pytest.fail(log.read_text()[-6000:])
            yield http
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=25)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
                pytest.fail("backend drain exceeded fixture bound")
            if crash_during_review_cleanup:
                assert proc.returncode == -signal.SIGKILL, log.read_text()[-6000:]
            else:
                assert proc.returncode in (0, -signal.SIGTERM), log.read_text()[-6000:]
                assert "Application shutdown complete." in log.read_text(), log.read_text()[-6000:]


def cli(settings, *args, fault=None):
    command = [sys.executable, "-m", "app.recovery", *map(str, args)]
    if fault:
        command = [sys.executable, str(PROCESS), str(args[0]) + ":" + fault, *map(str, args[1:])]
    return subprocess.run(command, cwd=ROOT, env=environment(settings), capture_output=True, timeout=45, text=True)


def test_real_server_backup_restore_and_upgrade(private):
    settings = configure(private)
    roots = backup.configured(settings)
    venue = fill_venue(roots["venue"])
    vault = fill_historical(roots["historical"])
    before_data = {dataset: vault.read(dataset) for dataset in vault.list_ids()}
    assert venue["cancel_uncertainty_count"] == venue["unknown_exposure_count"] == venue["unmanaged_order_count"] == 1
    assert venue["pending_accounting_count"] >= 1
    with serve(settings, private / "original.log") as http:
        research = http.post("/api/v1/simulation/run", json={"frames": 4})
        assert research.is_success, research.text
        job = research.headers["X-Research-Job-Id"]
        url = f"/api/v1/research-jobs/{job}/result"
        receipt = http.get(url).json()
        assert receipt["result"] == research.json()
        assert http.get(STATUS).json()["stores"]["research"]["counts"]["jobs"] == 1
        assert http.get("/api/v1/health").json()["redis"]["status"] == "DEGRADED"
        assert json.loads(cli(settings, "backup").stdout)["code"] == "OWNER_BUSY"
    originals = {domain: checksums(path) for domain, path in roots.items()}
    captured = cli(settings, "backup")
    assert captured.returncode == 0, captured.stdout + captured.stderr
    identity = json.loads(captured.stdout)
    source = Path(settings.recovery_backup_root) / identity["generation"]
    restored = provision(private, "restored")
    result = cli(settings, "restore", source, restored)
    assert result.returncode == 0, result.stdout + result.stderr
    staged = restored / json.loads(result.stdout)["generation"]
    assert checksums(source) == checksums(staged)
    for domain, entries in originals.items():
        assert checksums(staged / domain) == {
            name: digest for name, digest in entries.items() if not name.endswith(("-wal", "-shm"))}
    staged_vault = HistoricalStorage(staged / "historical")
    assert {dataset: staged_vault.read(dataset) for dataset in staged_vault.list_ids()} == before_data
    recovered = settings.model_copy(update={"recovery_restore_root": str(staged)})
    with serve(recovered, private / "recovered.log") as http:
        reply = http.get(STATUS)
        assert reply.headers["cache-control"] == "no-store"
        report = reply.json()
        assert report["mode"] == "RECOVERED_READ_ONLY" and report["state"] == "RESTORE_REVIEW_REQUIRED"
        assert report["signed_testnet"] == "BLOCKED" and report["backup"]["state"] == "VERIFIED"
        actual = report["stores"]["venue"]
        assert actual["state"] == "QUARANTINED"
        for label in ("cancel_uncertainty_count", "unknown_exposure_count", "unmanaged_order_count",
                      "pending_accounting_count"):
            assert actual["counts"][label] == venue[label]
        assert http.get(url).json() == receipt
        assert http.get("/api/v1/historical-replay/datasets").json() == list(before_data)
        for action in ("simulation/run", "strategy/start", "risk/resume"):
            assert http.post("/api/v1/" + action, json={}).status_code == 403
        assert http.post("/api/v1/risk/kill").json()["kill_switch_active"]
        assert http.get(STATUS).json()["stores"]["research"]["counts"]["jobs"] == 1
        assert not any(secret in reply.text for secret in (str(private), ACCOUNT, ADDRESS, JOURNAL))
    assert checksums(source) == checksums(staged)
    assert {domain: checksums(path) for domain, path in roots.items()} == originals
    print("PHASE194_EVIDENCE " + json.dumps({
        "heads": {item["domain"]: [item["identity"], item["sequence"]] for item in identity["stores"]},
        "file_digests": checksums(staged), "receipt_fingerprint": receipt["job"]["receipt"]["result_fingerprint"],
    }, sort_keys=True))
    rehearsal = provision(private, "rehearsal")
    wrong = cli(settings, "rehearse", source, rehearsal, "--target-version", "9.0.0")
    assert json.loads(wrong.stdout)["code"] == "APPLICATION_VERSION_INCOMPATIBLE"
    good = cli(settings, "rehearse", source, rehearsal, "--target-version", identity["application_version"])
    assert json.loads(good.stdout)["state"] == "COMPATIBLE_COPY_VERIFIED"
    assert cli(settings, "rehearse", source, rehearsal, "--target-version", identity["application_version"]).returncode
    with backup.lease(roots["research"]), backup.lease(roots["venue"]), backup.lease(roots["historical"]):
        pass


@pytest.mark.parametrize("action,fault", [
    ("backup", "during-copy"), ("backup", "before-publish"), ("restore", "during-copy"),
    ("restore", "before-publish"), ("rehearse", "before-publish"),
])
def test_sigkill_retains_originals_and_hidden_stage(private, action, fault):
    settings = configure(private, ("historical",))
    seed(settings)
    source, seal = generation(settings)
    original = checksums(private / "historical")
    valid = checksums(source)
    args = [action]
    parent = source.parent
    if action != "backup":
        parent = provision(private, "destination")
        args.extend((source, parent))
    if action == "rehearse":
        args.extend(("--target-version", seal.manifest.application_version))
    completed = cli(settings, *args, fault=fault)
    assert completed.returncode == -signal.SIGKILL, completed.stdout + completed.stderr
    hidden, = parent.glob(".stage-*")
    assert cli(settings, "verify", hidden).returncode
    assert not list(parent.glob("restore-*")) and not list(parent.glob("rehearsal-*"))
    assert checksums(source) == valid and checksums(private / "historical") == original


def test_diagnostic_is_passive_and_kill_stays_responsive(private, monkeypatch):
    config = configure(private, ("research",))
    for name in ("research_store_root", "recovery_backup_root"):
        monkeypatch.setattr(app_settings, name, getattr(config, name))
    started, release = Event(), Event()
    from app.api import recovery
    scan = recovery.runtime_status

    def hold(*args):
        started.set()
        assert release.wait(10)
        return scan(*args)

    monkeypatch.setattr(recovery, "runtime_status", hold)
    with TestClient(app) as client, ThreadPoolExecutor() as executor:
        diagnostic = executor.submit(client.get, STATUS)
        try:
            assert started.wait(5)
            assert client.get("/api/v1/health").is_success
            assert client.post("/api/v1/risk/kill").json()["kill_switch_active"]
            assert client.post(STATUS, json={"path": str(private)}).status_code == 405
            assert client.get(STATUS, headers={"Origin": "https://remote.example"}).status_code == 403
            assert client.get(STATUS, headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403
        finally:
            release.set()
        assert diagnostic.result(timeout=10).json()["authority"] == "NONE"


def test_restore_busy_target_and_rollback_different_venue_head(private):
    settings = configure(private, ("venue",))
    seed(settings)
    source, seal = generation(settings)
    parent = provision(private, "review")
    with backup.lease(parent):
        check_error(lambda: backup.stage_restore(source, parent, settings), "OWNER_BUSY")
    root = Path(settings.venue_intent_store_root)
    owner = VenueIntentJournal(root, ACCOUNT, journal_id=JOURNAL).open()
    try:
        owner.advance_local("e" * 32, "UNKNOWN")
    finally:
        owner.close()
    before = checksums(root)
    result = cli(settings, "rollback-review", source, parent)
    payload = json.loads(result.stdout)
    assert payload["venue_state"] == "BLOCKED" and payload["reason"] == "CURRENT_VENUE_HEAD_DIFFERS"
    assert payload["current_venue_sequence"] > payload["backup_venue_sequence"]
    assert checksums(root) == before
    assert checksums(source) == checksums(parent / ("restore-" + seal.manifest.backup_id))


def test_checkpoint_failure_reports_unconfirmed_shutdown(private, monkeypatch, caplog):
    config = configure(private, ("research",))
    for name in ("research_store_root", "recovery_backup_root"):
        monkeypatch.setattr(app_settings, name, getattr(config, name))

    def failed_checkpoint(self):
        raise OSError(errno.EIO, "fixture checkpoint failure")

    with pytest.raises(OSError, match="fixture checkpoint failure"):
        with TestClient(app) as client:
            assert client.get("/api/v1/health").is_success
            monkeypatch.setattr(ResearchJournal, "_checkpoint", failed_checkpoint)
    assert "Backend shutdown unconfirmed" in caplog.text
    with backup.lease(Path(config.research_store_root)), backup.lease(Path(config.recovery_backup_root)):
        pass


def test_generation_cannot_be_opened_as_ordinary_store(private, monkeypatch):
    config = configure(private, ("research",))
    seed(config)
    source, _ = generation(config)
    pointed = config.model_copy(update={"research_store_root": str(source / "research")})
    check_error(lambda: backup.create_backup(pointed), "GENERATION_READ_ONLY")
    monkeypatch.setattr(app_settings, "research_store_root", pointed.research_store_root)
    before = checksums(source)
    with TestClient(app) as client:
        assert client.get(STATUS).json()["stores"]["research"]["code"] == "GENERATION_READ_ONLY"
        assert client.post("/api/v1/simulation/run", json={"frames": 4}).status_code == 503
    assert checksums(source) == before
