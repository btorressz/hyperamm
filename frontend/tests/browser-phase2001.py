"""Chromium acceptance for scoped discovery and evidence over the unsigned Explorer fixture."""
import argparse
import asyncio
from datetime import UTC, datetime, timedelta
from importlib import import_module
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.async_api import expect

explorer = import_module("browser-phase186")
paper = import_module("browser-phase182")
MARKETS = "/api/v1/market-universe/markets"
NAMESPACES = "/api/v1/market-universe/namespaces"
OBSERVATIONS = "/api/v1/market-universe/scoped-observations"


def fixture_app():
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
    await expect(details.get_by_text("Candidate · Unavailable · authoritative catalog required", exact=True)).to_be_visible()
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
    await page.clock.set_fixed_time(datetime.now(UTC))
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    explorer.add_arguments(parser)
    args = parser.parse_args()
    args.scoped_only = True
    explorer.run_suite(args, acceptance, backend_app="browser-phase2001:fixture_app", extra_writes=(OBSERVATIONS,))
