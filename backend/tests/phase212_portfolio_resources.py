"""Measure a fresh process running a bounded portfolio through the research API."""
import argparse
import asyncio
from decimal import Decimal
import json
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from tempfile import TemporaryDirectory
from time import perf_counter

from pytest import MonkeyPatch

from app.api.portfolio_research import router
from app.recovery.journal import ResearchJournal
from app.simulation import executor
from phase207_scoped_compatibility import compatibility_fixture
from test_phase210_generalized_preview import portfolio_draft


async def measure(count, frames, *, stress=False, active=False, dense=False):
    with TemporaryDirectory(prefix=".phase212-size-", dir=Path.cwd()) as directory, MonkeyPatch.context() as patch:
        async with compatibility_fixture(patch, Path(directory)) as (fixture, store):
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
            if active:
                data["partitions"][0]["reservation_capacity"] = "550"
                for index, leg in enumerate(data["legs"]):
                    settings = leg["assumptions"]
                    settings.update(scenario="HIGH_VOLATILITY", movement_multiplier="3", funding_rate="0.0003")
                    settings["economics"]["funding_interval_seconds"] = 4 + 2 * (index % 3)
                    settings["controls"]["max_distance_bps"] = "25"
                    if dense:
                        settings["book_levels_per_side"] = 5
                        controls = settings["controls"]
                        levels = 4 if index == 0 else 3
                        controls.update(levels_per_side=levels, max_distance_bps="60", total_liquidity=str(
                            Decimal(controls["base_order_size"]) * levels * 2,
                        ))
            levels = sum(2 * (leg["assumptions"]["book_levels_per_side"] + leg["assumptions"]["controls"]["levels_per_side"])
                         for leg in data["legs"])
            prefix = "/portfolio-research/generalized"
            started = perf_counter()
            response = await fixture.client.post(prefix + "/preview", json=data)
            assert response.is_success, response.text[:500]
            preview = response.json()
            elapsed_preview = perf_counter() - started
            started = perf_counter()
            before = tuple(fixture.provider.calls)
            request = {
                "config": preview["config"], "expected": preview["binding"], "evaluated_at": preview["evaluated_at"],
            }
            if active:
                request["execution_assumptions"] = {"mode": "MODELED_CROSSING", "depth_sensitive": True,
                                                    "max_fill_fraction": "0.5", "cancel_latency_ms": 3000}
            route = "/run"
            if stress:
                route = "/stress"
                request = {"portfolio": request, "scenario": {
                    "scenario_type": "PRICE_GAP", "onset_frame": 10, "duration_frames": 10,
                    "instrument_shocks": [{"market_key": "HYPERLIQUID:MAINNET:CORE_PERP::BTC", "magnitude": "-0.03"}],
                }}
            timings = {}
            run, commit = executor._run, store._complete

            def measured_run(*args):
                beginning = perf_counter()
                try:
                    return run(*args)
                finally:
                    timings["worker_seconds"] = round(perf_counter() - beginning, 3)

            def measured_commit(*args):
                beginning = perf_counter()
                try:
                    return commit(*args)
                finally:
                    timings["commit_seconds"] = round(perf_counter() - beginning, 3)

            patch.setattr(executor, "_run", measured_run)
            patch.setattr(store, "_complete", measured_commit)
            response = await fixture.client.post(prefix + route, json=request)
            elapsed_run = perf_counter() - started
            assert tuple(fixture.provider.calls) == before
            arms_count = 2 if stress else 1
            measured = {"instruments": count, "shared_frames": frames, "leg_frames": count * frames * arms_count,
                        "quote_level_frames": frames * levels * arms_count, "active_profile": active,
                        "preview_seconds": round(elapsed_preview, 3), "run_commit_seconds": round(elapsed_run, 3),
                        "status": response.status_code, "response_bytes": len(response.content),
                        "provider_calls": len(before), **timings}
            if not response.is_success:
                jobs = store.recent(10)
                assert all(job.receipt is None for job in jobs)
                return measured | {"error": response.json(), "receipt_bytes": 0,
                                   "job_states": [job.state for job in jobs],
                                   "peak_process_rss_kib": getrusage(RUSAGE_SELF).ru_maxrss}
            result = response.json()
            arms = [result["baseline"]["execution"], result["stressed"]["execution"]] if stress else [result["execution"]]
            assert all(len(arm["legs"]) == count and len(arm["frames"]) == frames for arm in arms)
            simulations = [leg["simulation"] for arm in arms for leg in arm["legs"]]
            orders = [order for simulation in simulations for order in simulation["orders"]]
            ledger = [entry for simulation in simulations for entry in simulation["accounting_ledger"]]
            job_id = response.headers["X-Research-Job-Id"]
        reopen_start = perf_counter()
        with ResearchJournal(directory) as journal:
            reopen_seconds = perf_counter() - reopen_start
            check_start = perf_counter()
            job, body = journal.lookup(job_id)
            verify_seconds = perf_counter() - check_start
            assert job.state == "COMPLETED" and body["result"] == result
        return measured | {"receipt_bytes": job.receipt.receipt_size_bytes, "reopen_seconds": round(reopen_seconds, 3),
                           "verify_seconds": round(verify_seconds, 3), "peak_process_rss_kib": getrusage(RUSAGE_SELF).ru_maxrss,
                           "orders": len(orders), "fills": sum(len(sim["fills"]) for sim in simulations),
                           "partial_orders": sum(0 < Decimal(order["filled_size"]) < Decimal(order["size"]) for order in orders),
                           "replacements": sum(sim["metrics"]["replace_count"] for sim in simulations),
                           "ledger_entries": len(ledger), "funding_entries": sum(event["event_type"] == "FUNDING" for event in ledger),
                           "fee_entries": sum(Decimal(event["fee_delta_quote"]) != 0 for event in ledger),
                           "restricted_quotes": sum(decision["reason"] is not None for arm in arms
                                                    for frame in arm["frames"] for leg in frame["legs"]
                                                    for decision in leg["decisions"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instruments", type=int, choices=(1, 2, 3, 4, 8))
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--active", action="store_true")
    parser.add_argument("--dense", action="store_true", help="Use deeper modeled books and candidate ladders.")
    args = parser.parse_args()
    if args.dense and not args.active:
        parser.error("--dense requires --active")
    print(json.dumps(asyncio.run(measure(args.instruments, args.frames, stress=args.stress, active=args.active,
                                        dense=args.dense)), sort_keys=True))
