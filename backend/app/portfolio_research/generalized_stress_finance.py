"""Qualified attribution of accepted PAPER ledger and portfolio frame histories."""
from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR, localcontext
from typing import Annotated, Literal

from pydantic import Field, PlainSerializer

from app.accounting.models import AccountingEventType
from app.accounting.pnl import drawdown
from app.accounting.service import AccountingService
from app.execution.models import Fill, StrategyOrder
from app.market_data.live_models import Evidence
from app.market_data.market_universe_contracts import MarketInstrumentIdentity, UtcDatetime
from app.risk.market_risk_contracts import RiskFinancialUnit, RiskFingerprint
from app.risk.market_risk_engine import ResearchMargin
from app.simulation.generalized_market_profiles import DECIMAL_CONTEXT, MAX_FRAMES

from .capital import CapitalId, PORTFOLIO_CAPITAL_CONTEXT, ZERO
from .config import portfolio_ratio
from .generalized_execution import convert_to_partition
from .generalized_execution_models import MAX_LEDGER_ENTRIES_PER_LEG, PortfolioPartitionRuntime
from .models import PortfolioRiskPolicy
from .risk import STATES
from .valuation import PortfolioPartitionValue, ReportDecimal, aggregate_partition_values

ONE = Decimal(1)


def _canonical_decimal(amount: Decimal) -> str:
    # A captured balance may carry different trailing zeroes after JSON
    # round-trip. Numeric evidence has the same identity at either scale.
    if not amount:
        return "0"
    fixed = format(amount, "f")
    return fixed.rstrip("0").rstrip(".") if "." in fixed else fixed


StressDecimal = Annotated[ReportDecimal, PlainSerializer(_canonical_decimal, return_type=str, when_used="json")]


class PortfolioCashFlows(Evidence):
    funding_received: StressDecimal
    funding_paid: StressDecimal
    net_funding: StressDecimal
    maker_fees: StressDecimal
    taker_fees: StressDecimal
    total_fees: StressDecimal


class PortfolioStressValuation(Evidence):
    status: Literal["COMPLETE", "PARTIAL", "PARTITION_ONLY", "INCOMPARABLE", "UNAVAILABLE"]
    exact_complete_total: StressDecimal | None = None
    exact_valued_subtotal: StressDecimal | None = None
    rounding_residual: StressDecimal | None = None


class PortfolioFundingAttribution(Evidence):
    timestamp: UtcDatetime
    interval_seconds: int
    position_base: StressDecimal
    mark_paper_quote: StressDecimal
    funding_rate: StressDecimal
    signed_payment_paper_quote: StressDecimal
    signed_payment_partition: StressDecimal
    partition_conversion_residual_numerator: StressDecimal
    exact_event_reporting_payment: StressDecimal | None
    reporting_reason: str
    conversion_fingerprint: RiskFingerprint | None
    reporting_multiplier: StressDecimal
    ledger_sequence: int
    ledger_fingerprint: RiskFingerprint


class PortfolioFlowContribution(Evidence):
    by_partition: dict[CapitalId, PortfolioCashFlows]
    event_time: dict[str, PortfolioStressValuation]


class PortfolioMarketAttribution(Evidence):
    identity: MarketInstrumentIdentity
    market_key: str
    dex: str
    partition_id: CapitalId
    unit: RiskFinancialUnit
    paper_unit: RiskFinancialUnit
    result_fingerprint: RiskFingerprint
    allocated_capital: StressDecimal
    funding_events: tuple[PortfolioFundingAttribution, ...] = Field(max_length=MAX_LEDGER_ENTRIES_PER_LEG)
    event_paper_quote: PortfolioCashFlows
    event_native: PortfolioCashFlows
    event_time: dict[str, PortfolioStressValuation]
    closing_fees: StressDecimal
    closing_funding: StressDecimal
    realized_pnl: StressDecimal
    unrealized_pnl: StressDecimal
    net_pnl: StressDecimal
    ending_equity: StressDecimal
    paper_arithmetic_residual: StressDecimal
    native_reconciliation_residual: StressDecimal
    native_net_conversion_residual_numerator: StressDecimal
    margin_status: Literal["HYPOTHETICAL", "SOURCE_CONSTRAINED", "UNSUPPORTED_DENOMINATION", "UNAVAILABLE"]
    margin_reason: Literal["POLICY_NOT_DECLARED", "RISK_EXPOSURE_INVALID", "MARGIN_UNIT_UNSUPPORTED"] | None
    margin: ResearchMargin | None


class PortfolioStressRisk(Evidence):
    evidence: Literal["ASSESSED", "BLOCKED"]
    decision: Literal["NORMAL", "WARN", "REDUCE", "HALT", "BLOCKED"]
    known_breaches: tuple[str, ...]
    unavailable: tuple[str, ...]
    capital_utilization: StressDecimal | None
    maximum_market_concentration: StressDecimal | None
    maximum_dex_concentration: StressDecimal | None
    maximum_collateral_concentration: StressDecimal | None
    max_drawdown_fraction: StressDecimal | None
    scope: Literal["RESEARCH_ASSESSMENT_ONLY"] = "RESEARCH_ASSESSMENT_ONLY"


class CollateralValuationObservation(Evidence):
    timestamp: UtcDatetime
    unshocked_rate_equity: StressDecimal | None
    stressed_rate_equity: StressDecimal | None
    valuation_effect: StressDecimal | None


class PortfolioStressFinance(Evidence):
    reporting_unit: RiskFinancialUnit | None
    markets: tuple[PortfolioMarketAttribution, ...]
    partitions: tuple[PortfolioPartitionRuntime, ...]
    by_partition: dict[CapitalId, PortfolioFlowContribution]
    by_dex: dict[str, PortfolioFlowContribution]
    event_time: dict[str, PortfolioStressValuation]
    closing: dict[str, PortfolioStressValuation]
    collateral_valuation_history: tuple[CollateralValuationObservation, ...] = Field(max_length=MAX_FRAMES)
    risk: PortfolioStressRisk
    orders: int
    fills: int
    local_restricted_frames: int
    portfolio_restricted_quotes: int
    authority: Literal["NONE"] = "NONE"


class PortfolioStressMetric(Evidence):
    metric: str
    baseline: StressDecimal | None
    stressed: StressDecimal | None
    difference: StressDecimal | None
    status: Literal["COMPARABLE", "UNAVAILABLE"]


FLOW_NAMES = tuple(PortfolioCashFlows.model_fields)


class _Reporter:
    def __init__(self, assumptions, partitions, multipliers_at):
        self.assumptions = assumptions
        self.reporting_unit = assumptions.reporting_unit if assumptions is not None else None
        self.partitions = {part.partition_id: part for part in partitions}
        self.multipliers_at = multipliers_at
        self.rates = {}
        self.multipliers = {}

    def adjustments(self, timestamp):
        if timestamp not in self.multipliers:
            self.multipliers[timestamp] = self.multipliers_at(timestamp) if self.multipliers_at else {}
        return self.multipliers[timestamp]

    def rate(self, identifier, timestamp):
        key = (identifier, timestamp)
        if key not in self.rates:
            part = self.partitions[identifier]
            values = (PortfolioPartitionValue(partition_id=identifier, unit=part.unit, amount=ONE),)
            row, = aggregate_partition_values(
                values, self.assumptions, valuation_at=timestamp, metric="EQUITY",
            ).partition_values
            multiplier = self.adjustments(timestamp).get(identifier, ONE)
            rate = row.exact_reporting_amount
            self.rates[key] = (rate * multiplier if rate is not None else None, row.reason,
                               row.conversion_fingerprint, multiplier)
        return self.rates[key]

    def valuation(self, rows, *, reducer=sum):
        if self.assumptions is None:
            return PortfolioStressValuation(status="PARTITION_ONLY")
        rows = tuple(rows)
        valued = tuple(amount for amount, _ in rows if amount is not None)
        if rows and not valued:
            status = "INCOMPARABLE" if all(reason == "MISSING_CONVERSION" for _, reason in rows) else "UNAVAILABLE"
            return PortfolioStressValuation(status=status)
        exact = reducer(valued) if valued else ZERO
        rounded = exact.quantize(ONE.scaleb(-self.assumptions.reporting_decimals))
        if len(valued) == len(rows):
            return PortfolioStressValuation(status="COMPLETE", exact_complete_total=exact, rounding_residual=exact - rounded)
        if reducer is min:
            return PortfolioStressValuation(status="PARTIAL")
        return PortfolioStressValuation(status="PARTIAL", exact_valued_subtotal=exact, rounding_residual=exact - rounded)

    def closing(self, rows, timestamp, *, reducer=sum):
        values = []
        for identifier, native in rows:
            rate, reason, _, _ = self.rate(identifier, timestamp)
            values.append((native * rate, reason) if native is not None and rate is not None
                          else (None, "MISSING_ACCOUNTING_AMOUNT" if native is None else reason))
        return self.valuation(values, reducer=reducer)


def _ledger_flows(clock, spec, leg, inputs):
    """Check signs, funding schedule and the link between fees and accepted fills."""
    result = leg.simulation
    # The ledger presents newest-first. Reconcile the event sequence in booking order.
    ledger = tuple(reversed(result.accounting_ledger))
    fills = {"fill:" + AccountingService.fill_identity(fill): fill
             for fill in map(Fill.model_validate, result.fills)}
    interval = spec.assumptions.economics.funding_interval_seconds
    timestamps = clock.funding_times(interval)
    observed = tuple(row.timestamp for row in ledger if row.event_type == AccountingEventType.FUNDING)
    if observed != timestamps:
        raise ValueError("portfolio funding ledger does not match declared settlement boundaries")
    contexts = {frame.timestamp: frame.perp_context for frame in inputs.dataset.frames}
    if result.dataset_fingerprint != inputs.dataset.fingerprint:
        raise ValueError("portfolio funding inputs do not match the executed dataset")
    position = ZERO
    fee_ids = set()
    for row in ledger:
        if row.event_type == AccountingEventType.TRADE_FILL:
            position += row.position_delta_base
        elif row.event_type == AccountingEventType.FEE:
            fill = fills.get(row.source_reference)
            if fill is None or row.source_reference in fee_ids or row.timestamp != fill.timestamp:
                raise ValueError("portfolio fee does not bind an accepted fill")
            fee_ids.add(row.source_reference)
            liquidity = fill.liquidity or "TAKER"
            with localcontext(DECIMAL_CONTEXT):
                config = inputs.simulation.accounting
                rate = config.paper_maker_fee_bps if liquidity == "MAKER" else config.paper_taker_fee_bps
                expected = fill.price * fill.size * rate / Decimal(10000) if config.paper_fee_model_enabled else ZERO
            if row.fee_delta_quote != expected or row.cash_delta_quote != -expected:
                raise ValueError("portfolio fill fee does not reconcile")
            yield ("maker_fees" if liquidity == "MAKER" else "taker_fees"), row, expected, None
        elif row.event_type == AccountingEventType.FUNDING:
            context = contexts[row.timestamp]
            with localcontext(DECIMAL_CONTEXT):
                expected = -position * context.mark_price * context.funding_rate
            if (row.position_base != position or row.cash_delta_quote != expected or row.funding_delta_quote != expected
                    or row.source_reference != str(context.version)):
                raise ValueError("portfolio funding payment or settlement position does not reconcile")
            yield ("funding_received" if expected >= ZERO else "funding_paid"), row, expected.copy_abs(), context
    if fee_ids != set(fills):
        raise ValueError("portfolio fee ledger does not cover every accepted fill")


def _cash_flows(amounts):
    received, paid = amounts["funding_received"], amounts["funding_paid"]
    maker, taker = amounts["maker_fees"], amounts["taker_fees"]
    return PortfolioCashFlows(funding_received=received, funding_paid=paid, net_funding=received - paid,
                              maker_fees=maker, taker_fees=taker, total_fees=maker + taker)


def _event_totals(events, reporter):
    values = defaultdict(list)
    for metric, amount, reason in events:
        values[metric].append((amount, reason))
        if metric.startswith("funding"):
            signed = -amount if amount is not None and metric == "funding_paid" else amount
            values["net_funding"].append((signed, reason))
        else:
            values["total_fees"].append((amount, reason))
    return {name: reporter.valuation(values[name]) for name in FLOW_NAMES}


def _market(preview, execution, index, inputs, reporter):
    spec, leg = preview.config.legs[index], execution.legs[index]
    identifier = leg.allocation.partition_id
    quote, native, event_values, funding_events = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO), [], []
    previous_positions = {frame.timestamp: execution.frames[i-1].legs[index].ending.position_base if i else ZERO
                          for i, frame in enumerate(execution.frames)}
    resting = defaultdict(lambda: ZERO)
    created = {row.client_order_id: row.created_at for row in map(StrategyOrder.model_validate, leg.simulation.orders)}
    for fill in map(Fill.model_validate, leg.simulation.fills):
        if created[fill.client_order_id] < fill.timestamp:
            resting[fill.timestamp] += fill.size if fill.side == "BID" else -fill.size

    def convert(amount, *args):
        return convert_to_partition(spec.assumptions, amount, *args)

    for metric, row, magnitude, context in _ledger_flows(preview.config.clock, spec, leg, inputs):
        signed = -magnitude if metric == "funding_paid" else magnitude
        converted, residual = convert(signed)
        rate, reason, fingerprint, multiplier = reporter.rate(identifier, row.timestamp)
        valued = converted * rate if rate is not None else None
        quote[metric] += magnitude
        native[metric] += converted.copy_abs()
        if magnitude != ZERO:
            event_values.append((metric, valued.copy_abs() if valued is not None else None, reason))
        if context is not None:
            if row.position_base != previous_positions[row.timestamp] + resting[row.timestamp]:
                raise ValueError("portfolio funding does not use the pre-authorization position")
            funding_events.append(PortfolioFundingAttribution(
                timestamp=row.timestamp, interval_seconds=spec.assumptions.economics.funding_interval_seconds,
                position_base=row.position_base, mark_paper_quote=context.mark_price, funding_rate=context.funding_rate,
                signed_payment_paper_quote=signed, signed_payment_partition=converted,
                partition_conversion_residual_numerator=residual, exact_event_reporting_payment=valued,
                reporting_reason=reason, conversion_fingerprint=fingerprint, reporting_multiplier=multiplier,
                ledger_sequence=row.sequence, ledger_fingerprint=row.ledger_fingerprint,
            ))

    vault = leg.simulation.vault
    paper = _cash_flows(quote)
    with localcontext(DECIMAL_CONTEXT):
        recorded_fees = sum((row.fee_delta_quote for row in reversed(leg.simulation.accounting_ledger)), ZERO)
        recorded_funding = sum((row.funding_delta_quote for row in reversed(leg.simulation.accounting_ledger)), ZERO)
        expected_pnl = vault.realized_pnl_quote - recorded_fees + recorded_funding + vault.unrealized_pnl_quote
    if (recorded_fees != vault.fees_quote or recorded_funding != vault.funding_quote
            or expected_pnl != vault.net_pnl_quote):
        raise ValueError("portfolio attribution does not reconcile to closing PAPER accounting")

    realized = convert(vault.realized_pnl_quote)[0]
    unrealized = convert(vault.unrealized_pnl_quote)[0]
    fees, funding = convert(recorded_fees)[0], convert(recorded_funding)[0]
    net, net_residual = convert(vault.net_pnl_quote, ROUND_FLOOR)
    if (net, net_residual, leg.allocation.amount + net) != (
        leg.ending.net_pnl, leg.ending.equity_conversion_residual, leg.ending.equity,
    ):
        raise ValueError("portfolio attribution does not reconcile to native partition accounting")
    research = leg.research_risk
    margin = research.final_snapshot.margin if research is not None and research.final_snapshot is not None else None
    margin_status = "UNAVAILABLE"
    margin_reason = "POLICY_NOT_DECLARED" if research is None else research.final_snapshot_status
    if margin is not None:
        if margin.unit in {leg.allocation.unit, leg.quote_unit}:
            margin_status = spec.assumptions.research_risk.mode
            margin_reason = None
        else:
            margin, margin_status = None, "UNSUPPORTED_DENOMINATION"
            margin_reason = "MARGIN_UNIT_UNSUPPORTED"
    return PortfolioMarketAttribution(
        identity=leg.identity, market_key=leg.identity.stable_key, dex=leg.identity.dex, partition_id=identifier,
        unit=leg.allocation.unit, paper_unit=leg.quote_unit, result_fingerprint=leg.result_fingerprint,
        allocated_capital=leg.allocation.amount, funding_events=tuple(funding_events),
        event_paper_quote=paper, event_native=_cash_flows(native), event_time=_event_totals(event_values, reporter),
        closing_fees=fees, closing_funding=funding, realized_pnl=realized, unrealized_pnl=unrealized, net_pnl=net,
        ending_equity=leg.ending.equity, paper_arithmetic_residual=(vault.net_pnl_quote - vault.realized_pnl_quote
            - vault.unrealized_pnl_quote + paper.total_fees - paper.net_funding),
        native_reconciliation_residual=net - realized - unrealized + fees - funding,
        native_net_conversion_residual_numerator=net_residual, margin_status=margin_status,
        margin_reason=margin_reason, margin=margin,
    ), event_values


def _contributions(markets, reporter):
    native, values = defaultdict(lambda: defaultdict(lambda: ZERO)), []
    for market, events in markets:
        for metric in FLOW_NAMES:
            native[market.partition_id][metric] += getattr(market.event_native, metric)
        values.extend(events)
    return PortfolioFlowContribution(by_partition={key: _cash_flows(amounts) for key, amounts in native.items()},
                                     event_time=_event_totals(values, reporter))


def _closing(preview, execution, markets, reporter, unshocked):
    timestamp = execution.frames[-1].timestamp
    parts = execution.partitions
    out = {field: reporter.closing(((row.partition_id, getattr(row, field)) for row in parts), timestamp)
           for field in ("equity", "net_pnl", "initial_capital", "allocated_capital", "unallocated_reserve",
                         "used_capital", "reserved_quote_capital", "reserved_margin", "available_headroom",
                         "encumbrance_deficit", "reservation_deficit")}
    for field in ("realized_pnl", "unrealized_pnl", "native_reconciliation_residual"):
        amounts = defaultdict(lambda: ZERO)
        for market in markets:
            amounts[market.partition_id] += getattr(market, field)
        out[field] = reporter.closing(((part.partition_id, amounts[part.partition_id]) for part in parts), timestamp)
    for field, existing in (("net_funding", execution.funding), ("total_fees", execution.fees),
                            ("gross_exposure", execution.exposure.gross), ("signed_notional", execution.exposure.signed)):
        out[field] = reporter.closing(((row.native.partition_id, row.native.amount)
                                       for row in existing.partition_values), timestamp)
    # Compare the same closing native balances under the two contemporaneous valuations.
    base = unshocked.closing(((row.partition_id, row.equity) for row in parts), timestamp)
    ending = out["equity"]
    start = reporter.closing(((row.partition_id, row.initial_capital) for row in parts), preview.config.clock.start_at)
    out["opening_equity"] = start
    for label, final, reference in (
        ("collateral_valuation_effect", ending, base),
        ("opening_to_closing_initial_capital_revaluation", out["initial_capital"], start),
    ):
        if final.exact_complete_total is not None and reference.exact_complete_total is not None:
            difference = final.exact_complete_total - reference.exact_complete_total
            out[label] = reporter.valuation(((difference, "EXPLICIT_HYPOTHETICAL_CONVERSION"),))
        else:
            out[label] = PortfolioStressValuation(status="UNAVAILABLE")

    margin_fields = {
        "initial_margin": lambda margin: margin.current.initial,
        "maintenance_margin": lambda margin: margin.current.maintenance,
        "minimum_maintenance_headroom": lambda margin: margin.maintenance_headroom,
        "minimum_projected_margin_headroom": lambda margin: margin.projected_headroom,
    }
    for label, get_value in margin_fields.items():
        values = []
        for spec, market in zip(preview.config.legs, markets, strict=True):
            margin = market.margin
            value = get_value(margin) if margin is not None else None
            if margin is not None and margin.unit != market.unit:
                value = convert_to_partition(spec.assumptions, value)[0]
            values.append((market.partition_id, value))
        out[label] = reporter.closing(values, timestamp, reducer=min if label.startswith("minimum_") else sum)
    return out


def _collateral_revaluation(execution, reporter, unshocked):
    for frame in execution.frames:
        if not any(multiplier != ONE for multiplier in reporter.adjustments(frame.timestamp).values()):
            continue
        balances = tuple((row.partition_id, row.equity) for row in frame.partitions)
        original = unshocked.closing(balances, frame.timestamp).exact_complete_total
        adjusted = reporter.closing(balances, frame.timestamp).exact_complete_total
        yield CollateralValuationObservation(
            timestamp=frame.timestamp, unshocked_rate_equity=original, stressed_rate_equity=adjusted,
            valuation_effect=adjusted - original if adjusted is not None and original is not None else None,
        )


def _reporting_concentration(exposure, gross, timestamp, reporter):
    if not gross:
        return None, None
    markets, dexes = [], defaultdict(lambda: ZERO)
    for position in exposure.legs:
        rate, *_ = reporter.rate(position.partition_id, timestamp)
        value = position.signed_notional.copy_abs() * rate
        markets.append(value)
        dexes[position.instrument.dex] += value
    return portfolio_ratio(max(markets), gross), portfolio_ratio(max(dexes.values()), gross)


def _risk(preview, execution, markets, closing, reporter, unshocked):
    limits = preview.config.risk_limits
    policy = PortfolioRiskPolicy()
    breaches, unavailable, states = [], [], ["NORMAL"]
    last = execution.frames[-1]
    utilization = {}
    breaches.extend(f"NEGATIVE_EQUITY:{leg.identity.stable_key}" for leg in execution.legs if leg.ending.equity < ZERO)
    for part in last.partitions:
        encumbered = part.used_capital + part.reserved_quote_capital + part.reserved_margin
        utilization[part.partition_id] = (portfolio_ratio(encumbered, part.spendable_capital)
                                          if part.spendable_capital > ZERO else None if encumbered else ZERO)
        if part.encumbrance_deficit:
            breaches.append(f"ENCUMBRANCE_DEFICIT:{part.partition_id}")
        if part.reservation_deficit:
            breaches.append(f"RESERVATION_DEFICIT:{part.partition_id}")
    for market in markets:
        if market.margin is not None and market.margin.maintenance_headroom < ZERO:
            breaches.append(f"MODELED_MAINTENANCE_SHORTFALL:{market.market_key}")

    def threshold(label, value, limit):
        if limit is None:
            return
        if value is None:
            unavailable.append(label)
        elif value > limit:
            breaches.append(label)
        elif value >= limit * policy.reduction_ratio:
            states.append("REDUCE")
        elif value >= limit * policy.warning_ratio:
            states.append("WARN")

    if limits is not None:
        for key, use in utilization.items():
            threshold(f"CAPITAL_UTILIZATION:{key}", use, limits.max_capital_utilization)
        gross = defaultdict(lambda: ZERO)
        market_gross = {}
        spendable = ZERO
        missing = False
        for leg, detail in zip(execution.legs, last.legs, strict=True):
            # Reporting-only devaluation cannot change the execution constraint basis.
            rate, *_ = unshocked.rate(leg.allocation.partition_id, last.timestamp)
            if rate is None:
                missing = True
            amount = detail.ending.worst_case_gross_exposure * rate if rate is not None else None
            threshold(f"LEG_GROSS_EXPOSURE:{detail.market_key}", amount, limits.max_leg_gross_exposure)
            market_gross[leg.identity] = amount
            if amount is not None:
                gross[leg.identity.dex] += amount
                spendable += detail.ending.spendable_capital * rate
        threshold("PORTFOLIO_GROSS_EXPOSURE", None if missing else sum(gross.values(), ZERO),
                  limits.max_portfolio_gross_exposure)
        for identity, amount in market_gross.items():
            threshold(f"MARKET_EXPOSURE_TO_SPENDABLE:{identity.stable_key}",
                      portfolio_ratio(amount, spendable) if not missing and spendable > ZERO else None,
                      limits.max_market_exposure_fraction)
        for dex in sorted({leg.identity.dex for leg in execution.legs}):
            threshold(f"DEX_EXPOSURE_TO_SPENDABLE:{dex}",
                      portfolio_ratio(gross[dex], spendable) if not missing and spendable > ZERO else None,
                      limits.max_dex_exposure_fraction)

    for metric in ("equity", "gross_exposure"):
        if closing[metric].exact_complete_total is None:
            unavailable.append(metric)
    peak = closing["opening_equity"].exact_complete_total
    worst = ZERO if peak is not None else None
    for frame in execution.frames:
        value = reporter.closing(((row.partition_id, row.equity) for row in frame.partitions), frame.timestamp)
        equity = value.exact_complete_total
        if peak is None or equity is None:
            worst = None
            break
        peak = max(peak, equity)
        amount, fraction = drawdown(equity, peak)
        if fraction is None:
            worst = None
            break
        worst = max(worst, portfolio_ratio(amount, peak))

    collateral = defaultdict(lambda: ZERO)
    base = closing["initial_capital"].exact_complete_total
    if base:
        for part in last.partitions:
            rate, *_ = reporter.rate(part.partition_id, last.timestamp)
            collateral[part.unit] += part.initial_capital * rate

    market_share = execution.exposure.maximum_market_concentration
    dex_share = execution.exposure.maximum_dex_concentration
    if reporter.adjustments(last.timestamp):
        market_share, dex_share = _reporting_concentration(
            execution.exposure, closing["gross_exposure"].exact_complete_total, last.timestamp, reporter,
        )
    return PortfolioStressRisk(
        evidence="BLOCKED" if unavailable else "ASSESSED",
        decision="HALT" if breaches else "BLOCKED" if unavailable else max(states, key=STATES.index),
        known_breaches=tuple(breaches), unavailable=tuple(unavailable),
        capital_utilization=max(utilization.values()) if None not in utilization.values() else None,
        maximum_market_concentration=market_share, maximum_dex_concentration=dex_share,
        maximum_collateral_concentration=portfolio_ratio(max(collateral.values()), base) if collateral else None,
        max_drawdown_fraction=worst,
    )


def summarize_finance(preview, execution, inputs, *, partition_multipliers_at=None):
    """Materialize deterministic attribution after execution."""
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        unshocked = _Reporter(preview.config.reporting, execution.partitions, None)
        reporter = (_Reporter(preview.config.reporting, execution.partitions, partition_multipliers_at)
                    if partition_multipliers_at is not None else unshocked)
        rows = tuple(_market(preview, execution, index, compiled, reporter) for index, compiled in enumerate(inputs))
        markets = tuple(market for market, _ in rows)
        if len(markets) != len(execution.legs):
            raise ValueError("portfolio attribution requires the complete input cohort")
        by_partition, by_dex = defaultdict(list), defaultdict(list)
        for row in rows:
            market, _ = row
            by_partition[market.partition_id].append(row)
            by_dex[market.dex].append(row)
        closing = _closing(preview, execution, markets, reporter, unshocked)
        return PortfolioStressFinance(
            reporting_unit=reporter.reporting_unit, markets=markets, partitions=execution.partitions,
            by_partition={key: _contributions(value, reporter) for key, value in by_partition.items()},
            by_dex={key: _contributions(value, reporter) for key, value in by_dex.items()},
            event_time=_contributions(rows, reporter).event_time, closing=closing,
            collateral_valuation_history=tuple(_collateral_revaluation(execution, reporter, unshocked)),
            risk=_risk(preview, execution, markets, closing, reporter, unshocked),
            orders=sum(len(leg.simulation.orders) for leg in execution.legs),
            fills=sum(len(leg.simulation.fills) for leg in execution.legs),
            local_restricted_frames=sum(detail.local_risk_state != "NORMAL" or detail.local_reason is not None
                                        for frame in execution.frames for detail in frame.legs),
            portfolio_restricted_quotes=sum(decision.reason is not None for frame in execution.frames
                                            for detail in frame.legs for decision in detail.decisions),
        )


def compare_finance(baseline, stressed, baseline_finance, stressed_finance):
    """Compare complete, same-unit modeled observations. Native contributions stay separate."""
    b, s = baseline_finance, stressed_finance
    if tuple(frame.timestamp for frame in baseline.frames) != tuple(frame.timestamp for frame in stressed.frames):
        raise ValueError("portfolio comparison requires the same modeled clock")
    comparable_units = b.reporting_unit is not None and b.reporting_unit == s.reporting_unit
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        amounts = [
            (f"{basis}.{name}", value.exact_complete_total, after[name].exact_complete_total, comparable_units)
            for basis, before, after in (("closing", b.closing, s.closing), ("event_time", b.event_time, s.event_time))
            for name, value in before.items()
        ]
        amounts.extend((name, getattr(b.risk, name), getattr(s.risk, name), True) for name in (
            "capital_utilization", "maximum_market_concentration", "maximum_dex_concentration",
            "maximum_collateral_concentration", "max_drawdown_fraction",
        ))
        amounts.extend((name, Decimal(getattr(b, name)), Decimal(getattr(s, name)), True) for name in (
            "orders", "fills", "local_restricted_frames", "portfolio_restricted_quotes",
        ))
        return tuple(PortfolioStressMetric(
            metric=name, baseline=initial, stressed=ending,
            difference=ending - initial if comparable and initial is not None and ending is not None else None,
            status="COMPARABLE" if comparable and initial is not None and ending is not None else "UNAVAILABLE",
        ) for name, initial, ending, comparable in amounts)
