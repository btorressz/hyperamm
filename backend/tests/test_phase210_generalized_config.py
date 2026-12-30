"""Generalized clock and workload boundaries before evidence acquisition."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.portfolio_research.generalized import GeneralizedPortfolioDraft, PortfolioScenarioClock
from phase2101_portfolio_compatibility import START, leg_config, partition, run_capture, unit


def draft(count=1):
    quote = unit()
    result = {"network": "MAINNET", "portfolio_id": "clock-fixture",
              "clock": {"start_at": START, "frame_count": 8, "interval_seconds": 2, "valuation_stride_frames": 3},
              "legs": [], "partitions": [partition("core", "", "500000", quote)], "allocations": []}
    for index in range(count):
        market = {"venue": "HYPERLIQUID", "instrument_type": "CORE_PERP", "network": "MAINNET", "dex": "",
                  "instrument_name": f"M{index}"}
        result["legs"].append(leg_config(market, {"generation_id": "a" * 32, "metadata_fingerprint": "b" * 64}))
        result["allocations"].append({"partition_id": "core", "instrument": market, "unit": quote, "amount": "30000"})
    return result


def test_funding_and_valuation_grid_reuses_utc_epoch_boundaries():
    start = datetime(2026, 1, 1, 0, 0, 2, tzinfo=timezone.utc)
    clock = PortfolioScenarioClock(start_at=start, frame_count=8, interval_seconds=2, valuation_stride_frames=3)
    times = tuple(start + timedelta(seconds=2 * index) for index in range(8))
    assert clock.frame_times() == times
    assert clock.valuation_times() == (times[0], times[3], times[6], times[7])
    assert clock.funding_times(4) == (times[1], times[3], times[5], times[7])
    assert clock.funding_times(6) == (times[2], times[5])
    assert clock.funding_times(None) == ()


@pytest.mark.parametrize("changes", [
    {"frame_count": 1}, {"frame_count": 121}, {"interval_seconds": 0}, {"interval_seconds": 61},
    {"interval_seconds": "2"}, {"alignment": "HISTORICAL_SYNCHRONIZATION"},
    {"start_at": "2026-01-01T00:00:00"}, {"start_at": "2026-01-01T00:00:00.100000Z"},
    {"valuation_stride_frames": 8},
])
def test_invalid_clocks(changes):
    body = draft()
    body["clock"].update(changes)
    with pytest.raises(ValidationError):
        GeneralizedPortfolioDraft.model_validate(body)


@pytest.mark.parametrize("interval, rate, scenario, allowed", [
    (4, "0.0001", "POSITIVE_FUNDING_STRESS", True),
    (4, "-0.0001", "NEGATIVE_FUNDING_STRESS", True),
    (4, "-0.0001", "POSITIVE_FUNDING_STRESS", False),
    (3, "0.0001", "QUIET", False),
    (16, "0.0001", "QUIET", False),
    (None, "0.0001", "QUIET", False),
    (4, "0.1", "QUIET", False),
])
def test_per_leg_funding_assumptions(interval, rate, scenario, allowed):
    body = draft(2)
    leg = body["legs"][0]["assumptions"]
    leg["economics"]["funding_interval_seconds"] = interval
    leg.update(funding_rate=rate, scenario=scenario)
    if allowed:
        config = GeneralizedPortfolioDraft.model_validate(body)
        assert config.clock.funding_times(config.legs[0].assumptions.economics.funding_interval_seconds)
        assert not config.clock.funding_times(config.legs[1].assumptions.economics.funding_interval_seconds)
    else:
        with pytest.raises(ValidationError):
            GeneralizedPortfolioDraft.model_validate(body)


def test_leg_identity_and_workload_caps():
    maximum = draft(8)
    maximum["clock"]["frame_count"] = 120
    assert len(GeneralizedPortfolioDraft.model_validate(maximum).legs) == 8
    with pytest.raises(ValidationError):
        GeneralizedPortfolioDraft.model_validate(draft(9))
    excessive = deepcopy(maximum)
    for leg in excessive["legs"]:
        leg["assumptions"]["trace_max_points"] = 61
    with pytest.raises(ValidationError, match="retained observation"):
        GeneralizedPortfolioDraft.model_validate(excessive)

    for leg in maximum["legs"]:
        controls = leg["assumptions"]["controls"]
        controls.update(levels_per_side=20, base_order_size="1", total_liquidity="40")
    with pytest.raises(ValidationError, match="quote level budget"):
        GeneralizedPortfolioDraft.model_validate(maximum)

    duplicate = draft(2)
    duplicate["legs"][1] = duplicate["legs"][0]
    with pytest.raises(ValidationError, match="exactly one allocation"):
        GeneralizedPortfolioDraft.model_validate(duplicate)
    invalid = draft()
    invalid["legs"][0]["identity"]["instrument_name"] = "xyz:BTC"
    with pytest.raises(ValidationError, match="unqualified instrument name"):
        GeneralizedPortfolioDraft.model_validate(invalid)


def test_canonical_fingerprint_binds_material_changes():
    body = draft(2)
    before = GeneralizedPortfolioDraft.model_validate(body).fingerprint()
    identical = deepcopy(body)
    identical["legs"].reverse()
    identical["allocations"].reverse()
    identical["legs"][0]["assumptions"]["simulated_reference_price"] = "100.0"
    identical["legs"][1]["assumptions"]["controls"]["virtual_quote_reserve"] = "90000.0"
    assert GeneralizedPortfolioDraft.model_validate(identical).fingerprint() == before
    for changes in (
        lambda x: x["clock"].update(interval_seconds=4),
        lambda x: x["legs"][0]["assumptions"]["controls"].update(amm_model="CONCENTRATED"),
        lambda x: x["legs"][0]["selection"].update(generation_id="c" * 32),
        lambda x: x["allocations"][0].update(amount="31000"),
        lambda x: x.update(risk_limits={"max_allocation_fraction": "0.5"}),
    ):
        after = deepcopy(body)
        changes(after)
        assert GeneralizedPortfolioDraft.model_validate(after).fingerprint() != before


async def test_architecture_capture_reconciles_against_fraction_oracles():
    data = await run_capture()
    assert data["version"] == "phase2101-capital-foundation-v1"
    assert data["rejections"] == {"forged_accepted_result": "CONFIGURATION_INVALID",
                                  "metadata_fingerprint": "METADATA_FINGERPRINT_MISMATCH",
                                  "excess_allocation": "CONFIGURATION_INVALID",
                                  "missing_paper_valuation": "CONFIGURATION_INVALID",
                                  "expired": "SCOPED_GENERATION_STALE"}
