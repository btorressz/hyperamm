"""Run scoped observations through the shared bounded HTTPS transport."""
import asyncio
from collections import Counter
from datetime import timedelta
import json
from threading import Event, Lock
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from hyperliquid.utils.constants import MAINNET_API_URL
from requests.adapters import HTTPAdapter
from requests.exceptions import Timeout

from app.api.market_universe import router
from app.market_data import market_summaries as summaries
from app.market_data.market_universe_discovery import MAX_SCOPED_GENERATIONS, DiscoveryFailure, MarketUniverseDiscovery
from app.market_data.models import MarketDataMode
from app.market_data.provider_budget import HyperliquidBudget
from app.strategy.models import ExecutionMode
from test_phase181_market_discovery import WireResponse, clock, meta, row  # noqa: F401
from test_phase186h_market_summaries import SummaryProvider

NETWORK = "MAINNET"
URL = "/market-universe/scoped-observations"


class ScopedResources:
    def __init__(self, clock, ceiling):
        self.clock = clock
        self.budget = HyperliquidBudget(ceiling, clock=lambda: clock.seconds)
        self.discovery = MarketUniverseDiscovery(enabled=True, network=NETWORK, budget=self.budget,
                                                 clock=lambda: clock.now)
        self.owner = summaries.MarketSummaryObservations(NETWORK, budget=self.budget, clock=lambda: clock.now,
                                                        timer=lambda: clock.seconds)
        self.provider = SummaryProvider()
        self.calls = Counter()
        self.transport_timeouts = {}
        self.lock = Lock()
        self.active = self.peak = 0
        self.on_send = None

    def send(self, request, **options):
        payload = json.loads(request.body)
        operation = payload["type"]
        selector = payload.get("dex", payload.get("coin", ""))
        assert request.url == f"{MAINNET_API_URL}/info" and request.method == "POST"
        assert not {"authorization", "cookie"}.intersection(key.lower() for key in request.headers)
        assert options["stream"] is True and 0 < options["timeout"] <= 5
        with self.lock:
            self.calls[operation, selector] += 1
            self.transport_timeouts[operation, selector] = options["timeout"]
            self.active += 1
            self.peak = max(self.active, self.peak)
        try:
            override = self.on_send(operation, selector) if self.on_send else None
            if override is not None:
                return override
            if operation == "l2Book":
                assert payload == {"type": "l2Book", "coin": selector}
                raw = {"coin": selector, "time": int(self.clock.now.timestamp() * 1000),
                       "levels": [[{"px": "99", "sz": "1"}], [{"px": "101", "sz": "2"}]]}
            else:
                assert operation in {"perpDexs", "meta", "metaAndAssetCtxs"}
                raw = self.provider(operation, selector, None)
            return WireResponse(body=json.dumps(raw).encode())
        finally:
            with self.lock:
                self.active -= 1

    async def selections(self, *dexes, count=1):
        result = []
        for dex in dexes:
            page = await self.discovery.market_page(network=NETWORK, dex=dex)
            assert page.status == "AVAILABLE"
            for record in [record for record in page.records if record.metadata.listed][:count]:
                result.append(summaries.ScopedObservationSelection(
                    dex=dex, instrument_name=record.metadata.identity.instrument_name,
                    generation_id=page.generation.generation_id,
                    metadata_fingerprint=record.metadata_fingerprint,
                ))
        return tuple(result)

    async def request(self, *selections, **options):
        request = summaries.ScopedObservationRequest(network=NETWORK, selections=selections, **options)
        return await self.owner.summarize_scoped(request, self.discovery,
                                                operating_mode="DEMO/PAPER", native_market="BTC")

    async def close(self):
        await self.owner.close()
        await self.discovery.close()
        self.budget.close()


@pytest.fixture
async def setup(clock, monkeypatch):
    hosts = []

    def create(ceiling=900):
        host = ScopedResources(clock, ceiling)
        hosts.append(host)
        monkeypatch.setattr(HTTPAdapter, "send", lambda _self, request, **kw: host.send(request, **kw))
        monkeypatch.setattr(summaries, "monotonic", lambda: clock.seconds)
        return host

    yield create
    for host in hosts:
        await host.close()


async def test_scoped_calls_coalesce_and_share_the_three_active_slots(setup, record_property):
    host = setup()
    core, same_scope, xyz, abc, blocked = await host.selections("", count=2) + await host.selections(
        "xyz", "abc", "def")
    prior = host.calls.copy()
    three_active, release = Event(), Event()

    def hold(operation, selector):
        assert operation == "metaAndAssetCtxs"
        if host.active == summaries.MAX_ACTIVE:
            three_active.set()
        assert release.wait(5)

    host.on_send = hold
    callers = [asyncio.create_task(host.request(selection)) for selection in (core, same_scope, xyz, abc)]
    try:
        assert await asyncio.to_thread(three_active.wait, 3)
        result, = (await host.request(blocked)).results
        assert result.context.error == "CAPACITY"
        assert len(host.owner._tasks) == host.peak == summaries.MAX_ACTIVE == 3
    finally:
        release.set()
        outcomes = await asyncio.gather(*callers)
    assert all(response.results[0].context.status == "CURRENT" for response in outcomes)
    assert host.calls - prior == {("metaAndAssetCtxs", dex): 1 for dex in ("", "xyz", "abc")}
    cache_response, = (await host.request(core, refresh=True)).results
    assert cache_response.context == outcomes[0].results[0].context
    assert host.budget.metrics()["counts"]["summary", "cache_reuse"] == 1
    assert host.discovery._snapshot is None
    record_property("scoped_context_provider_calls", sum((host.calls - prior).values()))
    record_property("peak_concurrent_scoped_sends", host.peak)


async def test_contexts_and_books_share_the_rolling_request_and_cache_caps(setup, record_property):
    host = setup()
    dexes = [f"builder{i:02d}" for i in range(13)]
    host.provider.inventory.extend({"name": dex} for dex in dexes)
    host.provider.markets.update({dex: meta(row(f"{dex}:BTC")) for dex in dexes})
    selections = await host.selections(*dexes)
    prior = host.calls.copy()
    for selection in selections[:-1]:
        result, = (await host.request(selection, include_book=True)).results
        assert result.context.status == result.book.status == "CURRENT"
    assert len(host.owner._cache) == summaries.CACHE_CAPACITY == 24
    first, = (await host.request(selections[0], include_book=True, refresh=True)).results
    assert first.book.midpoint == "100"
    limited, = (await host.request(selections[-1], include_book=True)).results
    assert limited.context.error == limited.book.reason == "RATE_LIMITED"
    calls = host.calls - prior
    assert sum(calls.values()) == summaries.MAX_REQUESTS_PER_MINUTE == 24
    assert sum(value for (operation, _), value in calls.items() if operation == "l2Book") == 12
    counts = host.budget.metrics()["counts"]
    assert counts["summary", "l2Book", "charged_weight"] == 24
    assert counts["summary", "metaAndAssetCtxs", "charged_weight"] == 240
    record_property("scoped_observation_provider_calls_per_minute", sum(calls.values()))
    record_property("scoped_observation_provider_weight", 264)
    record_property("retained_observation_entries", len(host.owner._cache))

    oldest_key = next(iter(host.owner._cache))
    host.clock.advance(61)
    renewed, = await host.selections(dexes[-1])
    current, = (await host.request(renewed, include_book=True)).results
    assert current.context.status == current.book.status == "CURRENT"
    assert oldest_key not in host.owner._cache and len(host.owner._cache) <= summaries.CACHE_CAPACITY
    assert host.discovery._snapshot is None


async def test_scoped_observations_use_remaining_shared_provider_weight(setup):
    host = setup(60)
    core, = await host.selections("")
    prior = host.calls.copy()
    result, = (await host.request(core, include_book=True)).results
    assert result.context.error == result.book.reason == "RATE_LIMITED"
    assert result.context.mark_price is None and not result.book.best_bid
    assert host.calls == prior
    metrics = host.budget.metrics()
    assert metrics["rolling_weight"] == 40
    assert metrics["counts"]["summary", "metaAndAssetCtxs", "capacity"] == 1


async def test_shared_429_backoff_and_provider_timeout_are_independent_of_catalog(setup):
    host = setup()
    core, = await host.selections("")
    host.on_send = lambda *_: WireResponse(status=429, headers={"Retry-After": "33"})
    limited, = (await host.request(core, include_book=True)).results
    assert limited.context.error == limited.book.reason == "RATE_LIMITED"
    assert host.calls["metaAndAssetCtxs", ""] == 1 and not host.calls["l2Book", "BTC"]
    before = host.calls.copy()
    host.on_send = None
    assert (await host.discovery.market_page(network=NETWORK, dex="xyz")).error == "RATE_LIMITED"
    assert host.calls == before
    assert host.budget.metrics()["counts"]["discovery", "meta", "cooldown"] == 1
    host.clock.advance(34)
    hip3, = await host.selections("xyz")

    def timeout(operation, _):
        if operation == "metaAndAssetCtxs":
            raise Timeout()

    host.on_send = timeout
    timed, = (await host.request(hip3)).results
    assert timed.context.error == "TIMEOUT" and timed.context.mark_price is None
    assert host.budget.metrics()["counts"]["summary", "metaAndAssetCtxs", "charged_weight"] == 40


async def test_book_uses_the_remaining_scoped_request_deadline(setup):
    host = setup()
    hip3, = await host.selections("xyz")

    def spend_most_of_deadline(operation, _):
        if operation == "metaAndAssetCtxs":
            host.clock.advance(5.5)

    host.on_send = spend_most_of_deadline
    result, = (await host.request(hip3, include_book=True)).results
    assert result.context.status == result.book.status == "CURRENT"
    assert host.transport_timeouts["metaAndAssetCtxs", "xyz"] == 5
    assert host.transport_timeouts["l2Book", "xyz:BTC"] == 0.5


async def test_late_context_cannot_retire_or_overwrite_replacement_generation(setup):
    host = setup()
    old, = await host.selections("xyz")
    entered, release = Event(), Event()

    def block_first_context(operation, selector):
        if (operation, selector) == ("metaAndAssetCtxs", "xyz") and host.calls[operation, selector] == 1:
            entered.set()
            assert release.wait(5)

    host.on_send = block_first_context
    pending = asyncio.create_task(host.request(old))
    try:
        assert await asyncio.to_thread(entered.wait, 3)
        # Retire the old scope on the evidence clock while its provider request
        # still has time to finish on the monotonic transport clock.
        host.clock.now += timedelta(seconds=61)
        host.provider.markets["xyz"]["universe"][0]["szDecimals"] = 3
        current, = await host.selections("xyz")
        assert current.generation_id != old.generation_id
        response, = (await host.request(current)).results
        assert response.context.status == "CURRENT"
    finally:
        release.set()
    with pytest.raises(DiscoveryFailure, match="^METADATA_CHANGED$"):
        await pending
    assert (old.generation_id, "xyz") not in host.owner._cache
    latest, = (await host.request(current)).results
    assert latest.context == response.context
    assert host.calls["metaAndAssetCtxs", "xyz"] == 2


async def test_evicted_generation_cannot_publish_cached_context_or_book(setup):
    host = setup()
    dexes = [f"builder{i:02d}" for i in range(MAX_SCOPED_GENERATIONS + 1)]
    host.provider.inventory.extend({"name": dex} for dex in dexes)
    host.provider.markets.update({dex: meta(row(f"{dex}:BTC")) for dex in dexes})
    old, = await host.selections(dexes[0])
    result, = (await host.request(old, include_book=True)).results
    assert result.context.status == result.book.status == "CURRENT"
    await host.selections(*dexes[1:])
    assert len(host.discovery._scoped_generations) == MAX_SCOPED_GENERATIONS
    before = host.calls.copy()
    with pytest.raises(DiscoveryFailure, match="^GENERATION_EXPIRED$"):
        await host.request(old, include_book=True)
    assert host.calls == before


def api(host, *, recovered=False):
    app = FastAPI()
    app.include_router(router)
    app.state.market_universe_discovery = host.discovery
    app.state.market_summary_observations = host.owner
    app.state.recovery_read_only = recovered
    app.state.runtime = SimpleNamespace(config=SimpleNamespace(
        market_data_mode=MarketDataMode.DEMO, execution_mode=ExecutionMode.PAPER, market="BTC"))
    return app


async def test_disconnected_scoped_request_releases_waiter_while_shared_send_continues(setup):
    host = setup()
    core, same_scope = await host.selections("", count=2)
    entered, release = Event(), Event()
    disconnected = asyncio.Event()

    def hold(*_):
        entered.set()
        assert release.wait(5)

    app = api(host)

    async def asgi(scope, receive, send):
        body_finished = False

        async def receive_with_disconnect():
            nonlocal body_finished
            if body_finished:
                await disconnected.wait()
                return {"type": "http.disconnect"}
            event = await receive()
            body_finished = not event.get("more_body", False)
            return event

        await app(scope, receive_with_disconnect, send)

    host.on_send = hold
    async with AsyncClient(transport=ASGITransport(app=asgi), base_url="http://test") as http:
        body = summaries.ScopedObservationRequest(network=NETWORK, selections=(core,)).model_dump(mode="json")
        leaving = asyncio.create_task(http.post(URL, json=body))
        survivor = None
        try:
            assert await asyncio.to_thread(entered.wait, 3)
            survivor = asyncio.create_task(host.request(same_scope))
            async with asyncio.timeout(2):
                while not any(waiter._readers == 2 for waiter in host.owner._waiters.values()):
                    await asyncio.sleep(0.01)
            disconnected.set()
            response = await asyncio.wait_for(leaving, 2)
            assert response.status_code == 499 and response.headers["Cache-Control"] == "no-store"
            assert len(host.owner._tasks) == 1 and not survivor.done()
        finally:
            release.set()
            if survivor is not None:
                result, = (await survivor).results
                assert result.context.status == "CURRENT"
        assert host.calls["metaAndAssetCtxs", ""] == 1 and not host.owner._tasks


async def test_scope_shutdown_drains_and_retires_inflight_book(setup):
    host = setup()
    hip3, = await host.selections("xyz")
    entered, release = Event(), Event()

    def hold(operation, selector):
        if operation == "l2Book":
            assert selector == "xyz:BTC"
            entered.set()
            assert release.wait(5)

    host.on_send = hold
    request = asyncio.create_task(host.request(hip3, include_book=True))
    try:
        assert await asyncio.to_thread(entered.wait, 3)
        shutdown = asyncio.create_task(host.owner.close())
        await asyncio.sleep(0)
        assert not shutdown.done()
    finally:
        release.set()
    await shutdown
    with pytest.raises(DiscoveryFailure, match="^CLOSED$"):
        await request
    assert not host.owner._cache and not host.owner._tasks and not host.owner._waiters
    assert host.calls["metaAndAssetCtxs", "xyz"] == host.calls["l2Book", "xyz:BTC"] == 1


async def test_recovery_and_head_cannot_send_provider_requests(setup):
    host = setup()
    core, = await host.selections("")
    host.discovery.enabled = False
    before = host.calls.copy()
    app = api(host, recovered=True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        body = summaries.ScopedObservationRequest(network=NETWORK, selections=(core,)).model_dump(mode="json")
        for method in ("HEAD", "GET", "PUT"):
            assert (await http.request(method, URL)).status_code == 405
        recovered = await http.post(URL, json=body)
        assert recovered.status_code == 503 and recovered.headers["Cache-Control"] == "no-store"
    with pytest.raises(DiscoveryFailure, match="^DISABLED$"):
        await host.request(core, include_book=True)
    assert host.calls == before
