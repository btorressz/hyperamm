"""Fixed-input Phase 21 acceptance through the existing PAPER worker and journal."""
import asyncio
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from pytest import MonkeyPatch

from app.api.portfolio_research import router
from app.amm.models import AmmModel
from app.portfolio_research import generalized_stress
from app.portfolio_research.generalized_authorization import verify_authorized_quote_witness
from app.portfolio_research.generalized_execution_models import PortfolioLegFrame
from app.recovery.journal import ResearchJournal
from phase207_scoped_compatibility import canonical, compatibility_fixture
from phase2101_portfolio_compatibility import prepared_draft
from phase212_portfolio_compatibility import PREFIX, run_input, submitted
from phase216_portfolio_acceptance import audit_execution

CORE_BTC = "HYPERLIQUID:MAINNET:CORE_PERP::BTC"
CORE_ETH = "HYPERLIQUID:MAINNET:CORE_PERP::ETH"
HIP_BTC = "HYPERLIQUID:MAINNET:HIP3_PERP:xyz:BTC"
MODELED = {"mode": "MODELED_CROSSING", "depth_sensitive": True, "max_fill_fraction": "0.5",
           "cancel_latency_ms": 3000}


async def acceptance_preview(fixture, *, compact=False, depleted=False):
    draft = await prepared_draft(fixture)
    frames = 12 if compact else 24
    draft["clock"].update(frame_count=frames, interval_seconds=1, valuation_stride_frames=1)
    start = datetime.fromisoformat(draft["clock"]["start_at"])
    rate, = draft["reporting"]["conversions"]
    anchors = (0, 3, 4, 5, 6, 7, 8, 11) if compact else (0, 4, 7, 8, 12, 16, 20, 23)
    draft["reporting"]["conversions"] = [
        rate | {"valuation_at": (start + timedelta(seconds=index)).isoformat()} for index in anchors
    ]
    draft["partitions"][0]["reservation_capacity"] = "5000"
    if compact:
        del draft["legs"][1], draft["allocations"][1]
    for index, leg in enumerate(draft["legs"]):
        assumptions = leg["assumptions"]
        assumptions.update(scenario="HIGH_VOLATILITY", movement_multiplier="3", funding_rate="0.0003",
                           trace_max_points=frames)
        assumptions["economics"]["funding_interval_seconds"] = (4, 4)[index] if compact else (4, 6, 8)[index]
        assumptions["controls"]["max_distance_bps"] = "25"
    if depleted:
        draft["allocations"][0]["amount"] = "6000"
        draft["partitions"][0]["reservation_capacity"] = "6000"
    else:
        draft["legs"][0]["assumptions"]["research_risk"] = {
            "mode": "HYPOTHETICAL", "margin_mode": "ISOLATED", "capital_paper_quote": "40000",
            "initial_margin_fraction": "0.2", "maintenance_margin_fraction": "0.1",
        }
        if not compact:
            draft["legs"][0]["assumptions"]["research_risk"]["stresses"] = [
                {"name": "loss_of_diagnostic_capital", "capital_reduction_bps": "10000", "fees_bps": "10000"},
            ]
    return (await submitted(fixture, "/preview", draft)).json()


def scenario_for(kind, frames):
    def shock(key, magnitude, **assumptions):
        return {"market_key": key, "magnitude": magnitude, **assumptions}

    scenario = {"scenario_type": kind, "onset_frame": frames // 3, "duration_frames": frames // 3}
    cases = {
        "CORRELATED_SELLOFF": {"instrument_shocks": [shock(CORE_BTC, "-0.11"), shock(HIP_BTC, "-0.09")]},
        "LEADER_TRANSMISSION": {"leader_market_key": CORE_BTC,
                                "instrument_shocks": [shock(CORE_BTC, "-0.08"), shock(HIP_BTC, "0.5", lag_frames=1)]},
        "PRICE_GAP": {"instrument_shocks": [shock(CORE_BTC, "0.4")]},
        "FUNDING_STRESS": {"instrument_shocks": [shock(CORE_BTC, "0.0009"), shock(HIP_BTC, "-0.0005")]
                                                + ([shock(CORE_ETH, "-0.0009")] if frames > 12 else [])},
        "ORACLE_DEGRADATION": {"instrument_shocks": [shock(HIP_BTC, "0.2")]},
        "LIQUIDITY_SHOCK": {"instrument_shocks": [shock(HIP_BTC, "0.3", spread_multiplier=2, max_book_levels=1)]},
        "DEX_DOWNTIME": {"namespace_shocks": [{"dex": "xyz"}]},
        "REFERENCE_SESSION_MISMATCH": {"instrument_shocks": [shock(HIP_BTC, "-0.12")]},
        "COLLATERAL_DEVALUATION": {"partition_shocks": [{"partition_id": "hip", "multiplier": "0.8"}],
                                   "recovery_profile": "LINEAR_TO_BASELINE"},
        "CONCENTRATION_STRESS": {"concentration_decline_fraction": "0.1"},
    }
    return scenario | cases[kind]


def stress_payload(preview, scenario, execution=MODELED):
    return {"portfolio": run_input(preview) | {"execution_assumptions": execution}, "scenario": scenario}


def event_counts(execution):
    orders = [order for leg in execution["legs"] for order in leg["simulation"]["orders"]]
    fills = [fill for leg in execution["legs"] for fill in leg["simulation"]["fills"]]
    decisions = Counter(decision["reason"] for frame in execution["frames"] for leg in frame["legs"]
                        for decision in leg["decisions"] if decision["reason"])
    return {
        "orders": len(orders), "fills": len(fills),
        "partial_orders": sum(0 < Fraction(row["filled_size"]) < Fraction(row["size"]) for row in orders),
        "liquidity": dict(Counter(row["liquidity"] for row in fills)),
        "restrictions": dict(decisions),
        "pending_cancellations": sum(len(leg["simulation"]["pending_cancellation_deadlines"])
                                     for leg in execution["legs"]),
    }


def comparable_metric_values(finance):
    values = {f"{basis}.{name}": row["exact_complete_total"]
              for basis in ("closing", "event_time") for name, row in finance[basis].items()}
    values.update({name: finance["risk"][name] for name in (
        "capital_utilization", "maximum_market_concentration", "maximum_dex_concentration",
        "maximum_collateral_concentration", "max_drawdown_fraction",
    )})
    values.update({name: finance[name] for name in (
        "orders", "fills", "local_restricted_frames", "portfolio_restricted_quotes",
    )})
    return values


def audit_comparison(result):
    baseline, stressed = (result[arm]["finance"] for arm in ("baseline", "stressed"))
    expected_left, expected_right = map(comparable_metric_values, (baseline, stressed))
    rows = {row["metric"]: row for row in result["comparison"]}
    assert len(rows) == len(result["comparison"]) and rows.keys() == expected_left.keys() == expected_right.keys()
    reporting = baseline["reporting_unit"] is not None and baseline["reporting_unit"] == stressed["reporting_unit"]
    for name, row in rows.items():
        left, right = expected_left[name], expected_right[name]
        comparable = (reporting or "." not in name) and left is not None and right is not None
        assert row["status"] == ("COMPARABLE" if comparable else "UNAVAILABLE")
        assert optional_fraction(row["baseline"]) == optional_fraction(left)
        assert optional_fraction(row["stressed"]) == optional_fraction(right)
        assert optional_fraction(row["difference"]) == (Fraction(right) - Fraction(left) if comparable else None)
    return rows


def optional_fraction(value):
    return None if value is None else Fraction(value)


def modeled_strength(scenario, elapsed):
    duration = scenario["duration_frames"]
    if not 0 <= elapsed < duration:
        return Fraction(0)
    if scenario["recovery_profile"] == "LINEAR_TO_BASELINE":
        return Fraction(duration - 1 - elapsed, duration - 1)
    return Fraction(1)


def reporting_rates(preview, frame, scenario=None):
    config = preview["config"]
    reporting = config["reporting"]
    rates = {}
    for part in config["partitions"]:
        key = part["partition_id"]
        rate = Fraction(1) if part["unit"] == reporting["reporting_unit"] else next((
            Fraction(row["target_units_per_source_unit"]) for row in reporting["conversions"]
            if row["source_unit"] == part["unit"] and row["valuation_at"] == frame["timestamp"]
        ), None)
        if scenario is not None and rate is not None:
            strength = modeled_strength(scenario, frame["sequence"] - 1 - scenario["onset_frame"])
            for shock in scenario["partition_shocks"]:
                if key == shock["partition_id"]:
                    # Declared multiplier crosses the 18-place, half-even boundary first.
                    multiplier = 1 + (Fraction(shock["multiplier"]) - 1) * strength
                    rate *= Fraction(round(multiplier * 10**18), 10**18)
        rates[key] = rate
    return rates


def valued(rates, balances):
    terms = []
    for identifier, balance in balances:
        if rates[identifier] is None:
            return None
        terms.append(rates[identifier] * Fraction(balance))
    return sum(terms, Fraction(0))


def audit_closing_valuation(preview, arm, scenario=None):
    execution, finance = arm["execution"], arm["finance"]
    first, *_, last = execution["frames"]
    native = execution["partitions"]
    opening_rates, base, closing_rates = (reporting_rates(preview, first), reporting_rates(preview, last),
                                          reporting_rates(preview, last, scenario))
    flows = {label: [(part["partition_id"], part[label]) for part in native]
             for label in ("initial_capital", "net_pnl", "equity")}
    opening = valued(opening_rates, flows["initial_capital"])
    initial, pnl, equity = (valued(closing_rates, flows[field]) for field in ("initial_capital", "net_pnl", "equity"))
    before = valued(base, flows["equity"])
    expected = {
        "opening_equity": opening, "initial_capital": initial, "net_pnl": pnl, "equity": equity,
        "opening_to_closing_initial_capital_revaluation": initial - opening if initial is not None and opening is not None else None,
        "collateral_valuation_effect": equity - before if equity is not None and before is not None else None,
    }
    for name, amount in expected.items():
        assert optional_fraction(finance["closing"][name]["exact_complete_total"]) == amount, name
    if equity is not None:
        assert equity == initial + pnl
    history = {row["timestamp"]: row for row in finance["collateral_valuation_history"]}
    if scenario is None or not scenario["partition_shocks"]:
        assert not history
    else:
        observed = [frame for frame in execution["frames"] if modeled_strength(
            scenario, frame["sequence"] - 1 - scenario["onset_frame"],
        )]
        assert list(history) == [frame["timestamp"] for frame in observed]
        for frame in observed:
            balances = [(row["partition_id"], row["equity"]) for row in frame["partitions"]]
            original = valued(reporting_rates(preview, frame), balances)
            stressed = valued(reporting_rates(preview, frame, scenario), balances)
            row = history[frame["timestamp"]]
            assert optional_fraction(row["unshocked_rate_equity"]) == original
            assert optional_fraction(row["stressed_rate_equity"]) == stressed
            assert optional_fraction(row["valuation_effect"]) == (stressed - original if stressed is not None else None)
    return {name: None if amount is None else str(amount) for name, amount in expected.items()}


def audit_shared_prefix(result):
    baseline, stressed = (result[arm]["execution"] for arm in ("baseline", "stressed"))
    onset = result["scenario"]["onset_frame"]
    assert result["pre_stress_frames"] == onset
    assert baseline["frames"][:onset] == stressed["frames"][:onset]
    until = baseline["frames"][onset - 1]["timestamp"]
    for left, right in zip(baseline["legs"], stressed["legs"], strict=True):
        assert left["identity"] == right["identity"]
        for field in ("fills", "accounting_ledger"):
            assert [row for row in left["simulation"][field] if row["timestamp"] <= until] == [
                row for row in right["simulation"][field] if row["timestamp"] <= until
            ]
    assert result["baseline"]["datasets"] != result["stressed"]["datasets"]


def audit_agents(result):
    roles = ("regime", "toxic_flow", "execution_quality", "liquidity_quality", "perp_crowding")
    agents = result["agents"]
    assert agents["authority"] == "NONE" and agents["affects_quotes"] is False
    for adviser, captured in zip(agents["advisers"], result["preview"]["legs"], strict=True):
        assert adviser["identity"] == captured["identity"]
        assert adviser["source_generation"] == captured["source"]["generation"]["generation_id"]
        assert adviser["market_eligibility"]["status"] == "READY"
        assert adviser["market_eligibility"]["operation"] == "DISCOVERY"
        assert (adviser["funding_basis_availability"], adviser["quote_economics_availability"]) == ("UNAVAILABLE", "UNSUPPORTED")
        for role in ("market_eligibility", "funding_basis", "quote_economics"):
            assert adviser[role]["affects_quotes"] is adviser[role]["can_override_risk"] is False

    for name in ("baseline", "stressed"):
        arm = result[name]["execution"]
        assert arm["authorization_witness_version"] == "phase212-authorization-witness-v1"
        table = arm["supervisor_recommendations"]
        for index, market in enumerate(agents[name]):
            assert market["identity"] == arm["legs"][index]["identity"]
            curve = AmmModel(arm["legs"][index]["amm_model"])
            rows = [frame["legs"][index] for frame in arm["frames"]]
            counts = {role: Counter() for role in roles}
            for frame, row in zip(arm["frames"], rows, strict=True):
                indexes = row["authorization_witness"]["agent_material"]["recommendation_indices"]
                assert len(set(indexes)) == len(roles)
                assert all(0 <= idx < len(table) for idx in indexes)
                for role, idx in zip(roles, indexes, strict=True):
                    assert table[idx]["agent"] == role.upper()
                    counts[role][table[idx]["state"]] += 1
                quote = row["quote_authorization"]
                reconstructed = verify_authorized_quote_witness(PortfolioLegFrame.model_validate(row), curve)
                wire = [{key: format(value, "f") if isinstance(value, Decimal) else value
                         for key, value in level.model_dump().items()} for level in reconstructed]
                assert sha256(canonical(wire)).hexdigest() == quote["quote_fingerprint"]
                assert len(reconstructed) == quote["authorized_quote_count"]
                assert quote["created_at"] == frame["timestamp"]
                assert quote["agent_fingerprint"] == row["agent_fingerprint"]
                assert quote["authorization_fingerprint"] == row["authorization_fingerprint"]
                if row["local_risk_state"] == "HALT":
                    assert not row["authorized_quotes"]
            assert {role["role"].lower(): role["states"] for role in market["roles"]} == counts
            assert market["latest_recommendation_timestamp"] == arm["frames"][-1]["timestamp"]
            assert market["latest_recommendation_indices"] == indexes
            assert market["latest_authority_fingerprint"] == rows[-1]["agent_fingerprint"]
            assert market["local_risk_states"] == Counter(row["local_risk_state"] for row in rows)
            assert market["portfolio_restrictions"] == Counter(
                decision["reason"] for row in rows for decision in row["decisions"] if decision["reason"]
            )
            shadow = market["shadow"]
            assert shadow["mode"] == "SHADOW" and shadow["status"] == "UNAVAILABLE" and shadow["affects_quotes"] is False
            assert shadow["model_sha256"] is shadow["bid_adverse_probability"] is shadow["ask_adverse_probability"] is None


def adverse_concentration_market(preview, execution, scenario):
    before = execution["frames"][scenario["onset_frame"] - 1]
    rates = reporting_rates(preview, before)
    candidates = []
    for spec, allocation, detail in zip(preview["config"]["legs"], preview["config"]["allocations"],
                                        before["legs"], strict=True):
        position = Fraction(detail["ending"]["position_base"])
        mark = Fraction(detail["ending"]["mark_quote"])
        rate = rates[allocation["partition_id"]]
        assert rate is not None, "concentration requires complete pre-onset reporting values"
        directed = Fraction(spec["assumptions"]["paper_quote_per_partition_unit"] or "1")
        native = Fraction(-(-abs(position * mark / directed * 10**18) // 1), 10**18)
        candidates.append((native * rate, detail["market_key"], position))
    largest, market, position = min(candidates, key=lambda row: (-row[0], row[1]))
    assert largest > 0
    return market, -1 if position > 0 else 1


def executable_price(amount, precision, *, ask=False):
    # Retain the larger of the venue decimal tick and five significant digits.
    # The fixture uses supported marks from 10 up to 1,000.
    assert 10 <= amount < 1000
    digits = 2 if amount >= 100 else 1
    tick = Fraction(10) ** max(precision - 6, digits - 4)
    ticks = -(-amount // tick) if ask else amount // tick
    return ticks * tick


def audit_transformed_datasets(result, runs):
    """Inspect the datasets consumed by the actual worker and check the shocks separately."""
    (before, before_closed), (after, after_closed) = runs
    scenario = result["scenario"]
    kind, first, duration = (scenario[name] for name in ("scenario_type", "onset_frame", "duration_frames"))
    assert not before_closed
    assert [row.dataset.fingerprint for row in before] == result["baseline"]["datasets"]
    assert [row.dataset.fingerprint for row in after] == result["stressed"]["datasets"]
    shocked = {row["market_key"]: row for row in scenario["instrument_shocks"]}
    if kind == "CONCENTRATION_STRESS":
        market, sign = adverse_concentration_market(result["preview"], result["baseline"]["execution"], scenario)
        shocked[market] = {"magnitude": sign * Fraction(scenario["concentration_decline_fraction"]), "lag_frames": 0}

    records = []
    for original, changed, spec in zip(before, after, result["preview"]["config"]["legs"], strict=True):
        market = original.dataset.market
        assert market == changed.dataset.market and original.dataset.fingerprint != changed.dataset.fingerprint
        assert original.dataset.frames[:first] == changed.dataset.frames[:first]
        outage = kind == "DEX_DOWNTIME" and spec["identity"]["dex"] in {row["dex"] for row in scenario["namespace_shocks"]}
        assert after_closed[market] == (frozenset(range(first + 1, first + duration + 1)) if outage else frozenset())
        shock = shocked.get(market)
        changed_frames = []
        for index, (pre, post) in enumerate(zip(original.dataset.frames, changed.dataset.frames, strict=True)):
            assert (pre.timestamp, pre.sequence) == (post.timestamp, post.sequence)
            strength = modeled_strength(scenario, index - first - shock["lag_frames"]) if shock else 0
            if not strength:
                assert pre == post
                continue
            delta = strength * Fraction(shock["magnitude"])
            if kind == "LEADER_TRANSMISSION" and market != scenario["leader_market_key"]:
                delta *= Fraction(shocked[scenario["leader_market_key"]]["magnitude"])
            precision = original.strategy.size_precision
            if kind in {"CORRELATED_SELLOFF", "LEADER_TRANSMISSION", "PRICE_GAP", "CONCENTRATION_STRESS", "LIQUIDITY_SHOCK"}:
                for side in ("bids", "asks"):
                    initial, final = getattr(pre.market.book, side), getattr(post.market.book, side)
                    price = Fraction(initial[0].price)
                    if kind == "LIQUIDITY_SHOCK":
                        midpoint = Fraction(pre.market.mid_price)
                        price = midpoint + (price - midpoint) * (1 + strength * (Fraction(shock["spread_multiplier"]) - 1))
                        size_tick = 10 ** precision
                        size = Fraction(initial[0].size) * (1 + strength * (Fraction(shock["magnitude"]) - 1))
                        assert Fraction(final[0].size) == Fraction(size * size_tick // 1, size_tick)
                        assert len(final) == shock["max_book_levels"]  # Matrix uses full-strength depth reduction.
                    else:
                        price *= 1 + delta
                        assert [row.size for row in initial] == [row.size for row in final]
                    assert Fraction(final[0].price) == executable_price(price, precision, ask=side == "asks")
                midpoint = Fraction(post.market.best_bid + post.market.best_ask) / 2
                assert Fraction(post.market.mid_price) == midpoint
                mark = Fraction(pre.perp_context.mark_price) * midpoint / Fraction(pre.market.mid_price)
                assert Fraction(post.perp_context.mark_price) == executable_price(mark, precision)
            elif kind == "FUNDING_STRESS":
                assert post.market == pre.market
                assert Fraction(post.perp_context.funding_rate) == Fraction(pre.perp_context.funding_rate) + delta
            elif kind == "ORACLE_DEGRADATION":
                assert post.market == pre.market and post.perp_context.mark_price == pre.perp_context.mark_price
                oracle = Fraction(pre.perp_context.oracle_price) * (1 + delta)
                assert Fraction(post.perp_context.oracle_price) == executable_price(oracle, precision)
            elif kind == "REFERENCE_SESSION_MISMATCH":
                assert post.market == pre.market and post.perp_context == pre.perp_context
                for source in ("redstone", "kraken", "coingecko"):
                    price = getattr(pre.reference_prices, source)
                    final = getattr(post.reference_prices, source)
                    assert (Fraction(final) if final is not None else None) == (
                        Fraction(price) * (1 + delta) if price is not None else None
                    )
            else:
                raise AssertionError(kind)
            changed_frames.append(post.sequence)
        records.append({"market_key": market, "changed_sequences": changed_frames, "downtime": sorted(after_closed[market])})
    return records


async def observed_stress(fixture, patch, preview, scenario, *, execution=MODELED):
    real_execute = generalized_stress.execute_generalized_portfolio
    real_admit = fixture.executor.execute
    admissions, runs = [], []

    async def observe_execution(engine, preview, compiled, **kwargs):
        runs.append((tuple(item for _, item in compiled), kwargs.get("unavailable_by_market", {})))
        return await real_execute(engine, preview, compiled, **kwargs)

    async def observe_admission(operation, **inputs):
        admissions.append(operation)
        return await real_admit(operation, **inputs)

    calls = tuple(fixture.provider.calls)
    with patch.context() as capture:
        capture.setattr(generalized_stress, "execute_generalized_portfolio", observe_execution)
        capture.setattr(fixture.executor, "execute", observe_admission)
        response = await submitted(fixture, "/stress", stress_payload(preview, scenario, execution))
    assert admissions == ["stress_generalized_portfolio"]
    assert tuple(fixture.provider.calls) == calls
    result = response.json()
    assert result["preview"] == preview and result["read_only"] and result["simulated"]
    assert result["authority"] == "NONE" and not result["execution_eligible"]
    audit_shared_prefix(result)
    transformed = audit_transformed_datasets(result, runs)
    return response.headers["X-Research-Job-Id"], result, transformed


def audit_downtime(result):
    scenario = result["scenario"]
    execution = result["stressed"]["execution"]
    onset = scenario["onset_frame"]
    resume = onset + scenario["duration_frames"]
    index = next(index for index, leg in enumerate(execution["legs"]) if leg["identity"]["dex"] == "xyz")
    frames = execution["frames"]
    before = frames[onset - 1]["legs"][index]["ending"]
    assert before["active_order_count"] > 0 and Fraction(before["reserved_quote_capital"]) > 0
    for frame in frames[onset:resume]:
        leg = frame["legs"][index]
        assert leg["local_risk_state"] == "HALT" and not leg["authorized_quotes"]
        assert all(leg["ending"][key] == before[key] for key in (
            "position_base", "fill_count", "submitted_order_count", "active_order_count", "reserved_quote_capital",
        ))
    # Funding keeps its modeled clock through suspended transmission and matching.
    funding = result["stressed"]["finance"]["markets"][index]["funding_events"]
    during_outage = [event for event in funding
                     if frames[onset]["timestamp"] <= event["timestamp"] <= frames[resume - 1]["timestamp"]]
    assert during_outage and any(Fraction(event["signed_payment_paper_quote"]) for event in during_outage)
    resumed = frames[resume]["legs"][index]
    assert resumed["ending"]["submitted_order_count"] >= before["submitted_order_count"]
    after = [frame["legs"][index] for frame in frames[resume:]]
    assert any(row["local_risk_state"] != "HALT" for row in after)
    assert any(any(row["ending"][key] != before[key] for key in ("active_order_count", "fill_count")) for row in after)


def arm_evidence(result, name):
    preview, arm = result["preview"], result[name]
    execution = arm["execution"]
    scenario = result["scenario"] if name == "stressed" else None
    expected = audit_execution(preview, execution, finance=arm["finance"])
    valuation = audit_closing_valuation(preview, arm, scenario)
    snapshot = execution["legs"][0]["research_risk"]["final_snapshot"]
    stressed_margin, = snapshot["stresses"]
    exposure = snapshot["exposure"]
    expected_cost = max(abs(Fraction(exposure[field])) for field in (
        "signed_base", "projected_long_base", "projected_short_base",
    )) * Fraction(exposure["mark_paper_quote_per_base"])
    observed = stressed_margin["margin"]
    assert Fraction(stressed_margin["costs_paper_quote"]) == expected_cost
    assert Fraction(observed["capital"]) == -expected_cost < 0
    assert Fraction(observed["maintenance_headroom"]) < 0 and stressed_margin["feasible"] is False
    return {
        "expected": expected, "expected_valuation": valuation, "actual": arm["finance"]["closing"],
        "event_time": arm["finance"]["event_time"], "event_counts": event_counts(execution),
        "known_closing_risk": arm["finance"]["risk"], "dataset_fingerprints": arm["datasets"],
        "leg_fingerprints": [leg["result_fingerprint"] for leg in execution["legs"]],
        "witness_version": execution["authorization_witness_version"],
        "arm_fingerprint": arm["fingerprint"],
        "diagnostic_margin_stress": {"expected_capital_paper_quote": str(-expected_cost), "actual": stressed_margin},
    }


def checked_receipt(journal, job, result):
    receipt = job["receipt"]
    serialized = (journal.path / (receipt["canonical_body_sha256"] + ".json")).read_bytes()
    assert job["state"] == "COMPLETED" and sha256(serialized).hexdigest() == receipt["canonical_body_sha256"]
    assert len(serialized) == receipt["receipt_size_bytes"] and receipt["result_fingerprint"] == result["result_fingerprint"]
    assert receipt["read_only"] and receipt["authority"] == "NONE" and not receipt["execution_eligible"]
    return receipt


async def capture(fixture, journal, patch):
    fixture.app.include_router(router)
    preview = await acceptance_preview(fixture)
    scenario = scenario_for("FUNDING_STRESS", 24) | {
        "duration_frames": 16, "partition_shocks": [{"partition_id": "hip", "multiplier": "0.8"}],
    }
    request = stress_payload(preview, scenario)
    job_id, result, transformed = await observed_stress(fixture, patch, preview, scenario)
    audit_agents(result)
    metrics = audit_comparison(result)
    arms = {name: arm_evidence(result, name) for name in ("baseline", "stressed")}
    assert set(leg["amm_model"] for leg in result["baseline"]["execution"]["legs"]) == {"CONSTANT_PRODUCT", "CONCENTRATED"}
    assert all(row["event_counts"]["partial_orders"] > 0 for row in arms.values())
    assert all(row["event_counts"]["pending_cancellations"] > 0 for row in arms.values())
    assert all(row["event_counts"]["restrictions"]["RESERVATION_CAPACITY"] > 0 for row in arms.values())
    assert Fraction(arms["stressed"]["expected_valuation"]["opening_to_closing_initial_capital_revaluation"]) == -10_000
    assert Fraction(metrics["closing.net_funding"]["difference"]) != 0
    calls = tuple(fixture.provider.calls)
    fabricated = await fixture.client.post(PREFIX + "/stress", json=request | {"baseline": result["baseline"]})
    assert fabricated.status_code == 422
    fixture.clock.now = datetime.fromisoformat(preview["valid_until"])
    expired = await fixture.client.post(PREFIX + "/stress", json=request)
    assert expired.status_code == 409
    event, historical = await asyncio.to_thread(journal.lookup, job_id)
    assert event.state == "COMPLETED" and historical["result"] == result
    assert tuple(fixture.provider.calls) == calls
    receipt = checked_receipt(journal, event.model_dump(mode="json"), result)
    return ({
        "version": "phase216-independent-portfolio-v1",
        "reproduce_from_backend": "PYTHONPATH=.:tests python tests/phase216_portfolio_capture.py",
        "portfolio_binding": preview["binding"], "scenario": result["scenario"],
        "scenario_fingerprint": result["scenario_fingerprint"], "result_fingerprint": result["result_fingerprint"],
        "arms": arms, "transformed": transformed, "comparison": list(metrics.values()), "agents": result["agents"],
        "historical": {"job_id": job_id, "receipt": receipt},
        "expected_rejections": {"unbound_evidence": fabricated.json(), "expired_preview": expired.json()},
    }, result)


async def capture_deficit(fixture, journal, patch):
    fixture.app.include_router(router)
    preview = await acceptance_preview(fixture, compact=True, depleted=True)
    scenario = scenario_for("PRICE_GAP", 12) | {"onset_frame": 2, "duration_frames": 2}
    job_id, result, _ = await observed_stress(fixture, patch, preview, scenario,
                                              execution=MODELED | {"max_fill_fraction": "1"})
    stressed = result["stressed"]
    audit_execution(preview, stressed["execution"], finance=stressed["finance"])
    deficit = {}
    for frame in stressed["execution"]["frames"]:
        core, _ = frame["partitions"]
        expected = max(Fraction(0), sum(Fraction(core[key]) for key in (
            "used_capital", "reserved_quote_capital", "reserved_margin",
        )) - Fraction(core["spendable_capital"]))
        assert expected == Fraction(core["encumbrance_deficit"])
        if expected:
            deficit[frame["sequence"]] = {"expected_native": str(expected), "actual_native": core["encumbrance_deficit"]}
    assert list(deficit) == [3, 4]
    assert "ENCUMBRANCE_DEFICIT:core" not in stressed["finance"]["risk"]["known_breaches"]
    job, = journal.recent(10)
    assert job.job_id == job_id
    receipt = checked_receipt(journal, job.model_dump(mode="json"), result)
    return ({"portfolio_binding": preview["binding"], "scenario_fingerprint": result["scenario_fingerprint"],
             "result_fingerprint": result["result_fingerprint"], "deficits_by_sequence": deficit,
             "closing_risk": stressed["finance"]["risk"], "historical": {"job_id": job_id, "receipt": receipt}}, result)


async def capture_verified(probe):
    with TemporaryDirectory(prefix=".phase216-capture-", dir=Path.cwd()) as directory, MonkeyPatch.context() as patch:
        async with compatibility_fixture(patch, Path(directory)) as (fixture, journal):
            output, result = await probe(fixture, journal, patch)
        with ResearchJournal(directory) as reopened:
            job, body = reopened.lookup(output["historical"]["job_id"])
            assert job.state == "COMPLETED" and body["result"] == result
        output["historical"]["offline_reopen_verified"] = True
        return output


async def run_capture():
    output = await capture_verified(capture)
    output["recovered_encumbrance_deficit"] = await capture_verified(capture_deficit)
    return output


if __name__ == "__main__":
    sys.stdout.buffer.write(canonical(asyncio.run(run_capture())) + b"\n")
