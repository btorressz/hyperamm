"""Admission of an exact retained preview to the existing research worker."""
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.execution.research import PaperExecutionAssumptions
from app.market_data.live_models import Evidence
from app.market_data.market_universe_contracts import UtcDatetime, _strict_bool
from app.market_data.market_universe_scopes import Fingerprint
from app.simulation.generalized_market_profiles import PaperAdmission, PreparedScenario
from app.simulation.models import stable_fingerprint

from .config import PortfolioResponseTooLarge
from .generalized import GeneralizedPortfolioDraft
from .generalized_execution_models import PortfolioExecutionEvidence, validate_execution_workload
from .generalized_preview import (
    GeneralizedPortfolioPreview, PortfolioEvidenceBinding, PortfolioPreviewRejected,
    _check_current, _check_evidence_budget, _compile_preview, _current_portfolio_guard, _selected_sources,
)

EXECUTION_VERSION = "phase21-portfolio-execution-v1"
MAX_EXECUTION_RESPONSE_BYTES = 4 * 1024 * 1024


class GeneralizedPortfolioRunRequest(Evidence):
    model_config = ConfigDict(revalidate_instances="always")

    contract_version: Literal["phase21-portfolio-execution-v1"] = EXECUTION_VERSION
    config: GeneralizedPortfolioDraft
    expected: PortfolioEvidenceBinding
    evaluated_at: UtcDatetime
    execution_assumptions: PaperExecutionAssumptions = Field(default_factory=PaperExecutionAssumptions)

    def verify_preview(self, preview: GeneralizedPortfolioPreview) -> None:
        if (self.config != preview.config or self.expected != preview.binding
                or self.evaluated_at != preview.evaluated_at):
            raise PortfolioPreviewRejected("PREVIEW_BINDING_MISMATCH")


@dataclass(frozen=True)
class PreparedPortfolio:
    preview: GeneralizedPortfolioPreview
    legs: tuple[tuple[PaperAdmission, PreparedScenario], ...]


class GeneralizedPortfolioExecutionResult(Evidence):
    contract_version: Literal["phase21-portfolio-execution-v1"] = EXECUTION_VERSION
    scope: Literal["HYPOTHETICAL_PORTFOLIO_PAPER"] = "HYPOTHETICAL_PORTFOLIO_PAPER"
    authority: Literal["NONE"] = "NONE"
    read_only: Literal[True] = True
    simulated: Literal[True] = True
    execution_eligible: Literal[False] = False
    preview: GeneralizedPortfolioPreview
    execution_assumptions: PaperExecutionAssumptions
    execution: PortfolioExecutionEvidence
    result_fingerprint: Fingerprint

    _flags = field_validator("read_only", "simulated", "execution_eligible", mode="before")(_strict_bool)

    @classmethod
    def seal(cls, *, preview, execution, execution_assumptions):
        fields = dict(preview=preview, execution=execution, execution_assumptions=execution_assumptions)
        payload = cls.model_construct(**fields).model_dump(mode="json")
        return cls(**fields, result_fingerprint=stable_fingerprint(payload))

    @model_validator(mode="after")
    def verify_evidence(self):
        payload = self.model_dump(mode="json", exclude={"result_fingerprint"})
        if self.result_fingerprint != stable_fingerprint(payload):
            raise ValueError("portfolio result fingerprint mismatch")
        self.execution.verify(self.preview, self.execution_assumptions)
        return self

    def bounded_json(self) -> bytes:
        body = self.model_dump_json().encode()
        if len(body) > MAX_EXECUTION_RESPONSE_BYTES:
            raise PortfolioResponseTooLarge("portfolio execution result exceeds transport budget")
        return body


async def prepare_portfolio_execution(
    request: GeneralizedPortfolioRunRequest, discovery, preflight,
) -> tuple[PreparedPortfolio, Callable[[], None]]:
    request = GeneralizedPortfolioRunRequest.model_validate(request)
    draft = request.config
    if request.expected.configuration_fingerprint != draft.fingerprint():
        raise PortfolioPreviewRejected("PREVIEW_BINDING_MISMATCH")
    validate_execution_workload(draft)
    scopes, guards = await _selected_sources(draft, discovery, allow_acquisition=False)
    now = discovery.paper_evaluated_at()
    if request.evaluated_at > now:
        raise PortfolioPreviewRejected("PREVIEW_BINDING_MISMATCH")
    _check_current(scopes, guards, now)
    _check_evidence_budget(scopes)
    if tuple(scope.fingerprint() for scope in scopes) != request.expected.leg_source_fingerprints:
        raise PortfolioPreviewRejected("SCOPED_BINDING_MISMATCH")

    def compile_portfolio():
        _check_current(scopes, guards, discovery.paper_evaluated_at())
        compiled = []
        # The echoed time is only a binding input. Every leg's current retained
        # source and the existing PAPER preflight must independently attest it.
        preview = _compile_preview(draft, scopes, request.evaluated_at, compiled=compiled)
        request.verify_preview(preview)
        return PreparedPortfolio(preview, tuple(compiled))

    prepared = await preflight(compile_portfolio)
    _check_current(scopes, guards, discovery.paper_evaluated_at())
    guard = await _current_portfolio_guard(prepared.preview, discovery)
    return prepared, guard


async def run_generalized_portfolio(engine, request, prepared, guard) -> GeneralizedPortfolioExecutionResult:
    from .generalized_execution import execute_generalized_portfolio

    request.verify_preview(prepared.preview)
    execution = await execute_generalized_portfolio(
        engine, prepared.preview, prepared.legs, execution_assumptions=request.execution_assumptions,
        start_guard=guard,
    )
    result = GeneralizedPortfolioExecutionResult.seal(
        preview=prepared.preview, execution=execution, execution_assumptions=request.execution_assumptions,
    )
    result.bounded_json()
    return result
