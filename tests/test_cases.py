"""The acceptance cases. Expected answers were worked out by hand, see the comments."""
import unittest

from synthetic import (
    Input, analyze, as_file, complete, covers, hl_fill, hl_order, kraken, notes, outcomes, own,
)

INTERNAL = "venue_against_itself"


class AcceptanceCases(unittest.TestCase):
    @covers("GA-3")
    def test_01_missing_and_duplicate(self):
        # Venue: T1, T2. Own log: T1 twice, and T3 which the venue does not have.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0), ("T2", "O2", "10:00:00", "buy", 100, 1, 0))
        one = dict(at="09:00:00", quantity=1, price=100, order_id="O1", trade_id="T1")
        log = own(one, one, dict(at="11:00:00", quantity=1, price=100, order_id="O3", trade_id="T3"))
        result = analyze([venue, log], complete(venue, log))
        self.assertEqual(outcomes(result), {("F1", "match"): 1, ("F4", "missing"): 2})
        self.assertEqual(notes(result), ["D1"])
        # The copy does not count: the own log bought 1 (T1) + 1 (T3) = 2.
        self.assertEqual(result.content["metrics"]["own_fills"][0]["buy"]["quantity"], "2")
        sides = {f["identifier"]: bool(f["left"]) for f in result.content["findings"]}
        self.assertEqual(sides, {"SYN-T2": False, "SYN-T3": True})

    def test_02_events_out_of_order(self):
        # The cancel row stands before the open row. By time the order ended cancelled with 3 of 5 left: 2 done.
        venue = kraken(("T1", "O1", "09:00:10", "buy", 100, 2, 0))
        log = own(
            dict(record="event", at="09:10:00", status="cancelled", order_id="O1", side=""),
            dict(record="event", at="09:00:01", status="open", order_id="O1", side=""),
            dict(record="order", at="09:00:00", quantity=5, price=100, order_id="O1", remaining_quantity=3),
        )
        result = analyze([venue, log], complete(venue))
        self.assertEqual(outcomes(result), {("O3", "match"): 1})
        self.assertEqual(notes(result), ["D4"])

    @covers("GA-5")
    def test_03_partial_fills(self):
        # 1 x 100 + 2 x 101 + 1 x 104 = 406 for 4, so the average is 101.5. Fees 0.1 + 0.2 + 0.1 = 0.4.
        # The log has one total row without a trade identifier.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, "0.1"), ("T2", "O1", "09:00:01", "buy", 101, 2, "0.2"),
                       ("T3", "O1", "09:00:02", "buy", 104, 1, "0.1"))
        log = own(dict(record="order", at="09:00:00", quantity=4, price=104, order_id="O1", status="filled", remaining_quantity=0),
                  dict(at="09:00:02", quantity=4, price="101.5", order_id="O1"))
        result = analyze([venue, log], complete(venue, log))
        self.assertEqual(outcomes(result), {("F2", "match"): 1, ("O3", "match"): 1})
        metric = result.content["metrics"]["venue_fills"][0]
        self.assertEqual(metric["buy"], {"fills": 3, "quantity": "4", "notional": "406", "average_price": "101.5"})
        self.assertEqual(metric["fees"]["by_currency"], [{"amount": "0.4", "currency": None, "kind": "trading"}])
        rate = result.content["metrics"]["orders"]["fill_rate"]["own_log_against_venue"][0]
        self.assertEqual((rate["ordered"], rate["executed"], rate["rate"]), ("4", "4", "1"))

    @covers("GA-2")
    def test_04_ambiguous_identifiers(self):
        # Two venue orders carry the same client identifier. The log knows only that identifier.
        orders = as_file([hl_order(1, 0, "5", "5", "canceled", 60, cloid="0xSYN"), hl_order(2, 10, "5", "5", "canceled", 60, cloid="0xSYN")])
        row = "order,2026-01-05T09:00:00Z,SYN,buy,5,10,0xSYN,cancelled"
        log = Input("synthetic-own-log.csv", f"record,time,instrument,side,quantity,price,client_order_id,status\n{row}\n".encode())
        result = analyze([orders, log])
        self.assertEqual(outcomes(result)["O1", "ambiguous"], 1)
        self.assertNotIn(("O1", "match"), outcomes(result))
        finding = next(f for f in result.content["findings"] if f["rule"] == "O1")
        self.assertEqual([c["row"] for c in finding["candidates"]], [1, 2])

    @covers("GA-2")
    def test_04b_fill_without_identifier_is_never_linked(self):
        # Same time, side, price and quantity, but nothing that identifies it: a candidate, not a match.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))
        log = own(dict(at="09:00:00", quantity=1, price=100))
        result = analyze([venue, log], complete(venue, log))
        self.assertEqual(outcomes(result), {("F3", "ambiguous"): 2})

    def test_05_wrong_unit_and_time_zone(self):
        # The log counts in thousandths, so venue quantity / own quantity = 0.001, and is 3 hours ahead.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, "0.5", 0), ("T2", "O2", "10:00:00", "buy", 100, "0.7", 0))
        log = own(dict(at="12:00:00", quantity=500, price=100, trade_id="T1"), dict(at="13:00:00", quantity=700, price=100, trade_id="T2"))
        result = analyze([venue, log])
        self.assertEqual(outcomes(result), {("F1", "conflict"): 2})
        self.assertEqual(notes(result), ["U1", "U2"])
        messages = " ".join(n["message"] for n in result.content["notes"])
        self.assertIn("is 0.001 times", messages)
        self.assertIn("180 minutes later", messages)

    def test_06_fees_in_several_currencies(self):
        # USDC: 0.3 - 0.1 rebate = 0.2. HYPE: 0.05. No total without a conversion source.
        fills = as_file([hl_fill(1, 1, 0, "1", fee="0.3"), hl_fill(2, 1, 1, "1", fee="-0.1"), hl_fill(3, 1, 2, "1", fee="0.05", token="HYPE")])
        fees = analyze([fills]).content["metrics"]["venue_fills"][0]["fees"]
        self.assertEqual([(r["currency"], r["amount"]) for r in fees["by_currency"]], [("HYPE", "0.05"), ("USDC", "0.2")])
        self.assertFalse(fees["one_total"]["available"])
        self.assertIn("converting", fees["one_total"]["needs"])

    @covers("GA-1")
    def test_07_incomplete_input(self):
        # The log has an extra fill and lacks one, and nobody states a complete period: no claim of absence.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0), ("T2", "O2", "10:00:00", "buy", 100, 1, 0))
        log = own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1"), dict(at="11:00:00", quantity=1, price=100, trade_id="T3"))
        result = analyze([venue, log])
        self.assertEqual(outcomes(result), {("F1", "match"): 1, ("F4", "not_covered"): 2})
        only = analyze([venue])
        self.assertEqual((only.content["findings"], only.content["independent"]), ([], False))
        self.assertIn("no own log", only.content["not_compared"][0])

    @covers("GA-5")
    def test_08_benchmark_and_decision_price(self):
        # Bought 2 at 101 against a decision price of 100: cost 2 on 200 = 100 basis points.
        venue = kraken(("T1", "O1", "09:00:03", "buy", 101, 2, 0))
        order = dict(record="order", at="09:00:00", quantity=2, price=102, order_id="O1", status="filled", remaining_quantity=0)
        plain = analyze([venue, own(order)]).content["metrics"]["orders"]
        self.assertFalse(plain["market_benchmark"]["available"])
        self.assertFalse(plain["slippage"]["available"])
        full = analyze([venue, own({**order, "decision_price": 100, "sent_time": "2026-01-05T09:00:01Z"})]).content["metrics"]["orders"]
        self.assertEqual((full["slippage"][0]["cost_in_quote_currency"], full["slippage"][0]["basis_points"]), ("2", "100"))
        self.assertEqual(full["timing"]["sent_time_to_first_fill"]["milliseconds"]["median"], "2000")
        self.assertFalse(full["timing"]["decision_time_to_first_fill"]["available"])

    def test_09_conflicting_order_states(self):
        # The venue cancelled the order after 2 of 5. The log says filled, and a second log contradicts itself.
        orders = as_file([hl_order(1, 0, "5", "3", "canceled", 60)])
        head = "record,time,instrument,side,quantity,price,order_id,status,status_time"
        log = Input("synthetic-own-log.csv", f"{head}\norder,2026-01-05T09:00:00Z,SYN,buy,5,10,1,filled,2026-01-05T09:01:00Z\n".encode())
        result = analyze([orders, log])
        finding = next(f for f in result.content["findings"] if f["rule"] == "O1")
        self.assertEqual((finding["outcome"], finding["differences"]), ("conflict", [{"field": "status", "left": "filled", "right": "canceled"}]))
        two = Input("synthetic-own-log.csv", (log.data.decode() + "event,2026-01-05T09:02:00Z,SYN,,,,1,cancelled,\n").encode())
        self.assertEqual(outcomes(analyze([orders, two]), "own_log_against_itself"), {("O5", "conflict"): 1})

    @covers("GA-4")
    def test_10_same_file_again(self):
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))
        log = own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1"))
        again = Input("another name.csv", venue.data)
        self.assertEqual(analyze([venue, log, again]).sha256, analyze([venue, log]).sha256)

    @covers("GA-3")
    def test_10b_overlapping_exports(self):
        # Two exports share T2. Three different fills of 1 remain, one copy is noted.
        a = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0), ("T2", "O2", "10:00:00", "buy", 100, 1, 0))
        b = kraken(("T2", "O2", "10:00:00", "buy", 100, 1, 0), ("T3", "O3", "11:00:00", "buy", 100, 1, 0))
        result = analyze([a, b])
        self.assertEqual(result.content["metrics"]["venue_fills"][0]["buy"]["quantity"], "3")
        self.assertEqual(notes(result), ["D1"])

    @covers("GA-1")
    def test_fill_that_names_only_the_client_identifier(self):
        """The order row ties c1 to O1, so a fill naming only c1 belongs to O1 and is not missing."""
        order = {"record": "order", "at": "09:00:00", "quantity": "2", "order_id": "O1", "client_order_id": "c1",
                 "status": "filled", "ended": "09:00:10", "remaining_quantity": "0"}
        fill = {"at": "09:00:05", "quantity": "2", "price": "10"}

        def check(fill, order=order):
            log = own(order, fill)
            return outcomes(analyze([log], complete(log)), "own_log_against_itself")

        self.assertEqual(check({**fill, "client_order_id": "c1"}), {("O3", "match"): 1})
        # No identifier at all: it may be the fill that seems to be missing.
        self.assertEqual(check(fill), {("O3", "ambiguous"): 1})
        self.assertEqual(check({**fill, "client_order_id": "c2"}, {**order, "client_order_id": ""}), {("O3", "ambiguous"): 1})
        # These cannot belong to the order: another client identifier, the other side, another time.
        for other in ({"client_order_id": "c2"}, {"side": "sell"}, {"at": "09:05:00"}):
            self.assertEqual(check({**fill, **other}), {("O3", "missing"): 1}, other)

    def test_same_identifier_different_content(self):
        # T1 exists twice with different quantities: neither is trusted, neither counts.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0), ("T1", "O1", "09:00:00", "buy", 100, 2, 0), ("T2", "O2", "10:00:00", "buy", 100, 4, 0))
        log = own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1", order_id="O1"))
        result = analyze([venue, log])
        self.assertEqual(notes(result), ["D2"])
        self.assertEqual(outcomes(result), {("F3", "ambiguous"): 3, ("F4", "not_covered"): 1})
        metric = result.content["metrics"]["venue_fills"][0]
        self.assertEqual((metric["buy"]["quantity"], metric["contradicting_fills_left_out"]), ("4", 2))

    @covers("GA-2")
    def test_contradicting_fills_that_name_only_the_client_identifier(self):
        # An order of 2 and T1 twice, at 100 and at 101. One of the two is wrong, so 2 + 2 is not an overfill.
        for ids in ({"order_id": "O1", "client_order_id": "c1"}, {"client_order_id": "c1"}):
            order = dict(record="order", at="09:00:00", quantity=2, price=101, status="filled", remaining_quantity=0, **ids)
            fill = dict(at="09:00:01", quantity=2, client_order_id="c1", trade_id="T1")
            result = analyze([own(order, {**fill, "price": 100}, {**fill, "price": 101})])
            self.assertEqual(outcomes(result, "own_log_against_itself"), {("O3", "ambiguous"): 1}, ids)
            self.assertEqual(notes(result), ["D2"])

    def test_fills_on_the_other_side_of_their_order(self):
        # Buy 3, but the log holds a buy of 1 and a sell of 2 for it. The quantities add up, the order does not.
        order = dict(record="order", at="09:00:00", quantity=3, price=100, order_id="O1", status="filled", remaining_quantity=0)
        buy = dict(at="09:00:01", quantity=1, price=100, order_id="O1", trade_id="T1")
        sell = dict(at="09:00:02", quantity=2, price=100, order_id="O1", trade_id="T2", side="sell")
        result = analyze([own(order, buy, sell)])
        self.assertEqual(outcomes(result, "own_log_against_itself"), {("O3", "conflict"): 1})
        self.assertEqual(result.work.findings[0].fields, (("side", "buy", "buy/sell"),))
        self.assertFalse(result.content["metrics"]["orders"]["fill_rate"]["available"])


class FalseAlarms(unittest.TestCase):
    """Things that look wrong and are not. Each must stay out of conflict and missing."""

    def quiet(self, result):
        self.assertFalse([f for f in result.content["findings"] if f["outcome"] in ("conflict", "missing")])

    @covers("GA-1")
    def test_filled_with_a_remainder(self):
        # Status filled, 5 ordered, 1 left, fills add up to 4: they agree.
        fills = as_file([hl_fill(8, 8, -600, "1"), hl_fill(1, 1, 5, "4"), hl_fill(9, 9, 600, "1")])
        result = analyze([fills, as_file([hl_order(1, 0, "5", "1", "filled", 5)])])
        self.quiet(result)
        self.assertEqual(outcomes(result, INTERNAL)["O3", "match"], 1)

    @covers("GA-1")
    def test_order_outside_a_limited_list(self):
        fills = as_file([hl_fill(1, 1, 5, "4"), hl_fill(2, 77, 6, "4")])
        result = analyze([fills, as_file([hl_order(1, 0, "4", "0", "filled", 5)])])
        self.quiet(result)
        self.assertEqual(outcomes(result, INTERNAL), {("O3", "match"): 1, ("O4", "not_covered"): 1})

    @covers("GA-1")
    def test_reduce_only_order_that_shrank(self):
        # 5 became 2 without a fill. The same numbers on an ordinary order are missing fills.
        # It can also end as "filled" with nothing left, after closing a position smaller than the order.
        around = [hl_fill(8, 8, -600, "1"), hl_fill(9, 9, 600, "1")]
        closed = analyze([as_file([*around, hl_fill(1, 1, 60, "2")]), as_file([hl_order(1, 0, "5", "0", "filled", 60, True)])])
        self.assertEqual(outcomes(closed, INTERNAL)["O3", "not_covered"], 1)
        self.assertIn("without a fill", next(f["message"] for f in closed.content["findings"] if f["rule"] == "O3"))
        for reduce_only, expected in ((True, "not_covered"), (False, "missing")):
            for status in ("reduceOnlyCanceled", "canceled"):
                result = analyze([as_file(around), as_file([hl_order(1, 0, "5", "2", status, 60, reduce_only)])])
                self.assertEqual(outcomes(result, INTERNAL)["O3", expected], 1, (reduce_only, status))

    @covers("GA-1")
    def test_absence_needs_the_whole_lifetime(self):
        # The fill list starts after the order was created, so an earlier fill may exist.
        around = [hl_fill(8, 8, 30, "1"), hl_fill(9, 9, 600, "1")]
        result = analyze([as_file(around), as_file([hl_order(1, 0, "5", "2", "canceled", 60)])])
        self.quiet(result)

    def test_rounded_own_log(self):
        # The log keeps 2 decimals: 50000.123 is 50000.12 there. 0.13 against 0.123 is not a rounding we accept.
        venue = kraken(("T1", "O1", "09:00:00", "buy", "50000.123", 1, 0))
        good = own(dict(at="09:00:00", quantity=1, price="50000.12", trade_id="T1"))
        self.quiet(analyze([venue, good]))
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, "0.123", 0))
        bad = own(dict(at="09:00:00", quantity="0.13", price=100, trade_id="T1"))
        self.assertEqual(outcomes(analyze([venue, bad])), {("F1", "conflict"): 1})

    def test_settlement_at_zero(self):
        # An outcome market settles worthless: 3 bought at 0.4, 3 closed at 0.
        fills = as_file([hl_fill(1, 1, 0, "3", px="0.4"), hl_fill(2, 2, 60, "3", px="0.0", side="A")])
        metric = analyze([fills]).content["metrics"]["venue_fills"][0]
        self.assertEqual((metric["buy"]["notional"], metric["sell"]["average_price"]), ("1.2", "0"))

    def test_time_offsets(self):
        # 12:00 at +03:00 and 05:30 at -03:30 are both 09:00 UTC.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))
        for written in ("2026-01-05T12:00:00+03:00", "2026-01-05T05:30:00-03:30"):
            log = own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1"))
            log = Input("synthetic-own-log.csv", log.data.replace(b"2026-01-05T09:00:00Z", written.encode()))
            self.assertEqual(outcomes(analyze([venue, log], {"time_tolerance_ms": 0})), {("F1", "match"): 1})

    def test_other_account_or_venue(self):
        head = "record,time,instrument,side,quantity,price,trade_id,account"
        log = Input("synthetic-own-log.csv", f"{head}\nfill,2026-01-05T09:00:00Z,SYNUSD,buy,1,100,SYN-T9,second\n".encode())
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))
        self.quiet(analyze([venue, log], complete(venue, log)))

    @covers("GA-1")
    def test_complete_log_of_another_account(self):
        # The log of the second account is complete. That says nothing about the main account's venue fill T1.
        head = "record,time,instrument,side,quantity,price,trade_id,account"
        fill = "\nfill,2026-01-05T{},SYNUSD,buy,1,100,SYN-{},{}\n"
        main = Input("synthetic-own-main.csv", (head + fill.format("08:00:00Z", "T8", "main")).encode())
        second = Input("synthetic-own-second.csv", (head + fill.format("09:00:00Z", "T9", "second")).encode())
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))
        self.quiet(analyze([venue, main, second], complete(second)))
        # The main account's own complete log does prove it: T1 is missing there. T8 stays open, the venue proves nothing.
        result = analyze([venue, main, second], complete(main))
        self.assertEqual(outcomes(result), {("F4", "missing"): 1, ("F4", "not_covered"): 2})

    @covers("GA-2")
    def test_event_of_another_instrument(self):
        # Order 1 in SYN bought 2 of 2, its final state is not known. "Filled" belongs to order 1 in SYNB.
        fills = as_file([hl_fill(1, 1, 1, "2"), hl_fill(2, 2, 1, "2", coin="SYNB")])

        def check(*events):
            rows = [f"event,2026-01-05T09:01:00Z,{name},,,,1,{status}" for name, status in events]
            log = "\n".join(["record,time,instrument,side,quantity,price,order_id,status", *orders, *rows])
            result = analyze([fills, Input("synthetic-own-log.csv", log.encode())])
            return outcomes(result), notes(result)

        orders = ["order,2026-01-05T09:00:00Z,SYN,buy,2,10,1,open"]
        self.assertEqual(check(("SYNB", "filled")), ({("O3", "not_covered"): 1}, []))
        self.assertEqual(check(("SYN", "filled")), ({("O3", "match"): 1}, []))
        # An event without an instrument takes it from the only order with its identifier.
        self.assertEqual(check(("", "filled")), ({("O3", "match"): 1}, []))
        # With that identifier in two instruments it is not used, and the result says so.
        orders.append("order,2026-01-05T09:00:00Z,SYNB,buy,2,10,1,open")
        self.assertEqual(check(("", "filled")), ({("O3", "not_covered"): 2}, ["D5"]))

    @covers("GA-2")
    def test_client_identifier_used_in_two_instruments(self):
        # bot-1 is order 1 in SYN and order 2 in SYNB, each filled with 2.
        fills = as_file([hl_fill(1, 1, 1, "2", cloid="bot-1"), hl_fill(2, 2, 1, "2", coin="SYNB", cloid="bot-1")])
        rows = [f"order,2026-01-05T09:00:00Z,{name},buy,2,10,bot-1,filled" for name in ("SYN", "SYNB")]
        log = "\n".join(["record,time,instrument,side,quantity,price,client_order_id,status", *rows])
        self.assertEqual(outcomes(analyze([fills, Input("synthetic-own-log.csv", log.encode())])), {("O3", "match"): 2})


class RoundedSums(unittest.TestCase):
    """A log with fewer decimals than the venue: sums differ by rounding, and that is no error."""

    VENUE = kraken(("T1", "O1", "09:00:00", "buy", "100", "1.23456789", 0), ("T2", "O1", "09:00:01", "buy", "100", "2.34567891", 0))  # 3.5802468

    def found(self, *rows):
        mine = own(*rows)
        return outcomes(analyze([self.VENUE, mine], complete(self.VENUE, mine)))

    @covers("GA-1")
    def test_fills_of_an_order(self):
        # Rounded to 4 decimals: 1.2346 + 2.3457 = 3.5803. Two roundings allow less than 2 x 0.0001.
        first = dict(at="09:00:00", quantity="1.2346", price=100, order_id="O1")
        self.assertEqual(self.found(first, dict(at="09:00:01", quantity="2.3457", price=100, order_id="O1")), {("F2", "match"): 1})
        # One row for both, 3.5802: one rounding allows less than 0.0001. 3.5801 is 0.0001468 away.
        self.assertEqual(self.found({**first, "quantity": "3.5802"}), {("F2", "match"): 1})
        self.assertEqual(self.found({**first, "quantity": "3.5801"}), {("F2", "conflict"): 1})
        # Another price is still found, and so is a small difference if both write the same number of decimals.
        self.assertEqual(self.found({**first, "quantity": "3.5802", "price": 101}), {("F2", "conflict"): 1})
        self.assertEqual(self.found({**first, "quantity": "3.58024681"}), {("F2", "conflict"): 1})
        # Too few digits to say that a number is only rounded.
        self.assertEqual(self.found({**first, "quantity": "3.58"}), {("F2", "conflict"): 1})

    @covers("GA-1")
    def test_an_order_and_its_fills(self):
        order = dict(record="order", at="09:00:00", order_id="O1", status="cancelled", ended="09:00:02", reduce_only="no")
        # 5.0000 - 1.4198 = 3.5802: two roundings.
        self.assertEqual(self.found({**order, "quantity": "5.0000", "remaining_quantity": "1.4198"}), {("O3", "match"): 1})
        self.assertEqual(self.found({**order, "quantity": "5.0000", "remaining_quantity": "1.4195"}), {("O3", "conflict"): 1})
        self.assertEqual(self.found({**order, "quantity": "3.5802", "status": "filled"}), {("O3", "match"): 1})
        self.assertEqual(self.found({**order, "quantity": "3.5802", "status": "filled", "remaining_quantity": 0}), {("O3", "match"): 1})
        self.assertEqual(self.found({**order, "quantity": "3.5801", "status": "filled", "remaining_quantity": 0}), {("O3", "conflict"): 1})


if __name__ == "__main__":
    unittest.main()
