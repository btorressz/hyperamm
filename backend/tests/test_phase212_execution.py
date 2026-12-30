"""Exercise the existing worker and journal through explicit portfolio submission."""
import asyncio
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

import pytest

from app.infrastructure.research import CoordinatedSimulationExecutor
from app.market_data import market_universe_discovery
from app.portfolio_research.execution import GeneralizedPortfolioExecutionResult
from app.recovery import backup, receipts
from app.simulation import executor as executor_module
from app.simulation.executor import ResearchBusyError
from app.simulation.models import stable_fingerprint
from app.simulation.service import SimulationService
from phase207_scoped_compatibility import compatibility_fixture
from phase212_portfolio_compatibility import capture
from test_phase191_journal import child
from test_phase194_recovery import configure, provision
from test_phase203_scoped_observations import clock, scoped  # noqa: F401
from test_phase210_generalized_preview import accepted, portfolio, portfolio_draft  # noqa: F401
from test_redis_infrastructure import infrastructure  # noqa: F401

RUN = "/portfolio-research/generalized/run"
OPERATION = "run_generalized_portfolio"


def request_for(preview):
    return {"config": preview.config.model_dump(mode="json"), "expected": preview.binding.model_dump(mode="json"),
            "evaluated_at": preview.model_dump(mode="json")["evaluated_at"]}


@pytest.mark.parametrize("changed,code", [
    ("configuration", "PREVIEW_BINDING_MISMATCH"), ("allocation", "PREVIEW_BINDING_MISMATCH"),
    ("valuation", "PREVIEW_BINDING_MISMATCH"), ("amm", "PREVIEW_BINDING_MISMATCH"),
    ("preview", "PREVIEW_BINDING_MISMATCH"), ("source", "SCOPED_BINDING_MISMATCH"),
    ("result", "CONFIGURATION_INVALID"), ("different_network", "CONFIGURATION_INVALID"),
])
async def test_run_rejects_edited_configuration_and_forged_wire_evidence(portfolio, changed, code):
    preview = await accepted(portfolio, await portfolio_draft(portfolio, (("", "BTC"), ("abc", "BTC"))))
    data = request_for(preview)
    if changed == "configuration":
        data["config"]["portfolio_id"] = "edited"
    elif changed == "allocation":
        data["config"]["allocations"][0]["amount"] = "30000"
    elif changed == "valuation":
        unit = data["config"]["partitions"][0]["unit"]
        data["config"]["reporting"] = {"reporting_unit": unit}
    elif changed == "amm":
        data["config"]["legs"][0]["assumptions"]["controls"]["amm_model"] = "CONCENTRATED"
    elif changed == "preview":
        data["expected"]["preview_fingerprint"] = "a" * 64
    elif changed == "source":
        data["expected"]["leg_source_fingerprints"][0] = "c" * 64
    elif changed == "result":
        data["result"] = {"completed": True}
    else:
        data["config"]["legs"][1]["identity"]["network"] = "TESTNET"
    response = await portfolio.client.post(RUN, json=data)
    assert response.status_code == (422 if code == "CONFIGURATION_INVALID" else 409), response.text
    assert response.json()["detail"]["code"] == code
    assert response.headers["cache-control"] == "no-store"
    assert not portfolio.executor._busy


@pytest.mark.parametrize("boundary", ["before_preflight", "during_preflight", "before_admission", "worker_start"])
async def test_expiry_rejects_the_whole_cohort_at_every_start_barrier(portfolio, monkeypatch, boundary):
    preview = await accepted(portfolio, await portfolio_draft(portfolio, (("", "BTC"), ("abc", "BTC")),
                                                              stagger_seconds=2))
    preflight, execute, compute = portfolio.executor.preflight, portfolio.executor.execute, executor_module._run
    expiry = preview.valid_until

    def expire():
        portfolio.clock.now = expiry

    if boundary == "before_preflight":
        expire()
    elif boundary == "during_preflight":
        async def finish_then_expire(compile_portfolio):
            result = await preflight(compile_portfolio)
            expire()
            return result
        monkeypatch.setattr(portfolio.executor, "preflight", finish_then_expire)
    elif boundary == "before_admission":
        async def admit_late(operation, **inputs):
            expire()
            return await execute(operation, **inputs)
        monkeypatch.setattr(portfolio.executor, "execute", admit_late)
    else:
        def start_late(operation, inputs):
            expire()
            return compute(operation, inputs)
        monkeypatch.setattr(executor_module, "_run", start_late)
    response = await portfolio.client.post(RUN, json=request_for(preview))
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "SCOPED_GENERATION_STALE"
    assert "X-Research-Job-Id" not in response.headers


@pytest.mark.parametrize("boundary", ["evicted", "retired_during_preflight"])
async def test_run_cannot_refresh_a_missing_or_retired_leg(portfolio, monkeypatch, boundary):
    preview = await accepted(portfolio, await portfolio_draft(portfolio, (("", "BTC"), ("abc", "BTC"))))
    retained = portfolio.discovery.scoped_namespace_evidence(
        preview.config.network, "", preview.legs[0].source.generation.generation_id,
    )
    if boundary == "evicted":
        monkeypatch.setattr(market_universe_discovery, "MAX_SCOPED_GENERATIONS", 1)
        await portfolio.market("xyz", "BTC")
    else:
        preflight = portfolio.executor.preflight

        async def retire_before_return(fn):
            result = await preflight(fn)
            portfolio.discovery.retire_scoped_namespace(retained, portfolio.clock.now)
            return result

        monkeypatch.setattr(portfolio.executor, "preflight", retire_before_return)
    before = tuple(portfolio.provider.calls)
    response = await portfolio.client.post(RUN, json=request_for(preview))
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "SCOPED_GENERATION_STALE"
    assert tuple(portfolio.provider.calls) == before


async def test_execution_order_budget_fails_before_preflight(portfolio, monkeypatch):
    draft = await portfolio_draft(portfolio)
    draft["clock"]["frame_count"] = 120
    controls = draft["legs"][0]["assumptions"]["controls"]
    liquidity = Decimal(controls["base_order_size"]) * 10
    controls.update(levels_per_side=5, total_liquidity=str(liquidity),
                    soft_inventory_limit_base=str(liquidity * 2), hard_inventory_limit_base=str(liquidity * 3))
    preview = await accepted(portfolio, draft)

    async def unexpected(*args):
        pytest.fail("execution workload should be checked before preflight")

    monkeypatch.setattr(portfolio.executor, "preflight", unexpected)
    response = await portfolio.client.post(RUN, json=request_for(preview))
    assert response.status_code == 413 and response.json()["detail"]["code"] == "WORKLOAD_TOO_LARGE"


@pytest.mark.parametrize("coordinated", [False, True])
async def test_cancellation_keeps_one_worker_until_real_compute_finishes(portfolio, infrastructure, monkeypatch, coordinated):
    local = portfolio.executor
    infra, _ = infrastructure
    worker = CoordinatedSimulationExecutor(local, infra, lambda: ("process", "session")) if coordinated else local
    portfolio.app.state.simulation_executor = worker
    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    loop = asyncio.get_running_loop()
    started, released, finished = asyncio.Event(), Event(), asyncio.Event()
    calls = []
    original = SimulationService.run_generalized_portfolio

    async def held(self, **inputs):
        calls.append(OPERATION)
        loop.call_soon_threadsafe(started.set)
        assert released.wait(10)
        try:
            return await original(self, **inputs)
        finally:
            loop.call_soon_threadsafe(finished.set)

    monkeypatch.setattr(SimulationService, OPERATION, held)
    canceled = asyncio.create_task(portfolio.client.post(RUN, json=request_for(preview)))
    try:
        await asyncio.wait_for(started.wait(), 8)
        canceled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await canceled
        for name in ("run_scenario", "run_generalized_paper", "run_portfolio_research", "replay_history"):
            with pytest.raises(ResearchBusyError):
                await worker.execute(name)
        competing = await portfolio.client.post(RUN, json=request_for(preview))
        assert competing.status_code == 429, competing.text
        assert calls == [OPERATION] and local._busy and not finished.is_set()
    finally:
        released.set()
        await asyncio.gather(canceled, return_exceptions=True)
        await worker.shutdown()
    assert finished.is_set() and not local._busy


async def test_shutdown_drains_preflight_and_prevents_new_worker_admission(portfolio, monkeypatch):
    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    loop = asyncio.get_running_loop()
    started, released = asyncio.Event(), Event()
    preflight = portfolio.executor.preflight

    async def delayed(fn):
        def held():
            loop.call_soon_threadsafe(started.set)
            assert released.wait(10)
            return fn()
        return await preflight(held)

    monkeypatch.setattr(portfolio.executor, "preflight", delayed)
    pending = asyncio.create_task(portfolio.client.post(RUN, json=request_for(preview)))
    try:
        await asyncio.wait_for(started.wait(), 8)
        shutdown = asyncio.create_task(portfolio.executor.shutdown())
        await asyncio.sleep(0)
        assert not shutdown.done()
    finally:
        released.set()
    await shutdown
    response = await pending
    assert response.status_code == 429 and "X-Research-Job-Id" not in response.headers


async def test_completed_compute_keeps_snapshot_after_retirement(portfolio, monkeypatch):
    from app.simulation.engine import SimulationEngine

    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    run_frames = SimulationEngine.run_frames

    def retire_on_first_frame(self, **inputs):
        session = run_frames(self, **inputs)

        async def frames():
            try:
                first = await anext(session)
                portfolio.clock.now = preview.valid_until
                item = first
                while True:
                    selection = yield item
                    try:
                        item = await session.asend(selection)
                    except StopAsyncIteration:
                        return
            finally:
                await session.aclose()

        return frames()

    monkeypatch.setattr(SimulationEngine, "run_frames", retire_on_first_frame)
    body = request_for(preview)
    response = await portfolio.client.post(RUN, json=body)
    assert response.is_success, response.text
    assert response.json()["preview"]["binding"] == body["expected"]
    assert (await portfolio.client.post(RUN, json=body)).status_code == 409


async def test_recovery_disabled_execution_returns_valid_evidence(portfolio):
    preview = await accepted(portfolio, await portfolio_draft(portfolio, (("", "BTC"), ("abc", "BTC"))))
    response = await portfolio.client.post(RUN, json=request_for(preview))
    assert response.is_success, response.text
    assert "X-Research-Job-Id" not in response.headers
    result = GeneralizedPortfolioExecutionResult.model_validate_json(response.content)
    assert result.preview == preview and len(result.execution.legs) == 2
    assert len(result.execution.frames) == preview.config.clock.frame_count


async def test_unavailable_redis_admission_does_not_fall_back_to_the_local_worker(portfolio, infrastructure):
    infra, server = infrastructure
    portfolio.app.state.simulation_executor = worker = CoordinatedSimulationExecutor(
        portfolio.executor, infra, lambda: ("process", "session"),
    )
    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    server.connected = False
    try:
        response = await portfolio.client.post(RUN, json=request_for(preview))
        assert response.status_code == 503 and not portfolio.executor._busy
        assert response.json()["detail"]["code"] == "PORTFOLIO_EXECUTION_UNAVAILABLE"
    finally:
        server.connected = True
        await worker.shutdown()


async def test_interrupted_execution_creates_no_completed_receipt(monkeypatch):
    from app.api.portfolio_research import router

    async def interrupted(*args, **kwargs):
        raise ValueError("fixture failure after worker admission")

    with TemporaryDirectory(prefix=".phase212-interrupt-", dir=Path.cwd()) as root:
        async with compatibility_fixture(monkeypatch, Path(root)) as (fixture, journal):
            fixture.app.include_router(router)
            preview = await accepted(fixture, await portfolio_draft(fixture))
            monkeypatch.setattr(SimulationService, OPERATION, interrupted)
            response = await fixture.client.post(RUN, json=request_for(preview))
            assert response.status_code == 422 and "X-Research-Job-Id" not in response.headers
            job, = journal.recent(10)
            assert job.state == "INTERRUPTED" and job.receipt is None
            history = await fixture.client.get(f"/research-jobs/{job.job_id}/result")
            assert history.status_code == 409 and "result" not in history.json()


async def test_receipt_validates_without_provider_after_process_restart_and_verified_restore(monkeypatch):
    with TemporaryDirectory(prefix=".phase212-recovery-", dir=Path.cwd()) as directory:
        parent = Path(directory)
        settings = configure(parent, ("research",))
        active = Path(settings.research_store_root)
        with monkeypatch.context() as fixed:
            async with compatibility_fixture(fixed, active) as (fixture, journal):
                output = await capture(fixture)
                event, value = journal.lookup(output["job"])
                assert event.state == "COMPLETED" and value["result"] == output["execution"]
                receipt_file = active / (event.receipt.canonical_body_sha256 + ".json")
                envelope = json.loads(receipt_file.read_bytes())
                for field in ("result_fingerprint", "allocation", "reservation", "decision", "financial", "valuation",
                              "source", "authorization_fingerprint", "agent_fingerprint", "local_risk_state"):
                    changed = deepcopy(envelope["result"])
                    frame = changed["execution"]["frames"][0]
                    if field == "result_fingerprint":
                        changed[field] = "f" * 64
                    elif field == "allocation":
                        changed["execution"]["legs"][0]["allocation"]["amount"] = "1"
                    elif field == "reservation":
                        frame["partitions"][0]["reserved_quote_capital"] = "50001"
                    elif field == "decision":
                        leg_frame = next(leg for frame in changed["execution"]["frames"]
                                         for leg in frame["legs"] if leg["decisions"])
                        leg_frame["decisions"].clear()
                    elif field == "valuation":
                        changed["execution"]["equity"]["exact_complete_total"] = "10"
                    elif field == "source":
                        changed["preview"]["legs"][0]["source"] = changed["preview"]["legs"][1]["source"]
                    elif field in {"authorization_fingerprint", "agent_fingerprint"}:
                        frame["legs"][0][field] = "f" * 64
                    elif field == "local_risk_state":
                        local = frame["legs"][0]
                        local[field] = "WIDEN" if local[field] == "NORMAL" else "NORMAL"
                    else:
                        changed["execution"]["legs"][0]["simulation"]["vault"]["equity_quote"] = "2"
                    if field != "result_fingerprint":
                        changed["result_fingerprint"] = stable_fingerprint(
                            {key: item for key, item in changed.items() if key != "result_fingerprint"},
                        )
                    with pytest.raises(ValueError):
                        receipts.identities(OPERATION, envelope["inputs"], changed)
        _, jobs, bodies = child(active, "restore")
        assert bodies[output["job"]] == output["execution"]
        assert len(jobs["jobs"]) == 2
        seal = backup.create_backup(settings)
        source = Path(settings.recovery_backup_root) / ("backup-" + seal.manifest.backup_id)
        staged_parent = provision(parent, "staged")
        assert backup.stage_restore(source, staged_parent, settings) == seal
        staged = staged_parent / ("restore-" + seal.manifest.backup_id)
        with backup.verified_generation(staged, settings):
            assert (staged / "research" / receipt_file.name).read_bytes() == receipt_file.read_bytes()
