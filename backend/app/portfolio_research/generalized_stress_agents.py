"""Informational projections of captured supervisory and adviser evidence."""
from collections import Counter
from typing import Literal

from pydantic import Field

from app.agents.advisory_contracts import (
    FundingBasisAdvisory, MarketEligibilityAdvisory, QuoteEconomicsAdvisory,
)
from app.agents.advisory_evidence import capture_context
from app.agents.funding_basis import FundingBasisAgent
from app.agents.market_eligibility import MarketEligibilityAgent
from app.agents.models import PredictiveAdverseSelectionState
from app.agents.quote_economics import QuoteEconomicsAgent
from app.agents.supervisor import AUTHORITY_ROLES
from app.market_data.live_models import Evidence
from app.market_data.market_universe_contracts import MarketInstrumentIdentity, UtcDatetime
from app.risk.firewall import RiskState
from app.risk.market_risk_contracts import RiskFingerprint

from .generalized import MAX_GENERALIZED_LEGS
from .generalized_execution_models import AUTHORIZATION_WITNESS_VERSION, PortfolioExecutionEvidence
from .generalized_preview import GeneralizedPortfolioPreview

AGENT_EVIDENCE_VERSION = "phase214-portfolio-agent-evidence-v1"


class PortfolioAdviserEvidence(Evidence):
    identity: MarketInstrumentIdentity
    source_generation: str
    source_observed_at: UtcDatetime
    evaluated_at: UtcDatetime
    valid_until: UtcDatetime
    market_eligibility: MarketEligibilityAdvisory
    funding_basis: FundingBasisAdvisory
    quote_economics: QuoteEconomicsAdvisory
    funding_basis_availability: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    quote_economics_availability: Literal["UNSUPPORTED"] = "UNSUPPORTED"
    reason_codes: tuple[str, ...] = (
        "DISCOVERY_ONLY", "NO_QUALIFIED_FUNDING_OBSERVATION", "NO_QUALIFIED_QUOTE_COHORT_OR_COST_ASSUMPTIONS",
    )


class PortfolioSupervisorRole(Evidence):
    role: str
    states: dict[str, int] = Field(max_length=8)
    unavailable_frames: int = Field(ge=0)


class PortfolioShadowEvidence(Evidence):
    status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    role: Literal["PREDICTIVE_ADVERSE_SELECTION"] = "PREDICTIVE_ADVERSE_SELECTION"
    mode: Literal["SHADOW"] = "SHADOW"
    affects_quotes: Literal[False] = False
    retained_points: int = Field(ge=0)
    sequence: int | None = None
    timestamp: UtcDatetime | None = None
    state: PredictiveAdverseSelectionState | None = None
    model_sha256: Literal[None] = None
    bid_adverse_probability: Literal[None] = None
    ask_adverse_probability: Literal[None] = None
    limitation: str


class PortfolioMarketSupervision(Evidence):
    identity: MarketInstrumentIdentity
    roles: tuple[PortfolioSupervisorRole, ...] = Field(min_length=5, max_length=5)
    latest_recommendation_sequence: int | None
    latest_recommendation_timestamp: UtcDatetime | None
    latest_authority_fingerprint: RiskFingerprint | None
    latest_recommendation_indices: tuple[int, ...] = Field(max_length=5)
    local_risk_states: dict[RiskState, int]
    local_reasons: dict[str, int]
    portfolio_restrictions: dict[str, int]
    final_authorized_quote_levels: int = Field(ge=0)
    modeled_order_submissions: int = Field(ge=0)
    modeled_fills: int = Field(ge=0)
    shadow: PortfolioShadowEvidence


class PortfolioAgentEvidence(Evidence):
    contract_version: Literal["phase214-portfolio-agent-evidence-v1"] = AGENT_EVIDENCE_VERSION
    baseline: tuple[PortfolioMarketSupervision, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    stressed: tuple[PortfolioMarketSupervision, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    markets_with_more_portfolio_restrictions: tuple[str, ...] = Field(max_length=MAX_GENERALIZED_LEGS)
    advisers: tuple[PortfolioAdviserEvidence, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    authority: Literal["NONE"] = "NONE"
    affects_quotes: Literal[False] = False
    limitations: tuple[str, ...] = (
        "The five-role witness binds retained recommendations. Underlying supervisor inputs are only partly replayed.",
        "Eligibility is qualified for discovery at capture. Scoped portfolio inputs lack standalone adviser quote and funding cohorts.",
        "SHADOW uses retained observations and supplies no quote authority or evidence of future performance.",
    )


def _advisers(captured, evaluated_at):
    source = captured.source
    max_age = source.max_age_seconds
    context = capture_context(
        source.metadata, evaluated_at=evaluated_at, valid_until=captured.valid_until,
        max_metadata_age_seconds=max_age,
    )
    return PortfolioAdviserEvidence(
        identity=captured.identity,
        source_generation=source.generation.generation_id,
        source_observed_at=source.metadata.observed_at,
        evaluated_at=evaluated_at,
        valid_until=captured.valid_until,
        market_eligibility=MarketEligibilityAgent(max_metadata_age_seconds=max_age).evaluate(
            context, "DISCOVERY", as_of=evaluated_at,
        ),
        funding_basis=FundingBasisAgent(max_metadata_age_seconds=max_age).evaluate(context, None, as_of=evaluated_at),
        quote_economics=QuoteEconomicsAgent(max_metadata_age_seconds=max_age).evaluate(context, None, as_of=evaluated_at),
    )


def _shadow(simulation, frames, market_key, trace_max_points):
    trace = simulation.trace
    expected = frames[-trace_max_points:] if trace_max_points else ()
    if (simulation.research_market != market_key or simulation.predictive_evaluation is not None
            or tuple((point.sequence, point.timestamp) for point in trace)
            != tuple((frame.sequence, frame.timestamp) for frame in expected)
            or any(point.bid_adverse_probability is not None or point.ask_adverse_probability is not None
                   or point.predictive_state not in {None, PredictiveAdverseSelectionState.DISABLED,
                                                     PredictiveAdverseSelectionState.UNAVAILABLE,
                                                     PredictiveAdverseSelectionState.ERROR} for point in trace)):
        raise ValueError("SHADOW evidence differs from the artifact-free coordinated market or frame")
    retained = tuple(point for point in trace if point.predictive_state is not None)
    if not retained:
        return PortfolioShadowEvidence(retained_points=0, limitation="No predictive trace points were retained.")
    point = retained[-1]
    return PortfolioShadowEvidence(
        retained_points=len(retained), sequence=point.sequence, timestamp=point.timestamp, state=point.predictive_state,
        limitation="No validated predictive model was supplied for coordinated PAPER execution.",
    )


def _supervision(execution, preview):
    table = execution.supervisor_recommendations or ()
    for index, leg in enumerate(execution.legs):
        rows = tuple(frame.legs[index] for frame in execution.frames)
        if any(row.market_key != leg.identity.stable_key for row in rows):
            raise ValueError("agent evidence instrument does not match the coordinated market")
        witnesses = tuple((frame, row) for frame, row in zip(execution.frames, rows, strict=True)
                          if row.authorization_witness is not None)
        if witnesses and (execution.authorization_witness_version != AUTHORIZATION_WITNESS_VERSION or not table):
            raise ValueError("agent evidence is missing its authority witness version or recommendation table")
        counts = {role: Counter() for role in AUTHORITY_ROLES}
        for _, row in witnesses:
            material = row.authorization_witness.agent_material
            for role, recommendation in zip(AUTHORITY_ROLES, material.resolve(table), strict=True):
                counts[role][recommendation.state] += 1
        latest_frame, latest = witnesses[-1] if witnesses else (None, None)
        yield PortfolioMarketSupervision(
            identity=leg.identity,
            roles=tuple(PortfolioSupervisorRole(role=role.upper(), states=dict(sorted(counts[role].items())),
                                                unavailable_frames=len(rows) - len(witnesses))
                        for role in AUTHORITY_ROLES),
            latest_recommendation_sequence=latest_frame.sequence if latest_frame else None,
            latest_recommendation_timestamp=latest_frame.timestamp if latest_frame else None,
            latest_authority_fingerprint=latest.agent_fingerprint if latest else None,
            latest_recommendation_indices=latest.authorization_witness.agent_material.recommendation_indices
            if latest else (),
            local_risk_states=dict(sorted(Counter(row.local_risk_state for row in rows).items())),
            local_reasons=dict(sorted(Counter(row.local_reason for row in rows if row.local_reason).items())),
            portfolio_restrictions=dict(sorted(Counter(decision.reason for row in rows for decision in row.decisions
                                                        if decision.reason is not None).items())),
            final_authorized_quote_levels=sum(len(row.authorized_quotes) for row in rows),
            modeled_order_submissions=leg.ending.submitted_order_count,
            modeled_fills=leg.ending.fill_count,
            shadow=_shadow(leg.simulation, execution.frames, leg.identity.stable_key,
                           preview.legs[index].proposal.trace_max_points),
        )


def summarize_portfolio_agents(
    preview: GeneralizedPortfolioPreview, baseline: PortfolioExecutionEvidence, stressed: PortfolioExecutionEvidence,
) -> PortfolioAgentEvidence:
    """Use serialized witnesses from already verified arms and the captured scope only."""
    keys = tuple(leg.identity for leg in preview.legs)
    if any(tuple(leg.identity for leg in arm.legs) != keys for arm in (baseline, stressed)):
        raise ValueError("agent evidence cohort does not match the captured preview")
    baseline_rows, stressed_rows = tuple(_supervision(baseline, preview)), tuple(_supervision(stressed, preview))
    return PortfolioAgentEvidence(
        baseline=baseline_rows, stressed=stressed_rows,
        markets_with_more_portfolio_restrictions=tuple(
            after.identity.stable_key for before, after in zip(baseline_rows, stressed_rows, strict=True)
            if sum(after.portfolio_restrictions.values()) > sum(before.portfolio_restrictions.values())
        ),
        advisers=tuple(_advisers(leg, preview.evaluated_at) for leg in preview.legs),
    )
