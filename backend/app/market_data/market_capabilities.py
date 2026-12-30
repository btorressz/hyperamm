"""Derived, read-only capability decisions for one retained perpetual instrument."""
from datetime import datetime
from typing import Literal

from app.accounting.config import bounded_exact_decimal
from app.risk.market_risk_engine import source_policy_rejection, supported_tier_denomination
from app.simulation.generalized_market_profiles import PaperAdmission
from app.simulation.market_profiles import price_quantum
from app.amm.models import AmmModel

from .live_models import Evidence
from .market_risk_metadata import MarketFinancialObservation, TokenIndex
from .market_universe_contracts import MarketInstrumentIdentity, UtcDatetime, evaluate_discovery
from .market_universe_scopes import DiscoveryGeneration, Fingerprint, GenerationId, ScopedMarketRecord, TradingState
from .scoped_paper_evidence import ScopedPaperEvidence

CAPABILITY_VERSION = "phase2023-v1"
FieldQuality = Literal["CURRENT", "STALE", "UNAVAILABLE", "UNSUPPORTED", "INVALID", "ERROR"]
Capability = Literal["DISCOVERED", "OBSERVED", "PAPER_ELIGIBLE", "OPERATIONAL_ELIGIBLE", "VENUE_ACCEPTED"]
CapabilityStatus = Literal["AVAILABLE", "UNAVAILABLE", "STALE", "RESTRICTED", "ELIGIBLE"]
CurveReadiness = Literal["SCENARIO_REQUIRED", "BLOCKED", "FEASIBLE"]
LIMITATIONS = ("PUBLIC_READ_ONLY", "PROVIDER_INDEX_IS_POSITIONAL", "NO_EXECUTION_AUTHORITY")


class CapabilityObservation(Evidence):
    identity: MarketInstrumentIdentity
    generation_id: GenerationId
    metadata_fingerprint: Fingerprint
    fingerprint: Fingerprint | None = None
    valid_until: UtcDatetime | None = None
    quality: FieldQuality = "UNAVAILABLE"
    book_quality: FieldQuality = "UNAVAILABLE"
    book_fingerprint: Fingerprint | None = None
    book_valid_until: UtcDatetime | None = None
    price: FieldQuality = "UNAVAILABLE"
    funding: FieldQuality = "UNAVAILABLE"


class CapabilityDecision(Evidence):
    status: CapabilityStatus
    reason: str
    evidence: tuple[str, ...]
    evaluated_at: UtcDatetime
    valid_until: UtcDatetime | None
    limitations: tuple[str, ...] = LIMITATIONS


class MarketReadiness(Evidence):
    metadata: Literal["QUALIFIED", "STALE", "UNAVAILABLE"]
    listing: Literal["LISTED", "DELISTED", "UNKNOWN"]
    trading_state: TradingState
    price: FieldQuality
    funding: FieldQuality
    precision: Literal["SUPPORTED", "UNSUPPORTED"]
    reference_units: Literal["PROVIDER_DENOMINATION_ONLY", "DOCUMENTED_CORE_UNITS"]
    collateral: Literal["RESOLVED", "UNRESOLVED", "UNAVAILABLE", "UNSUPPORTED"]
    collateral_token_index: TokenIndex | None
    margin: Literal["TIERS_QUALIFIED", "SOURCE_OBSERVED", "UNAVAILABLE", "UNSUPPORTED"]
    curves: dict[AmmModel, CurveReadiness]
    scenario: Literal["REQUIRED", "BLOCKED", "FEASIBLE"]
    paper_admission: Literal["NOT_EVALUATED", "ELIGIBLE", "REJECTED", "UNAVAILABLE"]
    operating_mode: str
    execution_authorization: Literal["RESTRICTED"] = "RESTRICTED"


class MarketCapability(Evidence):
    schema_version: Literal["phase2023-v1"] = CAPABILITY_VERSION
    identity: MarketInstrumentIdentity
    source_coin: str
    universe_index: int
    metadata_fingerprint: Fingerprint
    generation_id: GenerationId
    source_fingerprint: Fingerprint
    metadata_observed_at: UtcDatetime
    evaluated_at: UtcDatetime
    valid_until: UtcDatetime
    decisions: dict[Capability, CapabilityDecision]
    readiness: MarketReadiness
    financial_source: MarketFinancialObservation | None = None
    financial_valid_until: UtcDatetime | None = None
    limitations: tuple[str, ...] = LIMITATIONS


def evaluate_market_capability(
    record: ScopedMarketRecord, generation: DiscoveryGeneration, *, evaluated_at: datetime,
    max_age_seconds: int, observation: CapabilityObservation | None = None,
    financial: MarketFinancialObservation | None = None,
    # Only the existing assessment owner may supply admission and its current binding.
    admission: PaperAdmission | None = None, admission_catalog: tuple[str, datetime, Fingerprint] | None = None,
    scoped_evidence: ScopedPaperEvidence | None = None, legacy_catalog_required: bool = False,
    admitted_curve: AmmModel | None = None, operating_mode: str = "PAPER",
    native_configuration: bool = False,
) -> MarketCapability:
    metadata = record.metadata
    identity = metadata.identity
    if (generation.network != identity.network or generation.dex != identity.dex
            or generation.scope != "NAMESPACE_METADATA" or generation.source_fingerprint is None
            or generation.observed_at != metadata.observed_at or record.metadata_fingerprint != metadata.fingerprint()):
        raise ValueError("market capability scope binding mismatch")

    deadline = generation.expires_at
    current = generation.created_at <= evaluated_at < deadline
    discovery = evaluate_discovery(metadata, evaluated_at=evaluated_at, max_age_seconds=max_age_seconds)
    qualified = current and (discovery.discovery_eligible or discovery.reason == "NOT_LISTED")
    try:
        price_quantum(bounded_exact_decimal("1"), metadata.sz_decimals)
        precision = "SUPPORTED"
    except ValueError:
        precision = "UNSUPPORTED"
    payoff_supported = record.research_payoff == "LINEAR_HYPOTHETICAL"
    candidate = (qualified and discovery.discovery_eligible and precision == "SUPPORTED" and payoff_supported
                 and record.trading_state == "UNKNOWN")
    binding = (identity, generation.generation_id, record.metadata_fingerprint)
    if observation and (observation.identity, observation.generation_id, observation.metadata_fingerprint) != binding:
        raise ValueError("market capability observation binding mismatch")
    if scoped_evidence is not None and (scoped_evidence.generation != generation or scoped_evidence.record != record
                                       or scoped_evidence.max_age_seconds != max_age_seconds):
        raise ValueError("market capability scoped research binding mismatch")
    price = observation.price if observation else "UNAVAILABLE"
    funding = observation.funding if observation else "UNAVAILABLE"
    observed_quality = observation.quality if observation else "UNAVAILABLE"
    context_current = bool(current and observation and observed_quality == "CURRENT" and observation.fingerprint
                           and observation.valid_until and evaluated_at < observation.valid_until)
    book_current = bool(current and observation and observation.book_fingerprint and observation.book_valid_until
                        and evaluated_at < observation.book_valid_until)
    if not context_current:
        price = "STALE" if price == "CURRENT" else price
        funding = "STALE" if funding == "CURRENT" else funding
        if observed_quality == "CURRENT":
            observed_quality = "STALE"

    metadata_evidence = (record.metadata_fingerprint, generation.source_fingerprint)
    observation_evidence, observation_deadlines = metadata_evidence, [deadline]
    if context_current:
        observation_evidence += (observation.fingerprint,)
        observation_deadlines.append(observation.valid_until)
    if book_current:
        observation_evidence += (observation.book_fingerprint,)
        observation_deadlines.append(observation.book_valid_until)

    def decision(status, reason, evidence=metadata_evidence, until=deadline):
        return CapabilityDecision(status=status, reason=reason, evidence=evidence,
                                  evaluated_at=evaluated_at, valid_until=until)

    if financial and (
        not qualified or financial.identity != identity
        or (financial.metadata.source_coin, financial.metadata.universe_index, financial.metadata.sz_decimals,
            financial.metadata.listed) != (metadata.source_coin, metadata.universe_index, metadata.sz_decimals, metadata.listed)
        or (financial.collateral_token_index, financial.margin, financial.margin_status) != (
            record.financial.collateral_token_index, record.financial.margin, record.financial.margin_status)
        or financial.status_at(evaluated_at, max_age_seconds) == "STALE"
    ):
        financial = None

    admission_status = "NOT_EVALUATED"
    admission_deadline = deadline
    admission_evidence = metadata_evidence
    if candidate and admission and admission.identity == identity and admission.evaluated_at <= evaluated_at:
        if admission.status == "ELIGIBLE":
            if (admitted_curve and scoped_evidence is not None and admission.scoped_evidence == scoped_evidence
                    and admission.profile.metadata_fingerprint == record.metadata_fingerprint
                    and admission.binding.scoped_evidence_fingerprint == scoped_evidence.fingerprint()
                    and evaluated_at < min(admission.valid_until, scoped_evidence.valid_until)):
                admission_status = "ELIGIBLE"
                admission_deadline = min(admission.valid_until, scoped_evidence.valid_until)
                admission_evidence += (
                    admission.binding.scoped_evidence_fingerprint, admission.binding.profile_fingerprint,
                    admission.binding.configuration_fingerprint,
                )
            elif (admission_catalog and admitted_curve
                    and admission.profile.metadata_fingerprint == admission_catalog[2]
                    and admission.binding.catalog_fingerprint == admission_catalog[0]
                    and evaluated_at < min(admission.valid_until, admission_catalog[1], deadline)):
                admission_status = "ELIGIBLE"
                admission_deadline = min(admission.valid_until, admission_catalog[1], deadline)
                admission_evidence += (admission.binding.catalog_fingerprint, admission.binding.profile_fingerprint)
        else:
            admission_status = admission.status
    eligible = admission_status == "ELIGIBLE"
    if not current:
        paper = decision("STALE", "GENERATION_EXPIRED")
    elif not candidate:
        reason = record.trading_state if record.trading_state != "UNKNOWN" else (
            "PRECISION_UNSUPPORTED" if precision == "UNSUPPORTED" else
            "UNSUPPORTED_INSTRUMENT_PAYOFF" if not payoff_supported else discovery.reason
        )
        paper = decision("RESTRICTED", reason)
    elif eligible:
        paper = decision("ELIGIBLE", "AUTHORITATIVE_SCENARIO_ADMITTED", admission_evidence, admission_deadline)
    else:
        paper = decision("UNAVAILABLE", admission.reason if admission_status != "NOT_EVALUATED" else
                         "AUTHORITATIVE_CATALOG_REQUIRED" if legacy_catalog_required else "SCENARIO_REQUIRED")

    supported_observation = context_current or book_current
    qualities = {observed_quality, observation.book_quality if observation else "UNAVAILABLE"}
    observation_reason = (
        "CURRENT_PUBLIC_EVIDENCE" if supported_observation else "OBSERVATION_STALE" if "STALE" in qualities else
        "PROVIDER_ERROR" if "ERROR" in qualities else "OBSERVATION_INVALID" if "INVALID" in qualities else
        "NO_CURRENT_PUBLIC_EVIDENCE"
    )
    financial_until = min(deadline, financial.valid_until(max_age_seconds)) if financial else None
    margin = record.financial.margin_status
    if financial and source_policy_rejection(financial, financial.status_at(evaluated_at, max_age_seconds)) is None:
        margin = "TIERS_QUALIFIED" if supported_tier_denomination(financial) else "UNSUPPORTED"
    observed = decision(
        "AVAILABLE" if supported_observation else "STALE" if "STALE" in qualities else "UNAVAILABLE",
        observation_reason, observation_evidence, min(observation_deadlines) if supported_observation else None,
    )
    return MarketCapability(
        identity=identity, source_coin=metadata.source_coin, universe_index=metadata.universe_index,
        metadata_fingerprint=record.metadata_fingerprint, generation_id=generation.generation_id,
        source_fingerprint=generation.source_fingerprint, metadata_observed_at=metadata.observed_at,
        evaluated_at=evaluated_at, valid_until=deadline, financial_source=financial, financial_valid_until=financial_until,
        decisions={
            "DISCOVERED": decision("AVAILABLE" if qualified else "STALE" if not current else "UNAVAILABLE",
                                   "QUALIFIED_RECORD" if qualified else "GENERATION_EXPIRED" if not current else discovery.reason),
            "OBSERVED": observed,
            "PAPER_ELIGIBLE": paper,
            "OPERATIONAL_ELIGIBLE": decision("RESTRICTED",
                                             "NATIVE_CONFIGURATION_SEPARATE" if native_configuration else "RESEARCH_SCOPE_ONLY"),
            "VENUE_ACCEPTED": decision("RESTRICTED", "SIGNED_VENUE_EVIDENCE_REQUIRED"),
        },
        readiness=MarketReadiness(
            metadata="QUALIFIED" if qualified else "STALE" if not current else "UNAVAILABLE",
            listing="LISTED" if metadata.listed else "DELISTED" if metadata.listed is False else "UNKNOWN",
            trading_state=record.trading_state, precision=precision, price=price, funding=funding,
            reference_units="DOCUMENTED_CORE_UNITS" if financial and financial.documented_units else "PROVIDER_DENOMINATION_ONLY",
            collateral="RESOLVED" if financial and financial.collateral else record.financial.collateral_status,
            collateral_token_index=record.financial.collateral_token_index,
            margin=margin,
            curves={curve: "FEASIBLE" if eligible and curve == admitted_curve else
                    "BLOCKED" if not candidate or (admission_status == "REJECTED" and curve == admitted_curve)
                    else "SCENARIO_REQUIRED" for curve in AmmModel},
            scenario="FEASIBLE" if eligible else "REQUIRED" if candidate and admission_status != "REJECTED" else "BLOCKED",
            paper_admission=admission_status, operating_mode=operating_mode,
        ),
    )
