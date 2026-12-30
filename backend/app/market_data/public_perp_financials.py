"""Financial field policy for qualified Hyperliquid public perpetual responses."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from typing import Literal

from pydantic import computed_field

from app.accounting.config import bounded_exact_decimal
from app.risk.market_risk_engine import RISK_CONTEXT
from app.simulation.models import stable_fingerprint

from .live_models import Evidence
from .market_universe_contracts import FailureCode, MarketInstrumentIdentity, UtcDatetime
from .market_universe_scopes import Fingerprint

HYPERLIQUID_INTERVAL_SECONDS = 3600
HYPERLIQUID_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
HOURLY_FUNDING_CAP = Decimal("0.005")
QUOTE_UNIT_FIELDS = ("quoteUnit", "markQuoteUnit", "prevDayQuoteUnit", "oracleQuoteUnit", "midQuoteUnit")
MAX_BOOK_AGE = timedelta(seconds=10)
MAX_BOOK_LEVELS = 20  # Documented public l2Book depth per side.
BOOK_FIELDS = ("best_bid", "best_ask", "bid_size", "ask_size", "midpoint", "spread", "spread_bps")

BookStatus = Literal["CURRENT", "STALE", "UNAVAILABLE", "UNSUPPORTED", "INVALID", "ERROR"]
BookReason = FailureCode | Literal[
    "CAPACITY", "NOT_LISTED", "MARKET_RESTRICTED", "BOOK_CURRENT", "BOOK_NOT_REQUESTED", "BOOK_SIDE_MISSING",
    "BOOK_EVENT_TIME_MISSING", "BOOK_EVENT_TIME_INVALID", "BOOK_STALE", "BOOK_CROSSED",
    "BOOK_UNORDERED", "QUOTE_UNIT_MISMATCH",
]


class TopOfBookObservation(Evidence):
    """Selected public book evidence tied to the enclosing scoped market binding."""

    status: BookStatus
    reason: BookReason
    source: Literal["HYPERLIQUID_INFO_L2_BOOK"] = "HYPERLIQUID_INFO_L2_BOOK"
    price_unit: Literal["PROVIDER_QUOTE_PER_BASE"] = "PROVIDER_QUOTE_PER_BASE"
    size_unit: Literal["BASE"] = "BASE"
    observed_at: UtcDatetime | None = None
    provider_event_at: UtcDatetime | None = None
    valid_until: UtcDatetime | None = None
    observation_fingerprint: Fingerprint | None = None
    best_bid: str | None = None
    best_ask: str | None = None
    bid_size: str | None = None
    ask_size: str | None = None
    midpoint: str | None = None
    spread: str | None = None
    spread_bps: str | None = None
    read_only: Literal[True] = True
    authority: Literal["NONE"] = "NONE"
    execution_eligible: Literal[False] = False
    limitations: tuple[str, ...] = (
        "Top-of-book prices and midpoint are indicative public observations.",
        "Book and context use separate acquisitions and observation clocks.",
    )

    @computed_field
    @property
    def field_status(self) -> dict[str, BookStatus]:
        missing: BookStatus = "UNAVAILABLE" if self.status == "CURRENT" else self.status
        return {field: "CURRENT" if getattr(self, field) is not None else missing for field in BOOK_FIELDS}

    def at(self, now: datetime) -> TopOfBookObservation:
        if (self.observed_at is not None and self.valid_until is not None
                and not self.observed_at <= now < self.valid_until):
            return TopOfBookObservation(status="STALE", reason="BOOK_STALE", observed_at=self.observed_at,
                                        provider_event_at=self.provider_event_at, valid_until=self.valid_until)
        return self


def provider_event_time(value):
    """Decode an exact, bounded Hyperliquid epoch-millisecond timestamp."""
    if type(value) is not int or not 0 < value <= 253402300799999:
        raise ValueError("invalid provider timestamp")
    return HYPERLIQUID_EPOCH + timedelta(milliseconds=value)


def public_decimal(raw):
    # Decimal accepts coefficient tuples and lists, which are not numeric fields on the wire.
    if type(raw) not in (Decimal, str, int):
        raise ValueError("public financial fields require an exact scalar")
    return bounded_exact_decimal(raw)


def hourly_funding_rate(raw):
    """Normalize a signed fraction for one official hourly interval."""
    rate = public_decimal(raw)
    if rate.copy_abs() > HOURLY_FUNDING_CAP:
        raise ValueError("funding outside supported hourly bounds")
    return rate


def public_price(raw):
    price = public_decimal(raw)
    if price <= 0:
        raise ValueError("price must be positive")
    return price


def has_quote_unit_claim(row):
    # The documented public response has no denomination tags to authenticate.
    return any(field in row for field in QUOTE_UNIT_FIELDS)


def collateral_matches(raw, expected_index):
    if "collateralToken" not in raw:
        return expected_index is None
    index = raw["collateralToken"]
    return type(index) is int and index == expected_index


def context_binding(record):
    return (record.identity, record.source_coin, record.universe_index, record.sz_decimals, record.listed)


def context_row_error(row, record):
    if not isinstance(row, dict):
        return "INVALID_DATA"
    identity = record.identity
    if row.get("network", identity.network) != identity.network:
        return "NETWORK_MISMATCH"
    index = row.get("universeIndex", record.universe_index)
    if (row.get("coin", record.source_coin) != record.source_coin or row.get("dex", identity.dex) != identity.dex
            or type(index) is not int or index != record.universe_index):
        return "NAMESPACE_CONFLICT"
    return None


def _book_level(level):
    price = public_price(level.get("px"))
    size = public_decimal(level.get("sz"))
    if size <= 0:
        raise ValueError("book size must be positive")
    return price, size


def normalize_top_of_book(raw, identity: MarketInstrumentIdentity, observed_at: datetime,
                          evidence_expires_at: datetime) -> TopOfBookObservation:
    """Validate depth before selecting the best levels, with an independent book clock."""
    received = {"observed_at": observed_at}
    if not isinstance(raw, dict):
        return TopOfBookObservation(status="INVALID", reason="INVALID_DATA", **received)
    if raw.get("network", identity.network) != identity.network:
        return TopOfBookObservation(status="INVALID", reason="NETWORK_MISMATCH", **received)
    if raw.get("coin") != identity.exchange_coin or raw.get("dex", identity.dex) != identity.dex:
        return TopOfBookObservation(status="INVALID", reason="NAMESPACE_CONFLICT", **received)
    if "time" not in raw:
        return TopOfBookObservation(status="UNAVAILABLE", reason="BOOK_EVENT_TIME_MISSING", **received)
    try:
        event_at = provider_event_time(raw["time"])
    except ValueError:
        return TopOfBookObservation(status="INVALID", reason="BOOK_EVENT_TIME_INVALID", **received)
    if event_at > observed_at:
        return TopOfBookObservation(status="INVALID", reason="BOOK_EVENT_TIME_INVALID", **received)
    valid_until = (evidence_expires_at if evidence_expires_at - event_at <= MAX_BOOK_AGE
                   else event_at + MAX_BOOK_AGE)
    evidence = {**received, "provider_event_at": event_at, "valid_until": valid_until}
    if observed_at >= valid_until:
        return TopOfBookObservation(status="STALE", reason="BOOK_STALE", **evidence)

    sides = raw.get("levels")
    if (not isinstance(sides, list) or len(sides) != 2
            or any(not isinstance(side, list) or len(side) > MAX_BOOK_LEVELS for side in sides)):
        return TopOfBookObservation(status="INVALID", reason="INVALID_DATA", **received)
    if any(not isinstance(level, dict) for side in sides for level in side):
        return TopOfBookObservation(status="INVALID", reason="INVALID_DATA", **received)
    if has_quote_unit_claim(raw) or any(has_quote_unit_claim(level) for side in sides for level in side):
        return TopOfBookObservation(status="UNSUPPORTED", reason="QUOTE_UNIT_MISMATCH", **received)
    try:
        bids, asks = (tuple(_book_level(level) for level in side) for side in sides)
    except ValueError:
        return TopOfBookObservation(status="INVALID", reason="INVALID_DATA", **received)
    if (any(left[0] <= right[0] for left, right in zip(bids, bids[1:]))
            or any(left[0] >= right[0] for left, right in zip(asks, asks[1:]))):
        return TopOfBookObservation(status="INVALID", reason="BOOK_UNORDERED", **received)

    values = {}
    if bids:
        values["best_bid"], values["bid_size"] = bids[0]
    if asks:
        values["best_ask"], values["ask_size"] = asks[0]
    if bids and asks:
        bid, ask = bids[0][0], asks[0][0]
        if bid >= ask:
            return TopOfBookObservation(status="INVALID", reason="BOOK_CROSSED", **received)
        with localcontext(RISK_CONTEXT):
            values["midpoint"] = (bid + ask) / 2
            values["spread"] = ask - bid
            values["spread_bps"] = values["spread"] / values["midpoint"] * 10_000
    status, reason = ("CURRENT", "BOOK_CURRENT") if bids and asks else ("UNAVAILABLE", "BOOK_SIDE_MISSING")
    book = TopOfBookObservation(status=status, reason=reason, **evidence,
                                **{name: format(value, "f") for name, value in values.items()})
    if not values:
        return book
    fingerprint = stable_fingerprint({
        "identity": identity,
        **book.model_dump(mode="json", exclude={"observation_fingerprint"}),
    })
    return book.model_copy(update={"observation_fingerprint": fingerprint})
