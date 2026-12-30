"""Chromium acceptance for scoped discovery and evidence over the unsigned Explorer fixture."""
import argparse
import asyncio
from collections import Counter
import os
from datetime import UTC, datetime
from importlib import import_module
import json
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
    return paper.fixture_app(cache_seconds=int(os.environ.get("PHASE206_SCOPE_CACHE_SECONDS", "120")),
                             audit4_hd=True, scoped_explorer=True,
                             provider_log=Path(os.environ["PHASE206_PROVIDER_LOG"]))


async def acceptance(page, report, choose_mode, capture, passed):
    panel = page.get_by_role("region", name="Discovered markets")
    namespace = panel.get_by_role("combobox", name="Namespace", exact=True)
    namespace_search = panel.get_by_role("searchbox", name="Search namespaces")
    market_search = panel.get_by_role("searchbox", name="Market search")
    details = panel.get_by_role("region", name="Selected market details")
    pages = panel.get_by_role("navigation", name="Market results pages")
    namespace_pages = panel.get_by_role("navigation", name="Namespace inventory pages")
    market_url = f"**{MARKETS}?*"
    observation_url = f"**{OBSERVATIONS}"
    requested, observations = [], []
    provider_log = Path(os.environ["PHASE206_PROVIDER_LOG"])

    def provider_calls():
        return [tuple(json.loads(line)) for line in provider_log.read_text().splitlines()]

    def record(request):
        if "/market-universe" not in request.url:
            return
        path = urlsplit(request.url).path
        requested.append((request.method, path))
        if path == OBSERVATIONS:
            body = request.post_data_json
            selections = body["selections"]
            assert 1 <= len(selections) <= 13, body
            assert not body["include_book"] or len(selections) == 1, body
            observations.append({"count": len(selections), "book": body["include_book"], "refresh": body["refresh"]})

    async def select_namespace(dex):
        await namespace_search.fill(dex)
        if dex:
            await expect(namespace.locator(f'option[value="dex:{dex}"]')).to_be_attached()
        await namespace.select_option("dex:" + dex)

    page.on("request", record)
    await page.clock.install()
    await page.reload()
    await expect(namespace).to_have_value("dex:")
    await expect(panel.get_by_role("button", name="Details for BTC")).to_be_visible()
    await expect(panel.get_by_text("partial", exact=False).first).to_be_visible()
    assert not observations
    initial = provider_calls()
    report["provider_checkpoints"] = {"initial": len(initial)}

    await namespace_pages.get_by_role("button", name="Next namespaces").click()
    await expect(namespace_pages.get_by_text("Namespace page 2", exact=False)).to_be_visible()
    await namespace_pages.get_by_role("button", name="Previous namespaces").click()
    await namespace_search.fill("wide64")
    await expect(namespace.locator('option[value="dex:wide64"]')).to_be_attached()
    assert provider_calls() == initial, provider_calls()
    report["provider_checkpoints"]["namespace_search_and_paging"] = len(provider_calls())
    await namespace.select_option("dex:wide64")
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET000")).to_be_visible()
    assert provider_calls() == [*initial, ("meta", "wide64")], provider_calls()
    retained = provider_calls()

    await market_search.fill("asset131")
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET131")).to_be_visible()
    assert await panel.get_by_role("button", name="Details for ", exact=False).count() == 1
    await market_search.fill("HYPERLIQUID:MAINNET:HIP3_PERP:wide64:ASSET130")
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET130")).to_be_visible()
    await market_search.fill("WIDE64:ASSET")
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET000")).to_be_visible()
    async with page.expect_request(lambda request: "cursor=" in request.url and MARKETS in request.url) as next_market:
        await pages.get_by_role("button", name="Next", exact=True).click()
    query = parse_qs(urlsplit((await next_market.value).url).query)
    assert {"cursor", "expected_generation_id", "inventory_generation_id", "search"} <= set(query), query
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET012")).to_be_visible()
    await pages.get_by_role("button", name="Previous").click()
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET000")).to_be_visible()
    await pages.get_by_role("button", name="Next", exact=True).click()
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET012")).to_be_visible()
    await market_search.fill("asset131")
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET131")).to_be_visible()
    await market_search.fill("WIDE64:ASSET")
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET000")).to_be_visible()
    await choose_mode("Pro")
    await expect(panel.get_by_role("table")).to_be_visible()
    assert await panel.get_by_role("table").get_by_role("row").count() == 13
    await panel.get_by_role("combobox", name="Listing", exact=True).select_option("DELISTED")
    await expect(panel.get_by_role("button", name="Details for ", exact=False)).to_have_count(0)
    await panel.get_by_role("combobox", name="Listing", exact=True).select_option("")
    await panel.get_by_role("combobox", name="Sort metadata by").select_option("ASSET_INDEX")
    await expect(panel.get_by_role("table").get_by_role("row").nth(1)).to_contain_text("wide64:ASSET131")
    assert provider_calls() == retained, provider_calls()
    assert not observations
    report["provider_checkpoints"]["market_search_filter_sort_and_paging"] = len(provider_calls())
    passed("Namespace and market search beyond the first page, filtered results and metadata sorting reuse retained evidence")

    started, release, done = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def hold_old_search(route):
        if parse_qs(urlsplit(route.request.url).query).get("search", [""])[0].casefold() != "asset120":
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

    await page.route(market_url, hold_old_search)
    try:
        await market_search.fill("asset120")
        await asyncio.wait_for(started.wait(), 10)
        await market_search.fill("asset130")
        await expect(panel.get_by_role("button", name="Details for wide64:ASSET130")).to_be_visible()
    finally:
        release.set()
    await asyncio.wait_for(done.wait(), 10)
    await page.unroute(market_url, hold_old_search)
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET120")).to_have_count(0)
    assert provider_calls() == retained
    passed("Late market-search response leaves the current result intact")

    for index in range(14):
        term = f"ASSET{index:03d}"
        await market_search.fill(term)
        await expect(panel.get_by_role("button", name=f"Details for wide64:{term}")).to_be_visible()
    async with page.expect_request(lambda request: MARKETS in request.url and
                                   parse_qs(urlsplit(request.url).query).get("search", [""])[0].casefold() == "asset130"):
        await market_search.fill("asset130")
    await expect(panel.get_by_role("button", name="Details for wide64:ASSET130")).to_be_visible()
    assert provider_calls() == retained
    passed("Inactive search pages leave the bounded client cache and can be read back from retained evidence")

    await select_namespace("broken")
    await expect(panel.get_by_text("Market metadata for broken is unavailable.")).to_be_visible()
    await select_namespace("xyz")
    await expect(panel.get_by_role("button", name="Details for xyz:GOLD")).to_be_visible()
    await panel.get_by_role("button", name="Details for xyz:GOLD").click()
    fields = details.locator("dl > div")
    await expect(fields.filter(has=page.get_by_text("Oracle price", exact=True))).to_contain_text("2,402.5")
    await expect(fields.filter(has=page.get_by_text("Collateral identity", exact=True))).to_contain_text("Unresolved")
    await expect(fields.filter(has=page.get_by_text("Top bid", exact=True))).to_contain_text("65,012")
    await expect(fields.filter(has=page.get_by_text("Top ask", exact=True))).to_contain_text("Unavailable")
    finance = details.get_by_role("region", name="Public collateral and margin evidence")
    async with page.expect_response("**/generalized-paper/scoped-profile") as resolution:
        await details.get_by_role("button", name="Resolve financial evidence").click()
    assert (await resolution.value).ok
    await expect(finance.get_by_text("USDC · token index 1", exact=True)).to_be_visible()
    assert provider_calls()[-1] == ("spotMeta", "")
    await select_namespace("")
    await expect(panel.get_by_role("button", name="Details for BTC")).to_be_visible()
    before_retained = provider_calls()
    await namespace.select_option("retained")
    await market_search.fill("xyz:GOLD")
    await expect(panel.get_by_role("button", name="Details for xyz:GOLD")).to_be_visible()
    assert provider_calls() == before_retained
    report["provider_checkpoints"]["retained_scope_selection"] = len(provider_calls())
    await namespace.select_option("dex:")
    await market_search.fill("")
    await expect(panel.get_by_role("button", name="Details for BTC")).to_be_visible()
    await panel.get_by_role("combobox", name="Listing", exact=True).select_option("DELISTED")
    await expect(panel.get_by_role("table").get_by_role("row").nth(1)).to_contain_text("OLD")
    await expect(panel.get_by_role("table").get_by_role("row").nth(1)).to_contain_text("Delisted")
    await panel.get_by_role("combobox", name="Listing", exact=True).select_option("")
    passed("Partial inventory, isolated provider error, retained-scope search and one-sided selected book")

    await panel.get_by_role("button", name="Details for BTC").click()
    await expect(details.get_by_text("HYPERLIQUID:MAINNET:CORE_PERP::BTC")).to_be_visible()
    await expect(details.get_by_text("Available · current public evidence", exact=True)).to_be_visible()
    await expect(details.get_by_text("Candidate · Unavailable · scenario required", exact=True)).to_be_visible()
    await expect(details.get_by_text("Restricted · signed venue evidence required", exact=True)).to_be_visible()
    await expect(fields.filter(has=page.get_by_text("Funding / hour", exact=True))).to_contain_text("-0.01%")
    await expect(fields.filter(has=page.get_by_text("Oracle price", exact=True))).to_contain_text("Unavailable")
    await pages.get_by_role("button", name="Next", exact=True).click()
    await expect(panel.get_by_role("button", name="Details for BTC")).to_have_count(0)
    await expect(details.get_by_role("heading", name="BTC details")).to_be_visible()
    await panel.get_by_role("button", name="Observe this page").click()
    await expect(panel.get_by_role("combobox", name="Financial sort")).to_be_visible()
    assert observations[-1]["count"] > 1 and not observations[-1]["book"], observations
    await pages.get_by_role("button", name="Previous").click()
    await expect(panel.get_by_role("button", name="Details for BTC")).to_have_attribute("aria-pressed", "true")
    await panel.get_by_role("button", name="Observe this page").click()
    await expect(panel.get_by_role("table").get_by_text("65,012.5", exact=True)).to_be_visible()
    await panel.get_by_role("combobox", name="Financial sort").select_option("mark_price")
    await expect(panel.get_by_role("table").get_by_role("row").nth(1)).to_contain_text("BTC")
    await expect(panel.get_by_role("columnheader", name="Mark / base")).to_have_attribute("aria-sort", "descending")
    capability = panel.get_by_role("combobox", name="Page capability")
    await capability.select_option("OBSERVED")
    await expect(panel.get_by_role("button", name="Details for BTC")).to_be_visible()
    await expect(panel.get_by_role("button", name="Details for ZZ00")).to_have_count(0)
    await capability.select_option("")
    report["provider_checkpoints"]["page_and_selected_observations"] = len(provider_calls())
    passed("Financial sorting uses the explicit page observation cohort while off-page Details and its selected book remain available")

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
    await expect(panel.get_by_role("button", name="Details for BTC")).to_be_visible()
    await panel.get_by_role("button", name="Details for BTC").click()
    await page.route(market_url, replace_generation)
    await pages.get_by_role("button", name="Next", exact=True).click()
    await expect(panel.get_by_text("Discovery generation expired or is unavailable.", exact=False)).to_be_visible()
    await expect(details).to_have_count(0)
    await expect(pages.get_by_role("button", name="Next", exact=True)).to_be_disabled()
    await page.unroute(market_url, replace_generation)
    await page.get_by_role("button", name="Restart discovery").click()
    await expect(panel.get_by_role("button", name="Details for BTC")).to_be_visible()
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
    await page.clock.fast_forward(31_000)
    await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    await expect(fields.filter(has=page.get_by_text("Mark price", exact=True))).to_contain_text("Stale")
    await expect(fields.filter(has=page.get_by_text("Top bid", exact=True))).to_contain_text("Stale")
    await page.clock.set_system_time(datetime.now(UTC))
    await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    passed("Late selected observation is discarded and both observation clocks expire their own values")

    refresh = page.get_by_role("button", name="Refresh public observations")
    before_hidden = len(observations)
    await page.evaluate("""() => {
      Object.defineProperty(document, 'hidden', {configurable: true, value: true});
      document.dispatchEvent(new Event('visibilitychange'));
    }""")
    await refresh.evaluate("button => button.click()")
    await page.clock.run_for(300)
    assert len(observations) == before_hidden
    await page.evaluate("""() => {
      delete document.hidden;
      document.dispatchEvent(new Event('visibilitychange'));
    }""")
    passed("Hidden document refuses a public-observation refresh")

    before_refresh = len(provider_calls())
    async with page.expect_response(observation_url) as first_refresh:
        await refresh.click()
    assert (await first_refresh.value).ok
    after_first_refresh = len(provider_calls())
    async with page.expect_response(observation_url) as second_refresh:
        await refresh.click()
    assert (await second_refresh.value).ok
    assert after_first_refresh - before_refresh <= 2
    assert len(provider_calls()) == after_first_refresh
    report["selected_refresh_provider_deltas"] = [after_first_refresh - before_refresh, 0]
    passed("Repeated selected refresh reuses the provider cooldown and requests only one book per call")

    async def changed_metadata(route):
        assert route.request.post_data_json["refresh"] is True
        await route.fulfill(status=409, json={"detail": "METADATA_CHANGED"})

    await page.route(observation_url, changed_metadata)
    await refresh.click()
    await expect(panel.get_by_text("Discovery generation expired or is unavailable.", exact=False)).to_be_visible()
    await expect(details).to_have_count(0)
    await expect(pages).to_have_count(0)
    await page.unroute(observation_url, changed_metadata)
    await page.get_by_role("button", name="Restart discovery").click()
    for mode in ("Starter", "Pro", "Institutional"):
        await choose_mode(mode)
        await expect(panel.get_by_role("button", name="Details for BTC")).to_be_visible()
    await panel.get_by_role("button", name="Details for BTC").click()
    await expect(details.get_by_text("Market capabilities")).to_be_visible()
    before_modes = provider_calls()
    for mode in ("Starter", "Pro", "Institutional"):
        await choose_mode(mode)
        await expect(details.get_by_role("heading", name="BTC details")).to_be_visible()
    assert provider_calls() == before_modes
    report["provider_checkpoints"]["mode_switching"] = len(provider_calls())
    await panel.get_by_role("button", name="Observe this page").click()
    await expect(panel.get_by_role("table").get_by_text("65,012.5", exact=True)).to_be_visible()
    await capture("scoped-evidence", ".marketExplorer", viewports=((320, 800), *explorer.VIEWPORTS))
    await capture("market-results", ".marketExplorer", anchor=panel.locator(".explorerFinancialControls"),
                  viewports=((390, 844), (1440, 1000)))
    await capture("selected-market", ".scopedMarketDetails", anchor=details, viewports=((1440, 1000),))
    await check_zoom(page, panel, report, passed)
    assert all((method, path) in {("GET", MARKETS), ("GET", NAMESPACES), ("POST", OBSERVATIONS)}
               for method, path in requested), requested
    report["scoped_requests"] = requested
    report["observation_request_sizes"] = observations
    passed("Generation restart clears invalidated evidence and restores read-only scoped Details in all modes")
    await scoped_paper(page, report, choose_mode, capture, passed, requested, provider_calls)
    report["provider_operations"] = dict(Counter(method for method, _ in provider_calls()))
    report["provider_calls"] = provider_calls()


async def check_zoom(page, panel, report, passed):
    base = await page.evaluate("({width: innerWidth, dpr: devicePixelRatio})")
    settings = await page.context.new_page()
    await settings.goto("chrome://settings/appearance")
    zoom = settings.get_by_role("combobox", name="Page zoom")
    try:
        await zoom.select_option("2")
        await page.bring_to_front()
        await page.wait_for_function("dpr => devicePixelRatio === dpr * 2", arg=base["dpr"])
        measured = await page.evaluate("({width: innerWidth, content: document.documentElement.scrollWidth, dpr: devicePixelRatio})")
        assert abs(measured["width"] * 2 - base["width"]) <= 2, measured
        assert measured["content"] <= measured["width"] + 1, measured
        details = panel.get_by_role("button", name="Details for BTC")
        await details.focus()
        await page.keyboard.press("Shift+Tab")
        await page.keyboard.press("Tab")
        await expect(details).to_be_focused()
        assert await details.evaluate("button => button.matches(':focus-visible')")
        report["zoom_200"] = {"before": base, "after": measured}
        passed("Actual 200% Chromium zoom maintains layout and keyboard focus")
    finally:
        await zoom.select_option("1")
        await page.wait_for_function("dpr => devicePixelRatio === dpr", arg=base["dpr"])
        await settings.close()


async def scoped_paper(page, report, choose_mode, capture, passed, requested, provider_calls):
    panel = page.get_by_role("region", name="Discovered markets")
    details = panel.get_by_role("region", name="Selected market details")
    await choose_mode("Starter")
    await page.clock.set_system_time(datetime.now(UTC))
    async with page.expect_response(f"**{OBSERVATIONS}") as refreshed:
        await details.get_by_role("button", name="Refresh public observations").click()
    assert (await refreshed.value).ok
    await expect(details.get_by_text("65,012.5", exact=True)).to_be_visible()
    before_handoff = provider_calls()
    requests = []
    page.on("request", lambda request: requests.append((request.method, urlsplit(request.url).path)))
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
    assert ("POST", OBSERVATIONS) not in requests
    assert ("GET", "/api/v1/market-universe") not in requested
    assert provider_calls() == before_handoff
    report["provider_checkpoints"]["research_handoff"] = len(before_handoff)
    passed("Keyboard handoff preserves scoped identity and public evidence, with blank synthetic inputs and no automatic run")

    await choose_mode("Pro")
    workspace = page.get_by_role("region", name="Generalized PAPER research")
    check = workspace.get_by_role("button", name="Check PAPER eligibility")
    run = workspace.get_by_role("button", name="Run local PAPER")
    preset = workspace.get_by_role("button", name="Load hypothetical family preset")
    family = workspace.get_by_role("combobox", name="Research asset family")
    model = workspace.get_by_role("combobox", name="AMM model", exact=True)
    run_results = []
    run_path = "**/generalized-paper/run"

    async def capture_run(route):
        response = await route.fetch()
        # Capture before releasing the result, which can navigate the workspace.
        run_results.append(await response.json() if response.ok else await response.text())
        await route.fulfill(response=response)

    await page.route(run_path, capture_run)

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
    async with page.expect_response(run_path) as response:
        await run.click()
    cp = await response.value
    assert cp.ok, run_results[-1]
    cp_wire = run_results[-1]
    receipt = cp.headers["x-research-job-id"]
    result = workspace.get_by_role("region", name="PAPER result evidence")
    await expect(result.get_by_role("status")).to_contain_text("BTC")
    await expect(result.get_by_text("Modeled maker fee 2 bps", exact=False)).to_be_visible()
    assert cp_wire["proposal"]["asset_amm_policy"]["controls"]["amm_model"] == "CONSTANT_PRODUCT"
    passed("Explicit Constant Product preflight and local worker use an edited fee assumption and reject an invalid price grid")

    await choose_mode("Institutional")
    await model.select_option("CONCENTRATED")
    await expect(run).to_be_disabled()
    await preset.click()
    await check.click()
    await expect_admitted()
    async with page.expect_response(run_path) as response:
        await run.click()
    cl = await response.value
    assert cl.ok, run_results[-1]
    cl_wire = run_results[-1]
    assert cl_wire["proposal"]["asset_amm_policy"]["controls"]["amm_model"] == "CONCENTRATED"
    assert cl_wire["result_fingerprint"] != cp_wire["result_fingerprint"]
    await page.unroute(run_path, capture_run)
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
        await panel.get_by_role("searchbox", name="Search namespaces").fill("xyz")
        await panel.get_by_role("combobox", name="Namespace", exact=True).select_option("dex:xyz")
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
    args.output.mkdir(parents=True, exist_ok=True)
    provider_log = args.output.resolve() / "provider-calls.jsonl"
    provider_log.write_text("")
    os.environ["PHASE206_PROVIDER_LOG"] = str(provider_log)
    explorer.run_suite(args, acceptance, backend_app="browser-phase2001:fixture_app", extra_writes=(
        OBSERVATIONS, *(PAPER + suffix for suffix in ("/scoped-profile", "/preset", "/asset-policy/preview", "/eligibility", "/run")),
    ))
