"""Capture coordinated portfolio research with fixed source and modeled clocks."""
import argparse
import asyncio
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from fractions import Fraction
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from pytest import MonkeyPatch

from app.api.portfolio_research import router
from app.portfolio_research.generalized_execution_models import AUTHORIZATION_WITNESS_VERSION
from app.recovery.journal import ResearchJournal
from phase207_scoped_compatibility import canonical, compatibility_fixture
from phase2101_portfolio_compatibility import prepared_draft

PREFIX = "/portfolio-research/generalized"


def run_input(preview):
    return {"config": preview["config"], "expected": preview["binding"], "evaluated_at": preview["evaluated_at"]}


async def submitted(fixture, action, payload):
    response = await fixture.client.post(PREFIX + action, json=payload)
    assert response.is_success, response.text[:1500]
    assert response.headers["cache-control"] == "no-store"
    return response


async def capture(fixture):
    fixture.app.include_router(router)
    draft = await prepared_draft(fixture)
    draft["clock"].update(frame_count=20, valuation_stride_frames=3)
    draft["partitions"][0]["reservation_capacity"] = "5000"
    start = datetime.fromisoformat(draft["clock"]["start_at"])
    rate, = draft["reporting"]["conversions"]
    draft["reporting"]["conversions"] = [
        rate | {"valuation_at": (start + timedelta(seconds=2 * index)).astimezone(UTC).isoformat()}
        for index in (*range(0, 20, 3), 19)
    ]
    for leg in draft["legs"]:
        settings = leg["assumptions"]
        settings.update(scenario="POSITIVE_FUNDING_STRESS", movement_multiplier="3", funding_rate="0.0003")
        settings["economics"]["funding_interval_seconds"] = 4
        settings["controls"]["max_distance_bps"] = "25"
    before = tuple(fixture.provider.calls)
    preview = (await submitted(fixture, "/preview", draft)).json()
    fixture.clock.advance(1)
    request = run_input(preview)
    first = await submitted(fixture, "/run", request)
    result = first.json()
    job = first.headers["X-Research-Job-Id"]
    checked = await fixture.client.get(f"/research-jobs/{job}/result")
    body = checked.json()
    assert checked.is_success and body["result"] == result
    assert body["job"]["receipt"]["result_fingerprint"] == result["result_fingerprint"]
    assert body["job"]["receipt"]["source_fingerprint"] == preview["binding"]["preview_fingerprint"]
    assert tuple(fixture.provider.calls) == before
    assert result["preview"] == preview
    assert Fraction(preview["initial_capital"]["exact_complete_total"]) == 150000
    execution = result["execution"]
    pnl, fills, fees, funding = Fraction(0), 0, Fraction(0), Fraction(0)
    gross_notional, signed_notional = Fraction(0), Fraction(0)
    denied = {
        (frame["timestamp"], leg["market_key"], side, level, Fraction(price), Fraction(size))
        for frame in execution["frames"] for leg in frame["legs"] for decision in leg["decisions"]
        if decision["reason"] == "RESERVATION_CAPACITY"
        for side, level, price, size in (decision["quote"],)
    }
    assert denied and all(market.endswith("::ETH") for _, market, *_ in denied)
    for leg in execution["legs"]:
        simulation = leg["simulation"]
        vault = simulation["vault"]
        fee = sum((Fraction(event["fee_delta_quote"]) for event in simulation["accounting_ledger"]), Fraction(0))
        fund = sum((Fraction(event["funding_delta_quote"]) for event in simulation["accounting_ledger"]), Fraction(0))
        expected = Fraction(vault["realized_pnl_quote"]) + Fraction(vault["unrealized_pnl_quote"]) - fee + fund
        assert abs(Fraction(vault["net_pnl_quote"]) - expected) <= Fraction(1, 10**23)
        assert fee == Fraction(vault["fees_quote"]) and fund == Fraction(vault["funding_quote"])
        assert Fraction(vault["equity_quote"]) == Fraction(vault["initial_equity_quote"]) + Fraction(vault["net_pnl_quote"])
        fills += len(simulation["fills"])
        fees += fee
        funding += abs(fund)
        rate = 2500 if leg["identity"]["dex"] else 1
        exact = Fraction(vault["net_pnl_quote"]) * 10**18 / rate
        pnl += Fraction(exact.numerator // exact.denominator, 10**18) * rate
        notional = Fraction(vault["position_base"]) * Fraction(vault["mark_price"])
        signed_notional += notional
        gross_notional += abs(notional)
        assert all((order["created_at"], order["market"], order["side"], order["level_index"],
                    Fraction(order["price"]), Fraction(order["size"])) not in denied for order in simulation["orders"])
    assert fills > 0 and fees > 0 and funding > 0
    assert Fraction(execution["pnl"]["exact_complete_total"]) == pnl
    assert Fraction(execution["equity"]["exact_complete_total"]) == 150000 + pnl
    assert Fraction(execution["exposure"]["gross"]["exact_complete_total"]) == gross_notional
    assert Fraction(execution["exposure"]["signed"]["exact_complete_total"]) == signed_notional
    reordered = {**request, "config": {**request["config"], **{
        key: list(reversed(request["config"][key])) for key in ("legs", "partitions", "allocations")
    }}}
    assert first.content == (await submitted(fixture, "/run", reordered)).content
    altered = await fixture.client.post(PREFIX + "/run", json=request | {"result": result["result_fingerprint"]})
    assert altered.status_code == 422
    fixture.clock.now = datetime.fromisoformat(preview["valid_until"])
    expired = await fixture.client.post(PREFIX + "/run", json=request)
    assert expired.status_code == 409
    assert (await fixture.client.get(f"/research-jobs/{job}/result")).json() == body
    return {"execution": result, "receipt": body["job"]["receipt"], "job": job,
            "rejections": {"forged": altered.json(), "expired": expired.json()}}


async def run_capture():
    with TemporaryDirectory(prefix=".phase212-", dir=Path.cwd()) as directory, MonkeyPatch.context() as patch:
        async with compatibility_fixture(patch, Path(directory)) as (fixture, _):
            output = await capture(fixture)
        with ResearchJournal(directory) as reopened:
            event, body = reopened.lookup(output["job"])
            assert event.state == "COMPLETED" and body["result"] == output["execution"]
        return output


def verify_frozen_financial_capture(frozen, candidate):
    """Require identical prior fields except identities that bind the new witness bytes."""
    original, checked = deepcopy(frozen), deepcopy(candidate)
    execution = checked["execution"]["execution"]
    assert execution.pop("authorization_witness_version") == AUTHORIZATION_WITNESS_VERSION
    assert execution.pop("supervisor_recommendations")
    for frame in execution["frames"]:
        for leg in frame["legs"]:
            assert leg.pop("authorization_witness")
    for capture in (original, checked):
        capture["execution"].pop("result_fingerprint")
        for field in ("request_fingerprint", "result_fingerprint", "canonical_body_sha256", "receipt_id", "receipt_size_bytes"):
            capture["receipt"].pop(field)
    assert canonical(original) == canonical(checked), "prior coordinated portfolio fields changed"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-frozen", type=Path)
    args = parser.parse_args()
    captured = asyncio.run(run_capture())
    if args.check_frozen is not None:
        verify_frozen_financial_capture(json.loads(args.check_frozen.read_bytes()), captured)
    sys.stdout.buffer.write(canonical(captured) + b"\n")
