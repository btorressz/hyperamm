"""Scoped metadata changes are source-grounded and carry no research authority."""

import asyncio
from threading import Event

import pytest

from app.market_data.market_universe_discovery import DiscoveryFailure
from test_phase181_market_discovery import clock, meta, row, service  # noqa: F401


async def read_core(discovery, inventory=None):
    inventory = inventory or await discovery.namespace_inventory(network=discovery.network)
    assert inventory.generation is not None
    return await discovery.market_page(network=discovery.network, dex="",
                                       inventory_generation_id=inventory.generation.generation_id)


def by_coin(page):
    return {record.metadata.source_coin: record for record in page.records}


async def test_refresh_reports_material_source_changes_without_rewriting_old_page(service, clock):
    discovery, provider = service
    provider.markets[""] = {
        **meta(row("BTC", 3, maxLeverage=10, marginTableId=10, marginMode="normal"), row("OLD"), row("GONE")),
        "collateralToken": 0,
    }
    initial = await read_core(discovery)
    initial_bytes = initial.model_dump_json()
    assert initial.status == "AVAILABLE"
    assert by_coin(initial)["BTC"].trading_state == "UNKNOWN"
    assert by_coin(initial)["BTC"].financial.collateral_status == "UNRESOLVED"
    assert not by_coin(initial)["BTC"].changes

    clock.advance(11)
    provider.markets[""] = {
        **meta(row("NEW", isPaused=True),
               row("BTC", 5, maxLeverage=5, marginTableId=5, marginMode="noCross", isHalted=True),
               row("OLD", isDelisted=True)),
        "collateralToken": 268,
    }
    updated = await read_core(discovery)
    rows = by_coin(updated)
    assert updated.status == "AVAILABLE"
    assert updated.generation.generation_id != initial.generation.generation_id
    assert initial.model_dump_json() == initial_bytes
    assert rows["BTC"].metadata.universe_index == 1
    assert rows["BTC"].metadata.sz_decimals == 5
    assert rows["BTC"].financial.collateral_token_index == 268
    assert rows["BTC"].financial.margin.reported_max_leverage == 5
    assert rows["BTC"].trading_state == "HALTED"
    assert {"ASSET_INDEX_CHANGED", "PRECISION_CHANGED", "COLLATERAL_CHANGED", "MARGIN_CHANGED", "HALTED"} <= set(
        rows["BTC"].changes
    )
    assert rows["OLD"].trading_state == "DELISTED"
    assert "DELISTED" in rows["OLD"].changes
    assert rows["OLD"].metadata.listed is False
    assert rows["NEW"].trading_state == "PAUSED"
    assert "NEWLY_LISTED" in rows["NEW"].changes
    assert "GONE" not in rows
    assert updated.authority == "NONE" and not updated.paper_research_eligible and not updated.execution_eligible
    missing = await discovery.market_metadata(network=discovery.network, dex="", instrument_name="GONE",
                                             inventory_generation_id=updated.generation.inventory_generation_id)
    assert missing.error == "MARKET_NOT_FOUND" and missing.record is None


async def test_failed_namespace_cannot_confirm_missing_listing_and_does_not_poison_sibling(service, clock):
    discovery, provider = service
    previous = await discovery.namespace_inventory(network=discovery.network)
    prior = await discovery.market_page(network=discovery.network, dex="xyz",
                                        inventory_generation_id=previous.generation.generation_id)
    assert by_coin(prior)["xyz:BTC"].metadata.listed is True

    clock.advance(11)
    provider.markets["xyz"] = DiscoveryFailure("TIMEOUT")
    inventory = await discovery.namespace_inventory(network=discovery.network)
    id_ = inventory.generation.generation_id
    failed = await discovery.market_page(network=discovery.network, dex="xyz", inventory_generation_id=id_)
    absent = await discovery.market_metadata(network=discovery.network, dex="xyz", instrument_name="BTC",
                                             inventory_generation_id=id_)
    sibling = await discovery.market_page(network=discovery.network, dex="abc", inventory_generation_id=id_)
    assert failed.status in {"UNAVAILABLE", "PARTIAL"}
    assert failed.error == "TIMEOUT" and failed.total_count is None and not failed.page_complete
    assert not failed.records
    assert absent.error == "TIMEOUT" and absent.record is None
    assert sibling.status == "AVAILABLE" and by_coin(sibling)["abc:BTC"].metadata.listed is True
    assert by_coin(prior)["xyz:BTC"].metadata.listed is True


@pytest.mark.parametrize(("metadata_update", "row_update"), [
    ({}, {"szDecimals": 3}),
    ({}, {"isHalted": True}),
    ({}, {"isDelisted": True}),
    ({"collateralToken": 268}, {}),
    ({}, {"maxLeverage": 5, "marginTableId": 5, "marginMode": "noCross"}),
])
async def test_scoped_change_retires_affected_legacy_paper_binding(service, clock, metadata_update, row_update):
    discovery, provider = service
    legacy = await discovery.catalog()
    legacy_bytes = legacy.model_dump_json()
    identities = {record.source_coin: record.identity for record in legacy.catalog.records}
    generation = discovery.paper_generation(legacy.catalog_fingerprint, identities["xyz:BTC"])
    assert generation is not None and generation[1]()

    clock.advance(1)
    provider.markets["xyz"].update(metadata_update)
    provider.markets["xyz"]["universe"][0].update(row_update)
    scoped = await discovery.market_page(network=discovery.network, dex="xyz")
    assert scoped.status == "AVAILABLE"
    assert not scoped.paper_research_eligible
    assert not generation[1]()
    assert discovery.paper_generation(legacy.catalog_fingerprint, identities["xyz:BTC"]) is None
    assert legacy.model_dump_json() == legacy_bytes


async def test_legacy_refresh_cannot_publish_older_binding_after_concurrent_scoped_change(service, clock, monkeypatch):
    discovery, provider = service
    old_scope_received = asyncio.Event()
    release_sibling = Event()
    collect_metadata = discovery._get_metadata

    def delay_sibling(operation, dex, deadline):
        if (operation, dex) == ("meta", "abc") and not release_sibling.wait(5):
            raise DiscoveryFailure("TIMEOUT")
        return provider(operation, dex, deadline)

    async def observe_receipt(operation, dex, deadline, waiters, transform=None):
        result = await collect_metadata(operation, dex, deadline, waiters, transform)
        if (operation, dex) == ("meta", "xyz") and transform is None:
            old_scope_received.set()
        return result

    monkeypatch.setattr(discovery, "_client", delay_sibling)
    monkeypatch.setattr(discovery, "_get_metadata", observe_receipt)
    refresh = asyncio.create_task(discovery.catalog())
    try:
        await asyncio.wait_for(old_scope_received.wait(), timeout=3)
        clock.advance(1)
        provider.markets["xyz"]["universe"][0].update(szDecimals=5)
        scoped = await discovery.market_page(network=discovery.network, dex="xyz")
        assert by_coin(scoped)["xyz:BTC"].metadata.sz_decimals == 5
    finally:
        release_sibling.set()
        legacy = await refresh
    assert legacy.availability == "PARTIAL"
    assert legacy.catalog is None and legacy.catalog_fingerprint is None


async def test_scope_publication_order_cannot_supersede_newer_receipt(service, clock, monkeypatch):
    discovery, provider = service
    fallback_received, legacy_received = asyncio.Event(), asyncio.Event()
    release_fallback, release_legacy = asyncio.Event(), asyncio.Event()
    collect_metadata = discovery._get_metadata
    inventory = provider.inventory
    provider.inventory = DiscoveryFailure("UPSTREAM_ERROR")

    async def hold_core_publication(operation, dex, deadline, waiters, transform=None):
        result = await collect_metadata(operation, dex, deadline, waiters, transform)
        if (operation, dex) == ("meta", ""):
            if transform is None:
                legacy_received.set()
                await release_legacy.wait()
            elif not fallback_received.is_set():
                fallback_received.set()
                await release_fallback.wait()
        return result

    monkeypatch.setattr(discovery, "_get_metadata", hold_core_publication)
    fallback = asyncio.create_task(discovery.market_page(network=discovery.network))
    legacy = None
    try:
        await asyncio.wait_for(fallback_received.wait(), timeout=3)
        clock.advance(1)
        provider.inventory = inventory
        legacy = asyncio.create_task(discovery.catalog())
        await asyncio.wait_for(legacy_received.wait(), timeout=3)

        clock.advance(5)
        previous_meta = provider.markets[""]
        provider.markets[""] = {**previous_meta, "universe": [
            {**item, "szDecimals": 4} if item["name"] == "BTC" else item
            for item in previous_meta["universe"]
        ]}
        newer = await read_core(discovery)
        assert by_coin(newer)["BTC"].metadata.sz_decimals == 4

        release_fallback.set()
        older = await fallback
        if older.status != "RESTART_REQUIRED":
            assert older.status == "PARTIAL"
            assert by_coin(older)["BTC"].metadata.sz_decimals == 5
            assert not by_coin(older)["BTC"].changes
    finally:
        release_fallback.set()
        release_legacy.set()
        await fallback
        if legacy is not None:
            older_catalog = await legacy
    assert older_catalog.availability == "PARTIAL"
    assert older_catalog.catalog is None


async def test_explicit_provider_halt_blocks_the_market_in_a_fresh_legacy_catalog(service):
    discovery, provider = service
    provider.markets["xyz"]["universe"][0]["isHalted"] = True
    legacy = await discovery.catalog()
    identities = {record.source_coin: record.identity for record in legacy.catalog.records}
    assert discovery.paper_generation(legacy.catalog_fingerprint, identities["xyz:BTC"]) is None
    assert discovery.paper_generation(legacy.catalog_fingerprint, identities["abc:BTC"]) is not None


@pytest.mark.parametrize("malformed", [{"isHalted": "true"}, {"isPaused": 1}])
async def test_malformed_explicit_trading_state_does_not_publish_qualified_record(service, malformed):
    discovery, provider = service
    provider.markets["xyz"]["universe"][0].update(malformed)
    scoped = await discovery.market_page(network=discovery.network, dex="xyz")
    assert scoped.status in {"UNAVAILABLE", "PARTIAL"}
    assert scoped.error == "INVALID_DATA"
    assert not scoped.page_complete
    assert "xyz:BTC" not in by_coin(scoped)
