"""Bounded material used by the existing simulated supervisor fingerprint."""
from typing import Annotated, Literal

from pydantic import Field

from app.agents.models import (
    AgentHealth, AgentSupervisorDecision, ExecutionQualityState, LiquidityQualityState, MarketRegime,
    PerpCrowdingState, RegimeDirection, ToxicFlowState, recommendation_signature, semantic_fingerprint,
)
from app.agents.supervisor import AUTHORITY_ROLES, authority_adjustments, authority_material
from app.market_data.live_models import Evidence

from .valuation import ReportDecimal

_ROLE_STATE = (MarketRegime, ToxicFlowState, ExecutionQualityState, LiquidityQualityState, PerpCrowdingState)


class PortfolioAgentRecommendation(Evidence):
    agent: str = Field(min_length=1, max_length=32)
    health: AgentHealth
    confidence: ReportDecimal = Field(ge=0, le=1)
    spread_multiplier: ReportDecimal = Field(ge=1)
    bid_size_multiplier: ReportDecimal = Field(gt=0, le=1)
    ask_size_multiplier: ReportDecimal = Field(gt=0, le=1)
    max_levels: int | None = Field(ge=1, le=100)
    reasons: tuple[Annotated[str, Field(max_length=400)], ...] = Field(max_length=16)
    simulated: Literal[True]
    state: str = Field(min_length=1, max_length=32)
    direction: RegimeDirection | None = None
    implementation_version: str = Field(min_length=1, max_length=32)

    def material(self):
        return self.model_dump(exclude={"direction"} if self.direction is None else set())


RecommendationIndex = Annotated[int, Field(ge=0, strict=True)]


class PortfolioAgentAuthority(Evidence):
    recommendation_indices: tuple[RecommendationIndex, ...] = Field(min_length=5, max_length=5)

    @classmethod
    def from_decision(cls, decision: AgentSupervisorDecision, table):
        indices = []
        for role in AUTHORITY_ROLES:
            data = recommendation_signature(getattr(decision, role))
            key = semantic_fingerprint(data)
            entry = table.get(key)
            if entry is None:
                entry = (len(table), PortfolioAgentRecommendation.model_validate(data))
                table[key] = entry
            indices.append(entry[0])
        return cls(recommendation_indices=tuple(indices))

    def resolve(self, table):
        recommendations = tuple(table[index] for index in self.recommendation_indices)
        for role, states, recommendation in zip(AUTHORITY_ROLES, _ROLE_STATE, recommendations, strict=True):
            if (recommendation.agent != role.upper() or recommendation.state not in states
                    or (recommendation.direction is not None) != (role == "regime")):
                raise ValueError("portfolio supervisor recommendation does not match its role")
        return recommendations

    @staticmethod
    def fingerprint(config, recommendations):
        adjustments = authority_adjustments(config, recommendations)
        material = authority_material(config.agents_enabled, (row.material() for row in recommendations), *adjustments)
        return semantic_fingerprint(material)
