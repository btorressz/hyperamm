"""Check that quantified coverage stops at its own limits and preserves missing denominators."""
import json

import pytest

from phase207_market_coverage import options, run


@pytest.mark.parametrize(("limit", "value", "reason"), [
    ("--request-limit", "2", "REQUEST_LIMIT"),
    ("--total-weight-limit", "40", "TOTAL_WEIGHT_LIMIT"),
])
async def test_fixture_preserves_partial_coverage_and_drains(limit, value, reason, tmp_path):
    rows = tmp_path / "rows.jsonl"
    report = await run(options([
        "--output", str(tmp_path / "coverage.json"), "--market-rows", str(rows), "--all-namespaces",
        "--sample-size", "0", limit, value,
    ]))

    assert report["stop_reason"] == reason
    assert report["provider"]["actual_requests"] == 2
    assert report["provider"]["total_send_weight"] == report["provider"]["peak_rolling_weight"] == 40
    assert report["provider"]["active"] == report["provider"]["waiting"] == 0
    assert report["counts"]["namespace_qualified"] == 1
    assert report["counts"]["namespace_unavailable"] == 1
    assert report["counts"]["namespace_not_attempted"] == 4
    assert report["coverage"]["instrument_discovery"]["denominator"] is None
    assert report["coverage"]["observations"]["denominator"] == 0
    markets = [json.loads(line) for line in rows.read_text().splitlines()]
    assert len(markets) == len({market["canonical_identity"] for market in markets}) == 3
    assert {market["trading_state"] for market in markets} == {"UNKNOWN", "DELISTED", "PAUSED"}
    assert all(market["capability_decisions"]["OPERATIONAL_ELIGIBLE"]["status"] == "RESTRICTED" for market in markets)
