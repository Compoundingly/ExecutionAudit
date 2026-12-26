"""Recompute the comparisons specified in RULES.md for each input case."""

import csv
import io
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, Inexact, ROUND_FLOOR, ROUND_HALF_EVEN, localcontext
from typing import Optional

CROSS = "own_log_against_venue"
OWN = "own_log_against_itself"
VENUE = "venue_against_itself"
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
TOL = 5  # All internal timestamps are exact seconds since the epoch.


def divide(a, b):
    with localcontext() as ctx:
        ctx.prec = 16
        ctx.rounding = ROUND_HALF_EVEN
        ctx.traps[Inexact] = False
        return a / b


def number(x):
    if not x:
        return "0"
    s = format(x, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def timestamp(s):
    if s is None or s == "":
        return None
    if not isinstance(s, str):
        return Decimal(s) * Decimal("0.001")
    # Parse fractional seconds separately, including Kraken's four places.
    match = re.fullmatch(r"(.{19})(\.\d+)?(Z|[+-]\d\d:\d\d)?", s)
    base, fraction, zone = match.groups()
    dt = datetime.fromisoformat(base + (zone if zone and zone != "Z" else "+00:00"))
    delta = dt - EPOCH
    return Decimal(delta.days * 86400 + delta.seconds) + Decimal(fraction or 0)


def iso(t):
    seconds = int(t.to_integral_value(rounding=ROUND_FLOOR))
    base = (EPOCH + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%S")
    return base + number(t - seconds)[1:] + "Z"


def optional(s):
    return None if s is None or s == "" else Decimal(s)


def identifier(x):
    return None if x is None or x == "" else str(x)


@dataclass(eq=False)
class Record:
    file: str
    row: int
    kind: str
    instrument: str
    side: str
    time: Decimal
    quantity: Decimal
    price: Optional[Decimal]
    order_id: Optional[str]
    client_id: Optional[str] = None
    trade_id: Optional[str] = None
    fee: Optional[Decimal] = None
    currency: Optional[str] = None
    liquidity: Optional[str] = None
    status: Optional[str] = None
    status_time: Optional[Decimal] = None
    remaining: Optional[Decimal] = None
    reduce_only: Optional[bool] = None
    decision: Optional[Decimal] = None
    sent: Optional[Decimal] = None
    ids: tuple = ()
    contradicts: bool = False

    @property
    def ref(self):
        return f"{self.file}:{self.row}"

    @property
    def certain(self):
        return self.ids[0] if len(self.ids) == 1 else None

    @property
    def final(self):
        return self.status in ("filled", "cancelled", "canceled")


def parse(file, row, data):
    if file == "own.csv":
        r = data
        return Record(
            file, row, r["record"], r["instrument"], r["side"], timestamp(r["time"]),
            Decimal(r["quantity"]), optional(r["price"]), identifier(r.get("order_id")),
            client_id=identifier(r.get("client_order_id")), trade_id=identifier(r.get("trade_id")),
            fee=optional(r.get("fee")), currency=r.get("fee_currency") or None,
            liquidity=r.get("liquidity") or None,
            status=r.get("status") or None, status_time=timestamp(r.get("status_time")),
            remaining=optional(r.get("remaining_quantity")),
            reduce_only={"yes": True, "no": False}.get(r.get("reduce_only")),
            decision=optional(r.get("decision_price")), sent=timestamp(r.get("sent_time")),
        )
    if file == "kraken.csv":
        r = data
        return Record(
            file, row, "fill", r["pair"], r["type"], timestamp(r["time"]),
            Decimal(r["vol"]), Decimal(r["price"]), identifier(r["ordertxid"]),
            trade_id=identifier(r["txid"]), fee=optional(r["fee"]),
        )
    r = data.get("order", data)
    side = {"A": "sell", "B": "buy"}[r["side"]]
    oid, client = identifier(r["oid"]), identifier(r.get("cloid"))
    if file == "fills.json":
        return Record(
            file, row, "fill", r["coin"], side, timestamp(r["time"]),
            Decimal(r["sz"]), Decimal(r["px"]), oid, client, trade_id=identifier(r["tid"]),
            fee=optional(r.get("fee")), currency=r.get("feeToken") or None,
            liquidity="taker" if r["crossed"] else "maker",
        )
    if file == "orders.json":
        return Record(
            file, row, "order", r["coin"], side, timestamp(r["timestamp"]),
            Decimal(r["origSz"]), optional(r["limitPx"]), oid, client,
            status=data["status"], status_time=timestamp(data.get("statusTimestamp")),
            remaining=optional(r["sz"]), reduce_only=r.get("reduceOnly"),
        )
    raise ValueError(file)


def read_case(case):
    records = []
    for file, contents in case["files"].items():
        if file.endswith(".csv"):
            rows = enumerate(csv.DictReader(io.StringIO(contents)), 2)
        else:
            rows = enumerate(json.loads(contents, parse_float=Decimal), 1)
        seen = []
        for row, data in rows:
            r = parse(file, row, data)
            if r.kind == "fill" and r.trade_id:
                if data in seen:
                    continue
                seen.append(data)
                for other in records:
                    if (other.file == file and other.instrument == r.instrument
                            and other.trade_id == r.trade_id and other.order_id == r.order_id
                            and other.side == r.side):
                        other.contradicts = r.contradicts = True
            records.append(r)

    for r in records:
        if r.order_id:
            r.ids = (r.order_id,)
        elif r.client_id:
            r.ids = tuple(sorted({x.order_id for x in records if x.order_id
                                  and x.client_id == r.client_id
                                  and x.instrument == r.instrument}))
    return records


def period(records, complete):
    # One account at one venue gives one file per source and record kind.
    if not records:
        return None
    file = records[0].file
    if file in complete:
        return tuple(timestamp(t) for t in complete[file])
    if file == "fills.json":
        times = [r.time for r in records]
        return min(times), max(times)
    return None


def covered(span, t):
    return span is not None and t is not None and span[0] + TOL <= t <= span[1] - TOL


def places(records, instrument, field):
    # Decimal preserves trailing zeros, which count for the precision of a file.
    return max(-getattr(r, field).as_tuple().exponent for r in records
               if r.instrument == instrument and getattr(r, field) is not None)


def agree(a, b, d):
    if a == b:
        return True
    smaller = min(abs(a), abs(b))
    unit = Decimal(1).scaleb(-d)
    return (smaller != 0 and smaller.adjusted() + 1 + d >= 5
            and abs(a - b) < unit and (a % unit == 0 or b % unit == 0))


def quantity(rows):
    return sum((r.quantity for r in rows), Decimal(0))


def notional(fills):
    return sum((r.price * r.quantity for r in fills), Decimal(0))


def sides(fills):
    return "/".join(sorted({r.side for r in fills}))


def fee_differences(left, right):
    if any(f.fee is None or not f.currency for f in left + right):
        return []
    a, b = {f.currency for f in left}, {f.currency for f in right}
    if len(a) != 1 or len(b) != 1:
        return []
    x, y = sum(f.fee for f in left), sum(f.fee for f in right)
    if a == b and x == y:
        return []
    return [["fee" if a == b else "fee_currency",
             number(x) + " " + left[0].currency, number(y) + " " + right[0].currency]]


def differences(a, b, own, venue):
    """F1 or O1, with file precision taken from records of this kind only."""
    diff = []
    fill = a.kind == "fill"
    fields = [("quantity", "quantity"), ("price", "price" if fill else "limit_price")]
    if not fill and a.final and b.final:
        venue_status = "cancelled" if b.status == "canceled" else b.status
        if a.status != venue_status:
            diff.append(["status", a.status, b.status])
        fields.append(("remaining", "remaining"))
    for field, label in fields:
        x, y = getattr(a, field), getattr(b, field)
        if x is None or y is None or x == y:
            continue
        d = min(places(own, a.instrument, field), places(venue, a.instrument, field))
        if not agree(x, y, d):
            diff.append([label, number(x), number(y)])
    if a.side != b.side:
        diff.append(["side", a.side, b.side])
    if abs(a.time - b.time) > TOL:
        diff.append(["time", iso(a.time), iso(b.time)])
    if fill:
        for field in ("order_id", "client_id", "liquidity"):
            x, y = getattr(a, field), getattr(b, field)
            if x and y and x != y:
                diff.append([field, x, y])
        diff.extend(fee_differences([a], [b]))
    elif a.reduce_only is not None and b.reduce_only is not None and a.reduce_only != b.reduce_only:
        diff.append(["reduce_only", str(a.reduce_only).lower(), str(b.reduce_only).lower()])
    return diff


def finding(rule, left, right, outcome=None, diff=(), comparison=CROSS):
    if outcome is None:
        outcome = "conflict" if diff else "match"
    return dict(rule=rule, comparison=comparison, outcome=outcome,
                left=[r.ref for r in left], right=[r.ref for r in right],
                differences=list(diff))


def group_fills(left, right, own, own_span, venue_span):
    x, y = quantity(left), quantity(right)
    if x != y:
        span, larger = (own_span, right) if x < y else (venue_span, left)
        proven = all(covered(span, f.time) for f in larger)
        return finding("F2", left, right, "conflict" if proven else "not_covered",
                       [["quantity", number(x), number(y)]])
    diff = []
    u, v = notional(left), notional(right)
    if u != v:
        p, q = divide(u, x), divide(v, y)
        d = places(own, left[0].instrument, "price")
        if abs(p - q) >= Decimal(1).scaleb(-d) or q.adjusted() + 1 + d < 5:
            diff.append(["average price", number(p), number(q)])
    if sides(left) != sides(right):
        diff.append(["side", sides(left), sides(right)])
    diff.extend(fee_differences(left, right))
    return finding("F2", left, right, diff=diff)


def compare_fills(own, venue, own_span, venue_span):
    if not own or not venue:
        return []
    findings = []
    used = set()
    disputed = set()
    for v in venue:
        claims = [f for f in own if f.trade_id and f.trade_id == v.trade_id
                  and f.instrument == v.instrument]
        if len(claims) == 1:
            f = claims[0]
            findings.append(finding("F1", [f], [v], diff=differences(f, v, own, venue)))
            used.update((f, v))
        elif claims:
            disputed.update(claims)
            disputed.add(v)  # Still available for F2.

    keys = sorted({(f.instrument, f.certain) for f in own if not f.trade_id and f.certain})
    for key in keys:
        left = [f for f in own if not f.trade_id and (f.instrument, f.certain) == key]
        right = [v for v in venue if v not in used and (v.instrument, v.certain) == key]
        if right:
            findings.append(group_fills(left, right, own, own_span, venue_span))
            used.update(left + right)

    for f in own:
        if not f.trade_id and not f.certain:
            disputed.add(f)
            for v in venue:
                if (v.instrument == f.instrument and v.side == f.side
                        and abs(v.time - f.time) <= TOL):
                    disputed.add(v)
    for f in own + venue:
        if f in used:
            continue
        left, right, span = ([f], [], venue_span) if f in own else ([], [f], own_span)
        if f in disputed:
            findings.append(finding("F3", left, right, "ambiguous"))
        else:
            findings.append(finding("F4", left, right,
                                    "missing" if covered(span, f.time) else "not_covered"))
    return findings


def compare_orders(own, venue, complete):
    findings, links, unlinked = [], {}, []
    if not own or not venue:
        return findings, links, own
    own_span, venue_span = period(own, complete), period(venue, complete)
    claimed = set()
    for o in own:
        candidates = [v for v in venue if v.instrument == o.instrument and v.order_id in o.ids]
        claimed.update(candidates)
        if len(candidates) == 1:
            v = candidates[0]
            links[o] = v
            findings.append(finding("O1", [o], [v], diff=differences(o, v, own, venue)))
        elif candidates:
            findings.append(finding("O1", [o], [], "ambiguous"))
        else:
            unlinked.append(o)
            findings.append(finding("O2", [o], [],
                                    "missing" if covered(venue_span, o.time) else "not_covered"))
    for v in venue:
        if v not in claimed:
            findings.append(finding("O2", [], [v],
                                    "missing" if covered(own_span, v.time) else "not_covered"))
    return findings, links, unlinked


def possible_fill(order, fills):
    for f in fills:
        if f.certain or f.instrument != order.instrument or f.side != order.side:
            continue
        if f.client_id and not f.ids and order.client_id and f.client_id != order.client_id:
            continue
        if order.time - TOL <= f.time <= order.status_time + TOL:
            return True
    return False


def check_quantity(order, fills, span, comparison):
    """Return the O3 finding and the fills used for its arithmetic."""
    if order.certain:
        matched = [f for f in fills if f.instrument == order.instrument
                   and f.certain == order.certain]
    elif comparison == OWN and order.client_id and not order.ids:
        matched = [f for f in fills if f.instrument == order.instrument
                   and f.client_id == order.client_id]
    else:
        return finding("O3", [order], [], "ambiguous", comparison=comparison), []

    if any(f.contradicts for f in matched):
        return finding("O3", [order], [], "ambiguous", comparison=comparison), []

    total = quantity(matched)
    diff = []
    if any(f.side != order.side for f in matched):
        outcome = "conflict"
        diff = [["side", order.side, sides(matched)]]
    elif total > order.quantity:
        outcome = "conflict"
        diff = [["quantity", number(order.quantity), number(total)]]
    elif not order.final:
        outcome = "not_covered"
    elif order.remaining is None:
        outcome = "match" if total == order.quantity else "not_covered"
    else:
        executed = order.quantity - order.remaining
        if executed != total:
            diff = [["executed quantity", number(executed), number(total)]]
        if executed == total:
            outcome = "match"
        elif executed < total:
            outcome = "conflict"
        elif not covered(span, order.time) or not covered(span, order.status_time):
            outcome = "not_covered"
        elif order.reduce_only:
            outcome = "not_covered"
        elif possible_fill(order, fills):
            outcome = "ambiguous"
        else:
            outcome = "conflict" if matched else "missing"
    right = matched if order.certain else []
    return finding("O3", [order], right, outcome, diff, comparison), matched


def orphan_fills(orders, fills):
    if orders and fills:
        for instrument, oid in sorted({(f.instrument, f.certain) for f in fills if f.certain}):
            if not any(o.instrument == instrument and o.order_id == oid for o in orders):
                group = [f for f in fills if f.instrument == instrument and f.certain == oid]
                yield finding("O4", [], group, "not_covered", comparison=VENUE)


def fill_summary(fills):
    result = {}
    for instrument in sorted({f.instrument for f in fills}):
        valid = [f for f in fills if f.instrument == instrument and not f.contradicts]
        summary = {"buy": None, "sell": None}
        for side in ("buy", "sell"):
            group = [f for f in valid if f.side == side]
            if group:
                q, value = quantity(group), notional(group)
                summary[side] = dict(fills=len(group), quantity=number(q), notional=number(value),
                                     average_price=number(divide(value, q)))
        fees = {}
        for f in valid:
            if f.fee is not None:
                fees[f.currency] = fees.get(f.currency, Decimal(0)) + f.fee
        summary["fees"] = [[number(fees[k]), k] for k in sorted(fees, key=lambda k: k or "")]
        result[instrument] = summary
    return result


def fill_rates(checked):
    result = {}
    for comparison, orders in checked.items():
        for instrument in sorted({o.instrument for o in orders if o.final}):
            group = [o for o in orders if o.final and o.instrument == instrument]
            ordered = quantity(group)
            executed = sum(quantity(orders[o]) for o in group)
            result.setdefault(comparison, {})[instrument] = dict(
                orders=len(group), ordered=number(ordered), executed=number(executed),
                rate=number(divide(executed, ordered)))
    return result


def execution_stats(checked, links):
    pairs = list(checked[CROSS].items())
    for own, venue in links.items():
        if venue in checked[VENUE]:
            pairs.append((own, checked[VENUE][venue]))
    delays = []
    totals = {}
    for o, fills in pairs:
        if not fills:
            continue
        if o.sent is not None:
            delays.append((min(f.time for f in fills) - o.sent) * 1000)
        if o.decision is not None:
            base = o.decision * quantity(fills)
            change = notional(fills) - base
            count, cost, value = totals.get(o.instrument, (0, Decimal(0), Decimal(0)))
            cost += change if o.side == "buy" else -change
            totals[o.instrument] = count + 1, cost, value + base
    slippage = {}
    for instrument, (count, cost, value) in totals.items():
        slippage[instrument] = dict(orders=count, cost=number(cost),
                                    basis_points=number(divide(cost * 10000, value)))
    timing = None
    if delays:
        delays.sort()
        timing = dict(orders=len(delays), smallest=number(delays[0]),
                      median=number(delays[(len(delays) - 1) // 2]), largest=number(delays[-1]))
    return slippage or None, timing


def recompute(case):
    records = read_case(case)
    own_fills = [r for r in records if r.file == "own.csv" and r.kind == "fill"]
    own_orders = [r for r in records if r.file == "own.csv" and r.kind == "order"]
    venue_fills = [r for r in records if r.file != "own.csv" and r.kind == "fill"]
    venue_orders = [r for r in records if r.file != "own.csv" and r.kind == "order"]
    complete = case["complete"]
    own_span, venue_span = period(own_fills, complete), period(venue_fills, complete)
    findings = compare_fills(own_fills, venue_fills, own_span, venue_span)
    order_findings, links, unlinked = compare_orders(own_orders, venue_orders, complete)
    findings.extend(order_findings)
    checked = {VENUE: {}, OWN: {}, CROSS: {}}
    for comparison, orders, fills, span in (
        (VENUE, venue_orders, venue_fills, venue_span),
        (OWN, own_orders, own_fills, own_span),
        (CROSS, unlinked, venue_fills, venue_span),
    ):
        if fills:
            for order in orders:
                result, matched = check_quantity(order, fills, span, comparison)
                findings.append(result)
                if result["outcome"] == "match":
                    checked[comparison][order] = matched
    findings.extend(orphan_fills(venue_orders, venue_fills))
    slippage, timing = execution_stats(checked, links)
    return dict(findings=findings,
                fills={"own": fill_summary(own_fills), "venue": fill_summary(venue_fills)},
                fill_rate=fill_rates(checked), slippage=slippage, sent_to_first_fill=timing)


def main(source, destination):
    with open(source, encoding="utf-8") as stream:
        cases = json.load(stream, parse_float=Decimal)["cases"]
    with localcontext() as ctx:
        # Extra space for exact sums/products. Fail on any loss outside divide().
        ctx.prec = 100
        ctx.traps[Inexact] = True
        results = {case["name"]: recompute(case) for case in cases}
    with open(destination, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(results, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
