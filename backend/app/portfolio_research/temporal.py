"""Defined hypothetical clocks, never inferred real exchange synchronization."""
from datetime import timedelta
from decimal import localcontext

from app.simulation.scenarios import DEFAULT_START
from .models import (MarketAccountingEvidence, MarketObservationClock,
    PortfolioMarketReceipt, PortfolioTemporalReport, sealed)


def modeled_frame_time(start_at, index, interval_seconds=1):
    """Return the timestamp for a zero-based modeled frame."""
    return start_at + timedelta(seconds=index * interval_seconds)


def observation_clocks(receipts, evidence):
    receipts = tuple(PortfolioMarketReceipt.model_validate(r) for r in receipts)
    evidence = tuple(MarketAccountingEvidence.model_validate(e) for e in evidence)
    if tuple(e.market for e in evidence) != tuple(r.market for r in receipts):
        raise ValueError("native timeline market set or order mismatch")
    clocks = []
    for r, e in zip(receipts, evidence):
        if e.market_receipt_fingerprint != r.receipt_fingerprint:
            raise ValueError("native timeline substituted receipt")
        n = r.metrics.frame_count
        simulation = r.provenance.captured.inputs().simulation
        expected = min(n, simulation.trace_max_points) if simulation.record_trace else 0
        points = e.observations
        # Recheck financial projection identity at consumption, too. Matching
        # synthetic clocks cannot make another market's observations eligible.
        with localcontext() as ctx:
            ctx.prec = 28  # The native accounting convention, not interpolation.
            ctx.rounding = "ROUND_HALF_EVEN"
            if any(p.equity_quote != r.vault.initial_equity_quote + p.session_pnl_quote
                   for p in points):
                raise ValueError("native timeline accounting substitution")
        if points and (points[-1].equity_quote != r.vault.equity_quote or
                points[-1].session_pnl_quote != r.vault.net_pnl_quote or
                points[-1].position_base != r.vault.position_base or
                points[-1].mark_price_quote != r.vault.mark_price):
            raise ValueError("native timeline endpoint substitution")
        # The existing scenario generator uses sequences 1..n, DEFAULT_START,
        # one-second intervals, no resets. Validate that exact contract, including
        # retained suffixes. Equal terminal timestamps alone are insufficient.
        valid = (len(points) == expected and all(
            p.sequence == n - len(points) + i + 1 and
            p.timestamp == modeled_frame_time(DEFAULT_START, p.sequence - 1)
            for i, p in enumerate(points)))
        end = r.market_assumptions.representative_frame_timestamp
        valid = valid and end == modeled_frame_time(DEFAULT_START, n - 1)
        clocks.append(sealed(MarketObservationClock, market=r.market,
            market_receipt_fingerprint=r.receipt_fingerprint,
            native_evidence_fingerprint=e.evidence_fingerprint,
            scenario=r.provenance.requested_scenario, engine_version=r.provenance.engine_version, frames=n,
            expected_retained=expected, retained=len(points), start_at=DEFAULT_START,
            final_at=end, complete=valid and len(points) == n, valid=valid))
    return tuple(clocks)


def classify_clocks(clocks):
    clocks = tuple(MarketObservationClock.model_validate(c) for c in clocks)
    if not clocks or len({c.market for c in clocks}) != len(clocks):
        raise ValueError("unique selected market clocks required")
    if any(not c.valid for c in clocks):
        classification, reason = "UNAVAILABLE", "MISSING_OR_INVALID_NATIVE_TIMELINE"
    elif len({(c.clock, c.engine_version, c.scenario, c.frames, c.start_at, c.final_at) for c in clocks}) != 1:
        classification, reason = "INCOMPARABLE", "ENGINE_SCENARIO_OR_OBSERVATION_WINDOW_MISMATCH"
    elif all(c.complete for c in clocks):
        classification, reason = "MODELED_ALIGNED", "COMPLETE_COMMON_HYPOTHETICAL_SCENARIO_CLOCK"
    else:
        classification, reason = "FINAL_ONLY", "INDEPENDENT_ENDPOINTS_ONLY_RETAINED_HISTORY_INCOMPLETE"
    return sealed(PortfolioTemporalReport, classification=classification,
                  clocks=clocks, reasons=(reason,))


def evaluate_temporal(receipts, evidence):
    return classify_clocks(observation_clocks(receipts, evidence))
