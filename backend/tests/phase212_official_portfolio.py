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
from app.market_data.market_universe_discovery import DiscoveryFailure, MarketUniverseDiscovery
from app.market_data.scoped_paper_evidence import ScopedPaperSelection
from app.recovery.journal import ResearchJournal
from app.simulation.asset_presets import AssetPresetRequest, build_asset_preset
from app.simulation.executor import SimulationExecutor
from phase207_market_coverage import ProbeBudget, collect_scope, inventory, utc_now
from phase2101_portfolio_compatibility import partition, unit


# Sampled independently after observing retained public scope inventory.
COHORTS = {
    "MAINNET": (
        ("", "ETH", "CRYPTO", "2500", "CONSTANT_PRODUCT", "core"),
        ("xyz", "xyz:AAOI", "EQUITY", "30", "CONCENTRATED", "equity"),
    ),
    "TESTNET": (
        ("", "AAVE", "CRYPTO", "120", "CONSTANT_PRODUCT", "core"),
        ("xyz", "xyz:CL", "ENERGY", "70", "CONCENTRATED", "energy"),
    ),
}


async def run(*, stress=False, network="MAINNET", capture_collateral=False):
    budget = ProbeBudget(SimpleNamespace(weight_limit=180, total_weight_limit=140, request_limit=8, seconds=45))
    started = utc_now()
    discovery = MarketUniverseDiscovery(enabled=True, network=network, budget=budget)
    worker = SimulationExecutor()
    app = FastAPI()
    app.include_router(router)
    app.include_router(jobs)
    app.add_middleware(ResearchBodyLimit)
    app.add_middleware(CompletionHeader)
    app.state.simulation_executor = worker
    app.state.market_universe_discovery = discovery
    app.state.research_reads = set()
    quote = unit(network=network)
    draft = {"portfolio_id": "phase212-public-info", "network": network, "legs": [],
             "allocations": [], "partitions": [], "reporting": {"reporting_unit": quote},
             "clock": {"frame_count": 40, "interval_seconds": 2},
             "risk_limits": {"exposure_unit": quote, "max_portfolio_gross_exposure": "350"}}
    if stress:
        draft["portfolio_id"] = "phase2134-public-info"
        draft["clock"]["frame_count"] = 20
    report = {"network": network, "started_at": started.isoformat(), "scopes": []}
    try:
        async with asyncio.timeout_at(budget.deadline):
            inventory_result, _, generation = await inventory(discovery)
            if generation is None:
                report["rejection"] = {"code": inventory_result["error"] or "INVENTORY_UNAVAILABLE"}
                return report
            for dex, coin, family, reference, amm, pool in COHORTS[network]:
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
                if stress:
                    assumptions.update(funding_rate="0.0003", trace_max_points=20)
                    assumptions["economics"]["funding_interval_seconds"] = 4 if not dex else 6
                identity = record.metadata.identity.model_dump(mode="json")
                selection = {"generation_id": scope.generation.generation_id,
                             "metadata_fingerprint": record.metadata_fingerprint}
                saved = {
                    "identity": identity, "market_key": record.metadata.identity.stable_key,
                    "observed_at": record.metadata.observed_at.isoformat(), **selection,
                    "size_decimals": record.metadata.sz_decimals, "family_assumption": family,
                    "collateral_token_index": record.financial.collateral_token_index,
                    "collateral_metadata_status": record.financial.collateral_status,
                    "source_margin_status": record.financial.margin_status,
                }
                if capture_collateral:
                    try:
                        evidence, _ = await discovery.scoped_paper_evidence(
                            record.metadata.identity, ScopedPaperSelection.model_validate(selection),
                            resolve_collateral=True,
                        )
                    except DiscoveryFailure as exc:
                        saved["collateral_observation"] = {"status": "UNAVAILABLE", "reason": str(exc)}
                    else:
                        financial = evidence.financial
                        saved["collateral_observation"] = {
                            "status": financial.collateral_status,
                            "token": financial.collateral.model_dump(mode="json") if financial.collateral else None,
                            "source": financial.collateral_source,
                            "issues": financial.issues,
                        }
                report["scopes"].append(saved)
                draft["legs"].append({"identity": identity, "selection": selection, "assumptions": assumptions})
                draft["allocations"].append({"partition_id": pool, "instrument": identity, "amount": "20000", "unit": quote})
                draft["partitions"].append(partition(pool, dex, "25000", quote) | {"network": network, "reservation_capacity": "400"})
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
                    report["preview_fingerprint"] = preview["binding"]["preview_fingerprint"]
                    for saved, captured in zip(report["scopes"], preview["legs"], strict=True):
                        assert saved["identity"] == captured["identity"]
                        saved["source_fingerprint"] = captured["source_fingerprint"]
                    before = budget.report()["actual_requests"]
                    request = {
                        "config": preview["config"], "expected": preview["binding"], "evaluated_at": preview["evaluated_at"],
                    }
                    route = "/run"
                    if stress:
                        route = "/stress"
                        request = {"portfolio": request, "scenario": {
                            "scenario_type": "FUNDING_STRESS", "onset_frame": 6, "duration_frames": 14,
                            "instrument_shocks": [
                                {"market_key": saved["market_key"], "magnitude": magnitude}
                                for saved, magnitude in zip(report["scopes"], ("0.0009", "-0.0009"), strict=True)
                            ],
                        }}
                    response = await client.post(prefix + route, json=request)
                    if not response.is_success:
                        report["rejection"] = response.json()
                        return report
                    result = response.json()
                    job_id = response.headers["X-Research-Job-Id"]
                    receipt = await client.get(f"/research-jobs/{job_id}/result")
                    assert receipt.is_success and result == receipt.json()["result"]
                    assert budget.report()["actual_requests"] == before
                    report.update(result=result, response_bytes=len(response.content),
                                  receipt=receipt.json()["job"]["receipt"], receipt_verified=True)
    except TimeoutError:
        report["rejection"] = {"code": "DEADLINE"}
    finally:
        budget.close()
        await asyncio.gather(discovery.close(), worker.shutdown())
        report.update(ended_at=utc_now().isoformat(), provider=budget.report())
    return report


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--network", choices=tuple(COHORTS), default="MAINNET")
    parser.add_argument("--capture-collateral", action="store_true")
    args = parser.parse_args()
    report = asyncio.run(run(stress=args.stress, network=args.network, capture_collateral=args.capture_collateral))
    print(json.dumps(report, separators=(",", ":"), sort_keys=True))
