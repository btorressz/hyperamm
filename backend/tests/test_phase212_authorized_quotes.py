"""Bind retained financial quote terms to the original modeled authorization."""
from decimal import Decimal

import pytest

from app.portfolio_research.execution import GeneralizedPortfolioExecutionResult, GeneralizedPortfolioRunRequest
from app.portfolio_research.generalized_authorization import verify_authorized_quote_witness
from app.portfolio_research.generalized_execution_models import PortfolioExecutionEvidence, PortfolioLegFrame
from app.recovery import receipts
from app.risk.authorization import recompute_authorization_fingerprint
from test_phase210_generalized_preview import accepted, clock, portfolio, portfolio_draft, scoped  # noqa: F401
from test_phase212_coordination import coordinated


async def test_quote_witness_binds_economics_and_original_metadata(portfolio):
    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    result = await coordinated(preview)
    detail = next(frame.legs[0] for frame in result.frames if frame.legs[0].authorized_quotes)
    model = result.legs[0].amm_model
    verify_authorized_quote_witness(PortfolioLegFrame.model_validate_json(detail.model_dump_json()), model)

    side, level, price, size = detail.authorized_quotes[0]
    for changed in (("ASK" if side == "BID" else "BID", level, price, size),
                    (side, level + 1, price, size), (side, level, price + 1, size),
                    (side, level, price, size + Decimal("0.01"))):
        altered = detail.model_copy(update={"authorized_quotes": (changed, *detail.authorized_quotes[1:])})
        with pytest.raises(ValueError, match="authorization quote witness does not reconcile"):
            verify_authorized_quote_witness(altered, model)

    witness = detail.authorization_witness
    for metadata in (("0", *witness.authorized_metadata[1:]), (-1, *witness.authorized_metadata[1:])):
        changed = witness.model_copy(update={"authorized_metadata": metadata})
        with pytest.raises(ValueError, match="authorization quote witness"):
            verify_authorized_quote_witness(detail.model_copy(update={"authorization_witness": changed}), model)

    binding = detail.quote_authorization.model_copy(update={"quote_fingerprint": "b" * 64})
    binding.authorization_fingerprint = recompute_authorization_fingerprint(binding)
    changed = detail.model_copy(update={"quote_authorization": binding, "authorization_fingerprint": binding.authorization_fingerprint})
    with pytest.raises(ValueError, match="authorization quote witness does not reconcile"):
        verify_authorized_quote_witness(changed, model)


async def test_journal_binds_the_witness_version_for_new_results(portfolio):
    preview = await accepted(portfolio, await portfolio_draft(portfolio))
    execution = await coordinated(preview)
    request = GeneralizedPortfolioRunRequest(config=preview.config, expected=preview.binding, evaluated_at=preview.evaluated_at)
    operation = "run_generalized_portfolio"
    inputs = receipts.capture(operation, {"request": request})
    legacy = execution.model_dump(mode="json", exclude={"authorization_witness_version", "supervisor_recommendations"})
    for frame in legacy["frames"]:
        for leg in frame["legs"]:
            leg.pop("authorization_witness")
    archived = GeneralizedPortfolioExecutionResult.seal(
        preview=preview, execution=PortfolioExecutionEvidence.model_validate(legacy),
        execution_assumptions=request.execution_assumptions,
    )
    payload = archived.model_dump(mode="json")
    assert receipts.identities(operation, {"request": inputs["request"]}, payload)[0] == archived.result_fingerprint
    with pytest.raises(ValueError):
        receipts.identities(operation, inputs, payload)
