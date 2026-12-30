"""Exact admissible lattice points of the shared portfolio workload budgets."""
import pytest
from pydantic import ValidationError

from app.portfolio_research.generalized import GeneralizedPortfolioDraft
from app.portfolio_research.generalized_preview import PortfolioPreviewRejected
from app.portfolio_research.generalized_execution_models import validate_execution_workload
from app.portfolio_research.generalized_stress import validate_comparison_workload
from test_phase210_generalized_config import draft


def configured(frames, count, levels=2, book=2, trace=0):
    request = draft(count)
    request["clock"]["frame_count"] = frames
    for leg in request["legs"]:
        assumptions = leg["assumptions"]
        assumptions.update(book_levels_per_side=book, trace_max_points=trace)
        assumptions["controls"].update(levels_per_side=levels, total_liquidity=str(12 * levels))
    return request


def test_eight_markets_at_normal_frame_and_retention_limits():
    request = configured(120, 8, trace=60)
    config = GeneralizedPortfolioDraft.model_validate(request)
    assert len(config.legs) * config.clock.frame_count == 960
    assert sum(leg.assumptions.trace_max_points for leg in config.legs) == 480
    validate_execution_workload(config)

    request["legs"][0]["assumptions"]["trace_max_points"] += 1
    with pytest.raises(ValidationError, match="retained observation budget"):
        GeneralizedPortfolioDraft.model_validate(request)


def test_normal_quote_level_budget_and_independent_submission_limit():
    request = configured(120, 8, levels=7, book=5)
    for leg in request["legs"][:4]:
        leg["assumptions"]["controls"].update(levels_per_side=8, total_liquidity="96")
    # 120 frames × 2 sides × (4 × 13 + 4 × 12) = 24,000.
    config = GeneralizedPortfolioDraft.model_validate(request)
    with pytest.raises(PortfolioPreviewRejected, match="WORKLOAD_TOO_LARGE"):
        validate_execution_workload(config)

    # One additional modeled level adds 240 level-frames at this clock.
    request["legs"][0]["assumptions"]["controls"].update(levels_per_side=9, total_liquidity="108")
    with pytest.raises(ValidationError, match="quote level budget"):
        GeneralizedPortfolioDraft.model_validate(request)


def test_one_thousand_worst_case_submissions_per_leg():
    request = configured(100, 1, levels=5)
    validate_execution_workload(GeneralizedPortfolioDraft.model_validate(request))
    request["clock"]["frame_count"] += 1
    with pytest.raises(PortfolioPreviewRejected, match="WORKLOAD_TOO_LARGE"):
        validate_execution_workload(GeneralizedPortfolioDraft.model_validate(request))


@pytest.mark.parametrize(("count", "frames"), [(8, 30), (4, 60)])
def test_combined_stress_frames_and_retention_at_480(count, frames):
    request = configured(frames, count, trace=frames)
    config = GeneralizedPortfolioDraft.model_validate(request)
    assert 2 * len(config.legs) * config.clock.frame_count == 480
    assert 2 * sum(leg.assumptions.trace_max_points for leg in config.legs) == 480
    validate_execution_workload(config)
    validate_comparison_workload(config)

    request["clock"]["frame_count"] += 1
    with pytest.raises(PortfolioPreviewRejected, match="WORKLOAD_TOO_LARGE"):
        validate_comparison_workload(GeneralizedPortfolioDraft.model_validate(request))


def test_combined_stress_quote_budget_is_separate_from_normal_run():
    request = configured(50, 4, levels=5, book=5)
    # 2 arms × 50 frames × 4 legs × 2 sides × (5 + 5) = 8,000.
    validate_comparison_workload(GeneralizedPortfolioDraft.model_validate(request))
    request["legs"][0]["assumptions"]["controls"].update(levels_per_side=6, total_liquidity="72")
    config = GeneralizedPortfolioDraft.model_validate(request)
    validate_execution_workload(config)
    with pytest.raises(PortfolioPreviewRejected, match="WORKLOAD_TOO_LARGE"):
        validate_comparison_workload(config)
