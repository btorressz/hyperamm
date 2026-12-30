"""Versioned portfolio declarations for selected-market PAPER preparation."""
from datetime import datetime
from decimal import Decimal, localcontext
from typing import Annotated, Literal

from pydantic import Field, StrictInt, field_validator, model_validator
from pydantic_core import to_json

from app.accounting.funding import interval_boundary
from app.accounting.models import canonical
from app.amm.asset_policy_contracts import AssetAmmResearchControls, AssetAmmResearchPolicy, AssetResearchClassification
from app.market_data.market_universe_contracts import MarketInstrumentIdentity, Network, UtcDatetime
from app.market_data.scoped_paper_evidence import ScopedPaperEvidence, ScopedPaperSelection
from app.risk.market_risk_contracts import RiskFinancialUnit
from app.risk.market_risk_engine import ResearchRiskSettings
from app.simulation.generalized_market_profiles import (
    FUNDING_SCENARIOS, MAX_FRAMES, PROFILE_VERSION, HypotheticalEconomics, PaperProposal, ResearchDecimal,
)
from app.simulation.models import stable_fingerprint
from app.simulation.scenarios import DEFAULT_START, ScenarioName
from app.simulation.scoped_scenario import ScopedScenarioAssumptions

from .capital import PORTFOLIO_CAPITAL_CONTEXT, PortfolioCapitalPartition, PortfolioPartitionAllocation, reconcile_partitions
from .config import ExactPortfolioDecimal
from .models import PortfolioEvidence
from .temporal import modeled_frame_time
from .valuation import PortfolioReportingAssumptions

GENERALIZED_PORTFOLIO_VERSION = "phase21-portfolio-research-v1"
MAX_GENERALIZED_LEGS = 8
MAX_GENERALIZED_REQUEST_BYTES = 65_536  # Existing ResearchBodyLimit.
MAX_GENERALIZED_RESPONSE_BYTES = 192_000
MAX_GENERALIZED_EVIDENCE_BYTES = 128_000
MAX_GENERALIZED_TOTAL_FRAMES = 960
MAX_GENERALIZED_LEVEL_FRAMES = 24_000  # Both sides, strategy and modeled book levels.
MAX_GENERALIZED_RETAINED_POINTS = 480
PortfolioId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
FractionLimit = Annotated[ExactPortfolioDecimal, Field(gt=0, le=1)]


class GeneralizedPortfolioContract(PortfolioEvidence):
    contract_version: Literal["phase21-portfolio-research-v1"] = GENERALIZED_PORTFOLIO_VERSION

    def fingerprint(self) -> str:
        checked = type(self).model_validate(self)
        return stable_fingerprint(canonical(checked))


class PortfolioScenarioClock(GeneralizedPortfolioContract):
    """Shared synthetic frame grid with explicit modeled valuation observations."""

    start_at: UtcDatetime = DEFAULT_START
    frame_count: StrictInt = Field(ge=2, le=MAX_FRAMES)
    interval_seconds: StrictInt = Field(default=1, ge=1, le=60)
    valuation_stride_frames: StrictInt = Field(default=1, ge=1, le=MAX_FRAMES)
    alignment: Literal["MODELED_ALIGNED"] = "MODELED_ALIGNED"
    time_source: Literal["HYPOTHETICAL_SCENARIO"] = "HYPOTHETICAL_SCENARIO"

    @model_validator(mode="after")
    def supported_grid(self):
        if (not 1970 <= self.start_at.year <= 9998 or self.start_at.microsecond
                or self.valuation_stride_frames >= self.frame_count):
            raise ValueError("invalid modeled scenario clock")
        return self

    def frame_times(self) -> tuple[datetime, ...]:
        return tuple(modeled_frame_time(self.start_at, index, self.interval_seconds)
                     for index in range(self.frame_count))

    def valuation_times(self) -> tuple[datetime, ...]:
        times = self.frame_times()
        selected = times[::self.valuation_stride_frames]
        return selected if selected[-1] == times[-1] else (*selected, times[-1])

    def funding_times(self, interval: int | None) -> tuple[datetime, ...]:
        if interval is None:
            return ()
        if (interval < self.interval_seconds or interval % self.interval_seconds
                or self.start_at != interval_boundary(self.start_at, self.interval_seconds)):
            raise ValueError("funding boundaries must align with modeled frames")
        times = self.frame_times()
        previous_boundary = interval_boundary(times[0], interval)
        return tuple(t for t in times[1:] if t > previous_boundary and t == interval_boundary(t, interval))


class PortfolioLegAssumptions(GeneralizedPortfolioContract):
    classification: AssetResearchClassification
    controls: AssetAmmResearchControls
    quote_unit: RiskFinancialUnit
    simulated_reference_price: ResearchDecimal = Field(gt=0, le=10_000_000)
    synthetic_top_depth_quote: ResearchDecimal = Field(default=Decimal("18000"), gt=0, le=100_000_000)
    minimum_order_notional: ResearchDecimal = Field(default=Decimal("100"), gt=0, le=2000)
    scenario: ScenarioName
    economics: HypotheticalEconomics
    movement_multiplier: ResearchDecimal = Field(default=Decimal(1), gt=0, le=3)
    book_levels_per_side: StrictInt = Field(default=5, ge=1, le=5)
    funding_rate: ResearchDecimal = Field(default=Decimal(0), ge=Decimal("-0.01"), le=Decimal("0.01"))
    trace_max_points: StrictInt = Field(default=0, ge=0, le=MAX_FRAMES)
    research_risk: ResearchRiskSettings | None = None
    paper_quote_per_partition_unit: ResearchDecimal | None = Field(default=None, gt=0, le=1_000_000)
    capital_mapping_provenance: Literal["HYPOTHETICAL_RESEARCH_ASSUMPTION"] = "HYPOTHETICAL_RESEARCH_ASSUMPTION"

    @field_validator("classification", "controls", "quote_unit", mode="before")
    @classmethod
    def parse_strict_contract(cls, value, info):
        if isinstance(value, dict):
            return cls.model_fields[info.field_name].annotation.model_validate_json(to_json(value))
        return value

    @model_validator(mode="after")
    def verify_quote_unit(self):
        if self.quote_unit.kind != "HYPOTHETICAL_QUOTE":
            raise ValueError("PAPER quote must use the hypothetical accounting unit")
        return self

    def validate_clock(self, clock: PortfolioScenarioClock) -> None:
        if self.trace_max_points > clock.frame_count:
            raise ValueError("retained observations exceed leg frames")
        funding_interval = self.economics.funding_interval_seconds
        funding_times = clock.funding_times(funding_interval)
        if ((funding_interval is not None and (
                not funding_times or funding_interval > (clock.frame_count - 1) * clock.interval_seconds
            ))
                or (not funding_times and (self.funding_rate != 0 or self.scenario in FUNDING_SCENARIOS))
                or (self.scenario == ScenarioName.POSITIVE_FUNDING_STRESS and self.funding_rate <= 0)
                or (self.scenario == ScenarioName.NEGATIVE_FUNDING_STRESS and self.funding_rate >= 0)):
            raise ValueError("incompatible modeled funding schedule or rate")
        if ((self.scenario == ScenarioName.FLASH_MOVE and clock.frame_count < 3)
                or (self.scenario == ScenarioName.LIQUIDITY_SHOCK and clock.frame_count < 5)):
            raise ValueError("scenario needs more modeled frames")

    def quote_capital(self, allocation: PortfolioPartitionAllocation) -> Decimal:
        """Project only the assigned capital into hypothetical PAPER quote units."""
        risk = self.research_risk
        rate = self.paper_quote_per_partition_unit
        with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
            if risk is not None and risk.mode == "SOURCE_CONSTRAINED":
                if (rate is not None or risk.valuation is None or risk.valuation.collateral_unit != allocation.unit
                        or risk.capital_paper_quote * risk.valuation.collateral_per_paper_quote != allocation.amount):
                    raise ValueError("risk valuation must reconcile the exact partition allocation")
                capital = risk.capital_paper_quote
            elif allocation.unit == self.quote_unit:
                if rate is not None:
                    raise ValueError("same-unit capital does not accept a conversion rate")
                capital = allocation.amount
            elif rate is not None:
                capital = allocation.amount * rate
            else:
                raise ValueError("partition capital requires an explicit directional PAPER quote valuation")
        if risk is not None and risk.capital_paper_quote != capital:
            raise ValueError("PAPER risk capital differs from allocated capital")
        # Reuse the PAPER input ceiling and precision. Remove only insignificant zeros.
        return ScopedScenarioAssumptions(capital_quote=canonical(capital)).capital_quote


class PortfolioInstrumentLeg(GeneralizedPortfolioContract):
    identity: MarketInstrumentIdentity
    selection: ScopedPaperSelection
    assumptions: PortfolioLegAssumptions

    @model_validator(mode="after")
    def verify_leg(self):
        if self.assumptions.quote_unit.network != self.identity.network:
            raise ValueError("leg requires a same-network PAPER quote unit")
        return self

    def paper_proposal(
        self, clock: PortfolioScenarioClock, allocation: PortfolioPartitionAllocation,
        evidence: ScopedPaperEvidence, evaluated_at: datetime,
    ) -> PaperProposal:
        if (allocation.instrument != self.identity or evidence.metadata.identity != self.identity
                or evidence.metadata_fingerprint != self.selection.metadata_fingerprint
                or evidence.generation.generation_id != self.selection.generation_id):
            raise ValueError("selected leg, allocation and scoped evidence must match")
        leg = self.assumptions
        policy = AssetAmmResearchPolicy(
            metadata=evidence.metadata, metadata_fingerprint=evidence.metadata_fingerprint,
            classification=leg.classification, controls=leg.controls,
            hypothetical_accounting_unit=leg.quote_unit, simulated_reference_price=leg.simulated_reference_price,
            declared_at=evaluated_at, scoped_evidence_fingerprint=evidence.fingerprint(),
        )
        return PaperProposal(
            profile_version=PROFILE_VERSION, identity=self.identity, scoped_selection=self.selection,
            simulated_reference_price=leg.simulated_reference_price, minimum_order_notional=leg.minimum_order_notional,
            synthetic_top_depth_quote=leg.synthetic_top_depth_quote, scenario=leg.scenario,
            frames=clock.frame_count, trace_max_points=leg.trace_max_points, economics=leg.economics,
            research_risk=leg.research_risk, asset_amm_policy=policy,
            scoped_scenario=ScopedScenarioAssumptions(
                capital_quote=leg.quote_capital(allocation), movement_multiplier=leg.movement_multiplier,
                book_levels_per_side=leg.book_levels_per_side, funding_rate=leg.funding_rate,
            ),
        )


class PortfolioScenarioRiskLimits(GeneralizedPortfolioContract):
    """Declared Phase 21.2 inputs. Allocation limits apply per partition now."""

    max_allocation_fraction: FractionLimit | None = None
    max_market_exposure_fraction: FractionLimit | None = None
    max_dex_exposure_fraction: FractionLimit | None = None
    max_capital_utilization: FractionLimit | None = None
    max_leg_gross_exposure: ExactPortfolioDecimal | None = Field(default=None, gt=0)
    max_portfolio_gross_exposure: ExactPortfolioDecimal | None = Field(default=None, gt=0)
    exposure_unit: RiskFinancialUnit | None = None

    @field_validator("exposure_unit", mode="before")
    @classmethod
    def parse_exposure_unit(cls, value):
        return RiskFinancialUnit.model_validate_json(to_json(value)) if isinstance(value, dict) else value

    @model_validator(mode="after")
    def verify_exposure_limits(self):
        if (self.exposure_unit is None) != (
            self.max_leg_gross_exposure is None and self.max_portfolio_gross_exposure is None
        ):
            raise ValueError("monetary exposure ceilings require a common declared unit")
        if (self.max_leg_gross_exposure is not None and self.max_portfolio_gross_exposure is not None
                and self.max_leg_gross_exposure > self.max_portfolio_gross_exposure):
            raise ValueError("leg gross exposure ceiling exceeds portfolio ceiling")
        return self


class GeneralizedPortfolioDraft(GeneralizedPortfolioContract):
    portfolio_id: PortfolioId
    network: Network
    legs: tuple[PortfolioInstrumentLeg, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    clock: PortfolioScenarioClock
    partitions: tuple[PortfolioCapitalPartition, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    allocations: tuple[PortfolioPartitionAllocation, ...] = Field(min_length=1, max_length=MAX_GENERALIZED_LEGS)
    reporting: PortfolioReportingAssumptions | None = None
    risk_limits: PortfolioScenarioRiskLimits | None = None
    research_scope: Literal["LOCAL_HYPOTHETICAL_PORTFOLIO"] = "LOCAL_HYPOTHETICAL_PORTFOLIO"
    authority: Literal["NONE"] = "NONE"

    @field_validator("legs", "partitions", "allocations")
    @classmethod
    def canonical_order(cls, values, info):
        if info.field_name == "partitions":
            return tuple(sorted(values, key=lambda value: value.partition_id))
        if info.field_name == "allocations":
            return tuple(sorted(values, key=lambda value: value.instrument.stable_key))
        return tuple(sorted(values, key=lambda value: value.identity.stable_key))

    @model_validator(mode="after")
    def verify_config(self):
        identities = tuple(leg.identity for leg in self.legs)
        if any(identity.network != self.network for identity in identities):
            raise ValueError("portfolio instruments must use one configured network")
        if any(partition.network != self.network for partition in self.partitions):
            raise ValueError("portfolio partitions must use the configured network")
        if self.reporting is not None and self.reporting.reporting_unit.network != self.network:
            raise ValueError("reporting unit must use the configured network")
        if self.reporting is not None and any(
            conversion.valuation_at not in self.clock.valuation_times() for conversion in self.reporting.conversions
        ):
            raise ValueError("conversion valuation time must be a modeled valuation frame")
        if len(self.legs) * self.clock.frame_count > MAX_GENERALIZED_TOTAL_FRAMES:
            raise ValueError("portfolio modeled frame budget exceeded")
        level_frames = sum(2 * (leg.assumptions.book_levels_per_side + leg.assumptions.controls.levels_per_side)
                           * self.clock.frame_count for leg in self.legs)
        if level_frames > MAX_GENERALIZED_LEVEL_FRAMES:
            raise ValueError("portfolio modeled quote level budget exceeded")
        if sum(leg.assumptions.trace_max_points for leg in self.legs) > MAX_GENERALIZED_RETAINED_POINTS:
            raise ValueError("portfolio retained observation budget exceeded")

        reconcile_partitions(self.partitions, self.allocations, identities)
        partitions = {partition.partition_id: partition for partition in self.partitions}
        limits = self.risk_limits
        if limits is not None and limits.exposure_unit is not None and (
            self.reporting is None or limits.exposure_unit != self.reporting.reporting_unit
        ):
            raise ValueError("exposure ceilings require the portfolio reporting unit")
        for leg, allocation in zip(self.legs, self.allocations, strict=True):
            partition = partitions[allocation.partition_id]
            leg.assumptions.validate_clock(self.clock)
            leg.assumptions.quote_capital(allocation)
            risk = leg.assumptions.research_risk
            if risk is not None and (risk.margin_mode != partition.margin_mode or risk.margin_mode == "CROSS"
                                     or (risk.mode == "SOURCE_CONSTRAINED"
                                         and partition.collateral_requirement != "RESOLVED")):
                raise ValueError("leg risk settings are incompatible with partition margin or collateral")
            if limits is not None and limits.max_allocation_fraction is not None:
                with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
                    if allocation.amount > partition.initial_capital * limits.max_allocation_fraction:
                        raise ValueError("allocation exceeds partition concentration limit")
        return self
