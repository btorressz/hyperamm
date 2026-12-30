"""Explicit reporting valuations for independent research capital partitions."""
from datetime import datetime
from decimal import Decimal, localcontext
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, PlainSerializer, StrictInt, field_validator, model_validator

from app.accounting.config import bounded_exact_decimal
from app.market_data.market_universe_contracts import MarketInstrumentIdentity, UtcDatetime, _utc
from app.risk.market_risk_contracts import RiskFinancialUnit, RiskFingerprint
from app.simulation.models import stable_fingerprint

from .capital import (
    CapitalEvidence, CapitalId, MAX_CAPITAL_PARTITIONS, MAX_PARTITION_ALLOCATIONS, PORTFOLIO_CAPITAL_CONTEXT,
    PartitionAccountingSnapshot, ZERO,
)
from .config import ExactPortfolioDecimal, MAX_PORTFOLIO_CAPITAL, portfolio_ratio

PortfolioMetric = Literal[
    "INITIAL_CAPITAL", "ALLOCATED_CAPITAL", "UNALLOCATED_RESERVE", "CASH", "EQUITY",
    "REALIZED_PNL", "UNREALIZED_PNL", "NET_PNL", "FEES", "FUNDING", "RESERVED_CAPITAL",
    "GROSS_EXPOSURE", "SIGNED_NOTIONAL",
]
NONNEGATIVE_METRICS = frozenset({"INITIAL_CAPITAL", "ALLOCATED_CAPITAL", "UNALLOCATED_RESERVE",
                                 "RESERVED_CAPITAL", "GROSS_EXPOSURE"})


def _native_amount(value) -> Decimal:
    amount = bounded_exact_decimal(value)
    if amount.as_tuple().exponent < -18 or amount.copy_abs() > Decimal("1e15"):
        raise ValueError("portfolio valuation amount exceeds native report precision or magnitude")
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        return amount.normalize() if amount else ZERO


NativeReportAmount = Annotated[
    Decimal,
    BeforeValidator(_native_amount),
    PlainSerializer(lambda amount: format(amount, "f"), return_type=str, when_used="json"),
]
ReportDecimal = Annotated[
    Decimal,
    BeforeValidator(bounded_exact_decimal),
    PlainSerializer(lambda amount: format(amount, "f"), return_type=str, when_used="json"),
]


def _modeled_base_quantity(value) -> Decimal:
    amount = bounded_exact_decimal(value)
    if amount.copy_abs() > MAX_PORTFOLIO_CAPITAL:
        raise ValueError("modeled base quantity exceeds the portfolio bound")
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        return amount.normalize() if amount else ZERO


ModeledBaseQuantity = Annotated[
    Decimal, BeforeValidator(_modeled_base_quantity),
    PlainSerializer(lambda amount: format(amount, "f"), return_type=str, when_used="json"),
]


class PortfolioConversionAssumption(CapitalEvidence):
    """A fixed scenario rate expressed as target units for one source unit."""

    source_unit: RiskFinancialUnit
    target_unit: RiskFinancialUnit
    target_units_per_source_unit: ExactPortfolioDecimal = Field(gt=0)
    valuation_at: UtcDatetime
    provenance: Literal["FIXED_HYPOTHETICAL_SCENARIO_RATE"] = "FIXED_HYPOTHETICAL_SCENARIO_RATE"

    @model_validator(mode="after")
    def validate_conversion(self):
        if self.source_unit.network != self.target_unit.network or self.source_unit == self.target_unit:
            raise ValueError("conversion requires distinct units within the same network")
        return self

    def fingerprint(self) -> str:
        return stable_fingerprint(self)


def _unit_sort_key(unit: RiskFinancialUnit) -> tuple[str, ...]:
    return (unit.network, unit.kind, unit.asset_namespace, unit.asset_reference or "", unit.symbol)


class PortfolioReportingAssumptions(CapitalEvidence):
    reporting_unit: RiskFinancialUnit
    reporting_decimals: StrictInt = Field(default=8, ge=0, le=18)
    conversions: tuple[PortfolioConversionAssumption, ...] = Field(default=(), max_length=MAX_CAPITAL_PARTITIONS)

    @field_validator("conversions")
    @classmethod
    def canonical_conversions(cls, values):
        return tuple(sorted(values, key=lambda value: (_unit_sort_key(value.source_unit), value.valuation_at)))

    @model_validator(mode="after")
    def validate_reporting(self):
        keys = {(rate.source_unit, rate.valuation_at) for rate in self.conversions}
        if len(keys) != len(self.conversions) or any(rate.target_unit != self.reporting_unit for rate in self.conversions):
            raise ValueError("ambiguous valuation evidence or invalid reporting conversion direction")
        return self

    def fingerprint(self) -> str:
        return stable_fingerprint(self)


class PortfolioPartitionValue(CapitalEvidence):
    partition_id: CapitalId
    unit: RiskFinancialUnit
    amount: NativeReportAmount | None


ValuationReason = Literal[
    "SAME_UNIT", "EXPLICIT_HYPOTHETICAL_CONVERSION", "MISSING_ACCOUNTING_AMOUNT",
    "REPORTING_UNIT_UNDECLARED", "MISSING_CONVERSION", "VALUATION_TIME_MISMATCH",
]


class PartitionValuation(CapitalEvidence):
    native: PortfolioPartitionValue
    exact_reporting_amount: ReportDecimal | None
    reason: ValuationReason
    conversion_fingerprint: RiskFingerprint | None = None


class PortfolioValueAggregation(CapitalEvidence):
    metric: PortfolioMetric
    valuation_at: UtcDatetime
    partition_values: tuple[PartitionValuation, ...] = Field(min_length=1, max_length=MAX_CAPITAL_PARTITIONS)
    reporting_unit: RiskFinancialUnit | None
    reporting_fingerprint: RiskFingerprint | None
    status: Literal["COMPLETE", "PARTIAL", "PARTITION_ONLY", "INCOMPARABLE", "UNAVAILABLE"]
    exact_complete_total: ReportDecimal | None = None
    rounded_complete_total: ReportDecimal | None = None
    exact_valued_subtotal: ReportDecimal | None = None
    rounded_valued_subtotal: ReportDecimal | None = None
    rounding_residual: ReportDecimal | None = None
    authority: Literal["NONE"] = "NONE"


def aggregate_partition_values(
    values: tuple[PortfolioPartitionValue, ...],
    reporting: PortfolioReportingAssumptions | None,
    *,
    valuation_at: datetime,
    metric: PortfolioMetric,
) -> PortfolioValueAggregation:
    """Keep native balances and apply at most one directed scenario rate to each."""
    valuation_at = _utc(valuation_at)
    values = tuple(sorted(map(PortfolioPartitionValue.model_validate, values), key=lambda value: value.partition_id))
    if (not 1 <= len(values) <= MAX_CAPITAL_PARTITIONS or len({value.partition_id for value in values}) != len(values)
            or len({value.unit.network for value in values}) != 1):
        raise ValueError("valuation requires unique partitions within one network")
    if metric in NONNEGATIVE_METRICS and any(value.amount is not None and value.amount < 0 for value in values):
        raise ValueError("portfolio metric requires nonnegative partition balances")
    reporting_unit = None
    reporting_fingerprint = None
    rates = {}
    if reporting is not None:
        reporting = PortfolioReportingAssumptions.model_validate(reporting)
        reporting_unit = reporting.reporting_unit
        if reporting_unit.network != values[0].unit.network:
            raise ValueError("reporting unit network mismatch")
        reporting_fingerprint = reporting.fingerprint()
        rates = {(rate.source_unit, rate.valuation_at): rate for rate in reporting.conversions}

    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        valued = []
        for value in values:
            amount, conversion = None, None
            if value.amount is None:
                reason = "MISSING_ACCOUNTING_AMOUNT"
            elif reporting_unit is None:
                reason = "REPORTING_UNIT_UNDECLARED"
            elif value.unit == reporting_unit:
                amount, reason = value.amount, "SAME_UNIT"
            elif rate := rates.get((value.unit, valuation_at)):
                amount = value.amount * rate.target_units_per_source_unit
                reason, conversion = "EXPLICIT_HYPOTHETICAL_CONVERSION", rate.fingerprint()
            elif any(unit == value.unit for unit, _ in rates):
                reason = "VALUATION_TIME_MISMATCH"
            else:
                reason = "MISSING_CONVERSION"
            valued.append(PartitionValuation(native=value, exact_reporting_amount=amount, reason=reason,
                                            conversion_fingerprint=conversion))

        normalized = tuple(value.exact_reporting_amount for value in valued if value.exact_reporting_amount is not None)
        output = {}
        if normalized:
            exact = sum(normalized, ZERO)
            rounded = exact.quantize(Decimal(1).scaleb(-reporting.reporting_decimals))
            if len(normalized) == len(values):
                status = "COMPLETE"
                output.update(exact_complete_total=exact, rounded_complete_total=rounded)
            else:
                status = "PARTIAL"
                output.update(exact_valued_subtotal=exact, rounded_valued_subtotal=rounded)
            output["rounding_residual"] = exact - rounded
        elif all(value.native.amount is None for value in valued):
            status = "UNAVAILABLE"
        elif reporting is None:
            status = "PARTITION_ONLY"
        elif all(value.reason == "MISSING_CONVERSION" for value in valued):
            status = "INCOMPARABLE"
        else:
            status = "UNAVAILABLE"

    return PortfolioValueAggregation(
        metric=metric, valuation_at=valuation_at, partition_values=tuple(valued), status=status,
        reporting_unit=reporting_unit, reporting_fingerprint=reporting_fingerprint, **output,
    )


def aggregate_initial_capital(
    snapshots: tuple[PartitionAccountingSnapshot, ...],
    reporting: PortfolioReportingAssumptions | None,
    *,
    valuation_at: datetime,
) -> PortfolioValueAggregation:
    snapshots = tuple(map(PartitionAccountingSnapshot.model_validate, snapshots))
    values = tuple(PortfolioPartitionValue(partition_id=snapshot.partition.partition_id, unit=snapshot.partition.unit,
                                           amount=snapshot.initial_capital) for snapshot in snapshots)
    return aggregate_partition_values(values, reporting, valuation_at=valuation_at, metric="INITIAL_CAPITAL")


class LegNotionalExposure(CapitalEvidence):
    """One modeled base position and independently unit-qualified signed notional."""

    instrument: MarketInstrumentIdentity
    partition_id: CapitalId
    unit: RiskFinancialUnit
    valuation_at: UtcDatetime
    base_quantity: ModeledBaseQuantity
    signed_notional: NativeReportAmount | None

    @model_validator(mode="after")
    def validate_direction(self):
        if self.signed_notional is not None and (
            self.signed_notional.compare(ZERO) != self.base_quantity.compare(ZERO)
        ):
            raise ValueError("valued exposure must preserve base position direction")
        return self


class PortfolioNotionalExposure(CapitalEvidence):
    legs: tuple[LegNotionalExposure, ...] = Field(min_length=1, max_length=MAX_PARTITION_ALLOCATIONS)
    gross: PortfolioValueAggregation
    signed: PortfolioValueAggregation
    modeled_gross_to_equity: Decimal | None
    maximum_market_concentration: Decimal | None
    maximum_dex_concentration: Decimal | None
    net_interpretation: Literal["ARITHMETIC_SIGNED_NOTIONAL_ONLY"] = "ARITHMETIC_SIGNED_NOTIONAL_ONLY"


def aggregate_notional_exposure(
    snapshots: tuple[PartitionAccountingSnapshot, ...],
    legs: tuple[LegNotionalExposure, ...],
    reporting: PortfolioReportingAssumptions | None,
    *,
    valuation_at: datetime,
    equity: PortfolioValueAggregation | None = None,
) -> PortfolioNotionalExposure:
    """Aggregate modeled monetary exposure while preserving each instrument's base quantity."""
    valuation_at = _utc(valuation_at)
    snapshots = tuple(map(PartitionAccountingSnapshot.model_validate, snapshots))
    legs = tuple(sorted(map(LegNotionalExposure.model_validate, legs), key=lambda item: item.instrument.stable_key))
    by_instrument = {leg.instrument.stable_key: leg for leg in legs}
    selected = [allocation.instrument.stable_key for snapshot in snapshots for allocation in snapshot.allocations]
    if len(selected) != len(set(selected)) or len(legs) != len(by_instrument) or set(selected) != set(by_instrument):
        raise ValueError("exposure requires one observation per allocated instrument")
    gross_balances, signed_balances = [], []
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        for snapshot in snapshots:
            part = snapshot.partition
            positions = [by_instrument[row.instrument.stable_key] for row in snapshot.allocations]
            if any(leg.unit != part.unit or leg.partition_id != part.partition_id or leg.valuation_at != valuation_at
                   for leg in positions):
                raise ValueError("exposure does not match allocation, financial unit or valuation time")
            notionals = tuple(leg.signed_notional for leg in positions)
            complete = all(amount is not None for amount in notionals)
            amounts = (sum((amount.copy_abs() for amount in notionals), ZERO), sum(notionals, ZERO)) if complete else (None, None)
            for balances, amount in zip((gross_balances, signed_balances), amounts, strict=True):
                balances.append(PortfolioPartitionValue(partition_id=part.partition_id, unit=part.unit, amount=amount))

    gross = aggregate_partition_values(tuple(gross_balances), reporting, valuation_at=valuation_at, metric="GROSS_EXPOSURE")
    signed = aggregate_partition_values(tuple(signed_balances), reporting, valuation_at=valuation_at, metric="SIGNED_NOTIONAL")
    market_concentration, dex_concentration = None, None
    if gross.exact_complete_total:
        rates = {rate.source_unit: rate.target_units_per_source_unit
                 for rate in reporting.conversions if rate.valuation_at == valuation_at}
        by_dex: dict[str, Decimal] = {}
        markets = []
        with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
            for leg in legs:
                rate = Decimal(1) if leg.unit == reporting.reporting_unit else rates[leg.unit]
                amount = leg.signed_notional.copy_abs() * rate
                markets.append(amount)
                by_dex[leg.instrument.dex] = by_dex.get(leg.instrument.dex, ZERO) + amount
            market_concentration = portfolio_ratio(max(markets), gross.exact_complete_total)
            dex_concentration = portfolio_ratio(max(by_dex.values()), gross.exact_complete_total)

    ratio = None
    if equity is not None:
        equity = PortfolioValueAggregation.model_validate(equity)
        expected_partitions = tuple((item.native.partition_id, item.native.unit) for item in gross.partition_values)
        equity_partitions = tuple((item.native.partition_id, item.native.unit) for item in equity.partition_values)
        if (equity.metric != "EQUITY" or equity.reporting_fingerprint != gross.reporting_fingerprint
                or equity.valuation_at != gross.valuation_at or equity_partitions != expected_partitions):
            raise ValueError("exposure and equity reporting scopes differ")
        expected_equity = aggregate_partition_values(tuple(item.native for item in equity.partition_values), reporting,
                                                     valuation_at=valuation_at, metric="EQUITY")
        if equity != expected_equity:
            raise ValueError("equity valuation does not reconcile")
        if (gross.exact_complete_total is not None and equity.exact_complete_total is not None
                and equity.exact_complete_total > 0):
            ratio = portfolio_ratio(gross.exact_complete_total, equity.exact_complete_total)
    return PortfolioNotionalExposure(legs=legs, gross=gross, signed=signed, modeled_gross_to_equity=ratio,
                                     maximum_market_concentration=market_concentration,
                                     maximum_dex_concentration=dex_concentration)
