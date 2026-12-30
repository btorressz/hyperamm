from decimal import Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.amm.models import AmmModel
from app.market_data.market_universe_contracts import evaluate_discovery
from app.risk.market_risk_engine import ResearchRiskError
from app.simulation import engine, generalized_market_profiles as paper
from app.simulation.asset_presets import AssetPresetRequest, AssetResearchPreset, build_asset_preset
from app.simulation.market_profiles import GeneralizedPrecisionError, validate_price
from app.simulation.scenarios import ScenarioName
from app.simulation.scoped_scenario import ScopedScenarioAssumptions
from test_phase182_generalized_paper import evidence, proposal_for
from test_phase183d_paper_risk_integration import offline_boundaries  # noqa: F401
from test_phase185b_asset_mapping import policy


D = Decimal


def _research(family, model, dex, name, precision, reference, minimum, **overrides):
    metadata = evidence(dex=dex, name=name, precision=precision)
    request = AssetPresetRequest(
        family=family, amm_model=model, simulated_reference_price=reference,
        minimum_order_notional=minimum, capital_quote="100000",
    )
    preset = build_asset_preset(request, sz_decimals=precision)
    declaration = policy(
        metadata, simulated_reference_price=reference, classification=preset.classification,
        controls=preset.controls, scoped_evidence_fingerprint="e" * 64,
    )
    proposal = proposal_for(metadata, price=reference, **{
        "minimum_order_notional": minimum, "synthetic_top_depth_quote": preset.synthetic_top_depth_quote,
        "scenario": preset.scenario, "economics": preset.economics, "frames": 20,
        "asset_amm_policy": declaration, "scoped_scenario": preset.scoped_scenario, **overrides,
    })
    discovery = evaluate_discovery(metadata, evaluated_at=metadata.observed_at, max_age_seconds=60)
    profile = paper.candidate(metadata, discovery, proposal, scoped_evidence_fingerprint="e" * 64)
    return request, preset, proposal, profile


@pytest.mark.parametrize("model", list(AmmModel))
@pytest.mark.parametrize(("family", "dex", "name", "precision", "reference", "minimum"), [
    ("CRYPTO", "", "BTC", 5, "60000", "100"),
    ("CRYPTO", "fixture", "COREALT", 0, "0.001", "100"),
    ("EQUITY", "fixture", "EQUITY", 2, "396.21", "100"),
    ("INDEX", "fixture", "BASKET", 6, "1000000", "100"),
    ("COMMODITY", "fixture", "METAL", 3, "2500", "100"),
    ("ENERGY", "fixture", "ENERGY", 2, "73.28", "100"),
    ("FX", "fixture", "FX", 1, "1.0924", "100"),
    ("RATES", "fixture", "RATE", 3, "4.125", "100"),
    ("OTHER", "fixture", "OTHER", 0, "1000", "500"),
    ("OTHER", "fixture", "COARSE", 0, "2500", "100"),
    ("UNKNOWN", "fixture", "UNKNOWN", 4, "99.99", "100"),
])
async def test_family_presets_use_real_curves_and_exact_economics(
        model, family, dex, name, precision, reference, minimum, monkeypatch, offline_boundaries):
    request, preset, proposal, profile = _research(family, model, dex, name, precision, reference, minimum)
    with localcontext(prec=6):
        assert build_asset_preset(request, sz_decimals=precision) == preset
    assert AssetResearchPreset.model_validate_json(preset.model_dump_json()) == preset
    assert preset.classification.family == family
    assert preset.classification.provenance == "OPERATOR_DECLARED_RESEARCH"
    assert not preset.classification.exchange_class_verified and preset.authority == "NONE"
    prepared = paper._build_scenario(proposal, profile)
    strategy, dataset = prepared.strategy, prepared.dataset
    assert strategy.amm_model is model
    assert abs(strategy.virtual_quote_reserve / strategy.virtual_base_reserve - D(reference)) < D("1e-18")
    assert prepared.simulation.initial_equity_quote == D("100000")
    lot = D(1).scaleb(-precision)
    for frame in dataset.frames:
        bids, asks = frame.market.book.bids, frame.market.book.asks
        assert len(bids) == len(asks) == preset.scoped_scenario.book_levels_per_side
        assert bids[0].price < asks[0].price
        for level in bids + asks:
            assert level.size > 0 and level.size % lot == 0 and validate_price(level.price, precision)
        assert frame.perp_context.funding_rate == preset.scoped_scenario.funding_rate
    paper._preflight(prepared, profile, None, minimum_order_notional=D(minimum), scoped=True)
    final = []
    authorize = engine.authorize

    def capture(quotes, *args, **kwargs):
        final.append(tuple(quotes))
        return authorize(quotes, *args, **kwargs)

    monkeypatch.setattr(engine, "authorize", capture)
    inputs = dict(
        dataset=dataset, strategy_config=strategy, agent_config=prepared.agents, risk_config=prepared.risk,
        simulation_config=prepared.simulation, generalized_profile=profile,
        minimum_order_notional=proposal.minimum_order_notional, scenario=proposal.scenario.value,
    )
    result = await engine.SimulationEngine().run(**inputs)
    if family == "CRYPTO" and dex == "":
        replay = await engine.SimulationEngine().run(**inputs)
        assert replay.run_fingerprint == result.run_fingerprint and replay == result
    assert any(final)
    for ladder in final:
        bids, asks = ([quote for quote in ladder if quote.side == side] for side in ("BID", "ASK"))
        if bids and asks:
            assert max(quote.price for quote in bids) < min(quote.price for quote in asks)
        for side in (bids, asks):
            assert sum(quote.size for quote in side) <= strategy.total_liquidity
            assert all(quote.source_model is model and quote.size > 0 and quote.size % lot == 0
                       and validate_price(quote.price, precision) and quote.price * quote.size >= D(minimum)
                       for quote in side)
    vault = result.vault
    assert vault.position_base == sum(D(fill["size"]) * (1 if fill["side"] == "BID" else -1)
                                      for fill in result.fills)
    with localcontext(prec=80):
        assert vault.fees_quote == sum(
            D(fill["size"]) * D(fill["price"]) * (1 if fill["liquidity"] == "MAKER" else 3) / 10_000
            for fill in result.fills
        )
        frames = {frame.timestamp: frame.perp_context for frame in dataset.frames}
        payments = [line for line in result.accounting_ledger if line.event_type == "FUNDING"]
        assert vault.funding_quote == sum(line.funding_delta_quote for line in payments)
        for line in payments:
            assert line.funding_delta_quote == (
                -line.position_base * frames[line.timestamp].mark_price * preset.scoped_scenario.funding_rate
            )
            assert int(line.timestamp.timestamp()) % preset.economics.funding_interval_seconds == 0
        assert abs(vault.initial_equity_quote + vault.net_pnl_quote - vault.equity_quote) < D("1e-18")


@pytest.mark.parametrize(("reference", "precision", "capital", "minimum", "reason"), [
    ("0.00125", 2, "100000", "100", "PRICE_UNREPRESENTABLE"),
    ("0.0000001", 0, "100000", "100", "PRICE_UNREPRESENTABLE"),
    ("1000", 0, "2000", "100", "SIZE_UNREPRESENTABLE"),
    ("100", 0, "100", "100", "RISK_CAPITAL_INSUFFICIENT"),
    ("100", 0, "2000", "100", "ORDER_NOTIONAL_TOO_SMALL"),
])
def test_preset_rejects_infeasible_financial_assumptions(reference, precision, capital, minimum, reason):
    request = AssetPresetRequest(family="UNKNOWN", amm_model=AmmModel.CONSTANT_PRODUCT,
                                 simulated_reference_price=reference, capital_quote=capital,
                                 minimum_order_notional=minimum)
    with pytest.raises(GeneralizedPrecisionError, match=reason):
        build_asset_preset(request, sz_decimals=precision)


def test_scenario_changes_bind_dataset_and_never_add_capital_to_fit_orders():
    _, preset, proposal, profile = _research("CRYPTO", AmmModel.CONCENTRATED, "", "BTC", 5, "60000", "100")
    original = paper._build_scenario(proposal, profile)
    assumptions = preset.scoped_scenario.model_copy(update={"book_levels_per_side": 1, "movement_multiplier": D(".5")})
    changed = paper._build_scenario(proposal.model_copy(update={"scoped_scenario": assumptions}), profile)
    assert changed.dataset.fingerprint != original.dataset.fingerprint
    assert changed.strategy == original.strategy
    assert len(changed.dataset.frames[1].market.book.bids) == 1

    with pytest.raises(ResearchRiskError, match="RISK_CAPITAL_INSUFFICIENT"):
        paper._build_scenario(proposal.model_copy(update={
            "scoped_scenario": assumptions.model_copy(update={"capital_quote": D(".001")}),
        }), profile)
    with pytest.raises(ValidationError):
        ScopedScenarioAssumptions(capital_quote=10.125)


@pytest.mark.parametrize("model", list(AmmModel))
@pytest.mark.parametrize(("scenario", "rate"), [
    (ScenarioName.POSITIVE_FUNDING_STRESS, D("0.00045")),
    (ScenarioName.NEGATIVE_FUNDING_STRESS, D("-0.00045")),
])
async def test_scoped_funding_stress_binds_the_declared_rate_and_signed_payments(
        model, scenario, rate, offline_boundaries):
    _, preset, proposal, profile = _research("CRYPTO", model, "", "BTC", 5, "60000", "100")
    controls = preset.controls.model_copy(update={"max_distance_bps": D("8")})
    assumptions = ScopedScenarioAssumptions(capital_quote=D("90000"), movement_multiplier=D(3), funding_rate=rate)
    proposal = proposal.model_copy(update={
        "scenario": scenario, "scoped_scenario": assumptions, "frames": 30,
        "asset_amm_policy": proposal.asset_amm_policy.model_copy(update={"controls": controls}),
    })
    prepared = paper._build_scenario(proposal, profile)
    paper._preflight(prepared, profile, None, minimum_order_notional=D("100"), scoped=True)
    result = await engine.SimulationEngine().run(
        dataset=prepared.dataset, strategy_config=prepared.strategy, agent_config=prepared.agents,
        risk_config=prepared.risk, simulation_config=prepared.simulation, generalized_profile=profile,
        minimum_order_notional=proposal.minimum_order_notional, scenario=scenario.value,
    )
    observed_marks = {frame.timestamp: frame.perp_context.mark_price for frame in prepared.dataset.frames}
    payments = [entry for entry in result.accounting_ledger if entry.event_type == "FUNDING"]
    assert result.vault.initial_equity_quote == D("90000")
    assert result.fills and payments and result.vault.funding_quote != 0
    assert all(entry.funding_delta_quote == -entry.position_base * observed_marks[entry.timestamp] * rate
               for entry in payments)
    assert sum(entry.funding_delta_quote for entry in payments) == result.vault.funding_quote
