"""Research-only journal failure boundaries."""
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app, settings
from app.recovery.journal import ResearchJournal
from test_redis_infrastructure import infrastructure

JOBS = "/api/v1/research-jobs"


@pytest.fixture
def root():
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
        yield Path(directory)


def test_accepted_body_and_chain(root, monkeypatch):
    monkeypatch.setattr(settings, "research_store_root", str(root))
    with TestClient(app) as client:
        responses = [client.post("/api/v1/simulation/run", json={"frames": 4}) for _ in range(2)]
        assert all(r.status_code == 200 for r in responses)
        ids = [r.headers["X-Research-Job-Id"] for r in responses]
        assert ids[0] != ids[1]
    with TestClient(app) as client:
        for job, response in zip(ids, responses):
            detail = client.get(f"{JOBS}/{job}").json()
            assert detail["revision"] == 3 and detail["state"] == "COMPLETED"
            assert detail["receipt"]["authority"] == "NONE"
            restored = client.get(f"{JOBS}/{job}/result")
            assert restored.headers["cache-control"] == "no-store"
            assert restored.json()["result"] == response.json()
        assert client.get(f"{JOBS}/BAD").status_code in (404, 422)
        assert client.post(JOBS, json=detail).status_code == 405


def test_single_owner(root):
    with ResearchJournal(root):
        with pytest.raises(BlockingIOError):
            with ResearchJournal(root):
                pytest.fail("second owner")


def test_operations(root, tmp_path, monkeypatch):
    from phase172_fixtures import request_for as run
    from phase173_fixtures import request_for as analyze
    from phase174_fixtures import request_for as stress
    from test_phase175_terminal import terminal_request
    from test_phase165c2_integration import body
    from test_phase14_research_vault import proposal
    from test_phase10_api import OPTIMIZE_PAYLOAD
    from test_phase146_research_markets import demo
    from app.research_replay.storage import HistoricalStorage
    vault = tmp_path / "vault"
    vault.mkdir(mode=0o700)
    comparison = body(HistoricalStorage(vault), tmp_path)
    config = proposal().model_dump(mode="json")
    requests = {
        "simulation/run": dict(scenario="QUIET", frames=4, include_comparison_provenance=True, research=config),
        "simulation/optimize": dict(OPTIMIZE_PAYLOAD, research=config),
        "research-vault/compare": dict(scenario="QUIET", frames=4, baseline=config, custom=config),
        "historical-replay/run": comparison["historical"],
        "research-comparison/scenario-historical": comparison,
        **{"portfolio-research/" + name: builder().model_dump(mode="json") for name, builder in
           [("run", run), ("analyze", analyze), ("stress", stress), ("terminal", terminal_request)]},
    }

    async def resolve(market):
        return demo(market)

    monkeypatch.setattr(settings, "research_store_root", str(root))
    monkeypatch.setattr(settings, "historical_replay_root", str(vault))
    with TestClient(app) as client:
        monkeypatch.setattr(app.state.research_market_catalog, "resolve", resolve)
        responses = {name: client.post("/api/v1/" + name, json=data) for name, data in requests.items()}
        assert not {k: r.text[:200] for k, r in responses.items() if r.status_code != 200}
        # Swap a well-formed source identity while keeping the accepted request.
        from app.recovery.receipts import identities
        import json
        wires = {w["operation"]: w for w in (json.loads(f.read_bytes()) for f in root.glob("*.json"))}
        wire = wires["replay_history"]
        wire["result"]["provenance"]["source_fingerprint"] = "1" * 64
        with pytest.raises(ValueError):
            identities("replay_history", wire["inputs"], wire["result"])
        wire = wires["optimize"]
        wire["result"]["baseline"]["training_score"] = "1111"
        with pytest.raises(ValueError):
            identities("optimize", wire["inputs"], wire["result"])
    with TestClient(app) as client:
        for name, response in responses.items():
            job = response.headers["X-Research-Job-Id"]
            assert client.get(f"{JOBS}/{job}/result").json()["result"] == response.json(), name


def child(root, boundary, vault=None, killed=False):
    import json
    import signal
    import subprocess
    import sys
    env = dict(os.environ, RESEARCH_STORE_ROOT=str(root), MARKET_DATA_MODE="DEMO",
               EXECUTION_MODE="PAPER", ENABLE_HYPERLIQUID_TESTNET_ORDERS="false",
               REDIS_ENABLED="false", PYTHONPATH=str(Path.cwd()))
    if vault:
        env["HISTORICAL_REPLAY_ROOT"] = str(vault)
    proc = subprocess.run([sys.executable, str(Path(__file__).with_name("phase191_process.py")), boundary],
                          capture_output=True, env=env, text=True, timeout=90)
    if boundary == "locked":
        assert proc.returncode and "BlockingIOError" in proc.stderr
    elif killed:
        assert proc.returncode == -signal.SIGKILL, proc.stderr
    else:
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)


@pytest.mark.parametrize("boundary,state,orphans", [
    ("prepared", "CANCELED", 0),
    ("computing", "INTERRUPTED", 0),
    ("before_link", "INTERRUPTED", 0),
    ("after_link", "INTERRUPTED", 1),
    ("after_commit", "COMPLETED", 0),
    ("full", "INTERRUPTED", 0),
])
def test_crash_windows(root, boundary, state, orphans):
    child(root, boundary, killed=boundary != "full")
    _, report, bodies = child(root, "restore")
    assert report["unindexed_files"] == orphans
    assert [j["state"] for j in report["jobs"]] == [state]
    assert bool(bodies) == (state == "COMPLETED")


def test_actual_process_replacement(root, tmp_path):
    from decimal import Decimal
    vault = tmp_path / "vault"
    vault.mkdir(mode=0o700)
    old, results = child(root, "complete", vault)
    source = next(vault.glob("*.json"))
    source.rename(tmp_path / "retained-offline.json")
    new, report, restored = child(root, "restore", vault)
    assert old[0] != new[0] and old[1] != new[1]
    assert len(results) == 5 and results == restored
    for row in report["jobs"]:
        body = restored[row["job_id"]]
        receipt = row["receipt"]
        if row["operation"] == "run_generalized_paper":
            assert receipt["catalog_fingerprint"] == body["admission"]["binding"]["catalog_fingerprint"]
            assert receipt["result_fingerprint"] == body["result_fingerprint"]
        if row["operation"] == "replay_history":
            assert len(body["segments"]) == 2
            assert receipt["source_fingerprint"] == body["provenance"]["source_fingerprint"]
        if row["operation"] == "run_portfolio_research":
            assert body["selected_markets"] == ["BTC", "ETH", "SOL"]
            total = Decimal(body["unallocated_reserve_quote"])
            pnl = Decimal(0)
            for leg in body["markets"]:
                vault = leg["vault"]
                net = Decimal(vault["net_pnl_quote"])
                assert Decimal(vault["equity_quote"]) == Decimal(vault["initial_equity_quote"]) + net
                total += Decimal(vault["equity_quote"])
                pnl += net
            assert total == Decimal("100000") + pnl
    with ResearchJournal(root):
        child(root, "locked")
    next(root.glob("*.json")).write_bytes(b"corrupt")
    _, report, restored = child(root, "restore")
    assert len(restored) == 4 and sum(j["state"] == "UNVERIFIABLE" for j in report["jobs"]) == 1


@pytest.mark.parametrize("fault", ["relative", "world", "ancestor", "symlink", "foreign", "unknown", "db_mode"])
def test_storage_boundary(root, fault, monkeypatch):
    from types import SimpleNamespace
    from app.recovery import files
    path = root
    if fault == "relative":
        path = Path(root.name)
    if fault == "world":
        root.chmod(0o777)
    if fault == "ancestor":
        root.chmod(0o770)
        path = root / "private"
        path.mkdir(mode=0o700)
    if fault == "symlink":
        path = root / "other"
        path.symlink_to(root)
    if fault == "foreign":
        with pytest.raises(ValueError):
            files.checked(SimpleNamespace(st_mode=0o100600, st_uid=os.geteuid()+1))
        return
    if fault == "unknown":
        (root / "unexpected").touch(mode=0o600)
    if fault == "db_mode":
        with ResearchJournal(root):
            pass
        (root / files.DB).chmod(0o644)
    with pytest.raises((OSError, ValueError)):
        with ResearchJournal(path):
            pytest.fail("unsafe directory accepted")


def accepted(root, monkeypatch):
    monkeypatch.setattr(settings, "research_store_root", str(root))
    with TestClient(app) as client:
        r = client.post("/api/v1/simulation/run", json={"frames": 4})
        assert r.status_code == 200
        return r.headers["X-Research-Job-Id"]


@pytest.mark.parametrize("fault", ["missing", "truncated", "changed", "symlink", "swapped"])
def test_withdraw_before_financial_read(root, fault, monkeypatch):
    accepted(root, monkeypatch)
    with TestClient(app) as client:
        first = client.get(JOBS).json()["jobs"][0]
        url = f"{JOBS}/{first['job_id']}/result"
        body = next(root.glob("*.json"))
        if fault == "missing":
            body.unlink()
        elif fault == "truncated":
            body.write_bytes(body.read_bytes()[:-1])
        elif fault == "changed":
            body.write_bytes(b"!" + body.read_bytes()[1:])
        elif fault == "symlink":
            body.unlink()
            body.symlink_to(root / "head")
        else:
            client.post("/api/v1/simulation/run", json={"frames": 5})
            body.write_bytes(next(p for p in root.glob("*.json") if p != body).read_bytes())
        result = client.get(url)
        assert result.status_code == 409 and result.json() == {"code": "RECEIPT_UNVERIFIABLE"}
        assert client.get(url.removesuffix("/result")).json()["revision"] == 4


@pytest.mark.parametrize("fault", ["db", "missing", "foreign", "future", "hole", "extra", "rollback", "bad_wal"])
def test_schema_or_chain_damage_blocks_admission(root, monkeypatch, fault):
    import sqlite3
    accepted(root, monkeypatch)
    db = root / "research.sqlite"
    if fault == "db":
        db.write_bytes(b"foreign" * 600)
    elif fault == "missing":
        db.unlink()
    elif fault == "bad_wal":
        wal = root / "research.sqlite-wal"
        wal.touch(mode=0o600)
        wal.write_bytes(b"invalid")
    else:
        connection = sqlite3.connect(db)
        with connection:
            connection.execute({"foreign": "PRAGMA application_id=1", "future": "PRAGMA user_version=2",
                                "hole": "DELETE FROM events WHERE revision=2", "extra": "CREATE TABLE bad(i)",
                                "rollback": "DELETE FROM events WHERE revision=3"}[fault])
        connection.close()
    with TestClient(app) as client:
        assert client.get(JOBS).status_code == 503
        response = client.post("/api/v1/simulation/run", json={"frames": 4})
        assert response.status_code == 503 and str(root) not in response.text
        assert client.get("/api/v1/health").status_code == 200


@pytest.mark.parametrize("loss", ["missing", "corrupt"])
def test_lost_uncheckpointed_wal_is_not_empty_history(root, loss):
    import sqlite3
    child(root, "after_commit", killed=True)
    wal = root / "research.sqlite-wal"
    if loss == "missing":
        wal.unlink()
    else:
        wal.write_bytes(wal.read_bytes()[:64])
    with pytest.raises((ValueError, sqlite3.Error)):
        with ResearchJournal(root):
            pytest.fail("lost WAL trusted")


def test_stages_no_clobber_and_content_bounds(root, monkeypatch):
    from app.recovery import files
    accepted(root, monkeypatch)
    stage = root / (".stage-" + "a"*32)
    stage.touch(mode=0o600)
    with ResearchJournal(root) as journal:
        assert journal.orphans == 1
        body = next(root.glob("*.json"))
        original = body.read_bytes()
        with pytest.raises(FileExistsError):
            files.publish(journal.fd, body.name, b"cannot replace")
        assert body.read_bytes() == original
        with pytest.raises(ValueError):
            files.publish(journal.fd, "../bad", b"x")
        with pytest.raises(ValueError):
            files.publish(journal.fd, body.name, b"x" * (files.MAX_BODY+1))


def test_sql_lock_and_explicit_unavailable(root, monkeypatch):
    import sqlite3
    monkeypatch.setattr(settings, "research_store_root", str(root))
    with TestClient(app) as client:
        other = sqlite3.connect(root / "research.sqlite")
        other.execute("BEGIN IMMEDIATE")
        try:
            r = client.post("/api/v1/simulation/run", json={"frames": 4})
            assert r.status_code == 503 and "Redis" not in r.text
            assert not client.get(JOBS).json()["jobs"]
        finally:
            other.close()
        assert client.post("/api/v1/simulation/run", json={"frames": 4}).status_code == 200


@pytest.mark.parametrize("field", ["job_id", "operation", "inputs", "version", "finance", "model", "authority"])
def test_even_valid_json_requires_typed_binding(root, monkeypatch, field):
    import json
    from app.recovery.receipts import verify, canonical_json
    job = accepted(root, monkeypatch)
    with ResearchJournal(root) as journal:
        event = journal.lookup(job)[0]
        wire = json.loads(next(root.glob("*.json")).read_bytes())
        if field == "finance":
            wire["result"]["metrics"]["ending_equity"] = "111"
        elif field == "model":
            wire["result"]["metrics"] = {}
        elif field == "authority":
            wire["result"]["execution_eligible"] = True
        elif field == "inputs":
            wire["inputs"]["frames"] += 1
        else:
            wire[field] = "forged"
        with pytest.raises(ValueError):
            verify(event, canonical_json(wire).encode())
        with pytest.raises(ValueError):
            journal._append(event)


def test_provenance_cannot_leak_secrets(root, monkeypatch):
    from test_phase10_api import OPTIMIZE_PAYLOAD
    monkeypatch.setattr(settings, "research_store_root", str(root))
    with TestClient(app) as client:
        for data in [{"private_key": "fixture"}, "Bearer fixture", "/home/operator/private", "https://example.invalid"]:
            client.post("/api/v1/simulation/optimize",
                        json=dict(OPTIMIZE_PAYLOAD, strategy_grid={"levels_per_side": [data]}))
        assert not client.get(JOBS).json()["jobs"]
        assert not list(root.glob("*.json"))


def test_worker_failure_replay_requires_new_id(root, monkeypatch):
    from app.simulation.service import SimulationService
    monkeypatch.setattr(settings, "research_store_root", str(root))
    with TestClient(app) as client:
        async def failure(*args, **kwargs):
            raise ValueError("fixture")
        with monkeypatch.context() as patch:
            patch.setattr(SimulationService, "run_scenario", failure)
            assert client.post("/api/v1/simulation/run", json={"frames": 4}).status_code == 422
        interrupted = client.get(JOBS).json()["jobs"][0]
        assert interrupted["state"] == "INTERRUPTED"
        client.post("/api/v1/simulation/run", json={"frames": 4})
        new, prior = client.get(JOBS).json()["jobs"]
        assert new["state"] == "COMPLETED" and prior["state"] == "REPLAYABLE"
        assert prior["job_id"] == interrupted["job_id"] != new["job_id"]
        assert client.get(f"{JOBS}/{prior['job_id']}/result").status_code == 409


@pytest.mark.parametrize("redis", [False, True])
async def test_disconnected_worker_drains_on_shutdown(root, monkeypatch, infrastructure, redis):
    import asyncio
    from threading import Event
    import httpx
    from app.infrastructure.research import CoordinatedSimulationExecutor
    from app.simulation.service import SimulationService

    loop = asyncio.get_running_loop()
    started, release = asyncio.Event(), Event()
    infra, server = infrastructure
    original = SimulationService.run_scenario

    async def held(self, **inputs):
        loop.call_soon_threadsafe(started.set)
        assert release.wait(12)
        return await original(self, **inputs)

    monkeypatch.setattr(settings, "research_store_root", str(root))
    monkeypatch.setattr(SimulationService, "run_scenario", held)
    async with app.router.lifespan_context(app):
        if redis:
            app.state.simulation_executor = CoordinatedSimulationExecutor(
                app.state.simulation_executor, infra, lambda: ("process", "session"))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client:
            url = "/api/v1/simulation/run"
            first = asyncio.create_task(client.post(url, json={"frames": 4}))
            try:
                await asyncio.wait_for(started.wait(), 5)
                first.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await first
                assert (await client.post(url, json={"frames": 4})).status_code == 429
                if redis:
                    server.connected = False
                    assert (await client.post(url, json={"frames": 4})).status_code == 503
                assert (await client.get(JOBS)).json()["jobs"][0]["state"] == "RUNNING"
                assert (await client.get("/api/v1/health")).status_code == 200
            finally:
                release.set()
    with ResearchJournal(root) as journal:
        assert [e.state for e in journal.recent(2)] == ["COMPLETED"]
    server.connected = True


def test_incomplete_input_and_local_boundary(root, monkeypatch):
    monkeypatch.setattr(settings, "research_store_root", str(root))
    with TestClient(app) as client:
        for query in ("?limit=26", "?offset=256"):
            assert client.get(JOBS + query).status_code == 422
        assert client.get(JOBS, headers={"Origin": "https://example.org"}).status_code == 403
        assert client.get(JOBS + "/" + "0"*32).status_code == 404
        for extra in ("authority", "execution_eligible", "job_id", "private_key", "account_fingerprint"):
            assert client.post("/api/v1/simulation/run", json={extra: "forged"}).status_code == 422
        assert not client.get(JOBS).json()["jobs"]


async def test_cancel_before_submission_records_nothing(root):
    import asyncio
    from app.simulation.executor import SimulationExecutor
    with ResearchJournal(root) as journal:
        worker = SimulationExecutor()
        worker.journal = journal
        task = asyncio.create_task(worker.execute("run_scenario"))
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await worker.shutdown()
        assert not journal.recent(1)


def test_future_transition_and_unpublished_pointer(root, monkeypatch):
    from datetime import timedelta
    from app.recovery.journal import now, ResearchJobTransition, ResearchReceiptPointer
    binding = dict(job_id="a"*32, operation="run_scenario", request_fingerprint="b"*64)
    with ResearchJournal(root) as journal:
        with pytest.raises(ValueError):
            journal._append(ResearchJobTransition(**binding, revision=1, state="PREPARED",
                                                  recorded_at=now()+timedelta(days=1)))
        prepared = journal._append(ResearchJobTransition(**binding, revision=1, state="PREPARED", recorded_at=now()))
        running = journal._transition(prepared, "RUNNING")
        pointer = ResearchReceiptPointer(**binding, result_fingerprint="c"*64, receipt_id="d"*64,
                                         canonical_body_sha256="d"*64, receipt_size_bytes=10,
                                         accepted_at=now(), committed_at=now())
        with pytest.raises(FileNotFoundError):
            journal._transition(running, "COMPLETED", pointer)
        assert journal.recent(1) == [running]


def test_worker_cannot_publish_another_request(root, monkeypatch):
    from app.simulation.service import SimulationService
    original = SimulationService.run_scenario

    async def swapped(self, **inputs):
        inputs["frames"] += 1
        return await original(self, **inputs)

    monkeypatch.setattr(settings, "research_store_root", str(root))
    monkeypatch.setattr(SimulationService, "run_scenario", swapped)
    with TestClient(app) as client:
        r = client.post("/api/v1/simulation/run", json={"frames": 4})
        assert r.status_code == 503 and "X-Research-Job-Id" not in r.headers
        assert client.get(JOBS).json()["jobs"][0]["state"] == "UNVERIFIABLE"
        assert not list(root.glob("*.json"))
