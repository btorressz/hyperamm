"""Chromium acceptance for scoped discovery and evidence over the unsigned Explorer fixture."""
import argparse
import asyncio
import os
from datetime import UTC, datetime, timedelta
from importlib import import_module
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.async_api import expect

explorer = import_module("browser-phase186")
paper = import_module("browser-phase182")
MARKETS = "/api/v1/market-universe/markets"
NAMESPACES = "/api/v1/market-universe/namespaces"
OBSERVATIONS = "/api/v1/market-universe/scoped-observations"
PAPER = "/api/v1/generalized-paper"


def fixture_app():
    journal = Path(os.environ["PHASE1641_FIXTURE_ROOT"]).parent / "journal"
    journal.mkdir(mode=0o700, exist_ok=True)
    os.environ["RESEARCH_STORE_ROOT"] = str(journal)
    return paper.fixture_app(audit4_hd=True, scoped_explorer=True)


async def acceptance(page, report, choose_mode, capture, passed):
    panel = page.get_by_role("region", name="Discovered markets")
    namespace = panel.get_by_role("combobox", name="Namespace")
    details = panel.get_by_role("region", name="Selected market details")
    pages = panel.get_by_role("navigation", name="Market results pages")
    namespace_pages = panel.get_by_role("navigation", name="Namespace inventory pages")
    requested = []

    def record(request):
        if "/market-universe" in request.url:
            requested.append((request.method, urlsplit(request.url).path))

    page.on("request", record)
    await page.reload()
    await expect(namespace).to_have_value("dex:")
    await expect(panel.get_by_text("12 of 12 markets on this page · 23 total in Core")).to_be_visible()
    await expect(panel.get_by_text("Namespace inventory is partial.", exact=False)).to_be_visible()
    await expect(namespace_pages.get_by_text("Namespace total unknown", exact=False)).to_be_visible()
    await expect(panel.get_by_role("button", name="Open Research", exact=False)).to_have_count(0)
    initial_inventory_requests = requested.count(("GET", NAMESPACES))
    assert initial_inventory_requests >= 1 and ("GET", MARKETS) in requested, requested

    await panel.get_by_role("button", name="Details for BTC").click()
    await expect(details.get_by_text("HYPERLIQUID:MAINNET:CORE_PERP::BTC")).to_be_visible()
    await expect(details.get_by_text("Available · qualified record", exact=True)).to_be_visible()
    await expect(details.get_by_text("Available · current public evidence", exact=True)).to_be_visible()
    await expect(details.get_by_text("Candidate · Unavailable · scenario required", exact=True)).to_be_visible()
    await expect(details.get_by_text("Restricted · signed venue evidence required", exact=True)).to_be_visible()
    await expect(details.get_by_text("-0.01%", exact=True)).to_be_visible()
    await expect(details.get_by_text("65,012", exact=True)).to_be_visible()
    await expect(details.get_by_text("65,013", exact=True)).to_be_visible()
    assert await details.get_by_text("65,012.5", exact=True).count() == 2  # Mark and indicative midpoint.
    fields = details.locator("dl > div")
    await expect(fields.filter(has=page.get_by_text("Oracle price", exact=True))).to_contain_text("Unavailable")
    passed("Scoped capability, mark, hourly funding, indicative book and independent oracle evidence")
    async with page.expect_request(lambda request: urlsplit(request.url).path == MARKETS) as next_market:
        await pages.get_by_role("button", name="Next", exact=True).click()
    query = parse_qs(urlsplit((await next_market.value).url).query)
    assert {"cursor", "expected_generation_id", "inventory_generation_id"} <= set(query)
    await expect(panel.get_by_text("11 of 11 markets on this page · 23 total in Core")).to_be_visible()
    await expect(pages.get_by_role("button", name="Next", exact=True)).to_be_disabled()
    await expect(details.get_by_role("heading", name="BTC details")).to_be_visible()
    await expect(panel.get_by_role("button", name="Details for BTC")).to_have_count(0)
    await panel.get_by_role("searchbox", name="Market on this page").fill("no-match")
    await expect(panel.get_by_text("No markets match your filters.")).to_be_visible()
    await expect(details.get_by_role("heading", name="BTC details")).to_be_visible()
    await panel.get_by_role("button", name="Clear filters").click()
    await pages.get_by_role("button", name="Previous").click()
    await expect(panel.get_by_role("button", name="Details for BTC")).to_have_attribute("aria-pressed", "true")
    assert requested.count(("GET", NAMESPACES)) == initial_inventory_requests, requested
    assert requested.count(("POST", OBSERVATIONS)) == 1, requested
    passed("Core server continuation, final page, empty filter and retained off-page Details")

    await namespace.select_option("dex:broken")
    await expect(panel.get_by_text("Market metadata for broken is unavailable.")).to_be_visible()
    await expect(details).to_have_count(0)
    await namespace_pages.get_by_role("button", name="Next namespaces").click()
    await expect(namespace_pages.get_by_text("Namespace page 2", exact=False)).to_be_visible()
    await expect(namespace.get_by_role("option", name="xyz", exact=True)).to_be_attached()

    started, release, done = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def hold_old_scope(route):
        if parse_qs(urlsplit(route.request.url).query).get("dex") != ["wide64"]:
            await route.continue_()
            return
        response = await route.fetch()
        started.set()
        try:
            await release.wait()
            await route.fulfill(response=response)
        except Exception as exc:
            if "aborted" not in str(exc).lower() and "canceled" not in str(exc).lower():
                raise
        finally:
            done.set()

    market_url = f"**{MARKETS}?*"
    await page.route(market_url, hold_old_scope)
    try:
        await namespace.select_option("dex:wide64")
        await asyncio.wait_for(started.wait(), 10)
        await expect(panel.get_by_text("Loading scoped discovery…")).to_be_visible()
        await namespace.select_option("dex:xyz")
        await expect(panel.get_by_role("heading", name="xyz:GOLD", exact=True)).to_be_visible()
    finally:
        release.set()
    await asyncio.wait_for(done.wait(), 10)
    await page.unroute(market_url, hold_old_scope)
    await expect(panel.get_by_role("heading", name="wide64:MARKET", exact=True)).to_have_count(0)
    await expect(panel.get_by_text("2 of 2 markets on this page · 2 total in xyz")).to_be_visible()
    await panel.get_by_role("button", name="Details for xyz:GOLD").click()
    await expect(fields.filter(has=page.get_by_text("Oracle price", exact=True))).to_contain_text("2,402.5")
    await expect(fields.filter(has=page.get_by_text("Collateral identity", exact=True))).to_contain_text("Unresolved")
    passed("Partial inventory, paginated namespace selection, isolated failure and late-scope request protection")

    async def replace_generation(route):
        url = urlsplit(route.request.url)
        fields = parse_qs(url.query, keep_blank_values=True)
        if "cursor" not in fields:
            await route.continue_()
            return
        del fields["cursor"]
        fields["expected_generation_id"] = ["f" * 32]
        response = await route.fetch(url=url._replace(query=urlencode(fields, doseq=True)).geturl())
        wire = await response.json()
        assert wire["status"] == "RESTART_REQUIRED", wire
        await route.fulfill(response=response)

    await namespace.select_option("dex:")
    await page.get_by_role("button", name="Restart discovery").click()
    await expect(panel.get_by_text("12 of 12 markets on this page · 23 total in Core")).to_be_visible()
    await panel.get_by_role("button", name="Details for BTC").click()
    await page.route(market_url, replace_generation)
    await pages.get_by_role("button", name="Next", exact=True).click()
    await expect(panel.get_by_text("Discovery generation expired or is unavailable.", exact=False)).to_be_visible()
    await expect(details).to_have_count(0)
    await expect(pages.get_by_role("button", name="Next", exact=True)).to_be_disabled()
    await page.unroute(market_url, replace_generation)
    await page.get_by_role("button", name="Restart discovery").click()
    await expect(panel.get_by_text("12 of 12 markets on this page · 23 total in Core")).to_be_visible()
    await expect(details).to_have_count(0)

    async def hold_btc(route):
        selection, = route.request.post_data_json["selections"]
        if selection["instrument_name"] != "BTC":
            await route.continue_()
            return
        response = await route.fetch()
        observation_started.set()
        try:
            await release_observation.wait()
            await route.fulfill(response=response)
        except Exception as exc:
            if "aborted" not in str(exc).lower() and "canceled" not in str(exc).lower():
                raise
        finally:
            observation_done.set()

    observation_started, release_observation, observation_done = (asyncio.Event() for _ in range(3))
    observation_url = f"**{OBSERVATIONS}"
    await page.route(observation_url, hold_btc)
    try:
        await panel.get_by_role("button", name="Details for BTC").click()
        await asyncio.wait_for(observation_started.wait(), 10)
        await panel.get_by_role("button", name="Details for INVALIDFUNDING").click()
        await expect(details.get_by_role("heading", name="INVALIDFUNDING details")).to_be_visible()
        await expect(fields.filter(has=page.get_by_text("Mark price", exact=True))).to_contain_text("202")
        await expect(fields.filter(has=page.get_by_text("Funding / hour", exact=True))).to_contain_text("Invalid")
    finally:
        release_observation.set()
    await asyncio.wait_for(observation_done.wait(), 10)
    await page.unroute(observation_url, hold_btc)
    await expect(details.get_by_role("heading", name="BTC details")).to_have_count(0)
    await expect(fields.filter(has=page.get_by_text("Mark price", exact=True))).to_contain_text("202")
    await page.clock.set_fixed_time(datetime.now(UTC) + timedelta(seconds=31))
    await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    await expect(fields.filter(has=page.get_by_text("Mark price", exact=True))).to_contain_text("Stale")
    await expect(fields.filter(has=page.get_by_text("Top bid", exact=True))).to_contain_text("Stale")
    await page.clock.set_system_time(datetime.now(UTC))
    await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    passed("Late selected observation is discarded and both observation clocks expire their own values")

    async def changed_metadata(route):
        assert route.request.post_data_json["refresh"] is True
        await route.fulfill(status=409, json={"detail": "METADATA_CHANGED"})

    await page.route(observation_url, changed_metadata)
    await page.get_by_role("button", name="Refresh public observations").click()
    await expect(panel.get_by_text("Discovery generation expired or is unavailable.", exact=False)).to_be_visible()
    await expect(details).to_have_count(0)
    await expect(pages).to_have_count(0)
    await page.unroute(observation_url, changed_metadata)
    await page.get_by_role("button", name="Restart discovery").click()
    for mode in ("Starter", "Pro", "Institutional"):
        await choose_mode(mode)
        await expect(panel.get_by_role("heading", name="BTC", exact=True)).to_be_visible()
    await panel.get_by_role("button", name="Details for BTC").click()
    await expect(details.get_by_text("Market capabilities")).to_be_visible()
    await capture("scoped-evidence", ".marketExplorer", viewports=((390, 844), (1440, 1000)))
    assert all((method, path) in {("GET", MARKETS), ("GET", NAMESPACES), ("POST", OBSERVATIONS)}
               for method, path in requested), requested
    report["scoped_requests"] = requested
    passed("Generation restart clears invalidated evidence and restores read-only scoped Details in all modes")
    await scoped_paper(page, report, choose_mode, capture, passed, requested)


async def scoped_paper(page, report, choose_mode, capture, passed, requested):
    requests = []
    page.on("request", lambda request: requests.append((request.method, urlsplit(request.url).path)))
    panel = page.get_by_role("region", name="Discovered markets")
    details = panel.get_by_role("region", name="Selected market details")
    await choose_mode("Starter")
    launch = details.get_by_role("button", name="Open Research for BTC")
    await launch.focus()
    await page.keyboard.press("Enter")
    workspace = page.get_by_role("region", name="Guided PAPER research")
    reference = page.get_by_role("textbox", name="Synthetic reference price")
    await expect(workspace.get_by_text("Selected-market evidence is ready", exact=False)).to_be_visible()
    await expect(reference).to_have_value("")
    await expect(workspace.get_by_role("region", name="Public collateral and margin evidence")
                 .get_by_text("Unresolved · provider token index 0")).to_be_visible()
    await expect(workspace.get_by_role("option", name="Source-constrained risk research")).to_have_attribute("disabled", "")
    await workspace.get_by_text("Public observations from Explorer", exact=True).click()
    await expect(workspace.get_by_text("65,012.5", exact=True).first).to_be_visible()
    assert ("POST", PAPER + "/run") not in requests
    assert ("GET", "/api/v1/market-universe") not in requested
    passed("Keyboard handoff preserves scoped identity and public evidence, with blank synthetic inputs and no automatic run")

    await choose_mode("Pro")
    workspace = page.get_by_role("region", name="Generalized PAPER research")
    check = workspace.get_by_role("button", name="Check PAPER eligibility")
    run = workspace.get_by_role("button", name="Run local PAPER")
    preset = workspace.get_by_role("button", name="Load hypothetical family preset")
    family = workspace.get_by_role("combobox", name="Research asset family")
    model = workspace.get_by_role("combobox", name="AMM model", exact=True)

    async def expect_admitted():
        try:
            await expect(run).to_be_enabled(timeout=10000)
        except AssertionError as exc:
            raise AssertionError(await workspace.get_by_role("alert").all_text_contents()) from exc

    await family.select_option("CRYPTO")
    await reference.fill("65012.5")
    await preset.click()
    await expect(workspace.get_by_role("alert").filter(has_text="exceeds instrument precision")).to_be_visible()
    await expect(run).to_be_disabled()
    await reference.fill("65000")
    await preset.click()
    await expect(workspace.get_by_role("combobox", name="PAPER scenario")).to_have_value("HIGH_VOLATILITY")
    await workspace.get_by_role("textbox", name="Hypothetical maker fee (bps)").fill("2")
    await check.click()
    await expect_admitted()
    async with page.expect_response("**/generalized-paper/run") as response:
        await run.click()
    cp = await response.value
    assert cp.ok, await cp.text()
    receipt = cp.headers["x-research-job-id"]
    result = workspace.get_by_role("region", name="PAPER result evidence")
    await expect(result.get_by_role("status")).to_contain_text("BTC")
    await expect(result.get_by_text("Modeled maker fee 2 bps", exact=False)).to_be_visible()
    cp_wire = await cp.json()
    assert cp_wire["proposal"]["asset_amm_policy"]["controls"]["amm_model"] == "CONSTANT_PRODUCT"
    passed("Explicit Constant Product preflight and local worker use an edited fee assumption and reject an invalid price grid")

    await choose_mode("Institutional")
    await model.select_option("CONCENTRATED")
    await expect(run).to_be_disabled()
    await preset.click()
    await check.click()
    await expect_admitted()
    async with page.expect_response("**/generalized-paper/run") as response:
        await run.click()
    cl = await response.value
    assert cl.ok, await cl.text()
    cl_wire = await cl.json()
    assert cl_wire["proposal"]["asset_amm_policy"]["controls"]["amm_model"] == "CONCENTRATED"
    assert cl_wire["result_fingerprint"] != cp_wire["result_fingerprint"]
    await expect(result.get_by_role("status")).to_contain_text("BTC")
    await capture("scoped-paper", ".experienceMode, #page-content", viewports=((390, 844), (1440, 1000)))
    passed("Concentrated Liquidity requires its own binding and works at mobile and desktop widths")

    async def retire_generation(route):
        body = route.request.post_data_json
        body["scoped_selection"]["generation_id"] = "f" * 32
        reply = await route.fetch(post_data=body)
        assert reply.status == 409 and (await reply.json())["reason"] == "SCOPED_GENERATION_STALE"
        await route.fulfill(response=reply)

    await page.route("**/generalized-paper/eligibility", retire_generation)
    await check.click()
    await expect(workspace.get_by_text("SCOPED_GENERATION_STALE", exact=True)).to_be_visible()
    await expect(run).to_be_disabled()
    await page.unroute("**/generalized-paper/eligibility", retire_generation)
    await page.route("**/generalized-paper/scoped-profile", lambda route: route.abort())
    await page.evaluate("location.hash = '#/simulation/paper-results'")
    await page.get_by_text("Restore previous research", exact=True).click()
    await page.get_by_role("combobox", name="Research job").select_option(receipt)
    restored = page.get_by_role("region", name="Restored research").get_by_role("region", name="PAPER result evidence")
    await expect(restored.get_by_role("status")).to_contain_text("BTC")
    await restored.get_by_text("Result fingerprint and provenance", exact=True).click()
    await expect(restored.get_by_text("Scoped research evidence fingerprint", exact=True)).to_be_visible()
    assert requests.count(("POST", PAPER + "/run")) == 2
    assert ("GET", "/api/v1/market-universe") not in requested
    passed("A retired generation rejects admission while a stored scoped receipt remains inspectable without a profile lookup")
    await page.unroute("**/generalized-paper/scoped-profile")

    started, release, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def late_doge(route):
        if route.request.post_data_json["identity"]["instrument_name"] != "DOGE":
            await route.continue_()
            return
        reply = await route.fetch()
        started.set()
        try:
            await release.wait()
            await route.fulfill(response=reply)
        except Exception as exc:
            if "aborted" not in str(exc).lower() and "canceled" not in str(exc).lower():
                raise
        finally:
            finished.set()

    profile_path = "**/generalized-paper/scoped-profile"
    await page.route(profile_path, late_doge)
    await page.evaluate("location.hash = '#/markets'")
    await panel.get_by_role("button", name="Details for DOGE").click()
    await details.get_by_role("button", name="Open Research for DOGE").click()
    await asyncio.wait_for(started.wait(), 10)
    try:
        await workspace.get_by_role("link", name="Reselect market in Explorer").click()
        await panel.get_by_role("button", name="Next namespaces").click()
        await panel.get_by_role("combobox", name="Namespace").select_option("dex:xyz")
        await panel.get_by_role("button", name="Details for xyz:GOLD").click()
        await details.get_by_role("button", name="Open Research for xyz:GOLD").click()
        await expect(workspace.get_by_text("Selected-market evidence is ready", exact=False)).to_be_visible()
    finally:
        release.set()
    await asyncio.wait_for(finished.wait(), 10)
    await page.unroute(profile_path, late_doge)
    await expect(workspace.get_by_text("HYPERLIQUID:MAINNET:HIP3_PERP:xyz:GOLD", exact=True)).to_be_visible()
    await expect(workspace.get_by_text("HYPERLIQUID:MAINNET:CORE_PERP::DOGE", exact=True)).to_have_count(0)
    await expect(reference).to_have_value("")
    await expect(run).to_be_disabled()
    assert ("GET", "/api/v1/market-universe") not in requested
    report["scoped_paper_requests"] = requests
    passed("Late Core preparation cannot replace the newly selected HIP-3 profile or enable a run")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    explorer.add_arguments(parser)
    args = parser.parse_args()
    args.scoped_only = True
    explorer.run_suite(args, acceptance, backend_app="browser-phase2001:fixture_app", extra_writes=(
        OBSERVATIONS, *(PAPER + suffix for suffix in ("/scoped-profile", "/preset", "/asset-policy/preview", "/eligibility", "/run")),
    ))
