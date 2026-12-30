"""Retained Explorer queries preserve discovery evidence, coverage and resource bounds."""
import pytest

from app.market_data.market_universe_discovery import DiscoveryFailure
from app.market_data.market_universe_scopes import (
    MAX_CURSOR_LENGTH, MarketPageQuery, QueryCursor, decode_cursor, encode_cursor,
)
from test_phase181_market_discovery import clock, meta, row, service  # noqa: F401
from test_phase181_market_universe_api import URL, route  # noqa: F401


def coins(page):
    return [record.metadata.source_coin for record in page.records]


async def test_search_case_folding_preserves_exact_identities_and_filters(service):
    discovery, provider = service
    provider.markets["xyz"] = meta(
        row("xyz:BTC", 2), row("xyz:btc", 2, isPaused=True), row("xyz:OLD", isDelisted=True),
        row("xyz:HALT", isHalted=True), row("xyz:X", isInverse=True),
    )
    first = await discovery.market_page(network=discovery.network, dex="xyz", page_size=1)

    async def select(**fields):
        return await discovery.market_page(network=discovery.network, dex="xyz", page_size=2,
                                           expected_generation_id=first.generation.generation_id,
                                           query=MarketPageQuery(**fields))

    matching = await select(search=" XYZ:BtC ", metadata_status="CURRENT")
    assert coins(matching) == ["xyz:BTC", "xyz:btc"]
    assert matching.match_count == 2 and matching.total_count == matching.qualified_count == matching.retained_count == 5
    identity = matching.records[1].metadata.identity
    assert coins(await select(exact_identity=identity.stable_key)) == ["xyz:btc"]
    lookup = await discovery.market_metadata(network=identity.network, dex=identity.dex,
                                             instrument_name=identity.instrument_name,
                                             expected_generation_id=first.generation.generation_id)
    assert lookup.record == matching.records[1]
    assert (await select(exact_identity=identity.stable_key.replace(":xyz:", ":abc:"))).match_count == 0
    assert coins(await select(listing="DELISTED")) == ["xyz:OLD"]
    assert (await select(listing="LISTED")).match_count == 4
    assert coins(await select(trading_state="RESTRICTED")) == ["xyz:HALT", "xyz:btc"]
    assert coins(await select(trading_state="UNKNOWN")) == ["xyz:BTC", "xyz:X"]
    assert coins(await select(research_payoff="UNSUPPORTED")) == ["xyz:X"]
    assert (await select(metadata_status="UNAVAILABLE")).match_count == 0
    empty = await select(search="unknown")
    assert empty.match_count == 0 and empty.page_complete and empty.total_count == 5
    assert provider.calls == [("perpDexs", ""), ("meta", "xyz")]


async def test_inventory_search_preserves_partial_coverage_and_conflict_positions(service):
    discovery, provider = service
    provider.inventory = [None, {"name": "xyz"}, {"name": "XYZ"}, {"name": "xyz"}, {"name": "?"}]
    first = await discovery.namespace_inventory(network=discovery.network, search="  XYZ ", page_size=1)
    assert first.status == "PARTIAL" and first.total_count is None
    assert first.retained_count == 3 and first.match_count == 2
    assert [(item.dex, item.provider_index, item.status) for item in first.records] == [
        ("XYZ", 2, "AWAITING_QUALIFICATION"),
    ]
    second = await discovery.namespace_inventory(network=discovery.network, search="xyz", page_size=1,
                                                 cursor=first.next_cursor)
    assert [(item.dex, item.provider_index, item.status) for item in second.records] == [("xyz", 1, "CONFLICT")]
    mismatch = await discovery.namespace_inventory(network=discovery.network, search="core", page_size=1,
                                                   cursor=first.next_cursor)
    assert mismatch.error == "INVALID_CURSOR"
    core = await discovery.namespace_inventory(network=discovery.network, search="Core")
    assert [item.dex for item in core.records] == [""]
    assert provider.calls == [("perpDexs", "")]


async def test_sorted_cursor_binds_filters_generation_and_deterministic_ties(service, clock):
    discovery, provider = service
    provider.markets[""] = meta(row("Z", 5), row("A", 5), row("N", 2), row("B", 5))
    plain = await discovery.market_page(network=discovery.network, page_size=1)
    assert decode_cursor(plain.next_cursor, discovery._cursor_secret).version == 1
    query = MarketPageQuery(listing="LISTED", sort="SIZE_DECIMALS", direction="DESC")
    first = await discovery.market_page(network=discovery.network, page_size=1, query=query)
    token = first.next_cursor
    assert decode_cursor(token, discovery._cursor_secret).version == 2
    assert coins(first) == ["A"]
    request = {"network": discovery.network, "page_size": 1, "cursor": token}
    assert coins(await discovery.market_page(**request, query=query)) == ["B"]
    for fields in ({}, {"listing": "LISTED", "sort": "SIZE_DECIMALS"},
                   {"listing": "DELISTED", "sort": "SIZE_DECIMALS", "direction": "DESC"}):
        assert (await discovery.market_page(**request, query=MarketPageQuery(**fields))).error == "INVALID_CURSOR"
    for changed in ({"page_size": 2}, {"expected_generation_id": "a" * 32},
                    {"cursor": ("b" if token[0] == "a" else "a") + token[1:]}):
        assert (await discovery.market_page(**(request | changed), query=query)).error == "INVALID_CURSOR"
    other = "TESTNET" if discovery.network == "MAINNET" else "MAINNET"
    assert (await discovery.market_page(**(request | {"network": other}), query=query)).error == "NETWORK_MISMATCH"
    assert [coin for page in (first, await discovery.market_page(**request, query=query)) for coin in coins(page)] == [
        "A", "B",
    ]
    index_sort = MarketPageQuery(sort="ASSET_INDEX", direction="ASC")
    assert coins(await discovery.market_page(network=discovery.network, query=index_sort)) == ["Z", "A", "N", "B"]
    assert (await discovery.market_page(**(request | {"cursor": plain.next_cursor}), query=query)).error == "INVALID_CURSOR"
    assert coins(await discovery.market_page(**(request | {"cursor": plain.next_cursor}))) == ["B"]
    clock.advance(11)
    assert (await discovery.market_page(**request, query=query)).error == "GENERATION_EXPIRED"
    assert provider.calls == [("perpDexs", ""), ("meta", "")]


async def test_lifecycle_and_unavailable_metadata_stay_source_grounded(service, clock):
    discovery, provider = service
    provider.inventory.append({"name": "?"})
    provider.markets[""] = meta(row("BTC", 5), row("OLD"), row("GONE"))
    changed = MarketPageQuery(lifecycle="CHANGED")
    initial = await discovery.market_page(network=discovery.network, query=changed)
    assert initial.status == "PARTIAL" and initial.match_count == 0 and initial.total_count == 3
    clock.advance(11)
    provider.markets[""] = meta(row("BTC", 4, isPaused=True), row("OLD", isDelisted=True), row("NEW"))
    update = await discovery.market_page(network=discovery.network, query=changed)
    assert coins(update) == ["BTC", "NEW", "OLD"]
    assert update.match_count == 3 and update.generation.namespace_metadata_complete
    delisted = await discovery.market_page(network=discovery.network,
                                          query=MarketPageQuery(lifecycle="DELISTED"))
    assert coins(delisted) == ["OLD"]
    provider.markets["abc"] = DiscoveryFailure("TIMEOUT")
    failed = await discovery.market_page(network=discovery.network, dex="abc",
                                        query=MarketPageQuery(metadata_status="UNAVAILABLE"))
    assert failed.status == "UNAVAILABLE" and not failed.page_complete
    assert failed.total_count is failed.retained_count is failed.match_count is None


async def test_broader_search_uses_only_active_scopes_and_restarts_when_coverage_changes(service, clock):
    discovery, provider = service
    options = {"network": discovery.network, "page_size": 1}
    query = MarketPageQuery(coverage="RETAINED", search="btc")
    empty = await discovery.market_page(**options, query=query)
    assert empty.status == "PARTIAL" and empty.match_count == 0 and not empty.searched_scopes
    assert not provider.calls

    # The punctuation boundary verifies ordering by the full canonical key.
    provider.inventory.extend(({"name": "a"}, {"name": "a-"}))
    provider.markets.update({dex: meta(row(f"{dex}:BTC")) for dex in ("a", "a-")})
    for dex in ("a", "a-"):
        await discovery.market_page(**options, dex=dex)
    first = await discovery.market_page(**options, query=query)
    assert first.total_count is None and first.page_complete
    assert first.qualified_count == first.retained_count == first.match_count == 2
    assert first.generation.scope == "RETAINED_MARKETS" and not first.generation.records_complete
    assert {item.dex for item in first.searched_scopes} == {"a", "a-"}
    second = await discovery.market_page(**options, query=query, cursor=first.next_cursor)
    assert coins(first) + coins(second) == ["a-:BTC", "a:BTC"]
    assert first.generation == second.generation
    scope = next(item for item in first.searched_scopes if item.dex == "a-")
    lookup = await discovery.market_metadata(network=discovery.network, dex="a-", instrument_name="BTC",
                                             expected_generation_id=scope.generation_id)
    assert lookup.record == first.records[0]
    assert provider.calls == [("perpDexs", ""), ("meta", "a"), ("meta", "a-")]

    await discovery.market_page(**options, dex="xyz")
    invalid = await discovery.market_page(**options, query=query, cursor=first.next_cursor)
    assert invalid.error == "GENERATION_EXPIRED"
    expanded = await discovery.market_page(**options, query=query)
    assert expanded.match_count == 3 and len(expanded.searched_scopes) == 3
    clock.advance(11)
    expired = await discovery.market_page(**options, query=query, expected_generation_id=expanded.generation.generation_id)
    assert expired.error == "GENERATION_EXPIRED"
    assert provider.calls == [("perpDexs", ""), ("meta", "a"), ("meta", "a-"), ("meta", "xyz")]


def test_worst_case_query_cursor_fits_existing_limit():
    secret = bytes(32)
    cursor = QueryCursor(network="MAINNET", scope="NAMESPACE_METADATA", dex="d" * 32,
                         generation="a" * 32, inventory="b" * 32, page_size=100, offset=12287, query="c" * 64)
    encoded = encode_cursor(cursor, secret)
    assert len(encoded) <= MAX_CURSOR_LENGTH and decode_cursor(encoded, secret) == cursor


@pytest.mark.parametrize(("path", "params"), [
    ("namespaces", {"search": "a" * 129}), ("namespaces", {"search": "bad\nline"}),
    ("markets", {"search": "a" * 129}), ("markets", {"exact_identity": "xyz:BTC"}),
    ("markets", {"listing": "ACTIVE"}), ("markets", {"trading_state": "ACTIVE"}),
    ("markets", {"lifecycle": "UNLISTED"}), ("markets", {"sort": "MARK_PRICE"}),
    ("markets", {"coverage": "RETAINED", "dex": "xyz"}),
])
async def test_invalid_search_contracts_are_rejected_before_acquisition(route, path, params):
    client, provider = route
    assert (await client.get(f"{URL}/{path}", params=params)).status_code == 422
    assert not provider.calls


async def test_wire_filters_and_retained_coverage(route):
    client, provider = route
    namespace = (await client.get(f"{URL}/namespaces", params={"search": " XYZ "})).json()
    assert namespace["retained_count"] == 3 and namespace["match_count"] == 1
    assert [record["dex"] for record in namespace["records"]] == ["xyz"]
    selected = await client.get(f"{URL}/markets", params={"dex": "xyz", "search": "xyz:btc"})
    assert selected.is_success and selected.headers["Cache-Control"] == "no-store"
    body = selected.json()
    assert body["match_count"] == 1 and body["qualified_count"] == 2
    assert body["records"][0]["metadata"]["source_coin"] == "xyz:BTC"
    retained = (await client.get(f"{URL}/markets", params={"coverage": "RETAINED", "search": "BTC"})).json()
    assert retained["searched_scopes"] == [body["generation"]]
    assert retained["match_count"] == 1 and retained["total_count"] is None
    assert provider.calls == [("perpDexs", ""), ("meta", "xyz")]
