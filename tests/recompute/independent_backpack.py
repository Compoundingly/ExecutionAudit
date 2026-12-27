"""Independent Backpack comparisons. Usage: recompute.py INPUT.json OUTPUT.json"""

import csv
import io
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, Inexact, ROUND_HALF_EVEN, localcontext
from typing import Optional

OWN = "own.csv"
FILLS = "backpack-fills.json"
ORDERS = "backpack-orders.json"
CROSS = "own_log_against_venue"
SELF = "own_log_against_itself"
VENUE = "venue_against_itself"
WINDOW = timedelta(seconds=5)
ZERO = Decimal(0)


def timestamp(s):
    if not s:
        return None
    # Backpack omits the UTC suffix. Python 3.9 needs an explicit offset for Z.
    t = datetime.fromisoformat(s.removesuffix("Z"))
    if t.tzinfo is None:
        return t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone.utc)


def plain(x):
    if isinstance(x, datetime):
        return x.replace(tzinfo=None).isoformat(timespec="microseconds").rstrip("0").rstrip(".") + "Z"
    if isinstance(x, Decimal):
        if not x:
            return "0"
        s = format(x, "f")
        return s.rstrip("0").rstrip(".") if "." in s else s
    return x


def number(value):
    return None if value in (None, "") else Decimal(value)


def identifier(value):
    return None if value in (None, "") else str(value)


@dataclass(eq=False)
class Row:
    ref: str
    instrument: str
    side: str
    time: datetime
    order_id: Optional[str]
    client_id: Optional[str]
    quantity: Optional[Decimal]
    price: Optional[Decimal]
    trade_id: Optional[str] = None
    fee: Optional[Decimal] = None
    currency: Optional[str] = None
    liquidity: Optional[str] = None
    final: bool = False
    status_time: Optional[datetime] = None
    remaining: Optional[Decimal] = None
    executed: Optional[Decimal] = None
    reduce_only: bool = False
    candidates: tuple = ()

    @property
    def certain(self):
        return self.candidates[0] if len(self.candidates) == 1 else None


def read_case(files):
    own_fills, own_orders, fills, orders = [], [], [], []
    for n, r in enumerate(csv.DictReader(io.StringIO(files.get(OWN, ""))), 2):
        row = Row(f"{OWN}:{n}", r["instrument"], r["side"], timestamp(r["time"]),
                  identifier(r.get("order_id")), identifier(r.get("client_order_id")),
                  number(r["quantity"]), number(r["price"]))
        if r["record"] == "fill":
            row.trade_id = identifier(r.get("trade_id"))
            row.fee = number(r.get("fee"))
            row.currency = r.get("fee_currency") or None
            row.liquidity = r.get("liquidity") or None
            own_fills.append(row)
        elif r["record"] == "order":
            row.final = r.get("status") in ("filled", "cancelled")
            row.status_time = timestamp(r.get("status_time"))
            row.remaining = number(r.get("remaining_quantity"))
            row.reduce_only = r.get("reduce_only") == "yes"
            own_orders.append(row)
        else:
            raise ValueError(row.ref)

    sides = {"Bid": "buy", "Ask": "sell"}
    for filename in (FILLS, ORDERS):
        records = json.loads(files.get(filename, "[]"), parse_float=Decimal)
        for n, r in enumerate(records, 1):
            fill = filename == FILLS
            row = Row(f"{filename}:{n}", r["symbol"], sides[r["side"]],
                      timestamp(r["timestamp" if fill else "createdAt"]),
                      identifier(r["orderId" if fill else "id"]), identifier(r["clientId"]),
                      number(r["quantity"]), number(r["price"]))
            if fill:
                trade = identifier(r["tradeId"])
                row.trade_id = None if trade == "0" else trade
                row.fee = number(r["fee"])
                row.currency = r["feeSymbol"]
                row.liquidity = "maker" if r["isMaker"] else "taker"
                fills.append(row)
            else:
                row.final = r["status"] in ("Filled", "Cancelled", "Expired")
                row.executed = number(r["executedQuantity"])
                orders.append(row)

    own_fills = remove_copies(own_fills)
    fills = remove_copies(fills)
    records = own_fills + own_orders + fills + orders
    for r in records:
        if r.order_id is not None:
            r.candidates = (r.order_id,)
        elif r.client_id is not None:
            r.candidates = tuple(sorted({other.order_id for other in records
                                         if other.client_id == r.client_id and other.order_id}))
    return own_fills, own_orders, fills, orders


def remove_copies(rows):
    kept = []
    seen = set()
    for r in rows:
        if r.trade_id is not None:
            key = (r.instrument, r.trade_id, r.order_id, r.client_id, r.side, r.time,
                   r.price, r.quantity, r.liquidity, r.fee, r.currency)
            if key in seen:
                continue
            seen.add(key)
        kept.append(r)
    return kept


def covered(periods, filename, t):
    if filename not in periods or t is None:
        return False
    start, end = periods[filename]
    return start + WINDOW <= t <= end - WINDOW


def decimals(rows, symbol, field="quantity"):
    # Each list contains one record kind from one file. Keep written trailing zeros.
    return max([0] + [-getattr(r, field).as_tuple().exponent for r in rows
                      if r.instrument == symbol and getattr(r, field) is not None])


def unit(d):
    return Decimal(1).scaleb(-d)


def enough_digits(x, y, d):
    smaller = min(abs(x), abs(y))
    return smaller != 0 and smaller.adjusted() + 1 + d >= 5


def agree(x, y, d):
    if x == y:
        return True
    on_grid = x % unit(d) == 0 or y % unit(d) == 0
    return on_grid and enough_digits(x, y, d) and abs(x - y) < unit(d)


@dataclass
class Total:
    value: Decimal
    places: int
    count: int

    def same(self, other):
        if self.value == other.value:
            return True
        if self.places == other.places:
            return False
        coarse = self if self.places < other.places else other
        return (enough_digits(self.value, other.value, coarse.places)
                and abs(self.value - other.value) < coarse.count * unit(coarse.places))


def fill_total(group, rows, symbol):
    return Total(sum((r.quantity for r in group), ZERO), decimals(rows, symbol), len(group))


def average(value, quantity):
    with localcontext() as ctx:
        ctx.prec = 16
        ctx.rounding = ROUND_HALF_EVEN
        ctx.traps[Inexact] = False
        return value / quantity


def finding(rule, outcome, left, right, differences=(), comparison=CROSS):
    return {"rule": rule, "comparison": comparison, "outcome": outcome,
            "left": [r.ref for r in left], "right": [r.ref for r in right],
            "differences": [[field, plain(x), plain(y)] for field, x, y in differences]}


def sides(rows):
    return "/".join(sorted({r.side for r in rows}))


def compare_fees(left, right):
    if any(r.fee is None or not r.currency for r in left + right):
        return []
    a = {r.currency for r in left}
    b = {r.currency for r in right}
    if len(a) != 1 or len(b) != 1:
        return []
    if a != b:
        return [("fee_currency", left[0].currency, right[0].currency)]
    x, y = sum(r.fee for r in left), sum(r.fee for r in right)
    if x == y:
        return []
    return [("fee", plain(x) + " " + left[0].currency, plain(y) + " " + right[0].currency)]


def f1(a, b, own, venue):
    diff = []
    for field in ("price", "quantity"):
        d = min(decimals(own, a.instrument, field), decimals(venue, a.instrument, field))
        x, y = getattr(a, field), getattr(b, field)
        if not agree(x, y, d):
            diff.append((field, x, y))
    for field in ("side", "order_id", "client_id", "liquidity"):
        x, y = getattr(a, field), getattr(b, field)
        if x is not None and y is not None and x != y:
            diff.append((field, x, y))
    if abs(a.time - b.time) > WINDOW:
        diff.append(("time", a.time, b.time))
    diff.extend(compare_fees([a], [b]))
    return finding("F1", "conflict" if diff else "match", [a], [b], diff)


def f2(left, right, own, venue, periods):
    symbol = left[0].instrument
    x = fill_total(left, own, symbol)
    y = fill_total(right, venue, symbol)
    if not x.same(y):
        smaller, more = (OWN, right) if x.value < y.value else (FILLS, left)
        complete = all(covered(periods, smaller, r.time) for r in more)
        return finding("F2", "conflict" if complete else "not_covered", left, right,
                       [("quantity", x.value, y.value)])

    diff = []
    a = sum(r.price * r.quantity for r in left)
    b = sum(r.price * r.quantity for r in right)
    if a != b or x.value != y.value:
        p, q = average(a, x.value), average(b, y.value)
        d = decimals(own, symbol, "price")
        if abs(p - q) >= unit(d) or (x.value == y.value and q.adjusted() + 1 + d < 5):
            diff.append(("average price", p, q))
    if sides(left) != sides(right):
        diff.append(("side", sides(left), sides(right)))
    diff.extend(compare_fees(left, right))
    return finding("F2", "conflict" if diff else "match", left, right, diff)


def nearby(a, b):
    return a.instrument == b.instrument and a.side == b.side and abs(a.time - b.time) <= WINDOW


def same_order(a, b):
    return a.instrument == b.instrument and a.certain is not None and a.certain == b.certain


def compare_fills(own, venue, periods):
    if not own or not venue:
        return
    used = set()
    disputed = set()
    for b in venue:
        if b.trade_id is None:
            continue
        claims = [a for a in own if a.instrument == b.instrument and a.trade_id == b.trade_id]
        if len(claims) == 1:
            a = claims[0]
            yield f1(a, b, own, venue)
            used.update([a, b])
        elif claims:
            for a in claims:
                yield finding("F3", "ambiguous", [a], [])
                used.add(a)
            disputed.add(b)  # F2 still has priority for this venue fill.

    # An unmatched trade ID can fall back only through an unidentified venue fill.
    groups = {}
    uncertain = []
    for a in own:
        if a in used:
            continue
        if a.trade_id is not None:
            eligible = same_order if a.certain is not None else nearby
            if not any(b.trade_id is None and eligible(a, b) for b in venue):
                continue
        if a.certain is None:
            uncertain.append(a)
        else:
            groups.setdefault((a.instrument, a.certain), []).append(a)

    for left in groups.values():
        right = [b for b in venue if b not in used and same_order(left[0], b)]
        if right:
            yield f2(left, right, own, venue, periods)
            used.update(left + right)

    for a in uncertain:
        yield finding("F3", "ambiguous", [a], [])
        used.add(a)
    for b in venue:
        if b not in used and (b in disputed or any(nearby(a, b) for a in uncertain)):
            yield finding("F3", "ambiguous", [], [b])
            used.add(b)

    for a in own:
        if a not in used:
            outcome = "missing" if covered(periods, FILLS, a.time) else "not_covered"
            yield finding("F4", outcome, [a], [])
    for b in venue:
        if b not in used:
            outcome = "missing" if covered(periods, OWN, b.time) else "not_covered"
            yield finding("F4", outcome, [], [b])


def contradict(group):
    # Exact copies have already been removed.
    seen = set()
    for r in group:
        if r.trade_id is not None:
            key = (r.trade_id, r.order_id, r.side)
            if key in seen:
                return True
            seen.add(key)
    return False


def possible_extra(order, r):
    if r.instrument != order.instrument or r.side != order.side or r.certain is not None:
        return False
    if r.client_id and not r.candidates and order.client_id and r.client_id != order.client_id:
        return False
    return order.time - WINDOW <= r.time <= order.status_time + WINDOW


def o3(order, orders, fills, comparison, periods):
    symbol = order.instrument
    if order.certain is not None:
        group = [r for r in fills if same_order(order, r)]
    elif comparison == SELF and order.client_id and not order.candidates:
        group = [r for r in fills if r.instrument == symbol and r.client_id == order.client_id]
    else:
        return finding("O3", "ambiguous", [order], [], comparison=comparison)

    if contradict(group):
        return finding("O3", "ambiguous", [order], [], comparison=comparison)

    def result(outcome, *differences):
        right = group if order.certain is not None else []
        return finding("O3", outcome, [order], right, differences, comparison)

    if any(r.side != order.side for r in group):
        return result("conflict", ("side", order.side, sides(group)))

    filled = fill_total(group, fills, symbol)
    quantity = Total(order.quantity, decimals(orders, symbol), 1) if order.quantity is not None else None
    if quantity and filled.value > quantity.value and not filled.same(quantity):
        return result("conflict", ("quantity", quantity.value, filled.value))
    if not order.final:
        return result("not_covered")

    if order.executed is not None:
        executed = Total(order.executed, decimals(orders, symbol, "executed"), 1)
    elif order.remaining is None:
        return result("match" if quantity and filled.same(quantity) else "not_covered")
    elif order.remaining == 0:
        executed = quantity
    else:
        d = max(quantity.places, decimals(orders, symbol, "remaining"))
        executed = Total(quantity.value - order.remaining, d, 2)

    if executed.same(filled):
        return result("match")
    diff = ("executed quantity", executed.value, filled.value)
    if executed.value < filled.value:
        return result("conflict", diff)
    filename = OWN if comparison == SELF else FILLS
    if not (covered(periods, filename, order.time) and covered(periods, filename, order.status_time)):
        return result("not_covered", diff)
    if order.reduce_only:
        return result("not_covered", diff)
    if any(possible_extra(order, r) for r in fills):
        return result("ambiguous", diff)
    return result("conflict" if group else "missing", diff)


def recompute(case):
    own_fills, own_orders, fills, orders = read_case(case["files"])
    periods = {name: (timestamp(start), timestamp(end))
               for name, (start, end) in case["complete"].items()}
    findings = list(compare_fills(own_fills, fills, periods))
    for comparison, order_rows, fill_rows in ((VENUE, orders, fills),
                                              (SELF, own_orders, own_fills),
                                              (CROSS, own_orders, fills)):
        if not fill_rows:
            continue
        for order in order_rows:
            # Any O1 candidate (including several) excludes this cross-check.
            if comparison == CROSS and any(v.instrument == order.instrument
                                           and v.order_id in order.candidates for v in orders):
                continue
            findings.append(o3(order, order_rows, fill_rows, comparison, periods))
    return {"findings": findings}


def main(source, destination):
    with open(source, encoding="utf-8") as stream:
        cases = json.load(stream, parse_float=Decimal)["cases"]
    with localcontext() as ctx:
        # A generous bound for these records. Fail on unintended rounding.
        ctx.prec = 100
        ctx.traps[Inexact] = True
        results = {case["name"]: recompute(case) for case in cases}
    with open(destination, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(results, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
