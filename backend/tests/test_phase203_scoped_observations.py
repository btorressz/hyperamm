"""Exercise the scoped API on the real discovery, observation and admission owners."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.amm.models import AmmModel
from app.api.market_universe import router
from app.market_data.market_capabilities import CapabilityObservation, evaluate_market_capability
from app.market_data.market_summaries import MarketSummaryObservations
from app.market_data.market_universe_discovery import DiscoveryFailure, MarketUniverseDiscovery
from app.simulation.executor import SimulationExecutor
from app.strategy.models import StrategyConfig
from test_phase181_market_discovery import clock, meta, row  # noqa: F401
from test_phase182_generalized_paper import proposal_for
from test_phase183b_market_risk_metadata import market_wire, spot_wire, tier
from test_phase185d_asset_paper import asset_proposal
from test_phase186h_market_summaries import SummaryProvider

URL = "/market-universe/scoped-observations"


class ScopedFixture:
    def __init__(self, clock, network="MAINNET"):
        self.provider = SummaryProvider()
        self.clock = clock
        self.discovery = MarketUniverseDiscovery(enabled=True, network=network, clock=lambda: clock.now,
                                                 client=self.provider)
        self.owner = MarketSummaryObservations(network, client=self.provider, clock=lambda: clock.now,
                                               timer=lambda: clock.seconds)
        self.executor = SimulationExecutor()
        app = FastAPI()
        app.include_router(router)
        app.state.market_universe_discovery = self.discovery
        app.state.market_summary_observations = self.owner
        app.state.simulation_executor = self.executor
        app.state.runtime = SimpleNamespace(config=StrategyConfig(market="BTC"))
        self.app = app
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

    async def market(self, dex="", name="BTC"):
        page = await self.discovery.market_page(network=self.discovery.network, dex=dex)
        record = next(record for record in page.records if record.metadata.identity.instrument_name == name)
        assert page.read_only and page.authority == "NONE"
        assert not page.paper_research_eligible and not page.execution_eligible
        return {"dex": dex, "instrument_name": name, "generation_id": page.generation.generation_id,
                "metadata_fingerprint": record.metadata_fingerprint}, record

    async def post(self, *selections, **options):
        return await self.client.post(URL, json={"network": self.discovery.network, "selections": selections, **options})

    async def close(self):
        await self.client.aclose()
        await self.owner.close()
        await self.discovery.close()
        await self.executor.shutdown()


@pytest.fixture
async def scoped(clock):
    # Explicit PAPER preflight uses application UTC, while the provider clock can advance in tests.
    clock.now = datetime.now(timezone.utc)
    fixture = ScopedFixture(clock)
    try:
        yield fixture
    finally:
        await fixture.close()


async def test_mixed_core_and_hip3_bind_to_upstream_positions_and_never_acquire_catalog(scoped):
    scoped.provider.markets[""]["universe"].insert(0, row("EARLY", isDelisted=True))
    core, _ = await scoped.market()
    hip, _ = await scoped.market("xyz")
    old, _ = await scoped.market("", "EARLY")
    before = list(scoped.provider.calls)
    response = await scoped.post(hip, old, core)
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "no-store"
    data = response.json()
    assert data["read_only"] and not data["execution_eligible"] and data["authority"] == "NONE"
    a, b, c = data["results"]
    assert a["context"]["mark_price"] == "201"
    assert c["context"]["mark_price"] == "103"
    assert b["context"]["status"] == "UNSUPPORTED"
    for result, selection in zip(data["results"], (hip, old, core), strict=True):
        capability = result["capability"]
        assert capability["metadata_fingerprint"] == selection["metadata_fingerprint"]
        assert capability["generation_id"] == selection["generation_id"]
        assert capability["decisions"]["DISCOVERED"]["status"] == "AVAILABLE"
        assert capability["decisions"]["OPERATIONAL_ELIGIBLE"]["status"] == "RESTRICTED"
        assert capability["decisions"]["VENUE_ACCEPTED"]["status"] == "RESTRICTED"
    assert a["capability"]["readiness"]["collateral"] == "UNRESOLVED"
    assert a["capability"]["readiness"]["reference_units"] == "PROVIDER_DENOMINATION_ONLY"
    assert c["capability"]["readiness"]["trading_state"] == "UNKNOWN"
    assert c["capability"]["decisions"]["PAPER_ELIGIBLE"]["reason"] == "SCENARIO_REQUIRED"
    assert c["capability"]["decisions"]["OPERATIONAL_ELIGIBLE"]["reason"] == "NATIVE_CONFIGURATION_SEPARATE"
    assert b["capability"]["decisions"]["PAPER_ELIGIBLE"]["reason"] == "DELISTED"
    assert set(scoped.provider.calls[len(before):]) == {("metaAndAssetCtxs", "xyz"), ("metaAndAssetCtxs", "")}


async def test_field_quality_is_independent_and_provider_units_are_preserved(scoped):
    key, _ = await scoped.market()
    raw = scoped.provider.context("")
    raw[1][1].update(funding="0.00501", oraclePx=None, dayNtlVlm=[0, [1], 0], openInterest="0",
                     prevDayPx="0")
    scoped.provider.contexts[""] = raw
    response = await scoped.post(key)
    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    context = result["context"]
    assert context["mark_price"] == "102"
    assert context["open_interest_base"] == "0"
    assert context["price_unit"] == "PROVIDER_QUOTE_PER_BASE"
    assert context["notional_unit"] == "PROVIDER_NOTIONAL_QUOTE"
    assert context["field_quality"] == {
        "mark_price": "CURRENT", "oracle_price": "UNAVAILABLE", "previous_day_price": "INVALID",
        "funding_rate": "INVALID", "funding_interval_seconds": "INVALID", "day_notional_volume": "INVALID",
        "open_interest_base": "CURRENT", "mark_change_vs_previous_day_percent": "INVALID",
    }
    assert result["capability"]["decisions"]["OBSERVED"]["status"] == "AVAILABLE"


@pytest.mark.parametrize("change", ["index", "precision", "collateral", "margin", "listing", "halt", "missing_row", "wrong_tag"])
async def test_material_context_metadata_conflict_retires_scope(scoped, change):
    key, _ = await scoped.market()
    raw = scoped.provider.context("")
    universe = raw[0]["universe"]
    if change == "index":
        universe[0], universe[1] = universe[1], universe[0]
    elif change == "precision":
        universe[1]["szDecimals"] = 2
    elif change == "collateral":
        raw[0]["collateralToken"] = 0
    elif change == "margin":
        universe[1].update(marginMode="normal", marginTableId=10, maxLeverage=10)
    elif change == "listing":
        universe[1]["isDelisted"] = True
    elif change == "halt":
        universe[1]["isHalted"] = True
    elif change == "missing_row":
        universe.pop()
    else:
        raw[1][1]["coin"] = "OTHER"
    scoped.provider.contexts[""] = raw
    response = await scoped.post(key)
    assert (response.status_code, response.json()) == (409, {"detail": "METADATA_CHANGED"})
    response = await scoped.post(key, observe=False)
    assert (response.status_code, response.json()) == (409, {"detail": "GENERATION_EXPIRED"})


@pytest.mark.parametrize("failure, quality", [
    ("short_context", "INVALID"), ("malformed_precision", "INVALID"), ("quote_claim", "UNSUPPORTED"),
    ("metadata_quote_claim", "UNSUPPORTED"),
    ("provider", "ERROR"),
])
async def test_unqualified_context_never_publishes_values(scoped, failure, quality):
    key, _ = await scoped.market()
    raw = scoped.provider.context("")
    if failure == "short_context":
        raw[1].pop()
    elif failure == "malformed_precision":
        raw[0]["universe"][1]["szDecimals"] = True
    elif failure == "quote_claim":
        raw[1][1]["quoteUnit"] = "USD"
    elif failure == "metadata_quote_claim":
        raw[0]["universe"][1]["quoteUnit"] = "USD"
    else:
        raw = DiscoveryFailure("UPSTREAM_ERROR")
    scoped.provider.contexts[""] = raw
    response = await scoped.post(key)
    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["context"]["mark_price"] is None
    assert result["context"]["field_quality"]["mark_price"] == quality
    assert result["capability"]["decisions"]["DISCOVERED"]["status"] == "AVAILABLE"
    assert result["capability"]["decisions"]["OBSERVED"]["status"] == "UNAVAILABLE"


async def test_partial_inventory_halted_market_and_restricted_request_paths(scoped):
    scoped.provider.inventory.append({"name": "xyz"})
    scoped.provider.markets[""]["universe"][1]["isHalted"] = True
    key, _ = await scoped.market()
    result = (await scoped.post(key, include_book=True)).json()["results"][0]
    assert result["capability"]["readiness"]["trading_state"] == "HALTED"
    assert result["capability"]["decisions"]["OBSERVED"]["status"] == "AVAILABLE"
    assert result["capability"]["decisions"]["PAPER_ELIGIBLE"]["reason"] == "HALTED"
    assert result["book"]["status"] == "UNSUPPORTED"
    calls = deepcopy(scoped.provider.calls)
    for bad, status in (
        ({"network": "TESTNET"}, 409),
        ({"selections": [key, key]}, 422),
        ({"selections": [dict(key, generation_id="a" * 32)]}, 409),
        ({"selections": [dict(key, metadata_fingerprint="a" * 64)]}, 409),
        ({"selections": [dict(key, instrument_name="UNKNOWN")]}, 404),
        ({"selections": [dict(key, source_coin="BTC")]}, 422),
    ):
        response = await scoped.client.post(URL, json={"network": "MAINNET", "selections": [key], **bad})
        assert response.status_code == status, response.text
    assert (await scoped.client.head(URL)).status_code == 405
    assert (await scoped.client.get(URL)).status_code == 405
    assert scoped.provider.calls == calls
    scoped.clock.advance(61)
    assert (await scoped.post(key)).json() == {"detail": "GENERATION_EXPIRED"}


async def test_testnet_identity_and_explicit_authoritative_paper_admission(scoped):
    key, record = await scoped.market()
    test_scope = ScopedFixture(scoped.clock, "TESTNET")
    try:
        test_key, test_record = await test_scope.market()
        assert record.metadata.identity != test_record.metadata.identity
        rejected = await test_scope.post(key)
        assert rejected.status_code == 409
        response = await test_scope.post(test_key, observe=False)
        assert response.json()["results"][0]["capability"]["identity"]["network"] == "TESTNET"
    finally:
        await test_scope.close()

    proposal = proposal_for(record.metadata, price="100", frames=4).model_dump(mode="json")
    result = (await scoped.post(key, observe=False, scenario=proposal)).json()["results"][0]
    assert result["capability"]["decisions"]["PAPER_ELIGIBLE"]["reason"] == "AUTHORITATIVE_CATALOG_REQUIRED"

    # The explicit proposal may reuse an already qualified authoritative catalog.
    scoped.clock.advance(.01)
    scoped.owner.clock = lambda: max(scoped.clock.now, datetime.now(timezone.utc))
    assert (await scoped.discovery.catalog()).availability == "AVAILABLE"
    response = await scoped.post(key, observe=False, scenario=proposal)
    assert response.status_code == 200, response.text
    cap = response.json()["results"][0]["capability"]
    assert cap["decisions"]["PAPER_ELIGIBLE"]["reason"] == "AUTHORITATIVE_SCENARIO_ADMITTED", cap
    assert cap["readiness"]["curves"] == {"CONSTANT_PRODUCT": "FEASIBLE", "CONCENTRATED": "SCENARIO_REQUIRED"}
    assert cap["decisions"]["VENUE_ACCEPTED"]["status"] == "RESTRICTED"

async def test_newer_authoritative_metadata_retires_incompatible_scoped_capabilities(scoped):
    key, _ = await scoped.market()
    scoped.clock.advance(1)
    scoped.provider.markets[""]["universe"][1]["szDecimals"] = 2
    assert (await scoped.discovery.catalog()).availability == "AVAILABLE"
    response = await scoped.post(key, observe=False)
    assert (response.status_code, response.json()) == (409, {"detail": "METADATA_CHANGED"})
    replacement, record = await scoped.market()
    assert record.metadata.sz_decimals == 2 and "PRECISION_CHANGED" in record.changes
    assert replacement["generation_id"] != key["generation_id"]


async def test_capability_does_not_promote_expired_or_unsupported_financial_evidence(scoped):
    scoped.provider.markets[""]["universe"][1].update(marginMode="unrecognized", marginTableId=10)
    key, record = await scoped.market()
    scope = scoped.discovery.scoped_namespace_evidence("MAINNET", "", key["generation_id"])
    now = scoped.clock.now + timedelta(seconds=15)
    observation = CapabilityObservation(
        identity=record.metadata.identity, generation_id=key["generation_id"],
        metadata_fingerprint=key["metadata_fingerprint"], valid_until=now - timedelta(seconds=1),
        fingerprint="a" * 64, quality="CURRENT", price="CURRENT", funding="CURRENT",
    )
    capability = evaluate_market_capability(
        record, scope.generation, evaluated_at=now, max_age_seconds=60, observation=observation,
    )
    assert capability.decisions["OBSERVED"].status == "STALE"
    assert capability.readiness.price == "STALE"
    assert capability.readiness.margin == "UNSUPPORTED"
    assert capability.readiness.collateral == "UNAVAILABLE"
    assert capability.decisions["PAPER_ELIGIBLE"].status == "UNAVAILABLE"

async def test_concentrated_admission_and_resolved_collateral_require_existing_evidence(scoped, monkeypatch):
    provider = scoped.provider
    provider.markets[""] = market_wire(table=56, tiers=[tier("0", 10), tier("1000", 5)])
    call = SummaryProvider.__call__

    def supplied_spot(self, operation, selector, deadline):
        return spot_wire() if operation == "spotMeta" else call(self, operation, selector, deadline)

    monkeypatch.setattr(SummaryProvider, "__call__", supplied_spot)
    key, record = await scoped.market()
    response = await scoped.post(key, observe=False)
    assert response.json()["results"][0]["capability"]["readiness"]["collateral"] == "UNRESOLVED"

    scoped.clock.advance(.01)
    scoped.owner.clock = lambda: max(scoped.clock.now, datetime.now(timezone.utc))
    catalog = await scoped.discovery.catalog()
    metadata = next(row for row in catalog.catalog.records if row.identity == record.metadata.identity)
    scenario = asset_proposal(metadata, catalog=catalog.catalog_fingerprint, frames=4,
                              settings={"amm_model": AmmModel.CONCENTRATED})
    response = await scoped.post(key, observe=False, scenario=scenario.model_dump(mode="json"))
    assert response.status_code == 200, response.text
    cap = response.json()["results"][0]["capability"]
    assert cap["readiness"]["collateral"] == "RESOLVED"
    assert cap["readiness"]["margin"] == "TIERS_QUALIFIED"
    assert cap["readiness"]["reference_units"] == "DOCUMENTED_CORE_UNITS"
    assert cap["financial_source"]["documented_units"]["price_denomination"] == "USDT"
    assert cap["readiness"]["curves"] == {"CONSTANT_PRODUCT": "SCENARIO_REQUIRED", "CONCENTRATED": "FEASIBLE"}
