"""Independent arithmetic and accepted-ledger boundary checks for stress analytics."""
from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction
import json
from types import SimpleNamespace

import pytest

from app.accounting import AccountingConfig, AccountingService
from app.execution.models import Fill, StrategyOrder
from app.market_data.market_universe_contracts import MarketInstrumentIdentity
from app.portfolio_research.capital import PortfolioCapitalPartition, PortfolioPartitionAllocation, reconcile_partitions
from app.portfolio_research.generalized import PortfolioScenarioClock
from app.portfolio_research.generalized_stress_finance import _event_totals, _ledger_flows, _Reporter, _risk
from app.portfolio_research.valuation import LegNotionalExposure, PortfolioReportingAssumptions, aggregate_notional_exposure
from app.risk.market_risk_contracts import RiskFinancialUnit
from phase2101_portfolio_compatibility import unit

AS_OF = datetime(2026, 1, 1, tzinfo=UTC)


def _reporter(*, rate="2500", multiplier=None):
    usdc = RiskFinancialUnit.model_validate_json(json.dumps(unit("USDC")))
    eth = RiskFinancialUnit.model_validate_json(json.dumps(unit("ETH")))
    conversions = () if rate is None else ({
        "source_unit": eth, "target_unit": usdc, "target_units_per_source_unit": rate, "valuation_at": AS_OF,
    },)
    reporting = PortfolioReportingAssumptions(reporting_unit=usdc, conversions=conversions)
    parts = (SimpleNamespace(partition_id="core", unit=usdc), SimpleNamespace(partition_id="hip", unit=eth))
    return _Reporter(reporting, parts, multiplier)


def test_independent_funding_receipts_and_payments():
    result = _event_totals((
        ("funding_received", Decimal(120), "SAME_UNIT"),
        ("funding_paid", Decimal(80), "SAME_UNIT"),
        ("funding_paid", Decimal(20), "SAME_UNIT"),
    ), _reporter())
    assert result["funding_received"].exact_complete_total == Fraction(120)
    assert result["funding_paid"].exact_complete_total == Fraction(100)
    assert result["net_funding"].exact_complete_total == Fraction(20)


@pytest.mark.parametrize("rate,complete", [("2500", True), (None, False)])
def test_independent_mixed_collateral_funding(rate, complete):
    reporter = _reporter(rate=rate)
    events = []
    for partition_id, native in (("core", Decimal(100)), ("hip", Decimal("0.04"))):
        factor, reason, *_ = reporter.rate(partition_id, AS_OF)
        events.append(("funding_received", native * factor if factor is not None else None, reason))
    funding = _event_totals(events, reporter)["net_funding"]
    if complete:
        assert funding.status == "COMPLETE" and funding.exact_complete_total == Fraction(200)
    else:
        assert funding.status == "PARTIAL" and funding.exact_complete_total is None
        assert funding.exact_valued_subtotal == Fraction(100)


def test_collateral_haircut_does_not_modify_native_units():
    balances = (("core", Decimal(100_000)), ("hip", Decimal(20)))
    baseline = _reporter().closing(balances, AS_OF)
    stressed = _reporter(multiplier=lambda _: {"hip": Decimal("0.8")}).closing(balances, AS_OF)
    assert baseline.exact_complete_total == Fraction(150_000)
    assert stressed.exact_complete_total == Fraction(140_000)
    assert baseline.exact_complete_total - stressed.exact_complete_total == Fraction(10_000)
    assert balances[1][1] == Fraction(20)


@pytest.mark.parametrize("interval,side,rate,expected", [
    (2, "BID", "0.004", Fraction(-8)),
    (4, "ASK", "0.004", Fraction(8)),
    (4, "BID", "-0.004", Fraction(8)),
])
def test_funding_uses_the_position_before_same_frame_immediate_fills(interval, side, rate, expected):
    clock = PortfolioScenarioClock(start_at=AS_OF, frame_count=interval + 1)
    start, *_, boundary = clock.frame_times()
    account = AccountingService("fixture", config=AccountingConfig(
        paper_funding_accounting_enabled=True, paper_funding_interval_seconds=interval, paper_fee_model_enabled=True,
    ), clock=lambda: start)
    frames = tuple(SimpleNamespace(timestamp=timestamp, perp_context=SimpleNamespace(
        updated_at=timestamp, version=index, mark_price=Decimal(1000), funding_rate=Decimal(rate),
    )) for index, timestamp in enumerate(clock.frame_times(), start=1))
    account.observe_funding(frames[0].perp_context)
    maker = Fill(client_order_id="rested", market="fixture", side=side, timestamp=clock.frame_times()[1],
                 price=Decimal(1000), size=Decimal(2), liquidity="MAKER")
    account.ingest_fill(maker)
    account.observe_funding(frames[-1].perp_context)
    taker = Fill(client_order_id="immediate", market="fixture", side=side, timestamp=boundary,
                 price=Decimal(1000), size=Decimal(3), liquidity="TAKER")
    account.ingest_fill(taker)

    dataset = SimpleNamespace(frames=frames, fingerprint="fixture-dataset")
    inputs = SimpleNamespace(dataset=dataset, simulation=SimpleNamespace(accounting=account.config))
    spec = SimpleNamespace(assumptions=SimpleNamespace(economics=SimpleNamespace(funding_interval_seconds=interval)))
    simulation = SimpleNamespace(accounting_ledger=account.ledger.entries(20), dataset_fingerprint=dataset.fingerprint,
                                 fills=[fill.model_dump() for fill in (maker, taker)])
    rows = list(_ledger_flows(clock, spec, SimpleNamespace(simulation=simulation), inputs))
    assert [name for name, *_ in rows] == ["maker_fees", "funding_paid" if expected < 0 else "funding_received", "taker_fees"]
    assert rows[0][2] == Fraction(1, 5) and rows[2][2] == Fraction(9, 10)
    ledger = rows[1][1]
    assert ledger.funding_delta_quote == expected
    assert ledger.position_base == Fraction(2 if side == "BID" else -2)
    assert ledger.timestamp == boundary
    simulation.accounting_ledger = tuple(row.model_copy(update={"funding_delta_quote": Decimal(0)})
                                         if row == ledger else row for row in simulation.accounting_ledger)
    with pytest.raises(ValueError, match="funding payment"):
        list(_ledger_flows(clock, spec, SimpleNamespace(simulation=simulation), inputs))


def test_partial_reporting_preserves_known_negative_equity_and_native_deficits():
    reporter = _reporter(rate=None)
    partition = SimpleNamespace(partition_id="hip", unit=reporter.partitions["hip"].unit, initial_capital=Decimal(20),
                                equity=Decimal(-2), encumbrance_deficit=Decimal(2), reservation_deficit=Decimal(1),
                                used_capital=Decimal(1), reserved_margin=Decimal(1), reserved_quote_capital=Decimal(1),
                                spendable_capital=Decimal(0))
    frame = SimpleNamespace(timestamp=AS_OF, partitions=(partition,))
    leg = SimpleNamespace(identity=SimpleNamespace(stable_key="fixture"), ending=SimpleNamespace(equity=Decimal(-2)))
    execution = SimpleNamespace(frames=(frame,), legs=(leg,), exposure=SimpleNamespace(
        maximum_market_concentration=None, maximum_dex_concentration=None,
    ))
    missing = reporter.closing((("hip", Decimal(-2)),), AS_OF)
    closing = dict.fromkeys(("equity", "gross_exposure", "initial_capital", "opening_equity"), missing)
    risk = _risk(SimpleNamespace(config=SimpleNamespace(risk_limits=None)), execution, (), closing, reporter, reporter)
    assert risk.evidence == "BLOCKED" and risk.decision == "HALT"
    assert risk.known_breaches == ("NEGATIVE_EQUITY:fixture", "ENCUMBRANCE_DEFICIT:hip", "RESERVATION_DEFICIT:hip")
    assert risk.max_drawdown_fraction is None


def test_trading_pnl_fees_and_funding_reconcile_without_reservation_loss():
    clock = PortfolioScenarioClock(start_at=AS_OF, frame_count=4)
    start, exit_at, funding_at, finish = clock.frame_times()
    account = AccountingService("fixture", config=AccountingConfig(
        paper_initial_equity_quote=Decimal(100_000), paper_fee_model_enabled=True, paper_funding_accounting_enabled=True,
        paper_maker_fee_bps=Decimal("31.25"), paper_taker_fee_bps=Decimal("31.25"), paper_funding_interval_seconds=2,
    ), clock=lambda: finish)
    fills = (
        Fill(client_order_id="bid", market="fixture", side="BID", price=Decimal(1000), size=Decimal(20),
             timestamp=start, liquidity="MAKER"),
        Fill(client_order_id="ask", market="fixture", side="ASK", price=Decimal(1200), size=Decimal(10),
             timestamp=exit_at, liquidity="TAKER"),
    )
    for fill in fills:
        account.ingest_fill(fill)
    account.observe_execution_fills(fills)
    account.accrue_funding(effective_at=funding_at, mark=Decimal(2000), rate=Decimal("0.01"))
    account.mark(Decimal(950), observed_at=finish)
    account.reserve(existing=(StrategyOrder(client_order_id="resting", market="fixture", side="BID",
                                           price=Decimal(940), size=Decimal(1), created_at=finish),))
    vault = account.snapshot()
    assert tuple(map(Fraction, (vault.realized_pnl_quote, vault.unrealized_pnl_quote, vault.fees_quote,
                                vault.funding_quote))) == (2000, -500, 100, -200)
    assert vault.reserved_capital_quote > 0
    assert Fraction(vault.equity_quote) == 100_000 + 2_000 - 500 - 100 - 200 == 101_200


def test_cross_asset_gross_and_signed_notional_have_separate_meaning():
    reporter = _reporter()
    reporting_unit = reporter.reporting_unit
    positions = (("BTC", "", "CORE_PERP", "core", "12", 60_000),
                 ("BTC", "xyz", "HIP3_PERP", "hip", "-30", -40_000))
    partitions, allocations, exposures = [], [], []
    for coin, dex, kind, key, amount, signed in positions:
        identity = MarketInstrumentIdentity(network="MAINNET", instrument_type=kind, dex=dex, instrument_name=coin)
        partitions.append(PortfolioCapitalPartition(
            partition_id=key, capital_pool_id=key, network="MAINNET", dex=dex, unit=reporting_unit,
            collateral_requirement="HYPOTHETICAL", margin_mode="ISOLATED", initial_capital=100_000,
        ))
        allocations.append(PortfolioPartitionAllocation(
            partition_id=key, instrument=identity, unit=reporting_unit, amount=80_000,
        ))
        exposures.append(LegNotionalExposure(instrument=identity, partition_id=key, unit=reporting_unit,
                                             valuation_at=AS_OF, base_quantity=amount, signed_notional=signed))
    snapshots = reconcile_partitions(tuple(partitions), tuple(allocations), tuple(leg.instrument for leg in exposures))
    exposure = aggregate_notional_exposure(snapshots, tuple(exposures), reporter.assumptions, valuation_at=AS_OF)
    assert exposure.gross.exact_complete_total == Fraction(100_000)
    assert exposure.signed.exact_complete_total == Fraction(20_000)
    assert exposure.net_interpretation == "ARITHMETIC_SIGNED_NOTIONAL_ONLY"
    assert {leg.base_quantity for leg in exposure.legs} == {Decimal(12), Decimal(-30)}
