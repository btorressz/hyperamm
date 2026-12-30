"""Independent stress arithmetic and actual coordinated API/receipt evidence."""
import logging
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest

from app.api.portfolio_research import router
from app.portfolio_research.generalized import GeneralizedPortfolioDraft
from app.portfolio_research.generalized_stress_scenarios import GeneralizedPortfolioStressScenario, select_concentration
from app.recovery.journal import ResearchJournal
from phase207_scoped_compatibility import canonical, compatibility_fixture
from phase212_portfolio_compatibility import PREFIX
from phase216_portfolio_acceptance import audit_execution
from phase216_portfolio_capture import (
    CORE_BTC, acceptance_preview, audit_agents, audit_closing_valuation, audit_comparison, audit_downtime, observed_stress,
    run_capture, scenario_for, stress_payload,
)

logger = logging.getLogger(__name__)


def assert_concentration_tie_uses_canonical_identity(preview, result):
    config = GeneralizedPortfolioDraft.model_validate(preview["config"])
    scenario = GeneralizedPortfolioStressScenario.model_validate(result["scenario"])
    timestamp = result["baseline"]["execution"]["frames"][scenario.onset_frame - 1]["timestamp"]
    # The fixture's matched mapping and valuation make both modeled notionals 1,000 reporting USDC.
    quantity = SimpleNamespace(ending=SimpleNamespace(position_base=Decimal(10), mark_quote=Decimal(100)))
    tie = SimpleNamespace(timestamp=datetime.fromisoformat(timestamp), legs=(quantity, quantity))
    selected = select_concentration(config, scenario, SimpleNamespace(frames=(None,) * (scenario.onset_frame - 1) + (tie,)))
    assert selected.market_key == CORE_BTC and selected.signed_reporting_notional == 1000


@pytest.mark.parametrize("kind", (
    "CORRELATED_SELLOFF", "LEADER_TRANSMISSION", "PRICE_GAP", "FUNDING_STRESS", "ORACLE_DEGRADATION",
    "LIQUIDITY_SHOCK", "DEX_DOWNTIME", "REFERENCE_SESSION_MISMATCH", "COLLATERAL_DEVALUATION",
    "CONCENTRATION_STRESS",
))
async def test_stress_runs_both_arms_with_exact_comparison_and_offline_receipt(monkeypatch, kind):
    with TemporaryDirectory(prefix=".phase216-stress-", dir=Path.cwd()) as directory:
        async with compatibility_fixture(monkeypatch, Path(directory)) as (fixture, _):
            fixture.app.include_router(router)
            preview = await acceptance_preview(fixture, compact=True)
            job_id, result, transformed = await observed_stress(fixture, monkeypatch, preview, scenario_for(kind, 12))
            audit_agents(result)
            metrics = audit_comparison(result)
            for name in ("baseline", "stressed"):
                arm = result[name]
                audit_execution(preview, arm["execution"], finance=arm["finance"])
                audit_closing_valuation(preview, arm, result["scenario"] if name == "stressed" else None)
            if kind == "DEX_DOWNTIME":
                audit_downtime(result)
            if kind == "COLLATERAL_DEVALUATION":
                baseline, stressed = (result[arm]["execution"] for arm in ("baseline", "stressed"))
                assert all(baseline[key] == stressed[key] for key in ("frames", "partitions", "equity", "exposure"))
                for left, right in zip(baseline["legs"], stressed["legs"], strict=True):
                    assert left["research_risk"] == right["research_risk"]
                    assert all(left["simulation"][key] == right["simulation"][key]
                               for key in ("orders", "fills", "accounting_ledger", "pending_cancellation_deadlines"))
                assert any(row["valuation_effect"] and row["valuation_effect"].startswith("-")
                           for row in result["stressed"]["finance"]["collateral_valuation_history"])
            if kind in {"ORACLE_DEGRADATION", "REFERENCE_SESSION_MISMATCH"}:
                assert any(row["local_risk_state"] == "HALT" and not row["authorized_quotes"]
                           for frame in result["stressed"]["execution"]["frames"][4:8] for row in frame["legs"])
            if kind == "FUNDING_STRESS":
                assert metrics["closing.net_funding"]["difference"] not in (None, "0")
            if kind == "CONCENTRATION_STRESS":
                assert_concentration_tie_uses_canonical_identity(preview, result)
            assert any(row["changed_sequences"] or row["downtime"] for row in transformed) or kind == "COLLATERAL_DEVALUATION"

        with ResearchJournal(directory) as reopened:
            job, body = reopened.lookup(job_id)
            assert job.state == "COMPLETED" and body["result"] == result
            logger.info("%s equity=%s fills=%s risk=%s result=%s receipt=%s", kind,
                        metrics["closing.equity"], metrics["fills"],
                        tuple(result[name]["finance"]["risk"]["decision"] for name in ("baseline", "stressed")),
                        result["result_fingerprint"], job.receipt.canonical_body_sha256)


async def test_concentration_without_position_or_exact_rate_cannot_publish_comparison(monkeypatch):
    with TemporaryDirectory(prefix=".phase216-concentration-", dir=Path.cwd()) as directory:
        async with compatibility_fixture(monkeypatch, Path(directory)) as (fixture, journal):
            fixture.app.include_router(router)
            preview = await acceptance_preview(fixture, compact=True)
            scenario = scenario_for("CONCENTRATION_STRESS", 12)
            rates = {row["valuation_at"] for row in preview["config"]["reporting"]["conversions"]}
            assert "2026-01-01T00:00:00Z" in rates and "2026-01-01T00:00:01Z" not in rates
            for onset in (1, 2):  # Valued but flat on the first frame, then an unvalued position.
                payload = stress_payload(preview, scenario | {"onset_frame": onset})
                response = await fixture.client.post(PREFIX + "/stress", json=payload)
                assert response.status_code == 422 and response.json()["detail"]["code"] == "PORTFOLIO_EXECUTION_REJECTED"
                assert "X-Research-Job-Id" not in response.headers
            jobs = journal.recent(10)
            assert len(jobs) == 2 and all(job.state == "INTERRUPTED" and job.receipt is None for job in jobs)


async def test_final_acceptance_capture_reproduces_exact_financial_evidence():
    raw = canonical(await run_capture()) + b"\n"
    assert sha256(raw).hexdigest() == "6478ec6e3602a75d53ade3b1c774c45a2021136baea1329f403d91d4acc369ec"
