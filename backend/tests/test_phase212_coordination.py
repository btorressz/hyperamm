"""Check actual quote admission, partial fills and native financial reconciliation."""
from copy import deepcopy
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from fractions import Fraction
from types import SimpleNamespace

import pytest

from app.amm.models import AmmModel
from app.api.research_jobs import CompletionHeader
from app.execution.paper import PaperExecutionAdapter
from app.execution.research import PaperExecutionAssumptions
from app.portfolio_research.execution import GeneralizedPortfolioExecutionResult
from app.portfolio_research.generalized_execution import _capital, _constraint, convert_to_partition, execute_generalized_portfolio
from app.portfolio_research.generalized_execution_models import PortfolioExecutionEvidence
from app.portfolio_research.generalized_preview import _leg_assessment
from app.recovery.journal import ResearchJournal
from app.simulation.asset_presets import AssetPresetRequest, build_asset_preset
from app.simulation.engine import SimulationEngine
from phase2101_portfolio_compatibility import prepared_draft
from test_phase183b_market_risk_metadata import market_wire
from test_phase191_journal import root  # noqa: F401
from test_phase210_generalized_preview import accepted, clock, portfolio, portfolio_draft, scoped  # noqa: F401


async def coordinated(preview, execution=None):
    inputs = tuple(_leg_assessment(preview.config, leg, allocation, evidence.source, preview.evaluated_at).finish()
                   for leg, allocation, evidence in zip(preview.config.legs, preview.config.allocations, preview.legs, strict=True))
    output = await execute_generalized_portfolio(SimulationEngine(), preview, inputs, execution_assumptions=execution)
    PortfolioExecutionEvidence.model_validate_json(output.model_dump_json()).verify(preview, execution)
    return output


async def mixed_draft(portfolio):
    core = market_wire()
    core["universe"][0]["szDecimals"] = 5
    portfolio.provider.inventory = [None, {"name": "xyz"}]
    portfolio.provider.markets = {"": core, "xyz": market_wire("xyz", coin="xyz:CRYPTO", index=268, mode="noCross")}
    return await prepared_draft(portfolio)


async def test_shared_reservation_budget_blocks_real_paper_submissions(portfolio, monkeypatch):
    draft = await mixed_draft(portfolio)
    draft["clock"]["frame_count"] = 20
    draft["partitions"][0]["reservation_capacity"] = "6000"
    for spec in draft["legs"]:
        leg = spec["assumptions"]
        leg.update(scenario="POSITIVE_FUNDING_STRESS", funding_rate="0.0003", movement_multiplier="3")
        leg["economics"]["funding_interval_seconds"] = 4
        leg["controls"]["max_distance_bps"] = "25"

    attempted, submit = set(), PaperExecutionAdapter.submit_orders

    async def capture(adapter, requests):
        for item in requests:
            attempted.add((adapter.clock(), item.market, item.side, item.level_index, item.price, item.size))
        return await submit(adapter, requests)

    monkeypatch.setattr(PaperExecutionAdapter, "submit_orders", capture)
    preview = await accepted(portfolio, draft)
    output = await coordinated(preview)
    decisions = [(frame.timestamp, leg, row) for frame in output.frames for leg in frame.legs
                 for row in leg.decisions if row.reason == "RESERVATION_CAPACITY"]
    assert decisions and {leg.market_key for _, leg, _ in decisions} == {output.legs[1].identity.stable_key}
    assert all((timestamp, leg.market_key, *row.quote) not in attempted for timestamp, leg, row in decisions)
    assert all(frame.partitions[0].reserved_quote_capital <= 6000 for frame in output.frames)
    assert all(frame.partitions[0].unallocated_reserve == 30000 for frame in output.frames)
    assert output.legs[0].simulation.metrics.fill_count > 0
    assert output.legs[1].status == "COMPLETED_WITH_RESTRICTIONS"
    assert output.legs[2].simulation.orders

    # Each locally accepted ladder fits independently on the first frame.
    opening = output.frames[0].legs
    demands = [sum(Fraction(row.quote[2]) * Fraction(row.quote[3]) for row in leg.decisions) for leg in opening[:2]]
    assert max(demands) < 6000 < sum(demands)
    assert all(row.reason is None for row in opening[0].decisions)
    assert any(row.reason == "RESERVATION_CAPACITY" for row in opening[1].decisions)

    reordered = deepcopy(draft)
    for field in ("legs", "allocations", "partitions"):
        reordered[field].reverse()
    assert (await coordinated(await accepted(portfolio, reordered))).model_dump_json() == output.model_dump_json()

    damaged = output.model_dump(mode="json")
    decision = next(row for frame in damaged["frames"] for row in frame["legs"][1]["decisions"]
                    if row["reason"] == "RESERVATION_CAPACITY")
    decision["reason"] = "ALLOCATION_HEADROOM"
    with pytest.raises(ValueError, match="prequote decision"):
        PortfolioExecutionEvidence.model_validate(damaged).verify(preview)
    damaged = output.model_dump(mode="json")
    damaged["frames"][0]["legs"][0]["quote_authorization"]["risk_fingerprint"] = "b" * 64
    with pytest.raises(ValueError, match="local authorization evidence"):
        PortfolioExecutionEvidence.model_validate(damaged).verify(preview)


async def test_modeled_partial_fills_cancellations_fees_and_funding(portfolio, root):
    portfolio.app.add_middleware(CompletionHeader)
    draft = await portfolio_draft(portfolio)
    assumptions = draft["legs"][0]["assumptions"]
    preset = build_asset_preset(AssetPresetRequest(
        family="CRYPTO", amm_model=AmmModel.CONSTANT_PRODUCT, simulated_reference_price="60000",
        minimum_order_notional="100", capital_quote="90000",
    ), sz_decimals=5).model_dump(mode="json")
    assumptions.update({key: preset[key] for key in ("classification", "controls", "economics", "synthetic_top_depth_quote")})
    assumptions.update(scenario="POSITIVE_FUNDING_STRESS", simulated_reference_price="60000", minimum_order_notional="100",
                       book_levels_per_side=4, movement_multiplier="3", funding_rate="0.00045")
    assumptions["controls"]["max_distance_bps"] = "8"
    draft["clock"].update(frame_count=30, interval_seconds=1)
    draft["allocations"][0]["amount"] = "90000"
    execution = PaperExecutionAssumptions(mode="MODELED_CROSSING", depth_sensitive=True,
                                          max_fill_fraction="0.5", cancel_latency_ms=3000)
    preview = (await accepted(portfolio, draft)).model_dump(mode="json")
    payload = {"config": preview["config"], "expected": preview["binding"], "evaluated_at": preview["evaluated_at"],
               "execution_assumptions": execution.model_dump(mode="json")}
    with ResearchJournal(root) as journal:
        portfolio.app.state.research_journal = portfolio.executor.journal = journal
        response = await portfolio.client.post("/portfolio-research/generalized/run", json=payload)
        assert response.is_success, response.text
        job, retained = journal.lookup(response.headers["X-Research-Job-Id"])
        assert job.state == "COMPLETED" and retained["result"] == response.json()
    result = GeneralizedPortfolioExecutionResult.model_validate_json(response.content).execution
    simulation = result.legs[0].simulation
    partials = [item for item in simulation.orders if 0 < Fraction(item["filled_size"]) < Fraction(item["size"])]
    assert partials and any(item["status"] == "CANCELLED" for item in partials)
    assert simulation.vault.funding_quote > 0
    assert simulation.vault.fees_quote > 0

    position = sum(Fraction(fill["size"]) * (1 if fill["side"] == "BID" else -1) for fill in simulation.fills)
    pending = sum(Fraction(item["price"]) * (Fraction(item["size"]) - Fraction(item["filled_size"]))
                  for item in simulation.orders if item["status"] in ("OPEN", "PARTIALLY_FILLED"))
    used = abs(position) * Fraction(simulation.vault.mark_price)
    end = result.legs[0].ending
    assert Fraction(simulation.vault.position_base) == position
    assert Fraction(simulation.vault.reserved_capital_quote) == pending + used
    assert Fraction(end.reserved_quote_capital) == pending
    assert Fraction(end.used_capital) == used
    assert Fraction(end.available_headroom) == min(90000, Fraction(end.equity)) - used - pending
    assert result.partitions[0].equity == result.partitions[0].initial_capital + end.net_pnl


async def test_missing_common_value_restricts_portfolio_at_decision_time(portfolio):
    draft = await mixed_draft(portfolio)
    draft["risk_limits"] = {"exposure_unit": draft["reporting"]["reporting_unit"], "max_portfolio_gross_exposure": "30000"}
    result = await coordinated(await accepted(portfolio, draft))
    assert any(leg.authorized_quotes for leg in result.frames[0].legs)
    assert not any(leg.authorized_quotes for frame in result.frames[1:] for leg in frame.legs)
    assert {row.reason for frame in result.frames[1:] for leg in frame.legs for row in leg.decisions} == {"VALUATION_UNAVAILABLE"}
    assert result.exposure.gross.exact_complete_total is None
    assert result.equity.status == "PARTIAL"
    assert result.equity.exact_complete_total is None

    draft["risk_limits"] = {"exposure_unit": draft["reporting"]["reporting_unit"], "max_leg_gross_exposure": "30000"}
    leg_only = await coordinated(await accepted(portfolio, draft))
    assert any(leg.authorized_quotes for frame in leg_only.frames[1:] for leg in frame.legs[:2])
    assert not any(frame.legs[2].authorized_quotes for frame in leg_only.frames[1:])


def test_conservative_quote_conversion_and_loss_depleted_capital():
    assumptions = SimpleNamespace(research_risk=None, paper_quote_per_partition_unit=Decimal(3))
    quote = Decimal(10)
    requirement, residual = convert_to_partition(assumptions, quote, ROUND_CEILING)
    assert Fraction(requirement) == Fraction(3333333333333333334, 10**18)
    assert Fraction(residual) == Fraction(quote) - 3 * Fraction(requirement)
    loss, _ = convert_to_partition(assumptions, -quote, ROUND_FLOOR)
    assert loss == -requirement

    exposure = SimpleNamespace(current_position_notional=Decimal(900), gross_quote_notional=Decimal(600),
                               projected_long_notional=Decimal(1100), projected_short_notional=Decimal(500))
    state = SimpleNamespace(vault=SimpleNamespace(position_base=Decimal(9), mark_price=Decimal(100),
                            net_pnl_quote=Decimal(-61000), equity_quote=Decimal(-1000)),
                            submitted_order_count=2, fill_count=1, orders=("one",))
    observed = _capital(SimpleNamespace(assumptions=assumptions), SimpleNamespace(amount=Decimal(20000)),
                        state, exposure, margin=None)
    assert Fraction(observed.equity) == -Fraction(333333333333333333334, 10**18)
    assert observed.available_headroom == observed.spendable_capital == 0
    assert observed.encumbrance_deficit == 500


def test_gross_utilization_and_concentration_use_current_dedicated_capital():
    def cap(gross, budget=40000, used=0, pending=0):
        return SimpleNamespace(worst_case_gross_exposure=Decimal(gross), spendable_capital=Decimal(budget),
                               reserved_quote_capital=Decimal(pending), reserved_margin=Decimal(0),
                               encumbrance_deficit=Decimal(0), encumbered=Decimal(used + pending))

    def policy(**limits):
        fields = ("max_capital_utilization", "max_leg_gross_exposure", "max_portfolio_gross_exposure",
                  "max_market_exposure_fraction", "max_dex_exposure_fraction")
        return SimpleNamespace(
            allocations=(SimpleNamespace(partition_id="A"), SimpleNamespace(partition_id="B")),
            legs=(SimpleNamespace(identity=SimpleNamespace(dex="")), SimpleNamespace(identity=SimpleNamespace(dex="xyz"))),
            risk_limits=SimpleNamespace(**({field: None for field in fields} | limits)),
        )

    # Positions of +60,000 and -40,000 together have gross 100,000.
    snapshots = [cap(60000), cap(40000)]
    rates, capacity = (Decimal(1), Decimal(1)), {"A": 40000, "B": 40000}
    assert _constraint(policy(max_portfolio_gross_exposure=90000), 0, snapshots, capacity, snapshots[0], False,
                       rates) == "PORTFOLIO_GROSS_EXPOSURE"
    assert _constraint(policy(max_portfolio_gross_exposure=90000), 0, snapshots, capacity, snapshots[0], True, rates) is None
    assert _constraint(policy(max_leg_gross_exposure=50000), 0, snapshots, capacity, snapshots[0], False,
                       rates) == "LEG_GROSS_EXPOSURE"
    assert _constraint(policy(max_market_exposure_fraction=Decimal("0.5")), 0, snapshots, capacity, snapshots[0],
                       False, rates) == "MARKET_CONCENTRATION"
    assert _constraint(policy(max_dex_exposure_fraction=Decimal("0.6")), 0, snapshots, capacity, snapshots[0],
                       False, rates) == "DEX_CONCENTRATION"
    assert _constraint(policy(max_capital_utilization=Decimal("0.5")), 0, snapshots, capacity,
                       cap(60000, budget=500, used=200, pending=60), False, rates) == "CAPITAL_UTILIZATION"
