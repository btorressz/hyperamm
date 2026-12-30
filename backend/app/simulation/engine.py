from __future__ import annotations

from collections import deque
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.agents import AgentConfig,AgentSupervisor,AgentTelemetryStore,build_agent_evidence,transform_quotes
from app.amm.models import QuoteLevel
from app.execution.fills import CLOSED_ORDER_LIMIT
from app.execution.models import OrderRequest, StrategyOrder
from app.execution.order_manager import OrderManager
from app.execution.paper import PaperExecutionAdapter
from app.execution.research import MODEL_LIMITATIONS
from app.market_data.history import MarketPriceHistory
from app.risk.authorization import FinalQuoteAuthorization, authorize, fingerprint
from app.risk.firewall import RiskDecision, RiskFirewall, RiskFirewallConfig
from app.accounting import AccountingConfig,AccountingService
from app.accounting.models import VaultSnapshot
from app.accounting.pnl import to_pnl_drawdown
from app.risk.limits import validate_quotes
from app.risk.market_risk_engine import (
    PaperRiskFrame, ResearchMargin, ResearchRiskError, evaluate_research_risk, opening_feasible,
)
from app.risk.models import RiskStatus
from app.strategy.inventory import build_inventory_state
from app.strategy.models import ExecutionMode,StrategyConfig
from app.strategy.quote_engine import QuoteEngine

from app.agents.model_artifact import LogisticModelArtifact
from app.agents.models import AgentSupervisorDecision
from app.research.ml.shadow_evaluation import ShadowEvaluationAccumulator

from .config import SimulationConfig
from .metrics import MetricsAccumulator
from .models import (
    GeneralizedSimulationReferencePrices, SimulationDataset, SimulationFrame, SimulationResult,
    SimulationTracePoint, stable_fingerprint,
)
from .references import build_simulated_references
from .replay import bounded_frames
from . import version
from .market_profiles import normalize_quotes


def simulation_run_fingerprint(*, dataset_fingerprint, strategy, agents, risk, accounting_config,
                               simulation_config, profile, predictive_model=None,
                               execution_evidence_keys=None, research_risk_model=None,
                               unavailable_sequences=frozenset()):
    """Shared by the engine and historical receipt verification."""
    return stable_fingerprint({
        **({"research_market_profile": profile.evidence()} if profile is not None else {}),
        **({"execution_assumptions_fingerprint": simulation_config.execution.fingerprint,
            "execution_evidence_keys": execution_evidence_keys} if simulation_config.execution.modeled else {}),
        **({"research_risk_fingerprint": research_risk_model.fingerprint()} if research_risk_model is not None else {}),
        **({"hypothetical_unavailable_sequences": tuple(sorted(unavailable_sequences))} if unavailable_sequences else {}),
        "engine_version":version.SIMULATION_ENGINE_VERSION,
        "dataset_fingerprint":dataset_fingerprint,
        "strategy":strategy,
        "agents":agents,
        "observational_model_sha256":predictive_model.provenance.model_sha256 if predictive_model else None,
        "risk":risk,
        "accounting":accounting_config,
        "accounting_schema":"phase11-v1",
        "simulation":{
            "initial_equity_quote":simulation_config.initial_equity_quote,
            "max_frames":simulation_config.max_frames,
            "record_trace":simulation_config.record_trace,
            "trace_max_points":simulation_config.trace_max_points,
            "fill_model":simulation_config.fill_model,
        },
    })


LIMITATIONS=[
    "SIMULATED / OFFLINE / PAPER research only.",
    "PAPER fill model is deterministic crossing-only; queue priority is not simulated.",
    "PAPER fees and funding use configurable research assumptions, never venue facts.",
    "No exchange latency model.",
    "No hidden-liquidity model.",
    "No stochastic fill probability.",
    "Net PnL includes only configured simulated fees and deterministic funding intervals.",
    "Full-notional capital reservation is simulated, not exchange margin.",
]

LEDGER_RESULT_LIMIT = 500
COORDINATED_ACTIVE_ORDER_LIMIT = 100


class SimulationFrameEvidenceLimitError(ValueError):
    """A coordinated session cannot retain complete frame evidence."""


@dataclass(frozen=True, slots=True)
class SimulationFrameState:
    sequence: int
    timestamp: datetime
    vault: VaultSnapshot
    orders: tuple[StrategyOrder, ...]
    margin: ResearchMargin | None
    submitted_order_count: int
    fill_count: int


@dataclass(frozen=True, slots=True)
class SimulationFrameProposal:
    state: SimulationFrameState
    quotes: tuple[QuoteLevel, ...]
    local_risk_state: str
    local_margin_retired: bool
    price_tolerance_bps: Decimal
    size_tolerance: Decimal


@dataclass(frozen=True, slots=True)
class SimulationFrameCompletion:
    state: SimulationFrameState
    quotes: tuple[QuoteLevel, ...]
    authorization: FinalQuoteAuthorization
    risk_decision: RiskDecision
    risk_reason: str | None
    risk_candidates: tuple[QuoteLevel, ...]
    agent_decision: AgentSupervisorDecision

    @property
    def authorization_fingerprint(self) -> str:
        return self.authorization.authorization_fingerprint

    @property
    def local_risk_state(self) -> str:
        return self.authorization.risk_state.value

    @property
    def agent_fingerprint(self) -> str:
        return self.authorization.agent_fingerprint


def _restrict_quotes(
    local_quotes: list[QuoteLevel], selected: tuple[QuoteLevel, ...] | None,
) -> list[QuoteLevel]:
    """Rebuild the local ladder using only its original prices and smaller sizes."""
    if selected is None:
        raise ValueError("coordinated simulation requires an explicit ladder decision")
    local_by_slot = {(quote.side, quote.level_index): quote for quote in local_quotes}
    sizes = {}
    for quote in selected:
        slot = (quote.side, quote.level_index)
        original = local_by_slot.get(slot)
        if (original is None or slot in sizes or original.price != quote.price
                or not quote.size.is_finite() or not 0 < quote.size <= original.size):
            raise ValueError("portfolio coordination may only remove or reduce local quotes")
        sizes[slot] = quote.size
    return [quote.model_copy(update={"size": sizes[slot]}) for slot, quote in local_by_slot.items()
            if slot in sizes]


def _within_capital(vault: VaultSnapshot, utilization: Decimal) -> bool:
    return (vault.equity_quote is not None and vault.equity_quote > 0
            and vault.reserved_capital_quote is not None
            and vault.reserved_capital_quote <= vault.equity_quote * utilization)


class SimulationClock:
    def __init__(self,initial:datetime):
        self.current=initial
    def set(self,value:datetime):
        if value<self.current:raise ValueError("simulation clock cannot move backward")
        self.current=value
    def __call__(self)->datetime:
        return self.current


class SimulationEngine:
    def __init__(self):
        self.network_access=False

    async def run(
        self,
        *,
        dataset:SimulationDataset,
        strategy_config:StrategyConfig,
        agent_config:AgentConfig,
        risk_config:RiskFirewallConfig,
        simulation_config:SimulationConfig,
        scenario:str|None=None,
        predictive_model:LogisticModelArtifact|None=None,
        market_profile=None,
        execution_evidence_keys=None,
        generalized_profile=None,
        paper_risk_run=None,
        minimum_order_notional:Decimal|None=None,
    )->SimulationResult:
        async with aclosing(self.run_frames(
            dataset=dataset, strategy_config=strategy_config, agent_config=agent_config,
            risk_config=risk_config, simulation_config=simulation_config, scenario=scenario,
            predictive_model=predictive_model, market_profile=market_profile,
            execution_evidence_keys=execution_evidence_keys, generalized_profile=generalized_profile,
            paper_risk_run=paper_risk_run, minimum_order_notional=minimum_order_notional, coordinated=False,
        )) as session:
            result = await anext(session)
        if not isinstance(result, SimulationResult):
            raise RuntimeError("standalone simulation produced an unexpected frame yield")
        return result

    async def run_frames(
        self,
        *,
        dataset:SimulationDataset,
        strategy_config:StrategyConfig,
        agent_config:AgentConfig,
        risk_config:RiskFirewallConfig,
        simulation_config:SimulationConfig,
        scenario:str|None=None,
        predictive_model:LogisticModelArtifact|None=None,
        market_profile=None,
        execution_evidence_keys=None,
        generalized_profile=None,
        paper_risk_run=None,
        minimum_order_notional:Decimal|None=None,
        coordinated: bool = True,
        clock: SimulationClock | None = None,
        unavailable_sequences: frozenset[int] = frozenset(),
    ) -> AsyncGenerator[SimulationFrameProposal | SimulationFrameCompletion | SimulationResult,
                        tuple[QuoteLevel, ...] | None]:
        """Suspend each coordinated frame before authorization and after matching.

        The cohort advances all sessions to their proposals, then sends an
        explicit restrictive ladder to each session before advancing the clock.
        Standalone runs use the same lifecycle and yield only their final result.
        """
        simulation_config=SimulationConfig.model_validate_json(simulation_config.model_dump_json())
        frames=bounded_frames(dataset,simulation_config.max_frames)
        strategy=strategy_config.model_copy(deep=True)
        agents=agent_config.model_copy(deep=True)
        risk=risk_config.model_copy(deep=True)
        if strategy.execution_mode!=ExecutionMode.PAPER:
            raise ValueError("simulation requires PAPER execution_mode")
        if strategy.market!=dataset.market:
            raise ValueError("strategy market must match simulation dataset")
        if market_profile is not None and (market_profile.market != dataset.market
                or not market_profile.research_supported or strategy.size_precision != market_profile.sz_decimals):
            raise ValueError("research profile must match dataset and strategy precision")

        generalized_paper = generalized_profile is not None
        if coordinated and not generalized_paper:
            raise ValueError("coordinated simulation requires generalized PAPER")
        if unavailable_sequences and (not coordinated or not simulation_config.execution.modeled or not risk.enabled
                or not unavailable_sequences <= {frame.sequence for frame in frames}):
            raise ValueError("hypothetical downtime requires coordinated modeled matching and local risk")
        if coordinated and len(frames) * strategy.levels_per_side * 2 > CLOSED_ORDER_LIMIT:
            raise SimulationFrameEvidenceLimitError("coordinated simulation exceeds the retained order limit")
        if minimum_order_notional is not None and (not generalized_paper
                or not minimum_order_notional.is_finite() or minimum_order_notional <= 0):
            raise ValueError("minimum order notional requires a generalized PAPER profile")
        quote_bounds = ({} if minimum_order_notional is None else {
            "minimum_order_notional": minimum_order_notional, "side_liquidity": strategy.total_liquidity,
        })
        if any(isinstance(frame.reference_prices, GeneralizedSimulationReferencePrices) != generalized_paper
               for frame in frames):
            raise ValueError("scenario reference provenance must match the simulation profile")
        if generalized_paper and (market_profile is not None
                or generalized_profile.market != dataset.market or not dataset.simulated
                or strategy.size_precision != generalized_profile.sz_decimals):
            raise ValueError("generalized profile must match synthetic dataset and strategy precision")
        research_risk_model = paper_risk_run.model if paper_risk_run is not None else None
        if research_risk_model is not None and (
            not generalized_paper or research_risk_model.declaration.financial_units.metadata != generalized_profile.metadata
        ):
            raise ValueError("research margin must match the generalized PAPER profile")
        profile = generalized_profile if generalized_profile is not None else market_profile

        if clock is None:
            clock = SimulationClock(frames[0].timestamp)
        elif clock() != frames[0].timestamp:
            raise ValueError("shared simulation clock does not match the dataset start")
        accounting_payload=simulation_config.accounting.model_dump()
        accounting_payload["paper_initial_equity_quote"]=simulation_config.initial_equity_quote
        accounting=AccountingService(strategy.market,config=AccountingConfig.model_validate(accounting_payload),clock=clock)
        paper=PaperExecutionAdapter(clock=clock, assumptions=simulation_config.execution)
        history=MarketPriceHistory(max_samples=max(1000,strategy.volatility_window_samples,agents.regime_momentum_window_samples))
        telemetry=AgentTelemetryStore()
        supervisor=AgentSupervisor(agents)
        if predictive_model is not None:
            supervisor.predictive_adverse_selection.install_artifact(predictive_model)
            telemetry.register_horizons((float(predictive_model.provenance.markout_horizon_seconds),))
        shadow_evaluation=ShadowEvaluationAccumulator()
        active_prediction=None
        firewall=RiskFirewall(risk,generalized_paper=generalized_paper)
        quote_engine=QuoteEngine()
        risk_status=(RiskStatus(max_order_size=strategy.total_liquidity)
                     if generalized_profile is not None else RiskStatus())
        metrics=MetricsAccumulator(simulation_config.initial_equity_quote)
        trace=deque(maxlen=simulation_config.trace_max_points or None) if simulation_config.record_trace and simulation_config.trace_max_points>0 else None
        fill_refs=None

        def on_fill(fill):
            telemetry.observe_fill_from_references(fill,fill_refs)
            shadow_evaluation.observe_fill(fill,telemetry.fill_identity(fill))
            accounting.ingest_fill(fill)
            accounting.observe_execution_fills(paper.fills.all(), retired_count=paper.fills.retired_count,
                                               duplicate_fills=paper.fills.duplicate_pending(accounting))
            paper.fills.acknowledge(fill, accounting, agent_consumed=True)
        paper.on_fill=on_fill
        def observe_orders(observed):
            telemetry.observe_orders(observed)
            shadow_evaluation.observe_orders(observed,active_prediction)
        paper.orders.observer=observe_orders

        current_authorization=None
        current_agent=None
        current_risk=None
        current_refs=None
        current_quotes=[]
        expected={}
        restriction = None

        async def simulation_authority():
            accounting.observe_execution_fills(paper.fills.all(), retired_count=paper.fills.retired_count,
                                               duplicate_fills=paper.fills.duplicate_pending(accounting))
            if paper.fills.version != expected["fills"]:
                # A fill during reconciliation retires the remaining quotes.
                # The next existing frame regenerates risk and authorization;
                # do not relabel stale quotes with the updated inventory.
                return False
            if current_authorization is None or not current_authorization.authorized:
                raise PermissionError("simulation FinalQuoteAuthorization is not authorized")
            if current_agent is None or current_risk is None or current_refs is None:
                raise RuntimeError("simulation authority state is incomplete")
            checks={
                "market":history.version,
                "inventory":accounting.position.version,
                "perp":expected["perp"],
                "reference":current_refs.version,
                "agent":current_agent.version,
                "risk":current_risk.version,
                "accounting":accounting.version,
            }
            for name,value in checks.items():
                if value!=expected[name]:
                    raise RuntimeError(f"simulation {name} authority changed before transmission")
            if current_agent.fingerprint!=expected["agent_fingerprint"]:
                raise RuntimeError("simulation agent fingerprint changed before transmission")
            if current_authorization.agent_fingerprint!=expected["agent_fingerprint"]:
                raise RuntimeError("simulation authorization agent fingerprint mismatch")
            accounting.require_fresh()
            if (accounting.fingerprint!=expected["accounting_fingerprint"]
                    or current_authorization.accounting_fingerprint!=accounting.fingerprint
                    or current_authorization.accounting_version!=accounting.version):
                raise RuntimeError("simulation accounting authority changed before transmission")
            if fingerprint(current_quotes)!=current_authorization.quote_fingerprint:
                raise RuntimeError("simulation authorized quote fingerprint mismatch")

        async def coordinated_authority(request: OrderRequest):
            nonlocal restriction
            if await simulation_authority() is False:
                restriction = "AUTHORIZATION_RETIRED_AFTER_FILL"
                return False
            key = (request.side, request.level_index, request.price, request.size)
            quote = next((q for q in current_quotes if (q.side, q.level_index, q.price, q.size) == key), None)
            if quote is None:
                raise PermissionError("simulated order is outside the coordinated authorization")
            # OrderManager verifies cancellation before replacing. Recheck
            # actual encumbrances immediately before accepting this request.
            remaining = await paper.get_open_orders()
            vault = accounting.reservation_snapshot((quote,), remaining)
            if not _within_capital(vault, accounting.config.max_capital_utilization):
                restriction = "LOCAL_CAPITAL_INSUFFICIENT"
                return False
            return True

        def frame_state(
            frame: SimulationFrame, open_orders: list[StrategyOrder], vault: VaultSnapshot,
        ) -> SimulationFrameState:
            if len(open_orders) > COORDINATED_ACTIVE_ORDER_LIMIT:
                raise SimulationFrameEvidenceLimitError("coordinated simulation exceeds the active order evidence limit")
            if accounting.ledger.version > LEDGER_RESULT_LIMIT or paper.fills.retired_count:
                raise SimulationFrameEvidenceLimitError("coordinated simulation exceeds the retained accounting evidence limit")
            margin = None
            if research_risk_model is not None:
                try:
                    margin = evaluate_research_risk(
                        research_risk_model, mark=vault.mark_price, position=vault.position_base,
                        position_limit=strategy.hard_inventory_limit_base, valuation_time=frame.timestamp,
                        existing=open_orders, net_pnl=vault.net_pnl_quote, include_stresses=False,
                    ).margin
                except ResearchRiskError:
                    pass
            return SimulationFrameState(
                sequence=frame.sequence, timestamp=frame.timestamp, vault=vault, margin=margin,
                orders=tuple(order.model_copy(deep=True) for order in open_orders),
                submitted_order_count=len(paper.orders), fill_count=paper.fills.version,
            )

        def margin_exhausted(quotes, inputs):
            try:
                adjusted = evaluate_research_risk(
                    research_risk_model, **inputs, quotes=quotes, include_stresses=False)
                return not opening_feasible(adjusted.margin)
            except ResearchRiskError:
                return True

        orders=OrderManager(paper,authority=coordinated_authority if coordinated else simulation_authority)
        strategy_fingerprint=stable_fingerprint(strategy)
        run_fingerprint=simulation_run_fingerprint(
            dataset_fingerprint=dataset.fingerprint, strategy=strategy, agents=agents, risk=risk,
            accounting_config=accounting.config, simulation_config=simulation_config, profile=profile,
            predictive_model=predictive_model, execution_evidence_keys=execution_evidence_keys,
            research_risk_model=research_risk_model, unavailable_sequences=unavailable_sequences)

        for frame in frames:
            clock.set(frame.timestamp)
            available = frame.sequence not in unavailable_sequences
            refs=build_simulated_references(
                frame,agreement_bps=risk.source_agreement_bps,outlier_bps=risk.source_outlier_bps,
                version=frame.sequence,
            )
            # Bind this frame before resting-order or immediate submit fills can occur.
            fill_refs=refs
            if available and simulation_config.execution.modeled and execution_evidence_keys is not None:
                key, received_at = execution_evidence_keys[frame.sequence]
                paper.update_market(frame.market, evidence_key=key, evidence_at=received_at)
            elif available:
                paper.update_market(frame.market)
            inventory=build_inventory_state(
                market=strategy.market,position=accounting.position.position_base,
                target=strategy.target_inventory_base,soft_limit=strategy.soft_inventory_limit_base,
                source="PAPER",updated_at=paper.last_fill_at or frame.timestamp,stale=False,
                version=accounting.position.version,
            )
            history.add_snapshot(frame.market)
            fair,pool,proposed,inventory_decision,market_decision,perp_decision=quote_engine.generate_perp_market_adaptive(
                strategy,frame.market,inventory,history,frame.perp_context
            )
            telemetry.observe_orders(await paper.get_open_orders())
            agent_evidence=build_agent_evidence(
                market_decision=market_decision,inventory=inventory,perp_context=frame.perp_context,
                refs=refs,history=history,momentum_window=agents.regime_momentum_window_samples,
                market_snapshot=frame.market,config=agents,telemetry=telemetry,observed_at=frame.timestamp,upstream_quotes=proposed,
            )
            agent_decision=supervisor.evaluate(
                evidence=agent_evidence,telemetry=telemetry,history=history,execution_mode="PAPER"
            )
            active_prediction=agent_decision.predictive_adverse_selection
            agent_quotes=transform_quotes(
                proposed,agent_decision,center=inventory_decision.reservation_price,
                tick_size=strategy.tick_size,size_precision=strategy.size_precision,
            )
            if generalized_profile is not None:
                agent_quotes = generalized_profile.normalize_quotes(
                    agent_quotes, inventory_decision.reservation_price, **quote_bounds)
            elif market_profile is not None:
                agent_quotes = normalize_quotes(agent_quotes, market_profile)

            accounting.observe_funding(frame.perp_context)
            accounting.mark(frame.perp_context.mark_price,observed_at=frame.timestamp)
            existing=await paper.get_open_orders()
            if coordinated:
                accounting.reserve(existing=existing)
            vault=accounting.reservation_snapshot(agent_quotes,existing)
            pnl_for_risk=to_pnl_drawdown(vault)
            research_inputs = {}
            research_snapshot = None
            if research_risk_model is not None:
                research_inputs = dict(mark=frame.perp_context.mark_price, position=inventory.position_base,
                                       position_limit=strategy.hard_inventory_limit_base, valuation_time=frame.timestamp,
                                       existing=existing, net_pnl=vault.net_pnl_quote)
                try:
                    research_snapshot = evaluate_research_risk(research_risk_model, **research_inputs,
                                                               quotes=agent_quotes, include_stresses=False)
                    research_control = {"research_risk": research_snapshot}
                except ResearchRiskError:
                    research_control = {"research_risk_invalid": True}
            else:
                research_control = {}
            risk_decision=firewall.evaluate(
                refs=refs,quotes=agent_quotes,current_position=inventory.position_base,
                mark=frame.perp_context.mark_price,liquidation=None,pnl=pnl_for_risk,
                market_version=market_decision.version,inventory_version=inventory.version,
                perp_version=frame.perp_context.version,venue_uncertain=not available,existing_orders=existing,
                capital=vault,max_capital_utilization=accounting.config.max_capital_utilization,
                **research_control,
            )
            risk_decision=risk_decision.model_copy(update={"created_at":frame.timestamp})
            authorized=firewall.transform(
                agent_quotes,risk_decision,center=inventory_decision.reservation_price,
                tick_size=strategy.tick_size,size_precision=strategy.size_precision,
                base_order_size=strategy.base_order_size,
            )
            if generalized_profile is not None:
                authorized = generalized_profile.normalize_quotes(
                    authorized, inventory_decision.reservation_price, **quote_bounds)
            elif market_profile is not None:
                authorized = normalize_quotes(authorized, market_profile)
            margin_retired = False
            if research_risk_model is not None and authorized:
                # Recheck the executable ladder after the firewall and precision transforms.
                margin_retired = margin_exhausted(authorized, research_inputs)
                if margin_retired:
                    authorized = []
            restriction = None
            if coordinated:
                selected = yield SimulationFrameProposal(
                    state=frame_state(frame, existing, accounting.snapshot()),
                    quotes=tuple(quote.model_copy(deep=True) for quote in authorized),
                    local_risk_state=risk_decision.state.value, local_margin_retired=margin_retired,
                    price_tolerance_bps=strategy.replace_tolerance_bps, size_tolerance=strategy.size_tolerance,
                )
                restricted = _restrict_quotes(authorized, selected)
                authorized = generalized_profile.normalize_quotes(
                    restricted, inventory_decision.reservation_price, **quote_bounds)
                if len(authorized) < len(restricted):
                    restriction = "PRECISION_OR_MINIMUM_NOTIONAL"
                if authorized and not _within_capital(
                        accounting.reservation_snapshot(authorized, existing), accounting.config.max_capital_utilization):
                    authorized = []
                    restriction = "LOCAL_CAPITAL_INSUFFICIENT"
                if authorized and research_risk_model is not None:
                    margin_retired = margin_exhausted(authorized, research_inputs)
                    if margin_retired:
                        authorized = []
                        restriction = "LOCAL_MARGIN_INFEASIBLE"
            if paper_risk_run is not None:
                paper_risk_run.frames.append(PaperRiskFrame(
                    sequence=frame.sequence, state=risk_decision.state.value, candidate_quotes=len(agent_quotes),
                    authorized_quotes=len(authorized), margin_retired_quotes=margin_retired,
                    projected_headroom=research_snapshot.margin.projected_headroom if research_snapshot else None,
                    decision_reasons=tuple(reason[:180] for reason in risk_decision.reasons[:16]),
                ))
            validate_quotes(authorized,frame.market,risk_status)
            accounting.reserve(authorized,existing)
            vault=accounting.snapshot()
            authorization=authorize(authorized,refs,risk_decision,agent_decision,vault,generalized_paper=generalized_paper)

            current_authorization=authorization
            current_agent=agent_decision
            current_risk=risk_decision
            current_refs=refs
            current_quotes=authorized
            expected={
                "fills":paper.fills.version,
                "market":history.version,"inventory":inventory.version,"perp":frame.perp_context.version,
                "reference":refs.version,"agent":agent_decision.version,"risk":risk_decision.version,
                "agent_fingerprint":agent_decision.fingerprint,
                "accounting":accounting.version,"accounting_fingerprint":accounting.fingerprint,
            }
            # The synthetic mark and funding clock continue. A closed namespace
            # cannot submit, match, request cancellation or confirm an earlier one.
            actions = await orders.reconcile(
                strategy.market, authorized, strategy.replace_tolerance_bps, strategy.size_tolerance,
            ) if available else []
            telemetry.observe_reconcile(actions,await paper.get_open_orders())
            shadow_evaluation.mature(telemetry,history)

            # Immediate crossing fills, if any, belong to this frame and deterministic clock.
            inventory_after=build_inventory_state(
                market=strategy.market,position=accounting.position.position_base,
                target=strategy.target_inventory_base,soft_limit=strategy.soft_inventory_limit_base,
                source="PAPER",updated_at=paper.last_fill_at or frame.timestamp,stale=False,
                version=accounting.position.version,
            )
            accounting.mark(frame.perp_context.mark_price,observed_at=frame.timestamp)
            existing_after = await paper.get_open_orders()
            accounting.reserve(() if coordinated else authorized, existing_after)
            vault_after=accounting.snapshot()
            session_after=vault_after.net_pnl_quote
            equity_after=vault_after.equity_quote
            drawdown_after=vault_after.drawdown_pct
            if paper_risk_run is not None and frame is frames[-1]:
                try:
                    paper_risk_run.final = evaluate_research_risk(
                        research_risk_model, mark=frame.perp_context.mark_price, position=inventory_after.position_base,
                        position_limit=strategy.hard_inventory_limit_base, valuation_time=frame.timestamp,
                        existing=await paper.get_open_orders(), net_pnl=vault_after.net_pnl_quote,
                    )
                except ResearchRiskError:
                    paper_risk_run.final = None
            metrics.record(
                authorized_quotes=authorized,inventory=inventory_after,risk_decision=risk_decision,
                agent_decision=agent_decision,equity=equity_after,drawdown_pct=drawdown_after,actions=actions,
            )
            if trace is not None:
                trace.append(SimulationTracePoint(
                    sequence=frame.sequence,timestamp=frame.timestamp,mid=frame.market.mid_price,
                    mark=frame.perp_context.mark_price,oracle=frame.perp_context.oracle_price,
                    inventory_base=inventory_after.position_base,session_pnl=session_after,equity=equity_after,
                    drawdown_pct=drawdown_after,reference_confidence=refs.consensus.confidence_state,
                    agent_regime=agent_decision.regime.state.value,
                    toxic_flow_state=agent_decision.toxic_flow.state.value,
                    execution_quality_state=agent_decision.execution_quality.state.value,
                    liquidity_quality_state=agent_decision.liquidity_quality.state.value,
                    perp_crowding_state=agent_decision.perp_crowding.state.value,
                    predictive_state=agent_decision.predictive_adverse_selection.state.value,
                    bid_adverse_probability=agent_decision.predictive_adverse_selection.metrics.bid_adverse_probability,
                    ask_adverse_probability=agent_decision.predictive_adverse_selection.metrics.ask_adverse_probability,
                    risk_state=risk_decision.state.value,desired_quote_count=len(proposed),
                    agent_quote_count=len(agent_quotes),authorized_quote_count=len(authorized),
                    open_order_count=len(await paper.get_open_orders()),fill_count=paper.fills.version,
                ))
            if coordinated:
                yield SimulationFrameCompletion(
                    state=frame_state(frame, existing_after, vault_after),
                    quotes=tuple(quote.model_copy(deep=True) for quote in authorized),
                    authorization=authorization.model_copy(update={"created_at": frame.timestamp}),
                    risk_decision=risk_decision,
                    risk_reason=restriction,
                    risk_candidates=tuple(agent_quotes),
                    agent_decision=agent_decision,
                )

        final_metrics=metrics.finalize(
            paper=paper,market=strategy.market,vault=accounting.snapshot(),telemetry=telemetry,history=history,
            agent_config=agents,frame_count=len(frames),
        )
        from app.research_comparison.assumptions import capture_assumptions
        yield SimulationResult(
            research_assumptions=capture_assumptions(dataset, frames, scenario, market_profile),
            **(profile.evidence() if profile is not None else {}),
            engine_version=version.SIMULATION_ENGINE_VERSION,
            run_fingerprint=run_fingerprint,scenario=scenario or dataset.source,
            dataset_fingerprint=dataset.fingerprint,strategy_fingerprint=strategy_fingerprint,
            metrics=final_metrics,trace=list(trace or []),simulated=True,limitations=list(MODEL_LIMITATIONS if simulation_config.execution.modeled else LIMITATIONS),
            **({"pending_cancellation_deadlines": paper.pending_cancellation_deadlines} if simulation_config.execution.modeled else {}),
            execution_assumptions=simulation_config.execution.model_dump(mode="json"),
            execution_assumptions_fingerprint=simulation_config.execution.fingerprint,
            orders=[o.model_dump(mode="json") for o in paper.all_orders()],
            fills=[f.model_dump(mode="json") for f in paper.fills.all()],
            vault=accounting.snapshot(),accounting_ledger=accounting.ledger.entries(LEDGER_RESULT_LIMIT),
            accounting_fingerprint=accounting.fingerprint,
            predictive_evaluation=shadow_evaluation.result() if predictive_model is not None else None,
        )
