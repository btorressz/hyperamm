"""Independently check the authority and risk evidence retained by PAPER portfolios."""
from decimal import Decimal

import pytest

from app.portfolio_research.generalized_execution import leg_fingerprint
from app.portfolio_research.generalized_execution_models import PortfolioExecutionEvidence
from app.risk.authorization import recompute_authorization_fingerprint
from app.risk.firewall import RiskState
from test_phase210_generalized_preview import accepted, clock, portfolio, portfolio_draft, scoped  # noqa: F401
from test_phase212_coordination import coordinated


@pytest.mark.parametrize(("field", "expected"), [
    ("evidence_fingerprint", "local authorization evidence"),
    ("accounting_fingerprint", "authorization accounting"),
    ("agent_fingerprint", "supervisor authority evidence"),
    ("risk_fingerprint", "firewall decision"),
    ("risk_state", "firewall decision"),
    ("created_at", "local authorization evidence"),
])
async def test_authorization_consistency_requires_modeled_source(portfolio, field, expected):
    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    result = await coordinated(preview)
    damaged = result.model_dump(mode="json")
    detail = damaged["frames"][0]["legs"][0]
    original = result.frames[0].legs[0].quote_authorization
    replacement = {"risk_state": RiskState.WIDEN if original.risk_state != RiskState.WIDEN else RiskState.NORMAL,
                   "created_at": result.frames[1].timestamp}.get(field, "b" * 64)
    auth = original.model_copy(update={field: replacement})
    auth.authorization_fingerprint = recompute_authorization_fingerprint(auth)
    detail["quote_authorization"] = auth.model_dump(mode="json")
    detail["authorization_fingerprint"] = auth.authorization_fingerprint
    paired = {"agent_fingerprint": "agent_fingerprint", "risk_state": "local_risk_state"}.get(field)
    if paired is not None:
        detail[paired] = replacement
    with pytest.raises(ValueError, match=expected):
        PortfolioExecutionEvidence.model_validate(damaged).verify(preview)


async def test_agent_recommendations_are_bound_to_each_frame(portfolio):
    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    result = await coordinated(preview)
    damaged = result.model_dump(mode="json")
    opening = damaged["frames"][0]["legs"][0]["authorization_witness"]["agent_material"]
    regime_index = opening["recommendation_indices"][0]
    damaged["supervisor_recommendations"][regime_index]["reasons"] = ["changed research observation"]
    with pytest.raises(ValueError, match="supervisor authority evidence"):
        PortfolioExecutionEvidence.model_validate(damaged).verify(preview)


@pytest.mark.parametrize("field", ["capital", "projected_initial", "projected_headroom", "maintenance_headroom",
                                  "frame_projected_headroom"])
async def test_margin_reports_recomputed_research_risk(portfolio, field):
    draft = await portfolio_draft(portfolio)
    draft["partitions"][0]["margin_mode"] = "ISOLATED"
    draft["legs"][0]["assumptions"]["research_risk"] = {
        "mode": "HYPOTHETICAL", "margin_mode": "ISOLATED", "capital_paper_quote": "34000",
        "initial_margin_fraction": "0.20", "maintenance_margin_fraction": "0.10",
    }
    preview = await accepted(portfolio, draft)
    result = await coordinated(preview)
    leg = result.legs[0]
    damaged = result.model_dump(mode="json")
    risk = damaged["legs"][0]["research_risk"]
    if field == "frame_projected_headroom":
        snapshot = risk["frames"][0]
        key, kind = "projected_headroom", "frame"
    else:
        snapshot = risk["final_snapshot"]["margin"]
        key, kind = field, "final"
    snapshot[key] = str(Decimal(snapshot[key]) + 1)
    altered = PortfolioExecutionEvidence.model_validate(damaged)
    changed = altered.legs[0]
    damaged["legs"][0]["result_fingerprint"] = leg_fingerprint(leg.paper_binding, leg.simulation, changed.research_risk)
    with pytest.raises(ValueError, match=f"{kind} market risk snapshot"):
        PortfolioExecutionEvidence.model_validate(damaged).verify(preview)
