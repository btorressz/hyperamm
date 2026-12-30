"""Pure capital reconciliation. This does not place, reserve or authorize orders."""
from __future__ import annotations

from decimal import Decimal, localcontext
from typing import Collection, Iterable

from app.simulation.market_profiles import MARKETS
from .config import exact_portfolio_decimal


def allocation_totals(total_equity: Decimal, amounts: Iterable[tuple[str, Decimal]]) -> tuple[Decimal, Decimal]:
    return reconcile_allocation_amounts(total_equity, amounts, MARKETS)


def reconcile_allocation_amounts(
    total_equity: Decimal, amounts: Iterable[tuple[str, Decimal]], allowed_markets: Collection[str]
) -> tuple[Decimal, Decimal]:
    """Apply the same exact reconciliation to one prequalified capital budget."""
    total_equity = exact_portfolio_decimal(total_equity)
    if total_equity <= 0:
        raise ValueError("portfolio budget must be strictly positive")
    with localcontext() as ctx:
        ctx.prec = 80
        return _reconcile(total_equity, amounts, allowed_markets)


def _reconcile(
    total_equity: Decimal, amounts: Iterable[tuple[str, Decimal]], allowed_markets: Collection[str]
) -> tuple[Decimal, Decimal]:
    seen: set[str] = set()
    allocated = Decimal("0")
    for market, amount in amounts:
        if market not in allowed_markets or market in seen:
            raise ValueError("portfolio allocation contains an unsupported or repeated market")
        seen.add(market)
        amount = exact_portfolio_decimal(amount)
        if not amount.is_finite() or amount <= 0:
            raise ValueError("portfolio allocation must be strictly positive")
        allocated += amount
        if allocated > total_equity:
            raise ValueError("portfolio allocations exceed the shared hypothetical capital budget")
    if not seen:
        raise ValueError("portfolio allocation requires at least one supported market")
    return allocated, total_equity - allocated
