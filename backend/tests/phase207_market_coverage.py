"""Bounded Phase 20 coverage probe. Run explicitly from backend; see --help."""
from argparse import ArgumentParser, ArgumentTypeError
import asyncio
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import signal
from threading import Lock
from time import monotonic
from types import SimpleNamespace
from typing import get_args

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.amm.asset_policy import CONTROL_FIELDS
from app.amm.asset_policy_contracts import AssetFamily
from app.amm.models import AmmModel
from app.api.market_universe import router
from app.market_data.market_capabilities import evaluate_market_capability
from app.market_data.market_summaries import MarketSummaryObservations
from app.market_data.market_universe_discovery import MarketUniverseDiscovery
from app.market_data.market_universe_scopes import MAX_PAGE_SIZE
from app.market_data.provider_budget import HyperliquidBudget, ProviderAdmissionError, WEIGHTS
from app.simulation.asset_presets import AssetPresetRequest
from app.simulation.executor import SimulationExecutor
from app.strategy.models import StrategyConfig

PAPER = "/generalized-paper"
CAPITAL = "20000"
MINIMUM = "10"
CURVES = tuple(curve.value for curve in AmmModel)
STALE = {"GENERATION_EXPIRED", "SCOPED_GENERATION_STALE", "METADATA_STALE", "RISK_SOURCE_STALE"}
UNAVAILABLE = {"TIMEOUT", "UPSTREAM_ERROR", "FORBIDDEN", "RATE_LIMITED", "BUSY", "CAPACITY",
               "NAMESPACE_UNAVAILABLE", "PAPER_WORKER_BUSY", "PROVIDER_ERROR", "RISK_SOURCE_UNAVAILABLE",
               "METADATA_UNAVAILABLE", "CLOSED", "NETWORK_ERROR", "CATALOG_CAPACITY", "MISSING_METADATA"}
UNSUPPORTED = {"UNSUPPORTED_METADATA", "UNSUPPORTED_INSTRUMENT_PAYOFF", "PRECISION_UNSUPPORTED",
               "RISK_SOURCE_UNSUPPORTED", "RISK_MARGIN_MODE_UNSUPPORTED", "RISK_UNIT_MISMATCH",
               "FUNDING_MODEL_UNSUPPORTED"}
LIMITATIONS = (
    "Independent, non-atomic scope receipts; expired evidence is historical only.",
    "Anonymous context positions do not prove the identity of each provider row.",
    "Public marks and indicative book values carry no execution guarantee.",
    "Delisted means provider-reported delisted. A listed row does not attest active trading.",
    "Declared research assumptions, labels and outcomes apply only to the selected scenario and curve.",
)


def utc_now():
    return datetime.now(timezone.utc)


def dump(value):
    return value.model_dump(mode="json") if value is not None else None


def outcome(reason, *, default="REJECTED"):
    status = ("STALE" if reason in STALE else "UNAVAILABLE" if reason in UNAVAILABLE else
              "UNSUPPORTED" if reason in UNSUPPORTED else default)
    return {"status": status, "reason": reason}


class ProbeBudget(HyperliquidBudget):
    """Apply total run bounds at the existing budget's actual send boundary."""

    def __init__(self, args):
        super().__init__(ceiling=args.weight_limit)
        self.deadline = monotonic() + args.seconds
        self.max_requests = args.request_limit
        self.max_weight = args.total_weight_limit
        self.sent = Counter()
        self.total_weight = 0
        self.stop_reason = None
        self._limits_lock = Lock()

    def rate_limited(self, retry_after=None):
        with self._limits_lock:
            self.stop_reason = "RATE_LIMITED"
        super().rate_limited(retry_after)

    def request(self, owner, operation, deadline, send, *, cancel=None):
        def check_limit():
            if not self.stop_reason:
                if sum(self.sent.values()) >= self.max_requests:
                    self.stop_reason = "REQUEST_LIMIT"
                elif self.total_weight + WEIGHTS[operation] > self.max_weight:
                    self.stop_reason = "TOTAL_WEIGHT_LIMIT"
            if self.stop_reason:
                raise ProviderAdmissionError("RATE_LIMITED")

        def bounded_send(remaining):
            with self._limits_lock:
                check_limit()
                self.sent[owner, operation] += 1
                self.total_weight += WEIGHTS[operation]
            return send(remaining)

        # Refuse a depleted probe before it enters the rolling budget as well.
        with self._limits_lock:
            check_limit()
        return super().request(owner, operation, min(deadline, self.deadline), bounded_send, cancel=cancel)

    def report(self):
        metrics = self.metrics()
        counts = metrics.pop("counts")
        return metrics | {
            "actual_requests": sum(self.sent.values()), "total_send_weight": self.total_weight,
            "stop_reason": self.stop_reason,
            "requests_by_owner_and_endpoint": {"/".join(key): n for key, n in sorted(self.sent.items())},
            "budget_metrics": {"/".join(key): n for key, n in sorted(counts.items())},
        }


def fixture_transport(budget):
    from test_phase181_market_discovery import meta, row
    from test_phase183b_market_risk_metadata import market_wire, spot_wire
    from test_phase186h_market_summaries import SummaryProvider

    provider = SummaryProvider()
    provider.markets[""] = meta(row("BTC", 5), row("OLD", isDelisted=True), row("PAUSED", isPaused=True))
    provider.markets["xyz"] = market_wire("xyz", coin="xyz:AAA", mode="noCross")

    def fetch(method, dex):
        if method == "spotMeta":
            return spot_wire()
        if method == "l2Book":
            return {"coin": dex, "time": int(utc_now().timestamp() * 1000), "levels": [
                [{"px": "99", "sz": "2", "n": 1}], [{"px": "101", "sz": "3", "n": 1}],
            ]}
        return provider(method, dex, budget.deadline)

    def owner_client(owner):
        def request(method, dex, deadline):
            return budget.request(owner, method, deadline, lambda _: fetch(method, dex))
        return request

    return owner_client


@dataclass(frozen=True)
class Instrument:
    coin: str
    family: str
    reference: str


def per_instrument(value):
    coin, divider, assumptions = value.partition("=")
    family, comma, reference = assumptions.partition(",")
    if not divider or not coin or not comma or family not in get_args(AssetFamily):
        raise ArgumentTypeError("use SOURCE_COIN=FAMILY,REFERENCE")
    try:
        AssetPresetRequest(family=family, amm_model=CURVES[0], simulated_reference_price=reference,
                           minimum_order_notional=MINIMUM, capital_quote=CAPITAL)
    except ValidationError as exc:
        raise ArgumentTypeError("invalid preset reference price") from exc
    return Instrument(coin, family, reference)


def bounded(low, high):
    def parse(value):
        try:
            result = int(value)
        except ValueError as exc:
            raise ArgumentTypeError("provide an integer") from exc
        if not low <= result <= high:
            raise ArgumentTypeError(f"choose a value from {low} to {high}")
        return result
    return parse


def options(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--network", choices=("fixture", "mainnet", "testnet"), default="fixture")
    namespace = parser.add_mutually_exclusive_group()
    namespace.add_argument("--namespace", action="append", help="Exact DEX label or CORE. Repeat to select multiple.")
    namespace.add_argument("--all-namespaces", action="store_true", help="Visit inventory order up to the configured cap.")
    parser.add_argument("--namespace-limit", type=bounded(1, 512), default=8)
    parser.add_argument("--instrument", action="append", type=per_instrument, default=[],
                        help="Exact SOURCE_COIN=FAMILY,REFERENCE. Repeat for multiple explicit PAPER scenarios.")
    parser.add_argument("--sample-size", type=bounded(0, 64), default=2,
                        help="Global market sample. Explicit coins first within a scope, otherwise first listed index.")
    parser.add_argument("--scenario-limit", type=bounded(0, 128), default=4,
                        help="Maximum curve/risk scenario attempts across the entire run.")
    parser.add_argument("--request-limit", type=bounded(1, 512), default=24)
    parser.add_argument("--weight-limit", type=bounded(60, 900), default=300, help="Rolling 60-second weight ceiling.")
    parser.add_argument("--total-weight-limit", type=bounded(20, 3600), default=300)
    parser.add_argument("--seconds", type=bounded(1, 600), default=45, help="Acquisition/work deadline in seconds.")
    parser.add_argument("--source-risk", action="store_true", help="Also attempt qualified source-constrained risk.")
    parser.add_argument("--hypothetical-risk", action="store_true", help="Use declared hypothetical margin fractions.")
    parser.add_argument("--repeat-observations", action="store_true", help="Repeat selected observations once without refresh.")
    parser.add_argument("--output", required=True, type=Path, help="JSON coverage report path.")
    parser.add_argument("--market-rows", type=Path, help="Optional incremental JSONL with every returned qualified record.")
    args = parser.parse_args(argv)
    if len({instrument.coin for instrument in args.instrument}) != len(args.instrument):
        parser.error("select each exact instrument at most once")
    if args.market_rows is not None and args.market_rows.resolve() == args.output.resolve():
        parser.error("coverage report and incremental rows need separate paths")
    return args


def api_error(response):
    data = response.json()
    reason = data.get("reason") or data.get("detail")
    if not isinstance(reason, str):
        reason = f"HTTP_{response.status_code}"
    return outcome(reason)


async def inventory(discovery):
    entries = []
    page = await discovery.namespace_inventory(network=discovery.network, page_size=MAX_PAGE_SIZE)
    first = page
    while True:
        entries.extend(page.records)
        if not page.next_cursor:
            break
        page = await discovery.namespace_inventory(network=discovery.network, page_size=MAX_PAGE_SIZE,
                                                   cursor=page.next_cursor,
                                                   expected_generation_id=first.generation.generation_id)
    return {
        "status": page.status, "error": page.error, "generation": dump(first.generation),
        "provider_entries": (len(entries) + first.inventory_issues.malformed + first.inventory_issues.duplicate
                             if first.generation and page.error is None else None),
        "known_total": first.total_count, "inventory_issues": dump(first.inventory_issues),
        "valid_identities": sum(entry.status == "AWAITING_QUALIFICATION" for entry in entries),
        "conflicting_identities": sum(entry.status == "CONFLICT" for entry in entries),
        "entries": [dump(entry) for entry in entries],
    }, entries, first.generation


async def collect_scope(discovery, dex, inventory_generation):
    inputs = dict(network=discovery.network, dex=dex, inventory_generation_id=inventory_generation.generation_id,
                  page_size=MAX_PAGE_SIZE)
    page = await discovery.market_page(**inputs)
    first = page
    seen = {}
    while True:
        for row in page.records:
            identity = row.metadata.identity.stable_key
            if identity in seen:
                raise ValueError(f"duplicate scoped identity {identity}")
            seen[identity] = row
        if not page.next_cursor:
            break
        page = await discovery.market_page(**inputs, cursor=page.next_cursor,
                                           expected_generation_id=first.generation.generation_id)
    return first, page, seen.values()


def market_row(record, capability):
    metadata = record.metadata
    readiness = capability.readiness
    paper = capability.decisions["PAPER_ELIGIBLE"]
    return {
        "canonical_identity": metadata.identity.stable_key, "identity": dump(metadata.identity),
        "source_coin": metadata.source_coin, "provider_index": metadata.universe_index,
        "listing": readiness.listing, "trading_state": readiness.trading_state,
        "metadata_status": readiness.metadata, "metadata_fingerprint": capability.metadata_fingerprint,
        "namespace_source_fingerprint": capability.source_fingerprint, "generation": capability.generation_id,
        "metadata_observed_at": metadata.observed_at.isoformat(), "size_decimals": metadata.sz_decimals,
        "precision": readiness.precision, "payoff": record.research_payoff,
        "paper_candidate": paper.reason == "SCENARIO_REQUIRED", "paper_candidate_reason": paper.reason,
        "collateral": readiness.collateral, "margin": readiness.margin, "reference_units": readiness.reference_units,
        "capability_decisions": {key: {"status": decision.status, "reason": decision.reason}
                                 for key, decision in capability.decisions.items()},
    }


async def observe(client, row, repeat, budget):
    selection = {"dex": row["identity"]["dex"], "instrument_name": row["identity"]["instrument_name"],
                 "generation_id": row["generation"], "metadata_fingerprint": row["metadata_fingerprint"]}
    url = "/market-universe/scoped-observations"
    body = {"network": row["identity"]["network"], "selections": [selection], "include_book": True}
    response = await client.post(url, json=body)
    if not response.is_success:
        return api_error(response)
    data = response.json()["results"][0]
    decision = data["capability"]["decisions"]["OBSERVED"]
    row["capability_decisions"]["OBSERVED"] = {key: decision[key] for key in ("status", "reason")}
    status = "PASS" if decision["status"] == "AVAILABLE" else decision["status"]
    context, book = data["context"], data["book"]
    result = {"status": status, "reason": decision["reason"], "context": context, "book": book}
    if repeat and not budget.stop_reason:
        before = sum(budget.sent.values())
        second = await client.post(url, json=body)
        result["repeat"] = {"http_status": second.status_code, "additional_requests": sum(budget.sent.values()) - before}
    return result


async def financial_profile(client, chosen):
    response = await client.post(f"{PAPER}/scoped-profile", json={
        "identity": chosen["identity"], "scoped_selection": chosen["scoped_selection"], "resolve_collateral": True,
    })
    if not response.is_success:
        return api_error(response), None
    profile = response.json()
    financial = profile["evidence"]["financial"]
    reason = profile["source_constraint_reason"]
    status = ({"status": "PASS", "reason": "SOURCE_POLICY_QUALIFIED"} if reason is None else outcome(reason))
    result = status | {
        "status_at_receipt": profile["risk_source_status"], "fingerprint": profile["financial_source_fingerprint"],
        "scoped_evidence_fingerprint": profile["scoped_evidence_fingerprint"],
        "valid_until": profile["evidence"]["valid_until"], "margin_modes": profile["source_margin_modes"],
        "readiness": profile["capability"]["readiness"],
    }
    if financial:
        result.update({key: financial[key] for key in ("collateral_status", "collateral_source", "margin_status", "margin",
                                                       "issues", "documented_units", "price_quote_unit", "settlement_unit")})
        collateral = financial["collateral"]
        if collateral:
            result["collateral"] = {key: collateral[key] for key in ("symbol", "index", "observed_at", "canonical")}
            return result, financial
    return result, None


def source_settings(profile, financial):
    from app.market_data.market_risk_metadata import MarketFinancialObservation

    validated = MarketFinancialObservation.model_validate_json(json.dumps(financial))
    return {"mode": "SOURCE_CONSTRAINED", "margin_mode": profile["margin_modes"][-1],
            "capital_paper_quote": CAPITAL, "leverage": "2", "valuation": {
                "collateral_unit": dump(validated.collateral.financial_unit()), "collateral_per_paper_quote": "1",
            }}


async def run_scenario(client, chosen, instrument, curve, risk):
    draft = {"amm_model": curve, "family": instrument.family, "classification_provenance": "OPERATOR_DECLARED_RESEARCH",
             "simulated_reference_price": instrument.reference, "minimum_order_notional": MINIMUM,
             "capital_quote": CAPITAL, "research_risk": risk}
    scenario = {"assumptions": draft, "preparation": {"status": "NOT_ATTEMPTED"},
                "admission": {"status": "NOT_ATTEMPTED"}, "simulation": {"status": "NOT_ATTEMPTED"}}
    assumptions = {key: draft[key] for key in ("simulated_reference_price", "minimum_order_notional")}
    response = await client.post(f"{PAPER}/preset", json=chosen | assumptions | {
        "family": instrument.family, "amm_model": curve, "capital_quote": CAPITAL,
    })
    if not response.is_success:
        scenario["preparation"] = {"stage": "PRESET"} | api_error(response)
        return scenario
    preset = response.json()
    controls = {field: preset["controls"][field] for field in CONTROL_FIELDS}
    scenario_inputs = {field: preset[field] for field in (
        "economics", "scoped_scenario", "synthetic_top_depth_quote", "scenario",
    )}
    draft.update(scenario_inputs, frames=40, trace_max_points=0, asset_controls=controls, preset_version=preset["version"])
    risk_input = {"research_risk": risk} if risk is not None else {}
    response = await client.post(f"{PAPER}/asset-policy/preview", json=chosen | assumptions | risk_input | {
        "family": instrument.family, "controls": controls,
    })
    if not response.is_success:
        scenario["preparation"] = {"stage": "POLICY_PREVIEW"} | api_error(response)
        return scenario
    scenario["preparation"] = {"status": "PASS"}
    proposal = chosen | assumptions | scenario_inputs | risk_input | {
        "frames": draft["frames"], "trace_max_points": draft["trace_max_points"],
        "asset_amm_policy": response.json()["policy"],
    }
    response = await client.post(f"{PAPER}/eligibility", json=proposal)
    body = response.json()
    if not response.is_success or body["status"] != "ELIGIBLE":
        scenario["admission"] = api_error(response)
        return scenario
    scenario["admission"] = {"status": "PASS", "reason": body["reason"], "binding": body["binding"]}
    response = await client.post(f"{PAPER}/run", json=proposal | {"expected": body["binding"]})
    if not response.is_success:
        scenario["simulation"] = api_error(response)
    else:
        data = response.json()
        risk_result = data.get("research_risk")
        scenario["simulation"] = {"status": "PASS", "result_fingerprint": data["result_fingerprint"],
                                  "risk_outcome": ({
                                      "final_snapshot_status": risk_result["final_snapshot_status"],
                                      "frame_states": dict(Counter(frame["state"] for frame in risk_result["frames"])),
                                  } if risk_result else None)}
    return scenario


async def sample_market(client, row, instrument, args, budget, report):
    row["observation"] = await observe(client, row, args.repeat_observations, budget)
    chosen = {"profile_version": "phase182-v1", "identity": row["identity"], "scoped_selection": {
        "generation_id": row["generation"], "metadata_fingerprint": row["metadata_fingerprint"],
    }}
    row["scenarios"] = []
    if budget.stop_reason:
        return
    profile, financial = await financial_profile(client, chosen)
    row["financial_check"] = profile
    if instrument is None:
        return
    hypothetical = {"mode": "HYPOTHETICAL", "margin_mode": "ISOLATED", "capital_paper_quote": CAPITAL,
                    "initial_margin_fraction": "0.2", "maintenance_margin_fraction": "0.1"}
    settings = [hypothetical if args.hypothetical_risk else None]
    if args.source_risk:
        if profile["status"] == "PASS" and financial:
            row["source_risk_preparation"] = {"status": "PASS", "reason": profile["reason"]}
            settings.append(source_settings(profile, financial))
        else:
            row["source_risk_preparation"] = {"status": "BLOCKED", "reason": profile["reason"]}
    for risk in settings:
        for curve in CURVES:
            if report["scenario_attempts"] >= args.scenario_limit or budget.stop_reason:
                return
            report["scenario_attempts"] += 1
            scenario = await run_scenario(client, chosen, instrument, curve, risk)
            row["scenarios"].append(scenario)


async def crawl(args, discovery, client, budget, report, row_output):
    default_names = ("CORE", "xyz") if args.network == "fixture" else ("CORE",)
    names = {"" if name == "CORE" else name for name in (args.namespace or default_names)}
    instruments = {entry.coin: entry for entry in args.instrument}
    if args.network == "fixture" and not instruments:
        instruments = {entry.coin: entry for entry in (Instrument("BTC", "CRYPTO", "100"),
                                                       Instrument("xyz:AAA", "COMMODITY", "100"))}
    sample_status = {coin: {"status": "NOT_ATTEMPTED", "reason": "SCOPE_NOT_TRAVERSED"} for coin in instruments}
    report["selection"] = {"namespace_mode": "ALL_BOUNDED" if args.all_namespaces else "SELECTED",
                           "requested_namespaces": sorted(names) if not args.all_namespaces else None,
                           "instruments": [vars(entry) for entry in instruments.values()],
                           "instrument_sample_status": sample_status,
                           "observation_selection": "EXACT_COINS" if instruments else "FIRST_LISTED_PROVIDER_INDEX"}
    report["inventory"], inventory_entries, generation = await inventory(discovery)
    if generation is None:
        return
    if not args.all_namespaces:
        report["selection"]["missing_requested_namespaces"] = sorted(names - {e.dex for e in inventory_entries})
    scopes = report["scopes"]
    for entry in inventory_entries:
        scopes.append({"dex": entry.dex, "inventory_index": entry.provider_index, "attempted": False,
                       "status": "NOT_ATTEMPTED", "reason": "OUTSIDE_SELECTION"})
    attempts = 0
    for entry, scope in zip(inventory_entries, scopes, strict=True):
        await asyncio.sleep(0)
        if entry.status == "CONFLICT":
            scope.update(status="REJECTED", reason="NAMESPACE_CONFLICT")
            continue
        if not args.all_namespaces and entry.dex not in names:
            continue
        if attempts >= args.namespace_limit or budget.stop_reason:
            scope["reason"] = budget.stop_reason or "NAMESPACE_LIMIT"
            continue
        attempts += 1
        scope.update(attempted=True, status="UNAVAILABLE", reason="INCOMPLETE_ACQUISITION")
        first, last, records = await collect_scope(discovery, entry.dex, generation)
        scope["generation"] = dump(first.generation)
        scope["known_instrument_total"] = first.total_count
        if last.error:
            scope.update(outcome(last.error))
        else:
            scope.update(status="PASS", reason="QUALIFIED_NAMESPACE")
        for coin in instruments:
            if coin.rpartition(":")[0] == entry.dex:
                sample_status[coin] = (outcome(last.error) if last.error else
                                       {"status": "UNAVAILABLE", "reason": "MARKET_NOT_FOUND"})
        stats = Counter()
        reasons = Counter()
        selected = []
        evaluated = discovery.paper_evaluated_at()
        for record in records:
            capability = evaluate_market_capability(record, first.generation, evaluated_at=evaluated,
                                                    max_age_seconds=discovery.metadata_max_age_seconds)
            row = market_row(record, capability)
            stats["discovered"] += 1
            stats[row["listing"].lower()] += 1
            stats[f"trading_{row['trading_state'].lower()}"] += 1
            stats["qualified_metadata"] += row["metadata_status"] == "QUALIFIED"
            stats["listed_qualified_metadata"] += row["listing"] == "LISTED" and row["metadata_status"] == "QUALIFIED"
            stats["unsupported_payoff"] += row["payoff"] == "UNSUPPORTED"
            stats["paper_candidates"] += row["paper_candidate"]
            if not row["paper_candidate"]:
                reasons[row["paper_candidate_reason"]] += 1
            if row_output is not None:
                row_output.write(json.dumps(row, sort_keys=True) + "\n")
            if row["source_coin"] in instruments or (not instruments and row["listing"] == "LISTED"):
                selected.append(row)
                if row["source_coin"] in sample_status:
                    sample_status[row["source_coin"]] = {"status": "NOT_ATTEMPTED", "reason": "SAMPLE_LIMIT"}
        if row_output is not None:
            row_output.flush()
        scope["counts"], scope["candidate_reasons"] = dict(stats), dict(reasons)
        by_index = sorted(selected, key=lambda row: row["provider_index"])
        for row in by_index[:max(0, args.sample_size - len(report["samples"]))]:
            if budget.stop_reason:
                break
            report["samples"].append(row)
            if row["source_coin"] in sample_status:
                sample_status[row["source_coin"]] = {"status": "PASS", "reason": "SAMPLED"}
            await sample_market(client, row, instruments.get(row["source_coin"]), args, budget, report)


def summarize(report):
    scopes = report["scopes"]
    samples = report["samples"]
    counts = Counter()
    decisions = Counter()
    for scope in scopes:
        counts.update(scope.get("counts", {}))
        decisions.update({f"namespace/{scope['status']}/{scope['reason']}": 1})
        decisions.update({f"candidate/{reason}": n for reason, n in scope.get("candidate_reasons", {}).items()})
    qualified = sum(scope["status"] == "PASS" for scope in scopes)
    attempted = sum(scope["attempted"] for scope in scopes)
    observations = [row["observation"] for row in samples if "observation" in row]
    financial = [row["financial_check"] for row in samples if "financial_check" in row]
    scenarios = [case for row in samples for case in row.get("scenarios", ())]
    for stage, outcomes in [("observation", observations), ("financial", financial), *(
            (stage, [case[stage] for case in scenarios]) for stage in ("preparation", "admission", "simulation"))]:
        decisions.update(f"{stage}/{item['status']}/{item.get('reason', '')}" for item in outcomes)
    def metric(numerator, denominator, scope):
        return {"numerator": numerator, "denominator": denominator, "scope": scope,
                "network": report["network"], "window": [report["started_at"], report["ended_at"]],
                "percent": round(100 * numerator / denominator, 4) if denominator else None}

    def result(items, stage, scope):
        evaluated = [item[stage] for item in items if item[stage]["status"] != "NOT_ATTEMPTED"]
        return metric(sum(item["status"] == "PASS" for item in evaluated), len(evaluated), scope)

    inv = report.get("inventory", {})
    known_total = inv.get("known_total")
    total_instruments = (sum(scope["known_instrument_total"] for scope in scopes)
                         if known_total is not None and qualified == known_total else None)
    both = passes = 0
    for row in samples:
        # Only matched hypothetical inputs and curves are combinable. Source-constrained runs are counted separately.
        executed = {case["assumptions"]["amm_model"]: case["simulation"]["status"] for case in row.get("scenarios", ())
                    if (case["assumptions"]["research_risk"] or {}).get("mode") != "SOURCE_CONSTRAINED"
                    and case["simulation"]["status"] != "NOT_ATTEMPTED"}
        if set(executed) == set(CURVES):
            both += 1
            passes += all(value == "PASS" for value in executed.values())
    sourced = [case for case in scenarios if (case["assumptions"]["research_risk"] or {}).get("mode") == "SOURCE_CONSTRAINED"]
    report["counts"] = dict(counts) | {
        "namespace_inventory_records": len(scopes), "namespace_attempted": attempted, "namespace_qualified": qualified,
        "namespace_rejected": sum(scope["status"] in {"REJECTED", "UNSUPPORTED"} for scope in scopes),
        "namespace_unavailable": sum(scope["status"] in {"UNAVAILABLE", "STALE"} for scope in scopes),
        "namespace_not_attempted": sum(scope["status"] == "NOT_ATTEMPTED" for scope in scopes),
        "market_samples": len(samples), "discovered_without_sample": counts["discovered"] - len(samples),
    }
    report["coverage"] = {
        "namespace_qualification": metric(qualified, known_total, "returned inventory with known total"),
        "namespace_qualification_among_attempted": metric(qualified, attempted, "attempted namespaces"),
        "instrument_discovery": metric(counts["discovered"], total_instruments, "all namespaces in complete inventory"),
        "listed_metadata_qualification": metric(counts["listed_qualified_metadata"], counts["listed"], "traversed listed rows"),
        "paper_candidate_readiness": metric(counts["paper_candidates"], counts["qualified_metadata"], "traversed qualified metadata"),
        "observations": metric(sum(item["status"] == "PASS" for item in observations), len(observations), "selected attempts"),
        "collateral_resolution": metric(sum(bool(item.get("collateral")) for item in financial), len(financial), "selected checks"),
        "margin_policy_support": metric(sum(item["status"] == "PASS" for item in financial), len(financial), "selected checks"),
        "scenario_admission": result(scenarios, "admission", "explicit admissions reached after preparation"),
        **{f"{curve.lower()}_completion": result([case for case in scenarios if case["assumptions"]["amm_model"] == curve],
                                                 "simulation", f"{curve} worker runs") for curve in CURVES},
        "both_curve_completion": metric(passes, both, "paired hypothetical worker runs"),
        "source_risk_completion": result(sourced, "simulation", "qualified source-constrained worker runs"),
        "source_risk_admission": result(sourced, "admission", "qualified source-constrained admissions"),
    }
    report["reason_distribution"] = dict(sorted(decisions.items()))


async def run(args):
    budget = ProbeBudget(args)
    network = "MAINNET" if args.network == "fixture" else args.network.upper()
    fixture = fixture_transport(budget) if args.network == "fixture" else None
    discovery = MarketUniverseDiscovery(enabled=True, network=network, budget=budget,
                                        client=fixture("discovery") if fixture else None)
    observations = MarketSummaryObservations(network, budget=budget, client=fixture("summary") if fixture else None)
    executor = SimulationExecutor()
    app = FastAPI()
    app.include_router(router)
    app.state.market_universe_discovery = discovery
    app.state.market_summary_observations = observations
    app.state.simulation_executor = executor
    app.state.runtime = SimpleNamespace(config=StrategyConfig(market="BTC"))
    report = {"schema": "phase207-v1", "network": network, "evidence_mode": args.network,
              "started_at": utc_now().isoformat(), "limitations": LIMITATIONS, "scopes": [], "samples": [],
              "scenario_attempts": 0, "stop_reason": None, "limits": {
                  "namespace_limit": args.namespace_limit, "sample_size": args.sample_size,
                  "scenario_limit": args.scenario_limit, "request_limit": args.request_limit,
                  "rolling_weight_limit": args.weight_limit, "total_weight_limit": args.total_weight_limit,
                  "seconds": args.seconds, "sequential_namespace_acquisitions": 1, "automatic_retries": 0,
              }}
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, task.cancel)
    row_output = args.market_rows.open("w") if args.market_rows else None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://coverage.local") as client:
            async with asyncio.timeout_at(budget.deadline):
                await crawl(args, discovery, client, budget, report, row_output)
    except TimeoutError:
        report["stop_reason"] = "DEADLINE"
    except asyncio.CancelledError:
        report["stop_reason"] = "CANCELLED"
    finally:
        # Close admission first and settle bounded in-flight owners before recording resources.
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(signum, lambda: None)
        report["ended_at"] = utc_now().isoformat()
        budget.close()
        await asyncio.gather(observations.close(), discovery.close(), executor.shutdown())
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.remove_signal_handler(signum)
        if row_output is not None:
            row_output.close()
    report["shutdown_at"] = utc_now().isoformat()
    report["provider"] = budget.report()
    report["stop_reason"] = report["stop_reason"] or budget.stop_reason
    summarize(report)
    return report


def main():
    args = options()
    report = asyncio.run(run(args))
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{report['network']} / {report['evidence_mode']} from {report['started_at']} through {report['ended_at']}")
    for key, coverage in report["coverage"].items():
        denominator = coverage["denominator"]
        print(f"  {key:<38} {coverage['numerator']}/{denominator if denominator is not None else 'unknown'}"
              f" ({coverage['scope']})")
    provider = report["provider"]
    print(f"  {provider['actual_requests']} requests, {provider['total_send_weight']} weight, "
          f"{provider['peak_rolling_weight']} peak rolling weight")
    if report["stop_reason"]:
        print(f"  Stopped by {report['stop_reason']}")
    print(f"Report saved to {args.output}")


if __name__ == "__main__":
    main()
