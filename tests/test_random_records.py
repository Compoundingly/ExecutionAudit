"""Random records with planted differences, checked against a second, deliberately simple calculation.

The second calculation shares no code with the product: fractions instead of decimals, plain loops
instead of indexes, and the planted truth instead of rules. It was written by the same author, so it
does not replace the independent recomputation in tests/recompute.
"""
import random
import unittest
from datetime import UTC, datetime
from fractions import Fraction

from synthetic import (
    BASE, DAY, Input, analyze, as_file, bp_fill, bp_order, complete, covers, hl_fill, hl_order, kraken, outcomes, own,
)

ROUNDS = 150


def clock(second):
    return f"{9 + second // 3600:02d}:{second // 60 % 60:02d}:{second % 60:02d}"


def scenario(seed):
    """Venue fills, an own log made from them, and what was changed on purpose."""
    r = random.Random(seed)
    venue, log = [], []
    planted = dict.fromkeys(("match", "conflict", "missing", "ambiguous"), 0)
    for n in range(r.randrange(1, 25)):
        row = [f"T{n}", f"O{n // 3}", clock(n * 60), r.choice(("buy", "sell")),
               f"{r.randrange(1, 10**6)}.{r.randrange(100):02d}", f"{r.randrange(100)}.{r.randrange(1, 10**8):08d}", f"0.{r.randrange(10**4):04d}"]
        mine = dict(at=row[2], side=row[3], price=row[4], quantity=row[5], trade_id=row[0], order_id=row[1])
        action = r.choice(("same", "same", "same", "price", "quantity", "side", "time", "lost at venue", "lost in log", "no identifier", "copy"))
        if action in ("price", "quantity"):
            mine[action] = str(int(mine[action].split(".")[0]) + 1) + "." + mine[action].split(".")[1]
        elif action == "side":
            mine["side"] = "sell" if mine["side"] == "buy" else "buy"
        elif action == "time":
            mine["at"] = clock(n * 60 + 6)
        elif action == "no identifier":
            mine["trade_id"] = mine["order_id"] = ""
        if action != "lost at venue":
            venue.append(row)
        if action != "lost in log":
            log += [mine] * (2 if action == "copy" else 1)
        if action in ("same", "copy"):
            planted["match"] += 1
        elif action.startswith("lost"):
            planted["missing"] += 1
        elif action == "no identifier":
            planted["ambiguous"] += 2  # the own fill and the venue fill it may belong to
        else:
            planted["conflict"] += 1
    return r, venue, log, planted


class RandomRecords(unittest.TestCase):
    @covers("GA-1")
    @covers("GA-2")
    @covers("GA-3")
    def test_planted_differences_are_found_exactly(self):
        for seed in range(ROUNDS):
            _, venue, log, planted = scenario(seed)
            if not venue or not log:
                continue
            files = kraken(*venue), own(*log)
            found = dict.fromkeys((*planted, "not_covered"), 0)
            for (_, outcome), count in outcomes(analyze(files, complete(*files))).items():
                found[outcome] += count
            self.assertEqual(found, {**planted, "not_covered": 0}, seed)
            # The same files without a stated period: every absence turns into "not covered", nothing else changes.
            unproven = dict.fromkeys(found, 0)
            for (_, outcome), count in outcomes(analyze(files)).items():
                unproven[outcome] += count
            self.assertEqual(unproven, {**planted, "missing": 0, "not_covered": planted["missing"]}, seed)

    @covers("GA-5")
    def test_metrics_against_fractions(self):
        for seed in range(ROUNDS):
            _, venue, _, _ = scenario(seed)
            if not venue:
                continue
            metric = analyze([kraken(*venue)]).content["metrics"]["venue_fills"][0]
            for side in ("buy", "sell"):
                rows = [(Fraction(p), Fraction(q)) for _, _, _, s, p, q, _ in venue if s == side]
                if not rows:
                    self.assertIsNone(metric[side])
                    continue
                quantity, value = sum(q for _, q in rows), sum(p * q for p, q in rows)
                self.assertEqual((Fraction(metric[side]["quantity"]), Fraction(metric[side]["notional"])), (quantity, value))
                exact = value / quantity
                self.assertLessEqual(abs(Fraction(metric[side]["average_price"]) - exact), exact / 10**15)
            self.assertEqual(Fraction(metric["fees"]["by_currency"][0]["amount"]), sum(Fraction(row[6]) for row in venue))

    @covers("GA-1")
    @covers("GA-10")
    def test_order_quantities_against_a_simple_oracle(self):
        """Venue lists only: decide each order from its definition and compare."""
        for seed in range(ROUNDS):
            r = random.Random(seed)
            fills, orders, expected = [hl_fill(10**6, 10**6, -3600, "1")], [], {}
            for oid in range(1, 12):
                start = r.randrange(-5000, 3000)
                original, parts = r.randrange(5, 20), [r.randrange(1, 3) for _ in range(r.randrange(3))]
                stated = sum(parts) + r.choice((0, 0, 0, 1, -1))
                if not 0 <= stated <= original:
                    continue
                reduce_only, status = r.random() < 0.4, r.choice(("filled", "canceled", "open"))
                orders.append(hl_order(oid, start, str(original), str(original - stated), status, start + 100, reduce_only))
                fills += [hl_fill(oid * 100 + i, oid, start + 10 + i, str(q)) for i, q in enumerate(parts)]
                if status == "open":
                    expected[oid] = "not_covered"
                elif stated == sum(parts):
                    expected[oid] = "match"
                elif stated < sum(parts):
                    expected[oid] = "conflict"
                elif reduce_only:
                    expected[oid] = "not_covered"
                else:
                    expected[oid] = "conflict" if parts else "missing", start
            fills.append(hl_fill(10**6 + 1, 10**6, 4000, "1"))
            if not orders:
                continue
            oldest = min(f["time"] for f in fills)
            newest = max(f["time"] for f in fills)
            needs_proof = {oid for oid, value in expected.items() if isinstance(value, tuple)}
            for oid, value in expected.items():
                if isinstance(value, tuple):
                    begin = BASE + value[1] * 1000
                    inside = oldest + 5000 <= begin and begin + 100_000 <= newest - 5000
                    expected[oid] = value[0] if inside else "not_covered"
            files, period = [as_file(fills), as_file(orders)], [datetime.fromtimestamp(t / 1000, UTC).isoformat() for t in (oldest, newest)]
            result = analyze(files, complete(files[0], period=period))
            found = {int(f.key): f.outcome for f in result.work.findings if f.rule == "O3"}
            self.assertEqual(found, expected, seed)
            self.assertFalse(result.content["independent"])
            # Without a statement, what needs proof of absence is not covered. An order with too many fills is still a conflict.
            open_now = {oid: "not_covered" if oid in needs_proof else value for oid, value in expected.items()}
            self.assertEqual({int(f.key): f.outcome for f in analyze(files).work.findings if f.rule == "O3"}, open_now, seed)

    @covers("GA-4")
    def test_order_of_files_and_rows(self):
        for seed in range(ROUNDS):
            r, venue, log, _ = scenario(seed)
            if not venue or not log:
                continue
            a, b = kraken(*venue), own(*log)
            first = analyze([a, b], complete(a, b))
            self.assertEqual(first.as_json(), analyze([b, a], complete(b, a)).as_json())
            r.shuffle(venue)
            r.shuffle(log)
            a, b = kraken(*venue), own(*log)
            shuffled = analyze([a, b], complete(a, b))
            self.assertEqual(first.content["summary"], shuffled.content["summary"], seed)
            self.assertEqual(first.content["metrics"], shuffled.content["metrics"], seed)

    @covers("GA-7")
    def test_random_damage_never_escapes(self):
        """Flip, cut and insert bytes: either a result or a clear stop, never another error."""
        from execution_audit import ImportStopped

        _, venue, log, _ = scenario(3)
        samples = [kraken(*venue).data, own(*log).data, as_file([hl_fill(1, 1, 0, "1")]).data, as_file([hl_order(1, 0, "1", "0", "filled", 1)]).data,
                   as_file([bp_fill(1, 1, 0, "1")]).data, as_file([bp_order(1, 0, "1", "1", "Filled")]).data]
        r, stopped = random.Random(7), 0
        for _ in range(1500):
            data = bytearray(r.choice(samples))
            for _ in range(r.randrange(1, 4)):
                at = r.randrange(len(data))
                data[at:at + r.randrange(3)] = r.choice((b"", b'"', b",", b"\n", b"[", b"}", b"-", b"9" * 40, b"\xff", b"null", bytes([r.randrange(256)])))
            try:
                analyze([Input("synthetic", data)]).as_json()
            except ImportStopped:
                stopped += 1
        self.assertGreater(stopped, 500)


assert DAY
if __name__ == "__main__":
    unittest.main()
