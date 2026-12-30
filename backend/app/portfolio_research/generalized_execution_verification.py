"""Offline reconciliation of retained coordinated PAPER results."""
from collections import defaultdict
from datetime import timedelta
from decimal import localcontext
from types import SimpleNamespace

from app.accounting import AccountingConfig, AccountingService
from app.amm.models import QuoteLevel
from app.execution.models import Fill, OrderStatus, StrategyOrder
from app.execution.research import PaperExecutionAssumptions
from app.research_comparison.assumptions import capture_assumptions
from app.risk.authorization import recompute_authorization_fingerprint
from app.risk.market_risk_engine import ResearchRiskError, evaluate_research_risk
from app.simulation.engine import SimulationClock, SimulationFrameState, simulation_run_fingerprint
from app.simulation.generalized_market_profiles import DECIMAL_CONTEXT
from app.simulation.models import stable_fingerprint

from .accounting import validate_native_accounting
from .capital import ZERO
from .generalized_execution import (
    execution_status, financial_summary, leg_fingerprint, observed_capital, partition_capital,
    quote_economics, restrict_quotes,
)
from .generalized_execution_models import (
    MAX_LEDGER_ENTRIES_PER_LEG, MAX_RETAINED_FILLS_PER_LEG, MAX_RETAINED_ORDERS_PER_LEG,
    validate_execution_workload,
)
from .generalized_preview import _leg_assessment

_ACTIVE = {OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED}
_TERMINAL = {OrderStatus.CANCELLED, OrderStatus.FILLED}
_LOCAL_RESTRICTIONS = {
    "AUTHORIZATION_RETIRED_AFTER_FILL", "DEPLETED_EQUITY", "LOCAL_CAPITAL_INSUFFICIENT", "LOCAL_FIREWALL", "LOCAL_MARGIN_INFEASIBLE",
    "NO_EXECUTABLE_QUOTES", "PRECISION_OR_MINIMUM_NOTIONAL",
}


def _verify_simulation(witness, captured, inputs, profile, model, execution):
    result = witness.simulation
    config = inputs.simulation.model_copy(update={"execution": execution})
    accounting_config = AccountingConfig(**(config.accounting.model_dump() | {
        "paper_initial_equity_quote": config.initial_equity_quote,
    }))
    if (result.engine_version != captured.simulation_engine_version or not result.simulated
            or result.scenario != captured.proposal.scenario.value or result.dataset_fingerprint != inputs.dataset.fingerprint
            or result.strategy_fingerprint != stable_fingerprint(inputs.strategy)
            or result.research_market != captured.identity.stable_key
            or result.market_profile_fingerprint != captured.profile_fingerprint
            or result.execution_assumptions != execution.model_dump(mode="json")
            or result.execution_assumptions_fingerprint != execution.fingerprint
            or result.run_fingerprint != simulation_run_fingerprint(
                dataset_fingerprint=inputs.dataset.fingerprint, strategy=inputs.strategy, agents=inputs.agents,
                risk=inputs.risk, accounting_config=accounting_config, simulation_config=config, profile=profile,
                research_risk_model=model,
            )
            or result.research_assumptions != capture_assumptions(inputs.dataset, inputs.dataset.frames, result.scenario, None)
            or result.metrics.frame_count != len(inputs.dataset.frames)
            or len(result.trace) > captured.proposal.trace_max_points
            or result.metrics.starting_equity != config.initial_equity_quote or result.vault is None
            or result.vault.initial_equity_quote != config.initial_equity_quote
            or result.accounting_fingerprint != result.vault.accounting_fingerprint
            or result.metrics.fill_count != len(result.fills)
            or len(result.orders) > MAX_RETAINED_ORDERS_PER_LEG or len(result.fills) > MAX_RETAINED_FILLS_PER_LEG
            or len(result.accounting_ledger) != result.vault.ledger_version
            or len(result.accounting_ledger) > MAX_LEDGER_ENTRIES_PER_LEG
            or witness.result_fingerprint != leg_fingerprint(captured.paper_binding, result, witness.research_risk)):
        raise ValueError("portfolio leg simulation binding mismatch")
    final_frame = inputs.dataset.frames[-1]
    validate_native_accounting(SimpleNamespace(
        market=captured.identity.stable_key, vault=result.vault, metrics=result.metrics,
        market_assumptions=SimpleNamespace(representative_frame_timestamp=final_frame.timestamp,
                                           mark_price=final_frame.perp_context.mark_price),
    ))
    return accounting_config


def _orders_and_fills(result, frames, execution):
    market = result.research_market
    books = {frame.timestamp: frame.market for frame in frames}
    orders = {}
    created = defaultdict(list)
    for order in map(StrategyOrder.model_validate, result.orders):
        identifier = order.client_order_id
        if (order.market != market or order.side not in ("ASK", "BID") or order.venue_order_id is not None
                or order.level_index is None or not 0 <= order.level_index < 50
                or order.created_at not in books or order.updated_at not in books or order.updated_at < order.created_at
                or identifier in orders or order.status not in (_ACTIVE | _TERMINAL)
                or not ZERO <= order.filled_size <= order.size
                or (order.status == OrderStatus.OPEN and order.filled_size != 0)
                or (order.status == OrderStatus.PARTIALLY_FILLED and not 0 < order.filled_size < order.size)
                or (order.status == OrderStatus.FILLED and order.filled_size != order.size)):
            raise ValueError("invalid portfolio PAPER order history")
        orders[identifier] = order
        created[order.created_at].append(order)
    resting, immediate, filled = defaultdict(list), defaultdict(list), defaultdict(lambda: ZERO)
    previous = frames[0].timestamp
    for fill in map(Fill.model_validate, result.fills):
        order = orders.get(fill.client_order_id)
        book = books.get(fill.timestamp)
        if (order is None or fill.market != market or fill.side != order.side
                or fill.execution_mode != "PAPER" or book is None
                or not previous <= fill.timestamp or not order.created_at <= fill.timestamp <= order.updated_at
                or fill.size <= ZERO or fill.price <= ZERO
                or (order.price < book.best_ask if order.side == "BID" else order.price > book.best_bid)
                or (fill.price > order.price if fill.side == "BID" else fill.price < order.price)
                or (execution.modeled and not fill.source.startswith("HYPOTHETICAL MODELED PAPER FILL:"))
                or (not execution.modeled and (fill.source != "SIMULATED PAPER FILL" or fill.price != order.price))):
            raise ValueError("invalid portfolio PAPER fill history")
        previous = fill.timestamp
        (immediate if order.created_at == fill.timestamp else resting)[fill.timestamp].append(fill)
        filled[order.client_order_id] += fill.size
    if any(order.filled_size != filled[key] for key, order in orders.items()):
        raise ValueError("portfolio fills do not reconcile to their orders")
    for timestamp, submitted in created.items():
        slots = [(order.side, order.level_index) for order in submitted]
        if slots != sorted(set(slots)) or any(fill.client_order_id != submitted[-1].client_order_id
                                              for fill in immediate[timestamp]):
            raise ValueError("portfolio order submission sequence violates frame authorization")
    pending = result.pending_cancellation_deadlines
    if ((pending is None) == execution.modeled or any(
        key not in orders or orders[key].status not in _ACTIVE or deadline <= frames[-1].timestamp
        or not execution.cancel_latency_ms or deadline - timedelta(milliseconds=execution.cancel_latency_ms) not in books
        or deadline - timedelta(milliseconds=execution.cancel_latency_ms) < orders[key].created_at
        for key, deadline in (pending or {}).items()
    )):
        raise ValueError("portfolio pending cancellations do not reconcile")
    return created, resting, immediate


def _replay_leg(witness, frames, inputs, model, config, execution):
    result = witness.simulation
    clock = SimulationClock(frames[0].timestamp)
    account = AccountingService(result.research_market, config=config, clock=clock)
    created, resting, immediate = _orders_and_fills(result, frames, execution)
    active, filled = {}, defaultdict(lambda: ZERO)
    submit_count = fill_count = 0

    def book():
        return tuple(order.model_copy(update={
            "filled_size": filled[key], "status": OrderStatus.PARTIALLY_FILLED if filled[key] else OrderStatus.OPEN,
        }) for key, order in active.items())

    def record(fills):
        nonlocal fill_count
        for fill in fills:
            key = fill.client_order_id
            if key not in active:
                raise ValueError("portfolio fill references a nonresting order")
            account.ingest_fill(fill)
            filled[key] += fill.size
            fill_count += 1
            if filled[key] == active[key].size:
                active.pop(key)

    def state(frame, orders, vault):
        margin = None
        if model is not None:
            try:
                margin = evaluate_research_risk(
                    model, mark=vault.mark_price, position=vault.position_base,
                    position_limit=inputs.strategy.hard_inventory_limit_base, valuation_time=frame.timestamp,
                    existing=orders, net_pnl=vault.net_pnl_quote, include_stresses=False,
                ).margin
            except ResearchRiskError:
                pass
        return SimulationFrameState(frame.sequence, frame.timestamp, vault, orders, margin, submit_count, fill_count)

    for frame, detail in zip(frames, witness.frames, strict=True):
        timestamp = frame.timestamp
        clock.set(timestamp)
        if execution.modeled and execution.cancel_latency_ms:
            # Cancellation deadlines are as-of evidence. An older order
            # confirmed canceled on this frame may have settled before matching.
            for key, order in tuple(active.items()):
                if order.status == OrderStatus.CANCELLED and order.updated_at == timestamp:
                    if order.created_at + timedelta(milliseconds=execution.cancel_latency_ms) > timestamp:
                        raise ValueError("portfolio cancellation predates its modeled deadline")
                    active.pop(key)
        record(resting[timestamp])
        account.observe_funding(frame.perp_context)
        account.mark(frame.perp_context.mark_price, observed_at=timestamp)
        opening = book()
        if tuple(order.client_order_id for order in opening) != detail.opening_order_ids:
            raise ValueError("portfolio opening orders do not reconcile")
        start = state(frame, opening, account.reservation_snapshot((), opening))

        for key, order in tuple(active.items()):
            if order.status == OrderStatus.CANCELLED and order.updated_at == timestamp:
                active.pop(key)
        authorized = set(detail.authorized_quotes)
        for order in created[timestamp]:
            if quote_economics(order) not in authorized:
                raise ValueError("a portfolio order lacks a coordinated authorization")
            active[order.client_order_id] = order
            submit_count += 1
        record(immediate[timestamp])
        account.mark(frame.perp_context.mark_price, observed_at=timestamp)
        closing = book()
        account.reserve((), closing)
        yield start, state(frame, closing, account.snapshot())

    actual = account.snapshot()
    fields = ("ledger_fingerprint", "equity_quote", "settled_capital_quote", "position_base", "mark_price",
              "reserved_capital_quote", "realized_pnl_quote", "unrealized_pnl_quote", "fees_quote", "funding_quote")
    if (account.ledger.entries(MAX_LEDGER_ENTRIES_PER_LEG) != result.accounting_ledger
            or any(getattr(actual, field) != getattr(result.vault, field) for field in fields)):
        raise ValueError("portfolio financial ledger or final vault does not reconcile")


def _verify_selection(preview, index, opening, detail, capital, assessment, inputs):
    spec = preview.config.legs[index]
    candidates = tuple(QuoteLevel(side=side, level_index=level, price=price, size=size, distance_bps=0,
                                  source_model=spec.assumptions.controls.amm_model)
                       for side, level, price, size in (decision.quote for decision in detail.decisions))
    if len({(row.side, row.level_index) for row in candidates}) != len(candidates):
        raise ValueError("duplicate portfolio quote decision")
    selected, verified = restrict_quotes(
        preview, index, opening, candidates, capital, assessment.risk_model, inputs.strategy.hard_inventory_limit_base,
    )
    authorized = {(q.side, q.level_index, q.price): q.size for q in selected}
    slots = {(side, level) for side, level, _, _ in detail.authorized_quotes}
    auth = detail.quote_authorization
    if (detail.decisions != verified or len(slots) != len(detail.authorized_quotes)
            or any(size > authorized.get((side, level, price), ZERO)
                   for side, level, price, size in detail.authorized_quotes)
            or detail.local_reason not in (_LOCAL_RESTRICTIONS | {None})
            or (detail.local_risk_state == "HALT" and (detail.decisions or detail.authorized_quotes))):
        raise ValueError("portfolio prequote decision does not reconcile")
    if (auth.authorization_fingerprint != detail.authorization_fingerprint
            or auth.authorization_fingerprint != recompute_authorization_fingerprint(auth)
            or detail.local_risk_state != auth.risk_state
            or (not auth.authorized and detail.authorized_quotes) or auth.agent_fingerprint != detail.agent_fingerprint
            or auth.authorized_quote_count != len(detail.authorized_quotes)
            or auth.bid_authorized != any(side == "BID" for side, _ in slots)
            or auth.ask_authorized != any(side == "ASK" for side, _ in slots)
            or auth.reference_version != opening.sequence or auth.inventory_version != opening.fill_count
            or auth.created_at != opening.timestamp or detail.risk_position_base != opening.vault.position_base
            or detail.risk_equity_quote != opening.vault.equity_quote):
        raise ValueError("portfolio local authorization evidence does not reconcile")


def verify_execution(evidence, preview, execution_assumptions=None):
    config = preview.config
    validate_execution_workload(config)
    frame_times = config.clock.frame_times()
    if (tuple(frame.timestamp for frame in evidence.frames) != frame_times
            or tuple(frame.sequence for frame in evidence.frames) != tuple(range(1, len(frame_times) + 1))
            or len(evidence.legs) != len(config.legs)
            or any(tuple(leg.market_key for leg in frame.legs) != tuple(leg.identity.stable_key for leg in config.legs)
                   for frame in evidence.frames)):
        raise ValueError("portfolio result does not contain the complete canonical clock and cohort")

    replays, assessments, scenarios = [], [], []
    with localcontext(DECIMAL_CONTEXT):
        for index, (spec, allocation, captured, leg) in enumerate(
                zip(config.legs, config.allocations, preview.legs, evidence.legs, strict=True)):
            frames = tuple(frame.legs[index] for frame in evidence.frames)
            if (leg.identity != spec.identity or leg.amm_model != spec.assumptions.controls.amm_model
                    or leg.allocation != allocation or leg.quote_unit != spec.assumptions.quote_unit
                    or leg.paper_binding != captured.paper_binding or leg.status != execution_status(frames)
                    or leg.ending != frames[-1].ending):
                raise ValueError("portfolio leg result does not match its original allocation or evidence")
            assessment = _leg_assessment(config, spec, allocation, captured.source, preview.evaluated_at)
            inputs = assessment._build_inputs()
            execution = execution_assumptions or PaperExecutionAssumptions.model_validate(leg.simulation.execution_assumptions)
            simulation_config = _verify_simulation(leg, captured, inputs, assessment.profile, assessment.risk_model, execution)
            risk = leg.research_risk
            if ((risk is None) != (assessment.risk_model is None) or (risk is not None and (
                    risk.model_fingerprint != captured.risk_model_fingerprint
                    or tuple((row.sequence, row.state, row.authorized_quotes) for row in risk.frames)
                    != tuple((seq, row.local_risk_state, len(row.authorized_quotes)) for seq, row in enumerate(frames, 1))
            ))):
                raise ValueError("portfolio market risk evidence does not match the simulation")
            replays.append(_replay_leg(SimpleNamespace(simulation=leg.simulation, frames=frames), inputs.dataset.frames,
                                       inputs, assessment.risk_model, simulation_config, execution))
            assessments.append(assessment)
            scenarios.append(inputs)

        for frame, replayed in zip(evidence.frames, zip(*replays, strict=True), strict=True):
            capital = [observed_capital(spec, allocation, pair[0]) for spec, allocation, pair in zip(
                config.legs, config.allocations, replayed, strict=True,
            )]
            for index, (opening, ending) in enumerate(replayed):
                detail = frame.legs[index]
                _verify_selection(preview, index, opening, detail, capital, assessments[index], scenarios[index])
                capital[index] = observed_capital(config.legs[index], config.allocations[index], ending)
                if capital[index] != detail.ending:
                    raise ValueError("portfolio end-of-frame leg capital does not reconcile")
            if partition_capital(preview, capital) != frame.partitions:
                raise ValueError("portfolio end-of-frame partition capital does not reconcile")

    expected = financial_summary(preview, evidence.legs, evidence.frames[-1])
    if any(getattr(evidence, key) != value for key, value in expected.items()):
        raise ValueError("portfolio aggregate accounting does not reconcile")
