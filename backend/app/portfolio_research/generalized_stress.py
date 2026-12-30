"""Versioned baseline and stress comparison through the coordinated PAPER owner."""
from functools import partial
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.execution.models import Fill
from app.execution.research import PaperExecutionAssumptions
from app.market_data.live_models import Evidence
from app.market_data.market_universe_contracts import _strict_bool
from app.market_data.market_universe_scopes import Fingerprint
from app.simulation.models import stable_fingerprint

from .config import PortfolioResponseTooLarge
from .execution import GeneralizedPortfolioRunRequest, MAX_EXECUTION_RESPONSE_BYTES
from .generalized import MAX_GENERALIZED_LEGS
from .generalized_execution import execute_generalized_portfolio
from .generalized_execution_models import AUTHORIZATION_WITNESS_VERSION, PortfolioExecutionEvidence
from .generalized_execution_verification import verify_execution
from .generalized_preview import GeneralizedPortfolioPreview, PortfolioPreviewRejected
from .generalized_stress_agents import PortfolioAgentEvidence, summarize_portfolio_agents
from .generalized_stress_finance import PortfolioStressFinance, PortfolioStressMetric, compare_finance, summarize_finance
from .generalized_stress_scenarios import (
    GeneralizedPortfolioStressScenario, partition_multipliers, select_concentration, stress_inputs,
    validate_stress_scenario,
)

STRESS_VERSION = "phase2134-portfolio-stress-v1"
STRESS_OPERATION = "stress_generalized_portfolio"
MAX_COMBINED_LEG_FRAMES = 480
MAX_COMBINED_LEVEL_FRAMES = 8_000
MAX_COMBINED_RETAINED_POINTS = 480


def validate_comparison_workload(config):
    frames = 2 * config.clock.frame_count
    level_frames = frames * sum(
        2 * (leg.assumptions.book_levels_per_side + leg.assumptions.controls.levels_per_side)
        for leg in config.legs
    )
    if (frames * len(config.legs) > MAX_COMBINED_LEG_FRAMES
            or level_frames > MAX_COMBINED_LEVEL_FRAMES
            or 2 * sum(leg.assumptions.trace_max_points for leg in config.legs) > MAX_COMBINED_RETAINED_POINTS):
        raise PortfolioPreviewRejected("WORKLOAD_TOO_LARGE")


class GeneralizedPortfolioStressRequest(Evidence):
    model_config = ConfigDict(revalidate_instances="always")

    contract_version: Literal["phase2134-portfolio-stress-v1"] = STRESS_VERSION
    portfolio: GeneralizedPortfolioRunRequest
    scenario: GeneralizedPortfolioStressScenario

    def validate_scenario(self):
        validate_comparison_workload(self.portfolio.config)
        validate_stress_scenario(self.portfolio.config, self.scenario, self.portfolio.execution_assumptions)


class PortfolioStressArm(Evidence):
    execution: PortfolioExecutionEvidence
    datasets: tuple[Fingerprint, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    finance: PortfolioStressFinance
    fingerprint: Fingerprint

    @classmethod
    def seal(cls, execution, inputs, finance):
        fields = dict(execution=execution, datasets=tuple(item.dataset.fingerprint for item in inputs), finance=finance)
        return cls(**fields, fingerprint=stable_fingerprint(cls.model_construct(**fields).model_dump(
            mode="json", exclude={"fingerprint"},
        )))

    def verify_digest(self):
        if self.fingerprint != stable_fingerprint(self.model_dump(mode="json", exclude={"fingerprint"})):
            raise ValueError("stress arm fingerprint mismatch")


class GeneralizedPortfolioStressResult(Evidence):
    contract_version: Literal["phase2134-portfolio-stress-v1"] = STRESS_VERSION
    scope: Literal["HYPOTHETICAL_PORTFOLIO_PAPER"] = "HYPOTHETICAL_PORTFOLIO_PAPER"
    authority: Literal["NONE"] = "NONE"
    read_only: Literal[True] = True
    simulated: Literal[True] = True
    execution_eligible: Literal[False] = False
    preview: GeneralizedPortfolioPreview
    execution_assumptions: PaperExecutionAssumptions
    scenario: GeneralizedPortfolioStressScenario
    scenario_fingerprint: Fingerprint
    pre_stress_frames: int = Field(ge=1, lt=120)
    baseline: PortfolioStressArm
    stressed: PortfolioStressArm
    comparison: tuple[PortfolioStressMetric, ...]
    agents: PortfolioAgentEvidence
    result_fingerprint: Fingerprint

    _flags = field_validator("read_only", "simulated", "execution_eligible", mode="before")(_strict_bool)

    def bounded_json(self):
        body = self.model_dump_json().encode()
        if len(body) > MAX_EXECUTION_RESPONSE_BYTES:
            raise PortfolioResponseTooLarge("portfolio comparison exceeds transport budget")
        return body

    def verify_request(self, request):
        request.portfolio.verify_preview(self.preview)
        if request.scenario != self.scenario or request.portfolio.execution_assumptions != self.execution_assumptions:
            raise ValueError("stress request differs from the accepted comparison")

    @model_validator(mode="after")
    def verify_evidence(self):
        if self.result_fingerprint != stable_fingerprint(self.model_dump(mode="json", exclude={"result_fingerprint"})):
            raise ValueError("stress comparison fingerprint mismatch")
        config, scenario = self.preview.config, self.scenario
        validate_comparison_workload(config)
        validate_stress_scenario(config, scenario, self.execution_assumptions)
        if self.scenario_fingerprint != stable_fingerprint(scenario):
            raise ValueError("stress scenario fingerprint mismatch")
        for arm in (self.baseline, self.stressed):
            arm.verify_digest()
        expected = _verified_comparison(self.preview, scenario, self.execution_assumptions,
                                        self.baseline.execution, self.stressed.execution)
        for key, value in expected.items():
            if getattr(self, key) != value:
                raise ValueError("stress comparison evidence does not reconcile")
        return self


def _transformation(config, scenario, baseline):
    selection = select_concentration(config, scenario, baseline)
    return lambda spec, inputs: stress_inputs(config, spec, inputs, scenario, selection)


def _verify_prefix(baseline, stressed, count):
    if baseline.frames[:count] != stressed.frames[:count]:
        raise ValueError("stress arms differ before the declared onset")
    until = baseline.frames[count - 1].timestamp

    def prefix(rows):
        return tuple(row for row in rows if row.timestamp <= until)

    for left, right in zip(baseline.legs, stressed.legs, strict=True):
        a, b = (leg.simulation for leg in (left, right))
        if (prefix(a.accounting_ledger) != prefix(b.accounting_ledger)
                or prefix(map(Fill.model_validate, a.fills)) != prefix(map(Fill.model_validate, b.fills))):
            raise ValueError("stress arms have different financial events before onset")


def _verified_comparison(preview, scenario, assumptions, baseline, stressed):
    if any(arm.authorization_witness_version != AUTHORIZATION_WITNESS_VERSION for arm in (baseline, stressed)):
        raise ValueError("stress comparisons require the full authorization witness")
    before = verify_execution(baseline, preview, assumptions)
    transform = _transformation(preview.config, scenario, baseline)
    after = verify_execution(stressed, preview, assumptions, transform=transform)
    count = scenario.onset_frame
    _verify_prefix(baseline, stressed, count)
    baseline_finance = summarize_finance(preview, baseline, before)
    stressed_finance = summarize_finance(
        preview, stressed, after, partition_multipliers_at=partial(partition_multipliers, preview.config, scenario),
    )
    return dict(
        baseline=PortfolioStressArm.seal(baseline, before, baseline_finance),
        stressed=PortfolioStressArm.seal(stressed, after, stressed_finance),
        scenario_fingerprint=stable_fingerprint(scenario), pre_stress_frames=count,
        comparison=compare_finance(baseline, stressed, baseline_finance, stressed_finance),
        agents=summarize_portfolio_agents(preview, baseline, stressed),
    )


async def run_generalized_stress(engine, request, prepared, guard):
    request.validate_scenario()
    request.portfolio.verify_preview(prepared.preview)
    preview, scenario = prepared.preview, request.scenario
    assumptions = request.portfolio.execution_assumptions
    baseline = await execute_generalized_portfolio(
        engine, preview, prepared.legs, execution_assumptions=assumptions, start_guard=guard,
    )
    # Source eligibility is checked immediately before the first frame. Both
    # arms then use the immutable compilation captured by that same admission.
    transform = _transformation(preview.config, scenario, baseline)
    legs, unavailable = [], {}
    for spec, (admission, inputs) in zip(preview.config.legs, prepared.legs, strict=True):
        stressed_inputs, closed = transform(spec, inputs)
        legs.append((admission, stressed_inputs))
        unavailable[spec.identity.stable_key] = closed
    stressed = await execute_generalized_portfolio(
        engine, preview, legs, execution_assumptions=assumptions, unavailable_by_market=unavailable,
    )
    fields = dict(preview=preview, scenario=scenario, execution_assumptions=assumptions, **_verified_comparison(
        preview, scenario, assumptions, baseline, stressed,
    ))
    payload = GeneralizedPortfolioStressResult.model_construct(**fields)
    # Both arms have just been independently verified. Archived inputs use the
    # model validator above to repeat those checks and compare the same projection.
    result = payload.model_copy(update={"result_fingerprint": stable_fingerprint(payload.model_dump(
        mode="json", exclude={"result_fingerprint"},
    ))})
    result.bounded_json()
    return result
