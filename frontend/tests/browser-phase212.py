"""Verify explicit generalized portfolio submission and receipt inspection in Chromium."""
import argparse
from importlib import import_module
import json
import os
from pathlib import Path
import sys

from playwright.async_api import expect

explorer = import_module("browser-phase186")
sys.path.insert(0, str(explorer.ROOT / "backend"))

PORTFOLIO = "/api/v1/portfolio-research/generalized"


async def make_draft(page):
    from app.simulation.asset_presets import AssetPresetRequest, build_asset_preset

    network = "MAINNET"
    unit = {"network": network, "kind": "HYPOTHETICAL_QUOTE", "symbol": "HYPOTHETICAL_QUOTE",
            "provenance": "RESEARCH_ASSUMPTION"}
    legs, allocations, partitions = [], [], []
    for dex, name, family, model in (("", "BTC", "CRYPTO", "CONSTANT_PRODUCT"),
                                     ("xyz", "GOLD", "COMMODITY", "CONCENTRATED")):
        response = await page.request.get(explorer.BASE + "/api/v1/market-universe/markets",
                                          params={"network": network, "dex": dex})
        assert response.ok, await response.text()
        market_page = await response.json()
        metadata = next(row for row in market_page["records"] if row["metadata"]["identity"]["instrument_name"] == name)
        identity = metadata["metadata"]["identity"]
        preset = build_asset_preset(AssetPresetRequest(family=family, amm_model=model, simulated_reference_price="100",
            minimum_order_notional="10", capital_quote="34000"),
            sz_decimals=metadata["metadata"]["sz_decimals"]).model_dump(mode="json")
        settings = {key: preset[key] for key in ("classification", "controls", "scenario", "economics",
                                                  "synthetic_top_depth_quote")}
        scenario_settings = {key: preset["scoped_scenario"][key]
                             for key in ("movement_multiplier", "book_levels_per_side", "funding_rate")}
        legs.append({"identity": identity, "selection": {"generation_id": market_page["generation"]["generation_id"],
            "metadata_fingerprint": metadata["metadata_fingerprint"]}, "assumptions": {**settings, **scenario_settings,
                "quote_unit": unit, "simulated_reference_price": "100", "minimum_order_notional": "10"}})
        partition_id = dex or "core"
        partitions.append({"partition_id": partition_id, "capital_pool_id": f"pool-{partition_id}", "dex": dex,
            "unit": unit, "network": network, "initial_capital": "50000", "collateral_requirement": "HYPOTHETICAL",
            "margin_mode": "UNKNOWN"})
        allocations.append({"partition_id": partition_id, "instrument": identity, "unit": unit, "amount": "34000"})
    return {"portfolio_id": "browser-phase212", "network": network, "legs": legs, "partitions": partitions,
            "allocations": allocations, "clock": {"frame_count": 12, "start_at": "2020-01-01T00:00:00Z"},
            "reporting": {"reporting_unit": unit},
            "risk_limits": {"max_portfolio_gross_exposure": "100000", "exposure_unit": unit}}


async def acceptance(page, report, _choose_mode, capture, passed):
    draft = await make_draft(page)
    previews, run_bodies = [], []

    async def record_preview(route):
        response = await route.fetch()
        previews.append(await response.json())
        await route.fulfill(response=response)

    async def record_run(route):
        response = await route.fetch(timeout=90_000)
        run_bodies.append(await response.body())
        await route.fulfill(response=response)

    await page.route(f"**{PORTFOLIO}/preview", record_preview)
    await page.route(f"**{PORTFOLIO}/run", record_run)
    await page.goto(explorer.BASE + "/#/portfolio-research")
    await page.get_by_text("Generalized portfolio execution", exact=True).click()
    await page.get_by_text("Advanced configuration import / JSON", exact=True).click()
    editor = page.get_by_role("textbox", name="Generalized portfolio configuration JSON")
    run = page.get_by_role("button", name="Run generalized PAPER portfolio")
    prepare = page.get_by_role("button", name="Validate generalized portfolio")
    writes = report["writes"]
    await expect(run).to_be_disabled()
    await editor.fill(json.dumps(draft))
    assert writes == []

    async def preview():
        async with page.expect_response(f"**{PORTFOLIO}/preview") as response:
            await prepare.click()
        prepared = await response.value
        assert prepared.ok, previews[-1]
        await expect(run).to_be_enabled()
        return previews[-1]

    await preview()
    assert writes == [PORTFOLIO + "/preview"]
    await editor.fill(json.dumps({**draft, "portfolio_id": "edited"}))
    await expect(run).to_be_disabled()
    await editor.fill(json.dumps(draft))
    await expect(run).to_be_disabled()
    prepared = await preview()
    passed("A new or edited generalized configuration requires explicit validation and preview never submits a run")

    async with page.expect_response(f"**{PORTFOLIO}/run", timeout=90_000) as response:
        await run.click()
    completed = await response.value
    assert completed.ok, run_bodies[0][:1000]
    assert completed.request.post_data_json == {"config": prepared["config"], "expected": prepared["binding"],
                                                 "evaluated_at": prepared["evaluated_at"]}
    assert writes == [PORTFOLIO + "/preview", PORTFOLIO + "/preview", PORTFOLIO + "/run"]
    summary = page.get_by_role("region", name="Generalized portfolio result")
    await expect(summary.get_by_role("region", name="Selected markets")
                 .get_by_role("rowheader", name="xyz:GOLD", exact=True)).to_be_visible(timeout=20_000)
    await expect(summary.get_by_text("Concentrated Liquidity", exact=True)).to_be_visible()
    await capture("generalized-portfolio", ".generalizedPortfolio", anchor=summary, viewports=((390, 844), (1440, 1000)))
    passed("One explicit run uses the exact reviewed binding and renders both AMM models and reconciled capital")

    await page.get_by_text("Restore previous research", exact=True).click()
    job = completed.headers["x-research-job-id"]
    await page.get_by_role("combobox", name="Research job").select_option(job)
    restored = page.get_by_role("region", name="Restored research").get_by_role("region", name="Generalized portfolio result")
    await expect(restored.get_by_text("Receipt ID", exact=False)).to_be_visible()
    assert len(writes) == 3
    report["generalized_result"] = {"job_id": job, "bytes": len(run_bodies[0])}
    passed("Research History validates and displays the persisted portfolio receipt without starting another run")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    explorer.add_arguments(parser)
    args = parser.parse_args()
    args.scoped_only = True
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ["PHASE206_PROVIDER_LOG"] = str((args.output / "provider-calls.jsonl").resolve())
    Path(os.environ["PHASE206_PROVIDER_LOG"]).write_text("")
    explorer.run_suite(args, acceptance, backend_app="browser-phase2001:fixture_app",
                       extra_writes=(PORTFOLIO + "/preview", PORTFOLIO + "/run"))
