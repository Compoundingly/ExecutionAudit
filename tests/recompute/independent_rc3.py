"""Independent calculation of the synthetic comparisons described in RULES.md."""

import csv
import io
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, Inexact, ROUND_HALF_EVEN, localcontext
from typing import Optional

CROSS = "own_log_against_venue"
OWN = "own_log_against_itself"
VENUE = "venue_against_itself"
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
ZERO = Decimal(0)
TOL = 5


def divide(x, y):
    with localcontext() as ctx:
        ctx.prec = 16
        ctx.rounding = ROUND_HALF_EVEN
        ctx.traps[Inexact] = False
        return x / y


def plain(x):
    if x == 0:
        return "0"
    value = format(x, "f")
    return value.rstrip("0").rstrip(".") if "." in value else value


def number(s):
    return None if s in (None, "") else Decimal(s)


def instant(s):
    """UTC seconds. Keep fractional seconds separate from datetime's precision."""
    if s in (None, ""):
        return None
    if not isinstance(s, str):
        return Decimal(s) * Decimal("0.001")
    whole, fraction, zone = re.fullmatch(
        r"(.{10}[ T]\d\d:\d\d:\d\d)(\.\d+)?(Z|[+-]\d\d:\d\d)?", s
    ).groups()
    dt = datetime.fromisoformat(whole + (zone if zone and zone != "Z" else "+00:00"))
    delta = dt - EPOCH
    return delta.days * 86400 + delta.seconds + Decimal(fraction or "0")


def timestamp(t):
    seconds, fraction = divmod(t, 1)
    if fraction < 0:
        seconds -= 1
        fraction += 1
    dt = EPOCH + timedelta(seconds=int(seconds))
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + plain(fraction)[1:] + "Z"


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
    oid: Optional[str]
    client: Optional[str] = None
    trade: Optional[str] = None
    fee: Optional[Decimal] = None
    currency: Optional[str] = None
    liquidity: Optional[str] = None
    status: Optional[str] = None
    status_time: Optional[Decimal] = None
    remaining: Optional[Decimal] = None
    reduce: Optional[bool] = None
    decision: Optional[Decimal] = None
    sent: Optional[Decimal] = None

    @property
    def ref(self):
        return "%s:%d" % (self.file, self.row)

    @property
    def final(self):
        return self.status in ("filled", "canceled", "cancelled")


def read_records(files):
    for file, content in files.items():
        if file.endswith(".csv"):
            for i, r in enumerate(csv.DictReader(io.StringIO(content)), 2):
                if file == "kraken.csv":
                    yield Record(file, i, "fill", r["pair"], r["type"], instant(r["time"]),
                                 number(r["vol"]), number(r["price"]), r["ordertxid"],
                                 trade=r["txid"], fee=number(r["fee"]))
                elif file == "own.csv":
                    yield Record(
                        file, i, r["record"], r["instrument"], r["side"], instant(r["time"]),
                        number(r["quantity"]), number(r["price"]), r.get("order_id") or None,
                        r.get("client_order_id") or None, trade=r.get("trade_id") or None,
                        fee=number(r.get("fee")), currency=r.get("fee_currency") or None,
                        liquidity=r.get("liquidity") or None, status=r.get("status") or None,
                        status_time=instant(r.get("status_time")),
                        remaining=number(r.get("remaining_quantity")),
                        reduce={"yes": True, "no": False}.get(r.get("reduce_only")),
                        decision=number(r.get("decision_price")), sent=instant(r.get("sent_time")))
                else:
                    raise ValueError(file)
        else:
            for i, item in enumerate(json.loads(content, parse_float=Decimal), 1):
                r = item.get("order", item)
                side = {"A": "sell", "B": "buy"}[r["side"]]
                oid, client = str(r["oid"]), r.get("cloid")
                if file == "fills.json":
                    yield Record(file, i, "fill", r["coin"], side, instant(r["time"]),
                                 number(r["sz"]), number(r["px"]), oid, client,
                                 trade=str(r["tid"]), fee=number(r.get("fee")),
                                 currency=r.get("feeToken"),
                                 liquidity="taker" if r["crossed"] else "maker")
                elif file == "orders.json":
                    yield Record(file, i, "order", r["coin"], side, instant(r["timestamp"]),
                                 number(r["origSz"]), number(r["limitPx"]), oid, client,
                                 status=item["status"], status_time=instant(item["statusTimestamp"]),
                                 remaining=number(r["sz"]), reduce=r["reduceOnly"])
                else:
                    raise ValueError(file)


def copies_and_contradictions(records):
    kept, bad = [], set()
    for r in records:
        if r.kind == "fill" and r.trade:
            similar = [s for s in kept if s.file == r.file and s.instrument == r.instrument
                       and s.trade == r.trade and s.oid == r.oid and s.side == r.side]
            if any(all(getattr(s, k) == v for k, v in vars(r).items() if k != "row")
                   for s in similar):
                continue
            if similar:
                bad.update(similar)
                bad.add(r)
        kept.append(r)
    return kept, bad


def quantity(fills):
    return sum((f.quantity for f in fills), ZERO)


def value(fills):
    return sum((f.price * f.quantity for f in fills), ZERO)


def sides(rows):
    return "/".join(sorted({r.side for r in rows}))


def significant(x, y, d):
    smaller = min(abs(x), abs(y))
    return smaller != 0 and smaller.adjusted() + 1 + d >= 5


def fee_verdict(left, right, differences):
    a = [r for r in left if r.fee is not None]
    b = [r for r in right if r.fee is not None]
    if not a and not b:
        return ["unchecked", "neither_gives_fee"]
    if not a or not b:
        return ["unchecked", "own_gives_no_fee" if not a else "venue_gives_no_fee"]
    if len(a) != len(left) or len(b) != len(right):
        return ["unchecked", "not_every_fill"]
    ca, cb = {r.currency for r in a}, {r.currency for r in b}
    if None in ca and None in cb:
        return ["unchecked", "neither_names_currency"]
    if None in ca or None in cb:
        return ["unchecked", "own_names_no_currency" if None in ca else "venue_names_no_currency"]
    if len(ca) > 1 or len(cb) > 1:
        return ["unchecked", "several_currencies"]
    if ca != cb:
        differences.append(["fee_currency", a[0].currency, b[0].currency])
    else:
        x, y = sum(r.fee for r in a), sum(r.fee for r in b)
        if x == y:
            return ["equal", None]
        differences.append(["fee", plain(x) + " " + a[0].currency, plain(y) + " " + b[0].currency])
    return ["different", None]


class Case:
    def __init__(self, case):
        self.records, self.bad = copies_and_contradictions(read_records(case["files"]))
        self.coverage = {}
        for file, info in case["complete"].items():
            if info["scope"]:
                self.coverage[file] = (instant(info["from"]) + TOL, instant(info["to"]) - TOL,
                                       info["scope"])
        self.findings = []
        self.disputed = set()
        self.links = {}  # O1, including links with differences
        self.checked = {VENUE: {}, OWN: {}, CROSS: {}}

    def covered(self, file, kind, instrument, t):
        if t is None or file not in self.coverage:
            return False
        start, end, scope = self.coverage[file]
        names = scope["instruments"]
        return (kind in scope["records"] and (names == "all" or instrument in names)
                and start <= t <= end)

    def candidates(self, r):
        if r.oid:
            return {r.oid}
        if not r.client:
            return set()
        return {s.oid for s in self.records if r.instrument == s.instrument
                and r.client == s.client and s.oid}

    def certain(self, r):
        ids = self.candidates(r)
        return next(iter(ids)) if len(ids) == 1 else None

    def places(self, r, field):
        digits = 0
        for s in self.records:
            if s.file == r.file and s.kind == r.kind and s.instrument == r.instrument:
                x = getattr(s, field)
                if x is not None:
                    digits = max(digits, -x.as_tuple().exponent)
        return digits

    def agree(self, a, b, field):
        x, y = getattr(a, field), getattr(b, field)
        if x == y:
            return True
        d = min(self.places(a, field), self.places(b, field))
        unit = Decimal(1).scaleb(-d)
        return (significant(x, y, d) and abs(x - y) < unit
                and (x % unit == 0 or y % unit == 0))

    def same_sum(self, x, a, y, b, subtract_remaining=False):
        if x == y:
            return True
        if not a or not b:
            return False
        dx, dy = self.places(a[0], "quantity"), self.places(b[0], "quantity")
        nx = len(a)
        if subtract_remaining and a[0].remaining:
            dx = max(dx, self.places(a[0], "remaining"))
            nx += 1
        d = min(dx, dy)
        n = nx if dx < dy else len(b)
        return (dx != dy and significant(x, y, d)
                and abs(x - y) < n * Decimal(1).scaleb(-d))

    def emit(self, rule, comparison, outcome, left, right, differences=None, fee=None):
        differences = differences or []
        if any(name == "side" for name, _, _ in differences):
            self.disputed.update(left + right)
        result = dict(rule=rule, comparison=comparison, outcome=outcome,
                      left=[r.ref for r in left], right=[r.ref for r in right],
                      differences=differences)
        if fee is not None:
            result["fee"] = fee
        self.findings.append(result)

    def absent(self, rule, r, other_file):
        outcome = "missing" if self.covered(other_file, r.kind, r.instrument, r.time) else "not_covered"
        own = r.file == "own.csv"
        self.emit(rule, CROSS, outcome, [r] if own else [], [] if own else [r])

    def compare_one(self, a, b):
        diff = []
        for field in ("price", "quantity"):
            x, y = getattr(a, field), getattr(b, field)
            if x is not None and y is not None and not self.agree(a, b, field):
                name = "limit_price" if field == "price" and a.kind == "order" else field
                diff.append([name, plain(x), plain(y)])
        if a.side != b.side:
            diff.append(["side", a.side, b.side])
        if abs(a.time - b.time) > TOL:
            diff.append(["time", timestamp(a.time), timestamp(b.time)])
        if a.kind == "fill":
            for field, name in (("oid", "order_id"), ("client", "client_id"), ("liquidity", "liquidity")):
                x, y = getattr(a, field), getattr(b, field)
                if x is not None and y is not None and x != y:
                    diff.append([name, x, y])
            fee = fee_verdict([a], [b], diff)
            rule = "F1"
        else:
            if a.reduce is not None and b.reduce is not None and a.reduce != b.reduce:
                diff.append(["reduce_only", str(a.reduce).lower(), str(b.reduce).lower()])
            if a.final and b.final:
                if a.status != b.status.replace("canceled", "cancelled"):
                    diff.append(["status", a.status, b.status])
                if a.remaining is not None and not self.agree(a, b, "remaining"):
                    diff.append(["remaining", plain(a.remaining), plain(b.remaining)])
            rule, fee = "O1", None
        self.emit(rule, CROSS, "conflict" if diff else "match", [a], [b], diff, fee)

    def compare_group(self, left, right):
        x, y = quantity(left), quantity(right)
        if not self.same_sum(x, left, y, right):
            less, more = (left, right) if x < y else (right, left)
            proven = all(self.covered(less[0].file, "fill", r.instrument, r.time) for r in more)
            self.emit("F2", CROSS, "conflict" if proven else "not_covered", left, right,
                      [["quantity", plain(x), plain(y)]], ["unchecked", "quantities_differ"])
            return
        diff = []
        v, w = value(left), value(right)
        if v != w or x != y:
            p, q = divide(v, x), divide(w, y)
            d = self.places(left[0], "price")
            if abs(p - q) >= Decimal(1).scaleb(-d) or (x == y and q.adjusted() + 1 + d < 5):
                diff.append(["average price", plain(p), plain(q)])
        if sides(left) != sides(right):
            diff.append(["side", sides(left), sides(right)])
        fee = fee_verdict(left, right, diff)
        self.emit("F2", CROSS, "conflict" if diff else "match", left, right, diff, fee)

    def compare_fills(self, own, venue):
        if not own or not venue:
            return
        used, ambiguous = set(), set()
        for v in venue:
            claims = [r for r in own if r.instrument == v.instrument and r.trade and r.trade == v.trade]
            if len(claims) == 1:
                self.compare_one(claims[0], v)
                used.update([claims[0], v])
            elif claims:
                ambiguous.update(claims + [v])

        for r in own:
            if r.trade or r in used:
                continue
            oid = self.certain(r)
            if oid is None:
                ambiguous.add(r)
                continue
            left = [f for f in own if not f.trade and f.instrument == r.instrument
                    and self.certain(f) == oid]
            right = [f for f in venue if f not in used and f.instrument == r.instrument
                     and self.certain(f) == oid]
            if right:
                self.compare_group(left, right)
                used.update(left + right)

        for r in own:
            if not r.trade and not self.certain(r):
                ambiguous.update(v for v in venue if v.instrument == r.instrument
                                 and v.side == r.side and abs(v.time - r.time) <= TOL)
        for r in own + venue:
            if r in used:
                continue
            if r in ambiguous:
                self.emit("F3", CROSS, "ambiguous", [r] if r in own else [], [r] if r in venue else [])
            else:
                self.absent("F4", r, venue[0].file if r in own else own[0].file)

    def compare_orders(self, own, venue):
        if not own or not venue:
            return own
        claimed, unmatched = set(), []
        for r in own:
            ids = self.candidates(r)
            matches = [v for v in venue if v.instrument == r.instrument and v.oid in ids]
            claimed.update(matches)
            if len(matches) == 1:
                self.links[r] = matches[0]
                self.compare_one(r, matches[0])
            elif matches:
                self.emit("O1", CROSS, "ambiguous", [r], [])
            else:
                self.absent("O2", r, venue[0].file)
                unmatched.append(r)
        for v in venue:
            if v not in claimed:
                self.absent("O2", v, own[0].file)
        return unmatched

    def possible_fill(self, order, f):
        if f.instrument != order.instrument or f.side != order.side or self.certain(f):
            return False
        if f.client and not self.candidates(f) and order.client and f.client != order.client:
            return False
        return order.time - TOL <= f.time <= order.status_time + TOL

    def check_order(self, comparison, order, fills):
        oid = self.certain(order)
        if oid:
            right = [f for f in fills if f.instrument == order.instrument and self.certain(f) == oid]
        elif comparison == OWN and order.client and not self.candidates(order):
            right = [f for f in fills if f.instrument == order.instrument and f.client == order.client]
        else:
            self.emit("O3", comparison, "ambiguous", [order], [])
            return

        amount = quantity(right)
        diff = []
        if self.bad.intersection(right):
            outcome, right = "ambiguous", []
        elif any(f.side != order.side for f in right):
            outcome = "conflict"
            diff = [["side", order.side, sides(right)]]
        elif amount > order.quantity and not self.same_sum(order.quantity, [order], amount, right):
            outcome = "conflict"
            diff = [["quantity", plain(order.quantity), plain(amount)]]
        elif not order.final:
            outcome = "not_covered"
        elif order.remaining is None:
            full = self.same_sum(order.quantity, [order], amount, right)
            outcome = "match" if full else "not_covered"
        else:
            executed = order.quantity - order.remaining
            if self.same_sum(executed, [order], amount, right, subtract_remaining=True):
                outcome = "match"
            else:
                diff = [["executed quantity", plain(executed), plain(amount)]]
                if executed < amount:
                    outcome = "conflict"
                elif not all(self.covered(fills[0].file, "fill", order.instrument, t)
                             for t in (order.time, order.status_time)):
                    outcome = "not_covered"
                elif order.reduce:
                    outcome = "not_covered"
                elif any(self.possible_fill(order, f) for f in fills):
                    outcome = "ambiguous"
                else:
                    outcome = "conflict" if right else "missing"
        if outcome == "match":
            self.checked[comparison][order] = right
        self.emit("O3", comparison, outcome, [order], right, diff)

    def check_orders(self, comparison, orders, fills):
        if not orders or not fills:
            return
        for order in orders:
            self.check_order(comparison, order, fills)
        if comparison == VENUE:
            seen = {(o.instrument, o.oid) for o in orders}
            for f in fills:
                key = (f.instrument, f.oid)
                if key not in seen:
                    group = [g for g in fills if (g.instrument, g.oid) == key]
                    self.emit("O4", VENUE, "not_covered", [], group)
                    seen.add(key)

    def fill_numbers(self, fills):
        result = {}
        for instrument in sorted({f.instrument for f in fills}):
            valid = [f for f in fills if f.instrument == instrument and f not in self.bad]
            totals = {}
            for side in ("buy", "sell"):
                group = [f for f in valid if f.side == side]
                totals[side] = None
                if group:
                    q, v = quantity(group), value(group)
                    totals[side] = dict(fills=len(group), quantity=plain(q), notional=plain(v),
                                        average_price=plain(divide(v, q)))
            fees = {}
            for f in valid:
                if f.fee is not None:
                    fees[f.currency] = fees.get(f.currency, ZERO) + f.fee
            totals["fees"] = [[plain(fees[c]), c] for c in sorted(fees, key=lambda c: c or "")]
            result[instrument] = totals
        return result

    def rates(self):
        result = {}
        for comparison, checked in self.checked.items():
            for instrument in sorted({o.instrument for o in checked if o.final}):
                orders = [o for o in checked if o.instrument == instrument and o.final]
                ordered = quantity(orders)
                executed = sum(quantity(checked[o]) for o in orders)
                result.setdefault(comparison, {})[instrument] = dict(
                    orders=len(orders), ordered=plain(ordered), executed=plain(executed),
                    rate=plain(divide(executed, ordered)))
        return result

    def execution_numbers(self, orders):
        times, costs, left_out = [], {}, {}
        for order in orders:
            venue = self.links.get(order)
            fills = (self.checked[VENUE].get(venue) if venue is not None
                     else self.checked[CROSS].get(order))
            if fills and order.sent is not None:
                times.append((min(f.time for f in fills) - order.sent) * 1000)
            if order.decision is None:
                continue
            if order in self.disputed or (fills is not None and (
                    venue in self.disputed or any(f in self.disputed or f.side != order.side for f in fills))):
                reason = "disputed"
            elif fills is None:
                reason = "not_proven"
            elif not fills:
                reason = "no_fills"
            else:
                benchmark = order.decision * quantity(fills)
                cost = value(fills) - benchmark
                if order.side == "sell":
                    cost = -cost
                costs.setdefault(order.instrument, []).append((cost, benchmark))
                continue
            left_out.setdefault(order.instrument, {}).setdefault(reason, []).append(order.ref)

        slippage = {}
        for instrument, pairs in costs.items():
            cost = sum(c for c, _ in pairs)
            basis = sum(b for _, b in pairs)
            slippage[instrument] = dict(orders=len(pairs), cost=plain(cost),
                                        basis_points=plain(divide(cost * 10000, basis)))
        excluded = {}
        for instrument, reasons in left_out.items():
            excluded[instrument] = [[reason, reasons[reason]]
                                    for reason in ("disputed", "no_fills", "not_proven")
                                    if reason in reasons]

        timing = None
        if times:
            times.sort()
            n = len(times)
            middle = (times[(n - 1) // 2] + times[n // 2]) * Decimal("0.5")
            timing = dict(orders=n, smallest=plain(times[0]), median=plain(middle),
                          largest=plain(times[-1]))
        return slippage or None, excluded, timing

    def calculate(self):
        own = [r for r in self.records if r.file == "own.csv"]
        venue = [r for r in self.records if r.file != "own.csv"]
        own_fills = [r for r in own if r.kind == "fill"]
        own_orders = [r for r in own if r.kind == "order"]
        venue_fills = [r for r in venue if r.kind == "fill"]
        venue_orders = [r for r in venue if r.kind == "order"]

        self.compare_fills(own_fills, venue_fills)
        unlinked = self.compare_orders(own_orders, venue_orders)
        self.check_orders(VENUE, venue_orders, venue_fills)
        self.check_orders(OWN, own_orders, own_fills)
        self.check_orders(CROSS, unlinked, venue_fills)
        slippage, excluded, timing = self.execution_numbers(own_orders)
        return dict(findings=self.findings,
                    fills=dict(venue=self.fill_numbers(venue_fills), own=self.fill_numbers(own_fills)),
                    fill_rate=self.rates(), slippage=slippage, slippage_left_out=excluded,
                    sent_to_first_fill=timing)


def main(source, destination):
    with open(source, encoding="utf-8") as stream:
        cases = json.load(stream, parse_float=Decimal)["cases"]
    with localcontext() as ctx:
        # Products and sums must be exact. Only divide() may discard digits.
        ctx.prec = 100
        ctx.traps[Inexact] = True
        results = {case["name"]: Case(case).calculate() for case in cases}
    with open(destination, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(results, stream, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
