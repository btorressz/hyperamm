"""Cross-store acceptance against real local backend and maintenance processes."""
import json
from pathlib import Path
import re
import signal

import pytest

from app.recovery import backup
from app.recovery.journal import ResearchJournal
from app.recovery.venue_journal import VenueIntentJournal
from app.research_replay.storage import HistoricalStorage, _filename
from phase192_process import ACCOUNT
from test_phase191_journal import child as research_process
from test_phase194_recovery import (
    JOURNAL, STATUS, checksums, cli, configure, fill_historical, fill_venue, generation,
    private, provision, seed, serve,
)


def test_restore_and_review_when_original_volume_is_missing(private):
    settings = configure(private, ("research",))
    seed(settings)
    with serve(settings, private / "active.log") as http:
        run = http.post("/api/v1/simulation/run", json={"frames": 4})
        assert run.is_success, run.text
        receipt_url = f"/api/v1/research-jobs/{run.headers['X-Research-Job-Id']}/result"
        receipt = http.get(receipt_url).json()

    source, seal = generation(settings)
    before = checksums(source)
    original = Path(settings.research_store_root)
    retired = private / "offline-volume"
    original.rename(retired)
    original_bytes = checksums(retired)

    parent = provision(private, "restore")
    result = cli(settings, "restore", source, parent)
    assert result.returncode == 0, result.stdout + result.stderr
    staged = parent / f"restore-{seal.manifest.backup_id}"
    review = settings.model_copy(update={"recovery_restore_root": str(staged)})
    with serve(review, private / "review.log") as http:
        assert http.get(STATUS).json()["state"] == "RESTORE_REVIEW_REQUIRED"
        assert http.get(receipt_url).json() == receipt
        assert http.post("/api/v1/risk/kill").json()["kill_switch_active"]
    assert not original.exists()
    assert checksums(retired) == original_bytes
    assert checksums(source) == checksums(staged) == before


def test_ordinary_startup_rejects_nested_storage_before_opening_owners(private):
    settings = configure(private, ("research", "venue"))
    seed(settings)
    research = Path(settings.research_store_root)
    historical = provision(research, "historical")
    mixed = settings.model_copy(update={"historical_replay_root": str(historical)})
    before = checksums(research)
    with serve(mixed, private / "overlap.log") as http:
        report = http.get(STATUS).json()
        assert report["stores"]["research"]["code"] == "ROOTS_OVERLAP"
        assert report["stores"]["historical"]["code"] == "ROOTS_OVERLAP"
        assert report["stores"]["venue"]["state"] == "QUARANTINED"
        assert http.post("/api/v1/simulation/run", json={"frames": 4}).status_code == 503
        assert http.get("/api/v1/historical-replay/datasets").status_code == 503
    assert checksums(research) == before


def test_recovered_catalog_cannot_open_remote_metadata_transport(private):
    settings = configure(private, ("research",))
    seed(settings)
    source, seal = generation(settings)
    parent = provision(private, "restore")
    result = cli(settings, "restore", source, parent)
    assert result.returncode == 0, result.stdout + result.stderr
    staged = parent / f"restore-{seal.manifest.backup_id}"
    review = settings.model_copy(update={"recovery_restore_root": str(staged), "market_universe_enabled": True})
    # The subprocess exits with 90 if any SDK transport is constructed.
    before = checksums(staged)
    with serve(review, private / "review.log", crash_during_review_cleanup=True) as http:
        catalog = http.get("/api/v1/research-markets")
        assert catalog.status_code == 503
        assert catalog.json() == {"detail": "Research market catalog unavailable in recovery review"}
        for path in ("namespaces", "markets", "metadata?instrument_name=BTC"):
            scoped = http.get(f"/api/v1/market-universe/{path}")
            assert scoped.is_success and scoped.headers["Cache-Control"] == "no-store"
            assert scoped.json()["status"] == "UNAVAILABLE" and scoped.json()["error"] == "DISABLED"
            assert scoped.json()["generation"] is None
        assert http.get("/api/v1/health").json()["recovery_read_only"] is True
        assert http.post("/api/v1/risk/kill").json()["kill_switch_active"]
    with backup.lease(staged), backup.lease(staged / "research"):
        assert checksums(staged) == before
    with serve(review, private / "restart.log") as http:
        assert http.get(STATUS).json()["state"] == "RESTORE_REVIEW_REQUIRED"


def successful_cli(settings, *args):
    response = cli(settings, *args)
    assert response.returncode == 0, response.stdout + response.stderr
    return json.loads(response.stdout)


def process_resources(log):
    pid = int(re.search(r"Started server process \[(\d+)\]", log.read_text())[1])
    process = Path(f"/proc/{pid}")
    return process, {"descriptors": len(list((process / "fd").iterdir())),
                     "threads": len(list((process / "task").iterdir()))}


def test_three_store_acceptance_with_multiple_research_engines(private, monkeypatch):
    settings = configure(private)
    roots = backup.configured(settings)
    venue = fill_venue(roots["venue"])
    vault = fill_historical(roots["historical"])
    monkeypatch.setenv("RECOVERY_BACKUP_ROOT", settings.recovery_backup_root)
    first_session, results = research_process(roots["research"], "complete", roots["historical"])
    assert len(results) == 5
    datasets = {key: vault.read(key) for key in vault.list_ids()}
    assert len(datasets) == 3 and len(datasets["BTC-capture"].gaps) == 1
    assert successful_cli(settings, "preflight")["state"] == "INSPECTED"

    log = private / "ordinary.log"
    with serve(settings, log) as http:
        process, active_resources = process_resources(log)
        assert http.get(STATUS).json()["stores"]["research"]["counts"]["jobs"] == 5
        assert json.loads(cli(settings, "backup").stdout)["code"] == "OWNER_BUSY"
        assert http.get("/api/v1/health").json()["redis"]["status"] == "DEGRADED"
    assert not process.exists()
    original = {domain: checksums(path) for domain, path in roots.items()}
    captured = successful_cli(settings, "backup")
    source = Path(settings.recovery_backup_root) / captured["generation"]
    assert successful_cli(settings, "verify", source) == captured
    destination = provision(private, "restored")
    restored = successful_cli(settings, "restore", source, destination)
    staged = destination / restored["generation"]
    assert checksums(source) == checksums(staged)
    assert {key: HistoricalStorage(staged / "historical").read(key) for key in datasets} == datasets
    rehearse = successful_cli(settings, "rehearse", source, provision(private, "rehearsal"),
                              "--target-version", captured["application_version"])
    assert rehearse["state"] == "COMPATIBLE_COPY_VERIFIED" and rehearse["migrations"] == []

    review = settings.model_copy(update={"recovery_restore_root": str(staged)})
    log = private / "review.log"
    with serve(review, log) as http:
        process, review_resources = process_resources(log)
        report = http.get(STATUS).json()
        assert report["mode"] == "RECOVERED_READ_ONLY" and report["signed_testnet"] == "BLOCKED"
        assert report["stores"]["venue"]["state"] == "QUARANTINED"
        assert all(venue[key] == value for key, value in report["stores"]["venue"]["counts"].items())
        jobs = http.get("/api/v1/research-jobs").json()["jobs"]
        operations = {job["operation"] for job in jobs}
        assert operations == {"run_scenario", "run_generalized_paper", "replay_history", "run_portfolio_research"}
        for job in jobs:
            assert job["state"] == "COMPLETED"
            receipt = http.get(f"/api/v1/research-jobs/{job['job_id']}/result").json()
            assert receipt["result"] == results[job["job_id"]]
            assert receipt["job"]["receipt"] == job["receipt"]
        for path in ("strategy/start", "risk/resume", "historical-replay/run", "generalized-paper/run"):
            assert http.post(f"/api/v1/{path}", json={}).status_code == 403
        assert http.post("/api/v1/risk/kill").json()["kill_switch_active"]
    assert not process.exists()
    assert original == {domain: checksums(path) for domain, path in roots.items()}
    assert checksums(source) == checksums(staged)

    owner = VenueIntentJournal(roots["venue"], ACCOUNT, journal_id=JOURNAL).open()
    try:
        owner.advance_local("e" * 32, "UNKNOWN")
    finally:
        owner.close()
    newer = checksums(roots["venue"])
    rolled = successful_cli(settings, "rollback-review", source, provision(private, "rollback"))
    assert rolled["reason"] == "CURRENT_VENUE_HEAD_DIFFERS" and rolled["venue_state"] == "BLOCKED"
    assert rolled["current_venue_sequence"] > rolled["backup_venue_sequence"]
    assert checksums(roots["venue"]) == newer

    old_body = roots["historical"] / _filename("BTC-capture")
    old_body.rename(private / "offline-dataset.json")
    next_session, _, reread = research_process(roots["research"], "restore", roots["historical"])
    assert next_session[0] != first_session[0] and next_session[1] != first_session[1]
    assert reread == results
    print("PHASE195_EVIDENCE " + json.dumps({
        "resources": {"ordinary": active_resources, "recovered": review_resources, "processes_exited": True},
        "files": checksums(staged), "stores": captured["stores"],
        "results": {job["operation"] + ":" + job["job_id"]: job["receipt"]["result_fingerprint"] for job in jobs},
        "rollback_sequences": [rolled["backup_venue_sequence"], rolled["current_venue_sequence"]],
    }, sort_keys=True))


@pytest.mark.parametrize("action,boundary,publication", [
    ("backup", "before-leases", "none"),
    ("backup", "partial-leases", "none"),
    ("backup", "during-inventory", "none"),
    ("backup", "after-publish", "verified"),
    ("verify", "during-verification", "none"),
    ("restore", "during-staged-validation", "hidden"),
    ("rollback-review", "during-rollback-comparison", "verified"),
])
def test_maintenance_crash_preserves_three_store_owners(private, action, boundary, publication):
    settings = configure(private)
    roots = backup.configured(settings)
    seed(settings)
    source, _ = generation(settings)
    originals = {domain: checksums(root) for domain, root in roots.items()}
    retained = checksums(source)
    parent = source.parent
    args = [action]
    if action != "backup":
        args.append(source)
    if action in {"restore", "rollback-review"}:
        parent = provision(private, "destination")
        args.append(parent)

    before = set(parent.iterdir())
    killed = cli(settings, *args, fault=boundary)
    assert killed.returncode == -signal.SIGKILL, killed.stdout + killed.stderr
    assert successful_cli(settings, "verify", source)["state"] == "VERIFIED"
    entries = set(parent.iterdir()) - before
    if publication == "none":
        assert not entries
    elif publication == "hidden":
        stage, = entries
        assert stage.name.startswith(".stage-restore-")
        assert cli(settings, "verify", stage).returncode != 0
    else:
        published, = entries
        assert successful_cli(settings, "verify", published)["state"] == "VERIFIED"
        assert all(checksums(published / domain) == checksums(source / domain) for domain in roots)
    assert successful_cli(settings, "backup")["state"] == "VERIFIED"
    assert checksums(source) == retained
    assert {domain: checksums(root) for domain, root in roots.items()} == originals


@pytest.mark.parametrize("boundary,states,stages", [
    ("before_prepared", [], 0),
    ("validated", ["INTERRUPTED"], 0),
    ("after_body_fsync", ["INTERRUPTED"], 1),
    ("recovery_read", ["COMPLETED"], 0),
    ("shutdown_checkpoint", ["COMPLETED"], 0),
])
def test_research_fault_boundaries_preserve_only_verified_completion(private, boundary, states, stages):
    settings = configure(private)
    roots = backup.configured(settings)
    seed(settings)
    other_stores = {domain: checksums(roots[domain]) for domain in ("venue", "historical")}
    if boundary == "recovery_read":
        research_process(roots["research"], "after_commit", killed=True)
        _, _, verified = research_process(roots["research"], "restore")
        assert len(verified) == 1
    research_process(roots["research"], boundary, killed=True)
    assert len(list(roots["research"].glob(".stage-*"))) == stages
    _, report, results = research_process(roots["research"], "restore")
    assert [job["state"] for job in report["jobs"]] == states
    assert report["unindexed_files"] == stages
    if boundary == "recovery_read":
        assert results == verified
    else:
        assert len(results) == int(boundary == "shutdown_checkpoint")
    with ResearchJournal(roots["research"]) as owner:
        assert owner.ready
    assert {domain: checksums(roots[domain]) for domain in other_stores} == other_stores
