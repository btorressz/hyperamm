"""Portfolio evidence projects existing instruments, supervisors and advisory qualifications."""
from datetime import timedelta
from decimal import Decimal

import pytest

from app.portfolio_research.execution import GeneralizedPortfolioExecutionResult
from app.portfolio_research.generalized_stress_agents import _advisers, summarize_portfolio_agents
from test_phase203_scoped_observations import clock, scoped  # noqa: F401
from test_phase210_generalized_preview import accepted, portfolio, portfolio_draft  # noqa: F401
from test_phase212_execution import RUN, request_for


async def test_recommendation_witness_and_observational_scope(portfolio):
    draft = await portfolio_draft(portfolio, (("", "BTC"), ("abc", "BTC")))
    draft["legs"][0]["assumptions"]["trace_max_points"] = 3
    preview = await accepted(portfolio, draft)
    response = await portfolio.client.post(RUN, json=request_for(preview))
    assert response.is_success, response.text[:2000]
    result = GeneralizedPortfolioExecutionResult.model_validate_json(response.content)
    projection = summarize_portfolio_agents(result.preview, result.execution, result.execution)

    assert len({row.identity.stable_key for row in projection.baseline}) == 2
    assert projection.authority == "NONE" and projection.affects_quotes is False
    assert projection.baseline == projection.stressed
    assert projection.markets_with_more_portfolio_restrictions == ()
    for (market, advisers, frame) in zip(projection.baseline, projection.advisers, result.execution.frames[-1].legs,
                                         strict=True):
        assert advisers.identity == market.identity and frame.market_key == market.identity.stable_key
        assert advisers.market_eligibility.status == "READY" and advisers.market_eligibility.operation == "DISCOVERY"
        assert advisers.funding_basis.status == advisers.quote_economics.status == "INSUFFICIENT_DATA"
        assert advisers.funding_basis_availability == "UNAVAILABLE"
        assert advisers.quote_economics_availability == "UNSUPPORTED"
        assert all(not adviser.affects_quotes and not adviser.can_override_risk for adviser in (
            advisers.market_eligibility, advisers.funding_basis, advisers.quote_economics,
        ))
        assert {role.role for role in market.roles} == {
            "REGIME", "TOXIC_FLOW", "EXECUTION_QUALITY", "LIQUIDITY_QUALITY", "PERP_CROWDING",
        }
        assert all(sum(role.states.values()) == len(result.execution.frames) for role in market.roles)
        assert market.latest_authority_fingerprint == frame.agent_fingerprint
        assert market.latest_recommendation_indices == frame.authorization_witness.agent_material.recommendation_indices
        assert market.shadow.role == "PREDICTIVE_ADVERSE_SELECTION"
        assert market.shadow.status == "UNAVAILABLE" and market.shadow.affects_quotes is False
        assert market.shadow.model_sha256 is None and market.shadow.bid_adverse_probability is None
    assert sorted(market.shadow.retained_points for market in projection.baseline) == [0, 3]

    captured = result.preview.legs[0]
    stale_at = captured.source.metadata.observed_at + timedelta(seconds=captured.source.max_age_seconds + 1)
    past_expiry = _advisers(captured, stale_at)
    assert past_expiry.market_eligibility.status == "STALE"
    assert past_expiry.funding_basis.status == past_expiry.quote_economics.status == "STALE"

    substituted = result.execution.model_copy(update={"legs": tuple(reversed(result.execution.legs))})
    with pytest.raises(ValueError, match="cohort"):
        summarize_portfolio_agents(result.preview, result.execution, substituted)

    frames = result.execution.frames
    earlier = frames[0]
    rows = earlier.legs
    forged = rows[0].model_copy(update={"market_key": rows[1].market_key})
    substituted = result.execution.model_copy(update={"frames": (earlier.model_copy(update={
        "legs": (forged, rows[1]),
    }), *frames[1:])})
    with pytest.raises(ValueError, match="instrument"):
        summarize_portfolio_agents(result.preview, result.execution, substituted)

    legs = list(result.execution.legs)
    index = next(i for i, leg in enumerate(legs) if leg.simulation.trace)
    leg = legs[index]
    trace = leg.simulation.trace
    for mutation in (
        {"predictive_state": "PREDICTED", "bid_adverse_probability": Decimal("0.8")},
        {"timestamp": trace[-1].timestamp + timedelta(microseconds=1)},
    ):
        altered = leg.simulation.model_copy(update={"trace": [*trace[:-1], trace[-1].model_copy(update=mutation)]})
        legs[index] = leg.model_copy(update={"simulation": altered})
        substituted = result.execution.model_copy(update={"legs": tuple(legs)})
        with pytest.raises(ValueError, match="SHADOW evidence"):
            summarize_portfolio_agents(result.preview, result.execution, substituted)
