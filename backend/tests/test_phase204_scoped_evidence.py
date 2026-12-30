"""Selected PAPER evidence uses bounded, retained public discovery."""
import asyncio

import pytest
from pydantic import ValidationError

from app.market_data.market_risk_metadata import MAINNET_USDC_ID
from app.market_data.market_universe_discovery import (
    MAX_CATALOG_RECORDS, MAX_NAMESPACES, MAX_SCOPED_GENERATIONS, DiscoveryFailure,
)
from app.market_data.scoped_paper_evidence import ScopedPaperEvidence, ScopedPaperSelection
from app.risk.market_risk_engine import source_policy_rejection, supported_tier_denomination
from test_phase181_market_discovery import clock, meta, row, service  # noqa: F401


async def selected(discovery, dex="", name="BTC"):
    lookup = await discovery.market_metadata(network=discovery.network, dex=dex, instrument_name=name)
    assert lookup.record is not None, lookup
    assert lookup.read_only and lookup.authority == "NONE"
    assert not lookup.paper_research_eligible and not lookup.execution_eligible
    return lookup.record.metadata.identity, ScopedPaperSelection(
        generation_id=lookup.generation.generation_id, metadata_fingerprint=lookup.record.metadata_fingerprint,
    )


@pytest.mark.parametrize("capacity", ["namespaces", "records"])
async def test_selected_core_and_hip3_outside_authoritative_catalog(service, capacity):
    discovery, provider = service
    if capacity == "namespaces":
        provider.inventory.extend({"name": f"additional{i}"} for i in range(MAX_NAMESPACES))
    else:
        provider.markets[""] = meta(row("BTC"), *(row(f"M{i}") for i in range(MAX_CATALOG_RECORDS - 1)))

    catalog = await discovery.catalog()
    assert (catalog.inventory.error if capacity == "namespaces" else catalog.error) == "CATALOG_CAPACITY"
    assert discovery.retained_catalog() is None
    for dex in ("", "xyz"):
        identity, selection = await selected(discovery, dex)
        sent = provider.calls[:]
        evidence, guard = await discovery.scoped_paper_evidence(identity, selection)
        assert guard() and evidence.metadata.source_coin == identity.exchange_coin
        assert evidence.metadata.universe_index == (0 if capacity == "records" or dex else 2)
        assert evidence.generation.generation_id == selection.generation_id
        assert evidence.metadata_fingerprint == selection.metadata_fingerprint
        assert evidence.generation.source_fingerprint and evidence.generation.inventory_fingerprint
        assert evidence.inventory.dex == dex and evidence.inventory.provider_index == (1 if dex else 0)
        assert "catalog_fingerprint" not in evidence.model_dump()
        assert evidence.valid_until == evidence.generation.expires_at
        assert provider.calls == sent


async def test_partial_inventory_and_core_without_inventory(service, clock):
    discovery, provider = service
    provider.inventory.append({"name": "$"})
    identity, selection = await selected(discovery, "xyz")
    evidence, guard = await discovery.scoped_paper_evidence(identity, selection)
    assert not evidence.generation.inventory_complete and evidence.inventory.dex == "xyz"
    assert guard()
    clock.advance(11)
    provider.inventory = DiscoveryFailure("TIMEOUT")
    identity, selection = await selected(discovery)
    evidence, guard = await discovery.scoped_paper_evidence(identity, selection)
    assert evidence.inventory is None and evidence.generation.inventory_fingerprint is None and guard()


async def test_expected_binding_errors_do_not_fetch_or_substitute(service, clock):
    discovery, provider = service
    identity, selection = await selected(discovery, "xyz")
    evidence, guard = await discovery.scoped_paper_evidence(identity, selection)
    sent = provider.calls[:]
    for wrong_identity, wrong_selection, reason in (
        (identity.model_copy(update={"network": "TESTNET"}), selection, "NETWORK_MISMATCH"),
        (identity.model_copy(update={"instrument_name": "NONE"}), selection, "IDENTITY_MISMATCH"),
        (identity.model_copy(update={"dex": "abc"}), selection, "GENERATION_EXPIRED"),
        (identity, selection.model_copy(update={"generation_id": "1" * 32}), "GENERATION_EXPIRED"),
        (identity, selection.model_copy(update={"metadata_fingerprint": "1" * 64}), "METADATA_CHANGED"),
    ):
        with pytest.raises(DiscoveryFailure, match=f"^{reason}$"):
            await discovery.scoped_paper_evidence(wrong_identity, wrong_selection)
    assert provider.calls == sent and guard()
    wire = evidence.model_dump_json()
    clock.advance(10)
    assert not guard()
    with pytest.raises(DiscoveryFailure, match="^GENERATION_EXPIRED$"):
        await discovery.scoped_paper_evidence(identity, selection)
    restored = ScopedPaperEvidence.model_validate_json(wire)
    assert restored.fingerprint() == evidence.fingerprint() and restored.metadata.identity == identity
    with pytest.raises(ValidationError):
        ScopedPaperEvidence.model_validate(evidence.model_copy(update={"max_age_seconds": 1}))


@pytest.mark.parametrize(("change", "reason"), [
    ({"isDelisted": True}, "MARKET_DELISTED"),
    ({"isHalted": True, "isPaused": True}, "MARKET_HALTED"),
    ({"isPaused": True}, "MARKET_PAUSED"),
    ({"payoffType": "inverse"}, "UNSUPPORTED_INSTRUMENT_PAYOFF"),
    ({"isQuanto": True}, "UNSUPPORTED_INSTRUMENT_PAYOFF"),
    ({"contractMultiplier": 10}, "UNSUPPORTED_INSTRUMENT_PAYOFF"),
])
async def test_selectable_browsing_record_can_be_ineligible_for_paper(service, change, reason):
    discovery, provider = service
    provider.markets["xyz"]["universe"][0].update(change)
    identity, selection = await selected(discovery, "xyz")
    with pytest.raises(DiscoveryFailure, match=f"^{reason}$"):
        await discovery.scoped_paper_evidence(identity, selection)


async def test_eviction_and_newer_metadata_retire_worker_guard(service, clock):
    discovery, provider = service
    dexes = [f"demo{i}" for i in range(MAX_SCOPED_GENERATIONS)]
    provider.inventory.extend({"name": dex} for dex in dexes)
    provider.markets.update({dex: meta(row(f"{dex}:BTC")) for dex in dexes})
    identity, selection = await selected(discovery)
    _, guard = await discovery.scoped_paper_evidence(identity, selection)
    for dex in dexes:
        await selected(discovery, dex)
    assert not guard()

    identity, selection = await selected(discovery, "xyz")
    _, guard = await discovery.scoped_paper_evidence(identity, selection)
    clock.advance(1)
    provider.markets["xyz"]["universe"][0]["isDelisted"] = True
    await discovery.catalog()
    assert not guard()
    with pytest.raises(DiscoveryFailure, match="^METADATA_CHANGED$"):
        await discovery.scoped_paper_evidence(identity, selection)


async def test_scoped_spot_resolution_is_explicit_coalesced_and_bound(service, monkeypatch):
    discovery, provider = service
    provider.markets[""]["collateralToken"] = 0
    provider.markets[""]["universe"][2].update(marginMode="normal", marginTableId=10, maxLeverage=10)
    provider.markets["xyz"]["collateralToken"] = 90
    spot_calls = []

    def client(method, dex, deadline):
        if method == "spotMeta":
            spot_calls.append((method, dex))
            return {"tokens": [{"name": "USDC", "index": 0, "tokenId": MAINNET_USDC_ID, "isCanonical": True}]}
        return provider(method, dex, deadline)

    monkeypatch.setattr(discovery, "_client", client)
    identity, selection = await selected(discovery)
    unresolved, _ = await discovery.scoped_paper_evidence(identity, selection)
    assert not spot_calls and unresolved.financial.collateral is None
    assert source_policy_rejection(unresolved.financial, "UNAVAILABLE") == "RISK_SOURCE_UNAVAILABLE"
    results = await asyncio.gather(*(
        discovery.scoped_paper_evidence(identity, selection, resolve_collateral=True) for _ in range(4)
    ))
    resolved = results[0][0]
    assert resolved.financial.collateral.is_canonical_usdc
    assert resolved.financial.documented_units.price_denomination == "USDT"
    assert resolved.financial.settlement_unit is None
    assert source_policy_rejection(resolved.financial, "SOURCE_OBSERVED") is None
    assert supported_tier_denomination(resolved.financial)
    assert all(item.fingerprint() == resolved.fingerprint() and current() for item, current in results)
    assert resolved.fingerprint() != unresolved.fingerprint()

    hip_identity, hip_selection = await selected(discovery, "xyz")
    missing, _ = await discovery.scoped_paper_evidence(hip_identity, hip_selection, resolve_collateral=True)
    assert missing.financial.collateral is None and missing.financial.collateral_status == "UNSUPPORTED"
    assert missing.financial.collateral_token_index == 90 and missing.financial.issues == ("TOKEN_UNRESOLVED",)
    assert spot_calls == [("spotMeta", "")]


async def test_retirement_while_spot_evidence_is_acquired_rejects_the_selection(service, monkeypatch, clock):
    discovery, provider = service
    provider.markets["xyz"]["collateralToken"] = 0
    identity, selection = await selected(discovery, "xyz")
    previous = discovery.scoped_namespace_evidence("MAINNET", "xyz", selection.generation_id)
    in_progress, allow_finish = asyncio.Event(), asyncio.Event()

    async def acquire(_deadline, _waiters):
        in_progress.set()
        await allow_finish.wait()
        return "TIMEOUT"

    monkeypatch.setattr(discovery, "_capture_scoped_spot", acquire)
    pending = asyncio.create_task(discovery.scoped_paper_evidence(identity, selection, resolve_collateral=True))
    try:
        await asyncio.wait_for(in_progress.wait(), 2)
        discovery.retire_scoped_namespace(previous, clock.now)
    finally:
        allow_finish.set()
    with pytest.raises(DiscoveryFailure, match="^GENERATION_EXPIRED$"):
        await pending
