from contextlib import aclosing
from decimal import Decimal

import pytest

from app.amm.models import AmmModel
from app.execution.paper import PaperExecutionAdapter
from app.execution.research import PaperExecutionAssumptions
from app.risk.authorization import fingerprint, recompute_authorization_fingerprint
from app.simulation import engine, generalized_market_profiles as paper
from app.simulation.scenarios import ScenarioName
from app.simulation.scoped_scenario import ScopedScenarioAssumptions
from test_phase2045_asset_presets import _research


def compiled_inputs():
    _, preset, proposal, profile = _research(
        "CRYPTO", AmmModel.CONSTANT_PRODUCT, "", "BTC", 5, "60000", "100",
    )
    controls = preset.controls.model_copy(update={"max_distance_bps": Decimal("8")})
    proposal = proposal.model_copy(update={
        "scenario": ScenarioName.POSITIVE_FUNDING_STRESS,
        "scoped_scenario": ScopedScenarioAssumptions(capital_quote="90000", movement_multiplier="3",
                                                     funding_rate="0.00045"),
        "frames": 6,
        "asset_amm_policy": proposal.asset_amm_policy.model_copy(update={"controls": controls}),
    })
    prepared = paper._build_scenario(proposal, profile)
    simulation = prepared.simulation.model_copy(update={
        "execution": PaperExecutionAssumptions(mode="MODELED_CROSSING", cancel_latency_ms=3000,
                                               max_fill_fraction="0.5", depth_sensitive=True),
    })
    return dict(dataset=prepared.dataset, strategy_config=prepared.strategy, agent_config=prepared.agents,
                risk_config=prepared.risk, simulation_config=simulation, generalized_profile=profile,
                minimum_order_notional=proposal.minimum_order_notional, scenario=proposal.scenario.value)


async def test_selected_quotes_reach_matching_and_keep_pending_cancel_reserved(monkeypatch):
    inputs = compiled_inputs()
    shared_clock = engine.SimulationClock(inputs["dataset"].frames[0].timestamp)
    authorizations = []
    submitted = []
    authorize = engine.authorize
    submit = PaperExecutionAdapter.submit_orders

    def capture_authorization(quotes, *args, **kwargs):
        evidence = authorize(quotes, *args, **kwargs)
        assert evidence.quote_fingerprint == fingerprint(quotes)
        authorizations.append(evidence)
        return evidence

    async def capture_submission(adapter, requests):
        assert authorizations[-1].authorized
        submitted.extend(requests)
        return await submit(adapter, requests)

    monkeypatch.setattr(engine, "authorize", capture_authorization)
    monkeypatch.setattr(PaperExecutionAdapter, "submit_orders", capture_submission)

    async with aclosing(engine.SimulationEngine().run_frames(clock=shared_clock, **inputs)) as frames:
        proposal = await anext(frames)
        assert isinstance(proposal, engine.SimulationFrameProposal)
        assert len(proposal.quotes) > 1 and proposal.state.vault.reserved_capital_quote == 0
        assert not submitted and not authorizations
        keep = next(quote for quote in proposal.quotes if quote.side == "BID")
        completion = await frames.asend((keep,))
        assert isinstance(completion, engine.SimulationFrameCompletion)
        assert completion.quotes == (keep,)
        assert completion.authorization_fingerprint == authorizations[0].authorization_fingerprint
        assert completion.authorization.model_dump(exclude={"created_at"}) == authorizations[0].model_dump(
            exclude={"created_at"},
        )
        assert completion.authorization.created_at == proposal.state.timestamp
        assert recompute_authorization_fingerprint(completion.authorization) == completion.authorization_fingerprint
        assert fingerprint(completion.risk_decision) == completion.authorization.risk_fingerprint
        assert len(submitted) == 1 and submitted[0].level_index == keep.level_index
        assert submitted[0].price == keep.price and submitted[0].size == keep.size
        resting = completion.state.orders[0]
        assert completion.state.vault.reserved_capital_quote == keep.price * keep.size

        for sequence in range(2, 7):
            proposal = await anext(frames)
            assert proposal.state.sequence == sequence and proposal.state.timestamp == shared_clock()
            completion = await frames.asend(())
            assert not completion.quotes and completion.state.submitted_order_count == 1
            assert completion.state.fill_count == 0
            if sequence < 5:
                # Requested at frame 2, still executable before its deadline.
                assert completion.state.orders == (resting,)
                assert completion.state.vault.reserved_capital_quote == keep.price * keep.size
            else:
                assert not completion.state.orders and completion.state.vault.reserved_capital_quote == 0
        result = await anext(frames)
    assert result.orders[0]["status"] == "CANCELLED"
    assert resting.status == "OPEN"
    assert result.vault.reserved_capital_quote == 0


@pytest.mark.parametrize("change", ["extra_size", "price", "duplicate"])
async def test_coordinator_cannot_expand_local_authorization(change):
    async with aclosing(engine.SimulationEngine().run_frames(**compiled_inputs())) as frames:
        first = await anext(frames)
        quote = first.quotes[0]
        if change == "duplicate":
            selected = (quote, quote)
        else:
            field = "size" if change == "extra_size" else "price"
            selected = (quote.model_copy(update={field: getattr(quote, field) + 1}),)
        with pytest.raises(ValueError, match="may only remove or reduce local quotes"):
            await frames.asend(selected)


async def test_reduced_lots_and_minimum_notional_are_rechecked_before_submission():
    async with aclosing(engine.SimulationEngine().run_frames(**compiled_inputs())) as frames:
        first = await anext(frames)
        reduced = first.quotes[0].model_copy(update={"size": Decimal("0.000019")})
        completion = await frames.asend((reduced,))
    assert not completion.quotes
    assert completion.risk_reason == "PRECISION_OR_MINIMUM_NOTIONAL"
    assert completion.state.submitted_order_count == 0


async def test_immediate_fill_retires_remaining_coordinated_submissions(monkeypatch):
    inputs = compiled_inputs()
    inputs["simulation_config"] = inputs["simulation_config"].model_copy(
        update={"execution": PaperExecutionAssumptions()},
    )
    # Trigger a synchronous fill without replacing the real adapter's fill or accounting callbacks.
    monkeypatch.setattr(PaperExecutionAdapter, "_crosses", lambda adapter, order: True)
    async with aclosing(engine.SimulationEngine().run_frames(**inputs)) as frames:
        proposal = await anext(frames)
        assert len(proposal.quotes) > 1
        completion = await frames.asend(proposal.quotes)
    assert completion.risk_reason == "AUTHORIZATION_RETIRED_AFTER_FILL"
    assert completion.state.submitted_order_count == completion.state.fill_count == 1
    assert not completion.state.orders
    assert completion.state.vault.position_base != 0
