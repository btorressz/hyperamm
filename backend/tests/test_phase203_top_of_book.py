from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.market_data.market_universe_contracts import MarketInstrumentIdentity
from app.market_data.public_perp_financials import (
    BOOK_FIELDS, MAX_BOOK_AGE, MAX_BOOK_LEVELS, TopOfBookObservation, normalize_top_of_book,
)

RECEIVED = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)
EVENT = RECEIVED - timedelta(milliseconds=300)
EXPIRES = RECEIVED + timedelta(seconds=60)


def identity(dex="xyz", network="MAINNET"):
    return MarketInstrumentIdentity(network=network, instrument_type="HIP3_PERP" if dex else "CORE_PERP",
                                    dex=dex, instrument_name="BTC")


def raw_book(market=None):
    market = market or identity()
    return {"coin": market.exchange_coin, "time": int(EVENT.timestamp() * 1000), "levels": [
        [{"px": "9.99", "sz": "2.5"}, {"px": "9.50", "sz": "1"}],
        [{"px": "10.01", "sz": "3.25"}, {"px": "10.50", "sz": "2"}],
    ]}


@pytest.mark.parametrize("market", [identity(), identity(""), identity("xyz", "TESTNET")])
def test_book_top_prices_and_sizes_use_provider_units_and_exact_decimals(market):
    book = normalize_top_of_book(raw_book(market), market, RECEIVED, EXPIRES)
    assert book.status == "CURRENT"
    assert set(book.field_status.values()) == {"CURRENT"}
    assert tuple(map(Decimal, (book.best_bid, book.best_ask, book.bid_size, book.ask_size))) == (
        Decimal("9.99"), Decimal("10.01"), Decimal("2.5"), Decimal("3.25"))
    assert tuple(map(Decimal, (book.midpoint, book.spread, book.spread_bps))) == (
        Decimal("10.00"), Decimal("0.02"), Decimal("20"))
    assert (book.price_unit, book.size_unit) == ("PROVIDER_QUOTE_PER_BASE", "BASE")
    assert (book.observed_at, book.provider_event_at, book.valid_until) == (
        RECEIVED, EVENT, EVENT + MAX_BOOK_AGE)
    assert book.read_only and not book.execution_eligible and book.authority == "NONE"
    assert len(book.observation_fingerprint) == 64
    assert book == normalize_top_of_book(raw_book(market), market, RECEIVED, EXPIRES)


def test_book_fingerprint_is_network_and_namespace_bound():
    markets = [identity(), identity(""), identity("other"), identity("xyz", "TESTNET")]
    fingerprints = {
        normalize_top_of_book(raw_book(market), market, RECEIVED, EXPIRES).observation_fingerprint
        for market in markets
    }
    assert len(fingerprints) == len(markets)


@pytest.mark.parametrize("missing_sides", [(0, 1), (0,), (1,)])
def test_book_missing_sides_have_no_fabricated_prices(missing_sides):
    raw = raw_book()
    for side in missing_sides:
        raw["levels"][side] = []
    book = normalize_top_of_book(raw, identity(), RECEIVED, EXPIRES)
    assert (book.status, book.reason) == ("UNAVAILABLE", "BOOK_SIDE_MISSING")
    for side, price, size in [(0, "best_bid", "bid_size"), (1, "best_ask", "ask_size")]:
        assert (getattr(book, price) is None) == (side in missing_sides)
        assert (getattr(book, size) is None) == (side in missing_sides)
        assert book.field_status[price] == ("UNAVAILABLE" if side in missing_sides else "CURRENT")
    assert book.midpoint is None and book.spread is None and book.spread_bps is None


@pytest.mark.parametrize("key,value", [
    ("px", "0"), ("px", "-1"), ("px", "NaN"), ("px", 1.1),
    ("sz", "0"), ("sz", "-1"), ("sz", "Infinity"), ("sz", True), ("sz", [0, [1], 0]),
])
def test_invalid_book_depth_is_withheld_even_beyond_top_level(key, value):
    raw = raw_book()
    raw["levels"][1][1][key] = value
    book = normalize_top_of_book(raw, identity(), RECEIVED, EXPIRES)
    assert (book.status, book.reason) == ("INVALID", "INVALID_DATA")
    assert all(getattr(book, field) is None for field in BOOK_FIELDS)
    assert book.observation_fingerprint is None


@pytest.mark.parametrize("side,levels,reason", [
    (0, [{"px": "10.01", "sz": "1"}], "BOOK_CROSSED"),
    (0, [{"px": "10.02", "sz": "1"}], "BOOK_CROSSED"),
    (0, [{"px": "9.50", "sz": "1"}, {"px": "9.99", "sz": "1"}], "BOOK_UNORDERED"),
    (1, [{"px": "10.02", "sz": "1"}] * 2, "BOOK_UNORDERED"),
    (1, [{"px": "10.50", "sz": "1"}, {"px": "10.01", "sz": "1"}], "BOOK_UNORDERED"),
    (0, [{"px": "9.99", "sz": "1"}] * (MAX_BOOK_LEVELS + 1), "INVALID_DATA"),
    (1, None, "INVALID_DATA"),
])
def test_book_order_crossing_shape_and_depth(side, levels, reason):
    raw = raw_book()
    raw["levels"][side] = levels
    book = normalize_top_of_book(raw, identity(), RECEIVED, EXPIRES)
    assert (book.status, book.reason) == ("INVALID", reason)
    assert all(getattr(book, field) is None for field in BOOK_FIELDS)


@pytest.mark.parametrize("key,value,status,reason", [
    ("coin", "BTC", "INVALID", "NAMESPACE_CONFLICT"),
    ("dex", "other", "INVALID", "NAMESPACE_CONFLICT"),
    ("network", "TESTNET", "INVALID", "NETWORK_MISMATCH"),
    ("quoteUnit", "USD", "UNSUPPORTED", "QUOTE_UNIT_MISMATCH"),
    ("time", None, "INVALID", "BOOK_EVENT_TIME_INVALID"),
    ("time", True, "INVALID", "BOOK_EVENT_TIME_INVALID"),
    ("time", "1798632000000", "INVALID", "BOOK_EVENT_TIME_INVALID"),
    ("time", 253402300800000, "INVALID", "BOOK_EVENT_TIME_INVALID"),
    ("time", int(RECEIVED.timestamp() * 1000) + 1, "INVALID", "BOOK_EVENT_TIME_INVALID"),
    ("time", int((RECEIVED - MAX_BOOK_AGE).timestamp() * 1000), "STALE", "BOOK_STALE"),
])
def test_book_provenance_and_event_time_failure(key, value, status, reason):
    raw = raw_book()
    raw[key] = value
    book = normalize_top_of_book(raw, identity(), RECEIVED, EXPIRES)
    assert (book.status, book.reason) == (status, reason)
    assert all(getattr(book, field) is None for field in BOOK_FIELDS)


def test_book_missing_event_time_does_not_claim_freshness():
    raw = raw_book()
    del raw["time"]
    book = normalize_top_of_book(raw, identity(), RECEIVED, EXPIRES)
    assert (book.status, book.reason) == ("UNAVAILABLE", "BOOK_EVENT_TIME_MISSING")
    assert book.observed_at == RECEIVED and book.provider_event_at is None
    assert book.valid_until is None and book.midpoint is None


def test_book_rechecks_freshness_at_evidence_deadline_without_mutating_capture():
    deadline = RECEIVED + timedelta(seconds=1)
    book = normalize_top_of_book(raw_book(), identity(), RECEIVED, deadline)
    assert book.at(RECEIVED) is book
    stale = book.at(deadline)
    assert (stale.status, stale.valid_until) == ("STALE", deadline)
    assert book.midpoint is not None and all(getattr(stale, field) is None for field in BOOK_FIELDS)
    assert stale.observation_fingerprint is None
    assert set(stale.field_status.values()) == {"STALE"}


def test_provider_error_carries_independent_quality_without_market_values():
    book = TopOfBookObservation(status="ERROR", reason="RATE_LIMITED")
    assert set(book.field_status.values()) == {"ERROR"}
    assert book.observed_at is None and book.valid_until is None and book.midpoint is None
