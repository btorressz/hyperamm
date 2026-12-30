"""Immutable, selected-market evidence for Generalized PAPER admission."""
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field, model_validator

from app.market_data.market_risk_metadata import MarketFinancialObservation
from app.market_data.market_universe_contracts import MarketUniverseMetadata, UtcDatetime, evaluate_discovery
from app.market_data.market_universe_scopes import (
    DiscoveryGeneration, Fingerprint, GenerationId, NamespaceInventoryRecord, ScopedEvidence, ScopedMarketRecord,
)
from app.simulation.models import stable_fingerprint

SCOPED_PAPER_VERSION = "phase204-v1"
ScopedPaperFailure = Literal[
    "IDENTITY_MISMATCH", "MARKET_DELISTED", "MARKET_HALTED", "MARKET_PAUSED", "PRECISION_UNSUPPORTED",
    "UNSUPPORTED_INSTRUMENT_PAYOFF",
]


class ScopedPaperSelection(ScopedEvidence):
    generation_id: GenerationId
    metadata_fingerprint: Fingerprint


class ScopedPaperEvidence(ScopedEvidence):
    """Research inputs from a retained scope, with no order or operational authority."""

    model_config = ConfigDict(revalidate_instances="always")

    schema_version: Literal["phase204-v1"] = SCOPED_PAPER_VERSION
    generation: DiscoveryGeneration
    inventory: NamespaceInventoryRecord | None
    record: ScopedMarketRecord
    financial: MarketFinancialObservation
    max_age_seconds: int = Field(ge=1, le=86400)
    valid_until: UtcDatetime

    @property
    def metadata(self) -> MarketUniverseMetadata:
        return self.record.metadata

    @property
    def metadata_fingerprint(self) -> str:
        return self.record.metadata_fingerprint

    @property
    def evaluated_at(self) -> datetime:
        collateral = self.financial.collateral
        return max(self.generation.created_at, collateral.observed_at) if collateral else self.generation.created_at

    @model_validator(mode="after")
    def validate_binding(self):
        scope, metadata, finance = self.generation, self.metadata, self.financial
        identity = metadata.identity
        if (scope.scope != "NAMESPACE_METADATA" or scope.network != identity.network or scope.dex != identity.dex
                or scope.lifecycle != "ACTIVE" or not scope.namespace_metadata_complete or not scope.records_complete
                or scope.source_fingerprint is None or scope.observed_at != metadata.observed_at
                or scope.observed_at is None or scope.observed_at > scope.created_at
                or metadata.fingerprint() != self.metadata_fingerprint or self.record.trading_state != "UNKNOWN"
                or self.record.research_payoff != "LINEAR_HYPOTHETICAL"):
            raise ValueError("inconsistent scoped market evidence")
        inventory_bound = self.inventory is not None
        if (inventory_bound != (scope.inventory_generation_id is not None)
                or inventory_bound != (scope.inventory_fingerprint is not None)
                or inventory_bound != (scope.inventory_observed_at is not None)
                or (not inventory_bound and (identity.dex or scope.inventory_complete))):
            raise ValueError("missing scope inventory evidence")
        if self.inventory is not None and (
            self.inventory.dex != identity.dex or self.inventory.instrument_type != identity.instrument_type
            or self.inventory.status != "AWAITING_QUALIFICATION"
            or (self.inventory.provider_index == 0) != (identity.dex == "")
            or scope.inventory_observed_at > metadata.observed_at
        ):
            raise ValueError("inconsistent scope inventory evidence")

        scoped_finance = self.record.financial
        if (finance.metadata != metadata or finance.metadata_fingerprint != self.metadata_fingerprint
                or finance.collateral_token_index != scoped_finance.collateral_token_index
                or finance.margin != scoped_finance.margin or finance.margin_status != scoped_finance.margin_status
                or (finance.collateral is not None and finance.collateral_status != "SOURCE_OBSERVED")
                or (scoped_finance.collateral_status == "UNSUPPORTED") != ("COLLATERAL_INVALID" in finance.issues)
                or (scoped_finance.collateral_status == "UNRESOLVED") != (finance.collateral_token_index is not None)):
            raise ValueError("inconsistent scoped financial evidence")
        if (self.valid_until != min(scope.expires_at, finance.valid_until(self.max_age_seconds))
                or self.evaluated_at >= self.valid_until
                or not evaluate_discovery(metadata, evaluated_at=self.evaluated_at,
                                          max_age_seconds=self.max_age_seconds).discovery_eligible):
            raise ValueError("invalid scoped research evidence lifetime")
        return self

    def fingerprint(self) -> str:
        return stable_fingerprint(self.model_dump(mode="json"))
