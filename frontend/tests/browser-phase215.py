"""Exercise the structured institutional terminal with the real unsigned research worker."""
import argparse
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from importlib import import_module
import json
import os
from pathlib import Path

from playwright.async_api import expect

portfolio = import_module("browser-phase212")
explorer, PORTFOLIO = portfolio.explorer, portfolio.PORTFOLIO
PRESET = "/api/v1/generalized-paper/preset"
VIEWPORTS = ((320, 750), *explorer.VIEWPORTS)
DISCOVERY_LIFETIME = 600


async def acceptance(page, report, choose_mode, capture, passed):
    page.set_default_timeout(30_000)
    await page.goto(explorer.BASE + "/#/portfolio-research")
    for mode in ("Starter", "Pro", "Institutional"):
        await choose_mode(mode)
        await expect(page.get_by_role("heading", name="Portfolio Research", exact=True)).to_be_visible()
    await page.get_by_text("Generalized portfolio execution", exact=True).click()
    builder = page.get_by_role("region", name="Portfolio builder")
    await builder.get_by_role("button", name="Browse qualified markets").click()
    namespace = builder.get_by_role("combobox", name="Namespace", exact=True)
    market = builder.get_by_role("combobox", name="Market", exact=True)
    ns_search = builder.get_by_role("textbox", name="Find namespace")
    market_search = builder.get_by_role("textbox", name="Search retained namespace")
    add = builder.get_by_role("button", name="Add market from preset")
    validate = page.get_by_role("button", name="Validate generalized portfolio")
    run = page.get_by_role("button", name="Run generalized PAPER portfolio")
    writes = report["writes"]
    bodies = {}

    async def retain_response(route):
        response = await route.fetch(timeout=90_000)
        bodies[route.request.url] = await response.body()
        await route.fulfill(response=response)

    for path in (PRESET, PORTFOLIO + "/preview", PORTFOLIO + "/run", PORTFOLIO + "/stress"):
        await page.route(f"**{path}", retain_response)

    async def select_option(select, label):
        await expect(select.get_by_role("option", name=label, exact=True)).to_be_attached()
        await select.select_option(label=label)

    async def add_leg(coin, curve, family, allocation):
        await select_option(market, coin)
        await builder.get_by_label("Declared asset family").select_option(family)
        await builder.get_by_label("AMM curve").select_option(curve)
        await builder.get_by_label("Synthetic reference price").fill("100")
        await builder.get_by_label("Allocated PAPER capital").fill(allocation)
        await builder.get_by_label("Minimum notional", exact=True).first.fill("10")
        await expect(add).to_be_enabled()
        async with page.expect_response(f"**{PRESET}") as response:
            await add.click()
        preset = await response.value
        assert preset.ok, bodies[preset.url][:2000]
        payload = preset.request.post_data_json
        assert payload["identity"]["instrument_name"] == coin.split(":")[-1]
        assert payload["amm_model"] == curve
        await expect(add).to_be_disabled()

    await builder.get_by_role("button", name="Next namespaces").click()
    await expect(namespace.get_by_role("option", name="wide64", exact=True)).to_be_attached()
    await builder.get_by_role("button", name="Previous namespaces").click()
    await ns_search.fill("wide64")
    await select_option(namespace, "wide64")
    await expect(market.get_by_role("option", name="wide64:ASSET000", exact=True)).to_be_attached()
    await builder.get_by_role("button", name="Next markets").click()
    await expect(market.get_by_role("option", name="wide64:ASSET012", exact=True)).to_be_attached()
    await market_search.fill("ASSET131")
    await expect(market.get_by_role("option", name="wide64:ASSET131", exact=True)).to_be_attached()
    await market_search.fill("")
    await select_option(namespace, "Core")
    await add_leg("BTC", "CONSTANT_PRODUCT", "CRYPTO", "34000")
    await expect(builder.get_by_text("BTC · Constant Product · pool-core-1", exact=True)).to_be_visible()
    await builder.get_by_role("combobox", name="Capital pool").select_option("pool-core-1")
    await add_leg("DOGE", "CONSTANT_PRODUCT", "CRYPTO", "20000")
    doge = builder.get_by_text("DOGE · Constant Product · pool-core-1", exact=True)
    await doge.click()
    await builder.get_by_role("button", name="Remove DOGE", exact=True).click()
    await expect(doge).to_have_count(0)
    await select_option(market, "BTC")
    await builder.get_by_label("Synthetic reference price").fill("100")
    await expect(add).to_be_disabled()
    await ns_search.fill("xyz")
    await select_option(namespace, "xyz")
    await add_leg("xyz:GOLD", "CONCENTRATED", "COMMODITY", "34000")
    await expect(builder.get_by_text("xyz:GOLD · Concentrated Liquidity · pool-xyz-1", exact=True)).to_be_visible()
    preset_writes = [PRESET] * 3
    assert writes == preset_writes
    passed("Structured Core and HIP-3 selection uses bounded search, pagination, real scoped presets and duplicate prevention")

    await builder.get_by_label("Portfolio name").fill("institutional-browser-acceptance")
    await builder.get_by_label("Modeled frames").fill("12")
    await builder.get_by_label("Modeled UTC start").fill("2020-01-01T00:00:00Z")
    pool_core, pool_xyz = [builder.locator("section.institutionalLeg").filter(has=page.get_by_role("heading", name=prefix, exact=False))
                           for prefix in ("pool-core-1", "pool-xyz-1")]
    await pool_core.get_by_label("Initial partition capital").fill("50000")
    await pool_xyz.get_by_label("Initial partition capital").fill("20")
    await pool_xyz.get_by_label("Declared native unit").select_option("EXCHANGE_ASSET")
    await pool_xyz.get_by_label("Declared token symbol").fill("ETH")
    await pool_xyz.get_by_label("Declared token identity").fill("synthetic:eth")
    gold = builder.locator("details.institutionalLeg").filter(has_text="xyz:GOLD")
    await gold.locator("summary").first.click()
    await gold.get_by_label("Allocation (ETH)").fill("15")
    await gold.get_by_label("PAPER units per partition unit").fill("2500")
    await gold.get_by_label("Retained trace points").fill("3")
    await builder.get_by_role("button", name="Add explicit valuation").click()
    await builder.get_by_label("Explicit directed rate").nth(0).fill("2500")
    await builder.get_by_role("button", name="Add explicit valuation").click()
    await builder.get_by_label("Explicit directed rate").nth(1).fill("2500")
    await builder.get_by_label("Valuation UTC").nth(1).fill("2020-01-01T00:00:11Z")
    await expect(builder.get_by_text("2 of 8 directed valuation rows.", exact=False)).to_be_visible()
    add_rate = builder.get_by_role("button", name="Add explicit valuation")
    remove_rate = builder.get_by_role("button", name="Remove valuation")
    for _ in range(6):
        await add_rate.click()
    await expect(add_rate).to_be_disabled()
    for _ in range(6):
        await remove_rate.last.click()
    await expect(add_rate).to_be_enabled()
    await expect(builder.get_by_role("region", name="Portfolio workload budget").get_by_text("24 / 960")).to_be_visible()
    await expect(run).to_be_disabled()
    assert writes == preset_writes
    await capture("institutional-builder", ".institutionalBuilder", anchor=builder, viewports=VIEWPORTS)
    assert await builder.locator("input:visible,select:visible,textarea:visible").evaluate_all(
        "controls => controls.every(control => control.labels.length || control.getAttribute('aria-label'))")
    passed("Structured controls retain independent capital, mixed units, explicit rates and workload evidence before admission")

    async def submit(button, path):
        async with page.expect_response(f"**{path}", timeout=90_000) as pending:
            await button.click()
        response = await pending.value
        assert response.ok, (response.status, bodies[response.url][:2000])
        return response

    prepared = await submit(validate, PORTFOLIO + "/preview")
    body = json.loads(bodies[prepared.url])
    assert [row["unallocated_reserve"] for row in body["accounting"]] == ["16000", "5"], body["accounting"]
    await expect(run).to_be_enabled()
    await builder.get_by_label("Portfolio name").fill("changed")
    await builder.get_by_label("Portfolio name").fill("institutional-browser-acceptance")
    await expect(run).to_be_disabled()
    prepared = await submit(validate, PORTFOLIO + "/preview")
    body = json.loads(bodies[prepared.url])
    await expect(run).to_be_enabled()
    completed = await submit(run, PORTFOLIO + "/run")
    result = json.loads(bodies[completed.url])
    assert completed.request.post_data_json == {"config": body["config"], "expected": body["binding"], "evaluated_at": body["evaluated_at"]}
    summary = page.get_by_role("region", name="Generalized portfolio result")
    await expect(summary.get_by_text("Concentrated Liquidity", exact=True)).to_be_visible(timeout=30_000)
    await summary.get_by_label("Equity view").select_option("__reporting__")
    await summary.get_by_text("Inspect chart observations", exact=True).click()
    table = summary.get_by_role("table").filter(has=page.get_by_role("columnheader", name="Modeled equity"))
    await expect(table.get_by_role("row").nth(2)).to_contain_text("Unavailable")
    await expect(table.get_by_role("row").nth(12)).not_to_contain_text("Unavailable")
    closing = (await table.get_by_role("row").nth(12).get_by_role("cell").last.inner_text()).split()[0]
    assert Decimal(closing) == Decimal(result["execution"]["equity"]["exact_complete_total"])
    await summary.get_by_role("button", name="Reset Modeled equity chart view").click()
    async with page.expect_download() as export:
        await summary.get_by_role("button", name="Export research result JSON").click()
    exported = json.loads((await (await export.value).path()).read_text())
    assert exported == result
    await expect(summary.get_by_role("region", name="Captured research provenance")).to_be_visible()
    passed("Explicit revalidation binds the run, and actual mixed-unit results retain chart gaps, provenance and an exact export")

    await page.get_by_text("Configure generalized portfolio stress", exact=True).click()
    form = page.get_by_role("form", name="Hypothetical scenario")
    await form.get_by_label("Shock type").select_option("COLLATERAL_DEVALUATION")
    await form.get_by_label("Unchanged frames before onset").fill("1")
    await form.get_by_label("Shock duration in frames").fill("11")
    await form.get_by_label("pool-xyz-1 (ETH)").fill("0.8")
    comparison_response = await submit(form.get_by_role("button", name="Run baseline and stress"), PORTFOLIO + "/stress")
    stress = json.loads(bodies[comparison_response.url])
    comparison = page.get_by_role("region", name="Generalized portfolio stress comparison")
    await expect(comparison.get_by_role("rowheader", name="closing · collateral valuation effect")).to_be_visible(timeout=30_000)
    timeline = comparison.get_by_role("region", name="Scenario-wide risk and native equity")
    await expect(timeline.get_by_text("Closing portfolio assessment", exact=True)).to_have_count(2)
    await timeline.get_by_label("Equity view").select_option("__reporting__")
    await timeline.get_by_text("Inspect chart observations", exact=True).click()
    table = timeline.get_by_role("table").filter(has=page.get_by_role("columnheader", name="Stress equity"))
    await expect(table.get_by_role("row").nth(2)).to_contain_text("Unavailable")
    await expect(table.get_by_role("row").nth(12)).not_to_contain_text("Unavailable")
    closing = await table.get_by_role("row").nth(12).get_by_role("cell").all_text_contents()
    for index, arm in ((2, "baseline"), (3, "stressed")):
        assert Decimal(closing[index].split()[0]) == Decimal(stress[arm]["finance"]["closing"]["equity"]["exact_complete_total"])
    await comparison.get_by_text("Stress market evidence", exact=True).click()
    market_evidence = comparison.get_by_role("region", name="Stress evidence for xyz:GOLD")
    await market_evidence.get_by_text("Five supervisory recommendations", exact=True).click()
    await expect(market_evidence.get_by_text("Predictive SHADOW", exact=False)).to_be_visible()
    await comparison.get_by_text("Three observational advisers", exact=True).click()
    await expect(comparison.get_by_text("Quote Economics · unsupported", exact=False).first).to_be_visible()
    await capture("institutional-stress", ".generalizedPortfolio", anchor=timeline, viewports=VIEWPORTS)
    passed("Actual collateral devaluation renders an independent stress arm, closing assessment, chart gaps and agent limitations")

    report["client_rejections"] = await page.evaluate("""async ({response, request, portfolio, run}) => {
      const {checkedGeneralizedPortfolioStress} = await import('/src/utils/generalizedPortfolioStress.ts');
      const {checkedGeneralizedPortfolioResult} = await import('/src/utils/generalizedPortfolio.ts');
      const {researchFingerprint} = await import('/src/utils/researchFingerprint.ts');
      const rejected = [];
      const reject = async (name, checked) => {
        try { await checked(); } catch { rejected.push(name); return; }
        throw new Error('Accepted inconsistent research evidence: ' + name);
      };
      await checkedGeneralizedPortfolioResult(portfolio, run);
      await checkedGeneralizedPortfolioStress(response, request);
      await reject('stale preview binding', () => checkedGeneralizedPortfolioResult(portfolio,
        {...run, expected: {...run.expected, preview_fingerprint: '0'.repeat(64)}}));
      await reject('result fingerprint', () => checkedGeneralizedPortfolioResult(
        {...portfolio, result_fingerprint: '0'.repeat(64)}, run));
      const inconsistent = [
        ['comparison omission in both arms', value => {
          delete value.baseline.finance.closing.equity;
          delete value.stressed.finance.closing.equity;
          value.comparison = value.comparison.filter(row => row.metric !== 'closing.equity');
        }],
        ['comparison value', value => { value.comparison.find(row => row.metric === 'closing.equity').stressed = '0'; }],
        ['malformed nested shape', value => { value.stressed.finance.markets = null; }],
        ['malformed closing risk evidence', value => { value.stressed.finance.risk.known_breaches = null; }],
        ['wrong partition', value => { value.stressed.finance.markets[1].partition_id = value.stressed.finance.markets[0].partition_id; }],
        ['same ticker with substituted token identity', value => {
          value.stressed.finance.markets[1].unit.asset_reference = 'other:eth';
        }],
        ['different recommendation frame', value => { value.agents.stressed[0].latest_recommendation_sequence = 1; }],
        ['wrong recommendation role', value => {
          value.stressed.execution.supervisor_recommendations[value.agents.stressed[0].latest_recommendation_indices[0]].agent = 'TOXIC_FLOW';
        }],
        ['sub-millisecond frame shift', value => {
          value.stressed.execution.frames[0].timestamp = value.stressed.execution.frames[0].timestamp.replace('Z', '.000001Z');
        }],
        ['off-clock collateral chart observation', value => {
          const point = value.stressed.finance.collateral_valuation_history[0];
          point.timestamp = point.timestamp.replace('Z', '.000001Z');
        }],
        ['scenario fingerprint', value => { value.scenario_fingerprint = '0'.repeat(64); }],
      ];
      for (const [name, mutate] of inconsistent) {
        const value = structuredClone(response);
        mutate(value);
        const {result_fingerprint, ...material} = value;
        value.result_fingerprint = await researchFingerprint(material);
        await reject(name, () => checkedGeneralizedPortfolioStress(value, request));
      }
      return rejected;
    }""", {"response": stress, "request": comparison_response.request.post_data_json,
           "portfolio": result, "run": completed.request.post_data_json})
    passed("Client validators refuse inconsistent variants of the actual accepted portfolio and comparison bodies")

    before = await page.evaluate("({width: innerWidth, dpr: devicePixelRatio})")
    if report["browser"].startswith("Chrome/"):
        settings = await page.context.new_page()
        await settings.goto("chrome://settings/appearance")
        zoom = settings.get_by_role("combobox", name="Page zoom")
        try:
            await zoom.select_option("2")
            await page.bring_to_front()
            await page.wait_for_function("dpr => devicePixelRatio === dpr * 2", arg=before["dpr"])
            after = await page.evaluate("({width: innerWidth, content: document.documentElement.scrollWidth, dpr: devicePixelRatio})")
            assert abs(after["width"] * 2 - before["width"]) <= 2 and after["content"] <= after["width"] + 1, after
            control = timeline.get_by_label("Equity view")
            await control.focus()
            await page.keyboard.press("Shift+Tab")
            await page.keyboard.press("Tab")
            await expect(control).to_be_focused()
            assert await control.evaluate("el => el.matches(':focus-visible')")
            report["zoom_200"] = {"before": before, "after": after}
        finally:
            await zoom.select_option("1")
            await settings.close()
        passed("Actual Chromium 200% zoom fits the layout and preserves keyboard focus")

    await page.clock.install()
    await page.clock.fast_forward((DISCOVERY_LIFETIME + 1) * 1000)
    await expect(run).to_be_disabled()
    await expect(builder.get_by_text("Generation expired. Restart before selecting.", exact=True)).to_be_visible()
    await page.get_by_text("Restore previous research", exact=True).click()
    history = page.get_by_role("combobox", name="Research job")
    restored = page.get_by_role("region", name="Restored research")
    for response, label in ((completed, "Generalized portfolio result"), (comparison_response, "Generalized portfolio stress comparison")):
        await history.select_option(response.headers["x-research-job-id"])
        await expect(restored.get_by_role("region", name=label).get_by_text("Receipt ID", exact=False)).to_be_visible(timeout=30_000)
    await page.clock.set_system_time(datetime.now(UTC))
    await builder.get_by_role("button", name="Restart discovery").click()
    await expect(market.get_by_role("option", name="xyz:GOLD", exact=True)).to_be_attached()
    assert writes == [*preset_writes, PORTFOLIO + "/preview", PORTFOLIO + "/preview", PORTFOLIO + "/run", PORTFOLIO + "/stress"], writes
    report["provider_calls"] = dict(Counter(tuple(json.loads(line))[0] for line in Path(os.environ["PHASE206_PROVIDER_LOG"]).read_text().splitlines()))
    report["results"] = {"portfolio": result["result_fingerprint"], "stress": stress["result_fingerprint"]}
    passed("Both durable receipts open after scope expiry, and explicit discovery restart allows selection without new simulation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    explorer.add_arguments(parser)
    parser.add_argument("--engine", choices=("chromium", "firefox", "webkit"), default="chromium")
    args = parser.parse_args()
    args.scoped_only = True
    args.output.mkdir(parents=True, exist_ok=True)
    provider_log = args.output.resolve() / "provider-calls.jsonl"
    provider_log.write_text("")
    os.environ["PHASE206_PROVIDER_LOG"] = str(provider_log)
    os.environ["PHASE206_SCOPE_CACHE_SECONDS"] = str(DISCOVERY_LIFETIME)
    explorer.run_suite(args, acceptance, backend_app="browser-phase2001:fixture_app",
                       extra_writes=(PRESET, PORTFOLIO + "/preview", PORTFOLIO + "/run", PORTFOLIO + "/stress"))
