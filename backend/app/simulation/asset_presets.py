"""Versioned starting assumptions for existing single-market AMM research."""

from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_DOWN, localcontext
from typing import Literal

from pydantic import Field

from app.amm.asset_policy_contracts import AssetAmmResearchControls, AssetFamily, AssetResearchClassification
from app.amm.models import AmmModel
from app.amm.numeric import quantize_size
from app.market_data.live_models import Evidence

from .generalized_market_profiles import HypotheticalEconomics, ResearchDecimal
from .market_profiles import GeneralizedPrecisionError, price_quantum, validate_price
from .scenarios import ScenarioName
from .scoped_scenario import ScenarioCapital, ScopedScenarioAssumptions


class AssetPresetRequest(Evidence):
    family: AssetFamily
    amm_model: AmmModel
    simulated_reference_price: ResearchDecimal = Field(gt=0, le=10_000_000)
    minimum_order_notional: ResearchDecimal = Field(gt=0, le=2000)
    capital_quote: ScenarioCapital


class AssetResearchPreset(Evidence):
    version: Literal["phase205-v1"] = "phase205-v1"
    classification: AssetResearchClassification
    controls: AssetAmmResearchControls
    scenario: ScenarioName
    scoped_scenario: ScopedScenarioAssumptions
    synthetic_top_depth_quote: ResearchDecimal = Field(gt=0, le=100_000_000)
    economics: HypotheticalEconomics
    assumption_description: str = Field(max_length=220)
    read_only: Literal[True] = True
    authority: Literal["NONE"] = "NONE"


@dataclass(frozen=True)
class PresetTemplate:
    scenario: ScenarioName
    description: str
    movement: str
    distance_bps: int
    quote_levels: int
    book_levels: int
    funding: str = "0"


_GENERIC = PresetTemplate(
    ScenarioName.QUIET, "Small symmetric synthetic reference changes and balanced depth.", "0.5", 75, 2, 2,
)
_TEMPLATES: dict[AssetFamily, PresetTemplate] = {
    "CRYPTO": PresetTemplate(ScenarioName.HIGH_VOLATILITY,
        "Alternating synthetic reference moves with positive hypothetical funding.", "1.25", 90, 3, 4, "0.00015"),
    "EQUITY": PresetTemplate(ScenarioName.FLASH_MOVE,
        "A synthetic downward reference gap and partial recovery. No exchange session or calendar is assumed.",
        "0.65", 100, 2, 3),
    "INDEX": PresetTemplate(ScenarioName.ORACLE_DISLOCATION,
        "A broad synthetic reference divergence. No basket composition is assumed.", "1", 75, 2, 3),
    "COMMODITY": PresetTemplate(ScenarioName.LIQUIDITY_SHOCK,
        "A synthetic depth contraction with negative hypothetical funding.", "1", 110, 2, 2, "-0.00015"),
    "ENERGY": PresetTemplate(ScenarioName.FLASH_MOVE,
        "A larger synthetic reference shock and a sparse two-sided book.", "1.75", 150, 2, 1),
    "FX": PresetTemplate(ScenarioName.MEAN_REVERTING,
        "Small synthetic reversals and positive hypothetical funding. No currency conversion is assumed.",
        "0.12", 35, 2, 3, "0.00005"),
    "RATES": PresetTemplate(ScenarioName.TREND_DOWN,
        "Small synthetic reference changes under the linear perpetual assumption. No rate sensitivity is inferred.",
        "0.08", 30, 2, 2),
    "OTHER": _GENERIC,
    "UNKNOWN": _GENERIC,
}


def build_asset_preset(request: AssetPresetRequest, *, sz_decimals: int) -> AssetResearchPreset:
    """Scale an editable draft to the declared reference, lot size and capital."""
    template = _TEMPLATES[request.family]
    reference, capital, minimum = (
        request.simulated_reference_price, request.capital_quote, request.minimum_order_notional,
    )
    with localcontext(Context(prec=40, rounding=ROUND_DOWN)):
        try:
            valid_price = validate_price(reference, sz_decimals)
        except (ArithmeticError, ValueError):
            valid_price = False
        if not valid_price:
            raise GeneralizedPrecisionError("PRICE_UNREPRESENTABLE")
        if capital <= minimum * template.quote_levels:
            raise GeneralizedPrecisionError("RISK_CAPITAL_INSUFFICIENT")
        levels = template.quote_levels
        lot_notional = reference * Decimal(1).scaleb(-sz_decimals)
        target_notional = max(minimum * 6, lot_notional * 4)
        per_order_budget = min(target_notional, capital / (8 * levels))
        size = quantize_size(min(per_order_budget / reference, Decimal("1000000000") / (4 * levels)), sz_decimals)
        if size <= 0:
            raise GeneralizedPrecisionError("SIZE_UNREPRESENTABLE")
        if reference * size <= minimum:
            raise GeneralizedPrecisionError("ORDER_NOTIONAL_TOO_SMALL")
        liquidity = size * levels * 2
        quote_reserve = min(capital * 3, reference * Decimal("1000000000"))
        grid_spacing_bps = price_quantum(reference, sz_decimals) / reference * 10_000
        distance = max(Decimal(template.distance_bps), grid_spacing_bps * levels * 3)
        if distance > 1250:
            raise GeneralizedPrecisionError("PRICE_UNREPRESENTABLE")
        return AssetResearchPreset(
            classification=AssetResearchClassification(family=request.family),
            controls=AssetAmmResearchControls(
                amm_model=request.amm_model, virtual_base_reserve=quote_reserve / reference,
                virtual_quote_reserve=quote_reserve, levels_per_side=levels,
                max_distance_bps=distance, base_order_size=size, total_liquidity=liquidity,
                concentration_factor=Decimal("8"), concentration_lower_bps=distance / 10,
                concentration_upper_bps=distance * 2, target_inventory_base=Decimal(0),
                soft_inventory_limit_base=liquidity * Decimal("1.5"), hard_inventory_limit_base=liquidity * 2,
                max_inventory_price_skew_bps=Decimal("20"), volatility_spread_strength=Decimal("1"),
                volatility_size_strength=Decimal("0.25"), max_funding_reference_shift_bps=Decimal("5"),
            ),
            scenario=template.scenario,
            scoped_scenario=ScopedScenarioAssumptions(
                capital_quote=capital, movement_multiplier=Decimal(template.movement),
                book_levels_per_side=template.book_levels, funding_rate=Decimal(template.funding),
            ),
            synthetic_top_depth_quote=min(capital * 2, Decimal("100000000")),
            economics=HypotheticalEconomics(
                model="HYPOTHETICAL_LINEAR", maker_fee_bps=Decimal("1"), taker_fee_bps=Decimal("3"),
                funding_interval_seconds=4 if Decimal(template.funding) else None,
            ),
            assumption_description=template.description,
        )
