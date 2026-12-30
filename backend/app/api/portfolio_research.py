"""Local read-only PAPER computation; configuration is the only client input."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.responses import Response

from app.api.historical_replay import NO_STORE
from app.api.market_universe import _until_disconnect
from app.infrastructure.research import ResearchUnavailableError
from app.market_data.market_universe_discovery import RATE_LIMIT_BACKOFF
from app.portfolio_research.aggregation import bounded_json
from app.portfolio_research.config import PortfolioResponseTooLarge
from app.portfolio_research.execution import (
    GeneralizedPortfolioExecutionResult, GeneralizedPortfolioRunRequest, prepare_portfolio_execution,
)
from app.portfolio_research.generalized import GeneralizedPortfolioDraft
from app.portfolio_research.generalized_preview import (
    GeneralizedPortfolioPreview, PortfolioPreviewRejected, prepare_generalized_portfolio,
)
from app.portfolio_research.generalized_stress import (
    GeneralizedPortfolioStressRequest, GeneralizedPortfolioStressResult, STRESS_OPERATION,
)
from app.portfolio_research.models import (PortfolioResearchRunRequest, PortfolioExecutedResult,
    PortfolioAnalysisRequest, PortfolioAnalysisResult, PortfolioStressRequest, PortfolioStressResult)
from app.portfolio_research.preview import PortfolioDraft, PreviewResult, prepare
from app.portfolio_research.scenarios import LiquidityDepthError
from app.portfolio_research.terminal_models import TerminalRequest, TerminalResult
from app.simulation.executor import ResearchBusyError

router = APIRouter(prefix="/portfolio-research", tags=["portfolio-research"])


class GeneralizedPortfolioRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, {"code": "CONFIGURATION_INVALID"}, headers=NO_STORE) from None

        return handle


generalized_router = APIRouter(route_class=GeneralizedPortfolioRoute)


def _generalized_rejection(exc: PortfolioPreviewRejected) -> HTTPException:
    code = exc.code
    headers = NO_STORE
    if code in {"SCOPED_GENERATION_STALE", "METADATA_FINGERPRINT_MISMATCH", "SCOPED_BINDING_MISMATCH",
                "PREVIEW_BINDING_MISMATCH"}:
        status = 409
    elif code in {"BUSY", "RATE_LIMITED"}:
        status = 429
        if code == "RATE_LIMITED":
            headers = NO_STORE | {"Retry-After": str(RATE_LIMIT_BACKOFF)}
    elif code == "TIMEOUT":
        status = 504
    elif code in {"DISABLED", "CLOSED", "NETWORK_ERROR", "FORBIDDEN", "UPSTREAM_ERROR", "SDK_UNAVAILABLE"}:
        status = 503
    elif code in {"EVIDENCE_TOO_LARGE", "WORKLOAD_TOO_LARGE"}:
        status = 413
    else:
        status = 422
    detail = {"code": code}
    if exc.market_key is not None:
        detail["market_key"] = exc.market_key
    return HTTPException(status, detail, headers=headers)


def _generalized_state(request):
    state = request.app.state
    if getattr(state, "recovery_read_only", False):
        raise HTTPException(403, {"code": "RESTORE_REVIEW_REQUIRED"}, headers=NO_STORE)
    if getattr(state, "recovery_draining", False):
        raise HTTPException(503, {"code": "DRAINING"}, headers=NO_STORE)
    return state


@generalized_router.post("/generalized/preview", response_model=GeneralizedPortfolioPreview)
async def generalized_preview(body: GeneralizedPortfolioDraft, request: Request):
    state = _generalized_state(request)
    try:
        result = await _until_disconnect(request, prepare_generalized_portfolio(
            body, state.market_universe_discovery, state.simulation_executor.preflight,
        ), "Generalized portfolio preview disconnected")
        return Response(result.bounded_json(), media_type="application/json", headers=NO_STORE)
    except PortfolioPreviewRejected as exc:
        raise _generalized_rejection(exc) from None
    except PortfolioResponseTooLarge:
        raise HTTPException(413, {"code": "RESPONSE_TOO_LARGE"}, headers=NO_STORE) from None
    except ResearchBusyError:
        raise HTTPException(429, {"code": "PAPER_WORKER_BUSY"}, headers=NO_STORE) from None
    except (ArithmeticError, ValueError):
        raise HTTPException(422, {"code": "CONFIGURATION_INVALID"}, headers=NO_STORE) from None
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(500, {"code": "PORTFOLIO_PREVIEW_UNAVAILABLE"}, headers=NO_STORE) from None


@generalized_router.post("/generalized/run", response_model=GeneralizedPortfolioExecutionResult)
async def generalized_run(body: GeneralizedPortfolioRunRequest, request: Request):
    return await _run_generalized(body, request, "run_generalized_portfolio")


@generalized_router.post("/generalized/stress", response_model=GeneralizedPortfolioStressResult)
async def generalized_stress(body: GeneralizedPortfolioStressRequest, request: Request):
    return await _run_generalized(body, request, STRESS_OPERATION)


async def _run_generalized(body, request, operation):
    state = _generalized_state(request)

    async def execute():
        portfolio = body
        if isinstance(body, GeneralizedPortfolioStressRequest):
            body.validate_scenario()
            portfolio = body.portfolio
        prepared, guard = await prepare_portfolio_execution(
            portfolio, state.market_universe_discovery, state.simulation_executor.preflight,
        )
        _generalized_state(request)
        return await state.simulation_executor.execute(
            operation, request=body, prepared_portfolio=prepared, portfolio_guard=guard,
        )

    try:
        result = await _until_disconnect(request, execute(), "Generalized portfolio run disconnected")
        return Response(result.bounded_json(), media_type="application/json", headers=NO_STORE)
    except PortfolioPreviewRejected as exc:
        raise _generalized_rejection(exc) from None
    except PortfolioResponseTooLarge:
        raise HTTPException(413, {"code": "RESPONSE_TOO_LARGE"}, headers=NO_STORE) from None
    except ResearchBusyError:
        raise HTTPException(429, {"code": "PAPER_WORKER_BUSY"}, headers=NO_STORE) from None
    except ResearchUnavailableError:
        raise HTTPException(503, {"code": "PORTFOLIO_EXECUTION_UNAVAILABLE"}, headers=NO_STORE) from None
    except (ArithmeticError, ValueError):
        raise HTTPException(422, {"code": "PORTFOLIO_EXECUTION_REJECTED"}, headers=NO_STORE) from None
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(500, {"code": "PORTFOLIO_EXECUTION_UNAVAILABLE"}, headers=NO_STORE) from None


router.include_router(generalized_router)


def _liquidity_rejection(exc: LiquidityDepthError) -> HTTPException:
    return HTTPException(422, detail={"code": "LIQUIDITY_DEPTH_PRECISION", "market": exc.market,
        "side": exc.side, "size_decimals": exc.size_decimals, "message": str(exc)}, headers=NO_STORE)


@router.post("/preview", response_model=PreviewResult)
async def preview(body: PortfolioDraft, request: Request):
    try:
        profiles = {a.market: await request.app.state.research_market_catalog.resolve(a.market)
                    for a in body.allocations}
        result = prepare(body, profiles)
        return Response(bounded_json(result), media_type="application/json", headers=NO_STORE)
    except PortfolioResponseTooLarge:
        raise HTTPException(413, "Portfolio preview exceeds transport budget", headers=NO_STORE) from None
    except LiquidityDepthError as exc:
        raise _liquidity_rejection(exc) from None
    except ValueError:
        raise HTTPException(422, "Review allocations, reserve, strategy and combined stress workload", headers=NO_STORE) from None
    except Exception:
        raise HTTPException(500, "Portfolio configuration preparation unavailable", headers=NO_STORE) from None


@router.post("/terminal", response_model=TerminalResult)
async def terminal(body: TerminalRequest, request: Request):
    return await _compute(body, request, "terminal_portfolio_research", TerminalResult)


@router.post("/run", response_model=PortfolioExecutedResult)
async def run(body: PortfolioResearchRunRequest, request: Request):
    return await _compute(body, request, "run_portfolio_research", PortfolioExecutedResult)


@router.post("/analyze", response_model=PortfolioAnalysisResult)
async def analyze(body: PortfolioAnalysisRequest, request: Request):
    return await _compute(body, request, "analyze_portfolio_research", PortfolioAnalysisResult)


@router.post("/stress", response_model=PortfolioStressResult)
async def stress(body: PortfolioStressRequest, request: Request):
    return await _compute(body, request, "stress_portfolio_research", PortfolioStressResult)


async def _compute(body, request, operation, result_type):
    try:
        result = await request.app.state.simulation_executor.execute(operation, request=body)
        result = result_type.model_validate(result)
        # Returning these exact bounded bytes avoids a second unguarded FastAPI
        # serialization. The OpenAPI response contract remains the typed model.
        return Response(bounded_json(result), media_type="application/json", headers=NO_STORE)
    except PortfolioResponseTooLarge:
        raise HTTPException(413, "Portfolio response exceeds transport budget", headers=NO_STORE) from None
    except ResearchBusyError:
        raise HTTPException(429, "Research worker is already running or shutting down", headers=NO_STORE) from None
    except ResearchUnavailableError:
        raise HTTPException(503, "Research admission unavailable", headers=NO_STORE) from None
    except LiquidityDepthError as exc:
        raise _liquidity_rejection(exc) from None
    except ValueError:
        raise HTTPException(422, "Portfolio configuration or evidence rejected", headers=NO_STORE) from None
    except Exception:
        raise HTTPException(500, "Portfolio research unavailable", headers=NO_STORE) from None
