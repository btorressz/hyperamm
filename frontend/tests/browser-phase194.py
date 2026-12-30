"""Chromium checks against real local Phase 19.4 owners and proxy."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend/tests")]

from app.config import Settings
from app.recovery import backup
from app.research_replay.storage import _filename
from test_phase194_recovery import configure, fill_historical, fill_venue, provision, serve

VITE = """
import { createServer } from 'vite';
const [frontend, backend] = process.argv.slice(1);
const server = await createServer({server: {
  host: '127.0.0.1', port: Number(frontend), strictPort: true,
  proxy: {'/api': 'http://127.0.0.1:' + backend,
          '/ws': {target: 'ws://127.0.0.1:' + backend, ws: true}}
}});
await server.listen();
"""


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


@contextmanager
def frontend(front_port, backend_port, log):
    with log.open("wb") as stream:
        proc = subprocess.Popen(["node", "--input-type=module", "-e", VITE, str(front_port), str(backend_port)],
                                cwd=ROOT / "frontend", stdout=stream, stderr=subprocess.STDOUT)
        origin = f"http://127.0.0.1:{front_port}"
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and proc.poll() is None:
                try:
                    if httpx.get(origin, timeout=.5).is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError(log.read_text()[-4000:])
            yield origin
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


def main(args):
    output = args.output.resolve()
    output.mkdir(exist_ok=True, parents=True)
    before_errors = []
    report = {"checks": [], "viewports": [], "page_errors": before_errors}
    front_port, backend_port = free_port(), free_port()

    def passed(text):
        report["checks"].append(text)
        print("PASS " + text, flush=True)

    with TemporaryDirectory(prefix="browser-stores-", dir=output) as directory, sync_playwright() as pw:
        private = Path(directory)
        cors = f"http://127.0.0.1:{front_port}"
        config = configure(private).model_copy(update={"cors_origins": cors})
        roots = backup.configured(config)
        fill_venue(roots["venue"])
        fill_historical(roots["historical"])
        with frontend(front_port, backend_port, output / "vite.log") as origin:
            browser = pw.chromium.launch_persistent_context(
                private / "chromium-profile", executable_path=args.chromium, headless=True,
                args=["--no-sandbox"], viewport={"width": 1440, "height": 950})
            report["browser"] = browser.browser.version
            page = browser.new_page()
            page.set_default_timeout(20000)
            page.on("pageerror", lambda failure: before_errors.append(str(failure)))
            writes = []
            page.on("request", lambda entry: writes.append(entry.url) if entry.method in ("POST", "PUT", "DELETE") else None)

            def settings():
                page.goto(origin + "/#/settings")
                page.reload()
                return page.get_by_role("region", name="System Recovery & Storage")

            def refresh(panel):
                button = panel.get_by_role("button", name="Refresh recovery status")
                expect(button).to_have_attribute("aria-disabled", "false")
                button.click()
                expect(button).to_have_attribute("aria-disabled", "false")

            with serve(Settings(_env_file=None, cors_origins=cors), output / "unconfigured.log", port_number=backend_port, simulate_redis_failure=False):
                panel = settings()
                expect(panel.get_by_text("Unconfigured", exact=True)).to_have_count(5)
                passed("Unconfigured storage and backup surface in Settings")

            with serve(config, output / "original.log", port_number=backend_port, simulate_redis_failure=False) as http:
                result = http.post("/api/v1/simulation/run", json={"frames": 4})
                assert result.is_success
                job = result.headers["X-Research-Job-Id"]
                receipt = http.get(f"/api/v1/research-jobs/{job}/result").json()
                panel = settings()
                expect(panel.get_by_text("Quarantined", exact=True)).to_have_count(2)
                expect(panel.get_by_text("Signed TESTNET blocked.", exact=True)).to_be_visible()
                expect(panel.get_by_text("No published backup", exact=True)).to_be_visible()
                expect(page.get_by_text("CURRENT OBSERVATION", exact=True).first).to_be_visible(timeout=20000)
                passed("Configured research and vault with unresolved venue quarantine")

            expect(page.get_by_text("HISTORICAL / WAITING", exact=True).first).to_be_visible()
            refresh(panel)
            expect(panel.get_by_text("Recovery status unavailable.", exact=False)).to_be_visible()
            passed("Backend shutdown disconnects terminal and fails the recovery refresh safely")

            seal = backup.create_backup(config)
            source = Path(config.recovery_backup_root) / ("backup-" + seal.manifest.backup_id)
            staging = provision(private, "staging")
            backup.stage_restore(source, staging, config)
            restored = staging / ("restore-" + seal.manifest.backup_id)

            with serve(config, output / "restart.log", port_number=backend_port, simulate_redis_failure=False) as http:
                refresh(panel)
                expect(panel.get_by_role("heading", name="Last validated backup")).to_be_visible()
                expect(panel.get_by_text("Verified", exact=True)).to_have_count(3)
                expect(panel.get_by_text("Captured ", exact=False)).to_be_visible()
                button = panel.get_by_role("button", name="Refresh recovery status")
                button.focus()
                page.keyboard.press("Enter")
                expect(button).to_be_focused()
                expect(panel.get_by_role("status").first).to_contain_text("Storage check complete")

                for width in (390, 768, 1024, 1440, 1920):
                    page.set_viewport_size({"width": width, "height": 950})
                    metrics = page.evaluate("({viewport:innerWidth, scroll:document.documentElement.scrollWidth})")
                    assert metrics["scroll"] <= metrics["viewport"] + 1, metrics
                    report["viewports"].append(metrics)
                    if width in (390, 1440):
                        page.evaluate("window.scrollTo(0, 0)")
                        page.screenshot(path=output / f"recovery-{width}.png", full_page=True)

                page.set_viewport_size({"width": 1440, "height": 950})
                before = page.evaluate("({width:innerWidth,dpr:devicePixelRatio})")
                chrome = page.context.new_page()
                chrome.goto("chrome://settings/appearance")
                chrome.get_by_role("combobox", name="Page zoom").select_option("2")
                chrome.close()
                page.bring_to_front()
                page.wait_for_function("ratio => devicePixelRatio === ratio * 2", arg=before["dpr"])
                after = page.evaluate("({width:innerWidth,dpr:devicePixelRatio,scroll:document.documentElement.scrollWidth})")
                assert abs(after["width"] * 2 - before["width"]) <= 2 and after["scroll"] <= after["width"] + 1
                report["zoom"] = {"before": before, "after": after}
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=output / "recovery-200-percent.png")
                if args.axe:
                    page.add_script_tag(path=args.axe)
                    audit = panel.evaluate("""async panel => {
                      const result = await axe.run(panel, {runOnly: {type: 'tag', values: [
                        'wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'
                      ]}});
                      return {version: axe.version, violations: result.violations.map(item => item.id),
                              manual: result.incomplete.map(item => item.id)};
                    }""")
                    report["axe"] = audit
                    assert not audit["violations"], audit
                passed("Verified backup, keyboard refresh and live status, five widths and actual browser zoom")

                for slug in ("logs", "risk"):
                    page.goto(origin + "/#/" + slug)
                    link = page.get_by_role("link", name="Recovery and storage in Settings")
                    expect(link).to_be_visible()
                    link.click()
                    expect(panel).to_be_visible()
                assert http.post("/api/v1/risk/kill").json()["kill_switch_active"]
                passed("Logs and Risk links and emergency Kill remain available")

                body = roots["historical"] / _filename("btc-capture")
                body.with_suffix(".manifest").unlink()
                head = roots["research"] / "head"
                old_head = head.read_bytes()
                try:
                    head.write_bytes(b"0" * 64)
                    refresh(panel)
                    expect(panel.get_by_text("A historical dataset requirement or integrity manifest is missing.")).to_be_visible()
                    expect(panel.get_by_text("Local storage evidence failed validation.")).to_be_visible()
                    report_text = panel.inner_text()
                    assert str(private) not in report_text
                finally:
                    # Leave the original live owner consistent for clean teardown.
                    head.write_bytes(old_head)
                    body.with_suffix(".manifest").write_bytes(body.with_suffix(".required").read_bytes())
                passed("Corrupt research witness and missing historical manifest are redacted and degraded")

                manifest = source / backup.MANIFEST
                original_manifest = manifest.read_bytes()
                incompatible = json.loads(original_manifest)
                incompatible["manifest"]["application_version"] = "99.0.0"
                try:
                    manifest.write_text(json.dumps(incompatible))
                    refresh(panel)
                    expect(panel.get_by_text("The backup requires a different application version.")).to_be_visible()
                finally:
                    manifest.write_bytes(original_manifest)
                passed("Incompatible backup application version appears as a fixed warning")

                backed_up_head = source / "research" / "head"
                hidden_head = private / "retained-backup-head"
                backed_up_head.rename(hidden_head)
                try:
                    refresh(panel)
                    expect(panel.get_by_text("Required evidence is missing.")).to_be_visible()
                finally:
                    hidden_head.rename(backed_up_head)
                passed("Incomplete backup is unavailable")

            recovered = config.model_copy(update={"recovery_restore_root": str(restored)})
            with serve(recovered, output / "recovered.log", port_number=backend_port, simulate_redis_failure=False) as http:
                panel = settings()
                expect(panel.get_by_text("Restore review required", exact=True)).to_be_visible()
                expect(panel.get_by_text("Recovered · read-only", exact=True)).to_be_visible()
                page.route("**/api/v1/market-universe**", lambda route: route.fulfill(status=429, json={}))
                provider_status = page.evaluate("async () => (await fetch('/api/v1/market-universe')).status")
                assert provider_status == 429
                refresh(panel)
                expect(panel.get_by_text("Signed TESTNET blocked.")).to_be_visible()
                assert page.request.get(origin + f"/api/v1/research-jobs/{job}/result").json() == receipt
                page.goto(origin + "/#/simulation/paper-results")
                expect(page.get_by_text("Recovery review · Read-only", exact=True)).to_be_visible()
                expect(page.get_by_role("button", name="Run local PAPER")).to_have_count(0)
                page.get_by_text("Restore previous research", exact=True).click()
                page.get_by_role("combobox", name="Research job").select_option(job)
                history = page.get_by_role("region", name="Restored research")
                expect(history.get_by_text("Historical · Verified persisted receipt", exact=True)).to_be_visible()
                history.get_by_text("Captured request and source fingerprints", exact=True).click()
                expect(history.get_by_text(receipt["job"]["receipt"]["result_fingerprint"], exact=True)).to_be_visible()
                chrome = page.context.new_page()
                chrome.goto("chrome://settings/appearance")
                chrome.get_by_role("combobox", name="Page zoom").select_option("1")
                chrome.close()
                page.bring_to_front()
                page.wait_for_function("ratio => devicePixelRatio === ratio", arg=before["dpr"])
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=output / "recovered-receipt.png")
                page.get_by_role("link", name="Inspect historical datasets").click()
                replay = page.get_by_role("region", name="Historical Replay Studio")
                expect(replay).to_be_visible()
                selector = replay.get_by_role("combobox", name="Historical dataset")
                selector.select_option("btc-capture")
                expect(replay.get_by_text("Manifest verified", exact=False).first).to_be_visible()
                selector.select_option("BTC-gap-fixture")
                expect(replay.get_by_text("Legacy dataset validated", exact=True).first).to_be_visible()
                expect(replay.get_by_role("button", name="Run Historical PAPER Replay")).to_have_count(0)
                page.goto(origin + "/#/markets")
                expect(page.get_by_role("link", name="Review recovered storage in Settings")).to_be_visible()
                expect(page.get_by_role("combobox", name="Namespace")).to_have_count(0)
                discovery = page.request.get(origin + "/api/v1/market-universe/namespaces")
                assert discovery.ok and discovery.json()["error"] == "DISABLED"
                for query in ("namespaces?search=xyz", "markets?search=GOLD", "markets?coverage=RETAINED&search=GOLD"):
                    searched = page.request.get(origin + "/api/v1/market-universe/" + query)
                    assert searched.ok and searched.json()["error"] == "DISABLED"
                observation = page.request.post(origin + "/api/v1/market-universe/scoped-observations", data={
                    "network": "MAINNET", "include_book": True,
                    "selections": [{"dex": "", "instrument_name": "BTC",
                                    "generation_id": "0" * 32, "metadata_fingerprint": "0" * 64}],
                })
                assert observation.status == 403 and observation.json()["code"] == "RESTORE_REVIEW_REQUIRED"
                passed("Recovery review keeps Market Explorer, scoped discovery and selected public observations disabled")
                page.goto(origin + "/#/risk")
                expect(page.get_by_role("button", name="Resume", exact=True)).to_have_count(0)
                page.get_by_role("button", name="Immediately activate manual kill switch").click()
                expect(page.get_by_role("button", name="Immediately activate manual kill switch")).to_be_disabled()
                passed("Recovered controls permit dataset inspection and emergency Kill")
                assert http.post("/api/v1/simulation/run", json={"frames": 4}).status_code == 403
                assert http.post("/api/v1/risk/resume").status_code == 403
                passed("Recovered service keeps the original receipt and blocks fresh admission and Resume")
            assert not before_errors, before_errors
            assert not any("risk/resume" in request or "strategy/start" in request for request in writes)
            browser.close()
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--chromium", default=os.environ.get("CHROMIUM", "/usr/bin/chromium"))
    parser.add_argument("--axe", type=Path)
    main(parser.parse_args())
