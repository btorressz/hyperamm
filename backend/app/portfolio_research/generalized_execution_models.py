"""Versioned financial and decision evidence for coordinated PAPER portfolios."""
from typing import Annotated, Literal

from pydantic import Field, StrictInt, StrictStr, model_serializer

from app.amm.models import AmmModel
from app.execution.research import PaperExecutionAssumptions
from app.market_data.live_models import Evidence
from app.market_data.market_universe_contracts import MarketInstrumentIdentity, UtcDatetime
from app.risk.authorization import FinalQuoteAuthorization
from app.risk.firewall import RiskState
from app.risk.market_risk_contracts import RiskFinancialUnit, RiskFingerprint
from app.risk.market_risk_engine import PaperRiskResult
from app.simulation.generalized_market_profiles import MAX_FRAMES, PaperFingerprintBinding
from app.simulation.models import SimulationResult

from .capital import CapitalId, PortfolioPartitionAllocation
from .generalized import GeneralizedPortfolioDraft, MAX_GENERALIZED_LEGS
from .generalized_agent_authority import PortfolioAgentAuthority, PortfolioAgentRecommendation
from .generalized_preview import GeneralizedPortfolioPreview, PortfolioPreviewRejected
from .valuation import PortfolioNotionalExposure, PortfolioValueAggregation, ReportDecimal

MAX_ACTIVE_ORDERS_PER_LEG = 100
MAX_RETAINED_ORDERS_PER_LEG = 1000
MAX_RETAINED_FILLS_PER_LEG = 1000
MAX_LEDGER_ENTRIES_PER_LEG = 500
COORDINATION_POLICY_VERSION = "phase212-canonical-priority-v1"
AUTHORIZATION_WITNESS_VERSION = "phase212-authorization-witness-v1"

LegStatus = Literal["COMPLETED", "COMPLETED_WITH_RESTRICTIONS", "NO_EXECUTABLE_QUOTES"]
ConstraintReason = Literal[
    "DEPLETED_EQUITY", "ALLOCATION_HEADROOM", "RESERVATION_CAPACITY", "CAPITAL_UTILIZATION",
    "LEG_GROSS_EXPOSURE", "PORTFOLIO_GROSS_EXPOSURE", "MARKET_CONCENTRATION", "DEX_CONCENTRATION",
    "VALUATION_UNAVAILABLE", "MARGIN_OPENING_INFEASIBLE", "EXISTING_ORDER_UNCERTAINTY",
]
QuoteEconomics = tuple[
    Literal["ASK", "BID"], Annotated[int, Field(ge=0, lt=50)],
    Annotated[ReportDecimal, Field(gt=0)], Annotated[ReportDecimal, Field(gt=0)],
]
QuoteWitnessValue = Annotated[StrictStr, Field(max_length=128)] | Annotated[StrictInt, Field(ge=0, le=MAX_FRAMES)] | None
QuoteWitnessColumn = QuoteWitnessValue | Annotated[
    tuple[QuoteWitnessValue, ...], Field(min_length=2, max_length=MAX_ACTIVE_ORDERS_PER_LEG),
] | Annotated[StrictInt, Field(ge=-32, lt=0)]


def validate_execution_workload(config: GeneralizedPortfolioDraft) -> None:
    """Worst-case submissions per leg must fit the PAPER closed-order store."""
    for leg in config.legs:
        if 2 * leg.assumptions.controls.levels_per_side * config.clock.frame_count > MAX_RETAINED_ORDERS_PER_LEG:
            raise PortfolioPreviewRejected("WORKLOAD_TOO_LARGE", leg.identity)


class PortfolioLegCapital(Evidence):
    position_base: ReportDecimal
    mark_quote: ReportDecimal
    equity: ReportDecimal
    net_pnl: ReportDecimal
    spendable_capital: ReportDecimal
    used_capital: ReportDecimal
    reserved_quote_capital: ReportDecimal
    reserved_margin: ReportDecimal
    available_headroom: ReportDecimal
    encumbrance_deficit: ReportDecimal
    worst_case_gross_exposure: ReportDecimal
    equity_conversion_residual: ReportDecimal
    reservation_conversion_residual: ReportDecimal
    active_order_count: int = Field(ge=0, le=MAX_ACTIVE_ORDERS_PER_LEG)
    submitted_order_count: int = Field(ge=0, le=MAX_RETAINED_ORDERS_PER_LEG)
    fill_count: int = Field(ge=0, le=MAX_RETAINED_FILLS_PER_LEG)

    @property
    def encumbered(self):
        return self.used_capital + self.reserved_quote_capital + self.reserved_margin


class PortfolioPartitionRuntime(Evidence):
    partition_id: CapitalId
    unit: RiskFinancialUnit
    initial_capital: ReportDecimal
    allocated_capital: ReportDecimal
    unallocated_reserve: ReportDecimal
    equity: ReportDecimal
    net_pnl: ReportDecimal
    spendable_capital: ReportDecimal
    used_capital: ReportDecimal
    reserved_quote_capital: ReportDecimal
    reserved_margin: ReportDecimal
    reservation_capacity: ReportDecimal
    available_headroom: ReportDecimal
    encumbrance_deficit: ReportDecimal
    reservation_deficit: ReportDecimal


class PortfolioQuoteDecision(Evidence):
    quote: QuoteEconomics
    reason: ConstraintReason | None


class PortfolioAuthorizationWitness(Evidence):
    authorized_metadata: tuple[QuoteWitnessColumn, ...] = Field(max_length=32)
    risk_candidates: tuple[QuoteEconomics, ...] = Field(max_length=MAX_ACTIVE_ORDERS_PER_LEG)
    agent_material: PortfolioAgentAuthority


class PortfolioLegFrame(Evidence):
    market_key: str = Field(min_length=1, max_length=160)
    opening_order_ids: tuple[str, ...] = Field(max_length=MAX_ACTIVE_ORDERS_PER_LEG)
    decisions: tuple[PortfolioQuoteDecision, ...] = Field(max_length=MAX_ACTIVE_ORDERS_PER_LEG)
    authorized_quotes: tuple[QuoteEconomics, ...] = Field(max_length=MAX_ACTIVE_ORDERS_PER_LEG)
    local_risk_state: RiskState
    local_reason: str | None = Field(max_length=64)
    authorization_fingerprint: RiskFingerprint
    agent_fingerprint: RiskFingerprint
    quote_authorization: FinalQuoteAuthorization
    risk_position_base: ReportDecimal
    risk_equity_quote: ReportDecimal
    ending: PortfolioLegCapital
    authorization_witness: PortfolioAuthorizationWitness | None = None

    @model_serializer(mode="wrap")
    def preserve_legacy_serialization(self, serialize):
        payload = serialize(self)
        if self.authorization_witness is None:
            payload.pop("authorization_witness", None)
        return payload


class PortfolioFrameAccounting(Evidence):
    sequence: int = Field(ge=1, le=MAX_FRAMES)
    timestamp: UtcDatetime
    legs: tuple[PortfolioLegFrame, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    partitions: tuple[PortfolioPartitionRuntime, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)


class PortfolioLegExecution(Evidence):
    identity: MarketInstrumentIdentity
    amm_model: AmmModel
    allocation: PortfolioPartitionAllocation
    quote_unit: RiskFinancialUnit
    paper_binding: PaperFingerprintBinding
    status: LegStatus
    ending: PortfolioLegCapital
    simulation: SimulationResult
    research_risk: PaperRiskResult | None
    result_fingerprint: RiskFingerprint


class PortfolioExecutionEvidence(Evidence):
    coordination_policy_version: Literal["phase212-canonical-priority-v1"] = COORDINATION_POLICY_VERSION
    legs: tuple[PortfolioLegExecution, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    frames: tuple[PortfolioFrameAccounting, ...] = Field(min_length=2, max_length=MAX_FRAMES)
    partitions: tuple[PortfolioPartitionRuntime, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    equity: PortfolioValueAggregation
    pnl: PortfolioValueAggregation
    fees: PortfolioValueAggregation
    funding: PortfolioValueAggregation
    exposure: PortfolioNotionalExposure
    authorization_witness_version: Literal["phase212-authorization-witness-v1"] | None = None
    supervisor_recommendations: tuple[PortfolioAgentRecommendation, ...] | None = Field(
        default=None, min_length=5, max_length=MAX_FRAMES * MAX_GENERALIZED_LEGS * 5,
    )

    @model_serializer(mode="wrap")
    def preserve_legacy_serialization(self, serialize):
        payload = serialize(self)
        if self.authorization_witness_version is None:
            payload.pop("authorization_witness_version", None)
        if self.supervisor_recommendations is None:
            payload.pop("supervisor_recommendations", None)
        return payload

    def verify(self, preview: GeneralizedPortfolioPreview, execution_assumptions: PaperExecutionAssumptions | None = None):
        from .generalized_execution_verification import verify_execution

        verify_execution(self, preview, execution_assumptions)
