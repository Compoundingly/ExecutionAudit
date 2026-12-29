"""Numbers that the records support. Anything else is listed with the input it needs."""
from collections import defaultdict

from .model import BUY, FINAL
from .reconcile import MATCH, notional, scope, total
from .values import EXACT, ZERO, divide, show

HALF = EXACT.create_decimal("0.5")
NEEDS_BENCHMARK = "external market prices, which this version does not read"
NEEDS_CONVERSION = "an explicit source for converting currencies"
NEEDS_CURRENCY = "the fee currency, which the file does not state"


def unavailable(needs):
    return {"available": False, "needs": needs}


def fill_metrics(side):
    """Per instrument: average price and quantity by side, fees by currency, copies left out."""
    return [row for _, row in grouped(side, [f for f in side.fills if f.system_type is None], scope)]


def system_fill_metrics(side):
    """The same for fills that a system order of the venue caused, apart from the trader's own orders."""
    rows = grouped(side, [f for f in side.fills if f.system_type], lambda f: (*scope(f), f.system_type))
    return [{**row, "system_order_type": key[3]} for key, row in rows]


def grouped(side, chosen, name):
    groups = defaultdict(list)
    left_out = defaultdict(int)
    for fill in chosen:
        if fill.ref in side.contradicting:
            left_out[name(fill)] += 1
        else:
            groups[name(fill)].append(fill)
    result = []
    for key in sorted(groups.keys() | left_out.keys()):
        fills = groups[key]
        entry = {"venue": key[0], "account": key[1], "instrument": key[2], "fills": len(fills),
                 "contradicting_fills_left_out": left_out[key]}
        for name in ("buy", "sell"):
            chosen = [f for f in fills if f.side == name]
            if not chosen:
                entry[name] = None
                continue
            quantity, value = total(f.quantity for f in chosen), notional(chosen)
            entry[name] = {"fills": len(chosen), "quantity": show(quantity), "notional": show(value),
                           "average_price": show(divide(value, quantity))}
        entry["fees"] = fees(fills)
        result.append((key, entry))
    return result


def fees(fills):
    amounts, without = defaultdict(lambda: ZERO), 0
    for fill in fills:
        without += not fill.fees
        for amount, currency, kind in fill.fees:
            amounts[currency, kind] = EXACT.add(amounts[currency, kind], amount)
    rows = [{"amount": show(v), "currency": c, "kind": k}
            for (c, k), v in sorted(amounts.items(), key=lambda i: (i[0][0] or "", i[0][1]))]
    currencies = {c for c, _ in amounts}
    if not rows:
        one_total = unavailable("a fee on every fill")
    elif None in currencies:
        one_total = unavailable(NEEDS_CURRENCY)
    elif without:
        one_total = unavailable("a fee on every fill")
    elif len(currencies) > 1:
        one_total = unavailable(NEEDS_CONVERSION)
    else:
        one_total = {"available": True, "amount": show(total(amounts.values())), "currency": currencies.pop()}
    return {"by_currency": rows, "fills_without_fee": without, "one_total": one_total}


DISPUTED = "The files disagree on whether the order was a buy or a sell."
UNPROVEN = "The fills of the order are not proven complete."
NO_FILLS = "The order has no fills."
SYSTEM_ORDER = "A system order of the venue is involved."


def order_metrics(work, numbered):
    """Fill rate, slippage and timing, from orders whose fills are proven complete and caused by no system order.

    numbered turns references to records into pairs of file number and row.
    """
    orders = {o.ref: o for o in (*work.own_orders, *work.venue_orders)}
    fills = {f.ref: f for f in (*work.own.fills, *work.venue.fills)}
    checked, by_system = defaultdict(list), set()
    for finding in work.findings:
        if finding.rule == "O3" and finding.outcome == MATCH:
            order, found = orders[finding.left[0]], [fills[r] for r in finding.right]
            if order.system_type or any(f.system_type for f in found):
                by_system.add(order.ref)
            else:
                checked[finding.comparison].append((order, found))
    # The own order knows the decision; the venue's fills know the price. Join them over a linked order.
    partners = defaultdict(list)
    for f in work.findings:
        if f.rule == "O1" and f.left and f.right:
            partners[f.right[0]].append(orders[f.left[0]])
    partner = {ref: own[0] for ref, own in partners.items() if len(own) == 1}
    joined = [(order, found, {order.ref}) for order, found in checked["own_log_against_venue"]]
    joined += [(partner[o.ref], found, {partner[o.ref].ref, o.ref}) for o, found in checked["venue_against_itself"] if o.ref in partner]
    by_system |= {own.ref for ref, own in partner.items() if ref in by_system}
    # Only a cost has a sign, so only a cost needs a side that nothing disputes.
    disputed = disputed_records(work)
    agreed, reasons = [], {}
    for order, found, refs in joined:
        if in_dispute(order, found, refs, disputed):
            reasons[order.ref] = DISPUTED
        elif not found:
            reasons[order.ref] = NO_FILLS
        else:
            agreed.append((order, found))
    counted = {order.ref for order, _ in agreed}
    left_out = [(DISPUTED if o.ref in disputed else reasons.get(o.ref) or (SYSTEM_ORDER if o.ref in by_system else UNPROVEN), o)
                for o in work.own_orders if o.decision_price is not None and o.ref not in counted]
    pairs = [(order, found) for order, found, _ in joined]
    return {
        "fill_rate": {name: fill_rate(found) for name, found in sorted(checked.items()) if found}
        or unavailable("orders with a final state and a remaining quantity, together with their fills"),
        "slippage": slippage(agreed, bool(left_out)),
        "slippage_left_out": count_left_out(left_out, numbered),
        "timing": timing(pairs),
        "market_benchmark": unavailable(NEEDS_BENCHMARK),
    }


def disputed_records(work):
    """Every record in a finding that says that two files, or an order and its fills, differ in the side."""
    return {ref for f in work.findings if any(name == "side" for name, _, _ in f.fields) for ref in (*f.left, *f.right)}


def in_dispute(order, found, refs, disputed):
    return any(ref in disputed for ref in refs) or any(f.ref in disputed or f.side != order.side for f in found)


def count_left_out(left_out, numbered):
    """Own orders with a decision price that no cost is given for, with the reason and their rows."""
    groups = defaultdict(list)
    for reason, order in left_out:
        groups[scope(order), reason].append(order.ref)
    return [{"venue": key[0], "account": key[1], "instrument": key[2], "reason": reason, "orders": len(refs), "records": numbered(sorted(refs))}
            for (key, reason), refs in sorted(groups.items())]


def fill_rate(pairs):
    groups = defaultdict(list)
    for order, found in pairs:
        if order.status in FINAL and order.quantity is not None:
            groups[scope(order)].append((order.quantity, total(f.quantity for f in found)))
    result = []
    for key, rows in sorted(groups.items()):
        wanted, done = total(r[0] for r in rows), total(r[1] for r in rows)
        result.append({"venue": key[0], "account": key[1], "instrument": key[2], "orders": len(rows),
                       "ordered": show(wanted), "executed": show(done),
                       "rate": show(divide(done, wanted)) if wanted else None})
    return result


def slippage(joined, some_left_out):
    """Positive means worse than the price at the decision. Weighted by the value at the decision price."""
    groups = defaultdict(list)
    for order, found in joined:
        if order.decision_price is not None and found:
            value = notional(found)
            base = EXACT.multiply(order.decision_price, total(f.quantity for f in found))
            cost = EXACT.subtract(value, base) if order.side == BUY else EXACT.subtract(base, value)
            groups[scope(order)].append((cost, base))
    if not groups:
        return unavailable("an order whose side is not in dispute and whose fills are proven complete" if some_left_out
                           else "a decision price in the own log, for orders whose fills are proven complete")
    result = []
    for key, rows in sorted(groups.items()):
        cost, base = total(r[0] for r in rows), total(r[1] for r in rows)
        result.append({"venue": key[0], "account": key[1], "instrument": key[2], "orders": len(rows),
                       "cost_in_quote_currency": show(cost),
                       "basis_points": show(divide(EXACT.scaleb(cost, 4), base))})
    return result


def timing(joined):
    """From sending the order, or deciding, to the first fill. Two clocks are involved."""
    result = {}
    for field in ("sent_time", "decision_time"):
        waits = sorted(min(f.time for f in found) - getattr(order, field)
                       for order, found in joined if found and getattr(order, field) is not None)
        result[f"{field}_to_first_fill"] = {
            "available": True, "orders": len(waits),
            "milliseconds": {"smallest": ms(waits[0]), "median": ms(median(waits)), "largest": ms(waits[-1])},
        } if waits else unavailable(f"the column {field} in the own log, for orders whose fills are proven complete")
    return result


def median(ordered):
    """The middle value, or the point halfway between the two middle ones. Halves are exact."""
    middle = len(ordered) // 2
    pair = ordered[middle] + ordered[middle if len(ordered) % 2 else middle - 1]
    return EXACT.multiply(EXACT.create_decimal(pair), HALF)


def ms(nanoseconds):
    return show(EXACT.scaleb(EXACT.create_decimal(nanoseconds), -6))
