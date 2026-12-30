"""Prepare bounded portfolio configurations from retained public PAPER evidence."""
from collections.abc import Callable
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.accounting.models import canonical
from app.market_data.live_models import Evidence
from app.market_data.market_universe_contracts import MarketInstrumentIdentity, UtcDatetime, _strict_bool
from app.market_data.market_universe_discovery import DiscoveryFailure
from app.market_data.market_universe_scopes import Fingerprint
from app.market_data.scoped_paper_evidence import ScopedPaperEvidence
from app.risk.market_risk_engine import ResearchRiskError
from app.simulation import version
from app.simulation.generalized_market_profiles import (
    PaperAdmission, PaperFingerprintBinding, PaperProposal, prepare_assessment,
)
from app.simulation.models import stable_fingerprint

from .capital import (
    PartitionAccountingSnapshot, PartitionFinancialBinding, bind_partition_financial_sources, reconcile_partitions,
)
from .config import PortfolioResponseTooLarge
from .generalized import (
    GENERALIZED_PORTFOLIO_VERSION, MAX_GENERALIZED_EVIDENCE_BYTES, MAX_GENERALIZED_LEGS,
    MAX_GENERALIZED_RESPONSE_BYTES, GeneralizedPortfolioDraft,
)
from .valuation import PortfolioValueAggregation, aggregate_initial_capital


class PortfolioPreviewRejected(ValueError):
    def __init__(self, code: str, identity: MarketInstrumentIdentity | None = None):
        super().__init__(code)
        self.code = code
        self.market_key = identity.stable_key if identity is not None else None


_DISCOVERY_CODES = {
    "GENERATION_EXPIRED": "SCOPED_GENERATION_STALE",
    "METADATA_CHANGED": "METADATA_FINGERPRINT_MISMATCH",
    "MARKET_NOT_FOUND": "IDENTITY_MISMATCH",
}


class PortfolioLegEvidence(Evidence):
    model_config = ConfigDict(revalidate_instances="always")

    contract_version: Literal["phase21-portfolio-research-v1"] = GENERALIZED_PORTFOLIO_VERSION
    identity: MarketInstrumentIdentity
    source: ScopedPaperEvidence
    source_fingerprint: Fingerprint
    profile_fingerprint: Fingerprint
    risk_model_fingerprint: Fingerprint | None
    paper_binding: PaperFingerprintBinding
    simulation_engine_version: str = Field(min_length=1, max_length=64)
    proposal: PaperProposal
    valid_until: UtcDatetime
    provider_context_received_at: Literal[None] = None
    provider_event_at: Literal[None] = None

    @model_validator(mode="after")
    def check_source(self):
        if (self.identity != self.source.metadata.identity or self.proposal.identity != self.identity
                or self.source.fingerprint() != self.source_fingerprint
                or not self.source.evaluated_at < self.valid_until <= self.source.valid_until):
            raise ValueError("portfolio leg does not match captured scope")
        return self


class PortfolioEvidenceBinding(Evidence):
    contract_version: Literal["phase21-portfolio-research-v1"] = GENERALIZED_PORTFOLIO_VERSION
    configuration_fingerprint: Fingerprint
    leg_configuration_fingerprints: tuple[Fingerprint, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    leg_source_fingerprints: tuple[Fingerprint, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    partition_fingerprint: Fingerprint
    allocation_fingerprint: Fingerprint
    financial_units_fingerprint: Fingerprint
    valuation_fingerprint: Fingerprint
    scenario_clock_fingerprint: Fingerprint
    risk_fingerprint: Fingerprint
    preview_fingerprint: Fingerprint


def _check_evidence_budget(scopes):
    if sum(len(scope.model_dump_json().encode()) for scope in scopes) > MAX_GENERALIZED_EVIDENCE_BYTES:
        raise PortfolioPreviewRejected("EVIDENCE_TOO_LARGE")


def _leg_assessment(draft, leg, allocation, scope, evaluated_at):
    if (scope.metadata.identity != leg.identity or scope.generation.generation_id != leg.selection.generation_id
            or scope.metadata_fingerprint != leg.selection.metadata_fingerprint):
        raise PortfolioPreviewRejected("SCOPED_BINDING_MISMATCH", leg.identity)
    try:
        proposal = leg.paper_proposal(draft.clock, allocation, scope, evaluated_at)
    except ResearchRiskError as exc:
        raise PortfolioPreviewRejected(exc.reason, leg.identity) from None
    assessment = prepare_assessment(
        proposal, scope.metadata, network=draft.network, evaluated_at=evaluated_at,
        max_age_seconds=scope.max_age_seconds, scoped_evidence=scope,
        scenario_start_at=draft.clock.start_at, scenario_interval_seconds=draft.clock.interval_seconds,
    )
    if isinstance(assessment, PaperAdmission):
        raise PortfolioPreviewRejected(assessment.reason, leg.identity)
    return assessment


def _captured_configuration(draft, scopes, evaluated_at, *, preflight=False, compiled=None):
    if len(draft.legs) != len(scopes):
        raise ValueError("portfolio scope count must match the configuration")
    _check_evidence_budget(scopes)
    allocations = {item.instrument.stable_key: item for item in draft.allocations}
    accounting = reconcile_partitions(draft.partitions, draft.allocations, (leg.identity for leg in draft.legs))
    finances = {scope.metadata.identity.stable_key: scope.financial for scope in scopes}
    max_ages = {scope.metadata.identity.stable_key: scope.max_age_seconds for scope in scopes}
    try:
        financial = bind_partition_financial_sources(draft.partitions, draft.allocations, finances,
                                                     evaluated_at=evaluated_at, max_age_by_stable_key=max_ages)
    except ValueError:
        raise PortfolioPreviewRejected("CAPITAL_SOURCE_MISMATCH") from None
    initial_capital = aggregate_initial_capital(accounting, draft.reporting, valuation_at=draft.clock.start_at)
    legs = []
    for leg, scope in zip(draft.legs, scopes, strict=True):
        assessment = _leg_assessment(draft, leg, allocations[leg.identity.stable_key], scope, evaluated_at)
        if preflight:
            admission, prepared = assessment.finish()
            if admission.status != "ELIGIBLE":
                raise PortfolioPreviewRejected(admission.reason, leg.identity)
            paper_binding = admission.binding
            if compiled is not None:
                compiled.append((admission, prepared))
        else:
            paper_binding = assessment.configuration_binding()
        legs.append(PortfolioLegEvidence(
            identity=leg.identity, source=scope, source_fingerprint=scope.fingerprint(),
            proposal=assessment.proposal, profile_fingerprint=assessment.profile.profile_fingerprint,
            risk_model_fingerprint=assessment.risk_fingerprint, valid_until=assessment.valid_until,
            paper_binding=paper_binding, simulation_engine_version=version.SIMULATION_ENGINE_VERSION,
        ))
    return tuple(legs), accounting, financial, initial_capital


def _binding(config, legs, accounting, financial, initial_capital, evaluated_at, valid_until):
    def fingerprint(value):
        return stable_fingerprint(canonical(value))

    identities = {
        "configuration_fingerprint": config.fingerprint(),
        "leg_configuration_fingerprints": tuple(leg.fingerprint() for leg in config.legs),
        "leg_source_fingerprints": tuple(leg.source_fingerprint for leg in legs),
        "partition_fingerprint": fingerprint(config.partitions),
        "allocation_fingerprint": fingerprint(config.allocations),
        "financial_units_fingerprint": fingerprint({
            "partition_units": tuple(item.partition.unit for item in accounting),
            "quote_units": tuple(item.assumptions.quote_unit for item in config.legs),
            "reporting_unit": initial_capital.reporting_unit,
            "financial_sources": financial,
        }),
        "valuation_fingerprint": fingerprint(config.reporting),
        "scenario_clock_fingerprint": fingerprint(config.clock),
        "risk_fingerprint": fingerprint({
            "limits": config.risk_limits, "leg_models": tuple(leg.risk_model_fingerprint for leg in legs),
        }),
    }
    return PortfolioEvidenceBinding(**identities, preview_fingerprint=fingerprint({
        **identities, "contract_version": GENERALIZED_PORTFOLIO_VERSION, "legs": legs,
        "accounting": accounting, "initial_capital": initial_capital,
        "evaluated_at": evaluated_at, "valid_until": valid_until,
    }))


class GeneralizedPortfolioPreview(Evidence):
    """Immutable configuration evidence, inspectable after source retirement."""

    model_config = ConfigDict(revalidate_instances="always")

    contract_version: Literal["phase21-portfolio-research-v1"] = GENERALIZED_PORTFOLIO_VERSION
    config: GeneralizedPortfolioDraft
    legs: tuple[PortfolioLegEvidence, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    accounting: tuple[PartitionAccountingSnapshot, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    financial_bindings: tuple[PartitionFinancialBinding, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    initial_capital: PortfolioValueAggregation
    binding: PortfolioEvidenceBinding
    evaluated_at: UtcDatetime
    valid_until: UtcDatetime
    scope: Literal["HYPOTHETICAL_PORTFOLIO_CONFIGURATION_ONLY"] = "HYPOTHETICAL_PORTFOLIO_CONFIGURATION_ONLY"
    source_authenticated: Literal[False] = False
    exchange_atomic_synchronization: Literal[False] = False
    execution_eligible: Literal[False] = False
    read_only: Literal[True] = True
    authority: Literal["NONE"] = "NONE"

    _flags = field_validator(
        "source_authenticated", "exchange_atomic_synchronization", "execution_eligible", "read_only", mode="before",
    )(_strict_bool)

    @model_validator(mode="after")
    def verify_capture(self):
        expected = _captured_configuration(self.config, tuple(leg.source for leg in self.legs), self.evaluated_at)
        if expected != (self.legs, self.accounting, self.financial_bindings, self.initial_capital):
            raise ValueError("portfolio preview sources or accounting do not match the configuration")
        if (not self.evaluated_at < self.valid_until == min(leg.valid_until for leg in self.legs)
                or self.binding != _binding(self.config, *expected, self.evaluated_at, self.valid_until)):
            raise ValueError("portfolio preview fingerprint or expiry mismatch")
        return self

    def verify_config(self, config: GeneralizedPortfolioDraft) -> None:
        """Check whether captured evidence binds a proposed configuration offline."""
        if type(self).model_validate(self).binding.configuration_fingerprint != config.fingerprint():
            raise ValueError("portfolio preview does not bind the supplied configuration")

    def bounded_json(self) -> bytes:
        body = self.model_dump_json().encode()
        if len(body) > MAX_GENERALIZED_RESPONSE_BYTES:
            raise PortfolioResponseTooLarge("generalized portfolio preview exceeds transport budget")
        return body


async def _resolve(discovery, leg, *, resolve_collateral, allow_acquisition=True):
    try:
        return await discovery.scoped_paper_evidence(
            leg.identity, leg.selection, resolve_collateral=resolve_collateral,
            allow_collateral_acquisition=allow_acquisition,
        )
    except DiscoveryFailure as exc:
        raise PortfolioPreviewRejected(_DISCOVERY_CODES.get(exc.code, exc.code), leg.identity) from None


def _check_current(scopes, guards, now):
    for scope, guard in zip(scopes, guards, strict=True):
        if not scope.evaluated_at <= now < scope.valid_until or not guard():
            raise PortfolioPreviewRejected("SCOPED_GENERATION_STALE", scope.metadata.identity)


async def _selected_sources(draft, discovery, *, allow_acquisition):
    draft = GeneralizedPortfolioDraft.model_validate(draft)
    if draft.network != discovery.network:
        raise PortfolioPreviewRejected("NETWORK_MISMATCH")
    partitions = {partition.partition_id: partition for partition in draft.partitions}
    allocations = {allocation.instrument.stable_key: allocation for allocation in draft.allocations}
    selected = []
    for leg in draft.legs:
        allocation = allocations[leg.identity.stable_key]
        risk = leg.assumptions.research_risk
        selected.append(await _resolve(
            discovery, leg, resolve_collateral=(partitions[allocation.partition_id].collateral_requirement == "RESOLVED"
                                                or (risk is not None and risk.mode == "SOURCE_CONSTRAINED")),
            allow_acquisition=allow_acquisition,
        ))
    return tuple(zip(*selected, strict=True))


def _compile_preview(draft, scopes, evaluated_at, *, compiled=None):
    captured = _captured_configuration(draft, scopes, evaluated_at, preflight=True, compiled=compiled)
    legs, accounting, financial, initial_capital = captured
    valid_until = min(leg.valid_until for leg in legs)
    return GeneralizedPortfolioPreview(
        config=draft, legs=legs, accounting=accounting, financial_bindings=financial,
        initial_capital=initial_capital, evaluated_at=evaluated_at, valid_until=valid_until,
        binding=_binding(draft, *captured, evaluated_at, valid_until),
    )


async def prepare_generalized_portfolio(draft: GeneralizedPortfolioDraft, discovery, preflight) -> GeneralizedPortfolioPreview:
    """Resolve selected scopes and preflight independent legs in one existing slot."""
    scopes, guards = await _selected_sources(draft, discovery, allow_acquisition=True)
    evaluated_at = discovery.paper_evaluated_at()
    _check_current(scopes, guards, evaluated_at)
    _check_evidence_budget(scopes)

    preview = await preflight(lambda: _compile_preview(draft, scopes, evaluated_at))
    now = discovery.paper_evaluated_at()
    _check_current(scopes, guards, now)
    if not preview.evaluated_at <= now < preview.valid_until:
        raise PortfolioPreviewRejected("SCOPED_GENERATION_STALE")
    return preview


async def verify_current_portfolio_sources(preview: GeneralizedPortfolioPreview, discovery) -> None:
    """Check retained sources with no refresh. A different source needs a new preview."""
    preview = GeneralizedPortfolioPreview.model_validate(preview)
    await _current_portfolio_guard(preview, discovery)


async def _current_portfolio_guard(preview, discovery) -> Callable[[], None]:
    now = discovery.paper_evaluated_at()
    if not preview.evaluated_at <= now < preview.valid_until:
        raise PortfolioPreviewRejected("SCOPED_GENERATION_STALE")
    selected = []
    for leg, captured in zip(preview.config.legs, preview.legs, strict=True):
        scope, guard = await _resolve(discovery, leg, resolve_collateral=captured.source.financial.collateral is not None,
                                      allow_acquisition=False)
        if scope.fingerprint() != captured.source_fingerprint:
            raise PortfolioPreviewRejected("SCOPED_BINDING_MISMATCH", leg.identity)
        selected.append((scope, guard))
    scopes, guards = zip(*selected, strict=True)

    def verify_current():
        now = discovery.paper_evaluated_at()
        _check_current(scopes, guards, now)
        if not preview.evaluated_at <= now < preview.valid_until:
            raise PortfolioPreviewRejected("SCOPED_GENERATION_STALE")

    verify_current()
    return verify_current
