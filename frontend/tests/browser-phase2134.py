"""Chromium and axe acceptance for explicit generalized stress and agent evidence."""
import argparse
from importlib import import_module
import json
import os

from playwright.async_api import expect

portfolio = import_module("browser-phase212")
explorer, PORTFOLIO = portfolio.explorer, portfolio.PORTFOLIO


async def acceptance(page, report, _choose_mode, capture, passed):
    page.set_default_timeout(60_000)
    draft = await portfolio.make_draft(page)
    for leg in draft["legs"]:
        leg["assumptions"]["trace_max_points"] = 3
        leg["assumptions"]["economics"]["funding_interval_seconds"] = 3
    stress_bodies = []

    async def retain_response(route):
        response = await route.fetch(timeout=120_000)
        stress_bodies.append(await response.body())
        await route.fulfill(response=response)

    await page.route(f"**{PORTFOLIO}/stress", retain_response)
    await page.goto(explorer.BASE + "/#/portfolio-research")
    await page.get_by_text("Generalized portfolio execution", exact=True).click()
    await page.get_by_text("Advanced configuration import / JSON", exact=True).click()
    await page.get_by_role("textbox", name="Generalized portfolio configuration JSON").fill(json.dumps(draft))
    async with page.expect_response(f"**{PORTFOLIO}/preview") as reviewed:
        await page.get_by_role("button", name="Validate generalized portfolio").click()
    preview = await (await reviewed.value).json()
    await page.get_by_text("Configure generalized portfolio stress", exact=True).click()
    form = page.get_by_role("form", name="Hypothetical scenario")
    run = form.get_by_role("button", name="Run baseline and stress")
    await expect(run).to_be_disabled()
    await form.get_by_role("combobox", name="Shock type").select_option("LEADER_TRANSMISSION")
    await form.get_by_role("checkbox", name="BTC", exact=True).check()
    await form.get_by_role("checkbox", name="xyz:GOLD", exact=True).check()
    await form.get_by_label("Leader market").select_option(label="BTC")
    lag = form.get_by_label("Lag frames for xyz:GOLD")
    await lag.fill("3")
    assert await lag.evaluate("input => input.validity.valid")
    await form.get_by_role("combobox", name="Shock type").select_option("FUNDING_STRESS")
    await form.get_by_role("checkbox", name="BTC", exact=True).check()
    await expect(form.get_by_label("Additive funding rate for BTC")).to_have_value("0.0005")
    await form.get_by_role("combobox", name="Shock type").select_option("DEX_DOWNTIME")
    await expect(form.get_by_role("group", name="DEX downtime targets").get_by_role("checkbox", name="xyz")).to_be_visible()
    await form.get_by_role("combobox", name="Shock type").select_option("ORACLE_DEGRADATION")
    await form.get_by_role("checkbox", name="xyz:GOLD", exact=True).check()
    await form.get_by_label("Signed price fraction for xyz:GOLD").fill("000.1000")
    await form.get_by_label("Unchanged frames before onset").fill("2")
    await form.get_by_label("Shock duration in frames").fill("5")
    assert report["writes"] == [PORTFOLIO + "/preview"]
    passed("Prepared markets, DEXs and exact funding assumptions are editable before explicit stress submission")

    async with page.expect_response(f"**{PORTFOLIO}/stress", timeout=120_000) as completed:
        await run.click()
    response = await completed.value
    assert response.ok, (response.status, stress_bodies[-1][:1500])
    body = json.loads(stress_bodies[-1])
    request = response.request.post_data_json
    assert request["portfolio"] == {"config": preview["config"], "expected": preview["binding"],
                                    "evaluated_at": preview["evaluated_at"]}
    assert request["scenario"]["instrument_shocks"] == [
        {"market_key": "HYPERLIQUID:MAINNET:HIP3_PERP:xyz:GOLD", "magnitude": "000.1000"},
    ]
    assert body["scenario"]["instrument_shocks"][0]["magnitude"] == "0.1"
    assert body["pre_stress_frames"] == 2
    assert body["stressed"]["datasets"][1] != body["baseline"]["datasets"][1]
    assert body["agents"]["advisers"][1]["market_eligibility"]["status"] == "READY"
    stressed = body["stressed"]["execution"]["frames"][2]["legs"][1]
    assert stressed["local_risk_state"] == "HALT" and not stressed["authorized_quotes"], stressed
    assert report["writes"] == [PORTFOLIO + "/preview", PORTFOLIO + "/stress"]
    passed("One coordinated comparison retains the common prefix and a local HALT despite favorable discovery advice")

    comparison = page.get_by_role("region", name="Generalized portfolio stress comparison")
    await expect(comparison).to_be_visible(timeout=20000)
    await expect(comparison.get_by_role("rowheader", name="event time · funding paid", exact=False)).to_be_visible()
    await comparison.get_by_text("Stress market evidence", exact=True).click()
    market = comparison.get_by_role("region", name="Stress evidence for xyz:GOLD")
    await market.get_by_text("Five supervisory recommendations", exact=True).click()
    await expect(market.get_by_text("Predictive SHADOW", exact=False)).to_be_visible()
    await comparison.get_by_text("Three observational advisers", exact=True).click()
    await expect(comparison.get_by_text("Quote Economics · unsupported", exact=False).first).to_be_visible()
    await capture("generalized-stress", ".generalizedPortfolio", anchor=comparison, viewports=((390, 844), (1440, 1000)))
    passed("Comparison explains qualified flows, per-market authority steps, unavailable SHADOW and advisory limits")

    await page.get_by_text("Restore previous research", exact=True).click()
    job = response.headers["x-research-job-id"]
    await page.get_by_role("combobox", name="Research job").select_option(job)
    restored = page.get_by_role("region", name="Restored research").get_by_role("region", name="Generalized portfolio stress comparison")
    await expect(restored.get_by_text("Receipt ID", exact=False)).to_be_visible(timeout=20000)
    assert len(report["writes"]) == 2
    report["comparison_receipt"] = {"job_id": job, "bytes": len(stress_bodies[-1])}
    passed("Verified persisted stress comparison reopens in Research History without additional research submissions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    explorer.add_arguments(parser)
    args = parser.parse_args()
    args.scoped_only = True
    args.output.mkdir(parents=True, exist_ok=True)
    provider_log = args.output.resolve() / "provider-calls.jsonl"
    provider_log.write_text("")
    os.environ["PHASE206_PROVIDER_LOG"] = str(provider_log)
    explorer.run_suite(args, acceptance, backend_app="browser-phase2001:fixture_app",
                       extra_writes=(PORTFOLIO + "/preview", PORTFOLIO + "/stress"))
