"""Offline reconciliation of retained coordinated PAPER results."""
from collections import defaultdict
from datetime import timedelta
from decimal import localcontext
from types import SimpleNamespace

from app.accounting import AccountingConfig, AccountingService
from app.accounting.pnl import to_pnl_drawdown
from app.agents.supervisor import authority_adjustments
from app.amm.models import QuoteLevel
from app.execution.models import Fill, OrderStatus, StrategyOrder
from app.execution.quote_reconciler import ReconcileActionType, reconcile_quotes
from app.execution.research import PaperExecutionAssumptions
from app.market_data.history import MarketPriceHistory
from app.research_comparison.assumptions import capture_assumptions
from app.risk.authorization import fingerprint, recompute_authorization_fingerprint
from app.risk.firewall import RiskFirewall
from app.risk.market_risk_engine import ResearchRiskError, evaluate_research_risk
from app.simulation.engine import SimulationClock, SimulationFrameState, simulation_run_fingerprint
from app.simulation.generalized_market_profiles import DECIMAL_CONTEXT
from app.simulation.models import stable_fingerprint
from app.simulation.references import build_simulated_references

from .accounting import validate_native_accounting
from .capital import ZERO
from .generalized_authorization import verify_authorized_quote_witness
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


def _verify_simulation(witness, captured, inputs, profile, model, execution, *, unavailable_sequences=frozenset()):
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
                research_risk_model=model, unavailable_sequences=unavailable_sequences,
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
                or ((order.status == OrderStatus.FILLED) != (order.filled_size == order.size))):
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
    return created, resting, immediate


def _replay_leg(witness, frames, inputs, model, config, execution, supervisor_recommendations, *,
                unavailable_sequences=frozenset()):
    result = witness.simulation
    clock = SimulationClock(frames[0].timestamp)
    account = AccountingService(result.research_market, config=config, clock=clock)
    history = MarketPriceHistory(max_samples=max(1000, inputs.strategy.volatility_window_samples,
                                                 inputs.agents.regime_momentum_window_samples))
    firewall = RiskFirewall(inputs.risk, generalized_paper=True)
    created, resting, immediate = _orders_and_fills(result, frames, execution)
    active, filled = {}, defaultdict(lambda: ZERO)
    pending_cancels, replayed_fills = {}, []
    cancel_delay = timedelta(milliseconds=execution.cancel_latency_ms)
    submit_count = fill_count = 0
    previous_agent, agent_version = None, 0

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
            replayed_fills.append(fill)
            account.observe_execution_fills(replayed_fills)
            filled[key] += fill.size
            fill_count += 1
            if filled[key] == active[key].size:
                active.pop(key)
                pending_cancels.pop(key, None)

    def confirm_cancel(key, timestamp):
        order = active.pop(key)
        if order.status != OrderStatus.CANCELLED or order.updated_at != timestamp:
            raise ValueError("portfolio cancellation confirmation does not reconcile")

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
        available = frame.sequence not in unavailable_sequences
        if available:
            for key, deadline in tuple(pending_cancels.items()):
                if deadline <= timestamp:
                    confirm_cancel(key, timestamp)
                    pending_cancels.pop(key)
        elif created[timestamp] or resting[timestamp] or immediate[timestamp] or detail.authorized_quotes:
            raise ValueError("portfolio downtime cannot submit, fill or authorize orders")
        record(resting[timestamp])
        account.observe_funding(frame.perp_context)
        account.mark(frame.perp_context.mark_price, observed_at=timestamp)
        opening = book()
        if tuple(order.client_order_id for order in opening) != detail.opening_order_ids:
            raise ValueError("portfolio opening orders do not reconcile")
        account.reserve((), opening)
        start = state(frame, opening, account.snapshot())

        history.add_snapshot(frame.market)
        refs = build_simulated_references(
            frame, agreement_bps=inputs.risk.source_agreement_bps,
            outlier_bps=inputs.risk.source_outlier_bps, version=frame.sequence,
        )
        auth = detail.quote_authorization
        if (auth.evidence_fingerprint != fingerprint(refs) or auth.market_version != history.version
                or auth.perp_version != frame.perp_context.version or auth.risk_version != frame.sequence):
            raise ValueError("portfolio local authorization evidence does not reconcile")
        if detail.authorization_witness is not None:
            agent_material = detail.authorization_witness.agent_material
            recommendations = agent_material.resolve(supervisor_recommendations)
            agent = agent_material.fingerprint(inputs.agents, recommendations)
            if previous_agent != agent:
                previous_agent = agent
                agent_version += 1
            if (auth.agent_fingerprint, auth.agent_version) != (agent, agent_version):
                raise ValueError("portfolio supervisor authority evidence does not reconcile")
            risk_frame = witness.research_risk.frames[frame.sequence - 1] if witness.research_risk else None
            candidates = detail.authorization_witness.risk_candidates
            decision = _verify_frame_risk(auth, candidates, risk_frame,
                                          frame, refs, opening, account, model, inputs, firewall, history.version,
                                          venue_uncertain=not available)
            authorized = verify_authorized_quote_witness(detail, inputs.strategy.amm_model)
            _verify_quote_context(authorized, candidates, recommendations, agent_version, decision, inputs)
        else:
            authorized = tuple(QuoteLevel(side=side, level_index=level, price=price, size=size, distance_bps=0,
                                          source_model=inputs.strategy.amm_model)
                               for side, level, price, size in detail.authorized_quotes)
        account.reserve(authorized, opening)
        if (auth.accounting_fingerprint, auth.accounting_version) != (account.fingerprint, account.version):
            raise ValueError("portfolio authorization accounting does not reconcile")
        actions = reconcile_quotes(authorized, opening, inputs.strategy.replace_tolerance_bps,
                                   inputs.strategy.size_tolerance) if available else ()
        submissions = iter(created[timestamp])
        order = next(submissions, None)
        cancellation_pending = False
        for action in actions:
            if action.action in {ReconcileActionType.CANCEL, ReconcileActionType.REPLACE}:
                key = action.existing.client_order_id
                if cancel_delay:
                    pending_cancels.setdefault(key, timestamp + cancel_delay)
                    cancellation_pending = True
                else:
                    confirm_cancel(key, timestamp)
            # A cancellation requested on this frame can defer every subsequent submission.
            if action.action not in {ReconcileActionType.CREATE, ReconcileActionType.REPLACE} or cancellation_pending:
                continue
            if order is None or quote_economics(order) != quote_economics(action.desired):
                if detail.local_reason not in {"AUTHORIZATION_RETIRED_AFTER_FILL", "LOCAL_CAPITAL_INSUFFICIENT"}:
                    raise ValueError("portfolio order submission does not reconcile")
                break
            active[order.client_order_id] = order
            submit_count += 1
            order = next(submissions, None)
        if order is not None:
            raise ValueError("a portfolio order lacks a coordinated authorization")
        record(immediate[timestamp])
        account.mark(frame.perp_context.mark_price, observed_at=timestamp)
        closing = book()
        account.reserve((), closing)
        yield start, state(frame, closing, account.snapshot())

    expected_active = {order.client_order_id for orders in created.values() for order in orders if order.status in _ACTIVE}
    if (set(active) != expected_active
            or (pending_cancels if execution.modeled else None) != result.pending_cancellation_deadlines):
        raise ValueError("portfolio pending cancellations do not reconcile")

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
            or auth.authorized != (auth.risk_state != "HALT")
            or (not auth.authorized and detail.authorized_quotes) or auth.agent_fingerprint != detail.agent_fingerprint
            or auth.authorized_quote_count != len(detail.authorized_quotes)
            or auth.bid_authorized != any(side == "BID" for side, _ in slots)
            or auth.ask_authorized != any(side == "ASK" for side, _ in slots)
            or auth.reference_version != opening.sequence or auth.inventory_version != opening.fill_count
            or auth.created_at != opening.timestamp or detail.risk_position_base != opening.vault.position_base
            or detail.risk_equity_quote != opening.vault.equity_quote):
        raise ValueError("portfolio local authorization evidence does not reconcile")


def _verify_frame_risk(auth, candidates, risk_frame, frame, refs, opening, account, model, inputs, firewall, market_version,
                       *, venue_uncertain=False):
    quotes = tuple(QuoteLevel(side=side, level_index=level, price=price, size=size,
                             distance_bps=0, source_model=inputs.strategy.amm_model)
                   for side, level, price, size in candidates)
    if len({(quote.side, quote.level_index) for quote in quotes}) != len(quotes):
        raise ValueError("portfolio risk candidates must have distinct quote slots")
    vault = account.reservation_snapshot(quotes, opening)
    mark = frame.perp_context.mark_price
    research = None
    if model is not None:
        try:
            research = evaluate_research_risk(
                model, mark=mark, position=vault.position_base, position_limit=inputs.strategy.hard_inventory_limit_base,
                valuation_time=frame.timestamp, quotes=quotes, existing=opening, net_pnl=vault.net_pnl_quote,
                include_stresses=False,
            )
        except ResearchRiskError:
            pass
    decision = firewall.evaluate(
        refs=refs, quotes=quotes, current_position=vault.position_base, mark=mark, liquidation=None, pnl=to_pnl_drawdown(vault),
        market_version=market_version, inventory_version=account.position.version, perp_version=frame.perp_context.version,
        venue_uncertain=venue_uncertain,
        existing_orders=opening, capital=vault, max_capital_utilization=account.config.max_capital_utilization,
        research_risk=research, research_risk_invalid=model is not None and research is None,
    ).model_copy(update={"created_at": frame.timestamp})
    if (auth.risk_fingerprint != fingerprint(decision) or auth.risk_state != decision.state
            or auth.reasons != decision.reasons or auth.authorized != decision.allow_quotes):
        raise ValueError("portfolio local authorization evidence does not match the firewall decision")
    if risk_frame is not None and (risk_frame.candidate_quotes != len(quotes)
            or risk_frame.projected_headroom != (research.margin.projected_headroom if research else None)
            or risk_frame.decision_reasons != tuple(reason[:180] for reason in decision.reasons[:16])):
        raise ValueError("portfolio frame market risk snapshot does not reconcile")
    return decision


def _verify_quote_context(quotes, candidates, recommendations, agent_version, decision, inputs):
    candidate_economics = {(side, level): (price, size) for side, level, price, size in candidates}
    if inputs.agents.agents_enabled:
        spread, bid, ask, levels = authority_adjustments(inputs.agents, recommendations)
        agent_states = tuple(row.state for row in recommendations[:3])
    else:
        spread = bid = ask = levels = agent_version = None
        agent_states = (None, None, None)
    for quote in quotes:
        risk_size = (inputs.risk.reduce_inventory_increasing_multiplier
                     if decision.state == "REDUCE" and quote.inventory_intent == "INVENTORY_INCREASING"
                     else decision.size_multiplier)
        if ((quote.pre_risk_price, quote.pre_risk_size) != candidate_economics.get((quote.side, quote.level_index))
                or quote.risk_state != decision.state or quote.risk_spread_multiplier != decision.spread_multiplier
                or quote.risk_size_multiplier != risk_size):
            raise ValueError("portfolio authorization quote witness does not match the firewall candidate")
        if (quote.agent_version != agent_version or quote.agent_spread_multiplier != spread
                or quote.agent_size_multiplier != (bid if quote.side == "BID" else ask)
                or (quote.agent_regime, quote.agent_toxic_flow_state, quote.agent_execution_quality_state) != agent_states
                or (levels is not None and quote.level_index >= levels)):
            raise ValueError("portfolio authorization quote witness does not match the supervisor recommendation")


def _verify_final_risk(risk, model, ending, position_limit):
    if risk is None:
        return
    try:
        expected = evaluate_research_risk(
            model, mark=ending.vault.mark_price, position=ending.vault.position_base,
            position_limit=position_limit, valuation_time=ending.timestamp,
            existing=ending.orders, net_pnl=ending.vault.net_pnl_quote,
        )
    except ResearchRiskError:
        expected = None
    status = "MODELED" if expected is not None else "RISK_EXPOSURE_INVALID"
    if risk.final_snapshot_status != status or risk.final_snapshot != expected:
        raise ValueError("portfolio final market risk snapshot does not reconcile")


def _verify_supervisor_table(evidence):
    table = evidence.supervisor_recommendations
    if evidence.authorization_witness_version is None:
        if table is not None:
            raise ValueError("legacy portfolio execution cannot carry a supervisor table")
        return ()
    if table is None or len({row.model_dump_json() for row in table}) != len(table):
        raise ValueError("portfolio supervisor recommendation table does not reconcile")
    seen = set()
    for frame in evidence.frames:
        for leg in frame.legs:
            for index in leg.authorization_witness.agent_material.recommendation_indices:
                if index not in seen and (index != len(seen) or index >= len(table)):
                    raise ValueError("portfolio supervisor recommendation table is not canonical")
                seen.add(index)
    if len(seen) != len(table):
        raise ValueError("portfolio supervisor recommendation table has unused entries")
    return table


def verify_execution(evidence, preview, execution_assumptions=None, *, transform=None):
    config = preview.config
    validate_execution_workload(config)
    frame_times = config.clock.frame_times()
    if (tuple(frame.timestamp for frame in evidence.frames) != frame_times
            or tuple(frame.sequence for frame in evidence.frames) != tuple(range(1, len(frame_times) + 1))
            or len(evidence.legs) != len(config.legs)
            or any((leg.authorization_witness is None) != (evidence.authorization_witness_version is None)
                   for frame in evidence.frames for leg in frame.legs)
            or any(tuple(leg.market_key for leg in frame.legs) != tuple(leg.identity.stable_key for leg in config.legs)
                   for frame in evidence.frames)):
        raise ValueError("portfolio result does not contain the complete canonical clock and cohort")

    supervisor_recommendations = _verify_supervisor_table(evidence)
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
            unavailable = frozenset()
            if transform is not None:
                inputs, unavailable = transform(spec, inputs)
            execution = execution_assumptions or PaperExecutionAssumptions.model_validate(leg.simulation.execution_assumptions)
            availability = {"unavailable_sequences": unavailable} if unavailable else {}
            simulation_config = _verify_simulation(leg, captured, inputs, assessment.profile, assessment.risk_model,
                                                   execution, **availability)
            risk = leg.research_risk
            if ((risk is None) != (assessment.risk_model is None) or (risk is not None and (
                    risk.model_fingerprint != captured.risk_model_fingerprint
                    or tuple((row.sequence, row.state, row.authorized_quotes) for row in risk.frames)
                    != tuple((seq, row.local_risk_state, len(row.authorized_quotes)) for seq, row in enumerate(frames, 1))
            ))):
                raise ValueError("portfolio market risk evidence does not match the simulation")
            replays.append(_replay_leg(SimpleNamespace(simulation=leg.simulation, frames=frames, research_risk=risk),
                                       inputs.dataset.frames, inputs, assessment.risk_model, simulation_config, execution,
                                       supervisor_recommendations, **availability))
            assessments.append(assessment)
            scenarios.append(inputs)

        for frame, replayed in zip(evidence.frames, zip(*replays, strict=True), strict=True):
            capital = [observed_capital(spec, allocation, pair[0]) for spec, allocation, pair in zip(
                config.legs, config.allocations, replayed, strict=True,
            )]
            for index, (opening, ending) in enumerate(replayed):
                detail = frame.legs[index]
                _verify_selection(preview, index, opening, detail, capital, assessments[index], scenarios[index])
                if frame.sequence == len(frame_times):
                    _verify_final_risk(
                        evidence.legs[index].research_risk, assessments[index].risk_model, ending,
                        scenarios[index].strategy.hard_inventory_limit_base,
                    )
                capital[index] = observed_capital(config.legs[index], config.allocations[index], ending)
                if capital[index] != detail.ending:
                    raise ValueError("portfolio end-of-frame leg capital does not reconcile")
            if partition_capital(preview, capital) != frame.partitions:
                raise ValueError("portfolio end-of-frame partition capital does not reconcile")

    expected = financial_summary(preview, evidence.legs, evidence.frames[-1])
    if any(getattr(evidence, key) != value for key, value in expected.items()):
        raise ValueError("portfolio aggregate accounting does not reconcile")
    return tuple(scenarios)
