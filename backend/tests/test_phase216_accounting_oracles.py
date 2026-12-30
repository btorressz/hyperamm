from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from types import SimpleNamespace

import pytest

from app.accounting import AccountingConfig, AccountingService
from app.amm.discretizer import compile_quotes
from app.amm.liquidity_curve import sample_curve
from app.amm.models import AmmModel, VirtualPool
from app.execution.models import OrderRequest
from app.execution.paper import PaperExecutionAdapter
from app.execution.research import PaperExecutionAssumptions
from app.market_data.market_risk_metadata import normalize_spot_tokens
from app.portfolio_research.capital import reconcile_partitions
from app.portfolio_research.generalized_execution import observed_capital, partition_capital
from phase212_portfolio_compatibility import PREFIX, run_input, submitted
from phase216_portfolio_acceptance import audit_execution
from test_phase183b_market_risk_metadata import market_wire, spot_wire
from test_phase186h_market_summaries import SummaryProvider
from test_phase210_generalized_preview import accepted, clock, portfolio, portfolio_draft, scoped  # noqa: F401
from test_phase211_capital import BTC, PAPER_UNIT, allocation, partition
from test_phase212_coordination import mixed_draft
from test_phase212_engine_frames import compiled_inputs


@pytest.mark.parametrize("model", list(AmmModel))
def test_curve_geometry_and_executable_lots_against_independent_values(model):
    # Known fair-value starting reserves, 100 base and 10,000 quote. Prices
    # are exactly tick-aligned. Only sizes encounter lot rounding here.
    pool = VirtualPool(reserve_base=100, reserve_quote=10000, k=1000000, reference_price=100)
    curve = sample_curve(pool, Decimal(100), 3, Decimal(300), model, Decimal(8), Decimal(50), Decimal(250))
    quotes = compile_quotes(pool, Decimal(100), model, 3, Decimal(300), Decimal(9), Decimal("0.01"), 4,
                            Decimal(8), Decimal(50), Decimal(250), base_order_size=Decimal(1))
    for side, direction in (("BID", -1), ("ASK", 1)):
        prices = [100 + direction * step for step in (1, 2, 3)]
        with localcontext() as ctx:
            ctx.prec = 60
            targets = [Decimal(100) * (Decimal(100) / price).sqrt() for price in prices]
            deltas = [abs(new - old) for old, new in zip([Decimal(100), *targets[:-1]], targets, strict=True)]
            if model is AmmModel.CONCENTRATED:
                # The clamped normalized distances are exactly 1/4, 3/4, 1.
                deltas = [delta / factor for delta, factor in zip(deltas, (Decimal("1.5"), Decimal("5.5"), 9), strict=True)]
            weights = [delta / sum(deltas) for delta in deltas]
            expected_sizes = [Fraction(int((1 + 6 * weight) * 10000), 10000) for weight in weights]
        points = [point for point in curve if point.side == side]
        assert [point.price for point in points] == prices
        for point, target, weight in zip(points, targets, weights, strict=True):
            assert abs(Fraction(point.target_base) - Fraction(target)) < Fraction(1, 10**23)
            assert abs(Fraction(point.weight) - Fraction(weight)) < Fraction(1, 10**23)
        assert [Fraction(quote.size) for quote in quotes if quote.side == side] == expected_sizes


async def _accepted_run(portfolio, draft, execution=PaperExecutionAssumptions()):
    preview = (await accepted(portfolio, draft)).model_dump(mode="json")
    response = await submitted(portfolio, "/run", run_input(preview) | {"execution_assumptions": execution.model_dump(mode="json")})
    wire = response.json()
    return wire, audit_execution(preview, wire["execution"])


@pytest.mark.parametrize("mode", ("BASELINE", "MODELED_CROSSING"))
async def test_active_mixed_portfolio_reconciles_actual_orders_and_accounting(portfolio, mode):
    draft = await mixed_draft(portfolio)
    draft["clock"].update(frame_count=30, interval_seconds=1, valuation_stride_frames=1)
    draft["partitions"][0]["reservation_capacity"] = "6000"
    start = datetime.fromisoformat(draft["clock"]["start_at"])
    rate, = draft["reporting"]["conversions"]
    if mode == "MODELED_CROSSING":
        draft["reporting"]["conversions"] = [rate | {"valuation_at": (start + timedelta(seconds=i)).isoformat()}
                                             for i in (0, 4, 8, 12, 16, 20, 24, 29)]
        # Independent PAPER and reporting rates, with a repeating native conversion.
        draft["legs"][2]["assumptions"]["paper_quote_per_partition_unit"] = "2499"
    else:
        quote_unit = draft["reporting"]["reporting_unit"]
        draft["reporting"]["conversions"] = []
        draft["partitions"][1].update(unit=quote_unit, initial_capital="50000")
        draft["allocations"][2].update(unit=quote_unit, amount="35000")
        draft["legs"][2]["assumptions"]["paper_quote_per_partition_unit"] = "1"
    for index, spec in enumerate(draft["legs"]):
        signed_rate = ("0.0003", "0", "-0.0003")[index]
        settings = spec["assumptions"]
        settings.update(scenario="HIGH_VOLATILITY", funding_rate=signed_rate, movement_multiplier="3")
        settings["economics"].update(funding_interval_seconds=(4, 6, 8)[index], maker_fee_bps="1", taker_fee_bps="3")
        settings["controls"]["max_distance_bps"] = "25"
    draft["legs"][0]["assumptions"]["research_risk"] = {
        "mode": "HYPOTHETICAL", "margin_mode": "ISOLATED", "capital_paper_quote": "40000",
        "initial_margin_fraction": "0.2", "maintenance_margin_fraction": "0.1",
    }
    execution = (PaperExecutionAssumptions(mode=mode, depth_sensitive=True, max_fill_fraction="0.5", cancel_latency_ms=3000)
                 if mode == "MODELED_CROSSING" else PaperExecutionAssumptions())
    wire, looked_up = await _accepted_run(portfolio, draft, execution)
    arms = wire["execution"]
    assert {leg["amm_model"] for leg in arms["legs"]} == {"CONSTANT_PRODUCT", "CONCENTRATED"}
    assert looked_up["legs"][0]["margin_mode"] == "HYPOTHETICAL"
    assert looked_up["unshocked_reporting"]["equity"] is not None
    assert (looked_up["unshocked_reporting"]["max_drawdown_fraction"] is None) == execution.modeled
    assert any(leg.get("resting_fills", 0) for leg in looked_up["legs"])
    assert any(Fraction(leg["paper"]["funding"]) for leg in looked_up["legs"])
    assert any(item["reason"] == "RESERVATION_CAPACITY" for frame in arms["frames"]
               for leg in frame["legs"] for item in leg["decisions"])
    field = "taker_fees" if execution.modeled else "maker_fees"
    assert sum(Fraction(leg["paper"][field]) for leg in looked_up["legs"]) > 0
    if execution.modeled:
        assert any(leg["partial_orders"] for leg in looked_up["legs"])
        assert any(leg["simulation"]["pending_cancellation_deadlines"] for leg in arms["legs"])
        assert any(Fraction(frame["legs"][2]["ending"]["reservation_conversion_residual"]) for frame in arms["frames"])


async def test_source_constrained_margin_is_reconstructed_in_collateral_units(portfolio, monkeypatch):
    spot = spot_wire()
    portfolio.provider.markets[""] = market_wire()
    provider_call = SummaryProvider.__call__

    def with_spot(provider, method, dex, deadline):
        if method == "spotMeta":
            provider.calls.append((method, dex))
            return spot
        return provider_call(provider, method, dex, deadline)

    monkeypatch.setattr(SummaryProvider, "__call__", with_spot)
    draft = await portfolio_draft(portfolio)
    token = normalize_spot_tokens(spot, network="MAINNET", observed_at=portfolio.clock.now)[0]
    unit = token.financial_unit().model_dump(mode="json")
    draft["partitions"][0].update(unit=unit, collateral_requirement="RESOLVED", margin_mode="ISOLATED")
    draft["allocations"][0].update(unit=unit, amount="68000")
    draft["legs"][0]["assumptions"]["research_risk"] = {
        "mode": "SOURCE_CONSTRAINED", "margin_mode": "ISOLATED", "capital_paper_quote": "34000", "leverage": "5",
        "valuation": {"collateral_unit": unit, "collateral_per_paper_quote": "2"},
    }
    draft["reporting"] = {"reporting_unit": unit}
    wire, audited = await _accepted_run(portfolio, draft)
    assert audited["legs"][0]["margin_mode"] == "SOURCE_CONSTRAINED"
    assert Fraction(audited["legs"][0]["native"]["equity"]) == 68000
    assert Fraction(audited["unshocked_reporting"]["equity"]) == 500000
    assert wire["execution"]["legs"][0]["simulation"]["orders"]
    assert Fraction(wire["execution"]["legs"][0]["research_risk"]["final_snapshot"]["margin"]["projected_initial"]) > 0


@pytest.mark.parametrize(("field", "reason"), (
    ("max_capital_utilization", "CAPITAL_UTILIZATION"),
    ("max_leg_gross_exposure", "LEG_GROSS_EXPOSURE"),
    ("max_portfolio_gross_exposure", "PORTFOLIO_GROSS_EXPOSURE"),
    ("max_market_exposure_fraction", "MARKET_CONCENTRATION"),
    ("max_dex_exposure_fraction", "DEX_CONCENTRATION"),
))
async def test_limits_stop_real_first_frame_submissions(portfolio, field, reason):
    draft = await mixed_draft(portfolio)
    threshold = Fraction(1, 1_000_000)
    draft["risk_limits"] = {field: "0.000001"}
    if "gross" in field:
        draft["risk_limits"]["exposure_unit"] = draft["reporting"]["reporting_unit"]
    wire, _ = await _accepted_run(portfolio, draft)
    execution = wire["execution"]
    first = execution["frames"][0]
    total_spendable = Fraction(40000 + 30000 + 14 * 2500)
    assert all(detail["decisions"] and detail["local_risk_state"] != "HALT" for detail in first["legs"])
    for index, detail in enumerate(first["legs"]):
        assert not detail["authorized_quotes"]
        for item in detail["decisions"]:
            price, size = map(Fraction, item["quote"][2:])
            if field == "max_capital_utilization":
                assert price * size > threshold * (70000 if index < 2 else 14 * 2500)
            elif "gross" in field:
                assert size * Fraction(detail["ending"]["mark_quote"]) > threshold
            else:
                assert size * Fraction(detail["ending"]["mark_quote"]) > threshold * total_spendable
            assert item["reason"] == reason
    assert not any(order["created_at"] == first["timestamp"] for leg in execution["legs"] for order in leg["simulation"]["orders"])


async def test_allocation_fraction_uses_declared_native_partition_capital(portfolio):
    draft = await mixed_draft(portfolio)
    balances = {part["partition_id"]: Fraction(part["initial_capital"]) for part in draft["partitions"]}
    fractions = (Fraction(row["amount"]) / balances[row["partition_id"]] for row in draft["allocations"])
    assert max(fractions) == Fraction(7, 10)
    draft["risk_limits"] = {"max_allocation_fraction": "0.7"}
    assert (await portfolio.client.post(PREFIX + "/preview", json=draft)).status_code == 200
    draft["risk_limits"]["max_allocation_fraction"] = "0.699999999999999999"
    response = await portfolio.client.post(PREFIX + "/preview", json=draft)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "CONFIGURATION_INVALID"


async def test_combined_monetary_ceiling_restricts_individually_feasible_ladders(portfolio):
    draft = await mixed_draft(portfolio)
    draft["risk_limits"] = {"max_portfolio_gross_exposure": "3600", "exposure_unit": draft["reporting"]["reporting_unit"]}
    wire, _ = await _accepted_run(portfolio, draft)
    first = wire["execution"]["frames"][0]
    full, prior = [], Fraction(0)
    rejected = set()
    for detail in first["legs"]:
        assert detail["decisions"] and Fraction(detail["ending"]["position_base"]) == 0
        mark = Fraction(detail["ending"]["mark_quote"])
        demand = {"BID": Fraction(0), "ASK": Fraction(0)}
        selected = demand.copy()
        for item in detail["decisions"]:
            side, level, price, size = item["quote"]
            demand[side] += Fraction(size) * mark
            projected = selected | {side: selected[side] + Fraction(size) * mark}
            if prior + max(projected.values()) > 3600:
                assert item["reason"] == "PORTFOLIO_GROSS_EXPOSURE"
                rejected.add((detail["market_key"], side, level, Fraction(price), Fraction(size)))
            else:
                assert item["reason"] is None
                selected = projected
        full.append(max(demand.values()))
        prior += max(selected.values())
    assert max(full) < 3600 < sum(full)
    assert rejected and prior > 0
    submitted = {(item["market"], item["side"], item["level_index"], Fraction(item["price"]), Fraction(item["size"]))
                 for leg in wire["execution"]["legs"] for item in leg["simulation"]["orders"]
                 if item["created_at"] == first["timestamp"]}
    assert submitted and not rejected.intersection(submitted)


async def test_actual_paper_fill_and_adverse_mark_preserve_negative_partition_equity():
    frame = compiled_inputs()["dataset"].frames[0]
    now = frame.timestamp
    adapter = PaperExecutionAdapter(clock=lambda: now, assumptions=PaperExecutionAssumptions(
        mode="MODELED_CROSSING", cancel_latency_ms=3000,
    ))
    account = AccountingService(BTC.stable_key, clock=lambda: now)
    adapter.on_fill = account.ingest_fill
    adapter.update_market(frame.market)
    await adapter.submit_orders([
        OrderRequest(client_order_id="opening-sell", market=BTC.stable_key, side="ASK",
                     price=frame.market.best_bid, size=1, level_index=0),
        OrderRequest(client_order_id="resting-buy", market=BTC.stable_key, side="BID", price=100, size=3, level_index=0),
    ])
    fill, = adapter.fills.all()
    assert (fill.side, fill.size) == ("ASK", 1)
    account.observe_execution_fills((fill,))
    await adapter.cancel_orders(["resting-buy"])
    assert adapter.pending_cancellation_deadlines == {"resting-buy": now + timedelta(seconds=3)}
    now += timedelta(seconds=1)
    # An external modeled mark is applied to the already booked short. The
    # cancellation remains unresolved and the fee model is disabled.
    mark = fill.price + 150000
    account.mark(mark, observed_at=now)
    orders = tuple(await adapter.get_open_orders())
    account.reserve(existing=orders)
    vault = account.snapshot()
    trade, fee = reversed(account.ledger.entries(2))
    assert trade.position_delta_base == -1 and fee.fee_delta_quote == 0
    assert Fraction(vault.equity_quote) == 100000 + Fraction(fill.price) - Fraction(mark) == -50000

    model = SimpleNamespace(identity=BTC, assumptions=SimpleNamespace(research_risk=None, paper_quote_per_partition_unit=None))
    part = partition("core", 120000, PAPER_UNIT)
    assigned = allocation(part, BTC, 100000)
    state = SimpleNamespace(timestamp=now, vault=vault, orders=orders, margin=None, submitted_order_count=2, fill_count=1)
    observed = observed_capital(model, assigned, state)
    preview = SimpleNamespace(accounting=reconcile_partitions((part,), (assigned,), (BTC,)),
                              config=SimpleNamespace(allocations=(assigned,)))
    runtime, = partition_capital(preview, (observed,))
    assert runtime.spendable_capital == runtime.available_headroom == 0
    assert runtime.reserved_quote_capital == 100 * 3
    assert Fraction(runtime.encumbrance_deficit) == Fraction(mark) + 300
    assert runtime.equity == observed.equity + 20000 == -30000
    assert len(adapter.fills.all()) == 1


async def test_exact_cash_examples_use_actual_paper_adapter_fills_and_ledger():
    frame = compiled_inputs()["dataset"].frames[0]
    now = frame.timestamp
    account = AccountingService(BTC.stable_key, config=AccountingConfig(
        paper_fee_model_enabled=True, paper_maker_fee_bps="31.25", paper_taker_fee_bps="31.25", paper_funding_accounting_enabled=True,
        paper_funding_interval_seconds=1,
    ), clock=lambda: now)
    adapter = PaperExecutionAdapter(clock=lambda: now)
    adapter.on_fill = account.ingest_fill

    def set_top(bid, ask):
        bid, ask = Decimal(bid), Decimal(ask)
        bid_level = frame.market.book.bids[0].model_copy(update={"price": bid})
        ask_level = frame.market.book.asks[0].model_copy(update={"price": ask})
        book = frame.market.book.model_copy(update={"timestamp": now, "bids": [bid_level], "asks": [ask_level]})
        adapter.update_market(frame.market.model_copy(update={
            "best_bid": bid, "best_ask": ask, "mid_price": (bid + ask) / 2, "latest_valid_update": now, "book": book,
        }))

    set_top(1000, 1001)
    await adapter.submit_orders([OrderRequest(client_order_id="buy", market=BTC.stable_key, side="BID", price=1000, size=20)])
    assert not adapter.fills.all()
    now += timedelta(seconds=1)
    set_top(999, 1000)
    account.accrue_funding(effective_at=now, mark=Decimal(1000), rate=Decimal("-0.006"))
    set_top(1200, 1201)
    await adapter.submit_orders([OrderRequest(client_order_id="sell", market=BTC.stable_key, side="ASK", price=1200, size=10)])
    assert [(fill.size, fill.liquidity) for fill in adapter.fills.all()] == [(20, "MAKER"), (10, "TAKER")]
    account.observe_execution_fills(adapter.fills.all())

    for mark, rate in ((2000, "0.004"), (2000, "0.001"), (2200, "0.01")):
        now += timedelta(seconds=1)
        account.accrue_funding(effective_at=now, mark=Decimal(mark), rate=Decimal(rate))
    ledger = tuple(reversed(account.ledger.entries(8)))
    assert [row.event_type for row in ledger[:5]] == ["TRADE_FILL", "FEE", "FUNDING", "TRADE_FILL", "FEE"]
    flows = [Fraction(row.funding_delta_quote) for row in ledger if row.event_type == "FUNDING"]
    assert flows == [120, -80, -20, -220]
    first_three = flows[:3]
    assert (sum(max(0, value) for value in first_three), sum(max(0, -value) for value in first_three), sum(first_three)) == (120, 100, 20)

    account.mark(Decimal(950), observed_at=now)
    vault = account.snapshot()
    assert vault.position_base == 10
    assert (vault.realized_pnl_quote, vault.unrealized_pnl_quote, vault.fees_quote, vault.funding_quote) == (2000, -500, 100, -200)
    assert vault.equity_quote == 100000 + 2000 - 500 - 100 - 200 == 101200
