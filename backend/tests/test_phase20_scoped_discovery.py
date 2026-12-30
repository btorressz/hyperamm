"""Bounded discovery traversal and provider ownership acceptance."""
import asyncio
from collections import Counter
from threading import Event, Lock

import pytest

from app.market_data.market_universe_contracts import MAX_CATALOG_RECORDS
from app.market_data.market_universe_discovery import (
    MAX_CONCURRENCY, MAX_JSON_DEPTH, MAX_NAMESPACES, MAX_PROVIDER_BYTES, MAX_SCOPED_ACQUISITIONS,
    MAX_SCOPED_GENERATIONS, MAX_SCOPED_RECORDS, MAX_SCOPED_WAITERS, DiscoveryFailure, MarketUniverseDiscovery,
)
from app.market_data.market_universe_scopes import MarketPageQuery
from app.market_data.provider_budget import HyperliquidBudget
from test_phase181_market_discovery import Provider, WireResponse, clock, meta, row, service, wire


NETWORK = "MAINNET"


async def test_large_inventory_and_records_traverse_without_authoritative_catalog(clock, record_property):
    provider = Provider()
    dexes = [f"builder{i:02d}" for i in reversed(range(70))]
    coins = [f"ASSET{i:03d}" for i in reversed(range(65))]
    provider.inventory = [None, *({"name": dex} for dex in dexes)]
    provider.markets = {
        dex: meta(*(row(f"{dex}:{coin}" if dex else coin) for coin in coins))
        for dex in ["", *dexes]
    }
    discovery = MarketUniverseDiscovery(enabled=True, network=NETWORK, client=provider, clock=lambda: clock.now)
    try:
        first = await discovery.namespace_inventory(network=NETWORK, page_size=10)
        assert first.total_count == len(dexes) + 1 > MAX_NAMESPACES
        assert first.generation.inventory_complete and first.generation.namespace_metadata_complete is None
        assert first.qualified_count == 0
        assert provider.calls == [("perpDexs", "")]
        inventory_id = first.generation.generation_id
        named = await discovery.namespace_inventory(
            network=NETWORK, page_size=10, search="Builder69", expected_generation_id=inventory_id,
        )
        assert [(item.dex, item.provider_index) for item in named.records] == [("builder69", 1)]
        assert named.total_count == named.retained_count == 71 and named.match_count == 1
        assert provider.calls == [("perpDexs", "")]
        observed = []
        page = first
        while True:
            observed.extend(page.records)
            assert page.generation == first.generation and page.page_complete
            if page.next_cursor is None:
                break
            page = await discovery.namespace_inventory(network=NETWORK, page_size=10, cursor=page.next_cursor)
        assert [item.dex for item in observed] == ["", *sorted(dexes)]
        assert observed[0].provider_index == 0 and observed[1].provider_index == len(dexes)
        assert all(item.status == "AWAITING_QUALIFICATION" for item in observed)
        keys = []
        for entry in observed:
            page = await discovery.market_page(
                network=NETWORK, dex=entry.dex, inventory_generation_id=inventory_id, page_size=30,
            )
            generation = page.generation
            initial_calls = len(provider.calls)
            searched = await discovery.market_page(
                network=NETWORK, dex=entry.dex, page_size=30, expected_generation_id=generation.generation_id,
                query=MarketPageQuery(search="ASSET064", listing="LISTED"),
            )
            assert [item.metadata.identity.instrument_name for item in searched.records] == ["ASSET064"]
            assert searched.total_count == searched.qualified_count == searched.retained_count == 65
            assert searched.match_count == 1 and len(provider.calls) == initial_calls
            actual = []
            while True:
                actual.extend(item.metadata.identity.instrument_name for item in page.records)
                keys.extend(item.metadata.identity.stable_key for item in page.records)
                assert generation == page.generation
                assert page.total_count == page.qualified_count == len(coins)
                assert page.page_complete and generation.records_complete and generation.namespace_metadata_complete
                assert not page.paper_research_eligible and not page.execution_eligible
                if page.next_cursor is None:
                    break
                page = await discovery.market_page(network=NETWORK, dex=entry.dex, cursor=page.next_cursor, page_size=30)
            assert actual == sorted(coins)
        assert len(keys) == len(set(keys)) == len(observed) * len(coins) > MAX_CATALOG_RECORDS
        assert Counter(provider.calls) == {("perpDexs", ""): 1, **{("meta", item.dex): 1 for item in observed}}
        assert discovery._snapshot is None
        assert len(discovery._scoped_generations) == MAX_SCOPED_GENERATIONS
        assert discovery._scoped_records <= MAX_SCOPED_RECORDS
        record_property("traversed_records", len(keys))
        record_property("observed_namespaces", len(observed))
        record_property("provider_requests", len(provider.calls))
        record_property("retained_generations", len(discovery._scoped_generations))
        record_property("retained_records", discovery._scoped_records)
        assert (await discovery.catalog()).inventory.error == "CATALOG_CAPACITY"
    finally:
        await discovery.close()


async def test_cursors_bind_scope_and_generation_without_refetch(service, clock):
    discovery, provider = service
    inventory = await discovery.namespace_inventory(network=NETWORK, page_size=1)
    first = await discovery.market_page(network=NETWORK, page_size=1)
    cursor = first.next_cursor
    assert first.records[0].metadata.source_coin == "BTC"
    assert cursor and len(cursor) <= 512
    for kwargs in (
        {"cursor": "~"},
        {"cursor": ("A" if cursor[0] != "A" else "B") + cursor[1:]},
        {"cursor": inventory.next_cursor},
        {"cursor": cursor, "dex": "abc"},
        {"cursor": cursor, "inventory_generation_id": "a" * 32},
        {"cursor": cursor, "expected_generation_id": inventory.generation.generation_id},
    ):
        invalid = await discovery.market_page(network=NETWORK, page_size=1, **kwargs)
        assert invalid.status == "RESTART_REQUIRED" and invalid.error == "INVALID_CURSOR"
        assert invalid.generation is None
    assert (await discovery.market_page(network="TESTNET", page_size=1, cursor=cursor)).error == "NETWORK_MISMATCH"
    assert (await discovery.market_page(network=NETWORK, page_size=2, cursor=cursor)).error == "INVALID_CURSOR"
    next_page = await discovery.market_page(
        network=NETWORK, page_size=1, cursor=cursor, expected_generation_id=first.generation.generation_id,
    )
    assert next_page.records[0].metadata.source_coin == "DOGE"
    lookup = await discovery.market_metadata(
        network=NETWORK, instrument_name="DOGE", expected_generation_id=first.generation.generation_id,
    )
    assert lookup.record == next_page.records[0]
    assert next_page.generation == first.generation and lookup.generation == first.generation
    assert provider.calls == [("perpDexs", ""), ("meta", "")]
    clock.advance(10)
    expired = await discovery.market_page(network=NETWORK, page_size=1, cursor=cursor)
    assert expired.status == "RESTART_REQUIRED" and expired.error == "GENERATION_EXPIRED"
    assert (await discovery.namespace_inventory(network=NETWORK, page_size=1, cursor=inventory.next_cursor)).status == "RESTART_REQUIRED"
    assert (await discovery.namespace_inventory(
        network=NETWORK, page_size=1, expected_generation_id=inventory.generation.generation_id,
    )).status == "RESTART_REQUIRED"
    assert provider.calls == [("perpDexs", ""), ("meta", "")]
    renewed = await discovery.market_page(network=NETWORK, page_size=1)
    assert renewed.generation.generation_id != first.generation.generation_id
    assert renewed.records[0].metadata.identity == first.records[0].metadata.identity


async def test_cursor_from_previous_process_requires_restart_without_sending(service):
    discovery, _ = service
    first = await discovery.market_page(network=NETWORK, page_size=1)
    provider = Provider()
    replacement = MarketUniverseDiscovery(enabled=True, network=NETWORK, client=provider)
    try:
        expired = await replacement.market_page(network=NETWORK, page_size=1, cursor=first.next_cursor)
        assert expired.status == "RESTART_REQUIRED" and expired.error == "INVALID_CURSOR"
        assert not provider.calls
    finally:
        await replacement.close()


async def test_namespace_failure_and_incomplete_inventory_are_isolated(service):
    discovery, provider = service
    provider.inventory = [None, {"name": "abc"}, {"name": "xyz"}, {"name": "xyz"}, {"name": "$"}, None]
    provider.markets["abc"] = DiscoveryFailure("FORBIDDEN")
    response = await discovery.namespace_inventory(network=NETWORK)
    assert response.status == "PARTIAL" and response.page_complete and response.total_count is None
    assert not response.generation.inventory_complete and not response.generation.records_complete
    assert response.inventory_issues.model_dump() == {"malformed": 2, "duplicate": 1}
    assert response.records[-1].status == "CONFLICT"
    assert (await discovery.market_page(network=NETWORK, dex="xyz")).error == "NAMESPACE_CONFLICT"
    failed = await discovery.market_page(network=NETWORK, dex="abc")
    assert failed.status == "UNAVAILABLE" and failed.error == "FORBIDDEN"
    assert not failed.generation.namespace_metadata_complete and not failed.page_complete
    assert failed.total_count is None and failed.qualified_count == 0
    core = await discovery.market_page(network=NETWORK)
    assert core.status == "PARTIAL" and core.page_complete and core.generation.namespace_metadata_complete
    assert not core.generation.inventory_complete and core.total_count == len(provider.markets[""]["universe"])
    assert (await discovery.market_page(network=NETWORK, dex="abc")).generation == failed.generation
    assert provider.calls == [("perpDexs", ""), ("meta", "abc"), ("meta", "")]


@pytest.mark.parametrize("raw", [[], {}, [None, *({"name": "a"} for _ in range(8192))]])
async def test_unavailable_inventory_preserves_independent_core(raw, service):
    discovery, provider = service
    provider.inventory = raw
    inventory = await discovery.namespace_inventory(network=NETWORK)
    assert inventory.status == "UNAVAILABLE" and inventory.total_count is None and not inventory.records
    core = await discovery.market_page(network=NETWORK, page_size=1)
    assert core.status == "PARTIAL" and not core.generation.inventory_complete
    assert core.generation.inventory_generation_id is None and core.generation.namespace_metadata_complete
    assert (await discovery.market_page(network=NETWORK, page_size=1, cursor=core.next_cursor)).generation == core.generation
    assert (await discovery.market_page(network=NETWORK, dex="abc")).status == "UNAVAILABLE"


@pytest.mark.parametrize("namespace_meta", [meta(), meta(row("abc:BTC"), row("abc:BTC"))])
async def test_empty_or_ambiguous_namespace_has_no_known_total(service, namespace_meta):
    discovery, provider = service
    provider.markets["abc"] = namespace_meta
    failed = await discovery.market_page(network=NETWORK, dex="abc")
    assert failed.status == "UNAVAILABLE" and failed.error in {"MISSING_METADATA", "NAMESPACE_CONFLICT"}
    assert failed.total_count is None and not failed.generation.records_complete
    assert failed.next_cursor is None and not failed.records


async def test_eviction_requires_restart_and_record_bound_is_independent_of_count(service, record_property):
    discovery, provider = service
    dexes = ["", "abc", "xyz", "next"]
    provider.inventory.append({"name": dexes[-1]})
    for dex in dexes:
        provider.markets[dex] = meta(*(row(f"{dex + ':' if dex else ''}A{i}")
                                       for i in range(MAX_CATALOG_RECORDS)))
    first = await discovery.market_page(network=NETWORK, page_size=1)
    for dex in dexes[1:]:
        latest = await discovery.market_page(network=NETWORK, dex=dex)
        assert latest.total_count == MAX_CATALOG_RECORDS
    assert discovery._scoped_records == MAX_SCOPED_RECORDS
    assert len(discovery._scoped_generations) == MAX_SCOPED_RECORDS // MAX_CATALOG_RECORDS
    assert (await discovery.market_page(network=NETWORK, page_size=1, cursor=first.next_cursor)).status == "RESTART_REQUIRED"
    assert provider.calls.count(("meta", "")) == 1
    record_property("retained_record_limit", discovery._scoped_records)


async def test_concurrent_scopes_share_pool_queue_and_last_waiter_cancellation(record_property):
    provider = Provider()
    dexes = [f"d{i}" for i in range(10)]
    provider.inventory.extend({"name": dex} for dex in dexes)
    provider.markets.update({dex: meta(row(f"{dex}:BTC")) for dex in dexes})
    started, release, lock = Event(), Event(), Lock()
    active = peak = 0

    def blocked(method, dex, deadline):
        nonlocal active, peak
        if method != "meta":
            return provider(method, dex, deadline)
        with lock:
            active += 1
            peak = max(peak, active)
            if active == MAX_CONCURRENCY:
                started.set()
        try:
            assert release.wait(4)
            return provider(method, dex, deadline)
        finally:
            with lock:
                active -= 1

    discovery = MarketUniverseDiscovery(enabled=True, network=NETWORK, client=blocked)
    try:
        await discovery.namespace_inventory(network=NETWORK)
        callers = [asyncio.create_task(discovery.market_page(network=NETWORK, dex=dex)) for dex in dexes]
        assert await asyncio.to_thread(started.wait, 3)
        same = asyncio.create_task(discovery.market_page(network=NETWORK, dex=dexes[0]))
        await asyncio.sleep(0)
        assert len(discovery._scoped_acquisitions) == MAX_SCOPED_ACQUISITIONS
        callers[0].cancel()
        callers[4].cancel()  # A queued acquisition with no remaining reader must issue no provider request.
        for index in (0, 4):
            with pytest.raises(asyncio.CancelledError):
                await callers[index]
        release.set()
        assert (await same).status == "AVAILABLE"
        results = await asyncio.gather(*(task for task in callers if not task.cancelled()))
        assert sum(result.error == "BUSY" for result in results) == len(dexes) - MAX_SCOPED_ACQUISITIONS
        assert provider.calls.count(("meta", dexes[0])) == 1
        assert ("meta", dexes[4]) not in provider.calls
        assert peak == MAX_CONCURRENCY and not discovery._scoped_acquisitions
        record_property("peak_provider_concurrency", peak)
        record_property("peak_scoped_acquisitions", MAX_SCOPED_ACQUISITIONS)
    finally:
        release.set()
        await discovery.close()


async def test_scoped_shutdown_drains_a_cancelled_transport():
    started, release = Event(), Event()

    def blocked(method, dex, deadline):
        started.set()
        assert release.wait(4)
        return [None]

    discovery = MarketUniverseDiscovery(enabled=True, network=NETWORK, client=blocked)
    caller = asyncio.create_task(discovery.namespace_inventory(network=NETWORK))
    try:
        assert await asyncio.to_thread(started.wait, 2)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        closing = asyncio.create_task(discovery.close())
        await asyncio.sleep(0)
        assert not closing.done()
        assert (await discovery.namespace_inventory(network=NETWORK)).error == "CLOSED"
        release.set()
        await closing
        assert not discovery._scoped_acquisitions
    finally:
        release.set()
        await discovery.close()


async def test_equivalent_scoped_waiters_are_bounded_and_coalesce():
    release = Event()
    calls = []

    def blocked(method, dex, deadline):
        calls.append(method)
        assert release.wait(4)
        return [None, {"name": "abc"}]

    discovery = MarketUniverseDiscovery(enabled=True, network=NETWORK, client=blocked)
    waiters = []
    try:
        waiters = [asyncio.create_task(discovery.namespace_inventory(network=NETWORK))
                   for _ in range(MAX_SCOPED_WAITERS)]
        await asyncio.sleep(0)
        assert discovery._scoped_waiters == MAX_SCOPED_WAITERS
        assert (await discovery.namespace_inventory(network=NETWORK)).error == "BUSY"
        release.set()
        responses = await asyncio.gather(*waiters)
        assert all(item.status == "AVAILABLE" for item in responses)
        assert len({item.generation.generation_id for item in responses}) == 1
        assert calls == ["perpDexs"] and discovery._scoped_waiters == 0
    finally:
        release.set()
        await asyncio.gather(*waiters, return_exceptions=True)
        await discovery.close()


@pytest.mark.parametrize(("body", "error"), [
    (b"{", "INVALID_DATA"),
    (b"[" * (MAX_JSON_DEPTH + 1) + b"]" * (MAX_JSON_DEPTH + 1), "INVALID_DATA"),
    (b" " * (MAX_PROVIDER_BYTES + 1), "RESPONSE_TOO_LARGE"),
])
async def test_scoped_defensive_transport_bounds_do_not_publish_pages(wire, body, error):
    requests, responses, _ = wire
    responses[:] = [WireResponse(body=b'[null,{"name":"abc"}]'), WireResponse(body=body)]
    discovery = MarketUniverseDiscovery(enabled=True, network=NETWORK, budget=HyperliquidBudget())
    try:
        assert (await discovery.namespace_inventory(network=NETWORK)).status == "AVAILABLE"
        failed = await discovery.market_page(network=NETWORK, dex="abc")
        assert failed.status == "UNAVAILABLE" and failed.error == error
        assert not failed.generation.records_complete and failed.total_count is None
        assert not failed.page_complete and failed.next_cursor is None and not failed.records
        assert len(requests) == 2
    finally:
        await discovery.close()


async def test_same_instrument_name_has_distinct_identity_on_each_network_and_dex(service):
    mainnet, provider = service
    testnet = MarketUniverseDiscovery(enabled=True, network="TESTNET", client=provider)
    try:
        results = [
            await owner.market_metadata(network=network, dex=dex, instrument_name="BTC")
            for owner, network, dex in (
                (mainnet, NETWORK, ""), (mainnet, NETWORK, "abc"), (testnet, "TESTNET", ""),
            )
        ]
        assert len({result.record.metadata.identity.stable_key for result in results}) == 3
        assert len({result.record.metadata_fingerprint for result in results}) == 3
        assert [result.record.metadata.source_coin for result in results] == ["BTC", "abc:BTC", "BTC"]
        assert [result.generation.network for result in results] == [NETWORK, NETWORK, "TESTNET"]
    finally:
        await testnet.close()


async def test_real_shared_budget_and_cached_pages(wire):
    requests, responses, _ = wire
    responses[:] = [WireResponse(body=b'[null,{"name":"abc"}]'),
                    WireResponse(body=b'{"universe":[{"name":"BTC","szDecimals":2},{"name":"ETH","szDecimals":4}]}')]
    budget = HyperliquidBudget(ceiling=60)
    discovery = MarketUniverseDiscovery(enabled=True, network=NETWORK, budget=budget)
    try:
        inventory = await discovery.namespace_inventory(network=NETWORK, page_size=1)
        assert (await discovery.namespace_inventory(network=NETWORK, page_size=1, cursor=inventory.next_cursor)).page_complete
        first = await discovery.market_page(network=NETWORK, page_size=1)
        assert (await discovery.market_page(network=NETWORK, page_size=1, cursor=first.next_cursor)).page_complete
        assert (await discovery.market_page(network=NETWORK, dex="abc")).error == "RATE_LIMITED"
        assert len(requests) == 2 and budget.metrics()["rolling_weight"] == 40
        assert budget.metrics()["counts"]["discovery", "meta", "capacity"] == 1
    finally:
        await discovery.close()


async def test_official_429_uses_shared_backoff_without_another_provider_send(wire):
    requests, responses, _ = wire
    responses[:] = [WireResponse(body=b'[null,{"name":"abc"}]'), WireResponse(status=429)]
    budget = HyperliquidBudget()
    discovery = MarketUniverseDiscovery(enabled=True, network=NETWORK, budget=budget)
    try:
        assert (await discovery.namespace_inventory(network=NETWORK)).page_complete
        assert (await discovery.market_page(network=NETWORK, dex="abc")).error == "RATE_LIMITED"
        assert (await discovery.market_page(network=NETWORK)).error == "RATE_LIMITED"
        assert len(requests) == 2 and budget.metrics()["rolling_weight"] == 40
        assert budget.metrics()["counts"]["discovery", "meta", "cooldown"] == 1
    finally:
        await discovery.close()
