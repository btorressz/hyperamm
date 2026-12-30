"""Capture Phase 21 preparation with fixed unsigned fixtures and rational expectations.

From backend: PYTHONPATH=.:tests python tests/phase2101_portfolio_compatibility.py
"""
import asyncio
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from pytest import MonkeyPatch

from app.amm.models import AmmModel
from app.api.portfolio_research import router
from app.portfolio_research.capital import (
    PartitionReservation, PartitionReservationRelease, release_capital, reserve_capital,
)
from app.portfolio_research.generalized import GeneralizedPortfolioDraft
from app.portfolio_research.generalized_preview import GeneralizedPortfolioPreview
from app.simulation.asset_presets import AssetPresetRequest, build_asset_preset
from phase207_scoped_compatibility import canonical, compatibility_fixture

URL = "/portfolio-research/generalized/preview"
START = "2026-01-01T00:00:00Z"


def unit(symbol=None, *, network="MAINNET"):
    if symbol is None:
        return {"network": network, "kind": "HYPOTHETICAL_QUOTE", "symbol": "HYPOTHETICAL_QUOTE",
                "provenance": "RESEARCH_ASSUMPTION"}
    return {"network": network, "kind": "EXCHANGE_ASSET", "symbol": symbol,
            "asset_namespace": "fixture.assumption", "asset_reference": symbol, "provenance": "DECLARED_UNVERIFIED"}


def leg_config(identity, selection, *, precision=3, curve=AmmModel.CONSTANT_PRODUCT, conversion=None):
    preset = build_asset_preset(AssetPresetRequest(
        family="OTHER", amm_model=curve, simulated_reference_price="100", minimum_order_notional="100",
        capital_quote="30000",
    ), sz_decimals=precision).model_dump(mode="json")
    return {"identity": identity, "selection": {key: selection[key] for key in ("generation_id", "metadata_fingerprint")},
            "assumptions": {"classification": preset["classification"], "controls": preset["controls"],
                            "quote_unit": unit(), "simulated_reference_price": "100", "scenario": preset["scenario"],
                            "economics": preset["economics"], "book_levels_per_side": 2,
                            "paper_quote_per_partition_unit": conversion}}


def partition(partition_id, dex, amount, financial_unit):
    return {"partition_id": partition_id, "capital_pool_id": f"pool-{partition_id}", "network": "MAINNET",
            "dex": dex, "unit": financial_unit, "collateral_requirement": "HYPOTHETICAL",
            "margin_mode": "ISOLATED", "initial_capital": amount}


async def prepared_draft(fixture):
    fixture.provider.markets[""]["universe"].append(fixture.provider.markets[""]["universe"][0] | {"name": "ETH"})
    fixture.provider.markets["xyz"]["universe"].append(
        fixture.provider.markets["xyz"]["universe"][0] | {"name": "xyz:BTC"}
    )
    usdc, eth = unit("USDC"), unit("ETH")
    result = {
        "portfolio_id": "architecture-fixture", "network": "MAINNET", "legs": [],
        "clock": {"start_at": START, "frame_count": 8, "interval_seconds": 2, "valuation_stride_frames": 2},
        "partitions": [partition("core", "", "100000", usdc), partition("hip", "xyz", "20", eth)],
        "allocations": [],
        "reporting": {"reporting_unit": usdc, "conversions": [
            {"source_unit": eth, "target_unit": usdc, "target_units_per_source_unit": "2500", "valuation_at": START},
        ]},
    }
    cases = (("", "BTC", "core", usdc, "40000", "1", AmmModel.CONSTANT_PRODUCT),
             ("", "ETH", "core", usdc, "30000", "1", AmmModel.CONCENTRATED),
             ("xyz", "BTC", "hip", eth, "14", "2500", AmmModel.CONCENTRATED))
    for dex, name, pool, capital_unit, size, rate, amm in cases:
        if dex:
            fixture.clock.advance(2)
        selection, record = await fixture.market(dex, name)
        identity = record.metadata.identity.model_dump(mode="json")
        result["legs"].append(leg_config(identity, selection, precision=record.metadata.sz_decimals,
                                         curve=amm, conversion=rate))
        result["allocations"].append({"partition_id": pool, "instrument": identity, "unit": capital_unit, "amount": size})
    return result


async def capture(fixture):
    fixture.app.include_router(router)
    request = await prepared_draft(fixture)

    async def preview(payload):
        response = await fixture.client.post(URL, json=payload)
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == "no-store"
        return GeneralizedPortfolioPreview.model_validate_json(response.content)

    original = await preview(request)
    identities = tuple(leg.identity.stable_key for leg in original.legs)
    assert identities == ("HYPERLIQUID:MAINNET:CORE_PERP::BTC", "HYPERLIQUID:MAINNET:CORE_PERP::ETH",
                          "HYPERLIQUID:MAINNET:HIP3_PERP:xyz:BTC")
    assert len({leg.source.generation.generation_id for leg in original.legs}) == 2
    assert original.legs[0].source.metadata.observed_at < original.legs[2].source.metadata.observed_at
    assert original.evaluated_at != original.config.clock.start_at
    assert original.valid_until == min(leg.valid_until for leg in original.legs)

    reordered = {**request, **{key: list(reversed(request[key])) for key in ("legs", "partitions", "allocations")}}
    assert (await preview(reordered)).bounded_json() == original.bounded_json()
    original.verify_config(GeneralizedPortfolioDraft.model_validate(reordered))
    core, hip = original.accounting
    for snapshot, initial, allocated, reserve in ((core, 100000, 70000, 30000), (hip, 20, 14, 6)):
        assert Fraction(snapshot.initial_capital) == initial
        assert Fraction(snapshot.allocated_capital) == allocated
        assert Fraction(snapshot.unallocated_reserve) == initial - allocated == reserve
    assert Fraction(original.initial_capital.exact_complete_total) == 100000 + 20 * 2500

    reservation = PartitionReservation(partition_id="core", reservation_id="quote-a", instrument=original.legs[0].identity,
                                       unit=core.partition.unit, amount="20000", kind="QUOTE")
    reserved = reserve_capital(core, reservation)
    assert Fraction(reserved.free_allocated_capital) == 70000 - 20000
    assert reserved.initial_capital == core.initial_capital
    assert Fraction(reserved.reserved_quote_capital) == 20000
    released = release_capital(reserved, PartitionReservationRelease(
        partition_id="core", reservation_id="quote-a", unit=core.partition.unit, amount="20000",
    ))
    assert released == core

    changed = deepcopy(request)
    changed["reporting"]["conversions"][0]["target_units_per_source_unit"] = "2000"
    devalued = await preview(changed)
    assert Fraction(devalued.initial_capital.exact_complete_total) == 100000 + 20 * 2000
    assert devalued.binding.valuation_fingerprint != original.binding.valuation_fingerprint
    changed["reporting"]["conversions"].clear()
    missing = await preview(changed)
    assert missing.initial_capital.exact_complete_total is None
    assert Fraction(missing.initial_capital.exact_valued_subtotal) == 100000
    assert missing.initial_capital.status == "PARTIAL"

    errors = {}
    for case in ("forged_accepted_result", "metadata_fingerprint", "excess_allocation", "missing_paper_valuation"):
        changed = deepcopy(request)
        if case == "forged_accepted_result":
            changed["accepted_result"] = {"authority": "VENUE"}
        elif case == "metadata_fingerprint":
            changed["legs"][0]["selection"]["metadata_fingerprint"] = "c" * 64
        elif case == "excess_allocation":
            changed["allocations"][0]["amount"] = "70001"
        else:
            changed["legs"][2]["assumptions"]["paper_quote_per_partition_unit"] = None
        response = await fixture.client.post(URL, json=changed)
        assert response.status_code == (409 if case == "metadata_fingerprint" else 422), response.text
        errors[case] = response.json()["detail"]["code"]

    fixture.clock.now = original.valid_until
    stale = await fixture.client.post(URL, json=request)
    assert stale.status_code == 409, stale.text
    assert GeneralizedPortfolioPreview.model_validate_json(original.bounded_json()) == original
    return {"version": "phase2101-capital-foundation-v1", "configuration_preview": original.model_dump(mode="json"),
            "reservation": reserved.model_dump(mode="json"), "released": released.model_dump(mode="json"),
            "devalued": devalued.initial_capital.model_dump(mode="json"),
            "missing_valuation": missing.initial_capital.model_dump(mode="json"),
            "rejections": {**errors, "expired": stale.json()["detail"]["code"]}}


async def run_capture():
    with (
        TemporaryDirectory(prefix=".phase2101-", dir=Path(__file__).resolve().parents[1]) as directory,
        MonkeyPatch.context() as patch,
    ):
        async with compatibility_fixture(patch, Path(directory)) as (fixture, _):
            return await capture(fixture)


if __name__ == "__main__":
    sys.stdout.buffer.write(canonical(asyncio.run(run_capture())) + b"\n")
