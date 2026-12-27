"""Real app lifespan in a disposable interpreter, with explicit fault boundaries."""
import errno
import json
import os
import signal
import sys

from fastapi.testclient import TestClient

from app.main import app, settings
from app.market_data.market_universe_discovery import MarketUniverseDiscovery, DiscoveryFailure
from app.recovery import files
from app.recovery import receipts
from app.recovery.journal import ResearchJournal
from app.simulation.engine import SimulationEngine
from app.simulation.service import SimulationService
from phase192_process import forbid_private_transport

boundary = sys.argv[1]
assert not settings.enable_hyperliquid_testnet_orders and settings.execution_mode == "PAPER"


def forbidden(*args, **kwargs):
    os._exit(90)


forbid_private_transport()


def kill(*args, **kwargs):
    os.kill(os.getpid(), signal.SIGKILL)


def provider(method, dex, deadline):
    if boundary == "restore":
        raise DiscoveryFailure("RATE_LIMITED")
    if method == "perpDexs":
        return [None, {"name": "xyz"}]
    return {"universe": [{"name": "xyz:GOLD" if dex else "DOGE", "szDecimals": 2}]}


def exchange(client, path, data):
    r = client.post("/api/v1/" + path, json=data)
    assert r.status_code == 200, (path, r.text[:200])
    return r.headers["X-Research-Job-Id"], r.json()


def run():
    if boundary == "locked":
        with ResearchJournal(settings.research_store_root):
            raise AssertionError
    if boundary == "prepared":
        ResearchJournal._transition = kill
    if boundary == "computing":
        SimulationService.run_scenario = kill
    if boundary == "before_prepared":
        ResearchJournal._append = kill
    if boundary == "validated":
        verify = receipts.verify

        def verify_then_kill(*args):
            verify(*args)
            kill()

        receipts.verify = verify_then_kill
    if boundary == "after_body_fsync":
        link = os.link

        def commit_body(stage, name, **kwargs):
            if name.endswith(".json"):
                kill()
            return link(stage, name, **kwargs)

        os.link = commit_body
    if boundary == "recovery_read":
        read = ResearchJournal._read_receipt

        def read_then_kill(*args, **kwargs):
            read(*args, **kwargs)
            kill()

        ResearchJournal._read_receipt = read_then_kill
    publish = files.publish

    def fault(fd, name, raw):
        if name.endswith(".json"):
            if boundary == "before_link":
                kill()
            if boundary == "full":
                raise OSError(errno.ENOSPC, "fixture")
        publish(fd, name, raw)
        if name.endswith(".json") and boundary == "after_link":
            kill()

    files.publish = fault
    if boundary == "restore":
        SimulationService.run_scenario = forbidden
        SimulationEngine.run = forbidden
    with TestClient(app) as client:
        state = app.state
        session = [state.runtime.terminal_service.process_id, state.runtime.terminal_service.session_id]
        if boundary == "restore":
            jobs = client.get("/api/v1/research-jobs").json()
            assert "jobs" in jobs, jobs
            values = {}
            for row in jobs["jobs"]:
                key = row["job_id"]
                response = client.get("/api/v1/research-jobs/" + key + "/result")
                if row["state"] == "COMPLETED":
                    assert response.status_code == 200
                    values[key] = response.json()["result"]
                else:
                    assert response.status_code == 409 and "result" not in response.json()
            if settings.historical_replay_root:
                prior = next(body for body in values.values() if body.get("replay_version"))
                failed = client.post("/api/v1/historical-replay/run", json=prior["request"])
                assert failed.status_code == 422 and failed.json() == {
                    "detail": {"integrity_status": "DATASET_MISSING"},
                }
            return [session, jobs, values]
        if boundary == "full":
            assert client.post("/api/v1/simulation/run", json={"frames": 4}).status_code == 503
            return None
        key, result = exchange(client, "simulation/run", {"frames": 4})
        if boundary == "after_commit":
            kill()
        if boundary == "shutdown_checkpoint":
            ResearchJournal._checkpoint = kill
            return None
        assert boundary == "complete"
        from test_phase182_generalized_paper import evidence, proposal_for
        from test_phase162_replay import capture, request_for
        from test_phase193_vault_integrity import with_identity
        from phase172_fixtures import request_for as portfolio
        from app.research_replay.storage import HistoricalStorage
        state.market_universe_discovery = MarketUniverseDiscovery(enabled=True, network="MAINNET", client=provider)
        values = {key: result}
        for record, price in [(evidence(), "0.1234"), (evidence(dex="xyz", name="GOLD"), "2500")]:
            data = proposal_for(record, price=price).model_dump(mode="json")
            admission = client.post("/api/v1/generalized-paper/eligibility", json=data).json()
            values.update([exchange(client, "generalized-paper/run", dict(data, expected=admission["binding"]))])
        replay = capture(times=(0, 1, 4, 5), gaps=((1, 4, "DISCONNECT"),), generations=[1, 1, 2, 2])
        stored = HistoricalStorage(settings.historical_replay_root).save(
            with_identity(replay, replay.dataset_id, "phase191-process-capture"))
        values.update([exchange(client, "historical-replay/run", request_for(stored).model_dump(mode="json"))])
        values.update([exchange(client, "portfolio-research/run", portfolio().model_dump(mode="json"))])
        return [session, values]


print(json.dumps(run()))
