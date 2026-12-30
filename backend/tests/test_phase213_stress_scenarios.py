"""Scenario contract, deterministic target binding and coordinated execution tests."""
from contextlib import aclosing
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.execution.research import PaperExecutionAssumptions
from app.portfolio_research.generalized_execution import execute_generalized_portfolio
from app.portfolio_research.generalized_execution_verification import verify_execution
from app.portfolio_research.generalized_preview import _leg_assessment
from app.portfolio_research.generalized_stress_agents import summarize_portfolio_agents
from app.portfolio_research.generalized_stress_finance import summarize_finance
from app.portfolio_research.generalized_stress_scenarios import (
    GeneralizedPortfolioStressScenario, _transform_frame, partition_multipliers, select_concentration, stress_inputs,
    validate_stress_scenario,
)
from app.simulation.engine import SimulationEngine
from app.simulation.models import SimulationDataset
from phase2101_portfolio_compatibility import unit
from test_phase203_scoped_observations import clock, scoped  # noqa: F401
from test_phase210_generalized_preview import accepted, portfolio, portfolio_draft  # noqa: F401
from test_phase212_engine_frames import compiled_inputs

MODELED = PaperExecutionAssumptions(mode="MODELED_CROSSING", cancel_latency_ms=3000, depth_sensitive=True)


async def campaign(portfolio, *, mixed=False):
    portfolio.provider.markets["abc"]["universe"][0]["szDecimals"] = 3
    draft = await portfolio_draft(portfolio, (("", "BTC"), ("abc", "BTC")))
    draft["reporting"] = {"reporting_unit": draft["partitions"][0]["unit"]}
    if mixed:
        eth = unit("ETH")
        draft["partitions"][-1].update(unit=eth, initial_capital="20")
        draft["allocations"][-1].update(unit=eth, amount="13.6")
        draft["legs"][-1]["assumptions"]["paper_quote_per_partition_unit"] = "2500"
        start = datetime.fromisoformat(draft["clock"]["start_at"])
        draft["reporting"]["conversions"] = [
            {"source_unit": eth, "target_unit": draft["reporting"]["reporting_unit"],
             "target_units_per_source_unit": "2500", "valuation_at": timestamp.isoformat()}
            for timestamp in (start, start + timedelta(seconds=22))
        ]
    for index, leg in enumerate(draft["legs"]):
        settings = leg["assumptions"]
        settings.update(scenario="HIGH_VOLATILITY", movement_multiplier="3", funding_rate="0.0003")
        settings["economics"]["funding_interval_seconds"] = 4 + 2 * index
        settings["controls"]["max_distance_bps"] = "25"
    preview = await accepted(portfolio, draft)
    compiled = tuple(_leg_assessment(preview.config, spec, allocation, captured.source, preview.evaluated_at).finish()
                     for spec, allocation, captured in zip(
                         preview.config.legs, preview.config.allocations, preview.legs, strict=True))
    assert all(admission.status == "ELIGIBLE" for admission, _ in compiled)
    return preview, compiled


@pytest.mark.parametrize("kind", (
    "CORRELATED_SELLOFF", "PRICE_GAP", "LEADER_TRANSMISSION", "FUNDING_STRESS", "ORACLE_DEGRADATION",
    "LIQUIDITY_SHOCK", "REFERENCE_SESSION_MISMATCH", "DEX_DOWNTIME", "CONCENTRATION_STRESS",
))
async def test_each_scenario_runs_and_replays_coordinated_paper(portfolio, kind):
    preview, compiled = await campaign(portfolio)
    config = preview.config
    core, hip = (leg.identity.stable_key for leg in config.legs)
    targets = {
        "CORRELATED_SELLOFF": ({"market_key": core, "magnitude": "-0.11"}, {"market_key": hip, "magnitude": "-0.09"}),
        "PRICE_GAP": ({"market_key": hip, "magnitude": "0.09"},),
        "LEADER_TRANSMISSION": ({"market_key": core, "magnitude": "-0.08"},
                                {"market_key": hip, "magnitude": "-0.5", "lag_frames": 1}),
        "FUNDING_STRESS": ({"market_key": core, "magnitude": "0.0007"}, {"market_key": hip, "magnitude": "-0.001"}),
        "ORACLE_DEGRADATION": ({"market_key": hip, "magnitude": "0.2"},),
        "LIQUIDITY_SHOCK": ({"market_key": hip, "magnitude": "0.2", "spread_multiplier": 2, "max_book_levels": 1},),
        "REFERENCE_SESSION_MISMATCH": ({"market_key": hip, "magnitude": "-0.12"},),
    }
    scenario = GeneralizedPortfolioStressScenario(
        scenario_type=kind, onset_frame=3, duration_frames=4, instrument_shocks=targets.get(kind, ()),
        leader_market_key=core if kind == "LEADER_TRANSMISSION" else None,
        namespace_shocks=({"dex": "abc"},) if kind == "DEX_DOWNTIME" else (),
        concentration_decline_fraction="0.1" if kind == "CONCENTRATION_STRESS" else None,
    )
    validate_stress_scenario(config, scenario, MODELED)
    engine = SimulationEngine()
    baseline = await execute_generalized_portfolio(engine, preview, compiled, execution_assumptions=MODELED)
    selection = select_concentration(config, scenario, baseline)

    def transform(leg, inputs):
        return stress_inputs(config, leg, inputs, scenario, selection)

    inputs, availability = [], {}
    for spec, (admission, original) in zip(config.legs, compiled, strict=True):
        stressed_inputs, closed = transform(spec, original)
        assert stressed_inputs.dataset.fingerprint != original.dataset.fingerprint
        assert stressed_inputs.dataset.frames[:3] == original.dataset.frames[:3]
        assert stressed_inputs.dataset.frames[8:] == original.dataset.frames[8:]
        assert transform(spec, original) == (stressed_inputs, closed)
        inputs.append((admission, stressed_inputs))
        availability[spec.identity.stable_key] = closed
    stressed = await execute_generalized_portfolio(
        engine, preview, inputs, execution_assumptions=MODELED, unavailable_by_market=availability,
    )
    assert baseline.frames[:3] == stressed.frames[:3]
    assert any(left != right for left, right in zip(baseline.frames[3:7], stressed.frames[3:7], strict=True))
    verify_execution(stressed, preview, MODELED, transform=transform)
    with pytest.raises(ValueError, match="simulation binding mismatch"):
        verify_execution(stressed, preview, MODELED)
    if kind in {"ORACLE_DEGRADATION", "REFERENCE_SESSION_MISMATCH", "DEX_DOWNTIME"}:
        stopped = [frame.legs[-1] for frame in stressed.frames[3:7] if frame.legs[-1].local_risk_state == "HALT"]
        assert stopped and all(not frame.authorized_quotes for frame in stopped)
        agents = summarize_portfolio_agents(preview, baseline, stressed)
        assert agents.advisers[-1].market_eligibility.status == "READY"
        assert agents.advisers[-1].market_eligibility.can_override_risk is False
    if kind == "FUNDING_STRESS":
        assert any(left.simulation.vault.funding_quote != right.simulation.vault.funding_quote
                   for left, right in zip(baseline.legs, stressed.legs, strict=True))
    if kind == "DEX_DOWNTIME":
        assert availability == {core: frozenset(), hip: frozenset(range(4, 8))}
        assert all(frame.legs[-1].ending.fill_count == stressed.frames[2].legs[-1].ending.fill_count
                   and not frame.legs[-1].authorized_quotes for frame in stressed.frames[3:7])


async def test_collateral_only_shock_executes_both_arms_without_changing_native_equity(portfolio):
    preview, compiled = await campaign(portfolio, mixed=True)
    config = preview.config
    scenario = GeneralizedPortfolioStressScenario(scenario_type="COLLATERAL_DEVALUATION", onset_frame=3,
        duration_frames=9, partition_shocks=({"partition_id": "abc", "multiplier": "0.8"},))
    validate_stress_scenario(config, scenario, MODELED)
    engine = SimulationEngine()
    baseline = await execute_generalized_portfolio(engine, preview, compiled, execution_assumptions=MODELED)

    def transform(leg, inputs):
        return stress_inputs(config, leg, inputs, scenario)

    stressed_compiled = tuple((admission, transform(leg, item)[0])
                              for leg, (admission, item) in zip(config.legs, compiled, strict=True))
    stressed = await execute_generalized_portfolio(engine, preview, stressed_compiled, execution_assumptions=MODELED)
    assert baseline.frames == stressed.frames
    assert baseline.partitions == stressed.partitions
    assert baseline.equity == stressed.equity
    restored_inputs = verify_execution(stressed, preview, MODELED, transform=transform)
    finance = summarize_finance(preview, stressed, restored_inputs,
        partition_multipliers_at=lambda timestamp: partition_multipliers(config, scenario, timestamp))
    hip, = (row for row in stressed.partitions if row.partition_id == "abc")
    assert finance.closing["collateral_valuation_effect"].exact_complete_total == hip.equity * -500


async def test_shock_validation_checks_namespaces_boundaries_and_collateral(portfolio):
    preview, _ = await campaign(portfolio)
    config = preview.config
    key = config.legs[-1].identity.stable_key
    target = {"market_key": key, "magnitude": "-0.1"}
    base = dict(scenario_type="PRICE_GAP", onset_frame=3, duration_frames=4, instrument_shocks=(target,))
    for update, detail in (
        ({"instrument_shocks": (target, target)}, "duplicate"),
        ({"instrument_shocks": ({**target, "magnitude": "-0.7"},)}, "magnitude"),
        ({"instrument_shocks": ({**target, "lag_frames": 1},)}, "lag"),
        ({"duration_frames": 1, "recovery_profile": "LINEAR_TO_BASELINE"}, "multiple frames"),
        ({"onset_frame": 0}, "greater than or equal to 1"),
    ):
        with pytest.raises(ValueError, match=detail):
            GeneralizedPortfolioStressScenario(**(base | update))
    for change, detail in (
        ({"instrument_shocks": ({**target, "market_key": key.replace(":abc:", ":xyz:")},)}, "outside"),
        ({"duration_frames": 12}, "exceeds"),
        ({"scenario_type": "FUNDING_STRESS", "onset_frame": 1, "duration_frames": 1,
          "instrument_shocks": ({**target, "magnitude": "0.001"},)}, "funding boundary"),
    ):
        scenario = GeneralizedPortfolioStressScenario(**(base | change))
        with pytest.raises(ValueError, match=detail):
            validate_stress_scenario(config, scenario, MODELED)
    downtime = GeneralizedPortfolioStressScenario(scenario_type="DEX_DOWNTIME", onset_frame=3,
                                                 duration_frames=4, namespace_shocks=({"dex": "abc"},))
    with pytest.raises(ValueError, match="MODELED_CROSSING"):
        validate_stress_scenario(config, downtime, PaperExecutionAssumptions())
    devaluation = GeneralizedPortfolioStressScenario(scenario_type="COLLATERAL_DEVALUATION", onset_frame=3,
        duration_frames=3, recovery_profile="LINEAR_TO_BASELINE",
        partition_shocks=({"partition_id": "abc", "multiplier": "0.8"},))
    with pytest.raises(ValueError, match="distinct conversion"):
        validate_stress_scenario(config, devaluation, MODELED)
    assert tuple(partition_multipliers(config, devaluation, time) for time in config.clock.frame_times()[2:7]) == (
        {}, {"abc": Decimal("0.8")}, {"abc": Decimal("0.9")}, {}, {},
    )


async def test_downtime_delays_an_existing_cancellation_without_releasing_its_reservation():
    inputs = compiled_inputs()
    async with aclosing(SimulationEngine().run_frames(**inputs, unavailable_sequences=frozenset({3, 4, 5}))) as frames:
        proposal = await anext(frames)
        keep = next(quote for quote in proposal.quotes if quote.side == "BID")
        placed = await frames.asend((keep,))
        resting, = placed.state.orders
        await anext(frames)
        canceled = await frames.asend(())
        assert canceled.state.orders == (resting,)
        for sequence in (3, 4, 5):
            proposal = await anext(frames)
            assert proposal.state.sequence == sequence and proposal.local_risk_state == "HALT"
            completed = await frames.asend(())
            assert completed.state.orders == (resting,)
            assert completed.state.vault.reserved_capital_quote == keep.price * keep.size
        reopened = await anext(frames)
        assert not reopened.state.orders
        assert reopened.state.vault.reserved_capital_quote == 0
        await frames.asend(())
        result = await anext(frames)
        assert result.orders[0]["status"] == "CANCELLED"
        assert result.orders[0]["updated_at"].replace("Z", "+00:00") == reopened.state.timestamp.isoformat()


async def test_downtime_blocks_actual_crossing_before_a_pending_cancellation_deadline():
    inputs = compiled_inputs()
    baseline = inputs["dataset"]
    modified = list(baseline.frames)
    modified[2] = _transform_frame(modified[2], "PRICE_GAP", Decimal("-0.05"), Decimal(1),
                                   inputs["strategy_config"].size_precision, None)
    inputs["dataset"] = SimulationDataset(market=baseline.market, frames=tuple(modified), source=baseline.source)

    async def crossed(unavailable):
        async with aclosing(SimulationEngine().run_frames(**inputs, unavailable_sequences=unavailable)) as frames:
            first = await anext(frames)
            bid = next(quote for quote in first.quotes if quote.side == "BID")
            await frames.asend((bid,))
            await anext(frames)
            await frames.asend(())
            crossing = await anext(frames)
            return await frames.asend(()), crossing

    open_venue, _ = await crossed(frozenset())
    closed_venue, crossing = await crossed(frozenset({3}))
    assert open_venue.state.fill_count > 0
    assert closed_venue.state.fill_count == 0 and closed_venue.state.orders
    assert not crossing.quotes and crossing.local_risk_state == "HALT"
