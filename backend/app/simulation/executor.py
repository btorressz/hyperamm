"""Lifespan-owned research execution and PAPER preflight; no live runtime state."""
from __future__ import annotations

import asyncio
import logging
from contextvars import ContextVar
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Lock
from typing import Any, get_args
from uuid import uuid4
from app.recovery.contracts import JobOperation

from .service import SimulationService

completion = ContextVar("research_completion", default=None)

logger = logging.getLogger(__name__)
RESEARCH_OPERATIONS = frozenset({"run_scenario", "run_generalized_paper", "optimize", "compare_research_configs",
                                 "historical_catalog", "historical_summaries", "historical_provenance", "replay_history",
                                 "compare_scenario_historical", "run_portfolio_research", "analyze_portfolio_research", "stress_portfolio_research", "terminal_portfolio_research",
                                 "run_generalized_portfolio", "stress_generalized_portfolio"})
BOUND_PORTFOLIO_OPERATIONS = frozenset({"run_generalized_portfolio", "stress_generalized_portfolio"})
PAPER_PREFLIGHT_SLOTS = 2
PAPER_PREFLIGHT_LIMIT = 4


class ResearchBusyError(Exception):
    pass


def _run(operation: str, inputs: dict[str, Any]):
    async def workload():
        # Construct every async execution component in this worker's loop.
        service = SimulationService()
        return await getattr(service, operation)(**inputs)

    try:
        return asyncio.run(workload())
    except ValueError:
        raise
    except Exception:
        logger.exception("Phase 10 research worker failed: %s", operation)
        raise


class SimulationExecutor:
    def __init__(self):
        self.journal = None
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="phase10-research")
        self._preflight_pool = ThreadPoolExecutor(max_workers=PAPER_PREFLIGHT_SLOTS, thread_name_prefix="paper-preflight")
        self._preflights = set()
        self._lock = Lock()
        self._busy = False
        self._closed = False

    def _finished(self, future):
        with self._lock:
            self._busy = False

    async def preflight(self, compile_scenario):
        # At most two active calculations and two waiting for a pool thread.
        if self._closed or len(self._preflights) >= PAPER_PREFLIGHT_LIMIT:
            raise ResearchBusyError("Local PAPER preflight capacity is busy")
        future = asyncio.get_running_loop().run_in_executor(self._preflight_pool, compile_scenario)
        self._preflights.add(future)

        def finished(done):
            self._preflights.discard(done)
            if not done.cancelled():
                done.exception()

        future.add_done_callback(finished)
        # Keep queued submissions accounted for until the pool consumes them.
        # Canceled waiters cannot make room for more queued work.
        return await asyncio.shield(future)

    async def execute(self, operation: str, **inputs):
        if operation not in RESEARCH_OPERATIONS:
            raise ValueError("unknown research operation")
        scope = inputs.get("scoped_evidence") if operation == "run_generalized_paper" else None
        if scope is not None:
            from .generalized_market_profiles import PaperRejected, decision
            now = datetime.now(timezone.utc)
            guard = inputs.get("scoped_guard")
            if guard is None or now >= scope.valid_until or not guard():
                raise PaperRejected(decision(scope.metadata.identity, now, "SCOPED_GENERATION_STALE"))
        with self._lock:
            if self._closed:
                raise ResearchBusyError("Phase 10 research worker is shutting down")
            if self._busy:
                raise ResearchBusyError("Phase 10 research is already running")
            portfolio_inputs = {}
            if operation in BOUND_PORTFOLIO_OPERATIONS:
                guard = inputs.pop("portfolio_guard")
                guard()
                portfolio_inputs = {"portfolio_guard": guard, "prepared_portfolio": inputs.pop("prepared_portfolio")}
            self._busy = True
            try:
                # The completed scenario is freshly constructed for this request.
                # Keep copying caller-owned arguments without walking its frames on the loop.
                preflighted = inputs.pop("preflighted", None) if operation == "run_generalized_paper" else None
                detached = deepcopy(inputs) | portfolio_inputs
                if preflighted is not None:
                    detached["preflighted"] = preflighted
                job_id = None
                if self.journal is not None and operation in get_args(JobOperation):
                    job_id = uuid4().hex
                    future = self._pool.submit(self.journal.run, operation, detached, _run, job_id)
                else:
                    future = self._pool.submit(_run, operation, detached)
            except Exception:
                self._busy = False
                raise
        # Release only on actual worker completion, never request cancellation.
        future.add_done_callback(self._finished)
        wrapped = asyncio.wrap_future(future)
        # Retrieve detached failures too if the request stops awaiting its job.
        wrapped.add_done_callback(lambda f: f.exception() if not f.cancelled() else None)
        result = await asyncio.shield(wrapped)
        accepted = completion.get()
        if job_id and accepted is not None:
            accepted.append(job_id)
        return result

    async def shutdown(self):
        with self._lock:
            self._closed = True
        # Keep the live loop responsive while the bounded active job finishes.
        try:
            await asyncio.to_thread(self._preflight_pool.shutdown, wait=True, cancel_futures=True)
        finally:
            await asyncio.to_thread(self._pool.shutdown, wait=True, cancel_futures=True)
