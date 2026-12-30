"""Measure a fresh process running a bounded portfolio through the research API."""
import argparse
import asyncio
import json
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from tempfile import TemporaryDirectory
from time import perf_counter

from pytest import MonkeyPatch

from app.api.portfolio_research import router
from phase207_scoped_compatibility import compatibility_fixture
from test_phase210_generalized_preview import portfolio_draft


async def measure(count, frames):
    with TemporaryDirectory(prefix=".phase212-size-", dir=Path.cwd()) as directory, MonkeyPatch.context() as patch:
        async with compatibility_fixture(patch, Path(directory)) as (fixture, _):
            fixture.app.include_router(router)
            markets = [("", "BTC"), ("xyz", "CRYPTO"), ("abc", "UNKNOWN")]
            for index in range(5):
                dex = "xyz" if index % 2 else ""
                name = f"ASSET{index}"
                template = fixture.provider.markets[dex]["universe"][0]
                fixture.provider.markets[dex]["universe"].append(template | {
                    "name": f"{dex}:{name}" if dex else name, "szDecimals": 4,
                })
                markets.append((dex, name))
            data = await portfolio_draft(fixture, markets[:count])
            data["clock"]["frame_count"] = frames
            data["risk_limits"] = {"max_capital_utilization": "0.85"}
            prefix = "/portfolio-research/generalized"
            started = perf_counter()
            response = await fixture.client.post(prefix + "/preview", json=data)
            assert response.is_success, response.text[:500]
            preview = response.json()
            elapsed_preview = perf_counter() - started
            started = perf_counter()
            before = tuple(fixture.provider.calls)
            response = await fixture.client.post(prefix + "/run", json={
                "config": preview["config"], "expected": preview["binding"], "evaluated_at": preview["evaluated_at"],
            })
            elapsed_run = perf_counter() - started
            assert response.is_success, response.text[:500]
            result = response.json()["execution"]
            assert len(result["legs"]) == count and len(result["frames"]) == frames
            assert tuple(fixture.provider.calls) == before
            return {"instruments": count, "shared_frames": frames, "leg_frames": count * frames,
                    "preview_seconds": round(elapsed_preview, 3), "run_commit_seconds": round(elapsed_run, 3),
                    "peak_process_rss_kib": getrusage(RUSAGE_SELF).ru_maxrss, "response_bytes": len(response.content),
                    "orders": sum(len(leg["simulation"]["orders"]) for leg in result["legs"]),
                    "fills": sum(len(leg["simulation"]["fills"]) for leg in result["legs"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instruments", type=int, choices=(1, 2, 3, 4, 8))
    parser.add_argument("--frames", type=int, default=120)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(measure(args.instruments, args.frames)), sort_keys=True))
