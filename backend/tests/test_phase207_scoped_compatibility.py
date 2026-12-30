from collections import Counter
from copy import deepcopy
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, localcontext
from fractions import Fraction
from hashlib import sha256

import pytest

from app.amm.concentrated import concentrated_weights
from app.amm.constant_product import simulate_base_to_quote, simulate_quote_to_base
from app.amm.discretizer import compile_quotes
from app.amm.liquidity_curve import sample_curve
from app.amm.models import AmmModel
from app.amm.virtual_reserves import initialize_virtual_pool, recenter_pool
from app.recovery import receipts
from app.simulation import engine
from app.strategy.inventory import InventoryPolicy, build_inventory_state
from app.strategy.models import StrategyConfig
from phase207_scoped_compatibility import CASES, NOW, OPERATION, canonical, capture, compatibility_fixture
from test_phase183d_paper_risk_integration import offline_boundaries  # noqa: F401
from test_phase194_recovery import private  # noqa: F401


D = Decimal
F = Fraction
EXPECTED_CAPTURE = "b3ab2e1a72d72ef4fedb6f397a7976b8e6923e72af6b70800e3504fc33cd4fc6"


@pytest.mark.parametrize("curve", AmmModel)
def test_closed_form_reserves_and_executable_curve(curve):
    pool = initialize_virtual_pool(D(10), D(1000))
    bid_swap, quote_out = simulate_base_to_quote(pool, D(10))
    ask_swap, base_out = simulate_quote_to_base(pool, D(1000))
    recentered = recenter_pool(pool, D(25))
    assert (bid_swap.reserve_base, bid_swap.reserve_quote, quote_out) == (20, 500, 500)
    assert (ask_swap.reserve_base, ask_swap.reserve_quote, base_out) == (5, 2000, 5)
    assert (recentered.reserve_base, recentered.reserve_quote) == (20, 500)
    assert all(p.reserve_base * p.reserve_quote == 10_000 for p in (bid_swap, ask_swap, recentered))

    points = sample_curve(pool, D(100), 4, D(800), curve, D(8), D(200), D(600))
    quotes = compile_quotes(pool, D(100), curve, 4, D(800), D(60), D("0.3"), 2,
                            D(8), D(200), D(600), D("1.003"))
    assert [q.price for q in quotes] == sorted((q.price for q in quotes[:4]), reverse=True) + sorted(
        q.price for q in quotes[4:])
    assert quotes[0].price < quotes[4].price
    with localcontext(prec=70):
        # The reserve at each target price is the positive root of p*x² = 10000.
        # At 200, 400, 600 and 800 bps the concentration multipliers are 1, 1/3, 1/9 and 1/9.
        denominators = (1, 3, 9, 9) if curve == AmmModel.CONCENTRATED else (1, 1, 1, 1)
        for side, sign, rounding in (("BID", -1, ROUND_FLOOR), ("ASK", 1, ROUND_CEILING)):
            prices = [D(100 + sign * step) for step in (2, 4, 6, 8)]
            bases = [D(10), *((D(10_000) / price).sqrt() for price in prices)]
            allocation = [abs(b - a) / n for a, b, n in zip(bases[:-1], bases[1:], denominators, strict=True)]
            side_points = [p for p in points if p.side == side]
            side_quotes = [q for q in quotes if q.side == side]
            assert len(side_points) == len(side_quotes) == 4
            assert sum(q.size for q in side_quotes) <= 60
            assert abs(sum(p.weight for p in side_points) - 1) < D("1e-26")
            for point, quote, price, base, share in zip(side_points, side_quotes, prices, bases[1:], allocation,
                                                       strict=True):
                assert point.price == price and abs(point.target_base - base) < D("1e-25")
                assert point.incremental_base > 0 and point.target_base > 0
                assert abs(point.weight - share / sum(allocation)) < D("1e-24")
                assert quote.price == (price / D("0.3")).to_integral_value(rounding=rounding) * D("0.3")
                assert quote.size == (D("1.01") + D("55.96") * share / sum(allocation)).quantize(
                    D("0.01"), rounding=ROUND_FLOOR)

    config = StrategyConfig(amm_model=curve, virtual_base_reserve=D(10), virtual_quote_reserve=D(1000),
                            levels_per_side=4, max_distance_bps=D(800), tick_size=D("0.3"), size_precision=2,
                            base_order_size=D("1.01"), total_liquidity=D(60), concentration_lower_bps=D(200),
                            concentration_upper_bps=D(600))
    policy = InventoryPolicy(config)
    state = build_inventory_state(market=config.market, position=D("2.5"), target=D(0), soft_limit=D(5),
                                  source="PAPER", updated_at=NOW)
    skewed, decision = policy.apply(quotes, D(100), state)
    assert decision.reservation_price == D("99.9")
    assert decision.bid_size_multiplier == D("0.625") and decision.ask_size_multiplier == D("1.375")
    assert all(q.size < q.neutral_size for q in skewed if q.side == "BID")
    assert all(q.size > q.neutral_size for q in skewed if q.side == "ASK")
    at_limit = build_inventory_state(market=config.market, position=D(10), target=D(0), soft_limit=D(5),
                                     source="PAPER", updated_at=NOW)
    reduced, _ = policy.apply(quotes, D(100), at_limit)
    assert {quote.side for quote in reduced} == {"ASK"}


def test_concentration_active_range_and_invalid_bounds():
    weights = concentrated_weights([D(n) for n in (0, 200, 400, 600, 800)], D(8), D(200), D(600))
    assert weights[0] == weights[1] > weights[2] > weights[3] == weights[4]
    assert abs(weights[2] / weights[0] - D(1) / 3) < D("1e-26")
    with pytest.raises(ValueError, match="bounds"):
        concentrated_weights([D(400)], D(8), D(600), D(200))


def check_accounting(run, ladders):
    result, proposal = run.result, run.proposal
    position = cost = trade_cash = fees = F(0)
    expected_trades = Counter()
    for fill in result.fills:
        price, size = F(fill["price"]), F(fill["size"])
        delta = size if fill["side"] == "BID" else -size
        expected_trades[fill["side"], price, size] += 1
        updated = position + delta
        trade_cash -= delta * price
        if position * delta >= 0:
            cost += delta * price
        elif position * updated > 0:
            cost *= updated / position
        else:
            cost = updated * price
        position = updated
        fee_bps = proposal.economics.maker_fee_bps if fill["liquidity"] == "MAKER" else proposal.economics.taker_fee_bps
        fees += size * price * F(fee_bps) / 10_000

    vault = result.vault
    marks = {item.timestamp: F(item.mark) for item in result.trace}
    mark = marks[result.trace[-1].timestamp]
    funded, funding, ledger_position, actual_trades = set(), F(0), F(0), Counter()
    for line in sorted(result.accounting_ledger, key=lambda entry: entry.sequence):
        if line.event_type == "TRADE_FILL":
            ledger_position += F(line.position_delta_base)
            actual_trades[line.side, F(line.price), F(line.size)] += 1
        if line.event_type == "FUNDING":
            interval = proposal.economics.funding_interval_seconds
            assert int(line.timestamp.timestamp()) % interval == 0 and line.timestamp not in funded
            delta = -ledger_position * marks[line.timestamp] * F(proposal.scoped_scenario.funding_rate)
            assert F(line.funding_delta_quote) == delta
            funding += delta
            funded.add(line.timestamp)
    assert actual_trades == expected_trades and ledger_position == position == F(vault.position_base)
    assert F(vault.fees_quote) == fees and F(vault.funding_quote) == funding
    average = cost / position if position else F(0)
    realized, unrealized = trade_cash + cost, position * mark - cost
    equity = F(proposal.scoped_scenario.capital_quote) + realized + unrealized - fees + funding
    for actual, expected in ((vault.average_entry_price, average), (vault.realized_pnl_quote, realized),
                             (vault.unrealized_pnl_quote, unrealized), (vault.equity_quote, equity),
                             (result.metrics.ending_equity, equity)):
        assert abs(F(actual) - expected) < F("1e-18")

    desired = {(quote.side, quote.level_index): F(quote.price) * F(quote.size) for quote in ladders[-1]}
    resting = Counter()
    for order in result.orders:
        if order["status"] in {"OPEN", "PARTIALLY_FILLED", "UNKNOWN"}:
            resting[order["side"], order["level_index"]] += F(order["price"]) * (F(order["size"]) - F(order["filled_size"]))
    reserve = abs(position) * mark + sum(max(desired.get(key, 0), resting[key]) for key in desired.keys() | resting.keys())
    assert F(vault.reserved_capital_quote) == reserve
    assert abs(F(vault.capital_utilization) - reserve / equity) < F("1e-18")
    assert abs(F(vault.available_capital_quote) - max(0, equity - reserve)) < F("1e-18")


def check_risk(run):
    result, settings = run.result, run.proposal.research_risk
    evidence = run.research_risk
    if settings is None:
        assert evidence is None
        return
    snapshot = evidence.final_snapshot
    exposure, margin = snapshot.exposure, snapshot.margin
    assert evidence.authority == "NONE" and not evidence.execution_eligible
    assert exposure.absolute_notional == abs(result.vault.position_base) * result.vault.mark_price
    assert exposure.signed_base == result.vault.position_base
    assert exposure.mark_paper_quote_per_base == result.vault.mark_price
    assert F(margin.capital) == F(settings.capital_paper_quote) + F(result.vault.net_pnl_quote)
    quantities = (exposure.signed_base, exposure.projected_long_base, exposure.projected_short_base)
    if settings.mode == "SOURCE_CONSTRAINED":
        model = run.admission.risk_model
        assert model.source == run.admission.scoped_evidence.financial
        assert margin.unit.asset_reference == model.source.collateral.token_id
        assert model.source.margin.tiers[0].max_leverage == 10
        initial_fraction, maintenance_fraction = D("0.2"), D("0.05")
    else:
        initial_fraction, maintenance_fraction = D("0.2"), D("0.1")
    with localcontext(prec=80):
        for size, actual in zip(quantities, (margin.current, margin.projected_long, margin.projected_short), strict=True):
            notional = abs(size) * exposure.mark_paper_quote_per_base
            assert actual.initial == (notional * initial_fraction).quantize(D("1e-8"), rounding=ROUND_CEILING)
            assert actual.maintenance == (notional * maintenance_fraction).quantize(D("1e-8"), rounding=ROUND_CEILING)
        assert margin.projected_headroom == margin.capital - max(
            margin.current.initial, margin.projected_long.initial, margin.projected_short.initial)


def check_altered_receipt(body):
    mutations = (
        (("proposal", "frames"), 29),
        (("admission", "scoped_evidence", "generation", "source_fingerprint"), "f" * 64),
        (("admission", "binding", "metadata_fingerprint"), "f" * 64),
        (("admission", "binding", "configuration_fingerprint"), "f" * 64),
        (("admission", "binding", "asset_policy_fingerprint"), "f" * 64),
        (("admission", "binding", "research_risk_fingerprint"), "f" * 64),
        (("result_fingerprint",), "f" * 64),
        (("result", "accounting_ledger", 0, "cash_delta_quote"), "123"),
    )
    for path, replacement in mutations:
        altered = deepcopy(body["result"])
        target = altered
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = replacement
        with pytest.raises(ValueError):
            receipts.identities(OPERATION, body["inputs"], altered)


async def test_scoped_matrix_financial_and_receipt_capture(monkeypatch, private, offline_boundaries):
    ladders = []
    authorize = engine.authorize

    def observe(quotes, *args, **kwargs):
        ladders.append(tuple(quotes))
        return authorize(quotes, *args, **kwargs)

    def inspect_run(case, curve, run, historical):
        proposal, result = run.proposal, run.result
        policy = proposal.asset_amm_policy
        assert policy.classification.family == case.family
        assert policy.classification.provenance == "OPERATOR_DECLARED_RESEARCH"
        assert not policy.classification.exchange_class_verified and policy.controls.amm_model == curve
        assert result.metrics.quoted_notional > 0 and any(ladders)
        assert len(ladders) == result.metrics.frame_count == proposal.frames
        assert result.metrics.max_abs_inventory_base <= policy.controls.hard_inventory_limit_base
        for ladder in ladders:
            bids = [quote.price for quote in ladder if quote.side == "BID"]
            asks = [quote.price for quote in ladder if quote.side == "ASK"]
            assert not bids or not asks or max(bids) < min(asks)
            for quote in ladder:
                assert quote.source_model == curve and quote.size > 0 and quote.price > 0
                assert (quote.size * 10 ** case.precision) % 1 == 0
                assert (quote.price * 10 ** (6 - case.precision)) % 1 == 0
                assert quote.price == quote.price.to_integral_value() or len(quote.price.normalize().as_tuple().digits) <= 5
                assert quote.price * quote.size >= proposal.minimum_order_notional
        check_accounting(run, ladders)
        check_risk(run)
        if case.funding:
            assert result.fills and result.vault.funding_quote != 0
        if case == CASES[0] and curve == AmmModel.CONSTANT_PRODUCT:
            check_altered_receipt(historical)
        ladders.clear()

    monkeypatch.setattr(engine, "authorize", observe)
    async with compatibility_fixture(monkeypatch, private) as (fixture, store):
        evidence = await capture(fixture, store, inspect_run)
    assert len(evidence["accepted"]) == 24 and len(evidence["rejected"]) == 5
    assert sha256(canonical(evidence)).hexdigest() == EXPECTED_CAPTURE
