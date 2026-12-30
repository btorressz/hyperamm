"""Versioned hypothetical shocks over the existing scoped PAPER inputs."""
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_UP, localcontext
from typing import Annotated, Literal

from pydantic import Field, StrictInt, field_validator, model_validator

from app.execution.research import PaperExecutionAssumptions
from app.market_data.perp_context import build_perp_market_context
from app.simulation.generalized_market_profiles import DECIMAL_CONTEXT, MAX_FRAMES, PreparedScenario
from app.simulation.market_profiles import normalize_price, price_quantum
from app.simulation.models import SimulationDataset, SimulationFrame, stable_fingerprint

from .capital import CapitalId, PORTFOLIO_CAPITAL_CONTEXT
from .config import ExactPortfolioDecimal
from .generalized import GeneralizedPortfolioDraft, MAX_GENERALIZED_LEGS, PortfolioInstrumentLeg
from .models import PortfolioEvidence
from .scenarios import _shock_strength, _stress_book_level
from .valuation import ReportDecimal

STRESS_TRANSFORM_VERSION = "phase213-stress-transform-v1"
MarketKey = Annotated[str, Field(min_length=1, max_length=160)]
ScenarioKind = Literal[
    "CORRELATED_SELLOFF", "LEADER_TRANSMISSION", "PRICE_GAP", "FUNDING_STRESS",
    "ORACLE_DEGRADATION", "LIQUIDITY_SHOCK", "DEX_DOWNTIME", "REFERENCE_SESSION_MISMATCH",
    "COLLATERAL_DEVALUATION", "CONCENTRATION_STRESS",
]
PRICE_LIMIT = Decimal("0.5")
FUNDING_ADJUSTMENT_LIMIT = Decimal("0.01")
VALUATION_MULTIPLIER_QUANTUM = Decimal("1e-18")


class InstrumentShock(PortfolioEvidence):
    market_key: MarketKey
    magnitude: ExactPortfolioDecimal
    lag_frames: StrictInt = Field(default=0, ge=0, lt=MAX_FRAMES)
    spread_multiplier: ExactPortfolioDecimal | None = Field(default=None, ge=1, le=10)
    max_book_levels: StrictInt | None = Field(default=None, ge=1, le=5)


class NamespaceAvailabilityShock(PortfolioEvidence):
    dex: str = Field(pattern=r"^(?:[A-Za-z0-9][A-Za-z0-9._-]{0,31})?$")


class PartitionValuationShock(PortfolioEvidence):
    partition_id: CapitalId
    multiplier: ExactPortfolioDecimal = Field(gt=0, lt=1)


class GeneralizedPortfolioStressScenario(PortfolioEvidence):
    transformation_version: Literal["phase213-stress-transform-v1"] = STRESS_TRANSFORM_VERSION
    scenario_type: ScenarioKind
    onset_frame: StrictInt = Field(ge=1, lt=MAX_FRAMES)
    duration_frames: StrictInt = Field(ge=1, le=MAX_FRAMES)
    recovery_profile: Literal["STEP_TO_BASELINE", "LINEAR_TO_BASELINE"] = "STEP_TO_BASELINE"
    instrument_shocks: tuple[InstrumentShock, ...] = Field(default=(), max_length=MAX_GENERALIZED_LEGS)
    partition_shocks: tuple[PartitionValuationShock, ...] = Field(default=(), max_length=MAX_GENERALIZED_LEGS)
    namespace_shocks: tuple[NamespaceAvailabilityShock, ...] = Field(default=(), max_length=MAX_GENERALIZED_LEGS)
    leader_market_key: MarketKey | None = None
    concentration_decline_fraction: ExactPortfolioDecimal | None = Field(default=None, gt=0, le=PRICE_LIMIT)

    @field_validator("instrument_shocks", "partition_shocks", "namespace_shocks")
    @classmethod
    def canonical_targets(cls, values, info):
        attribute = {"instrument_shocks": "market_key", "partition_shocks": "partition_id", "namespace_shocks": "dex"}
        return tuple(sorted(values, key=lambda value: getattr(value, attribute[info.field_name])))

    @model_validator(mode="after")
    def validate_shock(self):
        kind = self.scenario_type
        instruments = {row.market_key for row in self.instrument_shocks}
        if (len(instruments) != len(self.instrument_shocks)
                or len({row.dex for row in self.namespace_shocks}) != len(self.namespace_shocks)
                or len({row.partition_id for row in self.partition_shocks}) != len(self.partition_shocks)):
            raise ValueError("duplicate stress target")
        if self.recovery_profile == "LINEAR_TO_BASELINE" and (self.duration_frames < 2 or kind == "DEX_DOWNTIME"):
            raise ValueError("linear recovery needs multiple frames and continuous shock semantics")
        market_shock = kind not in {"DEX_DOWNTIME", "COLLATERAL_DEVALUATION", "CONCENTRATION_STRESS"}
        if (market_shock != bool(instruments)
                or (kind == "DEX_DOWNTIME") != bool(self.namespace_shocks)
                or (kind == "COLLATERAL_DEVALUATION" and not self.partition_shocks)
                or (kind == "CONCENTRATION_STRESS") != (self.concentration_decline_fraction is not None)
                or (kind == "LEADER_TRANSMISSION") != (self.leader_market_key is not None)):
            raise ValueError("stress assumptions do not match the scenario type")
        if (kind in {"CORRELATED_SELLOFF", "LEADER_TRANSMISSION"} and len(instruments) < 2
                or self.leader_market_key is not None and self.leader_market_key not in instruments):
            raise ValueError("cross-asset shock needs multiple instruments and a selected leader when applicable")
        for shock in self.instrument_shocks:
            follower = kind == "LEADER_TRANSMISSION" and shock.market_key != self.leader_market_key
            if shock.lag_frames and not follower:
                raise ValueError("lag requires a selected follower")
            if kind == "LIQUIDITY_SHOCK":
                if (not 0 < shock.magnitude <= 1 or shock.magnitude == 1 and
                        (shock.spread_multiplier or 1) == 1 and shock.max_book_levels is None):
                    raise ValueError("liquidity stress needs reduced depth, wider spread or a smaller book")
            else:
                limit = FUNDING_ADJUSTMENT_LIMIT if kind == "FUNDING_STRESS" else 1 if follower else PRICE_LIMIT
                if (not 0 < abs(shock.magnitude) <= limit
                        or (kind == "CORRELATED_SELLOFF" and shock.magnitude > 0)
                        or shock.spread_multiplier is not None or shock.max_book_levels is not None):
                    raise ValueError("invalid stress magnitude or incompatible instrument assumptions")
        return self

    def fingerprint(self):
        return stable_fingerprint(self.model_dump(mode="json"))


def validate_stress_scenario(config: GeneralizedPortfolioDraft, scenario: GeneralizedPortfolioStressScenario,
                             execution_assumptions: PaperExecutionAssumptions) -> None:
    legs = {leg.identity.stable_key: leg for leg in config.legs}
    partitions = {part.partition_id: part for part in config.partitions}
    if (any(row.market_key not in legs for row in scenario.instrument_shocks)
            or any(row.dex not in {leg.identity.dex for leg in config.legs} for row in scenario.namespace_shocks)
            or any(row.partition_id not in partitions for row in scenario.partition_shocks)):
        raise ValueError("stress target falls outside the captured portfolio")
    end = scenario.onset_frame + scenario.duration_frames
    maximum_lag = max((row.lag_frames for row in scenario.instrument_shocks), default=0)
    if end + maximum_lag > config.clock.frame_count:
        raise ValueError("stress window exceeds the captured modeled clock")
    if scenario.namespace_shocks and not execution_assumptions.modeled:
        raise ValueError("DEX downtime requires MODELED_CROSSING execution")
    last_active = end - (scenario.recovery_profile == "LINEAR_TO_BASELINE")
    active = set(config.clock.frame_times()[scenario.onset_frame:last_active])
    for shock in scenario.instrument_shocks:
        assumptions = legs[shock.market_key].assumptions
        if scenario.scenario_type == "FUNDING_STRESS" and not active.intersection(
                config.clock.funding_times(assumptions.economics.funding_interval_seconds)):
            raise ValueError("funding shock requires an active modeled funding boundary for every target")
        if shock.max_book_levels is not None and shock.max_book_levels >= assumptions.book_levels_per_side:
            raise ValueError("sparse liquidity must remove levels from the captured book")
    if scenario.partition_shocks:
        if config.reporting is None:
            raise ValueError("collateral devaluation requires explicit reporting valuation")
        valued_units = {rate.source_unit for rate in config.reporting.conversions if rate.valuation_at in active}
        if any(partitions[row.partition_id].unit not in valued_units for row in scenario.partition_shocks):
            raise ValueError("collateral devaluation requires a distinct conversion within every shocked partition window")


def partition_multipliers(config, scenario, timestamp):
    if not scenario.partition_shocks:
        return {}
    index, remainder = divmod(timestamp - config.clock.start_at, timedelta(seconds=config.clock.interval_seconds))
    elapsed = index - scenario.onset_frame
    if remainder or not 0 <= elapsed < scenario.duration_frames:
        return {}
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        strength = _shock_strength(scenario, elapsed)
        # Bind repeating recovery ratios to the existing 18-place assumption
        # scale. Financial products retain exact precision at that declared rate.
        return {row.partition_id: (1 + (row.multiplier - 1) * strength).quantize(VALUATION_MULTIPLIER_QUANTUM)
                for row in scenario.partition_shocks if strength}


class ConcentrationTarget(PortfolioEvidence):
    market_key: MarketKey
    signed_reporting_notional: ReportDecimal
    position_base: ReportDecimal


def select_concentration(config, scenario, baseline):
    if scenario.scenario_type != "CONCENTRATION_STRESS":
        return None
    from .generalized_execution import _rates, convert_to_partition

    before = baseline.frames[scenario.onset_frame - 1]
    rates = _rates(config, before.timestamp)
    if rates is None or any(rate is None for rate in rates):
        raise ValueError("concentration selection requires complete comparable pre-shock exposure")
    with localcontext(PORTFOLIO_CAPITAL_CONTEXT):
        candidates = []
        for leg, row, rate in zip(config.legs, before.legs, rates, strict=True):
            position = row.ending.position_base
            native = convert_to_partition(leg.assumptions, position * row.ending.mark_quote, ROUND_UP)[0]
            candidates.append(ConcentrationTarget(market_key=leg.identity.stable_key,
                                                  signed_reporting_notional=native * rate, position_base=position))
        selected = min(candidates, key=lambda row: (-abs(row.signed_reporting_notional), row.market_key))
        if not selected.position_base:
            raise ValueError("concentration shock requires a nonzero modeled position before onset")
        return selected


def _transform_frame(frame, kind, magnitude, strength, precision, shock):
    raw = frame.model_dump()
    market, old = frame.market, frame.perp_context
    mid, mark, oracle, funding = market.mid_price, old.mark_price, old.oracle_price, old.funding_rate
    price_shock = kind in {"CORRELATED_SELLOFF", "LEADER_TRANSMISSION", "PRICE_GAP", "CONCENTRATION_STRESS"}
    liquidity = kind == "LIQUIDITY_SHOCK"
    change = magnitude * strength
    if price_shock or liquidity:
        factor = 1 + change if price_shock else Decimal(1)
        for side, up in (("bids", False), ("asks", True)):
            levels = raw["market"]["book"][side]
            if liquidity and shock.max_book_levels is not None:
                removed = ((len(levels) - shock.max_book_levels) * strength).to_integral_value(rounding=ROUND_CEILING)
                del levels[len(levels) - int(removed):]
            previous = None
            for level in levels:
                _stress_book_level(level, mid=mid, factor=factor, strength=strength,
                    precision=precision, market=market.market, up=up,
                    spread_multiplier=shock.spread_multiplier if liquidity else None,
                    depth_multiplier=magnitude if liquidity else None)
                # A gap can compress adjacent levels below one executable tick.
                # Keep that existing depth farther from touch at valid precision.
                direction = 1 if up else -1
                if previous is not None and direction * (level["price"] - previous) <= 0:
                    level["price"] = normalize_price(previous + direction * price_quantum(previous, precision),
                                                     precision, up=up)
                previous = level["price"]
        bid, ask = (raw["market"]["book"][side][0]["price"] for side in ("bids", "asks"))
        new_mid = (bid + ask) / 2
        raw["market"].update(best_bid=bid, best_ask=ask, mid_price=new_mid)
        ratio = new_mid / mid
        if ratio != 1:
            mark, oracle = (normalize_price(value * ratio, precision) for value in (mark, oracle))
            for name in ("redstone", "kraken", "coingecko"):
                if (value := raw["reference_prices"][name]) is not None:
                    raw["reference_prices"][name] = value * ratio
        mid = new_mid
    elif kind == "FUNDING_STRESS":
        funding += change
    elif kind == "ORACLE_DEGRADATION":
        oracle = normalize_price(oracle * (1 + change), precision)
    elif kind == "REFERENCE_SESSION_MISMATCH":
        # Move the external synthetic references together against the unshifted
        # venue book, mark and oracle during the declared modeled session.
        for name in ("redstone", "kraken", "coingecko"):
            if (value := raw["reference_prices"][name]) is not None:
                raw["reference_prices"][name] = value * (1 + change)

    raw["perp_context"] = build_perp_market_context(
        market=market.market, market_mid=mid, provider_mid_price=mid, mark_price=mark, oracle_price=oracle,
        funding_rate=funding, open_interest_base=old.open_interest_base, premium=(mark - oracle) / oracle,
        updated_at=frame.timestamp, source=old.source, simulated=True, version=frame.sequence,
    )
    return SimulationFrame.model_validate(raw)


def stress_inputs(config: GeneralizedPortfolioDraft, leg: PortfolioInstrumentLeg, inputs: PreparedScenario,
                  scenario: GeneralizedPortfolioStressScenario, selection: ConcentrationTarget | None = None):
    """Regenerate a stressed leg from freshly compiled, captured baseline inputs."""
    dataset = inputs.dataset
    if (dataset.market != leg.identity.stable_key or not dataset.simulated
            or tuple(frame.timestamp for frame in dataset.frames) != config.clock.frame_times()):
        raise ValueError("stress dataset differs from the captured cohort or clock")
    kind = scenario.scenario_type
    onset = scenario.onset_frame
    precision = inputs.strategy.size_precision
    shocks = {row.market_key: row for row in scenario.instrument_shocks}
    shock = shocks.get(dataset.market)
    magnitude = None
    closed = frozenset()
    if shock is not None:
        onset += shock.lag_frames
        magnitude = shock.magnitude
        if kind == "LEADER_TRANSMISSION" and dataset.market != scenario.leader_market_key:
            with localcontext(DECIMAL_CONTEXT):
                magnitude *= shocks[scenario.leader_market_key].magnitude
    if kind == "CONCENTRATION_STRESS":
        if selection is None:
            raise ValueError("concentration stress requires a validated baseline position")
        if selection.market_key == dataset.market:
            sign = -1 if selection.position_base > 0 else 1
            magnitude = scenario.concentration_decline_fraction.copy_sign(Decimal(sign))
    if leg.identity.dex in {row.dex for row in scenario.namespace_shocks}:
        closed = frozenset(range(onset + 1, onset + scenario.duration_frames + 1))
    with localcontext(DECIMAL_CONTEXT):
        frames = list(dataset.frames)
        if magnitude is not None:
            for index in range(onset, onset + scenario.duration_frames):
                strength = _shock_strength(scenario, index - onset)
                if strength:
                    frames[index] = _transform_frame(frames[index], kind, magnitude, strength, precision, shock)
            if tuple(frames) == dataset.frames:
                raise ValueError("instrument shock has no effect at supported scenario precision")
        source = f"{dataset.source}:{STRESS_TRANSFORM_VERSION}:{scenario.fingerprint()}:{dataset.fingerprint}"
        if selection is not None:
            source += f":{stable_fingerprint(selection)}"
        stressed = SimulationDataset(market=dataset.market, source=source, frames=tuple(frames), simulated=True)
    return replace(inputs, dataset=stressed), closed
