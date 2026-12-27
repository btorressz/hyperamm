"""Read-only venue observation seam exercised by unsigned local fixtures.

The application never calls this seam. It shares H-B's scope, order and point
status parsers, without placing recovered ownership in its live OrderHistory.
"""
from dataclasses import astuple
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StrictInt

from app.execution.venue_inventory import (
    INVENTORY_MAX_AGE, MAX_OPEN_ORDERS, MAX_STATUS_CHECKS, TESTNET_URL, InventoryError, order_state,
    read_open_orders, terminal_order,
)
from app.risk.authorization import fingerprint
from .contracts import Digest, RecoveryContract
from app.market_data.models import utcnow as now
from .venue_facts import FINAL, OrderEvidence, account_fingerprint

Market = Literal["BTC", "ETH", "SOL"]


class CoreBinding(RecoveryContract):
    asset_index: StrictInt = Field(ge=0, lt=10_000)
    size_decimals: StrictInt = Field(ge=0, le=6)


class InventoryBinding(RecoveryContract):
    """Independent fixture receipt for complete account scope and native metadata."""

    network: Literal["TESTNET"] = "TESTNET"
    account_fingerprint: Digest
    source_fingerprint: Digest
    observed_at: AwareDatetime
    scope_counts: dict[
        Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{0,32}$", max_length=32)],
        Annotated[StrictInt, Field(ge=0, lt=MAX_OPEN_ORDERS)],
    ] = Field(min_length=1, max_length=32)
    core: dict[Market, CoreBinding] = Field(min_length=1, max_length=3)


def _validate_binding(journal, info, address, binding):
    if (getattr(info, "base_url", None) != TESTNET_URL or account_fingerprint(address) != journal.account
            or binding.account_fingerprint != journal.account or "" not in binding.scope_counts
            or sum(binding.scope_counts.values()) >= MAX_OPEN_ORDERS
            or len({item.asset_index for item in binding.core.values()}) != len(binding.core)
            or not 0 <= (now() - binding.observed_at).total_seconds() <= INVENTORY_MAX_AGE):
        raise InventoryError("venue account, source or scope binding is unavailable")


def _match(retained, row):
    order = retained.fact.order
    event = retained.transition
    if ((row.cloid, row.coin, row.side, row.price, row.original)
            != (order.cloid, order.market, order.side, order.price, order.size)
            or (event.venue_order_id is not None and event.venue_order_id != row.oid)
            or row.original - row.remaining < retained.filled):
        raise InventoryError("venue order does not match retained identity or economics")


def reconcile_fixture(journal, info, address, binding):
    """Collect one complete account observation, using the caller's owned worker.

    Caller owns the read transport and its deadline. No network call runs in a
    SQLite transaction. The local lease covers the whole observation, including
    late callbacks and terminal status lookups.
    """
    with journal.lock:
        journal.invalidate_inventory()
        try:
            _reconcile(journal, info, address, InventoryBinding.model_validate(binding))
        except Exception:
            raise InventoryError("venue fixture reconciliation unavailable") from None
        return journal.diagnostics()


def _reconcile(journal, info, address, binding):
    _validate_binding(journal, info, address, binding)
    retained = journal.snapshot()
    for row in retained:
        if row.transition.state == "PREPARED" or (row.transition.state == "CANCELLED" and row.transition.venue_order_id is None):
            continue
        order = row.fact.order
        core = binding.core.get(order.market)
        if (order.source_fingerprint != binding.source_fingerprint or core is None
                or (order.asset_index, order.size_decimals) != (core.asset_index, core.size_decimals)):
            raise InventoryError("venue source or Core metadata changed")
    opened = read_open_orders(info, address, expected_counts=binding.scope_counts)
    by_cloid = {row.cloid: row for row in opened.values() if row.cloid is not None}
    claimed = set()
    terminal_ids = set()
    updates = []
    missing_count = checks = 0
    for old in retained:
        event, order = old.transition, old.fact.order
        row = opened.get(event.venue_order_id) or by_cloid.get(order.cloid)
        if row is not None:
            if event.state in FINAL or event.state == "PREPARED":
                # Contradiction stays external and the intent stays quarantined.
                continue
            _match(old, row)
            if row.oid in claimed:
                raise InventoryError("conflicting venue ownership")
            state = order_state(row, "open")
            filled = row.original - row.remaining
            claimed.add(row.oid)
            unchanged = (filled == old.filled and event.venue_order_id == row.oid
                         and (event.state == "CANCEL_PENDING" or
                              (event.state == state and old.fact.generation == journal.generation)))
            if not unchanged:
                updates.append((event.intent_id, state, "VENUE_ACCOUNT_INVENTORY", row.oid,
                                OrderEvidence(observed_at=binding.observed_at, filled=filled)))
        elif event.state not in FINAL and event.state != "PREPARED":
            if checks >= MAX_STATUS_CHECKS:
                missing_count += 1
                continue
            checks += 1
            result = (info.query_order_by_oid(address, int(event.venue_order_id)) if event.venue_order_id
                      else info.query_order_by_cloid(address, order.cloid))
            try:
                row, raw_status, timestamp = terminal_order(result, address, now())
            except InventoryError:
                missing_count += 1
                continue
            _match(old, row)
            if row.oid in opened or row.oid in terminal_ids:
                raise InventoryError("venue terminal evidence conflicts with inventory")
            terminal_ids.add(row.oid)
            updates.append((event.intent_id, order_state(row, raw_status), "VENUE_ORDER_STATUS", row.oid,
                            OrderEvidence(observed_at=timestamp, filled=row.original - row.remaining)))
    _validate_binding(journal, info, address, binding)
    for update in updates:
        journal.observe(*update)
    unmanaged = opened.keys() - claimed
    journal.record_inventory(
        observed_at=binding.observed_at, source_fingerprint=binding.source_fingerprint,
        scope_fingerprint=fingerprint((binding.scope_counts, binding.core)),
        inventory_fingerprint=fingerprint((binding.account_fingerprint, binding.observed_at,
                                           [astuple(opened[oid]) for oid in sorted(opened)])),
        unmanaged_fingerprint=fingerprint([astuple(opened[oid]) for oid in sorted(unmanaged)]),
        unmanaged_count=len(unmanaged), matched_open_count=len(claimed), missing_count=missing_count,
    )
