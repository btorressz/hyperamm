"""Capture a durable, coordinated funding and collateral comparison on fixed inputs.

From backend: PYTHONPATH=.:tests python tests/phase2134_portfolio_compatibility.py
"""
import asyncio
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from pytest import MonkeyPatch

from app.api.portfolio_research import router
from app.recovery.journal import ResearchJournal
from phase207_scoped_compatibility import canonical, compatibility_fixture
from phase2101_portfolio_compatibility import prepared_draft
from phase212_portfolio_compatibility import PREFIX, run_input, submitted


async def stress_request(fixture):
    draft = await prepared_draft(fixture)
    draft["clock"].update(frame_count=20, valuation_stride_frames=1)
    draft["partitions"][0]["reservation_capacity"] = "5000"
    start = datetime.fromisoformat(draft["clock"]["start_at"])
    rate, = draft["reporting"]["conversions"]
    draft["reporting"]["conversions"] = [
        rate | {"valuation_at": (start + timedelta(seconds=2 * i)).isoformat()}
        for i in (0, 4, 8, 12, 16, 19)
    ]
    for index, leg in enumerate(draft["legs"]):
        assumptions = leg["assumptions"]
        assumptions.update(scenario="POSITIVE_FUNDING_STRESS", movement_multiplier="3",
                           funding_rate="0.0003", trace_max_points=20)
        assumptions["economics"]["funding_interval_seconds"] = (4, 6, 8)[index]
        assumptions["controls"]["max_distance_bps"] = "25"
    preview = (await submitted(fixture, "/preview", draft)).json()
    return {"portfolio": run_input(preview), "scenario": {
        "scenario_type": "FUNDING_STRESS", "onset_frame": 6, "duration_frames": 14,
        "instrument_shocks": [
            {"market_key": f"HYPERLIQUID:MAINNET:{suffix}", "magnitude": magnitude} for suffix, magnitude in
            (("CORE_PERP::BTC", "0.0009"), ("CORE_PERP::ETH", "-0.0009"), ("HIP3_PERP:xyz:BTC", "-0.0005"))
        ],
        "partition_shocks": [{"partition_id": "hip", "multiplier": "0.8"}],
    }}


async def capture(fixture):
    fixture.app.include_router(router)
    request = await stress_request(fixture)
    calls = tuple(fixture.provider.calls)
    response = await submitted(fixture, "/stress", request)
    result = response.json()
    job_id = response.headers["X-Research-Job-Id"]
    jobs_path = "/research-jobs/" + job_id + "/result"
    archived = (await fixture.client.get(jobs_path)).json()
    assert archived["result"] == result and archived["job"]["state"] == "COMPLETED"
    assert result["pre_stress_frames"] == 6
    assert result["baseline"]["datasets"] != result["stressed"]["datasets"]
    assert Fraction(result["preview"]["initial_capital"]["exact_complete_total"]) == 150_000
    baseline, stressed = (result[arm]["execution"] for arm in ("baseline", "stressed"))
    assert baseline["authorization_witness_version"] == stressed["authorization_witness_version"]
    assert baseline["frames"][:6] == stressed["frames"][:6]
    assert baseline["funding"] != stressed["funding"]
    assert any(item["simulation"]["fills"] for item in baseline["legs"])
    for execution in (baseline, stressed):
        for leg in execution["legs"]:
            simulation = leg["simulation"]
            for ledger_field, vault_field in (("funding_delta_quote", "funding_quote"), ("fee_delta_quote", "fees_quote")):
                assert sum(Fraction(row[ledger_field]) for row in simulation["accounting_ledger"]) == Fraction(
                    simulation["vault"][vault_field],
                )
    forged = await fixture.client.post(PREFIX + "/stress", json=request | {"baseline": result["baseline"]})
    assert forged.status_code == 422
    preview = result["preview"]
    fixture.clock.now = datetime.fromisoformat(preview["valid_until"])
    expired = await fixture.client.post(PREFIX + "/stress", json=request)
    assert expired.status_code == 409
    assert (await fixture.client.get(jobs_path)).json() == archived
    assert tuple(fixture.provider.calls) == calls
    return {"version": "phase2134-compatibility-v1", "job": job_id, "result": result,
            "receipt": archived["job"]["receipt"], "rejections": [forged.json(), expired.json()]}


async def run_capture():
    with TemporaryDirectory(prefix=".phase2134-", dir=Path.cwd()) as directory, MonkeyPatch.context() as patch:
        async with compatibility_fixture(patch, Path(directory)) as (fixture, _):
            output = await capture(fixture)
        with ResearchJournal(directory) as reopened:
            event, body = reopened.lookup(output["job"])
            assert event.state == "COMPLETED" and body["result"] == output["result"]
        return output


if __name__ == "__main__":
    sys.stdout.buffer.write(canonical(asyncio.run(run_capture())) + b"\n")
