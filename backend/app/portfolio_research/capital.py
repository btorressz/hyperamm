"""Exact, isolated capital budgets for bounded multi-perpetual research."""
from collections.abc import Iterable, Mapping
from datetime import datetime
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, model_validator

from app.market_data.live_models import Evidence
from app.market_data.market_risk_metadata import MarketFinancialObservation, MarketMode, SourceStatus
from app.market_data.market_universe_contracts import MarketInstrumentIdentity, Network
from app.risk.market_risk_contracts import RiskFinancialUnit, RiskFingerprint
from app.simulation.models import stable_fingerprint

from .allocation import reconcile_allocation_amounts
from .config import ExactPortfolioDecimal, portfolio_ratio

MAX_CAPITAL_PARTITIONS = 8
MAX_PARTITION_ALLOCATIONS = 8
MAX_PARTITION_RESERVATIONS = 32
PORTFOLIO_CAPITAL_CONTEXT = Context(prec=100, rounding=ROUND_HALF_EVEN)
ZERO = Decimal(0)

CapitalId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
CapitalAmount = Annotated[ExactPortfolioDecimal, Field(gt=0)]
CapitalBalance = Annotated[ExactPortfolioDecimal, Field(ge=0)]
CollateralRequirement = Literal["HYPOTHETICAL", "UNRESOLVED", "RESOLVED"]
PartitionMarginMode = Literal["ISOLATED", "STRICT_ISOLATED", "NO_CROSS", "CROSS", "UNKNOWN"]


class CapitalEvidence(Evidence):
    model_config = ConfigDict(revalidate_instances="always", validate_default=True)


class PortfolioCapitalPartition(CapitalEvidence):
    """One declared account-shaped budget within a network and DEX namespace."""

    partition_id: CapitalId
    capital_pool_id: CapitalId
    network: Network
    dex: str = Field(pattern=r"^(?:[A-Za-z0-9][A-Za-z0-9._-]{0,31})?$")
    unit: RiskFinancialUnit
    collateral_requirement: CollateralRequirement
    margin_mode: PartitionMarginMode
    initial_capital: CapitalAmount
    reservation_capacity: CapitalBalance | None = None
    account_mode: Literal["HYPOTHETICAL"] = "HYPOTHETICAL"

    @model_validator(mode="after")
    def validate_partition(self):
        if self.unit.network != self.network:
            raise ValueError("capital partition unit network mismatch")
        if self.collateral_requirement == "RESOLVED" and self.unit.kind != "EXCHANGE_ASSET":
            raise ValueError("resolved collateral requires a source-qualified exchange asset reference")
        if self.collateral_requirement == "UNRESOLVED" and self.unit.kind != "HYPOTHETICAL_QUOTE":
            raise ValueError("unresolved collateral requires a hypothetical accounting unit")
        if self.reservation_capacity is not None and self.reservation_capacity > self.initial_capital:
            raise ValueError("reservation capacity exceeds initial capital")
        return self

    def fingerprint(self) -> str:
        return stable_fingerprint(self)


class PortfolioPartitionAllocation(CapitalEvidence):
    partition_id: CapitalId
    instrument: MarketInstrumentIdentity
    unit: RiskFinancialUnit
    amount: CapitalAmount


class PartitionCapitalUse(CapitalEvidence):
    """A modeled encumbrance already in use and outside pending reservations."""

    partition_id: CapitalId
    instrument: MarketInstrumentIdentity
    unit: RiskFinancialUnit
    amount: CapitalAmount


class PartitionReservation(CapitalEvidence):
    partition_id: CapitalId
    instrument: MarketInstrumentIdentity
    reservation_id: CapitalId
    unit: RiskFinancialUnit
    amount: CapitalAmount
    kind: Literal["QUOTE", "MARGIN"]


class PartitionReservationRelease(CapitalEvidence):
    partition_id: CapitalId
    reservation_id: CapitalId
    unit: RiskFinancialUnit
    amount: CapitalAmount


class PartitionAccountingSnapshot(CapitalEvidence):
    partition: PortfolioCapitalPartition
    allocations: tuple[PortfolioPartitionAllocation, ...] = Field(min_length=1, max_length=MAX_PARTITION_ALLOCATIONS)
    reservations: tuple[PartitionReservation, ...] = Field(default=(), max_length=MAX_PARTITION_RESERVATIONS)
    usage: tuple[PartitionCapitalUse, ...] = Field(default=(), max_length=MAX_PARTITION_ALLOCATIONS)
    initial_capital: CapitalAmount
    allocated_capital: CapitalBalance
    unallocated_reserve: CapitalBalance
    reservation_capacity: CapitalBalance
    used_capital: CapitalBalance
    reserved_quote_capital: CapitalBalance
    reserved_margin: CapitalBalance
    free_allocated_capital: CapitalBalance
    available_headroom: CapitalBalance

    @model_validator(mode="after")
    def validate_balances(self):
        expected = _partition_balances(self.partition, self.allocations, self.reservations, self.usage)
        if any(getattr(self, field) != amount for field, amount in expected.items()):
            raise ValueError("capital partition balances do not reconcile")
        for field in ("allocations", "reservations", "usage"):
            values = getattr(self, field)
            key = _reservation_key if field == "reservations" else _instrument_key
            if values != tuple(sorted(values, key=key)):
                raise ValueError("capital partition evidence requires canonical order")
        return self

    @property
    def capital_utilization(self) -> Decimal:
        with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
            return portfolio_ratio(self.used_capital + self.reserved_quote_capital + self.reserved_margin,
                                   self.initial_capital)

    @property
    def max_allocation_fraction(self) -> Decimal:
        return portfolio_ratio(max(row.amount for row in self.allocations), self.initial_capital)


def _instrument_key(row) -> str:
    return row.instrument.stable_key


def _reservation_key(row: PartitionReservation) -> str:
    return row.reservation_id


def _partition_balances(partition, allocations, reservations, usage) -> dict[str, Decimal]:
    for item in (*allocations, *reservations, *usage):
        if (item.partition_id != partition.partition_id or item.unit != partition.unit
                or item.instrument.network != partition.network or item.instrument.dex != partition.dex):
            raise ValueError("capital activity does not match its partition and unit")

    assigned = {_instrument_key(row): row.amount for row in allocations}
    allocated, reserve = reconcile_allocation_amounts(
        partition.initial_capital, ((_instrument_key(row), row.amount) for row in allocations), assigned
    )
    if len({_reservation_key(row) for row in reservations}) != len(reservations):
        raise ValueError("duplicate capital reservation identity")
    if len({_instrument_key(row) for row in usage}) != len(usage):
        raise ValueError("duplicate capital usage record")

    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        for item in (*reservations, *usage):
            key = _instrument_key(item)
            if key not in assigned or assigned[key] < item.amount:
                raise ValueError("capital encumbrances exceed the owning leg allocation")
            assigned[key] -= item.amount
        quote = sum((row.amount for row in reservations if row.kind == "QUOTE"), ZERO)
        margin = sum((row.amount for row in reservations if row.kind == "MARGIN"), ZERO)
        used = sum((row.amount for row in usage), ZERO)
        capacity = allocated if partition.reservation_capacity is None else partition.reservation_capacity
        if capacity > allocated:
            raise ValueError("reservation capacity exceeds allocated capital")
        remaining_capacity = capacity - quote - margin
        if remaining_capacity < 0:
            raise ValueError("reservations exceed partition capacity")
        free = allocated - quote - margin - used
        return {
            "initial_capital": partition.initial_capital,
            "allocated_capital": allocated,
            "unallocated_reserve": reserve,
            "reservation_capacity": capacity,
            "used_capital": used,
            "reserved_quote_capital": quote,
            "reserved_margin": margin,
            "free_allocated_capital": free,
            "available_headroom": min(free, remaining_capacity),
        }


def reconcile_partition_accounting(
    partition: PortfolioCapitalPartition,
    allocations: Iterable[PortfolioPartitionAllocation],
    *,
    reservations: Iterable[PartitionReservation] = (),
    usage: Iterable[PartitionCapitalUse] = (),
) -> PartitionAccountingSnapshot:
    partition = PortfolioCapitalPartition.model_validate(partition)
    allocations = tuple(sorted(map(PortfolioPartitionAllocation.model_validate, allocations), key=_instrument_key))
    reservations = tuple(sorted(map(PartitionReservation.model_validate, reservations), key=_reservation_key))
    usage = tuple(sorted(map(PartitionCapitalUse.model_validate, usage), key=_instrument_key))
    return PartitionAccountingSnapshot(
        partition=partition, allocations=allocations, reservations=reservations, usage=usage,
        **_partition_balances(partition, allocations, reservations, usage),
    )


def reconcile_partitions(
    partitions: Iterable[PortfolioCapitalPartition],
    allocations: Iterable[PortfolioPartitionAllocation],
    instruments: Iterable[MarketInstrumentIdentity],
) -> tuple[PartitionAccountingSnapshot, ...]:
    """Account for each selected instrument exactly once within its owning partition."""
    partitions = tuple(map(PortfolioCapitalPartition.model_validate, partitions))
    allocations = tuple(map(PortfolioPartitionAllocation.model_validate, allocations))
    instruments = tuple(map(MarketInstrumentIdentity.model_validate, instruments))
    by_id = {part.partition_id: part for part in partitions}
    pools = {(part.network, part.capital_pool_id) for part in partitions}
    if (not 1 <= len(by_id) == len(partitions) == len(pools) <= MAX_CAPITAL_PARTITIONS
            or len({part.network for part in partitions}) != 1):
        raise ValueError("capital partition and pool identities must be unique within the configured network")

    selected = {instrument.stable_key for instrument in instruments}
    allocated = {_instrument_key(row) for row in allocations}
    if (not 1 <= len(selected) == len(instruments) == len(allocated) == len(allocations) <= MAX_PARTITION_ALLOCATIONS
            or selected != allocated):
        raise ValueError("every selected instrument requires exactly one allocation")

    groups: dict[str, list[PortfolioPartitionAllocation]] = {key: [] for key in by_id}
    for allocation in allocations:
        if allocation.partition_id not in groups:
            raise ValueError("allocation refers to an unknown capital partition")
        groups[allocation.partition_id].append(allocation)
    if any(not group for group in groups.values()):
        raise ValueError("each capital partition requires an allocated instrument")
    return tuple(reconcile_partition_accounting(by_id[key], groups[key]) for key in sorted(by_id))


def reserve_capital(snapshot: PartitionAccountingSnapshot, request: PartitionReservation) -> PartitionAccountingSnapshot:
    snapshot = PartitionAccountingSnapshot.model_validate(snapshot)
    return reconcile_partition_accounting(
        snapshot.partition, snapshot.allocations, reservations=(*snapshot.reservations, request), usage=snapshot.usage,
    )


def release_capital(snapshot: PartitionAccountingSnapshot, request: PartitionReservationRelease) -> PartitionAccountingSnapshot:
    snapshot = PartitionAccountingSnapshot.model_validate(snapshot)
    request = PartitionReservationRelease.model_validate(request)
    if request.partition_id != snapshot.partition.partition_id or request.unit != snapshot.partition.unit:
        raise ValueError("release does not match the owning partition and unit")
    matches = {row.reservation_id: row for row in snapshot.reservations}
    existing = matches.pop(request.reservation_id, None)
    if existing is None or request.amount > existing.amount:
        raise ValueError("release exceeds the existing reservation")
    if request.amount < existing.amount:
        with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
            matches[existing.reservation_id] = existing.model_copy(update={"amount": existing.amount - request.amount})
    return reconcile_partition_accounting(
        snapshot.partition, snapshot.allocations, reservations=matches.values(), usage=snapshot.usage,
    )


class PartitionFinancialBinding(CapitalEvidence):
    partition_id: CapitalId
    instrument: MarketInstrumentIdentity
    financial_source_fingerprint: RiskFingerprint
    collateral_requirement: CollateralRequirement
    observed_collateral_index: int | None
    observed_collateral_unit: RiskFinancialUnit | None
    collateral_status: SourceStatus
    observed_margin_mode: MarketMode
    margin_status: SourceStatus
    observed_account_mode: Literal["UNKNOWN"] = "UNKNOWN"
    source_status: SourceStatus
    authority: Literal["NONE"] = "NONE"


def bind_partition_financial_sources(
    partitions: Iterable[PortfolioCapitalPartition],
    allocations: Iterable[PortfolioPartitionAllocation],
    finances_by_stable_key: Mapping[str, MarketFinancialObservation],
    *,
    evaluated_at: datetime,
    max_age_by_stable_key: Mapping[str, int],
) -> tuple[PartitionFinancialBinding, ...]:
    """Check declarations against selected source evidence and capture its actual limitations."""
    finances = {key: MarketFinancialObservation.model_validate(finance)
                for key, finance in finances_by_stable_key.items()}
    if set(finances) != set(max_age_by_stable_key) or any(key != finance.identity.stable_key
                                                         for key, finance in finances.items()):
        raise ValueError("capital source identities do not match selected instruments")
    snapshots = reconcile_partitions(partitions, allocations, (finance.identity for finance in finances.values()))
    result = []
    for snapshot in snapshots:
        part = snapshot.partition
        source_finance = tuple(finances[_instrument_key(row)] for row in snapshot.allocations)
        if len(source_finance) > 1 and part.collateral_requirement == "UNRESOLVED":
            raise ValueError("an unresolved collateral reference requires its own capital partition")
        # The budget may fund multiple independent allocations only if captured
        # token references and reported margin classifications are compatible.
        classes = {(f.collateral_token_index, f.collateral.financial_unit() if f.collateral else None,
                    f.margin.mode, f.margin_status) for f in source_finance}
        if len(classes) > 1:
            raise ValueError("incompatible financial evidence requires separate capital partitions")

        for finance in source_finance:
            scope_age = max_age_by_stable_key[finance.identity.stable_key]
            status = finance.status_at(evaluated_at, scope_age)
            if status == "STALE" or "STALE" in (finance.collateral_status, finance.margin_status):
                raise ValueError("capital source evidence is stale")
            collateral = finance.collateral.financial_unit() if finance.collateral else None
            if part.collateral_requirement == "RESOLVED" and (
                collateral != part.unit or finance.collateral_status != "SOURCE_OBSERVED"
            ):
                raise ValueError("capital partition collateral identity mismatch or unavailable")
            if part.collateral_requirement == "UNRESOLVED" and collateral is not None:
                raise ValueError("selected collateral reference is resolved")
            if part.margin_mode == "CROSS" and (
                finance.margin.mode != "CROSS_ELIGIBLE" or finance.margin_status != "SOURCE_OBSERVED"
            ):
                raise ValueError("cross margin lacks compatible source evidence")
            if (part.margin_mode in {"STRICT_ISOLATED", "NO_CROSS"}
                    and finance.margin.mode in {"STRICT_ISOLATED", "NO_CROSS"}
                    and part.margin_mode != finance.margin.mode):
                raise ValueError("capital partition margin mode conflicts with source evidence")
            result.append(PartitionFinancialBinding(
                partition_id=part.partition_id, instrument=finance.identity,
                financial_source_fingerprint=finance.fingerprint(), collateral_requirement=part.collateral_requirement,
                observed_collateral_index=finance.collateral_token_index, observed_collateral_unit=collateral,
                collateral_status=finance.collateral_status, observed_margin_mode=finance.margin.mode,
                margin_status=finance.margin_status, source_status=status,
            ))
    return tuple(sorted(result, key=_instrument_key))
