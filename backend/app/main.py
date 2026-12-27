from __future__ import annotations

import asyncio
import logging
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.api import recovery, research_jobs
from app.recovery import backup, status as recovery_status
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


async def finish_owned(task, adopt=None):
    """A cancelled lifespan waiter must not strand an acquired owner."""
    task = asyncio.ensure_future(task)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not task.cancelled() and task.exception() is None and adopt is not None:
            adopt(task.result())
        raise


async def stop_runtime(state, infrastructure):
    """Retire producers before releasing any durable store owner."""
    try:
        try:
            try:
                await state.live_market_streams.close()
            finally:
                await state.live_market_observer.close()
        finally:
            try:
                await state.research_market_catalog.close()
            finally:
                try:
                    await state.advisory_coordinator.close()
                finally:
                    try:
                        await state.market_summary_observations.close()
                    finally:
                        await state.market_universe_discovery.close()
    finally:
        try:
            await state.runtime.stop_services()
        finally:
            try:
                if state.terminal_relay is not None:
                    await state.terminal_relay.close()
            finally:
                if infrastructure is not None:
                    await infrastructure.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_local_deployment()
    state = app.state
    recovered = settings.recovery_restore_root is not None
    active = settings
    if recovered:
        active = settings.model_copy(update=dict(market_data_mode="DEMO", execution_mode="PAPER",
            enable_hyperliquid_testnet_orders=False, hyperliquid_private_key=None, hyperliquid_account_address=None,
            live_observations_enabled=False, live_streams_enabled=False, market_universe_enabled=False,
            redis_enabled=False, redis_required=False, redis_research_enabled=False, redstone_enabled=False,
            kraken_reference_enabled=False, coingecko_reference_enabled=False, yfinance_reference_enabled=False))

    state.recovery_settings = settings
    state.recovery_read_only = recovered
    state.recovery_roots = {}
    state.recovery_error = None
    state.recovery_startup_errors = {}
    state.recovery_draining = False
    state.recovery_task = None
    budget = state.hyperliquid_budget = HyperliquidBudget(active.hyperliquid_rest_weight_per_minute)
    state.runtime = HyperAmmRuntime(active, provider_budget=budget)
    resources = ExitStack()
    state.research_reads = set()
    state.research_journal = None
    state.simulation_executor = SimulationExecutor()
    state.historical_replay_root = None if recovered else settings.historical_replay_root
    state.live_market_observer = LiveMarketObservationService(active, budget=budget)
    state.live_market_streams = LiveMarketStreamService(active, budget=budget)
    state.research_market_catalog = HyperliquidMetadataCatalog(
        budget=budget,
        allow_demo=active.market_data_mode == MarketDataMode.DEMO and active.execution_mode == ExecutionMode.PAPER)
    state.market_universe_discovery = MarketUniverseDiscovery(
        enabled=active.market_universe_enabled, network=active.market_universe_network, budget=budget)
    state.market_summary_observations = MarketSummaryObservations(active.market_universe_network, budget=budget)
    state.advisory_coordinator = AdvisoryCoordinator(state.market_universe_discovery, budget=budget)
    state.terminal_relay = None
    state.redis_infrastructure = None
    infrastructure = None

    def adopt_recovered(result):
        owned, _, roots, readers = result
        resources.enter_context(owned)
        state.recovery_roots = roots
        state.research_journal = readers.get("research")
        state.runtime.venue_intent_journal = readers.get("venue")
        state.runtime.venue_intent_configured = "venue" in roots
        if "historical" in roots:
            state.historical_replay_root = str(roots["historical"])

    async def cleanup():
        try:
            await state.simulation_executor.shutdown()
        finally:
            try:
                outstanding = [*state.research_reads]
                if state.recovery_task is not None:
                    outstanding.append(state.recovery_task)
                await asyncio.gather(*outstanding, return_exceptions=True)
                await stop_runtime(state, infrastructure)
            finally:
                await asyncio.to_thread(resources.close)

    try:
        if settings.recovery_backup_root is not None:
            # Retain this shared lease until actual workers, reads and transports
            # have stopped. Offline maintenance holds the exclusive counterpart.
            await finish_owned(asyncio.to_thread(resources.enter_context,
                backup.lease(Path(settings.recovery_backup_root), exclusive=False)))
        if recovered:
            try:
                adopt_recovered(await finish_owned(asyncio.to_thread(recovery_status.recovered_open, settings),
                                                   adopt_recovered))
            except Exception as exc:
                state.recovery_error = backup.error_code(exc)
                logging.error("Recovered evidence unavailable. Read-only review remains blocked.")
        else:
            roots = backup.configured(settings)
            layout = list(roots.values())
            if settings.recovery_backup_root is not None:
                layout.append(Path(settings.recovery_backup_root))
            overlaps = await asyncio.to_thread(backup.overlapping_paths, layout, tolerate_unavailable=True)
            state.recovery_startup_errors.update({domain: "ROOTS_OVERLAP" for domain, root in roots.items()
                                                  if root in overlaps})
            if settings.historical_replay_root is not None:
                try:
                    backup.require("historical" not in state.recovery_startup_errors, "ROOTS_OVERLAP")
                    backup.require_active_path(settings.historical_replay_root)
                except backup.RecoveryError as exc:
                    state.historical_replay_root = None
                    state.recovery_startup_errors["historical"] = backup.error_code(exc)
            if settings.research_store_root is not None:
                journal = ResearchJournal(settings.research_store_root)
                state.research_journal = state.simulation_executor.journal = journal
                try:
                    backup.require_active_path(settings.research_store_root)
                    if roots["research"] in overlaps:
                        # The configured executor keeps an unavailable writer. A checkpointed,
                        # strictly verified snapshot may still serve prior immutable receipts.
                        reader = recovery_status.retained_research(roots["research"], settings)
                        state.research_journal = await finish_owned(asyncio.to_thread(resources.enter_context, reader))
                    else:
                        await finish_owned(asyncio.to_thread(resources.enter_context, journal))
                except Exception as exc:
                    state.recovery_startup_errors.setdefault("research", backup.error_code(exc))
                    logging.error("Research store unavailable. Durable research admission blocked.")
            if settings.venue_intent_store_root is not None:
                try:
                    backup.require("venue" not in state.recovery_startup_errors, "ROOTS_OVERLAP")
                    backup.require_active_path(settings.venue_intent_store_root)
                    if settings.venue_intent_journal_id is None:
                        raise backup.RecoveryError("VENUE_BINDING_REQUIRED")
                    candidate = VenueIntentJournal(settings.venue_intent_store_root,
                                                   settings.venue_intent_account_fingerprint,
                                                   journal_id=settings.venue_intent_journal_id)

                    def adopt_venue(owner):
                        resources.callback(owner.close)
                        state.runtime.venue_intent_journal = owner

                    adopt_venue(await finish_owned(asyncio.to_thread(candidate.open), adopt_venue))
                except Exception as exc:
                    state.recovery_startup_errors["venue"] = backup.error_code(exc)
                    logging.error("Venue intent journal unavailable. Venue recovery blocked.")
        if active.redis_enabled:
            infrastructure = RedisInfrastructure(active)
            state.redis_infrastructure = infrastructure
            await infrastructure.start()
            identity = lambda: (state.runtime.terminal_service.process_id, state.runtime.terminal_service.session_id)
            state.terminal_relay = RedisTerminalTransport(infrastructure, identity)
            state.runtime.terminal_distribution = state.terminal_relay
            await state.terminal_relay.start()
            if active.redis_research_enabled:
                state.simulation_executor = CoordinatedSimulationExecutor(state.simulation_executor, infrastructure, identity)
        await state.runtime.start_services()
        await state.live_market_streams.start()
        yield
    finally:
        state.recovery_draining = True
        budget.close()
        try:
            await finish_owned(cleanup())
        except BaseException:
            logging.error("Backend shutdown unconfirmed. Verify original store owners before maintenance.")
            raise


app = FastAPI(title="HyperAMM API", version="0.12.0", lifespan=lifespan)
app.add_middleware(research_jobs.CompletionHeader)
app.add_middleware(recovery.RecoveredReadOnly, kill_path=settings.api_prefix + "/risk/kill")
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
app.include_router(recovery.router, prefix=settings.api_prefix)
app.include_router(portfolio_research_router, prefix=settings.api_prefix)
app.include_router(websocket.router)
app.include_router(live_market_streams_router)


@app.get("/")
async def root():
    return {"name": "HyperAMM", "phase": "1-12", "docs": "/docs"}
