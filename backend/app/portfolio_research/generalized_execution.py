"""Coordinate existing PAPER frame sessions inside one admitted research job."""
from collections.abc import Callable
from contextlib import AsyncExitStack, aclosing
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_UP, localcontext

from app.accounting.models import canonical
from app.accounting.vault import reserved_capital
from app.execution.research import PaperExecutionAssumptions
from app.risk.firewall import exposure_metrics
from app.risk.market_risk_engine import PaperRiskRun, ResearchRiskError, evaluate_research_risk, opening_feasible
from app.simulation.engine import SimulationClock, SimulationFrameCompletion, SimulationFrameEvidenceLimitError, SimulationFrameProposal
from app.simulation.generalized_market_profiles import DECIMAL_CONTEXT
from app.simulation.models import SimulationResult, stable_fingerprint

from .capital import PORTFOLIO_CAPITAL_CONTEXT, ZERO
from .generalized_agent_authority import PortfolioAgentAuthority
from .generalized_authorization import quote_metadata_columns
from .generalized_execution_models import (
    AUTHORIZATION_WITNESS_VERSION, MAX_ACTIVE_ORDERS_PER_LEG, MAX_LEDGER_ENTRIES_PER_LEG, MAX_RETAINED_FILLS_PER_LEG,
    MAX_RETAINED_ORDERS_PER_LEG, PortfolioExecutionEvidence, PortfolioFrameAccounting, PortfolioLegCapital,
    PortfolioLegExecution, PortfolioLegFrame, PortfolioPartitionRuntime, PortfolioQuoteDecision, PortfolioAuthorizationWitness,
    validate_execution_workload,
)
from .generalized_preview import PortfolioPreviewRejected
from .valuation import LegNotionalExposure, PortfolioPartitionValue, aggregate_notional_exposure, aggregate_partition_values

NATIVE_QUANTUM = Decimal("1e-18")


def convert_to_partition(assumptions, quote_amount, rounding=ROUND_HALF_EVEN):
    """Return native units and the exact residual numerator of the directed mapping."""
    risk = assumptions.research_risk
    numerator = risk.valuation.collateral_per_paper_quote if risk is not None and risk.valuation is not None else Decimal(1)
    denominator = assumptions.paper_quote_per_partition_unit or Decimal(1)
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        scaled = quote_amount * numerator
        converted = (scaled / denominator).quantize(NATIVE_QUANTUM, rounding=rounding)
        return converted, scaled - converted * denominator


def quote_economics(quote):
    return quote.side, quote.level_index, quote.price, quote.size


def _margin_value(leg, allocation, margin):
    if margin is None:
        return ZERO
    if margin.unit == allocation.unit:
        return margin.projected_initial.quantize(NATIVE_QUANTUM, rounding=ROUND_CEILING)
    if margin.unit == leg.assumptions.quote_unit:
        return convert_to_partition(leg.assumptions, margin.projected_initial, ROUND_CEILING)[0]
    raise ValueError("portfolio margin unit does not match the PAPER or partition unit")


def _capital(leg, allocation, state, exposure, margin):
    vault = state.vault
    position, mark = vault.position_base, vault.mark_price
    used, used_residual = convert_to_partition(leg.assumptions, exposure.current_position_notional, ROUND_CEILING)
    quote, quote_residual = convert_to_partition(leg.assumptions, exposure.gross_quote_notional, ROUND_CEILING)
    pending_margin = max(ZERO, _margin_value(leg, allocation, margin) - used - quote)
    gross = max(exposure.current_position_notional, exposure.projected_long_notional, exposure.projected_short_notional)
    gross = convert_to_partition(leg.assumptions, gross, ROUND_CEILING)[0]
    pnl, pnl_residual = convert_to_partition(leg.assumptions, vault.net_pnl_quote, ROUND_FLOOR)
    equity = allocation.amount + pnl
    converted_equity = convert_to_partition(leg.assumptions, vault.equity_quote, ROUND_FLOOR)[0]
    spendable = max(ZERO, min(allocation.amount, equity, converted_equity))
    headroom = spendable - used - quote - pending_margin
    return PortfolioLegCapital(
        position_base=position, mark_quote=mark, equity=equity, net_pnl=pnl, spendable_capital=spendable,
        used_capital=used, reserved_quote_capital=quote, reserved_margin=pending_margin,
        available_headroom=max(ZERO, headroom), encumbrance_deficit=max(ZERO, -headroom),
        worst_case_gross_exposure=gross, equity_conversion_residual=pnl_residual,
        reservation_conversion_residual=used_residual + quote_residual,
        active_order_count=len(state.orders), submitted_order_count=state.submitted_order_count, fill_count=state.fill_count,
    )


def _assert_state(leg, state):
    vault = state.vault
    if (len(state.orders) > MAX_ACTIVE_ORDERS_PER_LEG or state.submitted_order_count > MAX_RETAINED_ORDERS_PER_LEG
            or state.fill_count > MAX_RETAINED_FILLS_PER_LEG or vault.ledger_version > MAX_LEDGER_ENTRIES_PER_LEG):
        raise PortfolioPreviewRejected("WORKLOAD_TOO_LARGE", leg.identity)
    if (vault.market != leg.identity.stable_key or vault.mode != "PAPER" or not vault.simulated
            or vault.accounting_complete != "COMPLETE" or vault.position_base is None or vault.mark_price is None
            or vault.net_pnl_quote is None or vault.equity_quote is None
            or vault.updated_at != state.timestamp
            or len({order.client_order_id for order in state.orders}) != len(state.orders)
            or any(order.market != vault.market for order in state.orders)):
        raise ValueError("invalid portfolio frame accounting evidence")
    with localcontext(DECIMAL_CONTEXT):
        if vault.reserved_capital_quote != reserved_capital(vault.position_base, vault.mark_price, (), state.orders):
            raise ValueError("resting portfolio reservations disagree with PAPER accounting")


def _exposure(state, quotes):
    vault = state.vault
    return exposure_metrics(quotes, vault.position_base, vault.mark_price, Decimal(1), state.orders)


def observed_capital(leg, allocation, state):
    _assert_state(leg, state)
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        return _capital(leg, allocation, state, _exposure(state, ()), state.margin)


def partition_capital(preview, capital):
    partitions = []
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        for snapshot in preview.accounting:
            identifier = snapshot.partition.partition_id
            owned = tuple(row for allocation, row in zip(preview.config.allocations, capital, strict=True)
                          if allocation.partition_id == identifier)
            pnl = sum((row.net_pnl for row in owned), ZERO)
            spendable = sum((row.spendable_capital for row in owned), ZERO)
            used = sum((row.used_capital for row in owned), ZERO)
            quote = sum((row.reserved_quote_capital for row in owned), ZERO)
            margin = sum((row.reserved_margin for row in owned), ZERO)
            headroom = snapshot.reservation_capacity - quote - margin
            # Legs cannot cover one another's deficits within a partition.
            free_per_leg = sum((row.available_headroom for row in owned), ZERO)
            partitions.append(PortfolioPartitionRuntime(
                partition_id=identifier, unit=snapshot.partition.unit, initial_capital=snapshot.initial_capital,
                allocated_capital=snapshot.allocated_capital, unallocated_reserve=snapshot.unallocated_reserve,
                equity=snapshot.initial_capital + pnl, net_pnl=pnl, spendable_capital=spendable,
                used_capital=used, reserved_quote_capital=quote, reserved_margin=margin,
                reservation_capacity=snapshot.reservation_capacity, available_headroom=max(ZERO, min(free_per_leg, headroom)),
                encumbrance_deficit=sum((row.encumbrance_deficit for row in owned), ZERO),
                reservation_deficit=max(ZERO, -headroom),
            ))
            # The static budget may be depleted; independently preserve the economic balance.
            if sum((row.equity for row in owned), snapshot.unallocated_reserve) != snapshot.initial_capital + pnl:
                raise ValueError("partition equity does not reconcile")
    return tuple(partitions)


def _rates(config, timestamp):
    reporting = config.reporting
    if reporting is None:
        return None
    available = {row.source_unit: row.target_units_per_source_unit for row in reporting.conversions
                 if row.valuation_at == timestamp}
    available[reporting.reporting_unit] = Decimal(1)
    return tuple(available.get(allocation.unit) for allocation in config.allocations)


def _projected_margin(margin_model, position_limit, state, quotes):
    if margin_model is None:
        return None
    vault = state.vault
    margin = evaluate_research_risk(
        margin_model, mark=vault.mark_price, position=vault.position_base, position_limit=position_limit,
        valuation_time=state.timestamp, quotes=quotes, existing=state.orders, net_pnl=vault.net_pnl_quote,
        include_stresses=False,
    ).margin
    if not opening_feasible(margin):
        raise ResearchRiskError("RISK_CAPITAL_INSUFFICIENT")
    return margin


def _constraint(config, index, snapshots, capacities, projected, reduction, rates):
    limits = config.risk_limits
    allocation = config.allocations[index]
    if projected.encumbrance_deficit:
        return "ALLOCATION_HEADROOM"
    owned = tuple(row for i, row in enumerate(snapshots)
                  if i != index and config.allocations[i].partition_id == allocation.partition_id) + (projected,)
    pending = sum((row.reserved_quote_capital + row.reserved_margin for row in owned), ZERO)
    if pending > capacities[allocation.partition_id]:
        return "RESERVATION_CAPACITY"
    if limits is None:
        return None
    if limits.max_capital_utilization is not None:
        used = sum((row.encumbered for row in owned), ZERO)
        spendable = sum((row.spendable_capital for row in owned), ZERO)
        if used > limits.max_capital_utilization * spendable:
            return "CAPITAL_UTILIZATION"

    # A liquidation-side quote may consume capital. It still has to meet all
    # native checks above, and cannot flip the position with other same-side fills.
    aggregate_required = any(limit is not None for limit in (
        limits.max_portfolio_gross_exposure, limits.max_market_exposure_fraction, limits.max_dex_exposure_fraction,
    ))
    if reduction:
        return None
    if limits.max_leg_gross_exposure is not None:
        if rates is None or rates[index] is None:
            return "VALUATION_UNAVAILABLE"
        if projected.worst_case_gross_exposure * rates[index] > limits.max_leg_gross_exposure:
            return "LEG_GROSS_EXPOSURE"
    if not aggregate_required:
        return None
    if rates is None or None in rates:
        return "VALUATION_UNAVAILABLE"

    projected_all = (*snapshots[:index], projected, *snapshots[index + 1:])
    gross = tuple(row.worst_case_gross_exposure * rate for row, rate in zip(projected_all, rates, strict=True))
    if limits.max_portfolio_gross_exposure is not None and sum(gross, ZERO) > limits.max_portfolio_gross_exposure:
        return "PORTFOLIO_GROSS_EXPOSURE"
    spendable = sum((row.spendable_capital * rate for row, rate in zip(projected_all, rates, strict=True)), ZERO)
    if limits.max_market_exposure_fraction is not None and gross[index] > spendable * limits.max_market_exposure_fraction:
        return "MARKET_CONCENTRATION"
    if limits.max_dex_exposure_fraction is not None:
        dex = config.legs[index].identity.dex
        gross_dex = sum((amount for row, amount in zip(config.legs, gross, strict=True) if row.identity.dex == dex), ZERO)
        if gross_dex > spendable * limits.max_dex_exposure_fraction:
            return "DEX_CONCENTRATION"
    return None


def restrict_quotes(preview, index, state, quotes, snapshots, model, position_limit):
    """Evaluate normalized lots in level order, preferring asks at a tied level."""
    config = preview.config
    leg, allocation = config.legs[index], config.allocations[index]
    capacities = {snapshot.partition.partition_id: snapshot.reservation_capacity for snapshot in preview.accounting}
    approved, decisions = [], []
    rates = _rates(config, state.timestamp)
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        position = state.vault.position_base
        uncertain = any(order.status == "UNKNOWN" for order in state.orders)
        for quote in sorted(quotes, key=lambda row: (row.level_index, row.side)):
            if uncertain:
                reason = "EXISTING_ORDER_UNCERTAINTY"
            elif state.vault.equity_quote <= 0:
                reason = "DEPLETED_EQUITY"
            else:
                trial = (*approved, quote)
                exposure = _exposure(state, trial)
                reducing = ((quote.side == "ASK" and position > 0 and exposure.projected_short_base >= 0)
                            or (quote.side == "BID" and position < 0 and exposure.projected_long_base <= 0))
                try:
                    margin = _projected_margin(model, position_limit, state, trial)
                except ResearchRiskError:
                    reason = "MARGIN_OPENING_INFEASIBLE"
                else:
                    projected = _capital(leg, allocation, state, exposure, margin)
                    reason = _constraint(config, index, snapshots, capacities, projected, reducing, rates)
            if reason is None:
                approved.append(quote)
            decisions.append(PortfolioQuoteDecision(quote=quote_economics(quote), reason=reason))
    return tuple(approved), tuple(decisions)


def execution_status(rows):
    if not any(row.authorized_quotes for row in rows):
        return "NO_EXECUTABLE_QUOTES"
    if any(row.local_reason or any(decision.reason is not None for decision in row.decisions) for row in rows):
        return "COMPLETED_WITH_RESTRICTIONS"
    return "COMPLETED"


def leg_fingerprint(paper_binding, simulation, research_risk):
    return stable_fingerprint(canonical((paper_binding, simulation, research_risk)))


def financial_summary(preview, legs, closing):
    config = preview.config
    timestamp, partitions = closing.timestamp, closing.partitions

    def aggregate(metric, amounts):
        return aggregate_partition_values(
            tuple(PortfolioPartitionValue(partition_id=part.partition_id, unit=part.unit, amount=amount)
                  for part, amount in zip(partitions, amounts, strict=True)),
            config.reporting, valuation_at=timestamp, metric=metric,
        )

    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        equity = aggregate("EQUITY", (part.equity for part in partitions))
        pnl = aggregate("NET_PNL", (part.net_pnl for part in partitions))

        def flows(field):
            amounts = tuple(convert_to_partition(spec.assumptions, getattr(leg.simulation.vault, field))[0]
                            for spec, leg in zip(config.legs, legs, strict=True))
            return tuple(sum((amount for leg, amount in zip(legs, amounts, strict=True)
                              if leg.allocation.partition_id == part.partition_id), ZERO) for part in partitions)

        fees = aggregate("FEES", flows("fees_quote"))
        funding = aggregate("FUNDING", flows("funding_quote"))
        notionals = tuple(LegNotionalExposure(
            instrument=leg.identity, partition_id=leg.allocation.partition_id, unit=leg.allocation.unit,
            valuation_at=timestamp, base_quantity=leg.ending.position_base,
            signed_notional=convert_to_partition(spec.assumptions,
                                                leg.ending.position_base * leg.ending.mark_quote, ROUND_UP)[0],
        ) for spec, leg in zip(config.legs, legs, strict=True))
        exposure = aggregate_notional_exposure(preview.accounting, notionals, config.reporting,
                                              valuation_at=timestamp, equity=equity)
    return dict(partitions=partitions, equity=equity, pnl=pnl, fees=fees, funding=funding, exposure=exposure)


async def execute_generalized_portfolio(
    engine, preview, prepared, *, execution_assumptions=None, start_guard: Callable[[], None] | None = None,
    unavailable_by_market=None,
):
    """Advance all resting books first, then authorize markets in canonical order."""
    config = preview.config
    supervisor_recommendations = {}
    validate_execution_workload(config)
    execution_assumptions = execution_assumptions or PaperExecutionAssumptions()
    shared_clock = SimulationClock(config.clock.start_at)
    frames = []
    risk_runs = tuple(PaperRiskRun(admission.risk_model) if admission.risk_model is not None else None
                      for admission, _ in prepared)
    with localcontext(DECIMAL_CONTEXT):
        async with AsyncExitStack() as stack:
            sessions = []
            for captured, (admission, inputs), risk_run in zip(preview.legs, prepared, risk_runs, strict=True):
                if (admission.status != "ELIGIBLE" or admission.identity != captured.identity
                        or admission.binding != captured.paper_binding or admission.scoped_evidence != captured.source
                        or inputs.strategy.amm_model != captured.proposal.asset_amm_policy.controls.amm_model):
                    raise ValueError("portfolio session requires independently bound PAPER admission")
                simulation = inputs.simulation.model_copy(update={"execution": execution_assumptions})
                unavailable = (unavailable_by_market or {}).get(captured.identity.stable_key)
                session = engine.run_frames(
                    clock=shared_clock, dataset=inputs.dataset, strategy_config=inputs.strategy, agent_config=inputs.agents,
                    risk_config=inputs.risk, simulation_config=simulation, scenario=captured.proposal.scenario.value,
                    generalized_profile=admission.profile, paper_risk_run=risk_run,
                    minimum_order_notional=captured.proposal.minimum_order_notional,
                    **({"unavailable_sequences": unavailable} if unavailable else {}),
                )
                sessions.append(await stack.enter_async_context(aclosing(session)))

            if start_guard is not None:
                start_guard()
            for sequence, timestamp in enumerate(config.clock.frame_times(), start=1):
                try:
                    proposals = [await anext(session) for session in sessions]
                except SimulationFrameEvidenceLimitError:
                    raise PortfolioPreviewRejected("WORKLOAD_TOO_LARGE") from None
                if any(not isinstance(item, SimulationFrameProposal) or item.state.timestamp != timestamp
                       or item.state.sequence != sequence for item in proposals):
                    raise ValueError("portfolio sessions did not share the modeled clock")
                capital = [observed_capital(leg, allocation, proposal.state) for leg, allocation, proposal in zip(
                    config.legs, config.allocations, proposals, strict=True,
                )]
                observed = []
                for index, (session, proposal, (admission, inputs)) in enumerate(zip(sessions, proposals, prepared, strict=True)):
                    approved, decisions = restrict_quotes(
                        preview, index, proposal.state, proposal.quotes, capital,
                        admission.risk_model, inputs.strategy.hard_inventory_limit_base,
                    )
                    try:
                        result = await session.asend(approved)
                    except SimulationFrameEvidenceLimitError:
                        raise PortfolioPreviewRejected("WORKLOAD_TOO_LARGE", config.legs[index].identity) from None
                    if (not isinstance(result, SimulationFrameCompletion) or result.state.timestamp != timestamp
                            or result.state.sequence != sequence):
                        raise ValueError("portfolio frame did not complete")
                    leg, allocation = config.legs[index], config.allocations[index]
                    capital[index] = observed_capital(leg, allocation, result.state)
                    local_reason = result.risk_reason
                    if not proposal.quotes:
                        local_reason = ("DEPLETED_EQUITY" if proposal.state.vault.equity_quote <= 0 else
                                        "LOCAL_MARGIN_INFEASIBLE" if proposal.local_margin_retired else
                                        "LOCAL_FIREWALL" if proposal.local_risk_state == "HALT" else "NO_EXECUTABLE_QUOTES")
                    observed.append(PortfolioLegFrame(
                        market_key=leg.identity.stable_key, opening_order_ids=tuple(order.client_order_id for order in proposal.state.orders),
                        decisions=decisions, authorized_quotes=tuple(map(quote_economics, result.quotes)),
                        local_risk_state=result.local_risk_state, local_reason=local_reason,
                        authorization_fingerprint=result.authorization_fingerprint, agent_fingerprint=result.agent_fingerprint,
                        quote_authorization=result.authorization, risk_position_base=result.risk_decision.exposure.current_position,
                        risk_equity_quote=result.risk_decision.pnl_drawdown.current_equity,
                        ending=capital[index],
                        authorization_witness=PortfolioAuthorizationWitness(
                            authorized_metadata=quote_metadata_columns(result.quotes),
                            risk_candidates=tuple(map(quote_economics, result.risk_candidates)),
                            agent_material=PortfolioAgentAuthority.from_decision(result.agent_decision, supervisor_recommendations),
                        ),
                    ))
                frames.append(PortfolioFrameAccounting(sequence=sequence, timestamp=timestamp, legs=tuple(observed),
                                                       partitions=partition_capital(preview, capital)))

            legs = []
            for index, (session, leg, allocation, captured, risk_run) in enumerate(
                    zip(sessions, config.legs, config.allocations, preview.legs, risk_runs, strict=True)):
                result = await anext(session)
                if not isinstance(result, SimulationResult):
                    raise ValueError("portfolio leg did not produce a simulation result")
                evidence = risk_run.evidence() if risk_run is not None else None
                legs.append(PortfolioLegExecution(
                    identity=leg.identity, amm_model=leg.assumptions.controls.amm_model, allocation=allocation,
                    quote_unit=leg.assumptions.quote_unit, paper_binding=captured.paper_binding,
                    status=execution_status(tuple(frame.legs[index] for frame in frames)),
                    ending=frames[-1].legs[index].ending, simulation=result, research_risk=evidence,
                    result_fingerprint=leg_fingerprint(captured.paper_binding, result, evidence),
                ))
    return PortfolioExecutionEvidence(
        legs=tuple(legs), frames=tuple(frames), authorization_witness_version=AUTHORIZATION_WITNESS_VERSION,
        supervisor_recommendations=tuple(row for _, row in supervisor_recommendations.values()),
        **financial_summary(preview, legs, frames[-1]),
    )
