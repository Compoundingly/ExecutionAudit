"""The acceptance cases. Expected answers were worked out by hand, see the comments."""
import unittest

from synthetic import (
    DAY, Input, analyze, as_file, bp_fill, bp_order, complete, covers, hl_fill, hl_order, kraken, notes, outcomes, own,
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
        result = analyze([fills, as_file([hl_order(1, 0, "5", "1", "filled", 5)])], complete(fills))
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
        some = as_file([*around, hl_fill(1, 1, 60, "2")])
        closed = analyze([some, as_file([hl_order(1, 0, "5", "0", "filled", 60, True)])], complete(some))
        self.assertEqual(outcomes(closed, INTERNAL)["O3", "not_covered"], 1)
        self.assertIn("without a fill", next(f["message"] for f in closed.content["findings"] if f["rule"] == "O3"))
        for reduce_only, expected in ((True, "not_covered"), (False, "missing")):
            for status in ("reduceOnlyCanceled", "canceled"):
                orders = as_file([hl_order(1, 0, "5", "2", status, 60, reduce_only)])
                result = analyze([as_file(around), orders], complete(as_file(around)))
                self.assertEqual(outcomes(result, INTERNAL)["O3", expected], 1, (reduce_only, status))

    @covers("GA-1")
    def test_absence_needs_the_whole_lifetime(self):
        # The stated period starts after the order was created, so an earlier fill may exist.
        around = as_file([hl_fill(8, 8, 30, "1"), hl_fill(9, 9, 600, "1")])
        orders = as_file([hl_order(1, 0, "5", "2", "canceled", 60)])
        self.quiet(analyze([around, orders], complete(around, period=("2026-01-05T09:00:30Z", DAY[1]))))
        self.assertEqual(outcomes(analyze([around, orders], complete(around)), INTERNAL)["O3", "missing"], 1)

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


def times(content, field="sent_time"):
    return content["metrics"]["orders"]["timing"][f"{field}_to_first_fill"]


class StatedScope(unittest.TestCase):
    """Only a period with a stated scope proves that a record is absent, and only inside that scope."""

    @staticmethod
    def log(*rows):
        head = "record,time,instrument,side,quantity,price,trade_id,account"
        return Input("synthetic-own-log.csv", "\n".join([head, *rows]).encode())

    THREE = [f"fill,2026-01-05T09:0{n}:00Z,SYN,buy,1,10,{200 + n}," for n in range(3)]

    @covers("GA-1")
    def test_a_filtered_export_proves_nothing_by_itself(self):
        # The log has 200, 201 and 202. The export was filtered and holds 200 and 202. 201 lies between them.
        log, export = self.log(*self.THREE), as_file([hl_fill(200, 1, 0, "1"), hl_fill(202, 3, 120, "1")])
        result = analyze([log, export])
        self.assertEqual(outcomes(result), {("F1", "match"): 2, ("F4", "not_covered"): 1})
        about = result.content["files"][0]
        self.assertEqual((about["coverage"], about["first_record"], about["last_record"]),
                         ({}, "2026-01-05T09:00:00Z", "2026-01-05T09:02:00Z"))
        # Positive control: the user states that the export is complete and unfiltered. Now 201 is missing.
        self.assertEqual(outcomes(analyze([log, export], complete(export))), {("F1", "match"): 2, ("F4", "missing"): 1})

    @covers("GA-1")
    def test_every_part_of_the_scope_counts(self):
        # The venue has T1 at 09:00. The log has T1 and, planted, T2 at 10:00.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))
        log = own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1"), dict(at="10:00:00", quantity=1, price=100, trade_id="T2"))

        def found(settings):
            return outcomes(analyze([venue, log], settings)).get(("F4", "missing"), 0)

        self.assertEqual(found(complete(venue)), 1)
        self.assertEqual(found(complete(venue, instruments=["SYNUSD"], accounts=["main"])), 1)
        self.assertEqual(found(complete(venue, instruments=["OTHER"])), 0)
        self.assertEqual(found(complete(venue, instruments=[])), 0)
        self.assertEqual(found(complete(venue, accounts=["second"])), 0)
        self.assertEqual(found(complete(log)), 0)  # the log's own period says nothing about the venue's file
        # The tolerance of 5 s at both ends: 10:00:00 is inside 09:59:55 to 10:00:05 and outside anything smaller.
        for start, end, expected in (("09:59:55", "10:00:05", 1), ("09:59:56", "10:00:05", 0), ("09:59:55", "10:00:04", 0)):
            self.assertEqual(found(complete(venue, period=(f"2026-01-05T{start}Z", f"2026-01-05T{end}Z"))), expected, (start, end))

    @covers("GA-1")
    def test_the_other_direction(self):
        # T2 is only at the venue. The log is complete for SYNUSD, or only for another market.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0), ("T2", "O2", "10:00:00", "buy", 100, 1, 0))
        log = own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1"))
        for names, expected in ((["SYNUSD"], "missing"), (["OTHER"], "not_covered")):
            self.assertEqual(outcomes(analyze([venue, log], complete(log, instruments=names))), {("F1", "match"): 1, ("F4", expected): 1})

    @covers("GA-1")
    def test_a_period_for_orders_proves_nothing_about_fills(self):
        fills = dict(at="09:00:00", quantity=1, price=100, trade_id="T1")
        order = dict(record="order", at="09:30:00", quantity=1, price=100, order_id="O9", status="cancelled")
        venue, log = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0), ("T2", "O2", "10:00:00", "buy", 100, 1, 0)), own(fills, order)
        self.assertEqual(outcomes(analyze([venue, log], complete(log, records=["order"])))["F4", "not_covered"], 1)
        self.assertEqual(outcomes(analyze([venue, log], complete(log, records=["fill"])))["F4", "missing"], 1)

    @covers("GA-1")
    def test_a_filtered_account(self):
        # The log holds two accounts and is complete only for main. The venue's fills belong to main.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))
        log = self.log("fill,2026-01-05T08:00:00Z,SYNUSD,buy,1,100,SYN-T8,main", "fill,2026-01-05T08:00:00Z,SYNUSD,buy,1,100,SYN-T9,second")
        for names, expected in ((["main"], 1), (["second"], 0), (["main", "second"], 1)):
            self.assertEqual(outcomes(analyze([venue, log], complete(log, accounts=names))).get(("F4", "missing"), 0), expected)

    @covers("GA-1")
    def test_another_file_does_not_fill_the_gap(self):
        # Two exports for the same day: one complete until 10:00, one from 11:00. T9 at 10:30 lies between them.
        a = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))
        b = kraken(("T2", "O2", "12:00:00", "buy", 100, 1, 0))
        log = own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1"), dict(at="12:00:00", quantity=1, price=100, trade_id="T2"),
                  dict(at="10:30:00", quantity=1, price=100, trade_id="T9"))
        files = {**complete(a, period=(DAY[0], "2026-01-05T10:00:00Z"))["files"], **complete(b, period=("2026-01-05T11:00:00Z", DAY[1]))["files"]}
        self.assertEqual(outcomes(analyze([a, b, log], {"files": files})), {("F1", "match"): 2, ("F4", "not_covered"): 1})
        # An order from 09:59 to 11:01 is in neither period as a whole, so its fill of 1 is not missing.
        order = dict(record="order", at="09:59:00", quantity=1, price=100, order_id="O7", status="filled", ended="11:01:00", remaining_quantity=0)
        self.assertEqual(outcomes(analyze([a, b, own(order)], {"files": files})), {("O3", "not_covered"): 1})

    @covers("GA-1")
    def test_totals_and_orders_follow_the_same_rule(self):
        # F2: the log has 1 of the venue's 2 for O1. O2: the venue lists order 2, the log does not. O3: order 1 lacks its fill.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0), ("T2", "O1", "09:00:01", "buy", 100, 1, 0))
        log = own(dict(at="09:00:00", quantity=1, price=100, order_id="O1"))
        for names, expected in (("all", "conflict"), (["OTHER"], "not_covered")):
            self.assertEqual(outcomes(analyze([venue, log], complete(log, instruments=names))), {("F2", expected): 1})
        orders = as_file([hl_order(1, 0, "1", "1", "canceled", 60), hl_order(2, 0, "1", "1", "canceled", 60)])
        mine = Input("synthetic-own-log.csv", b"record,time,instrument,side,quantity,price,order_id,status\norder,2026-01-05T09:00:00Z,SYN,buy,1,10,1,cancelled")
        for names, expected in (("all", "missing"), (["OTHER"], "not_covered")):
            self.assertEqual(outcomes(analyze([orders, mine], complete(mine, instruments=names))), {("O1", "match"): 1, ("O2", expected): 1})
        fills, one = as_file([hl_fill(8, 8, 0, "1")]), as_file([hl_order(1, 0, "1", "0", "filled", 60)])
        for names, expected in (("all", "missing"), (["OTHER"], "not_covered")):
            self.assertEqual(outcomes(analyze([fills, one], complete(fills, instruments=names)), INTERNAL)["O3", expected], 1)

    @covers("GA-1")
    def test_the_row_limit_shortens_a_stated_period(self):
        # 2,000 fills are the most the venue returns, from 09:00:00 on. A fill at 08:00 may have been cut off.
        full = as_file([hl_fill(n, n, n, "1") for n in range(1, 2001)])
        log = self.log("fill,2026-01-05T08:00:00Z,SYN,buy,1,10,9001,", "fill,2026-01-05T09:10:00Z,SYN,buy,1,10,9002,")
        result = analyze([full, log], complete(full))
        mine = {f["identifier"]: f["outcome"] for f in result.content["findings"] if f["left"]}
        self.assertEqual(mine, {"9001": "not_covered", "9002": "missing"})

    @covers("GA-1")
    def test_a_period_without_a_scope(self):
        # As version 0.1.0rc2 and older saved it. It is kept and named, but it proves nothing.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))
        log = own(dict(at="10:00:00", quantity=1, price=100, trade_id="T2"))
        result = analyze([venue, log], {"files": {venue.sha256: {"complete_from": DAY[0], "complete_to": DAY[1]}}})
        self.assertEqual(outcomes(result), {("F4", "not_covered"): 2})
        self.assertEqual(notes(result), ["D11"])
        self.assertIn("without saying for which records, accounts and instruments", result.content["notes"][0]["message"])


class SlippageDirection(unittest.TestCase):
    """An order with a disputed side has no cost. Decision price 100, filled at 110, one unit each."""

    @staticmethod
    def run_orders(*sides, wait=100, more=()):
        """(own side, venue side) of each order. Returns the metrics of orders and the result."""
        head = "record,time,instrument,side,quantity,price,order_id,status,remaining_quantity,decision_price,sent_time"
        rows = [f"order,2026-01-05T09:00:00.250Z,SYN_USDC,{mine},1,,{n},filled,0,100,2026-01-05T09:00:00.250Z" for n, (mine, _) in enumerate(sides, 1)]
        log = Input("synthetic-own-log.csv", "\n".join([head, *rows]).encode())
        orders = as_file([bp_order(n, 0, "1", "1", "Filled", side=side) for n, (_, side) in enumerate(sides, 1)], "synthetic-orders.json")
        fills = as_file([bp_fill(10 + n, n, 1, "1", "110", side) for n, (_, side) in enumerate(sides, 1)] + list(more), "synthetic-fills.json")
        result = analyze([log, orders, fills])
        return result.content["metrics"]["orders"], result

    @covers("GA-5")
    def test_agreed_sides_have_opposite_signs(self):
        # Bought 10 above 100: 10 / 100 = 1,000 basis points worse. Sold 10 above: as much better.
        for sides, expected in ((("buy", "Bid"), "1000"), (("sell", "Ask"), "-1000")):
            orders, _ = self.run_orders(sides)
            self.assertEqual([(s["orders"], s["basis_points"]) for s in orders["slippage"]], [(1, expected)])
            self.assertEqual(orders["slippage_left_out"], [])

    @covers("GA-5")
    def test_a_disputed_side_has_no_cost(self):
        orders, result = self.run_orders(("sell", "Bid"))
        self.assertEqual([d["field"] for f in result.content["findings"] if f["rule"] == "O1" for d in f["differences"]], ["side"])
        self.assertFalse(orders["slippage"]["available"])
        (left,) = orders["slippage_left_out"]
        self.assertEqual((left["instrument"], left["orders"], left["records"]), ("SYN_USDC", 1, [[3, 2]]))
        self.assertIn("buy or a sell", left["reason"])
        # The time from sending to the first fill does not depend on the side: 1 s.
        self.assertEqual(times(result.content)["milliseconds"]["median"], "1000")

    @covers("GA-5")
    def test_a_disputed_order_does_not_dilute_the_others(self):
        # Before: +10 and -10 on 200 gave 0. Now only the agreed order counts: 10 on 100.
        orders, _ = self.run_orders(("buy", "Bid"), ("sell", "Bid"))
        (row,) = orders["slippage"]
        self.assertEqual((row["orders"], row["cost_in_quote_currency"], row["basis_points"]), (1, "10", "1000"))
        self.assertEqual([(x["orders"], x["records"]) for x in orders["slippage_left_out"]], [(1, [[3, 3]])])

    @covers("GA-5")
    def test_weight_of_several_fills(self):
        # Order 1: 1 at 110, order 2: 1 at 110 and 3 at 102 of 4. Cost 10 + 10 + 6 = 26 on 100 + 400 = 520 basis points.
        head = "record,time,instrument,side,quantity,price,order_id,status,remaining_quantity,decision_price"
        rows = [f"order,2026-01-05T09:00:00Z,SYN_USDC,buy,{q},,{n},filled,0,100" for n, q in ((1, 1), (2, 4))]
        log = Input("synthetic-own-log.csv", "\n".join([head, *rows]).encode())
        orders = as_file([bp_order(1, 0, "1", "1", "Filled"), bp_order(2, 0, "4", "4", "Filled")], "synthetic-orders.json")
        fills = as_file([bp_fill(11, 1, 1, "1", "110"), bp_fill(12, 2, 1, "1", "110"), bp_fill(13, 2, 2, "3", "102")], "synthetic-fills.json")
        for files in ([log, orders, fills], [log, fills]):  # over the venue's order, and directly with the fills
            (row,) = analyze(files).content["metrics"]["orders"]["slippage"]
            self.assertEqual((row["orders"], row["cost_in_quote_currency"], row["basis_points"]), (2, "26", "520"))

    @covers("GA-5")
    def test_a_fill_that_disputes_the_side(self):
        # Order and venue agree on a buy, but the log's own fill of it says sell.
        order = dict(record="order", at="09:00:00", quantity=1, price="", order_id="O1", status="filled", remaining_quantity=0, decision_price=100)
        venue = kraken(("T1", "O1", "09:00:01", "buy", 110, 1, 0))
        fine, bad = (own(order, dict(at="09:00:01", quantity=1, price=110, trade_id="T1", order_id="O1", side=side)) for side in ("buy", "sell"))
        self.assertEqual(analyze([venue, fine]).content["metrics"]["orders"]["slippage"][0]["basis_points"], "1000")
        self.assertFalse(analyze([venue, bad]).content["metrics"]["orders"]["slippage"]["available"])

    @covers("GA-5")
    def test_orders_that_cannot_be_used_are_counted(self):
        # Order 1 is fine. Order 2 has 1 of 2 fills. Order 3 was cancelled without a fill. Order 4 has no decision price.
        head = "record,time,instrument,side,quantity,price,order_id,status,remaining_quantity,decision_price"
        rows = ["1,,1,filled,0,100", "2,,2,filled,0,100", "1,,3,cancelled,1,100", "1,,4,filled,0,"]
        log = Input("synthetic-own-log.csv", "\n".join([head, *(f"order,2026-01-05T09:00:00Z,SYN_USDC,buy,{r}" for r in rows)]).encode())
        fills = as_file([bp_fill(11, 1, 1, "1", "110"), bp_fill(12, 2, 1, "1", "110"), bp_fill(14, 4, 1, "1", "110")])
        orders = analyze([log, fills]).content["metrics"]["orders"]
        self.assertEqual([(r["orders"], r["basis_points"]) for r in orders["slippage"]], [(1, "1000")])
        self.assertEqual({(x["reason"], x["orders"]) for x in orders["slippage_left_out"]}, {
            ("The fills of the order are not proven complete.", 1), ("The order has no fills.", 1)})
        # A fill caused by a system order of the venue: the order stays out, with this reason.
        system = as_file([bp_fill(11, 1, 1, "1", "110", systemOrderType="CollateralConversion")])
        orders = analyze([log, system]).content["metrics"]["orders"]
        self.assertIn(("A system order of the venue is involved.", 1), {(x["reason"], x["orders"]) for x in orders["slippage_left_out"]})


class FeeVerdict(unittest.TestCase):
    """A fee is equal, different or not checked. Not checked is never shown as agreement."""

    @staticmethod
    def fees(result):
        found = result.content["fee_check"]
        return found["equal"], found["different"], {u["reason"]: u["findings"] for u in found["unchecked"]}

    def one(self, venue, **mine):
        log = Input("synthetic-own-log.csv", own(dict(at="09:00:00", quantity=1, price=10, trade_id="1", **mine)).data
                    .replace(b"SYNUSD", b"SYN_USDC").replace(b"09:00:00Z", b"09:00:00.250Z").replace(b"SYN-1", b"1"))
        return analyze([venue, log])

    @covers("GA-11")
    def test_kraken_does_not_state_the_currency(self):
        # Linked by T1. The log says 9 USD, the venue 1 of an unknown currency.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 1))
        result = analyze([venue, own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1", fee=9, fee_currency="USD"))])
        self.assertEqual(outcomes(result), {("F1", "match"): 1})
        self.assertEqual(self.fees(result), (0, 0, {"The venue file does not state the currency of its fee.": 1}))
        # The evidence: position in the list of matches, which holds both rows.
        (unchecked,) = result.content["fee_check"]["unchecked"]
        self.assertEqual([result.content["matches"][n] for n in unchecked["matches"]], [["F1", "own_log_against_venue", [[2, 2]], [[1, 2]]]])

    @covers("GA-11")
    def test_a_known_currency(self):
        for fee, outcome, expected in (("9", "match", (1, 0, {})), ("1", "conflict", (0, 1, {}))):
            result = self.one(as_file([bp_fill(1, 1, 0, "1", fee=fee, feeSymbol="USD")]), fee=9, fee_currency="USD")
            self.assertEqual((outcomes(result), self.fees(result)), ({("F1", outcome): 1}, expected))
        (finding,) = result.content["findings"]
        self.assertEqual((finding["differences"], finding["fee"]), ([{"field": "fee", "left": "9 USD", "right": "1 USD"}], {"state": "different", "reason": None}))

    @covers("GA-11")
    def test_what_is_not_compared(self):
        charged = as_file([bp_fill(1, 1, 0, "1", fee="0", feeSymbol="USDC")])
        for mine, expected in (
            ({"fee": 0, "fee_currency": "USDC"}, (1, 0, {})),
            ({}, (0, 0, {"The own log gives no fee.": 1})),  # absent is not zero
            ({"fee": 0}, (0, 0, {"The own log does not state the currency of its fee.": 1})),
            ({"fee": 0, "fee_currency": "BTC"}, (0, 1, {})),
        ):
            self.assertEqual(self.fees(self.one(charged, **mine)), expected, mine)
        # A negative amount is compared as it is written. It is not turned around and not called a rebate.
        paid = as_file([bp_fill(1, 1, 0, "1", fee="-0.5", feeSymbol="USDC")])
        self.assertEqual(self.fees(self.one(paid, fee="-0.5", fee_currency="USDC")), (1, 0, {}))
        self.assertEqual(self.fees(self.one(paid, fee="0.5", fee_currency="USDC")), (0, 1, {}))

    @covers("GA-11")
    def test_fees_of_an_order_as_a_total(self):
        # 0.1 + 0.2 = 0.3 in one currency. With two currencies, or with a fill without a fee, nothing is compared.
        def check(*fees, **mine):
            venue = as_file([hl_fill(n, 1, n, "1", fee=fee, token=token) for n, (fee, token) in enumerate(fees, 1)])
            log = own(dict(at="09:00:02", quantity=len(fees), price=10, order_id="1", **mine))
            return self.fees(analyze([venue, Input("synthetic-own-log.csv", log.data.replace(b"SYNUSD", b"SYN").replace(b"SYN-1", b"1"))]))

        self.assertEqual(check(("0.1", "USDC"), ("0.2", "USDC"), fee="0.3", fee_currency="USDC"), (1, 0, {}))
        self.assertEqual(check(("0.1", "USDC"), ("0.2", "USDC"), fee="0.4", fee_currency="USDC"), (0, 1, {}))
        self.assertEqual(check(("0.1", "USDC"), ("0.2", "HYPE"), fee="0.3", fee_currency="USDC"),
                         (0, 0, {"The fees have several currencies or parts.": 1}))

    @covers("GA-11")
    def test_another_conflict_keeps_its_fee_verdict(self):
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 1))
        result = analyze([venue, own(dict(at="09:00:00", quantity=1, price=101, trade_id="T1", fee=9, fee_currency="USD"))])
        (finding,) = result.content["findings"]
        self.assertEqual((finding["outcome"], [d["field"] for d in finding["differences"]], finding["fee"]["state"]), ("conflict", ["price"], "unchecked"))
        self.assertEqual(result.content["fee_check"]["unchecked"], [
            {"reason": "The venue file does not state the currency of its fee.", "findings": 1, "matches": []}])


class Median(unittest.TestCase):
    """The middle value, or the point halfway between the two middle ones. Exact."""

    @staticmethod
    def waits(*nanoseconds):
        """Orders 1, 2, ... are sent at 09:00 and filled after these waits. Kraken's nanoseconds are read as they are."""
        def clock(ns):
            ns += 9 * 3600 * 10**9
            return f"{ns // 3600 // 10**9:02d}:{ns // 60 // 10**9 % 60:02d}:{ns // 10**9 % 60:02d}.{ns % 10**9:09d}"

        venue = kraken(*((f"T{n}", f"O{n}", clock(ns), "buy", 100, 1, 0) for n, ns in enumerate(nanoseconds, 1)))
        log = own(*(dict(record="order", at="09:00:00", quantity=1, price=100, order_id=f"O{n}", status="filled", remaining_quantity=0,
                         sent_time="2026-01-05T09:00:00Z") for n in range(1, len(nanoseconds) + 1)))
        return times(analyze([venue, log]).content)

    @covers("GA-5")
    def test_by_hand(self):
        ms = 10**6
        for waits, expected in (
            ([100 * ms, 900 * ms], ("100", "500", "900")),
            ([700 * ms], ("700", "700", "700")),
            ([900 * ms, 100 * ms, 200 * ms], ("100", "200", "900")),
            ([5 * ms, 1 * ms, 9 * ms, 6 * ms], ("1", "5.5", "9")),
            ([3 * ms] * 4, ("3", "3", "3")),
            ([-3 * ms, 2 * ms], ("-3", "-0.5", "2")),  # the venue's clock can be behind
            ([100, 101], ("0.0001", "0.0001005", "0.000101")),  # half a nanosecond is kept
        ):
            found = self.waits(*waits)
            self.assertEqual((found["orders"], tuple(found["milliseconds"][k] for k in ("smallest", "median", "largest"))), (len(waits), expected))
            self.assertEqual(self.waits(*reversed(waits)), found)
        self.assertFalse(times(analyze([kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))]).content)["available"])


if __name__ == "__main__":
    unittest.main()
