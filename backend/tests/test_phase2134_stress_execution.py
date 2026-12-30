"""Exercise both comparison arms, shared admission and durable verification."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

import pytest

from app.api.portfolio_research import router
from app.infrastructure.research import CoordinatedSimulationExecutor
from app.portfolio_research import generalized_stress
from app.portfolio_research.generalized_stress import GeneralizedPortfolioStressResult, STRESS_OPERATION
from app.recovery import backup, receipts
from app.simulation.executor import ResearchBusyError
from app.simulation.models import stable_fingerprint
from phase207_scoped_compatibility import compatibility_fixture
from phase212_portfolio_compatibility import run_input
from phase2134_portfolio_compatibility import capture
from test_phase191_journal import child
from test_phase194_recovery import configure, provision
from test_phase203_scoped_observations import clock, scoped  # noqa: F401
from test_phase210_generalized_preview import accepted, portfolio, portfolio_draft  # noqa: F401
from test_redis_infrastructure import infrastructure  # noqa: F401

ROUTE = "/portfolio-research/generalized/stress"


def gap_request(preview):
    return {"portfolio": run_input(preview.model_dump(mode="json")), "scenario": {
        "scenario_type": "PRICE_GAP", "onset_frame": 2, "duration_frames": 2,
        "instrument_shocks": [{"market_key": preview.legs[0].identity.stable_key, "magnitude": "-0.07"}],
    }}


@pytest.mark.parametrize("edit,status", [("preview", 409), ("unknown_target", 422), ("duplicate_target", 422),
                                         ("clock", 422), ("workload", 413), ("recovery", 403), ("semantics", 422)])
async def test_stress_request_rejects_before_new_execution(portfolio, edit, status):
    markets = (("", "BTC"), ("abc", "BTC"))
    if edit == "workload":
        markets += (("", "T00"),)
    draft = await portfolio_draft(portfolio, markets)
    if edit == "workload":
        draft["clock"]["frame_count"] = 81  # 486 combined leg frames.
    preview = await accepted(portfolio, draft)
    request = gap_request(preview)
    scenario = request["scenario"]
    if edit == "preview":
        request["portfolio"]["expected"]["preview_fingerprint"] = "b" * 64
    elif edit == "unknown_target":
        scenario["instrument_shocks"][0]["market_key"] = "unknown"
    elif edit == "duplicate_target":
        scenario["instrument_shocks"] *= 2
    elif edit == "clock":
        scenario["duration_frames"] = 120
    elif edit == "recovery":
        portfolio.app.state.recovery_read_only = True
    elif edit == "semantics":
        request["scenario"] = {"scenario_type": "DEX_DOWNTIME", "onset_frame": 1, "duration_frames": 2,
                               "namespace_shocks": [{"dex": ""}]}
    before = tuple(portfolio.provider.calls)
    response = await portfolio.client.post(ROUTE, json=request)
    assert response.status_code == status, response.text
    assert response.headers["cache-control"] == "no-store"
    assert "X-Research-Job-Id" not in response.headers
    assert not portfolio.executor._busy and tuple(portfolio.provider.calls) == before


@pytest.mark.parametrize("coordinated", [False, True])
async def test_stress_admits_once_and_keeps_bound_cohort_through_both_arms(portfolio, monkeypatch, infrastructure,
                                                                          coordinated):
    local = portfolio.executor
    infra, _ = infrastructure
    worker = CoordinatedSimulationExecutor(local, infra, lambda: ("process", "session")) if coordinated else local
    portfolio.app.state.simulation_executor = worker
    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    execute, runs, operations = generalized_stress.execute_generalized_portfolio, [], []
    admitted = local.execute

    async def record(operation, **inputs):
        operations.append(operation)
        return await admitted(operation, **inputs)

    async def expire_after_baseline(*args, **kwargs):
        assert local._busy
        with pytest.raises(ResearchBusyError):
            await admitted("run_scenario")
        result = await execute(*args, **kwargs)
        runs.append(result)
        portfolio.clock.now = preview.valid_until
        return result

    monkeypatch.setattr(local, "execute", record)
    monkeypatch.setattr(generalized_stress, "execute_generalized_portfolio", expire_after_baseline)
    try:
        response = await portfolio.client.post(ROUTE, json=gap_request(preview))
        assert response.is_success, response.text
        assert "X-Research-Job-Id" not in response.headers
        result = GeneralizedPortfolioStressResult.model_validate_json(response.content)
        assert result.baseline.execution == runs[0] and result.stressed.execution == runs[1]
        assert operations == [STRESS_OPERATION] and len(runs) == 2
        assert (await portfolio.client.post(ROUTE, json=gap_request(preview))).status_code == 409
    finally:
        await worker.shutdown()


async def test_failed_stress_arm_publishes_no_baseline_receipt(monkeypatch):
    execute = generalized_stress.execute_generalized_portfolio

    async def fail_second_arm(*args, **kwargs):
        if "unavailable_by_market" in kwargs:
            raise ValueError("fixture interruption")
        return await execute(*args, **kwargs)

    monkeypatch.setattr(generalized_stress, "execute_generalized_portfolio", fail_second_arm)
    with TemporaryDirectory(prefix=".phase2134-interrupt-", dir=Path.cwd()) as directory:
        async with compatibility_fixture(monkeypatch, Path(directory)) as (fixture, journal):
            fixture.app.include_router(router)
            preview = await accepted(fixture, await portfolio_draft(fixture))
            response = await fixture.client.post(ROUTE, json=gap_request(preview))
            assert response.status_code == 422 and "X-Research-Job-Id" not in response.headers
            job, = journal.recent(10)
            assert job.state == "INTERRUPTED" and job.receipt is None


async def test_oversized_comparison_cannot_publish_truncated_evidence(monkeypatch):
    monkeypatch.setattr(generalized_stress, "MAX_EXECUTION_RESPONSE_BYTES", 2048)
    with TemporaryDirectory(prefix=".phase2134-size-", dir=Path.cwd()) as directory:
        async with compatibility_fixture(monkeypatch, Path(directory)) as (fixture, journal):
            fixture.app.include_router(router)
            preview = await accepted(fixture, await portfolio_draft(fixture))
            response = await fixture.client.post(ROUTE, json=gap_request(preview))
            assert response.status_code == 413
            assert response.json()["detail"]["code"] == "RESPONSE_TOO_LARGE"
            job, = journal.recent(10)
            assert job.receipt is None and job.state == "INTERRUPTED"


async def test_cancelled_waiter_leaves_stress_arm_under_worker_ownership(portfolio, monkeypatch):
    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    loop = asyncio.get_running_loop()
    started, release = asyncio.Event(), Event()
    execute = generalized_stress.execute_generalized_portfolio
    completed = []

    async def hold_stress(*args, **kwargs):
        if "unavailable_by_market" in kwargs:
            loop.call_soon_threadsafe(started.set)
            assert release.wait(30)
        result = await execute(*args, **kwargs)
        completed.append(result)
        return result

    monkeypatch.setattr(generalized_stress, "execute_generalized_portfolio", hold_stress)
    worker = portfolio.executor
    canceled = asyncio.create_task(portfolio.client.post(ROUTE, json=gap_request(preview)))
    try:
        await asyncio.wait_for(started.wait(), 30)
        canceled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await canceled
        with pytest.raises(ResearchBusyError):
            await worker.execute("run_scenario")
        assert len(completed) == 1 and worker._busy
    finally:
        release.set()
        await asyncio.gather(canceled, return_exceptions=True)
        await worker.shutdown()
    assert len(completed) == 2 and not worker._busy


async def test_stress_rechecks_qualified_margin_witness(portfolio):
    draft = await portfolio_draft(portfolio)
    draft["partitions"][0]["margin_mode"] = "ISOLATED"
    draft["legs"][0]["assumptions"]["research_risk"] = {
        "mode": "HYPOTHETICAL", "margin_mode": "ISOLATED", "capital_paper_quote": "34000",
        "initial_margin_fraction": "0.20", "maintenance_margin_fraction": "0.10",
    }
    preview = await accepted(portfolio, draft)
    response = await portfolio.client.post(ROUTE, json=gap_request(preview))
    assert response.is_success, response.text
    result = response.json()
    arm = result["stressed"]
    margin = arm["execution"]["legs"][0]["research_risk"]["final_snapshot"]["margin"]
    assert margin["maintenance_headroom"] != "42"
    margin["maintenance_headroom"] = "42"
    reseal(arm, "fingerprint")
    reseal(result, "result_fingerprint")
    with pytest.raises(ValueError):
        GeneralizedPortfolioStressResult.model_validate(result)


def reseal(value, field):
    value[field] = stable_fingerprint({key: item for key, item in value.items() if key != field})


async def test_stress_receipt_rebuilds_both_arms_after_restart_and_restore(monkeypatch):
    with TemporaryDirectory(prefix=".phase2134-restore-", dir=Path.cwd()) as directory:
        parent = Path(directory)
        settings = configure(parent, ("research",))
        active = Path(settings.research_store_root)
        with monkeypatch.context() as fixed:
            async with compatibility_fixture(fixed, active) as (fixture, journal):
                output = await capture(fixture)
                event, _ = journal.lookup(output["job"])
                receipt_file = active / (event.receipt.canonical_body_sha256 + ".json")
                raw = json.loads(receipt_file.read_bytes())
        for change in ("baseline", "stressed", "scenario", "funding", "margin", "agents", "comparison"):
            changed = deepcopy(raw["result"])
            arm = changed["stressed"]
            if change == "baseline":
                changed["baseline"] = deepcopy(arm)
            elif change == "stressed":
                changed["stressed"] = deepcopy(changed["baseline"])
            elif change == "scenario":
                changed["scenario"]["partition_shocks"][0]["multiplier"] = "0.75"
                changed["scenario_fingerprint"] = stable_fingerprint(changed["scenario"])
            elif change == "funding":
                leg = arm["execution"]["legs"][0]["simulation"]
                next(row for row in leg["accounting_ledger"] if row["funding_delta_quote"] != "0")["funding_delta_quote"] = "10"
                reseal(arm, "fingerprint")
            elif change == "margin":
                arm["execution"]["frames"][0]["legs"][0]["risk_equity_quote"] = "999999"
                reseal(arm, "fingerprint")
            elif change == "agents":
                arm["execution"]["supervisor_recommendations"].reverse()
                reseal(arm, "fingerprint")
            else:
                changed["comparison"].reverse()
            reseal(changed, "result_fingerprint")
            with pytest.raises(ValueError):
                receipts.identities(STRESS_OPERATION, raw["inputs"], changed)
        _, _, bodies = child(active, "restore")
        assert bodies[output["job"]] == output["result"]
        seal = backup.create_backup(settings)
        source = Path(settings.recovery_backup_root) / ("backup-" + seal.manifest.backup_id)
        staged_parent = provision(parent, "staged")
        assert backup.stage_restore(source, staged_parent, settings) == seal
        staged = staged_parent / ("restore-" + seal.manifest.backup_id)
        with backup.verified_generation(staged, settings):
            assert (staged / "research" / receipt_file.name).read_bytes() == receipt_file.read_bytes()
