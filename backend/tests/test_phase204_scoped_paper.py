"""Selected scoped PAPER from discovery through the shared worker and durable journal."""
import asyncio
from copy import deepcopy
from decimal import Decimal
import json
from threading import Event

import pytest
from pydantic import ValidationError

from app.api.market_universe import paper_router
from app.api.recovery import RecoveredReadOnly
from app.api.research_jobs import CompletionHeader, router as jobs_router
from app.market_data.market_universe_contracts import MAX_CATALOG_RECORDS
from app.market_data.market_universe_discovery import DiscoveryFailure, MAX_NAMESPACES
from app.recovery import backup, receipts
from app.recovery.journal import ResearchJournal
from app.simulation import executor as worker
from app.simulation import generalized_market_profiles as profiles
from app.simulation.engine import SimulationEngine
from app.simulation.generalized_market_profiles import GeneralizedPaperResult
from test_phase181_market_discovery import meta, row
from test_phase183b_market_risk_metadata import market_wire, observation, spot_wire, tier
from test_phase183c_market_risk_calculations import hypothetical, sourced
from test_phase186h_market_summaries import SummaryProvider
from test_phase194_recovery import STATUS, checksums, configure, generation, private, provision, serve  # noqa: F401
from test_phase203_scoped_observations import clock, scoped  # noqa: F401

URL = "/generalized-paper"
PROFILE = "phase182-v1"


@pytest.fixture
def paper(scoped):
    scoped.app.include_router(paper_router)
    scoped.app.include_router(jobs_router)
    scoped.app.add_middleware(CompletionHeader)
    scoped.app.add_middleware(RecoveredReadOnly, kill_path="/risk/kill")
    scoped.app.state.research_reads = set()
    scoped.app.state.recovery_read_only = False
    return scoped


async def draft(paper, dex="", name="BTC", curve="CONSTANT_PRODUCT", *, research_risk=None, **inputs):
    key, record = await paper.market(dex, name)
    selection = {k: key[k] for k in ("generation_id", "metadata_fingerprint")}
    chosen = dict(profile_version=PROFILE, identity=record.metadata.identity.model_dump(mode="json"),
                  scoped_selection=selection)
    assumptions = dict(simulated_reference_price="100", minimum_order_notional="10") | inputs
    risk = {"research_risk": research_risk.model_dump(mode="json")} if research_risk is not None else {}
    preset = await paper.client.post(f"{URL}/preset", json=dict(
        chosen, **assumptions, family="UNKNOWN", amm_model=curve, capital_quote="34000",
    ))
    assert preset.is_success, preset.text
    preset = preset.json()
    preview = await paper.client.post(f"{URL}/asset-policy/preview", json=dict(
        chosen, **assumptions, **risk, family="UNKNOWN", controls={
            field: value for field, value in preset["controls"].items() if field not in {
                "contract_version", "price_precision_policy", "size_precision_policy", "provenance",
            }
        },
    ))
    assert preview.is_success, preview.text
    proposal = dict(chosen, **assumptions, **risk, frames=12, asset_amm_policy=preview.json()["policy"],
                    **{field: preset[field] for field in (
                        "economics", "scoped_scenario", "synthetic_top_depth_quote", "scenario",
                    )})
    return key, proposal


async def admit(paper, proposal):
    response = await paper.client.post(f"{URL}/eligibility", json=proposal)
    assert response.is_success, response.text
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert body["status"] == "ELIGIBLE" and body["reason"] == "ADMITTED"
    assert body["binding"]["binding_version"] == "phase204-v1"
    assert body["binding"]["catalog_fingerprint"] is None
    return body


@pytest.mark.parametrize(("namespace_count", "markets_per_namespace", "curve"), [
    (71, 65, "CONSTANT_PRODUCT"),
    (50, 84, "CONCENTRATED"),
])
async def test_selected_builder_executes_beyond_legacy_caps(paper, namespace_count, markets_per_namespace, curve):
    dexes = [""] + [f"dex{i:02}" for i in range(1, namespace_count)]
    paper.provider.inventory = [None, *({"name": dex} for dex in dexes[1:])]
    paper.provider.markets = {
        dex: meta(*(row(f"{dex + ':' if dex else ''}Z{i:02}", 3) for i in range(markets_per_namespace)))
        for dex in dexes
    }
    assert namespace_count > MAX_NAMESPACES or namespace_count * markets_per_namespace > MAX_CATALOG_RECORDS
    dex = dexes[-1]
    _, proposal = await draft(paper, dex, "Z00", curve=curve)
    eligibility = await admit(paper, proposal)
    response = await paper.client.post(f"{URL}/run", json=dict(proposal, expected=eligibility["binding"]))
    assert response.is_success, response.text
    result = GeneralizedPaperResult.model_validate_json(response.content)
    assert result.proposal.asset_amm_policy.controls.amm_model.value == curve
    assert result.result.metrics.frame_count == 12 and result.result.metrics.quoted_notional > 0
    assert result.result.metrics.starting_equity == Decimal("34000")
    assert paper.provider.calls == [("perpDexs", ""), ("meta", dex)]
    assert paper.discovery.retained_catalog() is None


async def test_selected_core_readiness_only_promotes_the_admitted_curve(paper):
    selection, proposal = await draft(paper, curve="CONCENTRATED")
    profile = await paper.client.post(f"{URL}/scoped-profile", json={
        k: proposal[k] for k in ("identity", "scoped_selection")
    })
    assert profile.is_success, profile.text
    readiness = profile.json()["capability"]["readiness"]
    assert readiness["paper_admission"] == "NOT_EVALUATED"
    assert readiness["trading_state"] == "UNKNOWN"
    assert set(readiness["curves"].values()) == {"SCENARIO_REQUIRED"}
    response = await paper.post(selection, observe=False, scenario=proposal)
    assert response.is_success, response.text
    capability = response.json()["results"][0]["capability"]
    assert capability["decisions"]["PAPER_ELIGIBLE"]["status"] == "ELIGIBLE"
    assert capability["readiness"]["curves"] == {
        "CONSTANT_PRODUCT": "SCENARIO_REQUIRED", "CONCENTRATED": "FEASIBLE",
    }
    assert capability["decisions"]["OPERATIONAL_ELIGIBLE"]["status"] == "RESTRICTED"


async def test_retained_search_requires_namespace_generation_for_observation_and_paper(paper):
    selection, proposal = await draft(paper, dex="xyz")
    path = "/market-universe/markets"
    query = {"coverage": "RETAINED", "exact_identity": "HYPERLIQUID:MAINNET:HIP3_PERP:xyz:BTC"}
    calls = list(paper.provider.calls)
    page = (await paper.client.get(path, params=query)).json()
    assert paper.provider.calls == calls
    assert page["match_count"] == 1
    assert page["searched_scopes"][0]["generation_id"] == selection["generation_id"]
    aggregate = page["generation"]["generation_id"]
    assert aggregate != selection["generation_id"]
    invalid = await paper.post(dict(selection, generation_id=aggregate))
    assert (invalid.status_code, invalid.json()["detail"]) == (409, "GENERATION_EXPIRED")
    rejected = await paper.client.post(f"{URL}/eligibility", json=dict(proposal, scoped_selection=dict(
        proposal["scoped_selection"], generation_id=aggregate,
    )))
    assert (rejected.status_code, rejected.json()["reason"]) == (409, "SCOPED_GENERATION_STALE")
    assert paper.provider.calls == calls
    valid = await paper.post(selection)
    assert valid.is_success
    assert valid.json()["results"][0]["capability"]["generation_id"] == selection["generation_id"]
    await admit(paper, proposal)


async def test_scoped_capacity_is_shared_with_legacy_research_after_waiter_cancellation(paper, monkeypatch):
    _, proposal = await draft(paper)
    eligibility = await admit(paper, proposal)
    started, release, drained = Event(), Event(), Event()
    original = worker._run

    def block_legacy(operation, inputs):
        if operation != "run_scenario":
            return original(operation, inputs)
        started.set()
        try:
            assert release.wait(10), "legacy worker did not receive its release signal"
        finally:
            drained.set()

    monkeypatch.setattr(worker, "_run", block_legacy)
    waiter = asyncio.create_task(paper.executor.execute("run_scenario"))
    request = dict(proposal, expected=eligibility["binding"])
    try:
        assert await asyncio.to_thread(started.wait, 5)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        busy = await paper.client.post(f"{URL}/run", json=request)
        assert (busy.status_code, busy.json()["reason"]) == (429, "PAPER_WORKER_BUSY")
    finally:
        release.set()
    assert await asyncio.to_thread(drained.wait, 5)
    await paper.executor.shutdown()
    closed = await paper.client.post(f"{URL}/run", json=request)
    assert (closed.status_code, closed.json()["reason"]) == (429, "PAPER_WORKER_BUSY")


async def test_stale_preview_and_funding_precision_diagnostics(paper):
    _, proposal = await draft(paper)
    eligibility = await admit(paper, proposal)
    for edited, reason in (
        (dict(proposal, simulated_reference_price="100.01"), "CONFIGURATION_INVALID"),
        (dict(proposal, economics={"model": "HYPOTHETICAL_LINEAR"},
              scoped_scenario=dict(proposal["scoped_scenario"], funding_rate="0.0001")), "FUNDING_MODEL_UNSUPPORTED"),
        (dict(proposal, asset_amm_policy=dict(proposal["asset_amm_policy"], advisory_snapshot_fingerprint="a" * 64)),
         "SCOPED_ADVISORY_UNSUPPORTED"),
    ):
        response = await paper.client.post(f"{URL}/eligibility", json=edited)
        assert response.status_code == 422 and response.json()["reason"] == reason, response.text
    paper.clock.advance(61)
    response = await paper.client.post(f"{URL}/run", json=dict(proposal, expected=eligibility["binding"]))
    assert (response.status_code, response.json()["reason"]) == (409, "SCOPED_GENERATION_STALE")


async def test_source_constrained_evidence_uses_selected_collateral_and_shared_capture(paper, monkeypatch):
    paper.provider.markets[""] = market_wire()
    paper.provider.markets["xyz"] = market_wire(
        "xyz", coin="xyz:BTC", table=56, tiers=[tier("0", 10), tier("1000", 5)],
    )
    provider_call = SummaryProvider.__call__

    def with_spot(provider, method, dex, deadline):
        if method == "spotMeta":
            provider.calls.append((method, dex))
            return spot_wire()
        return provider_call(provider, method, dex, deadline)

    monkeypatch.setattr(SummaryProvider, "__call__", with_spot)
    settings = sourced(observation(), capital_paper_quote="34000")
    _, proposal = await draft(paper, research_risk=settings)
    eligibility = await admit(paper, proposal)
    response = await paper.client.post(f"{URL}/run", json=dict(proposal, expected=eligibility["binding"]))
    assert response.is_success, response.text
    result = GeneralizedPaperResult.model_validate_json(response.content)
    assert result.admission.risk_model.source == result.admission.scoped_evidence.financial
    assert result.admission.risk_model.source.collateral.is_canonical_usdc
    assert result.admission.risk_model.source.documented_units.price_denomination == "USDT"
    assert result.research_risk.frames
    assert paper.provider.calls.count(("spotMeta", "")) == 1

    _, hip = await draft(paper, dex="xyz", research_risk=hypothetical(capital_paper_quote="34000"))
    accepted = await admit(paper, hip)
    assert accepted["risk_model"]["settings"]["mode"] == "HYPOTHETICAL"
    assert accepted["risk_model"]["source"]["collateral"] is None
    assert accepted["scoped_evidence"]["financial"]["collateral"] is None
    profile_request = {name: hip[name] for name in ("identity", "scoped_selection")}
    profile = await paper.client.post(f"{URL}/scoped-profile", json=dict(profile_request, resolve_collateral=True))
    assert profile.is_success, profile.text
    evidence = profile.json()
    assert evidence["capability"]["readiness"]["collateral"] == "RESOLVED"
    assert evidence["source_constraint_reason"] == "RISK_SOURCE_UNSUPPORTED"
    rejected = await paper.client.post(f"{URL}/eligibility", json=dict(hip, research_risk=settings.model_dump(mode="json")))
    assert rejected.json()["reason"] == "RISK_SOURCE_UNSUPPORTED"
    assert paper.provider.calls.count(("spotMeta", "")) == 1
    assert paper.discovery.retained_catalog() is None
@pytest.mark.parametrize("boundary", ["preflight", "worker", "simulation_start"])
async def test_retiring_evidence_before_execution_rejects(paper, monkeypatch, boundary):
    key, proposal = await draft(paper)
    eligibility = await admit(paper, proposal)
    owner = paper.discovery.scoped_namespace_evidence("MAINNET", "", key["generation_id"])
    if boundary == "simulation_start":
        assess = profiles.assess

        def retire_at_start(*args, **kwargs):
            outcome = assess(*args, **kwargs)
            owner.retired.set()
            return outcome

        monkeypatch.setattr(profiles, "assess", retire_at_start)
    else:
        method = "preflight" if boundary == "preflight" else "execute"
        original = getattr(paper.executor, method)

        async def retire(*args, **kwargs):
            if boundary == "preflight":
                outcome = await original(*args, **kwargs)
                owner.retired.set()
                return outcome
            owner.retired.set()
            return await original(*args, **kwargs)

        monkeypatch.setattr(paper.executor, method, retire)
    response = await paper.client.post(f"{URL}/run", json=dict(proposal, expected=eligibility["binding"]))
    assert (response.status_code, response.json()["reason"]) == (409, "SCOPED_GENERATION_STALE")


async def test_generation_retirement_after_simulation_start_keeps_the_captured_run(paper, monkeypatch):
    key, proposal = await draft(paper)
    eligibility = await admit(paper, proposal)
    owner = paper.discovery.scoped_namespace_evidence("MAINNET", "", key["generation_id"])
    actual_run = SimulationEngine.run

    async def retire_after_start(engine, **inputs):
        owner.retired.set()
        return await actual_run(engine, **inputs)

    monkeypatch.setattr(SimulationEngine, "run", retire_after_start)
    request = dict(proposal, expected=eligibility["binding"])
    started = await paper.client.post(f"{URL}/run", json=request)
    assert started.is_success, started.text
    assert started.json()["admission"]["binding"] == eligibility["binding"]
    stale = await paper.client.post(f"{URL}/run", json=request)
    assert (stale.status_code, stale.json()["reason"]) == (409, "SCOPED_GENERATION_STALE")


async def test_receipt_remains_inspectable_after_retirement_and_backup_restore(paper, private):
    settings = configure(private, ("research",))
    _, proposal = await draft(paper, dex="xyz")
    eligibility = await admit(paper, proposal)
    run = dict(proposal, expected=eligibility["binding"])
    with ResearchJournal(backup.configured(settings)["research"]) as journal:
        paper.executor.journal = paper.app.state.research_journal = journal
        response = await paper.client.post(f"{URL}/run", json=run)
        assert response.is_success, response.text
        job_id = response.headers["X-Research-Job-Id"]
        url = f"/research-jobs/{job_id}/result"
        historical = (await paper.client.get(url)).json()
        assert historical["result"] == response.json()
        assert historical["job"]["receipt"]["catalog_fingerprint"] is None
        raw = (journal.path / f"{historical['job']['receipt']['receipt_id']}.json").read_text()
        envelope = json.loads(raw)
        tampered = deepcopy(envelope["result"])
        tampered["admission"]["scoped_evidence"]["generation"]["source_fingerprint"] = "f" * 64
        with pytest.raises(ValidationError, match="scope"):
            receipts.identities("run_generalized_paper", envelope["inputs"], tampered)
    paper.executor.journal = None
    paper.clock.advance(61)
    retired = await paper.client.post(f"{URL}/run", json=run)
    assert (retired.status_code, retired.json()["reason"]) == (409, "SCOPED_GENERATION_STALE")
    paper.provider.markets["xyz"]["universe"][0]["isDelisted"] = True
    _, delisted = await paper.market(dex="xyz")
    assert delisted.trading_state == "DELISTED"
    assert delisted.metadata_fingerprint != proposal["scoped_selection"]["metadata_fingerprint"]
    paper.clock.advance(61)
    paper.provider.markets["xyz"] = DiscoveryFailure("TIMEOUT")
    unavailable = await paper.discovery.market_page(network="MAINNET", dex="xyz")
    assert (unavailable.status, unavailable.error) == ("UNAVAILABLE", "TIMEOUT")
    await paper.discovery.close()

    with serve(settings, private / "scoped-restart.log") as http:
        assert http.get(f"/api/v1{url}").json() == historical
        assert http.get(STATUS).json()["stores"]["research"]["counts"]["jobs"] == 1

    source, seal = generation(settings)
    target = provision(private, "restore")
    backup.stage_restore(source, target, settings)
    restored = target / f"restore-{seal.manifest.backup_id}"
    review = settings.model_copy(update={"recovery_restore_root": str(restored)})
    with serve(review, private / "scoped-restored-review.log") as http:
        status = http.get(STATUS).json()
        assert status["state"] == "RESTORE_REVIEW_REQUIRED"
        assert status["stores"]["research"]["counts"]["jobs"] == 1
        assert http.get(f"/api/v1{url}").json() == historical
        assert http.post(f"/api/v1{URL}/run", json=run).status_code == 403
        assert http.get("/api/v1/market-universe/namespaces").json()["error"] == "DISABLED"
    assert checksums(restored) == checksums(source)
