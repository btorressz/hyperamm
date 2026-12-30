"""Explicit hypothetical assumptions for a scoped PAPER scenario."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, StrictInt

from app.accounting.config import bounded_exact_decimal
from app.market_data.live_models import Evidence

ScenarioDecimal = Annotated[
    Decimal, BeforeValidator(bounded_exact_decimal), Field(max_digits=20, decimal_places=12),
]
ScenarioCapital = Annotated[ScenarioDecimal, Field(gt=0, le=100_000_000)]


class ScopedScenarioAssumptions(Evidence):
    version: Literal["phase204-v1"] = "phase204-v1"
    capital_quote: ScenarioCapital
    movement_multiplier: ScenarioDecimal = Field(default=Decimal("1"), gt=0, le=3)
    book_levels_per_side: StrictInt = Field(default=5, ge=1, le=5)
    funding_rate: ScenarioDecimal = Field(default=Decimal(0), ge=Decimal("-0.01"), le=Decimal("0.01"))
