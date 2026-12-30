"""Exact quote metadata omitted by the portfolio's compact economics ladder."""
from decimal import Decimal
import re
from typing import get_args

from app.amm.models import QuoteLevel
from app.risk.authorization import fingerprint


# This order is part of the witness version. Side, price, size and level are
# already retained with each quote, and the immutable leg configuration supplies its curve.
_COLUMNS = (
    "distance_bps", "state", "neutral_price", "neutral_size", "inventory_intent", "inventory_effect",
    "pre_market_adaptation_price", "pre_market_adaptation_size", "market_spread_multiplier", "market_size_multiplier",
    "volatility_effect", "imbalance_effect", "market_fair_value", "perp_reference_price", "inventory_adjusted_price",
    "pre_agent_price", "pre_agent_size", "agent_spread_multiplier", "agent_size_multiplier", "agent_regime",
    "agent_toxic_flow_state", "agent_execution_quality_state", "agent_version", "pre_risk_price", "pre_risk_size",
    "risk_spread_multiplier", "risk_size_multiplier", "risk_state", "authorization_fingerprint",
)
_ECONOMICS_FIELDS = {"side", "level_index", "price", "size", "source_model"}
_DECIMAL_COLUMNS = {
    name for name, field in QuoteLevel.model_fields.items()
    if field.annotation is Decimal or Decimal in get_args(field.annotation)
}
_PLAIN_DECIMAL = re.compile(r"-?\d{1,80}(?:\.\d{1,80})?\Z", re.ASCII)


def quote_metadata_columns(quotes):
    if not quotes:
        return ()
    if set(QuoteLevel.model_fields) != set(_COLUMNS) | _ECONOMICS_FIELDS:
        raise ValueError("portfolio quote witness version does not match the quote schema")
    rows = tuple(quote.model_dump(mode="python") for quote in quotes)
    columns, repeated = [], {}
    for name in _COLUMNS:
        values = tuple(format(row[name], "f") if isinstance(row[name], Decimal) else row[name] for row in rows)
        column = values[0] if all(value == values[0] for value in values) else values
        # A negative integer references an earlier column, counted from one.
        # This preserves repeated price and size inputs exactly across transformations.
        if isinstance(column, tuple) or (isinstance(column, str) and len(column) > 3):
            earlier = repeated.get(column)
            if earlier is None:
                repeated[column] = -len(columns) - 1
            else:
                column = earlier
        columns.append(column)
    return tuple(columns)


def verify_authorized_quote_witness(detail, amm_model):
    witness = detail.authorization_witness
    if witness is None:
        return
    quotes = detail.authorized_quotes
    columns = witness.authorized_metadata
    if len(columns) != (len(_COLUMNS) if quotes else 0):
        raise ValueError("portfolio authorization quote witness has invalid dimensions")

    resolved = []
    for name, column in zip(_COLUMNS, columns):
        if isinstance(column, int) and column < 0:
            target = -column - 1
            if target >= len(resolved):
                raise ValueError("portfolio authorization quote witness has an invalid column reference")
            column = resolved[target]
        if isinstance(column, tuple):
            if len(column) != len(quotes) or all(value == column[0] for value in column):
                raise ValueError("portfolio authorization quote witness has invalid dimensions")
            values = column
        else:
            values = (column,)
        if name in _DECIMAL_COLUMNS and any(
            value is not None and (not isinstance(value, str) or not _PLAIN_DECIMAL.fullmatch(value)) for value in values
        ):
            raise ValueError("portfolio authorization quote witness has invalid decimal metadata")
        resolved.append(column)

    reconstructed = tuple(
        QuoteLevel(side=side, level_index=level, price=price, size=size, source_model=amm_model, **{
            name: column[index] if isinstance(column, tuple) else column
            for name, column in zip(_COLUMNS, resolved)
        })
        for index, (side, level, price, size) in enumerate(quotes)
    )
    if (quote_metadata_columns(reconstructed) != columns
            or fingerprint(reconstructed) != detail.quote_authorization.quote_fingerprint):
        raise ValueError("portfolio authorization quote witness does not reconcile")
    return reconstructed
