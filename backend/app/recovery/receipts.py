"""Operation-specific server acceptance. Historical validation never acquires data."""
from hashlib import sha256
import json
import re
from collections import Counter

from pydantic import TypeAdapter

from app.diagnostics import credential_field
from app.portfolio_research.aggregation import bounded_json
from app.portfolio_research.execution import GeneralizedPortfolioExecutionResult, GeneralizedPortfolioRunRequest
from app.portfolio_research.generalized_execution_models import AUTHORIZATION_WITNESS_VERSION
from app.portfolio_research.models import (
    PortfolioAnalysisRequest, PortfolioAnalysisResult, PortfolioExecutedResult,
    PortfolioResearchRunRequest, PortfolioStressRequest, PortfolioStressResult,
)
from app.portfolio_research.terminal_models import TerminalRequest, TerminalResult
from app.research_replay.comparison import CapturedScenarioResult, ScenarioInputCapture
from app.research_replay.contracts import HistoricalReplayRequest, HistoricalReplayResult
from app.research_replay.runner import canonical_json
from app.research_replay.transport import (
    MAX_RESPONSE_BYTES as COMPARISON_LIMIT, ScenarioHistoricalRequest, ScenarioHistoricalResponse,
)
from app.simulation.config import OptimizationObjectiveConfig
from app.strategy.models import StrategyConfig
from app.simulation.market_profiles import ResearchPerpMarketProfile
from app.simulation.engine import simulation_run_fingerprint
from app.simulation.generalized_market_profiles import (
    GeneralizedPaperResult, MAX_RESPONSE_BYTES, PaperProposal, PaperFingerprintBinding,
)
from app.simulation.models import OptimizationResult, SimulationResult, stable_fingerprint
from app.simulation.optimizer import StrategyOptimizer, _candidate_summary, candidate_ranking_key, score_metrics
from app.simulation.research_vault import ResearchComparisonResult, ResearchProposal, result_deltas
from app.simulation.service import SimulationService
from app.simulation.version import SIMULATION_ENGINE_VERSION

from .files import MAX_BODY, require

TYPED = {
    "run_portfolio_research": (PortfolioResearchRunRequest, PortfolioExecutedResult),
    "analyze_portfolio_research": (PortfolioAnalysisRequest, PortfolioAnalysisResult),
    "stress_portfolio_research": (PortfolioStressRequest, PortfolioStressResult),
    "terminal_portfolio_research": (TerminalRequest, TerminalResult),
    "replay_history": (HistoricalReplayRequest, HistoricalReplayResult),
    "compare_scenario_historical": (ScenarioHistoricalRequest, ScenarioHistoricalResponse),
}
PRIVATE = re.compile(r"(?i)(?:\b(?:https?|wss?|file)://|/(?:home|Users|root)/|\bbearer\s+|0x[0-9a-f]{64}\b)")
BOUND_PORTFOLIO_OPERATIONS = {"run_generalized_portfolio", "stress_generalized_portfolio"}


def public_evidence(value):
    if isinstance(value, dict):
        for key, item in value.items():
            require(not credential_field(key) and (key != "execution_eligible" or item is False))
            require(key != "authority" or item == "NONE")
            public_evidence(item)
    elif isinstance(value, list):
        for item in value:
            public_evidence(item)
    elif isinstance(value, str):
        require(not PRIVATE.search(value))


def capture(operation, inputs):
    # Never serialize storage locations, callables, raw provider inputs or compiled frames.
    if operation == "run_generalized_paper":
        keys = {"proposal", "expected", "network", "catalog_valid_until", "max_age_seconds"}
        require(inputs["metadata"].fingerprint() == inputs["expected"].metadata_fingerprint)
        if scope := inputs.get("scoped_evidence"):
            require(inputs["expected"].scoped_evidence_fingerprint == scope.fingerprint()
                    and inputs["metadata"] == scope.metadata
                    and inputs["max_age_seconds"] == scope.max_age_seconds
                    and inputs["network"] == scope.generation.network)
    elif operation in BOUND_PORTFOLIO_OPERATIONS:
        keys = {"request"}
    elif operation in TYPED:
        keys = {"request", "strategy", "agents", "risk", "market_profile"}
    else:
        keys = {"strategy", "agents", "risk", "market_profile", "scenario", "frames", "simulation",
                "research", "include_comparison_provenance", "baseline", "custom", "strategy_grid",
                "agent_grid", "training_scenarios", "validation_scenarios", "max_candidates", "top_n",
                "objective"}
    data = TypeAdapter(object).dump_python({k: v for k, v in inputs.items() if k in keys}, mode="json")
    if operation in BOUND_PORTFOLIO_OPERATIONS:
        data["authorization_witness_version"] = AUTHORIZATION_WITNESS_VERSION
    if operation == "optimize":
        StrategyOptimizer.enumerate_grid(data["strategy_grid"], data["agent_grid"], data["max_candidates"])
        for grid in (data["strategy_grid"], data["agent_grid"]):
            for values in grid.values():
                require(all(type(x) in (int, float, bool) or
                            (isinstance(x, str) and re.fullmatch(r"[-+0-9.eE]{1,64}|true|false", x))
                            for x in values))
    public_evidence(data)
    require(len(canonical_json(data)) <= 512 * 1024)
    return data


def request_digest(operation, data):
    return stable_fingerprint({"operation": operation, "engine": SIMULATION_ENGINE_VERSION, "inputs": data})


def parse(model, value):
    result = model.model_validate_json(canonical_json(value))
    # Also reject ignored fields, coercions, missing defaults and stale computed fields.
    require(canonical_json(result) == canonical_json(value))
    return result


def check_finance(result):
    vault = result.vault
    require(result.simulated and vault and vault.simulated and vault.mode == "PAPER"
            and result.accounting_fingerprint == vault.accounting_fingerprint
            and result.metrics.starting_equity == vault.initial_equity_quote
            and result.metrics.ending_equity == vault.equity_quote
            and result.metrics.session_pnl == vault.session_pnl_quote
            and result.engine_version == SIMULATION_ENGINE_VERSION)


def run_identity(item, inputs, simulation, strategy, agents, evidence=None):
    accounting = simulation.accounting.model_dump()
    accounting["paper_initial_equity_quote"] = simulation.initial_equity_quote
    require(item.run_fingerprint == simulation_run_fingerprint(
        dataset_fingerprint=item.dataset_fingerprint, strategy=strategy, agents=agents, risk=inputs.risk,
        accounting_config=type(simulation.accounting).model_validate(accounting),
        simulation_config=simulation, profile=inputs.market_profile, execution_evidence_keys=evidence))


def check_native(op, data, body):
    profile = (parse(ResearchPerpMarketProfile, data["market_profile"]) if data.get("market_profile") else None)
    strategy = SimulationService.research_strategy(parse(StrategyConfig, data["strategy"]), profile)
    inputs = ScenarioInputCapture.model_validate_json(canonical_json(dict(
        strategy=strategy.model_dump(mode="json"), agents=data["agents"], risk=data["risk"],
        simulation=data["simulation"], market_profile=data.get("market_profile"))))
    research = parse(ResearchProposal, data["research"]) if data.get("research") else None

    def scenario(result, proposal):
        check_finance(result)
        sim = proposal.config.to_simulation(inputs.simulation) if proposal else inputs.simulation
        require(result.scenario == data["scenario"] and result.metrics.frame_count == data["frames"]
                and result.strategy_fingerprint == stable_fingerprint(strategy)
                and result.market_profile_fingerprint == (profile.profile_fingerprint if profile else None)
                and result.research_configuration == (proposal.provenance() if proposal else None)
                and result.execution_assumptions_fingerprint == sim.execution.fingerprint
                and result.vault.market == strategy.market)
        run_identity(result, inputs, sim, strategy, inputs.agents)

    if op == "run_scenario":
        wrapped = data.get("include_comparison_provenance", False)
        value = parse(CapturedScenarioResult if wrapped else SimulationResult, body)
        result = value.result if wrapped else value
        scenario(result, research)
        return stable_fingerprint(result.model_dump(mode="json")), result.dataset_fingerprint
    if op == "compare_research_configs":
        value = parse(ResearchComparisonResult, body)
        old, new = value.baseline_result, value.custom_result
        for name, item in (("baseline", old), ("custom", new)):
            proposal = parse(ResearchProposal, data[name])
            scenario(item, proposal)
            require(getattr(value, name + "_config_fingerprint") == proposal.config.fingerprint()
                    and getattr(value, name + "_provenance") == proposal.provenance())
        require(value.simulated and value.scenario == data["scenario"] and value.frame_count == data["frames"]
                and old.dataset_fingerprint == new.dataset_fingerprint
                and value.comparison_deltas == result_deltas(old, new))
        return stable_fingerprint(body), old.dataset_fingerprint

    require(op == "optimize")
    value = parse(OptimizationResult, body)
    objective = parse(OptimizationObjectiveConfig, data["objective"])
    grid = StrategyOptimizer.enumerate_grid(data["strategy_grid"], data["agent_grid"], data["max_candidates"])
    require(value.simulated and value.engine_version == SIMULATION_ENGINE_VERSION
            and value.objective == data["objective"] and value.requested_candidate_count == len(grid)
            and value.candidate_count == len(value.ranked_candidates) == len(grid) - len(value.rejected_candidates)
            and value.research_configuration == (research.provenance() if research else None)
            and value.training_scenarios == data["training_scenarios"]
            and value.validation_scenarios == data["validation_scenarios"])
    reported = [(c.strategy_updates, c.agent_updates) for c in value.ranked_candidates]
    reported.extend((c["strategy_updates"], c["agent_updates"]) for c in value.rejected_candidates)
    require(Counter(map(canonical_json, reported)) == Counter(map(canonical_json, grid))
            and value.ranked_candidates == sorted(value.ranked_candidates, key=candidate_ranking_key))
    for index, candidate in enumerate([value.baseline, *value.ranked_candidates]):
        updates = candidate.strategy_updates, candidate.agent_updates
        require(updates in grid if index else updates == ({}, {}))
        selected = StrategyConfig.model_validate(strategy.model_dump() | updates[0])
        agents = type(inputs.agents).model_validate(inputs.agents.model_dump() | updates[1])
        require(candidate.configuration_fingerprint == stable_fingerprint({"strategy": selected, "agents": agents}))
        require([x.scenario for x in candidate.training] == value.training_scenarios)
        require([x.scenario for x in candidate.validation] ==
                (value.validation_scenarios if index <= data["top_n"] else []))
        for evaluations, aggregate, score in (
            (candidate.training, candidate.training_aggregate, candidate.training_score),
            (candidate.validation, candidate.validation_aggregate, candidate.validation_score),
        ):
            expected = _candidate_summary(evaluations) if evaluations else {}
            require(aggregate == expected and score == expected.get("mean_objective_score"))
        for item in candidate.training + candidate.validation:
            require(item.metrics.frame_count == data["frames"] and item.score == score_metrics(item.metrics, objective))
            run_identity(item, inputs, inputs.simulation, selected, agents)
    return stable_fingerprint(body), stable_fingerprint([value.training_dataset_fingerprints,
                                                        value.validation_dataset_fingerprints])


def check_historical_inputs(inputs, data, market):
    selected = inputs.market_profile
    require(selected and selected.market == market)
    expected = SimulationService.research_strategy(parse(StrategyConfig, data["strategy"]), selected)
    require(inputs.strategy == expected and inputs.agents.model_dump(mode="json") == data["agents"]
            and inputs.risk.model_dump(mode="json") == data["risk"])


def check_segments(value, data):
    # Revalidate archived source clocks, capital resets and engine bindings
    # from the receipt itself. No dataset catalog, provider or worker lookup.
    inputs = ScenarioInputCapture.model_validate_json(value.captured_configuration_json)
    check_historical_inputs(inputs, data, value.request.market)
    require(inputs.market_profile.sz_decimals == value.request.execution.size_decimals
            and inputs.simulation.execution == value.request.execution.paper
            and value.frame_count == sum(s.frame_count for s in value.segments)
            and value.provenance.gap_count == len(value.declared_gaps))
    for index, segment in enumerate(value.segments):
        result = SimulationResult.model_validate_json(segment.simulation_result_json)
        check_finance(result)
        require(segment.segment_index == index and result.vault.market == value.request.market
                and result.strategy_fingerprint == stable_fingerprint(inputs.strategy)
                and result.metrics.starting_equity == inputs.simulation.initial_equity_quote)
        evidence = None
        if inputs.simulation.execution.modeled:
            evidence = {frame.sequence: (stable_fingerprint(frame.book_observation),
                                         frame.book_observation.received_at) for frame in segment.frames}
        run_identity(result, inputs, inputs.simulation, inputs.strategy, inputs.agents, evidence)


def identities(op, data, body):
    if op == "stress_generalized_portfolio":
        from app.portfolio_research.generalized_stress import (
            GeneralizedPortfolioStressRequest, GeneralizedPortfolioStressResult,
        )
        require(set(data) == {"request", "authorization_witness_version"}
                and data["authorization_witness_version"] == AUTHORIZATION_WITNESS_VERSION)
        request = parse(GeneralizedPortfolioStressRequest, data["request"])
        value = parse(GeneralizedPortfolioStressResult, body)
        value.verify_request(request)
        value.bounded_json()
        return value.result_fingerprint, value.preview.binding.preview_fingerprint, None
    if op == "run_generalized_portfolio":
        require(set(data) == {"request"} or (
            set(data) == {"request", "authorization_witness_version"}
            and data["authorization_witness_version"] == AUTHORIZATION_WITNESS_VERSION
        ))
        request = parse(GeneralizedPortfolioRunRequest, data["request"])
        value = parse(GeneralizedPortfolioExecutionResult, body)
        request.verify_preview(value.preview)
        require(request.execution_assumptions == value.execution_assumptions
                and data.get("authorization_witness_version") == value.execution.authorization_witness_version)
        value.bounded_json()
        return value.result_fingerprint, value.preview.binding.preview_fingerprint, None
    if op == "run_generalized_paper":
        value = parse(GeneralizedPaperResult, body)
        check_finance(value.result)
        binding = parse(PaperFingerprintBinding, data["expected"])
        require(value.admission.binding == binding and value.proposal == parse(PaperProposal, data["proposal"])
                and value.admission.identity.network == data["network"]
                and len(value.model_dump_json().encode()) <= MAX_RESPONSE_BYTES)
        if scope := value.admission.scoped_evidence:
            require(set(data) == {"proposal", "expected", "network", "max_age_seconds"}
                    and scope.max_age_seconds == data["max_age_seconds"]
                    and scope.fingerprint() == binding.scoped_evidence_fingerprint)
        return value.result_fingerprint, binding.metadata_fingerprint, binding.catalog_fingerprint
    if op not in TYPED:
        return *check_native(op, data, body), None
    request_type, result_type = TYPED[op]
    request, value = parse(request_type, data["request"]), parse(result_type, body)
    if op in ("compare_scenario_historical", "replay_history"):
        source = request if op == "replay_history" else request.historical
        require(value.request == request and value.provenance.dataset_fingerprint == source.dataset_fingerprint)
        if op == "replay_history":
            check_segments(value, data)
            identity = value.result_fingerprint
        else:
            require(len(value.model_dump_json().encode()) <= COMPARISON_LIMIT)
            foundation = value.receipt.foundation
            for side in (foundation.scenario, foundation.historical):
                check_historical_inputs(side.captured.inputs(), data, side.market)
            require(foundation.scenario.captured.market_profile_fingerprint ==
                    data["market_profile"]["profile_fingerprint"])
            identity = value.receipt.receipt_fingerprint
        return identity, value.provenance.source_fingerprint, None

    bounded_json(value)
    if op in ("run_portfolio_research", "analyze_portfolio_research"):
        execution = value if op == "run_portfolio_research" else value.execution
        require(execution.config == request.config and execution.config_fingerprint == request.config_fingerprint)
        if op == "analyze_portfolio_research":
            require(value.risk.risk_configuration_fingerprint == stable_fingerprint(
                {"limits": request.config.risk_limits, "policy": request.risk_policy}))
    else:
        require(value.request_fingerprint == stable_fingerprint(request))
        if op == "terminal_portfolio_research":
            require(value.config_fingerprint == request.config_fingerprint and value.mode == request.mode)
        else:
            require(value.request == request)
    identity = value.bundle_fingerprint if op == "run_portfolio_research" else value.evidence_fingerprint
    return identity, request.config_fingerprint, None


def encode(job, data, result):
    body = result.model_dump(mode="json")
    raw = canonical_json({"version": 1, "job_id": job.job_id, "operation": job.operation,
                          "inputs": data, "result": body}).encode()
    require(len(raw) <= MAX_BODY)
    return raw


def verify(job, raw):
    envelope = json.loads(raw)
    require(set(envelope) == {"version", "job_id", "operation", "inputs", "result"}
            and type(envelope["version"]) is int and envelope["version"] == 1
            and envelope["job_id"] == job.job_id and envelope["operation"] == job.operation
            and canonical_json(envelope).encode() == raw)
    data, body = envelope["inputs"], envelope["result"]
    require(request_digest(job.operation, data) == job.request_fingerprint)
    public_evidence(envelope)
    result, source, catalog = identities(job.operation, data, body)
    digest = sha256(raw).hexdigest()
    # Only the portable request required by existing browser validators.
    view = {"result": body}
    if job.operation == "terminal_portfolio_research" or job.operation in BOUND_PORTFOLIO_OPERATIONS:
        view["request"] = data["request"]
    if job.operation == "run_generalized_paper":
        view["request"] = dict(proposal=data["proposal"], expected=data["expected"])
    return view, dict(receipt_id=digest, canonical_body_sha256=digest, receipt_size_bytes=len(raw),
                      result_fingerprint=result, source_fingerprint=source, catalog_fingerprint=catalog)
