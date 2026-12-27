"""Backpack fills and order history. Invented records; expected answers were worked out by hand."""
import random
import unittest

from synthetic import Input, analyze, as_file, bp_fill, bp_order, complete, covers, kraken, notes, outcomes, own
from execution_audit import ImportStopped, Question
from test_random_records import ROUNDS, scenario

INTERNAL = "venue_against_itself"


def bp(*rows):
    return as_file(rows, "synthetic-backpack.json")


def log(*rows):
    return own(*({"instrument": "SYN_USDC", "price": 10, **row} for row in rows))


def bare(file):
    """The own log without the prefix SYN- on identifiers, because the venue's are numbers."""
    return Input(file.name, file.data.replace(b"SYN-T", b"").replace(b"SYN-O", b"").replace(b"SYN-", b""))


class Backpack(unittest.TestCase):
    def stops(self, row, code, kind=ImportStopped):
        with self.assertRaises(kind) as caught:
            analyze([bp(row)])
        self.assertEqual(caught.exception.code, code)

    def test_fills_against_the_own_log(self):
        # 11 agrees, 12 has another price, 13 is only at the venue and 14 only in the log. Both cover the day.
        venue = bp(bp_fill(11, 1, 0, "1"), bp_fill(12, 1, 1, "2"), bp_fill(13, 2, 60, "1", side="Ask"))
        mine = bare(log(dict(at="09:00:00", quantity=1, trade_id=11, order_id=1),
                        dict(at="09:00:01", quantity=2, trade_id=12, order_id=1, price=11),
                        dict(at="10:00:00", quantity=1, trade_id=14, order_id=3)))
        result = analyze([venue, mine], complete(venue, mine))
        self.assertEqual(outcomes(result), {("F1", "match"): 1, ("F1", "conflict"): 1, ("F4", "missing"): 2})
        # Without a stated period the file proves no absence: it is a page the caller chose.
        self.assertEqual(outcomes(analyze([venue, mine])), {("F1", "match"): 1, ("F1", "conflict"): 1, ("F4", "not_covered"): 2})
        # Bought 1 x 10 + 2 x 10 = 30 for 3, sold 1. Fees 3 x 0.01.
        metric = result.content["metrics"]["venue_fills"][0]
        self.assertEqual((metric["buy"]["quantity"], metric["buy"]["notional"], metric["sell"]["quantity"]), ("3", "30", "1"))
        self.assertEqual(metric["fees"]["by_currency"], [{"amount": "0.03", "currency": "USDC", "kind": "trading"}])

    @covers("GA-1")
    def test_orders_against_their_fills(self):
        fills = bp(bp_fill(1, 1, 1, "2"), bp_fill(2, 1, 2, "3"), bp_fill(3, 2, 3, "2"), bp_fill(4, 3, 4, "3"),
                   bp_fill(5, 4, 5, "6"), bp_fill(6, 5, 6, "1"), bp_fill(7, 6, 7, "1.5"), bp_fill(8, 7, 8, "2"))
        orders = bp(
            bp_order(1, 0, "5", "5", "Filled"),            # 2 + 3 = 5
            bp_order(2, 0, "5", "2", "Cancelled"),         # 2 of 5, then cancelled
            bp_order(3, 0, "5", "5", "Filled"),            # 3 of 5 found, and no time says when the order ended
            bp_order(4, 0, "5", "5", "Filled"),            # 6 is more than was ordered
            bp_order(5, 0, "5", "1", "PartiallyFilled"),   # not finished
            bp_order(6, 0, None, "1.5", "Filled", quoteQuantity="15", orderType="Market", price=None),
            bp_order(7, 0, "5", "1", "Expired"),           # 2 is more than was executed
            bp_order(8, 0, None, None, "TriggerFailed", triggerQuantity="5", triggerPrice="9"),
            bp_order(9, 0, "5", None, "Filled"),           # an old row that does not say what was executed
        )
        result = analyze([fills, orders], complete(fills, orders))
        found = {f.key: f.outcome for f in result.work.findings if f.rule == "O3"}
        self.assertEqual(found, {"1": "match", "2": "match", "3": "not_covered", "4": "conflict", "5": "not_covered",
                                 "6": "match", "7": "conflict", "8": "match", "9": "not_covered"})
        self.assertFalse(result.content["independent"])
        # Orders 1, 2 and 6 agree, but 6 and 8 state no quantity: 7 of 10.
        rate = result.content["metrics"]["orders"]["fill_rate"][INTERNAL][0]
        self.assertEqual((rate["orders"], rate["ordered"], rate["executed"], rate["rate"]), (2, "10", "7", "0.7"))

    def test_orders_against_the_own_log(self):
        # 1 agrees. 2: the log says 2 left, the venue 5 - 2 = 3. 6 states no quantity, so only the rest is compared.
        orders = bp(bp_order(1, 0, "5", "5", "Filled"), bp_order(2, 0, "5", "2", "Cancelled"),
                    bp_order(6, 0, None, "1.5", "Filled", quoteQuantity="15", orderType="Market", price=None))
        same = dict(record="order", at="09:00:00")
        mine = bare(log({**same, "quantity": 5, "order_id": 1, "status": "filled", "remaining_quantity": 0},
                        {**same, "quantity": 5, "order_id": 2, "status": "cancelled", "remaining_quantity": 2},
                        {**same, "quantity": "1.5", "order_id": 6, "status": "filled", "remaining_quantity": 0}))
        result = analyze([orders, mine])
        self.assertEqual(outcomes(result), {("O1", "match"): 2, ("O1", "conflict"): 1})
        finding = next(f for f in result.content["findings"] if f["outcome"] == "conflict")
        self.assertEqual(finding["differences"], [{"field": "remaining", "left": "2", "right": "3"}])

    @covers("GA-1")
    @covers("GA-2")
    def test_fills_without_a_trade_identifier(self):
        for none in (0, None):
            with self.subTest(none):
                self.check_unnamed(none)

    def check_unnamed(self, none):
        # The venue writes null or 0. The log knows an identifier: compared per order, 1 + 2 = 3, never "missing".
        venue = bp(bp_fill(none, 1, 0, "1"), bp_fill(none, 1, 1, "2"), bp_fill(21, 2, 60, "1"))
        rows = [dict(at="09:00:00", quantity=1, trade_id=31, order_id=1), dict(at="09:00:01", quantity=2, trade_id=32, order_id=1),
                dict(at="09:01:00", quantity=1, trade_id=21, order_id=2)]
        mine = bare(log(*rows))
        result = analyze([venue, mine], complete(venue, mine))
        self.assertEqual((outcomes(result), notes(result)), ({("F1", "match"): 1, ("F2", "match"): 1}, []))
        # Without an order identifier it stays open which fill is meant: three possible partners, no link.
        unnamed = bare(log(*({k: v for k, v in row.items() if k != "order_id"} for row in rows)))
        result = analyze([venue, unnamed], complete(venue, unnamed))
        self.assertEqual(outcomes(result), {("F1", "match"): 1, ("F3", "ambiguous"): 4})
        # A fill of an order whose venue fills all have identifiers is still missing.
        extra = bare(log(*rows, dict(at="09:01:01", quantity=1, trade_id=22, order_id=2)))
        self.assertEqual(outcomes(analyze([venue, extra], complete(venue, extra)))["F4", "missing"], 1)

    @covers("GA-9")
    def test_unknown_things_ask(self):
        self.stops(bp_order(1, 0, "1", "1", "Vanished"), "unknown_status", Question)
        self.stops(bp_fill(1, 1, 0, "1", side="Buy"), "unknown_side", Question)
        self.stops(bp_fill(1, 1, 0, "1", newField=1), "unknown_field", Question)
        self.stops(bp_fill(1, 1, 0, "1", timestamp=1767603600000), "missing_value")
        self.stops(bp_fill(1, 1, 0, "1", feeSymbol=None), "missing_value")
        self.stops(bp_fill(1, 1, 0, "0"), "not_positive")
        self.stops(bp_order(1, 0, "1", "-1", "Filled"), "not_positive")
        self.stops(bp_order(1, 0, "1", "2", "Filled"), "impossible_quantity")

    @covers("GA-1")
    @covers("GA-2")
    @covers("GA-3")
    def test_same_records_as_another_venue(self):
        """The random records of the Kraken test, written as Backpack fills, must give the same answers."""
        for seed in range(ROUNDS):
            r, venue, mine, planted = scenario(seed)
            if not venue or not mine:
                continue
            fills = [bp_fill(int(t[1:]) + 1, int(o[1:]) + 1, 0, quantity, price, {"buy": "Bid", "sell": "Ask"}[side],
                             fee=fee, timestamp=f"2026-01-05T{time}") for t, o, time, side, price, quantity, fee in venue]
            r.shuffle(fills)
            rows = [{**row, **{k: int(row[k][1:]) + 1 for k in ("trade_id", "order_id") if row[k]}} for row in mine]
            a, b = kraken(*venue), own(*mine)
            c, d = bp(*fills), bare(log(*rows))
            first, second = analyze([a, b], complete(a, b)), analyze([c, d], complete(c, d))
            self.assertEqual(outcomes(first), outcomes(second), seed)
            self.assertEqual(sum(outcomes(second).values()), sum(planted.values()), seed)
            x, y = (result.content["metrics"]["venue_fills"][0] for result in (first, second))
            self.assertEqual((x["buy"], x["sell"]), (y["buy"], y["sell"]), seed)

    @covers("GA-1")
    @covers("GA-10")
    def test_order_quantities_against_a_simple_oracle(self):
        for seed in range(ROUNDS):
            r = random.Random(seed)
            fills, orders, expected = [bp_fill(10**6, 10**6, 0, "1")], [], {}
            for number in range(1, 12):
                quantity, parts = r.randrange(5, 20), [r.randrange(1, 3) for _ in range(r.randrange(3))]
                stated, status = max(0, sum(parts) + r.choice((0, 0, 0, 1, -1))), r.choice(("Filled", "Cancelled", "Expired", "New"))
                orders.append(bp_order(number, number, str(quantity), str(stated), status))
                fills += [bp_fill(number * 100 + i, number, number + i, str(q)) for i, q in enumerate(parts)]
                expected[str(number)] = "not_covered" if status == "New" or stated > sum(parts) \
                    else "match" if stated == sum(parts) else "conflict"
            files = bp(*fills), bp(*orders)
            found = {f.key: f.outcome for f in analyze(files, complete(*files)).work.findings if f.rule == "O3"}
            self.assertEqual(found, expected, seed)


if __name__ == "__main__":
    unittest.main()
