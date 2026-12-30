from datetime import timedelta
from decimal import Decimal, localcontext
from fractions import Fraction

import pytest

from app.market_data.market_universe_contracts import MarketInstrumentIdentity
from app.portfolio_research.capital import (
    PartitionAccountingSnapshot, PartitionCapitalUse, PartitionReservation, PartitionReservationRelease,
    PortfolioCapitalPartition, PortfolioPartitionAllocation, bind_partition_financial_sources,
    reconcile_partition_accounting, reconcile_partitions, release_capital, reserve_capital,
)
from app.portfolio_research.valuation import (
    LegNotionalExposure, PortfolioConversionAssumption, PortfolioPartitionValue, PortfolioReportingAssumptions,
    aggregate_initial_capital, aggregate_notional_exposure, aggregate_partition_values,
)
from app.risk.market_risk_contracts import RiskFinancialUnit
from test_phase183b_market_risk_metadata import NOW, OTHER, USDC, market_wire, observation


def instrument(name, dex="", network="MAINNET"):
    return MarketInstrumentIdentity(network=network, instrument_type="HIP3_PERP" if dex else "CORE_PERP",
                                    dex=dex, instrument_name=name)


def unit(symbol, token, network="MAINNET"):
    return RiskFinancialUnit(network=network, kind="EXCHANGE_ASSET", symbol=symbol,
                             asset_namespace="hyperliquid.spot", asset_reference=token,
                             provenance="DECLARED_UNVERIFIED")


USDC_UNIT = unit("USDC", USDC)
OTHER_USDC = unit("USDC", OTHER)
ETH_UNIT = unit("ETH", "0x00000000000000000000000000000003")
PAPER_UNIT = RiskFinancialUnit(network="MAINNET", kind="HYPOTHETICAL_QUOTE", symbol="HYPOTHETICAL_QUOTE",
                              provenance="RESEARCH_ASSUMPTION")
BTC, ETH, HIP_BTC = instrument("BTC"), instrument("ETH"), instrument("BTC", "xyz")


def partition(key, capital, denomination=USDC_UNIT, *, dex="", **changes):
    data = dict(partition_id=key, capital_pool_id=f"pool-{key}", initial_capital=capital, network="MAINNET",
                dex=dex, unit=denomination, collateral_requirement="HYPOTHETICAL", margin_mode="ISOLATED")
    return PortfolioCapitalPartition(**(data | changes))


def allocation(part, market, amount):
    return PortfolioPartitionAllocation(partition_id=part.partition_id, instrument=market, unit=part.unit, amount=amount)


def reservation(part, market, key, amount, kind="QUOTE"):
    return PartitionReservation(partition_id=part.partition_id, instrument=market, unit=part.unit,
                                reservation_id=key, kind=kind, amount=amount)


def release(part, key, amount):
    return PartitionReservationRelease(partition_id=part.partition_id, unit=part.unit, reservation_id=key, amount=amount)


def reporting(target=USDC_UNIT, *, source=None, rate=None, at=NOW, decimals=8):
    conversions = () if source is None else (PortfolioConversionAssumption(
        source_unit=source, target_unit=target, target_units_per_source_unit=rate, valuation_at=at,
    ),)
    return PortfolioReportingAssumptions(reporting_unit=target, conversions=conversions, reporting_decimals=decimals)


def initial_fixtures():
    core = partition("core", 100_000)
    hip = partition("hip", 50_000, dex="xyz")
    return (core, hip), (allocation(core, BTC, 40_000), allocation(core, ETH, 30_000), allocation(hip, HIP_BTC, 35_000))


def bind(partitions, allocations, *finances, evaluated_at=NOW):
    by_key = {finance.identity.stable_key: finance for finance in finances}
    return bind_partition_financial_sources(partitions, allocations, by_key, evaluated_at=evaluated_at,
                                             max_age_by_stable_key={key: 60 for key in by_key})


def test_same_unit_independent_budgets_reconcile_against_fraction_oracle():
    partitions, allocations = initial_fixtures()
    snapshots = reconcile_partitions(partitions[::-1], allocations[::-1], (HIP_BTC, ETH, BTC))
    assert snapshots == reconcile_partitions(partitions, allocations, (BTC, ETH, HIP_BTC))
    assert [snapshot.partition.partition_id for snapshot in snapshots] == ["core", "hip"]
    initial, assigned, reserve = (
        sum(Fraction(getattr(snapshot, name)) for snapshot in snapshots)
        for name in ("initial_capital", "allocated_capital", "unallocated_reserve")
    )
    assert (initial, assigned, reserve) == (150_000, 105_000, 45_000)
    for snap, expected in zip(snapshots, (30_000, 15_000), strict=True):
        assert Fraction(snap.initial_capital) - sum(Fraction(row.amount) for row in snap.allocations) == expected
        assert snap.unallocated_reserve == expected
    assert snapshots[0].max_allocation_fraction == Decimal("0.4")
    assert aggregate_initial_capital(snapshots, reporting(), valuation_at=NOW).exact_complete_total == initial
    with pytest.raises(ValueError, match="exceed"):
        reconcile_partitions(partitions, (*allocations[:-1], allocation(partitions[1], HIP_BTC, 50_001)),
                             (BTC, ETH, HIP_BTC))


@pytest.mark.parametrize("malformation", ["partition", "pool", "instrument", "duplicate", "missing", "unit", "dex", "network"])
def test_malformed_capital_membership_rejected(malformation):
    partitions, allocations = initial_fixtures()
    instruments = (BTC, ETH, HIP_BTC)
    core, hip = partitions
    if malformation == "partition":
        partitions = (core, hip.model_copy(update={"partition_id": core.partition_id}))
    elif malformation == "pool":
        partitions = (core, hip.model_copy(update={"capital_pool_id": core.capital_pool_id}))
    elif malformation == "instrument":
        instruments = (BTC, ETH, BTC)
    elif malformation == "duplicate":
        allocations = (*allocations, allocations[0])
    elif malformation == "missing":
        allocations = allocations[:-1]
    elif malformation == "unit":
        allocations = (*allocations[:-1], allocations[-1].model_copy(update={"unit": OTHER_USDC}))
    elif malformation == "dex":
        partitions = (core, hip.model_copy(update={"dex": "another"}))
    else:
        partitions = (core, hip.model_copy(update={"network": "TESTNET", "unit": unit("USDC", USDC, "TESTNET")}))
    with pytest.raises(ValueError):
        reconcile_partitions(partitions, allocations, instruments)


@pytest.mark.parametrize("bad", [0, -1, True, 1000.5, "NaN", "Infinity", "1e13", "0.0000000000000000001"])
def test_positive_bounded_exact_financial_inputs(bad):
    with pytest.raises(ValueError):
        partition("bad", bad)
    with pytest.raises(ValueError):
        allocation(partition("good", 10), BTC, bad)
    with pytest.raises(ValueError):
        reporting(source=ETH_UNIT, rate=bad)


def test_fraction_oracle_survives_ambient_decimal_precision_and_serialization():
    capital = "999999999999.999999999999999999"
    first, second = "999999999999.999999999999999997", "0.000000000000000001"
    core = partition("precise", capital)
    with localcontext() as ambient:
        ambient.prec = 3
        snapshot, = reconcile_partitions((core,), (allocation(core, BTC, first), allocation(core, ETH, second)), (BTC, ETH))
        snapshot = PartitionAccountingSnapshot.model_validate_json(snapshot.model_dump_json())
    assert Fraction(snapshot.unallocated_reserve) == Fraction(capital) - Fraction(first) - Fraction(second) == Fraction(1, 10**18)
    with pytest.raises(ValueError, match="reconcile"):
        PartitionAccountingSnapshot.model_validate(snapshot.model_copy(update={"unallocated_reserve": 0}))


def test_reservation_usage_release_and_bounds_conserve_capital_at_each_transition():
    core, hip = initial_fixtures()[0]
    assigned = (allocation(core, BTC, 40_000), allocation(core, ETH, 30_000))
    used = PartitionCapitalUse(partition_id="core", instrument=BTC, unit=USDC_UNIT, amount=5000)
    base = reconcile_partition_accounting(core, assigned)
    quote = reservation(core, BTC, "q", 20_000)
    after_quote = reserve_capital(base, quote)
    assert after_quote.free_allocated_capital == 50_000 and after_quote.unallocated_reserve == 30_000
    after_margin = reserve_capital(after_quote, reservation(core, ETH, "m", 10_000, "MARGIN"))
    after_use = reconcile_partition_accounting(core, assigned, reservations=after_margin.reservations, usage=(used,))
    after_release = release_capital(after_use, release(core, "m", 6000))
    after_remove = release_capital(after_release, release(core, "q", 20_000))
    assert (after_use.reserved_quote_capital, after_use.reserved_margin, after_use.used_capital) == (20_000, 10_000, 5000)
    assert (after_release.reserved_margin, after_remove.reserved_quote_capital) == (4000, 0)
    assert after_use.capital_utilization == Decimal("0.35")
    for state in (base, after_quote, after_margin, after_use, after_release, after_remove):
        observed = sum(Fraction(getattr(state, field)) for field in (
            "unallocated_reserve", "reserved_quote_capital", "reserved_margin", "used_capital", "free_allocated_capital",
        ))
        assert Fraction(state.initial_capital) == observed == 100_000

    for invalid in (
        quote, reservation(core, BTC, "large", 40_000), reservation(hip, HIP_BTC, "foreign", 1),
        quote.model_copy(update={"unit": OTHER_USDC, "reservation_id": "wrong-unit"}),
        quote.model_copy(update={"amount": -1}),
    ):
        with pytest.raises(ValueError):
            reserve_capital(after_use, invalid)
    for invalid in (release(core, "m", 10_001), release(hip, "m", 1), release(core, "unknown", 1),
                    release(core, "m", 1).model_copy(update={"unit": OTHER_USDC})):
        with pytest.raises(ValueError):
            release_capital(after_use, invalid)


def test_reservation_capacity_cannot_use_the_unallocated_reserve():
    core = partition("core", 100, reservation_capacity=40)
    state = reconcile_partition_accounting(core, (allocation(core, BTC, 60),))
    state = reserve_capital(state, reservation(core, BTC, "reservation", 39))
    assert state.available_headroom == 1 and state.free_allocated_capital == 21
    with pytest.raises(ValueError, match="exceed"):
        reserve_capital(state, reservation(core, BTC, "excess", 2))
    with pytest.raises(ValueError, match="exceeds allocated"):
        reconcile_partition_accounting(core, (allocation(core, BTC, 39),))


def test_resolved_collateral_is_bound_to_qualified_token_even_with_same_symbol():
    core = observation(raw=market_wire(mode="normal"))
    hip_same = observation(dex="xyz", raw=market_wire("xyz", coin="xyz:BTC", mode="noCross"))
    hip_other = observation(dex="xyz", raw=market_wire("xyz", coin="xyz:BTC", index=268, mode="noCross"))
    core_part = partition("core", 100, collateral_requirement="RESOLVED", margin_mode="CROSS")
    hip_part = partition("hip", 200, dex="xyz", collateral_requirement="RESOLVED", margin_mode="NO_CROSS")
    allocations = (allocation(core_part, BTC, 70), allocation(hip_part, HIP_BTC, 20))
    bindings = bind((core_part, hip_part), allocations, core, hip_same)
    assert [x.observed_margin_mode for x in bindings] == ["CROSS_ELIGIBLE", "NO_CROSS"]
    assert all(x.observed_collateral_unit == USDC_UNIT and x.source_status == "SOURCE_OBSERVED" for x in bindings)
    assert bindings[0].financial_source_fingerprint != bindings[1].financial_source_fingerprint
    with pytest.raises(ValueError, match="identity mismatch"):
        bind((core_part, hip_part), allocations, core, hip_other)
    with pytest.raises(ValueError, match="stale"):
        bind((core_part, hip_part), allocations, core, hip_same, evaluated_at=NOW + timedelta(seconds=60))


def test_unresolved_and_unsupported_modes_are_retained_and_incompatible_modes_are_isolated():
    unresolved = observation(raw=market_wire(index=268), tokens={})
    unsupported = observation(raw=market_wire(mode="futureMode"))
    unresolved_part = partition("unresolved", 100, PAPER_UNIT, collateral_requirement="UNRESOLVED", margin_mode="UNKNOWN")
    bound, = bind((unresolved_part,), (allocation(unresolved_part, BTC, 20),), unresolved)
    assert (bound.observed_collateral_index, bound.observed_collateral_unit, bound.collateral_status) == (268, None, "UNSUPPORTED")
    hypothetical = partition("hypothetical", 100)
    bound, = bind((hypothetical,), (allocation(hypothetical, BTC, 20),), unsupported)
    assert bound.observed_margin_mode == "UNKNOWN" and bound.margin_status == "UNSUPPORTED"

    eth = observation(raw=market_wire(coin="ETH", mode="normal"))
    core = observation(raw=market_wire(mode="strictIsolated"))
    assignments = (allocation(hypothetical, BTC, 20), allocation(hypothetical, ETH, 20))
    with pytest.raises(ValueError, match="separate capital partitions"):
        bind((hypothetical,), assignments, eth, core)
    cross = hypothetical.model_copy(update={"margin_mode": "CROSS"})
    with pytest.raises(ValueError, match="lacks compatible"):
        bind((cross,), (allocation(cross, BTC, 20),), core)


def test_mixed_collateral_needs_explicit_valuation_and_retains_partial_evidence():
    balances = (PortfolioPartitionValue(partition_id="usdc", unit=USDC_UNIT, amount=100_000),
                PortfolioPartitionValue(partition_id="eth", unit=ETH_UNIT, amount=20),
                PortfolioPartitionValue(partition_id="other", unit=OTHER_USDC, amount=10))
    def value(assumptions, rows=balances):
        return aggregate_partition_values(rows, assumptions, valuation_at=NOW, metric="INITIAL_CAPITAL")

    partial = value(reporting(source=ETH_UNIT, rate=2500))
    assert partial.status == "PARTIAL"
    assert partial.exact_complete_total is None and partial.exact_valued_subtotal == 150_000
    by_id = {entry.native.partition_id: entry for entry in partial.partition_values}
    assert by_id["other"].native.amount == 10
    assert by_id["other"].reason == "MISSING_CONVERSION" and by_id["other"].exact_reporting_amount is None
    assert by_id["eth"].exact_reporting_amount == Fraction(20) * 2500
    assert value(None).status == "PARTITION_ONLY"
    assert value(reporting()).exact_valued_subtotal == 100_000
    for rate, total in ((2500, 150_000), (2000, 140_000)):
        valued = value(reporting(source=ETH_UNIT, rate=rate), balances[:-1])
        assert valued.status == "COMPLETE" and valued.exact_complete_total == Fraction(100_000) + 20 * rate == total

    parity = value(reporting(source=OTHER_USDC, rate=1))
    assert parity.status == "PARTIAL" and parity.exact_valued_subtotal == 100_010
    assert any(row.reason == "EXPLICIT_HYPOTHETICAL_CONVERSION" for row in parity.partition_values)


def test_valuation_direction_scope_time_provenance_and_final_rounding():
    rates = reporting(source=ETH_UNIT, rate="0.335", decimals=2)
    balances = tuple(PortfolioPartitionValue(partition_id=key, unit=ETH_UNIT, amount="1.0") for key in "abc")
    def value(rows=balances, assumptions=rates, at=NOW):
        return aggregate_partition_values(rows, assumptions, metric="EQUITY", valuation_at=at)

    result = value()
    assert Fraction(result.exact_complete_total) == 3 * Fraction("0.335")
    assert result.rounded_complete_total == Decimal("1.00")
    assert Fraction(result.rounding_residual) == Fraction("0.005")
    assert result == value(balances[::-1])
    outdated = value(at=NOW + timedelta(seconds=1))
    assert outdated.status == "UNAVAILABLE" and outdated.exact_complete_total is None
    assert all(line.reason == "VALUATION_TIME_MISMATCH" for line in outdated.partition_values)
    assert value(assumptions=reporting()).status == "INCOMPARABLE"
    with pytest.raises(ValueError, match="direction"):
        PortfolioReportingAssumptions(reporting_unit=ETH_UNIT, conversions=rates.conversions)
    with pytest.raises(ValueError, match="ambiguous"):
        PortfolioReportingAssumptions(reporting_unit=USDC_UNIT, conversions=rates.conversions * 2)
    with pytest.raises(ValueError):
        PortfolioConversionAssumption.model_validate(rates.conversions[0].model_copy(update={"provenance": "SOURCE_OBSERVED"}))
    with pytest.raises(ValueError, match="network"):
        value(assumptions=reporting(target=unit("USDC", USDC, "TESTNET")))
    assert value((PortfolioPartitionValue(partition_id="a", unit=USDC_UNIT, amount=None),)).status == "UNAVAILABLE"


def test_signed_exposure_preserves_direction_and_negative_equity_makes_ratio_unavailable():
    partitions, allocations = initial_fixtures()
    snapshots = reconcile_partitions(partitions, allocations, (BTC, ETH, HIP_BTC))
    exposures = tuple(
        LegNotionalExposure(instrument=market, partition_id=key, unit=USDC_UNIT, valuation_at=NOW,
                            base_quantity=base, signed_notional=signed)
        for market, key, base, signed in ((BTC, "core", "0.1", 100), (ETH, "core", "-2", -50), (HIP_BTC, "hip", "-1", -75))
    )
    assumptions = reporting()
    balances = (PortfolioPartitionValue(partition_id="core", unit=USDC_UNIT, amount=-50),
                PortfolioPartitionValue(partition_id="hip", unit=USDC_UNIT, amount=10))
    equity = aggregate_partition_values(balances, assumptions, valuation_at=NOW, metric="EQUITY")
    result = aggregate_notional_exposure(snapshots, exposures, assumptions, valuation_at=NOW, equity=equity)
    assert equity.exact_complete_total == -40
    assert result.modeled_gross_to_equity is None
    assert result.gross.exact_complete_total == sum(abs(value) for value in (100, -50, -75))
    assert result.signed.exact_complete_total == sum((100, -50, -75))
    assert abs(Fraction(result.maximum_market_concentration) - Fraction(100, 225)) < Fraction("1e-48")
    assert abs(Fraction(result.maximum_dex_concentration) - Fraction(150, 225)) < Fraction("1e-48")
    assert {leg.instrument.stable_key: Fraction(leg.base_quantity) for leg in result.legs} == {
        BTC.stable_key: Fraction("0.1"), ETH.stable_key: Fraction(-2), HIP_BTC.stable_key: Fraction(-1),
    }
    with pytest.raises(ValueError, match="nonnegative"):
        aggregate_partition_values(balances, assumptions, valuation_at=NOW, metric="GROSS_EXPOSURE")

    partial = aggregate_notional_exposure(snapshots, (*exposures[:-1], exposures[-1].model_copy(
        update={"signed_notional": None},
    )), assumptions, valuation_at=NOW)
    assert partial.gross.status == "PARTIAL"
    assert partial.gross.exact_complete_total is None and partial.gross.exact_valued_subtotal == 150
    with pytest.raises(ValueError, match="preserve"):
        aggregate_notional_exposure(snapshots, (*exposures[:-1], exposures[-1].model_copy(
            update={"signed_notional": 75},
        )), assumptions, valuation_at=NOW)
