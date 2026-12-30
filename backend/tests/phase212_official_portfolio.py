"""Bounded unsigned portfolio probe using the existing public Info budget."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.portfolio_research import router
from app.api.research_jobs import CompletionHeader, router as jobs
from app.api.research_vault import ResearchBodyLimit
from app.market_data.market_capabilities import evaluate_market_capability
from app.market_data.market_universe_discovery import MarketUniverseDiscovery
from app.recovery.journal import ResearchJournal
from app.simulation.asset_presets import AssetPresetRequest, build_asset_preset
from app.simulation.executor import SimulationExecutor
from phase207_market_coverage import ProbeBudget, collect_scope, inventory, utc_now
from phase2101_portfolio_compatibility import partition, unit


async def run():
    budget = ProbeBudget(SimpleNamespace(weight_limit=180, total_weight_limit=140, request_limit=8, seconds=45))
    started = utc_now()
    discovery = MarketUniverseDiscovery(enabled=True, network="MAINNET", budget=budget)
    worker = SimulationExecutor()
    app = FastAPI()
    app.include_router(router)
    app.include_router(jobs)
    app.add_middleware(ResearchBodyLimit)
    app.add_middleware(CompletionHeader)
    app.state.simulation_executor = worker
    app.state.market_universe_discovery = discovery
    app.state.research_reads = set()
    quote = unit()
    draft = {"portfolio_id": "phase212-public-info", "network": "MAINNET", "legs": [],
             "allocations": [], "partitions": [], "reporting": {"reporting_unit": quote},
             "clock": {"frame_count": 40, "interval_seconds": 2},
             "risk_limits": {"exposure_unit": quote, "max_portfolio_gross_exposure": "350"}}
    report = {"network": "MAINNET", "started_at": started.isoformat(), "scopes": []}
    try:
        async with asyncio.timeout_at(budget.deadline):
            inventory_result, _, generation = await inventory(discovery)
            if generation is None:
                report["rejection"] = {"code": inventory_result["error"] or "INVENTORY_UNAVAILABLE"}
                return report
            for dex, coin, family, reference, amm, pool in (
                ("", "ETH", "CRYPTO", "2500", "CONSTANT_PRODUCT", "core"),
                ("xyz", "xyz:AAOI", "EQUITY", "30", "CONCENTRATED", "equity"),
            ):
                scope, _, records = await collect_scope(discovery, dex, generation)
                rows = [record for record in records if record.metadata.source_coin == coin]
                if not rows:
                    report["rejection"] = {"code": scope.error or "QUALIFIED_INSTRUMENT_UNAVAILABLE", "coin": coin}
                    return report
                record, = rows
                capability = evaluate_market_capability(record, scope.generation, evaluated_at=utc_now(),
                                                        max_age_seconds=discovery.metadata_max_age_seconds)
                if capability.decisions["PAPER_ELIGIBLE"].reason != "SCENARIO_REQUIRED":
                    report["rejection"] = {"code": capability.decisions["PAPER_ELIGIBLE"].reason, "coin": coin}
                    return report
                preset = build_asset_preset(AssetPresetRequest(
                    family=family, amm_model=amm, simulated_reference_price=reference,
                    minimum_order_notional="10", capital_quote="20000",
                ), sz_decimals=record.metadata.sz_decimals).model_dump(mode="json")
                assumptions = {key: preset[key] for key in ("classification", "controls", "economics", "scenario",
                                                           "synthetic_top_depth_quote")}
                assumptions.update({key: preset["scoped_scenario"][key]
                                    for key in ("movement_multiplier", "book_levels_per_side", "funding_rate")})
                assumptions.update(quote_unit=quote, minimum_order_notional="10", simulated_reference_price=reference)
                identity = record.metadata.identity.model_dump(mode="json")
                selection = {"generation_id": scope.generation.generation_id,
                             "metadata_fingerprint": record.metadata_fingerprint}
                report["scopes"].append({"identity": identity, **selection})
                draft["legs"].append({"identity": identity, "selection": selection, "assumptions": assumptions})
                draft["allocations"].append({"partition_id": pool, "instrument": identity, "amount": "20000", "unit": quote})
                draft["partitions"].append(partition(pool, dex, "25000", quote) | {"reservation_capacity": "400"})
            report["draft"] = draft
            with TemporaryDirectory(prefix="phase212-public-", dir=Path.cwd()) as root, ResearchJournal(root) as store:
                worker.journal = app.state.research_journal = store
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://probe.local") as client:
                    prefix = "/portfolio-research/generalized"
                    response = await client.post(prefix + "/preview", json=draft)
                    if not response.is_success:
                        report["rejection"] = response.json()
                        return report
                    preview = response.json()
                    before = budget.report()["actual_requests"]
                    response = await client.post(prefix + "/run", json={
                        "config": preview["config"], "expected": preview["binding"], "evaluated_at": preview["evaluated_at"],
                    })
                    if not response.is_success:
                        report["rejection"] = response.json()
                        return report
                    result = response.json()
                    job_id = response.headers["X-Research-Job-Id"]
                    receipt = await client.get(f"/research-jobs/{job_id}/result")
                    assert receipt.is_success and result == receipt.json()["result"]
                    assert budget.report()["actual_requests"] == before
                    report.update(result=result, receipt=receipt.json()["job"]["receipt"])
    except TimeoutError:
        report["rejection"] = {"code": "DEADLINE"}
    finally:
        budget.close()
        await asyncio.gather(discovery.close(), worker.shutdown())
        report.update(ended_at=utc_now().isoformat(), provider=budget.report())
    return report


if __name__ == "__main__":
    import json
    print(json.dumps(asyncio.run(run()), separators=(",", ":"), sort_keys=True))
