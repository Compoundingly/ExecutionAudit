"""Compare records and give each comparison one of five outcomes.

Principles: link only by an identifier, inside one venue, account and instrument. Say "missing" only
when the other file can prove absence. Say "not covered" whenever something needed is not known.
"""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from heapq import nsmallest
from operator import attrgetter

from .model import FINAL, OWN_LOG, REJECTED, VENUE_FILE
from .values import EXACT, ZERO, divide, show, show_time

MATCH, CONFLICT, MISSING, AMBIGUOUS, NOT_COVERED = (
    "match", "conflict", "missing", "ambiguous", "not_covered",
)
OUTCOMES = (CONFLICT, MISSING, AMBIGUOUS, NOT_COVERED, MATCH)

EQUAL, DIFFERENT, UNCHECKED = "equal", "different", "unchecked"  # verdicts on the fee of linked fills

INDEPENDENT = "own_log_against_venue"
INTERNAL = "venue_against_itself"
OWN_ONLY = "own_log_against_itself"

RULES = {
    "F1": "A fill in the own log and a fill at the venue with the same trade identifier must agree. A fee that cannot be compared is named as not checked.",
    "F2": "Fills without a trade identifier are compared per order, as totals.",
    "F3": "A fill without one certain partner is ambiguous. Possible partners are listed, never linked.",
    "F4": "A fill without a partner is missing only if the other file is stated to be complete for that time, account and instrument.",
    "O1": "An order in both lists with the same identifier must agree.",
    "O2": "An order without a partner is missing only if the other file is stated to be complete for that time, account and instrument.",
    "O3": "The executed quantity, original minus remaining, must equal the sum of the order's fills.",
    "O4": "Fills whose order is not in the venue's order list: the list does not prove absence.",
    "O5": "One order cannot have two different final states.",
    "D1": "The same record appears again. The extra copy is left out of every calculation.",
    "D2": "Records with the same identifier contradict each other.",
    "D3": "Identical fills without a trade identifier may be duplicates. Nothing was removed.",
    "D4": "Rows are not in time order. The recorded times are used, not the row order.",
    "D5": "An event without an instrument whose identifier occurs in several instruments is not used.",
    "D6": "The venue cut the file off. It proves no absence, whatever period it covers.",
    "D7": "Fills without an order identifier are linked to no order.",
    "D8": "The file does not state whether these fills come from a system order.",
    "D9": "Fills from a system order of the venue are shown apart and stay out of fill rate, slippage and timing.",
    "D10": "Fills without a trade identifier in a file that normally gives one.",
    "D11": "A complete period without a stated scope of records, accounts and instruments proves no absence.",
    "U1": "All compared quantities differ by the same factor, which suggests another unit.",
    "U2": "All compared times differ by the same offset, which suggests another time zone.",
}
ANY = object()
MAX_CANDIDATES = 10
MAX_COMPARED = 100  # crafted files can give thousands of records one identifier
# A coarser number counts as the same value rounded only if at least this many digits remain.
MIN_ROUNDED_DIGITS = 5


class Finding:
    __slots__ = (
        "outcome", "rule", "comparison", "kind", "key", "time", "message", "fields",
        "left", "right", "candidates", "candidate_count", "fee",
    )

    def __init__(self, outcome, rule, comparison, kind, key, time, message="", fields=(),
                 left=(), right=(), candidates=(), candidate_count=0, fee=None):
        self.outcome, self.rule, self.comparison, self.kind = outcome, rule, comparison, kind
        self.key, self.time, self.message, self.fields = key, time, message, fields
        self.left, self.right = left, right
        self.candidates, self.candidate_count = candidates, candidate_count
        self.fee = fee  # (EQUAL, DIFFERENT or UNCHECKED, reason) if fills were linked


class Note:
    """Something about the data itself, not about an agreement between two records."""

    __slots__ = ("rule", "message", "refs")

    def __init__(self, rule, message, refs):
        self.rule, self.message, self.refs = rule, message, refs


def scope(record):
    return (record.venue, record.account, record.instrument)


def total(values):
    result = ZERO
    for value in values:
        result = EXACT.add(result, value)
    return result


def notional(fills):
    return total(EXACT.multiply(f.price, f.quantity) for f in fills)


class Precision:
    """How many decimals a file uses for one field of one instrument. Looked up only on a difference."""

    def __init__(self, sources):
        self.records = {s.sha256: s for s in sources}
        self.known = {}

    def decimals(self, record, field):
        key = (record.file, type(record), record.instrument, field)
        if key not in self.known:
            source = self.records[record.file]
            same_kind = source.fills if type(record) is type((source.fills or [None])[0]) else source.orders
            self.known[key] = max(
                (-value.as_tuple().exponent for r in same_kind if r.instrument == record.instrument
                 and (value := getattr(r, field)) is not None),
                default=0,
            )
        return self.known[key]

    def agree(self, a, b, field):
        """Equal, or equal once the finer value is cut to the decimals of the coarser file."""
        x, y = getattr(a, field), getattr(b, field)
        if x == y:
            return True
        places = min(self.decimals(a, field), self.decimals(b, field))
        coarse = min(abs(x), abs(y))
        if coarse == 0 or coarse.adjusted() + 1 + places < MIN_ROUNDED_DIGITS:
            return False
        difference = abs(EXACT.subtract(x, y))
        return difference < EXACT.scaleb(1, -places) and (
            x == EXACT.scaleb(EXACT.scaleb(x, places).to_integral_value(), -places)
            or y == EXACT.scaleb(EXACT.scaleb(y, places).to_integral_value(), -places)
        )


    def sums_agree(self, x, terms_x, y, terms_y):
        """Equal, or equal within what rounding every number of the coarser file can add up to.

        terms are (records, field): every number that went into the sum.
        """
        if x == y:
            return True
        sizes = [(max(self.decimals(r, field) for records, field in terms for r in records[:1]), sum(len(r) for r, _ in terms))
                 for terms in (terms_x, terms_y) if any(r for r, _ in terms)]
        if len(sizes) < 2 or sizes[0][0] == sizes[1][0]:
            return False
        places, count = min(sizes)
        least = min(abs(x), abs(y))
        if least == 0 or least.adjusted() + 1 + places < MIN_ROUNDED_DIGITS:
            return False
        return abs(EXACT.subtract(x, y)) < EXACT.multiply(count, EXACT.scaleb(1, -places))


class Side:
    """All records of one role, without repeated copies, with the lookups the rules need."""

    def __init__(self, sources, notes):
        self.sources = sources
        self.notes = notes
        self.coverage = defaultdict(list)
        self.contradicting = set()
        for source in sources:
            for kind, coverage in source.coverage.items():
                self.coverage[kind].append(coverage)
        self.fills = self.without_copies([f for s in sources for f in s.fills], "fill")
        self.orders = self.without_copies([o for s in sources for o in s.orders], "order")
        self.events = self.without_copies([e for s in sources for e in s.events], "event")
        self.by_trade, self.by_order, self.by_client = defaultdict(list), defaultdict(list), defaultdict(list)
        for fill in self.fills:
            if fill.trade_id:
                self.by_trade[scope(fill), fill.trade_id].append(fill)
            if fill.order_id:
                self.by_order[scope(fill), fill.order_id].append(fill)
            if fill.client_id:
                self.by_client[scope(fill), fill.client_id].append(fill)

    def without_copies(self, records, kind):
        first, kept = {}, []
        groups = defaultdict(list)
        for record in sorted(records, key=attrgetter("ref")):
            content = record.content(record)
            identified = record.trade_id if kind == "fill" else record.order_id or record.client_id
            if identified and content in first:
                self.notes.append(Note("D1", f"The same {kind} appears again.", (first[content].ref, record.ref)))
                continue
            if content in first:
                self.notes.append(Note("D3", f"Two identical {kind}s without an identifier.", (first[content].ref, record.ref)))
            first.setdefault(content, record)
            kept.append(record)
            if kind == "fill" and identified:
                groups[scope(record), record.trade_id, record.order_id, record.side].append(record)
        for group in groups.values():
            if len(group) > 1:
                self.notes.append(Note(
                    "D2", f"{len(group)} different fills have the trade identifier {group[0].trade_id}.",
                    tuple(r.ref for r in group),
                ))
                self.contradicting.update(r.ref for r in group)
        return kept

    def proves(self, kind, record, margin, *times):
        """One file whose stated scope holds this record must cover all the times, without a gap between them."""
        return any(coverage.covers(record) and all(coverage.includes(t, margin) for t in times) for coverage in self.coverage[kind])


class Orderless:
    """Venue fills that name no order, by instrument, side and time. Work stays linear in crafted files."""

    def __init__(self, fills, margin):
        self.margin, self.ranges = margin, defaultdict(list)
        self.fills = defaultdict(list)
        for fill in sorted(fills, key=lambda f: (f.time, f.ref)):
            self.fills[scope(fill), fill.side].append(fill)
        self.times = {key: [f.time for f in found] for key, found in self.fills.items()}

    def near(self, key, own):
        times = self.times.get(key, ())
        start = bisect_left(times, min(f.time for f in own) - self.margin)
        end = bisect_right(times, max(f.time for f in own) + self.margin)
        if start < end:
            self.ranges[key].append((start, end))
        return self.fills[key][start:min(end, start + MAX_COMPARED)] if start < end else [], end - start

    def reached(self):
        """Every fill that was a possible partner, each once."""
        for key, ranges in self.ranges.items():
            position = 0
            for start, end in sorted(ranges):
                yield from (f.ref for f in self.fills[key][max(start, position):end])
                position = max(position, end)


class Reconciliation:
    def __init__(self, sources, margin):
        self.margin = margin
        self.findings, self.not_compared = [], []
        self.notes = [Note(rule, text, tuple((s.sha256, row) for row in rows)) for s in sources for rule, text, rows in s.notes]
        self.place_events(sources)
        self.own = Side([s for s in sources if s.role == OWN_LOG], self.notes)
        self.venue = Side([s for s in sources if s.role == VENUE_FILE], self.notes)
        self.precision = Precision(sources)
        self.factors, self.offsets = {}, []
        self.aliases = self.client_aliases()
        self.unassigned = {}
        for side in (self.own, self.venue):
            self.assign_fills(side)

    def run(self):
        self.note_row_order()
        self.own_orders = self.current_orders(self.own, OWN_ONLY)
        self.venue_orders = self.current_orders(self.venue, INTERNAL)
        if self.own.fills and self.venue.fills:
            self.compare_fills()
        else:
            self.skip("fills", self.own.fills, self.venue.fills)
        linked = set()
        if self.own_orders and self.venue_orders:
            linked = self.compare_orders()
        else:
            self.skip("orders", self.own_orders, self.venue_orders)
        if self.venue_orders and self.venue.fills:
            self.check_quantities(self.venue_orders, self.venue, INTERNAL)
            self.fills_without_order()
        if self.own_orders and self.own.fills:
            self.check_quantities(self.own_orders, self.own, OWN_ONLY)
        if self.own_orders and self.venue.fills:
            rest = [o for o in self.own_orders if o.ref not in linked]
            self.check_quantities(rest, self.venue, INDEPENDENT)
        self.hints()
        return self

    def add(self, *args, **kwargs):
        self.findings.append(Finding(*args, **kwargs))

    def skip(self, what, own, venue):
        if own and not venue:
            self.not_compared.append(f"The {what} in the own log were not compared: no venue file lists {what}.")
        elif venue and not own:
            self.not_compared.append(f"The venue's {what} were not compared: no own log lists {what}.")

    # identifiers

    def place_events(self, sources):
        """An event that names no instrument takes it from the records with its identifier."""
        known, open_events = defaultdict(set), []
        for source in sources:
            for r in (*source.fills, *source.orders, *source.events):
                if r.instrument is None:
                    open_events.append(r)
                    continue
                for kind, name in (("order", r.order_id), ("client", r.client_id)):
                    if name:
                        known[r.venue, r.account, kind, name].add(r.instrument)
        unclear = []
        for e in open_events:
            found = known.get((e.venue, e.account, "order", e.order_id)) \
                or known.get((e.venue, e.account, "client", e.client_id), ())
            if len(found) == 1:
                e.instrument = min(found)
            elif found:
                unclear.append(e.ref)
        if unclear:
            self.notes.append(Note("D5", f"{len(unclear)} events name no instrument, and their identifier occurs in "
                                   "several. They were not used.", tuple(sorted(unclear)[:MAX_CANDIDATES])))

    def client_aliases(self):
        """Venue order identifiers seen together with a client identifier, in any file."""
        found = defaultdict(set)
        for side in (self.own, self.venue):
            for record in (*side.orders, *side.events, *side.fills):
                if record.client_id and record.order_id:
                    found[scope(record), record.client_id].add(record.order_id)
        return found

    def order_ids(self, record):
        """The venue order identifiers a record may mean. More than one is ambiguous."""
        if record.order_id:
            return {record.order_id}
        if record.client_id:
            return self.aliases.get((scope(record), record.client_id), set())
        return set()

    def assign_fills(self, side):
        """Find the order of fills that do not name it. What stays open could belong to several orders."""
        times = self.unassigned[side] = defaultdict(list)
        for fill in side.fills:
            if fill.order_id:
                continue
            ids = self.order_ids(fill)
            if len(ids) == 1:
                side.by_order[scope(fill), min(ids)].append(fill)
            else:
                for name in {None if ids else fill.client_id, ANY}:
                    times[scope(fill), fill.side, name].append(fill.time)
        for found in times.values():
            found.sort()

    def may_have_more_fills(self, order, side):
        """Is there a fill in the order's lifetime that names no certain order?"""
        for name in (None, order.client_id) if order.client_id else (ANY,):
            times = self.unassigned[side].get((scope(order), order.side, name), ())
            if bisect_left(times, order.time - self.margin) < bisect_right(times, order.status_time + self.margin):
                return True
        return False

    # orders: rows and events to one current state

    def current_orders(self, side, comparison):
        groups, result = defaultdict(list), []
        for order in side.orders:
            ids = self.order_ids(order)
            if len(ids) == 1:
                groups[scope(order), "id", min(ids)].append(order)
            elif order.client_id:
                groups[scope(order), "client", order.client_id].append(order)
            else:
                result.append(order)
        events = defaultdict(list)
        for event in side.events:
            ids = self.order_ids(event)
            key = min(ids) if len(ids) == 1 else event.client_id
            events[scope(event), key].append(event)
        for (where, _, identity), rows in groups.items():
            result.append(self.current_state(rows, events.get((where, identity), ()), comparison))
        return sorted(result, key=lambda o: o.ref)

    def current_state(self, rows, events, comparison):
        latest = max(rows, key=lambda o: (o.status_time or o.time, o.status in FINAL, o.ref))
        if len({(r.side, r.quantity, r.limit_price) for r in rows}) > 1:
            self.notes.append(Note("D2", "Rows of one order differ in side, quantity or limit price. The latest is used.",
                                   tuple(sorted(r.ref for r in rows))))
        states = [(r.status_time, r) for r in rows if r.status] + [(e.time, e) for e in events]
        if len(rows) == 1 and not events:
            return latest
        timed = sorted((s for s in states if s[0] is not None), key=lambda s: (s[0], s[1].status in FINAL))
        final = {r.status for _, r in states if r.status in FINAL}
        reopened = any(
            a[1].status in FINAL and b[1].status not in FINAL for a, b in zip(timed, timed[1:])
        )
        if len(final) > 1 or reopened:
            refs = tuple(sorted(r.ref for _, r in states))
            names = ", ".join(f"{r.source_status} at {show_time(t) or 'unknown time'}" for t, r in (timed or states))
            self.add(CONFLICT, "O5", comparison, "order", latest.order_id or latest.client_id, latest.time,
                     f"The records give this order contradicting states: {names}.", left=refs)
            return self.copy(latest, status=None, status_time=None)
        if timed and timed[-1][1].status and timed[-1][1] is not latest:
            when, state = timed[-1]
            if latest.status not in FINAL or state.status in FINAL:
                return self.copy(latest, status=state.status, source_status=state.source_status, status_time=when)
        return latest

    @staticmethod
    def copy(order, **changes):
        return type(order)(**{n: getattr(order, n) for n in order.__slots__} | changes)

    # fills

    def compare_fills(self):
        claims, waiting, unsure = defaultdict(list), [], []
        self.unnamed_orders, self.unnamed_times = set(), defaultdict(list)
        self.unnamed_loose = defaultdict(list)  # neither a trade nor an order identifier
        for fill in sorted(self.venue.fills, key=attrgetter("time")):
            if not fill.trade_id:
                self.unnamed_orders.add((scope(fill), fill.order_id))
                self.unnamed_times[scope(fill), fill.side].append(fill.time)
                if not self.order_ids(fill):
                    self.unnamed_loose[scope(fill), fill.side].append(fill.time)
        for own in self.own.fills:
            if not own.trade_id:
                waiting.append(own)
                continue
            options = self.venue.by_trade.get((scope(own), own.trade_id), ())
            if 1 < len(options) <= MAX_COMPARED:
                options = [v for v in options if v.side == own.side
                           and own.order_id in (None, v.order_id)] or options
            if not options and self.has_unnamed_partner(own):
                waiting.append(own)
            elif not options:
                self.absent(own, self.venue, INDEPENDENT, left=True)
            elif len(options) == 1:
                claims[options[0].ref].append((own, options[0]))
            else:
                unsure.append((own, options, "Several venue fills have this trade identifier."))
        used, touched = set(), set()
        for pairs in claims.values():
            if len(pairs) == 1:
                used.add(pairs[0][1].ref)
                self.compare_pair(*pairs[0])
            else:
                for own, partner in pairs:
                    unsure.append((own, [partner], "Several own fills claim the same venue fill."))
        used |= self.compare_totals(waiting, used, unsure, touched)
        marked = set()
        for own, options, reason, *count in unsure:
            if id(options) not in marked:  # many own fills can share one list
                marked.add(id(options))
                touched.update(v.ref for v in options)
            near = nsmallest(MAX_CANDIDATES, options[:MAX_COMPARED], key=lambda v: (abs(v.time - own.time), v.ref))
            self.add(AMBIGUOUS, "F3", INDEPENDENT, "fill", own.trade_id or own.order_id, own.time, reason,
                     left=(own.ref,), candidates=tuple(v.ref for v in near),
                     candidate_count=count[0] if count else len(options))
        for fill in self.venue.fills:
            if fill.ref in used:
                continue
            if fill.ref in touched:
                self.add(AMBIGUOUS, "F3", INDEPENDENT, "fill", fill.trade_id, fill.time,
                         "This venue fill is a possible partner of an own fill that cannot be linked with certainty.",
                         right=(fill.ref,))
            else:
                self.absent(fill, self.own, INDEPENDENT, left=False)

    def has_unnamed_partner(self, own):
        """Could this own fill be one that the venue lists without a trade identifier?"""
        ids = self.order_ids(own)
        if len(ids) == 1 and (scope(own), min(ids)) in self.unnamed_orders:
            return True
        times = (self.unnamed_loose if len(ids) == 1 else self.unnamed_times).get((scope(own), own.side), ())
        return bisect_left(times, own.time - self.margin) < bisect_right(times, own.time + self.margin)

    def absent(self, fill, other, comparison, left):
        where = "venue file" if left else "own log"
        proven = other.proves("fill", fill, self.margin, fill.time)
        system = f" The venue marks this fill as {fill.system_type}, a system order." if fill.system_type else ""
        self.add(
            MISSING if proven else NOT_COVERED, "F4", comparison, "fill", fill.trade_id or fill.order_id, fill.time,
            (f"The {where} covers this time but has no such fill." if proven
             else f"The {where} does not prove that it is complete at this time.") + system,
            **{"left" if left else "right": (fill.ref,)},
        )

    def compare_pair(self, own, venue):
        fields = []
        for field in ("price", "quantity"):
            if not self.precision.agree(own, venue, field):
                fields.append((field, show(getattr(own, field)), show(getattr(venue, field))))
        for field in ("side", "order_id", "client_id", "liquidity"):
            a, b = getattr(own, field), getattr(venue, field)
            if a and b and a != b:
                fields.append((field, a, b))
        if abs(own.time - venue.time) > self.margin:
            fields.append(("time", show_time(own.time), show_time(venue.time)))
        fee, difference = self.compare_fees([own], [venue])
        fields += difference
        self.watch(own, venue)
        self.add(CONFLICT if fields else MATCH, "F1", INDEPENDENT, "fill", own.trade_id, venue.time,
                 "The same fill is recorded differently." if fields else "", tuple(fields),
                 (own.ref,), (venue.ref,), fee=fee)

    def watch(self, own, venue):
        """Remember whether every pair differs by one factor or one time offset."""
        factor = None if own.quantity == venue.quantity else divide(venue.quantity, own.quantity)
        known, refs = self.factors.setdefault(own.instrument, (factor, []))
        self.factors[own.instrument] = (factor if factor == known else None, refs)
        refs.append(own.ref)
        self.offsets.append((own.time - venue.time, own.ref))

    @staticmethod
    def compare_fees(own, venue):
        """The verdict on the fees of linked fills, and the difference if there is one.

        Compared are the amounts charged, with their sign, if every fill gives one and each side names one
        currency. Everything else is unchecked and says why. An unchecked fee is never an agreement.
        """
        a, b = ({(c, k) for f in fills for _, c, k in f.fees} for fills in (own, venue))
        nameless = [any(c is None for c, _ in found) for found in (a, b)]
        reason = (
            "Neither file gives a fee." if not a and not b
            else "The own log gives no fee." if not a
            else "The venue file gives no fee." if not b
            else "Not every fill gives a fee." if not all(f.fees for f in (*own, *venue))
            else "Neither file states the currency of its fee." if all(nameless)
            else "The own log does not state the currency of its fee." if nameless[0]
            else "The venue file does not state the currency of its fee." if nameless[1]
            else "The fees have several currencies or parts." if len(a) > 1 or len(b) > 1
            else "The two files give different kinds of fees." if min(a)[1] != min(b)[1]
            else None
        )
        if reason:
            return (UNCHECKED, reason), []
        (currency, _), (other, _) = *a, *b
        x, y = total(v for f in own for v, _, _ in f.fees), total(v for f in venue for v, _, _ in f.fees)
        if (x, currency) == (y, other):
            return (EQUAL, None), []
        return (DIFFERENT, None), [("fee" if currency == other else "fee_currency", f"{show(x)} {currency}", f"{show(y)} {other}")]

    def compare_totals(self, waiting, used, unsure, touched):
        """Own fills without a trade identifier: compare per order, otherwise look for candidates."""
        groups, loose, taken = defaultdict(list), [], set()
        for own in waiting:
            ids = self.order_ids(own)
            if len(ids) == 1:
                groups[scope(own), min(ids)].append(own)
            else:
                loose.append(own)
        orderless = Orderless([f for f in self.venue.fills if f.ref not in used and not self.order_ids(f)], self.margin)
        for (where, order_id), own in groups.items():
            venue = [v for v in self.venue.by_order.get((where, order_id), ()) if v.ref not in used]
            if orderless.fills and total(f.quantity for f in own) > total(v.quantity for v in venue):
                near, count = orderless.near((where, own[0].side), own)
                if count:
                    options = venue[:MAX_COMPARED] + near
                    unsure += [(f, options, "The venue's file gives no order for some fills at this time, so the partner of "
                                "this fill is not certain.", len(venue) + count) for f in own]
                    touched.update(v.ref for v in venue)
                    continue
            if not venue:
                for fill in own:
                    self.absent(fill, self.venue, INDEPENDENT, left=True)
                continue
            if any(v.ref in self.venue.contradicting for v in venue):
                unsure += [(f, venue, "The venue's fills for this order contradict each other.") for f in own]
                continue
            taken.update(v.ref for v in venue)
            self.compare_group(order_id, own, venue)
        touched.update(orderless.reached())
        if loose:
            self.look_for_candidates(loose, used | taken, unsure, touched)
        return taken

    def compare_group(self, order_id, own, venue):
        a, b = total(f.quantity for f in own), total(f.quantity for f in venue)
        fields = []
        outcome, message = MATCH, ""
        if not self.precision.sums_agree(a, [(own, "quantity")], b, [(venue, "quantity")]):
            fields.append(("quantity", show(a), show(b)))
            fee = UNCHECKED, "The quantities differ, so the fees were not compared."
            extra, other = (own, self.venue) if a > b else (venue, self.own)
            if all(other.proves("fill", f, self.margin, f.time) for f in extra):
                outcome, message = CONFLICT, "The fills of this order do not add up to the same quantity."
            else:
                outcome = NOT_COVERED
                message = "The quantities differ, but the file with less does not prove that it is complete."
        else:
            x, y = notional(own), notional(venue)
            if x != y:
                mean = [divide(x, a), divide(y, b)]
                places = max(self.precision.decimals(f, "price") for f in own)
                coarse = a == b and mean[1].adjusted() + 1 + places < MIN_ROUNDED_DIGITS
                if abs(mean[0] - mean[1]) >= EXACT.scaleb(1, -places) or coarse:
                    fields.append(("average price", show(mean[0]), show(mean[1])))
            sides = {f.side for f in own}, {f.side for f in venue}
            if sides[0] != sides[1]:
                fields.append(("side", *("/".join(sorted(s)) for s in sides)))
            fee, difference = self.compare_fees(own, venue)
            fields += difference
            if fields:
                outcome, message = CONFLICT, "The totals of this order are recorded differently."
        self.add(outcome, "F2", INDEPENDENT, "fill", order_id, min(f.time for f in venue), message, tuple(fields),
                 tuple(f.ref for f in own), tuple(f.ref for f in venue), fee=fee)

    def look_for_candidates(self, loose, used, unsure, touched):
        """Venue fills of the same instrument and side within the tolerated time. Work stays linear."""
        free = defaultdict(list)
        for fill in self.venue.fills:
            if fill.ref not in used:
                free[scope(fill), fill.side].append(fill)
        for fills in free.values():
            fills.sort(key=lambda f: (f.time, f.ref))
        times = {key: [f.time for f in fills] for key, fills in free.items()}
        reached = defaultdict(int)  # position up to which the fills of a key are already marked
        for own in sorted(loose, key=lambda f: (f.time, f.ref)):
            key = scope(own), own.side
            known = times.get(key, ())
            start, end = bisect_left(known, own.time - self.margin), bisect_right(known, own.time + self.margin)
            for fill in free[key][max(start, reached[key]):end]:
                touched.add(fill.ref)
            reached[key] = max(reached[key], end)
            middle = bisect_left(known, own.time, start, end)
            near = free[key][max(start, middle - MAX_CANDIDATES):min(end, middle + MAX_CANDIDATES)]
            unsure.append((own, near, "This fill has no identifier that links it to one venue fill.", end - start))

    # orders

    def compare_orders(self):
        venue, linked, reached = {}, set(), set()
        for order in self.venue_orders:
            venue[scope(order), order.order_id] = order
        by_client = {}  # venue orders a client identifier may mean, looked up once each

        def named(own):
            key = scope(own), own.client_id
            if key not in by_client:
                ids = self.aliases.get(key, ())
                by_client[key] = [venue[scope(own), i] for i in sorted(ids) if (scope(own), i) in venue][:MAX_COMPARED]
            return by_client[key]

        for own in self.own_orders:
            contradicts = False
            if not own.order_id:
                options = named(own) if own.client_id else []
            else:
                known = venue.get((scope(own), own.order_id))
                options = [known] if known else []
                if own.client_id and not (known and known.client_id in (None, own.client_id)):
                    others = [o for o in named(own) if o.order_id != own.order_id]
                    options += others
                    contradicts = bool(others)
            name = own.order_id or own.client_id
            if len(options) == 1 and not contradicts:
                linked.add(own.ref)
                reached.add(options[0].ref)
                self.compare_order(own, options[0])
            elif options:
                linked.add(own.ref)
                reached.update(o.ref for o in options)
                self.add(AMBIGUOUS, "O1", INDEPENDENT, "order", name, own.time,
                         "The identifiers of this order do not lead to one certain venue order.", left=(own.ref,),
                         candidates=tuple(o.ref for o in options[:MAX_CANDIDATES]), candidate_count=len(options))
            elif not name:
                self.add(AMBIGUOUS, "O1", INDEPENDENT, "order", None, own.time,
                         "This order has no identifier.", left=(own.ref,))
            elif own.status == REJECTED:
                self.add(NOT_COVERED, "O2", INDEPENDENT, "order", name, own.time,
                         "A rejected order need not appear in the venue's records.", left=(own.ref,))
            else:
                self.absent_order(own, self.venue, name, left=True)
        for order in self.venue_orders:
            if order.ref not in reached:
                self.absent_order(order, self.own, order.order_id, left=False)
        return linked

    def absent_order(self, order, other, name, left):
        where = "venue file" if left else "own log"
        proven = other.proves("order", order, self.margin, order.time)
        self.add(MISSING if proven else NOT_COVERED, "O2", INDEPENDENT, "order", name, order.time,
                 f"The {where} covers this time but has no such order." if proven
                 else f"The {where} does not prove that it is complete at this time.",
                 **{"left" if left else "right": (order.ref,)})

    def compare_order(self, own, venue):
        fields = []
        for field in ("quantity", "limit_price"):
            if None not in (getattr(own, field), getattr(venue, field)) and not self.precision.agree(own, venue, field):
                fields.append((field, show(getattr(own, field)), show(getattr(venue, field))))
        for field in ("side", "reduce_only"):
            a, b = getattr(own, field), getattr(venue, field)
            if None not in (a, b) and a != b:
                fields.append((field, str(a).lower(), str(b).lower()))
        if own.status in FINAL and venue.status in FINAL:
            if own.status != venue.status:
                fields.append(("status", own.source_status, venue.source_status))
            if None not in (own.remaining, venue.remaining) and not self.precision.agree(own, venue, "remaining"):
                fields.append(("remaining", show(own.remaining), show(venue.remaining)))
        if abs(own.time - venue.time) > self.margin:
            fields.append(("time", show_time(own.time), show_time(venue.time)))
        self.add(CONFLICT if fields else MATCH, "O1", INDEPENDENT, "order", own.order_id or venue.order_id,
                 venue.time, "The same order is recorded differently." if fields else "", tuple(fields),
                 (own.ref,), (venue.ref,))

    def check_quantities(self, orders, side, comparison):
        for order in orders:
            ids = self.order_ids(order)
            name = order.order_id or order.client_id
            if side is self.own and not ids and order.client_id:
                fills = side.by_client.get((scope(order), order.client_id), [])
            elif len(ids) != 1:
                self.add(AMBIGUOUS, "O3", comparison, "order", name, order.time,
                         "This order has no identifier that leads to one venue order.", left=(order.ref,))
                continue
            else:
                fills = side.by_order.get((scope(order), min(ids)), [])
            if any(f.ref in side.contradicting for f in fills):
                self.add(AMBIGUOUS, "O3", comparison, "order", name, order.time,
                         "Some fills of this order contradict each other.", left=(order.ref,),
                         candidates=tuple(f.ref for f in fills[:MAX_CANDIDATES]), candidate_count=len(fills))
                continue
            outcome, message, fields = self.quantity_outcome(order, fills, side)
            self.add(outcome, "O3", comparison, "order", name, order.time, message, fields,
                     (order.ref,), tuple(f.ref for f in fills))

    def quantity_outcome(self, order, fills, side):
        sides = "/".join(sorted({f.side for f in fills}))
        if fills and sides != order.side:
            return CONFLICT, "Not all fills of this order are on its side.", (("side", order.side, sides),)
        filled = total(f.quantity for f in fills)
        parts = [(fills, "quantity")]

        def same(value, *names):
            return self.precision.sums_agree(value, [([order], n) for n in names], filled, parts)

        if order.quantity is not None and filled > order.quantity and not same(order.quantity, "quantity"):
            return CONFLICT, "The fills add up to more than the order's quantity.", (
                ("quantity", show(order.quantity), show(filled)),)
        if order.status not in FINAL:
            return NOT_COVERED, "The order's final state is not known.", ()
        if order.executed is not None:
            executed, names = order.executed, ["executed"]
        elif order.remaining is not None:
            executed, names = EXACT.subtract(order.quantity, order.remaining), ["quantity", *(["remaining"] if order.remaining else [])]
        elif order.status == REJECTED:
            executed, names = ZERO, ["quantity"]
        elif filled == order.quantity or order.quantity is not None and same(order.quantity, "quantity"):
            return MATCH, "", ()
        else:
            return NOT_COVERED, (
                f"{show(filled)} of {show(order.quantity) or 'an unstated quantity'} has fills. The order does not say how much "
                f"remained, and the state {order.source_status!r} does not prove a full execution."), ()
        if same(executed, *names):
            return MATCH, "", ()
        fields = (("executed quantity", show(executed), show(filled)),)
        if executed < filled:
            return CONFLICT, "The fills add up to more than the order says was executed.", fields
        if order.status_time is None:
            return NOT_COVERED, "The order does not say when it ended, so the list of fills cannot prove that it is " \
                "complete for its lifetime.", fields
        if not side.proves("fill", order, self.margin, order.time, order.status_time):
            return NOT_COVERED, "The list of fills does not prove that it is complete for this order's lifetime.", fields
        if order.reduce_only:
            return NOT_COVERED, (
                "Quantity check not available: a venue can shrink a reduce-only order without a fill, "
                "so original minus remaining is not the executed quantity."), fields
        if self.may_have_more_fills(order, side):
            return AMBIGUOUS, "The fills found are less than the order says was executed, but other fills at that " \
                "time name no certain order and may belong to it.", fields
        hint = "" if order.reduce_only is False else " If this was a reduce-only order, it may have shrunk without a fill."
        if not fills:
            return MISSING, "The order was executed in part or in full, but no fill was found." + hint, fields
        return CONFLICT, "The fills add up to less than the order says was executed." + hint, fields

    def fills_without_order(self):
        known = {(scope(o), o.order_id) for o in self.venue_orders}
        for (where, order_id), fills in self.venue.by_order.items():
            if (where, order_id) not in known:
                self.add(NOT_COVERED, "O4", INTERNAL, "order", order_id, min(f.time for f in fills),
                         "The order of these fills is not in the order list. The list has a row limit and "
                         "does not prove absence.", right=tuple(f.ref for f in fills))

    # notes

    def note_row_order(self):
        for source in self.own.sources:
            records = sorted((*source.fills, *source.orders, *source.events), key=lambda r: r.row)
            late = tuple(b.ref for a, b in zip(records, records[1:]) if b.time < a.time)
            if late:
                self.notes.append(Note("D4", f"{len(late)} rows are earlier than the row before them.", late[:MAX_CANDIDATES]))

    def hints(self):
        for instrument, (factor, refs) in sorted(self.factors.items()):
            if factor is not None and len(refs) >= 2:
                self.notes.append(Note(
                    "U1", f"{instrument}: every venue quantity is {show(factor)} times the quantity in the own log. "
                    "Are they in different units?", tuple(refs[:MAX_CANDIDATES])))
        if len(self.offsets) >= 2:
            low, high = min(self.offsets)[0], max(self.offsets)[0]
            quarter = 900_000_000_000
            nearest = (low + quarter // 2) // quarter * quarter
            if nearest and abs(low - nearest) <= self.margin and high - low <= self.margin:
                minutes = abs(nearest) // 60_000_000_000
                self.notes.append(Note(
                    "U2", f"Every time in the own log is about {minutes} minutes "
                    f"{'later' if nearest > 0 else 'earlier'} than at the venue. Is a time zone wrong?",
                    tuple(ref for _, ref in self.offsets[:MAX_CANDIDATES])))
