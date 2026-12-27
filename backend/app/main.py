from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.api import research_jobs
from app.recovery.journal import ResearchJournal
from app.recovery.venue_journal import VenueIntentJournal
from app.deployment import LocalOnlyBoundary, validate_local_deployment
from app.diagnostics import sanitize_public_text
from app.config import get_settings
from app.runtime import HyperAmmRuntime
from app.simulation.executor import SimulationExecutor
from app.market_data.hyperliquid_metadata import HyperliquidMetadataCatalog
from app.agents.advisory_coordinator import RECEIPT_HEADER, AdvisoryCoordinator
from app.market_data.provider_budget import HyperliquidBudget
from app.market_data.market_summaries import MarketSummaryObservations
from app.market_data.market_universe_discovery import MarketUniverseDiscovery
from app.market_data.live_observations import LiveMarketObservationService
from app.market_data.live_streams import LiveMarketStreamService
from app.api.live_market_streams import router as live_market_streams_router
from app.api.live_markets import router as live_markets_router
from app.api.market_universe import router as market_universe_router
from app.api.historical_replay import router as historical_replay_router
from app.api.research_scenario_replay_comparison import router as scenario_comparison_router
from app.api.portfolio_research import router as portfolio_research_router
from app.market_data.models import MarketDataMode
from app.strategy.models import ExecutionMode
from app.api.research_market_comparison import router as research_market_comparison_router
from app.api.research_markets import router as research_markets_router
from app.api.research_vault import router as research_vault_router, ResearchBodyLimit
from app.infrastructure.redis import RedisInfrastructure
from app.infrastructure.terminal_transport import RedisTerminalTransport
from app.infrastructure.research import CoordinatedSimulationExecutor
from app.api import accounting, agents, health, markets, simulation, strategy, orders, risk, websocket, positions, terminal

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_local_deployment()
    budget = app.state.hyperliquid_budget = HyperliquidBudget(settings.hyperliquid_rest_weight_per_minute)
    app.state.runtime = HyperAmmRuntime(settings, provider_budget=budget)
    owned_journal = None
    venue_journal = None
    app.state.research_reads = set()
    app.state.research_journal = None
    app.state.simulation_executor = SimulationExecutor()
    # Trusted, pre-provisioned owner-only evidence root; no implicit admission.
    app.state.historical_replay_root = settings.historical_replay_root
    app.state.live_market_observer = LiveMarketObservationService(settings, budget=budget)
    app.state.live_market_streams = LiveMarketStreamService(settings, budget=budget)
    app.state.research_market_catalog = HyperliquidMetadataCatalog(
        budget=budget,
        allow_demo=settings.market_data_mode == MarketDataMode.DEMO and settings.execution_mode == ExecutionMode.PAPER)
    app.state.market_universe_discovery = MarketUniverseDiscovery(
        enabled=settings.market_universe_enabled, network=settings.market_universe_network, budget=budget)
    app.state.market_summary_observations = MarketSummaryObservations(settings.market_universe_network, budget=budget)
    app.state.advisory_coordinator = AdvisoryCoordinator(app.state.market_universe_discovery, budget=budget)
    app.state.terminal_relay = None
    app.state.redis_infrastructure = None
    infrastructure = None
    try:
        if settings.venue_intent_store_root is not None:
            try:
                if settings.venue_intent_journal_id is None:
                    raise ValueError("expected venue journal ID is required")
                candidate = VenueIntentJournal(settings.venue_intent_store_root,
                                               settings.venue_intent_account_fingerprint,
                                               journal_id=settings.venue_intent_journal_id)
                opening = asyncio.create_task(asyncio.to_thread(candidate.open))
                try:
                    venue_journal = await asyncio.shield(opening)
                except asyncio.CancelledError:
                    result, = await asyncio.gather(opening, return_exceptions=True)
                    if isinstance(result, VenueIntentJournal):
                        venue_journal = result
                    raise
                app.state.runtime.venue_intent_journal = venue_journal
            except Exception:
                logging.error("Venue intent journal unavailable. Venue recovery blocked.")
        if settings.research_store_root is not None:
            journal = ResearchJournal(settings.research_store_root)
            app.state.research_journal = app.state.simulation_executor.journal = journal
            try:
                owned_journal = await asyncio.to_thread(journal.open)
            except Exception:
                logging.error("Research store unavailable. Durable research admission blocked.")
        if settings.redis_enabled:
            infrastructure = RedisInfrastructure(settings)
            app.state.redis_infrastructure = infrastructure
            await infrastructure.start()
            identity = lambda: (app.state.runtime.terminal_service.process_id,
                                app.state.runtime.terminal_service.session_id)
            app.state.terminal_relay = RedisTerminalTransport(infrastructure, identity)
            app.state.runtime.terminal_distribution = app.state.terminal_relay
            await app.state.terminal_relay.start()
            if settings.redis_research_enabled:
                app.state.simulation_executor = CoordinatedSimulationExecutor(
                    app.state.simulation_executor, infrastructure, identity)
        await app.state.runtime.start_services()
        await app.state.live_market_streams.start()
        yield
    finally:
        budget.close()
        try:
            try:
                await app.state.simulation_executor.shutdown()
            finally:
                if owned_journal is not None:
                    await asyncio.gather(*app.state.research_reads, return_exceptions=True)
                    await asyncio.to_thread(owned_journal.close)
        finally:
            if venue_journal is not None:
                try:
                    await asyncio.to_thread(venue_journal.close)
                except Exception:
                    logging.error("Venue intent journal shutdown could not verify storage.")
            try:
                try:
                    try:
                        await app.state.live_market_streams.close()
                    finally:
                        await app.state.live_market_observer.close()
                finally:
                    try:
                        await app.state.research_market_catalog.close()
                    finally:
                        try:
                            await app.state.advisory_coordinator.close()
                        finally:
                            try:
                                await app.state.market_summary_observations.close()
                            finally:
                                await app.state.market_universe_discovery.close()
            finally:
                try:
                    await app.state.runtime.stop_services()
                finally:
                    try:
                        if app.state.terminal_relay is not None:
                            await app.state.terminal_relay.close()
                    finally:
                        if infrastructure is not None:
                            await infrastructure.close()


app = FastAPI(title="HyperAMM API", version="0.12.0", lifespan=lifespan)
app.add_middleware(research_jobs.CompletionHeader)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"], expose_headers=[RECEIPT_HEADER, research_jobs.JOB_HEADER])
app.add_middleware(ResearchBodyLimit)
# Reject unauthorized peers/origins before reading even a partial request body.
app.add_middleware(LocalOnlyBoundary, allowed_origins=settings.cors_origin_list)


@app.exception_handler(RequestValidationError)
async def research_validation_errors(request, exc):
    # Validation output is public on every API, including operational inputs.
    # Unknown field names and dict keys are supplied by the caller too.
    errors = []
    secrets = tuple(v for v in (settings.hyperliquid_private_key, settings.redstone_api_key,
                               settings.coingecko_api_key) if v)
    for error in exc.errors()[:50]:
        loc = list(error["loc"])
        if error["type"] == "extra_forbidden" or "[key]" in loc:
            loc = loc[:1]
        errors.append({"loc": [sanitize_public_text(v, secrets=secrets, max_length=80)
                               if isinstance(v, str) else v for v in loc],
                       "msg": "Unexpected request field" if error["type"] == "extra_forbidden"
                              else sanitize_public_text(error["msg"], secrets=secrets),
                       "type": error["type"]})
    return JSONResponse(status_code=422, content={"detail": errors}, headers={"Cache-Control": "no-store"})



for router in (health.router, markets.router, strategy.router, orders.router, risk.router, positions.router, agents.router, simulation.router, historical_replay_router, research_vault_router, research_markets_router, research_market_comparison_router, live_markets_router, accounting.router, terminal.router):
    app.include_router(router, prefix=settings.api_prefix)
app.include_router(scenario_comparison_router, prefix=settings.api_prefix)
app.include_router(market_universe_router, prefix=settings.api_prefix)
app.include_router(research_jobs.router, prefix=settings.api_prefix)
app.include_router(portfolio_research_router, prefix=settings.api_prefix)
app.include_router(websocket.router)
app.include_router(live_market_streams_router)


@app.get("/")
async def root():
    return {"name": "HyperAMM", "phase": "1-12", "docs": "/docs"}
