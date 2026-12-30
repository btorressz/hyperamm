"""Capture fixed-input scoped PAPER acceptance through the actual local worker and journal.

From backend, run `PYTHONPATH=.:tests python tests/phase207_scoped_compatibility.py`.
Stdout contains compact JSON. The fixture makes no network requests.
"""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from itertools import count
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import UUID

from pytest import MonkeyPatch

from app.amm.models import AmmModel
from app.api import market_universe, research_jobs
from app.market_data import market_universe_discovery as discovery
from app.recovery import journal, receipts
from app.simulation import executor, generalized_market_profiles as profiles
from phase187_paper_compatibility import FixedClock, NOW
from test_phase181_market_discovery import Clock, row
from test_phase183b_market_risk_metadata import market_wire, observation, spot_wire, tier
from test_phase183c_market_risk_calculations import hypothetical, sourced
from test_phase186h_market_summaries import SummaryProvider
from test_phase203_scoped_observations import ScopedFixture


VERSION = "phase207-scoped-v1"
CAPITAL = "100000"
MINIMUM = "100"
OPERATION = "run_generalized_paper"
URL = "/generalized-paper"


@dataclass(frozen=True)
class Case:
    family: str
    dex: str
    name: str
    precision: int
    reference: str
    risk: str | None = None
    funding: str | None = None


CASES = (
    Case("CRYPTO", "", "BTC", 5, "60000", "SOURCE_CONSTRAINED", "0.00045"),
    Case("CRYPTO", "xyz", "CRYPTO", 3, "100", "SOURCE_CONSTRAINED"),
    Case("CRYPTO", "xyz", "LOW", 0, "0.001"),
    Case("EQUITY", "xyz", "EQUITY", 2, "396.21", "HYPOTHETICAL"),
    Case("INDEX", "xyz", "INDEX", 6, "1000000"),
    Case("COMMODITY", "xyz", "METAL", 3, "2500"),
    Case("ENERGY", "xyz", "ENERGY", 2, "73.28"),
    Case("FX", "xyz", "FX", 1, "1.0924"),
    Case("RATES", "xyz", "RATES", 3, "4.125"),
    Case("OTHER", "xyz", "OTHER", 0, "1000"),
    Case("UNKNOWN", "abc", "UNKNOWN", 4, "99.99", "HYPOTHETICAL"),
    Case("CRYPTO", "", "BTC", 5, "60000", None, "-0.00045"),
)


def canonical(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True).encode()


@asynccontextmanager
async def compatibility_fixture(patch, path):
    for module in (market_universe, executor, profiles):
        patch.setattr(module, "datetime", FixedClock)
    generation_ids, job_ids = count(1), count(100)
    # Only the local probe replaces generated IDs. Captured provenance remains complete.
    patch.setattr(discovery, "uuid4", lambda: UUID(int=next(generation_ids)))
    patch.setattr(executor, "uuid4", lambda: UUID(int=next(job_ids)))
    patch.setattr(journal, "now", lambda: NOW)
    real_provider = SummaryProvider.__call__

    def provider_call(provider, method, dex, deadline):
        if method == "spotMeta":
            provider.calls.append((method, dex))
            return spot_wire()
        assert method in {"perpDexs", "meta"}, method
        return real_provider(provider, method, dex, deadline)

    patch.setattr(SummaryProvider, "__call__", provider_call)
    clock = Clock()
    clock.now = NOW
    # Discovery TTLs and the fixture's UTC clock advance on the same modeled clock.
    patch.setattr(discovery, "monotonic", lambda: clock.seconds)
    fixture = ScopedFixture(clock)
    core = market_wire()
    core["universe"][0]["szDecimals"] = 5
    core["universe"].append(row("OLD", isDelisted=True))
    hip = market_wire("xyz", coin="xyz:CRYPTO", index=268, mode="noCross")
    hip["universe"].extend(row(f"xyz:{case.name}", case.precision) for case in CASES if case.dex == "xyz"
                           and case.name != "CRYPTO")
    unsupported = market_wire("abc", coin="abc:UNKNOWN", table=56, tiers=[tier("0", 10), tier("1000", 5)])
    unsupported["universe"][0]["szDecimals"] = 4
    fixture.provider.inventory = [None, {"name": "xyz"}, {"name": "abc"}]
    fixture.provider.markets = {"": core, "xyz": hip, "abc": unsupported}
    fixture.app.include_router(market_universe.paper_router)
    fixture.app.include_router(research_jobs.router)
    fixture.app.add_middleware(research_jobs.CompletionHeader)
    fixture.app.state.research_reads = set()
    try:
        with journal.ResearchJournal(path) as store:
            fixture.app.state.research_journal = fixture.executor.journal = store
            yield fixture, store
    finally:
        await fixture.close()


async def response_json(fixture, path, request):
    answer = await fixture.client.post(URL + path, json=request)
    assert answer.is_success, (path, answer.text)
    return answer.json()


async def selection(fixture, dex, name):
    key, record = await fixture.market(dex, name)
    return {"profile_version": "phase182-v1", "identity": record.metadata.identity.model_dump(mode="json"),
            "scoped_selection": {field: key[field] for field in ("generation_id", "metadata_fingerprint")}}


async def proposal_for(fixture, case, curve):
    chosen = await selection(fixture, case.dex, case.name)
    bounds = {"simulated_reference_price": case.reference, "minimum_order_notional": MINIMUM}
    preset = await response_json(fixture, "/preset", dict(chosen, **bounds, family=case.family,
                                                          amm_model=curve.value, capital_quote=CAPITAL))
    assert preset["version"] == "phase205-v1" and preset["authority"] == "NONE"
    controls = {name: value for name, value in preset["controls"].items() if name not in {
        "contract_version", "price_precision_policy", "size_precision_policy", "provenance",
    }}
    scenario = {key: preset[key] for key in ("economics", "scoped_scenario", "synthetic_top_depth_quote", "scenario")}
    if case.funding:
        controls["max_distance_bps"] = "8"
        scenario["scoped_scenario"].update(funding_rate=case.funding, movement_multiplier="3")
        scenario["scenario"] = "POSITIVE_FUNDING_STRESS" if case.funding[0] != "-" else "NEGATIVE_FUNDING_STRESS"
    risk = {}
    if case.risk == "HYPOTHETICAL":
        risk["research_risk"] = hypothetical(capital_paper_quote=CAPITAL).model_dump(mode="json")
    if case.risk == "SOURCE_CONSTRAINED":
        source = observation(dex=case.dex, raw=fixture.provider.markets[case.dex] | {
            "universe": fixture.provider.markets[case.dex]["universe"][:1],
        })
        risk["research_risk"] = sourced(source, capital_paper_quote=CAPITAL).model_dump(mode="json")
    preview = await response_json(fixture, "/asset-policy/preview", dict(chosen, **bounds, **risk,
                                                                          family=case.family, controls=controls))
    return dict(chosen, **bounds, **risk, **scenario, frames=30 if case.funding else 16,
                asset_amm_policy=preview["policy"])


async def rejection(fixture, path, proposal, expected):
    response = await fixture.client.post(URL + path, json=proposal)
    assert response.is_error and response.json()["reason"] == expected, response.text
    return {"stage": path[1:], "http_status": response.status_code, "reason": expected}


async def capture(fixture, store, check_run=None):
    accepted, rejected = [], []
    for case in CASES:
        for curve in AmmModel:
            proposal = await proposal_for(fixture, case, curve)
            eligibility = await response_json(fixture, "/eligibility", proposal)
            assert eligibility["reason"] == "ADMITTED", eligibility
            request = dict(proposal, expected=eligibility["binding"])
            started = await fixture.client.post(URL + "/run", json=request)
            assert started.is_success, (case, curve, started.text)
            result = profiles.GeneralizedPaperResult.model_validate_json(started.content)
            job_id = started.headers[research_jobs.JOB_HEADER]
            historical = await fixture.client.get(f"/research-jobs/{job_id}/result")
            assert historical.is_success, historical.text
            body = historical.json()
            assert body["result"] == started.json() and body["job"]["state"] == "COMPLETED"
            receipt = body["job"]["receipt"]
            persisted = json.loads((store.path / f"{receipt['receipt_id']}.json").read_bytes())
            assert receipts.identities(OPERATION, persisted["inputs"], persisted["result"])[0] == result.result_fingerprint
            if check_run:
                check_run(case, curve, result, persisted)
            accepted.append({"identity": result.proposal.identity.stable_key, "source_coin": result.admission.profile.metadata.source_coin,
                             "family": case.family, "curve": curve.value, "risk": case.risk,
                             "funding_rate": case.funding, "binding": eligibility["binding"],
                             "result_fingerprint": result.result_fingerprint,
                             "run_fingerprint": result.result.run_fingerprint,
                             "ledger_fingerprint": result.result.vault.ledger_fingerprint,
                             "receipt_fingerprint": receipt["canonical_body_sha256"],
                             "accounting": result.result.vault.model_dump(mode="json"), "fills": len(result.result.fills)})
    rejected.append(await rejection(fixture, "/eligibility", dict(proposal, simulated_reference_price="60001"),
                                    "CONFIGURATION_INVALID"))
    rejected.append(await rejection(fixture, "/eligibility", dict(proposal, economics={"model": "HYPOTHETICAL_LINEAR"}),
                                    "FUNDING_MODEL_UNSUPPORTED"))
    old = await selection(fixture, "", "OLD")
    rejected.append(await rejection(fixture, "/eligibility", dict(proposal, **old), "MARKET_DELISTED"))
    rejected.append(await rejection(fixture, "/run", dict(request, frames=29), "CONFIGURATION_FINGERPRINT_MISMATCH"))
    fixture.clock.advance(61)
    rejected.append(await rejection(fixture, "/run", request, "SCOPED_GENERATION_STALE"))
    event, saved = store.lookup(job_id)
    assert event.state == "COMPLETED" and saved["result"] == body["result"]
    return {"version": VERSION, "clock_utc": NOW.isoformat(), "provider_calls": fixture.provider.calls,
            "accepted": accepted, "rejected": rejected}


async def run_capture():
    with TemporaryDirectory(prefix=".phase207-", dir=Path(__file__).resolve().parents[1]) as directory, MonkeyPatch.context() as patch:
        async with compatibility_fixture(patch, Path(directory)) as (fixture, store):
            return await capture(fixture, store)


if __name__ == "__main__":
    sys.stdout.buffer.write(canonical(asyncio.run(run_capture())))
