"""Independent numerical acceptance of retained coordinated PAPER evidence.

Reads JSON-mode records without using production accounting or risk helpers.
PAPER ledger arithmetic uses 28 significant Decimal digits at booking. Native
conversion and reporting arithmetic use exact ratios until the declared rounding
boundary. All outputs are hypothetical research amounts in their explicit units.
"""
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Context, Decimal, localcontext
from fractions import Fraction


PAPER = Context(prec=28)
OPEN = {"OPEN", "PARTIALLY_FILLED"}


def round_to(value, places, direction="nearest"):
    """Round an exact ratio on the requested decimal lattice."""
    scale = 10**places
    scaled = Fraction(value) * scale
    lower = scaled.numerator // scaled.denominator
    upper = -((-scaled.numerator) // scaled.denominator)
    if direction == "nearest":
        return Fraction(round(scaled), scale)
    if direction == "outward":
        return Fraction(upper if value >= 0 else lower, scale)
    return Fraction({"floor": lower, "ceiling": upper}[direction], scale)


def _ratio(value):
    with localcontext(Context(prec=50)):
        result = Decimal(value.numerator) / Decimal(value.denominator)
    return round_to(Fraction(result), 60)


def _check(record, **amounts):
    for field, expected in amounts.items():
        actual = record[field]
        assert (None if actual is None else Fraction(actual)) == expected, (field, actual, expected)


def _paper_to_native(assumptions):
    risk = assumptions["research_risk"]
    source = risk["valuation"] if risk else None
    numerator = Fraction(source["collateral_per_paper_quote"]) if source else Fraction(1)
    denominator = Fraction(assumptions["paper_quote_per_partition_unit"] or 1)

    def convert(amount, rounding="nearest"):
        scaled = Fraction(amount) * numerator
        native = round_to(scaled / denominator, 18, rounding)
        return native, scaled - native * denominator

    return convert, numerator / denominator


def _ledger_rows(simulation, funding_times, initial, economics):
    """Bind each ledger trade/fee pair to an accepted fill and replay average cost."""
    market = simulation["research_market"]
    # The single-market identity includes order, timestamp and source. Simulated
    # crossing uses a separate source per consumed depth level.
    assert all(row["market"] == market for row in simulation["fills"])
    fills = {(row["client_order_id"], row["timestamp"], row["source"]): row for row in simulation["fills"]}
    assert len(fills) == len(simulation["fills"])
    changes = defaultdict(list)
    position = entry = realized = fees = funding = Decimal(0)
    cash = initial
    fee_due = None
    received = paid = maker = taker = Fraction(0)
    settlements = {}
    with localcontext(PAPER):
        for sequence, row in enumerate(reversed(simulation["accounting_ledger"]), 1):
            assert row["sequence"] == sequence and row["market"] == market
            kind, timestamp = row["event_type"], row["timestamp"]
            assert (kind == "FEE") == (fee_due is not None)
            if kind == "TRADE_FILL":
                fill = fills.pop((row["source_reference"], timestamp, row["source"]))
                price, size = Decimal(fill["price"]), Decimal(fill["size"])
                direction = 1 if fill["side"] == "BID" else -1
                assert row["side"] == fill["side"]
                _check(row, price=price, size=size, position_delta_base=direction * size)
                old = position
                position += direction * size
                gain = Decimal(0)
                if not old or old * direction > 0:
                    entry = (abs(old) * entry + size * price) / abs(position)
                else:
                    gain = min(abs(old), size) * (price - entry) * (1 if old > 0 else -1)
                    if old * position <= 0:
                        entry = price if position else Decimal(0)
                realized += gain
                cash += gain
                _check(row, realized_pnl_delta=gain, cash_delta_quote=gain)
                is_maker = fill["liquidity"] == "MAKER"
                bps = Decimal(economics["maker_fee_bps" if is_maker else "taker_fee_bps"])
                fee_due = row["event_id"], is_maker, size * price * bps / 10000
            elif kind == "FEE":
                trade, is_maker, fee = fee_due
                assert row["source_reference"] == trade
                _check(row, fee_delta_quote=fee, cash_delta_quote=-fee)
                cash -= fee
                fees += fee
                maker += Fraction(fee) if is_maker else 0
                taker += Fraction(fee) if not is_maker else 0
                fee_due = None
            else:
                assert kind == "FUNDING" and timestamp not in settlements
                payment = Decimal(row["funding_delta_quote"])
                _check(row, cash_delta_quote=payment)
                cash += payment
                funding += payment
                received += max(0, Fraction(payment))
                paid += max(0, -Fraction(payment))
                settlements[timestamp] = row
            _check(row, position_base=position, average_entry_price=entry, cash_balance_quote=cash,
                   cumulative_realized_pnl=realized, cumulative_fees=fees, cumulative_funding=funding)
            changes[timestamp].append((position, entry, realized, fees, funding, cash))
    assert not fills and fee_due is None and tuple(map(datetime.fromisoformat, settlements)) == funding_times
    return changes, settlements, dict(maker_fees=maker, taker_fees=taker, funding_received=received, funding_paid=paid)


def _margin_requirements(risk, source, notional):
    """Initial and maintenance requirements rounded up to 1e-8 in margin units."""
    if risk["mode"] == "HYPOTHETICAL":
        initial = notional * Fraction(risk["initial_margin_fraction"])
        maintenance = notional * Fraction(risk["maintenance_margin_fraction"])
    else:
        tiers = [(Fraction(row["lower_bound"]), row["max_leverage"]) for row in source["financial"]["margin"]["tiers"]]
        starts = [low for low, _ in tiers]
        # Integrate the published marginal maintenance fraction over each tier.
        maintenance = sum(max(Fraction(0), min(notional, high) - low) / (2 * leverage)
                          for (low, leverage), high in zip(tiers, [*starts[1:], notional], strict=True))
        leverage = min(Fraction(risk["leverage"]), max((low, leverage) for low, leverage in tiers if low <= notional)[1])
        initial = notional / leverage
    return round_to(initial, 8, "ceiling"), round_to(maintenance, 8, "ceiling")


def _audit_leg(spec, captured, leg, times, details, attribution):
    assumptions, simulation = spec["assumptions"], leg["simulation"]
    allocation, vault = leg["allocation"], simulation["vault"]
    assert leg["identity"] == spec["identity"] == captured["identity"] == allocation["instrument"]
    assert leg["amm_model"] == assumptions["controls"]["amm_model"]
    size_quantum = 10**captured["source"]["record"]["metadata"]["sz_decimals"]
    native, rate = _paper_to_native(assumptions)
    risk = assumptions["research_risk"]
    margin_is_native = risk is not None and risk["mode"] == "SOURCE_CONSTRAINED"
    margin_rate = rate if margin_is_native else Fraction(1)
    assigned = Fraction(allocation["amount"])
    initial = Decimal(vault["initial_equity_quote"])
    assert Fraction(initial) * rate == assigned

    fees_schedule = assumptions["economics"]
    interval = fees_schedule["funding_interval_seconds"]
    funding_times = tuple(time for time in times[1:] if interval and int(time.timestamp()) % interval == 0)
    history, funding_rows, flows = _ledger_rows(simulation, funding_times, initial, fees_schedule)
    events = {row["timestamp"]: row for row in attribution["funding_events"]} if attribution is not None else None
    if events is not None:
        assert set(events) == set(funding_rows)

    orders = {order["client_order_id"]: order for order in simulation["orders"]}
    fills_at, filled = defaultdict(list), defaultdict(Fraction)
    sizes = {key: Fraction(order["size"]) for key, order in orders.items()}
    for fill in simulation["fills"]:
        fills_at[fill["timestamp"]].append(fill)
    submitted, executions = 0, 0
    position = entry = realized = fees = funding = Decimal(0)
    cash = initial
    signed_trade_cash = turnover = Fraction(0)
    fill_activity = defaultdict(int)
    ending = []
    for time, (timestamp, detail) in zip(times, details, strict=True):
        mark = Fraction(detail["ending"]["mark_quote"])
        risk_position = closing_position = Fraction(position)
        for fill in fills_at[timestamp]:
            key, side = fill["client_order_id"], fill["side"]
            signed = Fraction(fill["size"]) * (1 if side == "BID" else -1)
            assert orders[key]["side"] == side
            signed_trade_cash -= signed * Fraction(fill["price"])
            turnover += abs(signed) * Fraction(fill["price"])
            filled[key] += abs(signed)
            closing_position += signed
            immediate = orders[key]["created_at"] == timestamp
            risk_position += 0 if immediate else signed
            fill_activity["immediate_fills" if immediate else "resting_fills"] += 1
            executions += 1
        _check(detail, risk_position_base=risk_position)
        if timestamp in funding_rows:
            event = events[timestamp] if events is not None else None
            funding_rate = Decimal(event["funding_rate"] if event else assumptions["funding_rate"])
            with localcontext(PAPER):
                quantity = Decimal(risk_position.numerator) / Decimal(risk_position.denominator)
                mark_quote = Decimal(detail["ending"]["mark_quote"])
                payment = -quantity * mark_quote * funding_rate
            _check(funding_rows[timestamp], position_base=risk_position, funding_delta_quote=payment)
            if event:
                converted, residual = native(payment)
                _check(event, position_base=risk_position, mark_paper_quote=mark,
                       signed_payment_paper_quote=payment, signed_payment_partition=converted,
                       partition_conversion_residual_numerator=residual, interval_seconds=interval,
                       ledger_sequence=funding_rows[timestamp]["sequence"])
        if history[timestamp]:
            position, entry, realized, fees, funding, cash = history[timestamp][-1]
        assert Fraction(position) == closing_position
        with localcontext(PAPER):
            unrealized = position * (Decimal(detail["ending"]["mark_quote"]) - entry)
            pnl = realized - fees + funding + unrealized
            equity = initial + pnl
        # Independent trading cash identity bypasses average cost. The small
        # error budget covers finite PAPER rounding over bounded ledger events.
        cash_pnl = signed_trade_cash + Fraction(position) * mark - Fraction(fees) + Fraction(funding)
        rounding_budget = (1 + turnover + abs(Fraction(position) * mark)) * Fraction(1, 10**22)
        assert abs(Fraction(pnl) - cash_pnl) <= rounding_budget

        pending = []
        authorized = {(side, level, Fraction(price), Fraction(size))
                      for side, level, price, size in detail["authorized_quotes"]}
        for key, order in orders.items():
            created = datetime.fromisoformat(order["created_at"])
            if created == time:
                price = Fraction(order["price"])
                assert (order["side"], order["level_index"], price, sizes[key]) in authorized
                assert price * sizes[key] >= Fraction(assumptions["minimum_order_notional"])
                assert (sizes[key] * size_quantum).denominator == 1
                submitted += 1
            if created <= time and (order["status"] in OPEN or time < datetime.fromisoformat(order["updated_at"])):
                remaining = sizes[key] - filled[key]
                assert remaining > 0
                pending.append((order["side"], remaining, Fraction(order["price"])))
        quote_notional = sum(size * price for _, size, price in pending)
        bids = sum(size for side, size, _ in pending if side == "BID")
        asks = sum(size for side, size, _ in pending if side == "ASK")
        mark_notional = abs(closing_position) * mark
        directionals = mark_notional, abs(closing_position + bids) * mark, abs(closing_position - asks) * mark
        gross = max(directionals)
        used, used_residual = native(mark_notional, "ceiling")
        reserved, reserve_residual = native(quote_notional, "ceiling")
        native_pnl, equity_residual = native(pnl, "floor")
        native_equity = assigned + native_pnl
        spendable = max(0, min(assigned, native_equity, native(equity, "floor")[0]))
        margin = Fraction(0)
        if risk:
            requirements = tuple(_margin_requirements(risk, captured["source"], amount * margin_rate) for amount in directionals)
            projected = max(initial_requirement for initial_requirement, _ in requirements)
            projected_native = projected if margin_is_native else native(projected, "ceiling")[0]
            margin = max(0, projected_native - used - reserved)
        free = spendable - used - reserved - margin
        capital = dict(equity=native_equity, net_pnl=native_pnl, spendable_capital=spendable, used_capital=used,
                       reserved_quote_capital=reserved, reserved_margin=margin, available_headroom=max(0, free),
                       encumbrance_deficit=max(0, -free), worst_case_gross_exposure=native(gross, "ceiling")[0],
                       equity_conversion_residual=equity_residual, reservation_conversion_residual=used_residual + reserve_residual)
        _check(detail["ending"], **capital, position_base=closing_position, active_order_count=len(pending),
               submitted_order_count=submitted, fill_count=executions)
        ending.append(capital)

    assert all(filled[key] == Fraction(order["filled_size"]) for key, order in orders.items())
    assert all(orders[key]["status"] in OPEN and datetime.fromisoformat(deadline) >= datetime.fromisoformat(orders[key]["created_at"])
               for key, deadline in (simulation["pending_cancellation_deadlines"] or {}).items())
    _check(vault, position_base=position, mark_price=mark, average_entry_price=entry, settled_capital_quote=cash,
           realized_pnl_quote=realized, unrealized_pnl_quote=unrealized, fees_quote=fees, funding_quote=funding,
           equity_quote=equity, net_pnl_quote=pnl, reserved_capital_quote=mark_notional + quote_notional)
    assert leg["ending"] == details[-1][1]["ending"]
    snapshot = leg["research_risk"]["final_snapshot"] if leg["research_risk"] else None
    if snapshot and risk:
        current, maintenance = requirements[0]
        margin_equity = (Fraction(initial) + Fraction(pnl)) * margin_rate
        assert snapshot["margin"]["unit"] == (allocation["unit"] if margin_is_native else assumptions["quote_unit"])
        for label, (initial_requirement, maintenance_requirement) in zip(
            ("current", "projected_long", "projected_short"), requirements, strict=True,
        ):
            _check(snapshot["margin"][label], initial=initial_requirement, maintenance=maintenance_requirement)
        _check(snapshot["margin"], capital=margin_equity, initial_headroom=margin_equity-current,
               maintenance_headroom=margin_equity-maintenance, projected_initial=projected,
               projected_headroom=margin_equity-projected)
    _check(vault, fees_quote=flows["maker_fees"] + flows["taker_fees"],
           funding_quote=flows["funding_received"] - flows["funding_paid"])
    if attribution is not None:
        assert attribution["identity"] == spec["identity"] and attribution["unit"] == allocation["unit"]
        assert attribution["paper_unit"] == assumptions["quote_unit"]
        raw_fees = flows["maker_fees"] + flows["taker_fees"]
        raw_funding = flows["funding_received"] - flows["funding_paid"]
        _check(attribution["event_paper_quote"], **flows, total_fees=raw_fees, net_funding=raw_funding)
        native_realized, native_unrealized, native_fees, native_funding = (
            native(amount)[0] for amount in (realized, unrealized, fees, funding)
        )
        _check(attribution, allocated_capital=assigned, net_pnl=native_pnl, ending_equity=native_equity,
               realized_pnl=native_realized, unrealized_pnl=native_unrealized, closing_fees=native_fees, closing_funding=native_funding,
               paper_arithmetic_residual=Fraction(pnl) - Fraction(realized) - Fraction(unrealized) + raw_fees - raw_funding,
               native_reconciliation_residual=native_pnl - native_realized - native_unrealized + native_fees - native_funding,
               native_net_conversion_residual_numerator=equity_residual)
    paper = dict(initial=initial, realized_pnl=realized, unrealized_pnl=unrealized,
                 fees=fees, funding=funding, equity=equity, **flows)
    summary = {"identity": leg["identity"], "paper_unit": leg["quote_unit"], "native_unit": allocation["unit"],
               "paper": _exact_strings(paper), "native": _exact_strings(ending[-1]), **fill_activity,
               "partial_orders": sum(0 < filled[key] < sizes[key] for key in orders),
               "margin_mode": risk["mode"] if snapshot and risk else None}
    return ending, (native(Fraction(position) * mark, "outward")[0], native(fees)[0], native(funding)[0]), summary


def _exact_strings(amounts):
    return {name: None if amount is None else str(Fraction(amount)) for name, amount in amounts.items()}


def rate_at(reporting, unit, timestamp):
    """Require an exact event time and full unit identity. No carry-forward."""
    if reporting is None:
        return None
    if unit == reporting["reporting_unit"]:
        return Fraction(1)
    return next((Fraction(row["target_units_per_source_unit"]) for row in reporting["conversions"]
                 if row["source_unit"] == unit and row["valuation_at"] == timestamp), None)


def _aggregate(reporting, amounts, timestamp, actual=None):
    rates = {key: rate_at(reporting, unit, timestamp) for key, (unit, _) in amounts.items()}
    values = {key: value * rates[key] for key, (_, value) in amounts.items() if rates[key] is not None}
    complete = sum(values.values()) if len(values) == len(amounts) else None
    partial = sum(values.values()) if values and complete is None else None
    if actual is not None:
        _check(actual, exact_complete_total=complete, exact_valued_subtotal=partial)
        for row in actual["partition_values"]:
            part = row["native"]
            unit, value = amounts[part["partition_id"]]
            assert part["unit"] == unit
            _check(part, amount=value)
            _check(row, exact_reporting_amount=values.get(part["partition_id"]))
        amount = complete if complete is not None else partial
        if amount is not None:
            rounded = round_to(amount, reporting["reporting_decimals"])
            _check(actual, rounding_residual=amount-rounded,
                   rounded_complete_total=rounded if complete is not None else None,
                   rounded_valued_subtotal=rounded if partial is not None else None)
    return complete


def audit_execution(preview, execution, *, finance=None):
    """Assert the independent arithmetic and return exact JSON-safe evidence."""
    config = preview["config"]
    clock, reporting = config["clock"], config["reporting"]
    start = datetime.fromisoformat(clock["start_at"])
    times = tuple(start + timedelta(seconds=i * clock["interval_seconds"]) for i in range(clock["frame_count"]))
    frames = execution["frames"]
    assert tuple((row["sequence"], datetime.fromisoformat(row["timestamp"])) for row in frames) == tuple(enumerate(times, 1))
    witnessed = []
    for index, (spec, source, leg) in enumerate(zip(config["legs"], preview["legs"], execution["legs"], strict=True)):
        detail = [(frame["timestamp"], frame["legs"][index]) for frame in frames]
        attribution = finance["markets"][index] if finance is not None else None
        witnessed.append(_audit_leg(spec, source, leg, times, detail, attribution))

    group = defaultdict(list)
    for index, allocation in enumerate(config["allocations"]):
        assert execution["legs"][index]["allocation"] == allocation
        group[allocation["partition_id"]].append(index)
    units = {part["partition_id"]: part["unit"] for part in config["partitions"]}
    opening = {}
    defaults = {}
    for snapshot in preview["accounting"]:
        part = snapshot["partition"]
        key = part["partition_id"]
        initial = Fraction(part["initial_capital"])
        allocated = sum(Fraction(config["allocations"][i]["amount"]) for i in group[key])
        capacity = Fraction(part["reservation_capacity"]) if part["reservation_capacity"] is not None else allocated
        free = allocated - sum(Fraction(row["amount"]) for row in snapshot["usage"] + snapshot["reservations"])
        defaults[key] = dict(initial_capital=initial, allocated_capital=allocated,
                             unallocated_reserve=initial-allocated, reservation_capacity=capacity)
        _check(snapshot, **defaults[key], free_allocated_capital=free)
        opening[key] = units[key], initial

    peak = _aggregate(reporting, opening, clock["start_at"], preview["initial_capital"])
    drawdown = Fraction(0) if peak is not None else None
    for i, frame in enumerate(frames):
        portfolio = {}
        for row in frame["partitions"]:
            key = row["partition_id"]
            assert row["unit"] == units[key]
            legs = [witnessed[leg][0][i] for leg in group[key]]
            aggregate = {field: sum(leg[field] for leg in legs) for field in (
                "net_pnl", "spendable_capital", "used_capital", "reserved_quote_capital", "reserved_margin", "encumbrance_deficit",
            )}
            capacity = defaults[key]["reservation_capacity"] - aggregate["reserved_quote_capital"] - aggregate["reserved_margin"]
            equity = defaults[key]["unallocated_reserve"] + sum(leg["equity"] for leg in legs)
            assert equity == defaults[key]["initial_capital"] + aggregate["net_pnl"]
            portfolio[key] = units[key], equity
            _check(row, **defaults[key], **aggregate, equity=equity, reservation_deficit=max(0, -capacity),
                   available_headroom=max(0, min(capacity, sum(leg["available_headroom"] for leg in legs))))
        value = _aggregate(reporting, portfolio, frame["timestamp"])
        if drawdown is None or value is None or peak <= 0:
            drawdown = None
        else:
            peak = max(peak, value)
            drawdown = max(drawdown, _ratio((peak-value) / peak))

    assert execution["partitions"] == frames[-1]["partitions"]
    closing = frames[-1]["timestamp"]
    rollups = {"equity": _aggregate(reporting, portfolio, closing, execution["equity"])}
    for field, actual in (("pnl", execution["pnl"]), ("fees", execution["fees"]), ("funding", execution["funding"]),
                          ("gross", execution["exposure"]["gross"]), ("signed", execution["exposure"]["signed"])):
        amounts = {}
        for part, legs in group.items():
            if field == "pnl":
                value = sum(witnessed[i][0][-1]["net_pnl"] for i in legs)
            else:
                column = {"fees": 1, "funding": 2, "gross": 0, "signed": 0}[field]
                values = (witnessed[i][1][column] for i in legs)
                value = sum(map(abs, values)) if field == "gross" else sum(values)
            amounts[part] = units[part], value
        rollups[field] = _aggregate(reporting, amounts, closing, actual)
    gross, equity = rollups["gross"], rollups["equity"]
    market_share = dex_share = None
    if gross:
        market_gross, dex_gross = [], defaultdict(Fraction)
        for leg, witness in zip(execution["legs"], witnessed, strict=True):
            amount = abs(witness[1][0]) * rate_at(reporting, leg["allocation"]["unit"], closing)
            market_gross.append(amount)
            dex_gross[leg["identity"]["dex"]] += amount
        market_share, dex_share = _ratio(max(market_gross) / gross), _ratio(max(dex_gross.values()) / gross)
    _check(execution["exposure"], maximum_market_concentration=market_share, maximum_dex_concentration=dex_share,
           modeled_gross_to_equity=_ratio(gross/equity) if gross is not None and equity is not None and equity > 0 else None)
    return {"legs": [item[2] for item in witnessed], "unshocked_reporting": _exact_strings(rollups | {
        "max_drawdown_fraction": drawdown, "market_concentration": market_share, "dex_concentration": dex_share,
    })}
