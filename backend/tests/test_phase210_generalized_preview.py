"""Qualified portfolio preview through the real retained discovery and preflight owners."""
import asyncio
from copy import deepcopy
import json

import pytest
from pydantic import ValidationError

from app.api.portfolio_research import router
from app.api.recovery import RecoveredReadOnly
from app.api.research_vault import ResearchBodyLimit
from app.market_data import market_universe_discovery
from app.market_data.market_risk_metadata import normalize_spot_tokens
from app.market_data.market_universe_discovery import DiscoveryFailure
from app.portfolio_research.generalized_preview import (
    GeneralizedPortfolioPreview, PortfolioPreviewRejected, verify_current_portfolio_sources,
)
from app.simulation import generalized_market_profiles
from app.simulation.asset_presets import AssetPresetRequest, build_asset_preset
from app.simulation.engine import SimulationEngine
from test_phase181_market_discovery import meta, row
from test_phase183b_market_risk_metadata import market_wire, spot_wire
from test_phase186h_market_summaries import SummaryProvider
from test_phase203_scoped_observations import clock, scoped  # noqa: F401

URL = "/portfolio-research/generalized/preview"


@pytest.fixture
def portfolio(scoped):
    scoped.app.include_router(router)
    scoped.app.add_middleware(ResearchBodyLimit)
    scoped.app.add_middleware(RecoveredReadOnly, kill_path="/risk/kill")
    return scoped


async def portfolio_draft(scoped, markets=(("", "BTC"),), *, stagger_seconds=0):
    network = scoped.discovery.network
    unit = {"network": network, "kind": "HYPOTHETICAL_QUOTE", "symbol": "HYPOTHETICAL_QUOTE",
            "provenance": "RESEARCH_ASSUMPTION"}
    partitions, legs, allocations = {}, [], []
    for index, (dex, name) in enumerate(markets):
        if index and stagger_seconds:
            scoped.clock.advance(stagger_seconds)
        key, record = await scoped.market(dex, name)
        identity = record.metadata.identity.model_dump(mode="json")
        assume = AssetPresetRequest(
            family="UNKNOWN", amm_model="CONCENTRATED" if index % 2 else "CONSTANT_PRODUCT",
            simulated_reference_price="100", minimum_order_notional="10", capital_quote="34000",
        )
        preset = build_asset_preset(assume, sz_decimals=record.metadata.sz_decimals or 2).model_dump(mode="json")
        synthetic = {key: value for key, value in preset["scoped_scenario"].items()
                     if key in {"movement_multiplier", "book_levels_per_side", "funding_rate"}}
        settings = {key: preset[key] for key in ("classification", "controls", "scenario", "economics",
                                                 "synthetic_top_depth_quote")}
        legs.append({
            "identity": identity, "selection": {k: key[k] for k in ("generation_id", "metadata_fingerprint")},
            "assumptions": {**settings, **synthetic, "quote_unit": unit, "simulated_reference_price": "100",
                            "minimum_order_notional": "10"},
        })
        partition_id = dex or "core"
        partitions.setdefault(partition_id, {"partition_id": partition_id, "capital_pool_id": f"pool-{partition_id}",
                                             "dex": dex, "unit": unit, "network": network, "initial_capital": "500000",
                                             "collateral_requirement": "HYPOTHETICAL", "margin_mode": "UNKNOWN"})
        allocations.append({"partition_id": partition_id, "instrument": identity, "unit": unit, "amount": "34000"})
    return {"portfolio_id": "phase21-preview", "network": network, "legs": legs, "clock": {
        "frame_count": 12, "start_at": "2020-01-01T00:00:00Z", "interval_seconds": 2,
    }, "partitions": list(partitions.values()), "allocations": allocations}


async def accepted(portfolio, body):
    response = await portfolio.client.post(URL, json=body)
    assert response.is_success, response.text
    assert response.headers["Cache-Control"] == "no-store"
    return GeneralizedPortfolioPreview.model_validate_json(response.content)


async def test_preview_canonical_mixed_same_ticker_with_no_execution(portfolio, monkeypatch):
    portfolio.provider.inventory.append({"name": "xyz"})  # Partial inventory; Core and ABC remain qualified.
    draft = await portfolio_draft(portfolio, (("abc", "BTC"), ("", "BTC")), stagger_seconds=2)
    calls = list(portfolio.provider.calls)
    preflight = portfolio.executor.preflight
    preflights = []

    async def bounded_preflight(fn):
        preflights.append(None)
        return await preflight(fn)

    def unexpected(*args, **kwargs):
        raise AssertionError("portfolio preview attempted execution")

    monkeypatch.setattr(portfolio.executor, "preflight", bounded_preflight)
    monkeypatch.setattr(portfolio.executor, "execute", unexpected)
    monkeypatch.setattr(SimulationEngine, "run", unexpected)
    result = await accepted(portfolio, draft)
    assert preflights == [None]
    assert result.authority == "NONE" and not result.execution_eligible and result.read_only
    assert not result.exchange_atomic_synchronization
    assert [leg.identity.dex for leg in result.legs] == ["", "abc"]
    assert {leg.identity.instrument_name for leg in result.legs} == {"BTC"}
    assert len({leg.source.generation.generation_id for leg in result.legs}) == 2
    assert len({leg.source.metadata.observed_at for leg in result.legs}) == 2
    assert result.valid_until == min(leg.valid_until for leg in result.legs)
    assert all(not leg.source.generation.inventory_complete for leg in result.legs)
    assert all(leg.source.record.trading_state == "UNKNOWN" for leg in result.legs)
    assert all(leg.paper_binding.scoped_evidence_fingerprint == leg.source_fingerprint for leg in result.legs)
    assert portfolio.discovery.retained_catalog() is None
    assert result.config.clock.start_at.year == 2020
    assert all(leg.source.metadata.observed_at != result.config.clock.start_at for leg in result.legs)
    assert portfolio.provider.calls == calls
    assert result.initial_capital.status == "PARTITION_ONLY"
    assert [item.allocated_capital for item in result.accounting] == [34000, 34000]
    assert [item.unallocated_reserve for item in result.accounting] == [466000, 466000]

    for field in ("legs", "partitions", "allocations"):
        draft[field].reverse()
    reordered = await accepted(portfolio, draft)
    assert reordered.bounded_json() == result.bounded_json()
    await verify_current_portfolio_sources(result, portfolio.discovery)
    assert portfolio.provider.calls == calls

    portfolio.clock.advance(61)
    assert GeneralizedPortfolioPreview.model_validate_json(result.bounded_json()) == result
    with pytest.raises(PortfolioPreviewRejected, match="SCOPED_GENERATION_STALE"):
        await verify_current_portfolio_sources(result, portfolio.discovery)


async def test_all_eight_scoped_legs_with_both_curves(portfolio):
    markets = (("", "BTC"), ("", "T00"), ("", "T01"), ("", "T02"), ("abc", "BTC"),
               ("xyz", "BTC"), ("def", "BTC"), ("ghi", "BTC"))
    draft = await portfolio_draft(portfolio, markets)
    result = await accepted(portfolio, draft)
    assert len(result.legs) == 8 and len(result.accounting) == 5
    assert {row.proposal.asset_amm_policy.controls.amm_model.value for row in result.legs} == {
        "CONSTANT_PRODUCT", "CONCENTRATED",
    }
    extra = await portfolio_draft(portfolio, (*markets, ("jkl", "BTC")))
    response = await portfolio.client.post(URL, json=extra)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "CONFIGURATION_INVALID"


@pytest.mark.parametrize("target", ["identity", "leg_source", "metadata", "paper_binding", "allocation", "clock", "unit", "partition"])
async def test_offline_tampering_rejected(portfolio, target):
    source = await accepted(portfolio, await portfolio_draft(portfolio))
    value = source.model_dump(mode="json")
    if target == "identity":
        value["legs"][0]["identity"]["instrument_name"] = "ETH"
    elif target == "leg_source":
        value["legs"][0]["source"]["generation"]["source_fingerprint"] = "a" * 64
    elif target == "metadata":
        value["legs"][0]["source"]["record"]["metadata_fingerprint"] = "a" * 64
    elif target == "paper_binding":
        value["legs"][0]["paper_binding"]["configuration_fingerprint"] = "a" * 64
    elif target == "allocation":
        value["config"]["allocations"][0]["amount"] = "34001"
    elif target == "clock":
        value["config"]["clock"]["start_at"] = "2020-01-02T00:00:00Z"
    elif target == "unit":
        value["config"]["legs"][0]["assumptions"]["quote_unit"]["network"] = "TESTNET"
    else:
        value["config"]["partitions"][0]["initial_capital"] = "500001"
    with pytest.raises(ValidationError):
        GeneralizedPortfolioPreview.model_validate_json(json.dumps(value))


@pytest.mark.parametrize("field", ["metadata", "capability", "financial_evidence", "accepted_result", "receipt"])
async def test_client_authoritative_fields_are_rejected(portfolio, field):
    body = await portfolio_draft(portfolio)
    body["legs"][0][field] = {"untrusted_input": "should not appear in the response"}
    response = await portfolio.client.post(URL, json=body)
    assert response.status_code == 422 and response.json() == {"detail": {"code": "CONFIGURATION_INVALID"}}
    assert response.headers["Cache-Control"] == "no-store"


async def test_preflight_reuses_the_declared_clock_and_funding_grid(portfolio, monkeypatch):
    draft = await portfolio_draft(portfolio)
    draft["legs"][0]["assumptions"]["economics"]["funding_interval_seconds"] = 12
    draft["legs"][0]["assumptions"]["funding_rate"] = "0.0001"
    selected = []
    original = generalized_market_profiles._preflight

    def observe(prepared, *args, **kwargs):
        selected.extend(frame.timestamp for frame in prepared.dataset.frames)
        return original(prepared, *args, **kwargs)

    monkeypatch.setattr(generalized_market_profiles, "_preflight", observe)
    result = await accepted(portfolio, draft)
    assert tuple(selected) == result.config.clock.frame_times()
    assert result.config.clock.funding_times(12) == (selected[6],)


async def test_instrument_reference_must_respect_discovered_precision(portfolio):
    draft = await portfolio_draft(portfolio)
    draft["legs"][0]["assumptions"]["simulated_reference_price"] = "100.011"
    response = await portfolio.client.post(URL, json=draft)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "PRICE_UNREPRESENTABLE"


async def test_one_incorrect_leg_blocks_all_evidence(portfolio):
    draft = await portfolio_draft(portfolio, (("", "BTC"), ("xyz", "BTC")))
    before = list(portfolio.provider.calls)
    retained = await portfolio.client.get("/market-universe/markets", params={"coverage": "RETAINED"})
    aggregate_id = retained.json()["generation"]["generation_id"]
    for generation in (draft["legs"][0]["selection"]["generation_id"], aggregate_id, "a" * 32):
        changed = deepcopy(draft)
        changed["legs"][1]["selection"]["generation_id"] = generation
        response = await portfolio.client.post(URL, json=changed)
        assert response.status_code == 409
        assert response.json()["detail"] == {
            "code": "SCOPED_GENERATION_STALE", "market_key": "HYPERLIQUID:MAINNET:HIP3_PERP:xyz:BTC",
        }
    changed = deepcopy(draft)
    changed["legs"][1]["selection"]["metadata_fingerprint"] = "b" * 64
    response = await portfolio.client.post(URL, json=changed)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "METADATA_FINGERPRINT_MISMATCH"
    assert portfolio.provider.calls == before


async def test_evicted_scope_cannot_be_substituted(portfolio, monkeypatch):
    monkeypatch.setattr(market_universe_discovery, "MAX_SCOPED_GENERATIONS", 1)
    body = await portfolio_draft(portfolio, (("", "BTC"), ("xyz", "BTC")))
    before = list(portfolio.provider.calls)
    response = await portfolio.client.post(URL, json=body)
    assert response.status_code == 409
    assert response.json()["detail"] == {
        "code": "SCOPED_GENERATION_STALE", "market_key": "HYPERLIQUID:MAINNET:CORE_PERP::BTC",
    }
    assert portfolio.provider.calls == before


async def test_mixed_network_cannot_use_configured_discovery(portfolio, monkeypatch):
    body = await portfolio_draft(portfolio)
    request = json.loads(json.dumps(body).replace('"MAINNET"', '"TESTNET"'))

    async def unexpected(*args, **kwargs):
        raise AssertionError("mismatched network must not acquire source evidence")

    monkeypatch.setattr(portfolio.discovery, "scoped_paper_evidence", unexpected)
    response = await portfolio.client.post(URL, json=request)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "NETWORK_MISMATCH"
    body["legs"][0]["identity"]["network"] = "TESTNET"
    response = await portfolio.client.post(URL, json=body)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "CONFIGURATION_INVALID"


async def test_selected_verified_collateral_is_coalesced_and_risk_bound(portfolio, monkeypatch):
    wire = spot_wire()
    portfolio.provider.markets[""] = market_wire()
    portfolio.provider.markets["xyz"] = market_wire("xyz", coin="xyz:BTC", index=0)
    provider_call = SummaryProvider.__call__

    def with_spot(provider, method, dex, deadline):
        if method == "spotMeta":
            provider.calls.append((method, dex))
            return wire
        return provider_call(provider, method, dex, deadline)

    monkeypatch.setattr(SummaryProvider, "__call__", with_spot)
    draft = await portfolio_draft(portfolio, (("", "BTC"), ("xyz", "BTC")))
    token = normalize_spot_tokens(wire, network="MAINNET", observed_at=portfolio.clock.now)[0]
    unit = token.financial_unit().model_dump(mode="json")
    risk = {"mode": "SOURCE_CONSTRAINED", "margin_mode": "ISOLATED", "capital_paper_quote": "34000",
            "leverage": "5", "valuation": {"collateral_unit": unit, "collateral_per_paper_quote": "1"}}
    for part in draft["partitions"]:
        part.update(unit=unit, collateral_requirement="RESOLVED", margin_mode="ISOLATED")
    for allocation in draft["allocations"]:
        allocation["unit"] = unit
    for leg in draft["legs"]:
        leg["assumptions"]["research_risk"] = risk
    result = await accepted(portfolio, draft)
    assert portfolio.provider.calls.count(("spotMeta", "")) == 1
    assert all(leg.paper_binding.research_risk_fingerprint is not None for leg in result.legs)
    assert all(leg.observed_collateral_unit == token.financial_unit() for leg in result.financial_bindings)
    assert len({snapshot.partition.capital_pool_id for snapshot in result.accounting}) == 2
    assert result.legs[0].source.financial.documented_units.price_denomination == "USDT"
    assert result.legs[1].source.financial.documented_units is None
    await verify_current_portfolio_sources(result, portfolio.discovery)
    assert portfolio.provider.calls.count(("spotMeta", "")) == 1


@pytest.mark.parametrize(("market_fields", "error"), [
    ({"isDelisted": True}, "MARKET_DELISTED"), ({"isHalted": True}, "MARKET_HALTED"),
    ({"isPaused": True}, "MARKET_PAUSED"), ({"isInverse": True}, "UNSUPPORTED_INSTRUMENT_PAYOFF"),
])
async def test_explicit_provider_restrictions_reject_preview(portfolio, market_fields, error):
    portfolio.provider.markets["xyz"] = meta(row("xyz:BTC", **market_fields))
    draft = await portfolio_draft(portfolio, (("", "BTC"), ("xyz", "BTC")))
    response = await portfolio.client.post(URL, json=draft)
    assert response.status_code == 422 and response.json()["detail"]["code"] == error


async def test_retirement_while_acquiring_another_leg_rejects_entire_preview(portfolio, monkeypatch):
    body = await portfolio_draft(portfolio, (("", "BTC"), ("xyz", "BTC")))
    resolve = portfolio.discovery.scoped_paper_evidence
    selection = body["legs"][0]["selection"]

    async def retire(identity, *args, **kwargs):
        if identity.dex == "xyz":
            await asyncio.sleep(0)
            retained = portfolio.discovery.scoped_namespace_evidence(identity.network, "", selection["generation_id"])
            portfolio.discovery.retire_scoped_namespace(retained, portfolio.clock.now)
        return await resolve(identity, *args, **kwargs)

    monkeypatch.setattr(portfolio.discovery, "scoped_paper_evidence", retire)
    response = await portfolio.client.post(URL, json=body)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "SCOPED_GENERATION_STALE"


@pytest.mark.parametrize(("failure", "status"), [("TIMEOUT", 504), ("RATE_LIMITED", 429), ("BUSY", 429)])
async def test_provider_failure_is_explicit(portfolio, monkeypatch, failure, status):
    draft = await portfolio_draft(portfolio)

    async def fail(*args, **kwargs):
        raise DiscoveryFailure(failure)

    monkeypatch.setattr(portfolio.discovery, "scoped_paper_evidence", fail)
    response = await portfolio.client.post(URL, json=draft)
    assert response.status_code == status and response.json()["detail"]["code"] == failure
    assert ("Retry-After" in response.headers) is (failure == "RATE_LIMITED")


async def test_cancelled_acquisition_abandons_preview(portfolio, monkeypatch):
    body = json.dumps(await portfolio_draft(portfolio)).encode()
    started, closed = asyncio.Event(), asyncio.Event()
    messages = []
    initial = True

    async def wait(*args, **kwargs):
        try:
            started.set()
            await asyncio.Future()
        finally:
            closed.set()

    async def unexpected(*args):
        raise AssertionError("disconnected scope must not reach preflight")

    async def receive():
        nonlocal initial
        if initial:
            initial = False
            return {"type": "http.request", "body": body}
        await started.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    monkeypatch.setattr(portfolio.discovery, "scoped_paper_evidence", wait)
    monkeypatch.setattr(portfolio.executor, "preflight", unexpected)
    scope = {"type": "http", "method": "POST", "scheme": "http", "path": URL, "raw_path": URL.encode(),
             "headers": [(b"content-type", b"application/json")], "query_string": b"", "root_path": ""}
    await asyncio.wait_for(portfolio.app(scope, receive, send), 2)
    assert closed.is_set()
    assert messages[0]["status"] == 499
    assert (b"cache-control", b"no-store") in messages[0]["headers"]


async def test_recovery_and_transport_reject_before_acquiring(portfolio, monkeypatch):
    draft = await portfolio_draft(portfolio)
    preview = (await accepted(portfolio, draft)).model_dump(mode="json")
    run_url = URL.replace("preview", "run")
    run = {"config": preview["config"], "expected": preview["binding"], "evaluated_at": preview["evaluated_at"]}
    before = list(portfolio.provider.calls)

    async def unexpected_admission(*args, **kwargs):
        pytest.fail("rejected portfolio request reached research admission")

    monkeypatch.setattr(portfolio.executor, "preflight", unexpected_admission)
    monkeypatch.setattr(portfolio.executor, "execute", unexpected_admission)
    for url in (URL, run_url):
        response = await portfolio.client.post(url, content=b" " * 65_537)
        assert response.status_code == 413
        assert response.headers["Cache-Control"] == "no-store"

    response = await portfolio.client.post(run_url, json=draft)
    assert response.status_code == 422 and response.json() == {"detail": {"code": "CONFIGURATION_INVALID"}}
    assert response.headers["Cache-Control"] == "no-store"

    portfolio.app.state.recovery_read_only = True
    for url, payload in ((URL, draft), (run_url, run)):
        response = await portfolio.client.post(url, json=payload)
        assert response.status_code == 403 and response.json() == {"code": "RESTORE_REVIEW_REQUIRED"}
        assert (await portfolio.client.head(url)).status_code == 405
    assert portfolio.provider.calls == before
