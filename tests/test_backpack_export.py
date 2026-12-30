"""Backpack's website export. Every record and identifier is invented; expected answers were worked out by hand."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from synthetic import EXPORT, PRIVATE, Input, analyze, as_file, bp_fill, bp_order, bx, bx_row, complete, covers, kraken, notes, outcomes, own
from execution_audit import ImportStopped, Question, __main__
from execution_audit.adapters.backpack import SYSTEM_TYPES
from execution_audit.adapters.backpack_export import SPELLED
from execution_audit.report import render
from execution_audit.session import Session
from test_random_records import ROUNDS, scenario

SECRETS = [value.replace("{}", "") for value in PRIVATE.values()] + ["SYNSUBNAME"]
WARNING = "WARNING: this export was cut off at the row limit"


def log(*rows):
    """An own log whose order identifiers are the venue's."""
    file = own(*({"instrument": "SYN_USDC", "price": 10, **row} for row in rows))
    return Input(file.name, file.data.replace(b"SYN-O", b"SYN-ORDER-9").replace(b"SYN-C", b"SYN-CLIENT-7").replace(b"SYN-T", b""))


def asked(problem):
    return json.dumps(problem.as_dict(), default=str) + str(problem)


class Export(unittest.TestCase):
    def stops(self, inputs, code, kind=ImportStopped, settings=None):
        with self.assertRaises(kind) as caught:
            analyze(inputs if isinstance(inputs, list) else [inputs], settings)
        self.assertEqual(caught.exception.code, code)
        self.hides(asked(caught.exception))
        return caught.exception

    def hides(self, text):
        for secret in SECRETS:
            self.assertNotIn(secret, text)

    @covers("GA-5")
    def test_exact_numbers(self):
        # 0.0000000000000000000000000001 (28 places) at 0.000000001, and 2 at 3.
        # Quantity 2.0000000000000000000000000001, value 6 + 10^-37. Fees 10^-28 - 0.5: the sign stays.
        file = bx(bx_row("1", 1, 0, "0.0000000000000000000000000001", "0.000000001", fee="0.0000000000000000000000000001"),
                  bx_row("2", 1, 1, "2", "3", fee="-0.5"))
        metric = analyze([file]).content["metrics"]["venue_fills"][0]
        self.assertEqual(metric["buy"]["quantity"], "2.0000000000000000000000000001")
        self.assertEqual(metric["buy"]["notional"], "6.0000000000000000000000000000000000001")
        self.assertEqual(metric["fees"]["by_currency"], [
            {"amount": "-0.4999999999999999999999999999", "currency": "USDC", "kind": "trading"}])

    @covers("GA-1")
    def test_against_the_own_log(self):
        # 11 agrees over its trade, 12 over its order, 13 has another quantity, 14 is only at the venue.
        venue = bx(bx_row("11", 1, 0, "1"), bx_row("12", 2, 1, "2"), bx_row("13", 3, 2, "3"), bx_row("14", 4, 60, "4", side="sell"))
        mine = log(dict(at="09:00:00", quantity=1, trade_id="T11", order_id="O1"), dict(at="09:00:01", quantity=2, order_id="O2"),
                   dict(at="09:00:02", quantity=5, trade_id="T13", client_order_id="C3"))
        self.assertEqual(outcomes(analyze([venue, mine], complete(venue, mine))),
                         {("F1", "match"): 1, ("F2", "match"): 1, ("F1", "conflict"): 1, ("F4", "missing"): 1})
        # Without a stated period the export proves nothing, and neither does the log.
        self.assertEqual(outcomes(analyze([venue, mine]))["F4", "not_covered"], 1)
        # A trade identifier is text: 011 is not 11.
        other = bx(bx_row("011", 1, 0, "1"))
        self.assertEqual(outcomes(analyze([other, log(dict(at="09:00:00", quantity=1, trade_id="T11", order_id="O1"))])),
                         {("F4", "not_covered"): 2})

    def test_times(self):
        for text in ("2026-01-05 09:00:00 UTC", "2026-01-05T09:00:00+00:00", "2026-01-05T09:00:00.000000Z", "2026-01-05 09:00:00"):
            result = analyze([bx(bx_row("1", 1, 0, "1", timestamp=text))])
            self.assertEqual(result.content["files"][0]["first_record"], "2026-01-05T09:00:00Z")
        self.assertIn("2009", str(self.stops(bx(bx_row("1", 1, 0, "1", timestamp="2008-01-05T09:00:00Z")), "time_unit", Question)))

    @covers("GA-1")
    @covers("GA-2")
    def test_rows_without_an_order(self):
        venue = bx(bx_row("1", None, 0, "2"), bx_row("2", 1, 1, "3"), bx_row("3", None, 9000, "1"))
        # Trade 1 is found by its trade identifier although the file gives no order for it.
        mine = log(dict(at="09:00:00", quantity=2, trade_id="T1", order_id="O7"))
        result = analyze([venue, mine], complete(venue))
        self.assertEqual(outcomes(result), {("F1", "match"): 1, ("F4", "not_covered"): 2})
        self.assertIn("The file gives no order for 2 of its 3 fills. They are linked to no order.",
                      [n["message"] for n in result.content["notes"]])
        self.assertEqual(notes(result), ["D7", "D8"])
        # The log names only an order. Trade 1 may be this fill, so it is never called missing or linked.
        mine = log(dict(at="09:00:00", quantity=2, order_id="O7"))
        self.assertEqual(outcomes(analyze([venue, mine], complete(venue, mine))), {("F3", "ambiguous"): 2, ("F4", "missing"): 2})
        # 5 in the log for order 1, 3 at the venue: the 2 without an order may belong to it.
        mine = log(dict(at="09:00:01", quantity=5, order_id="O1"))
        self.assertEqual(outcomes(analyze([venue, mine], complete(venue, mine))), {("F3", "ambiguous"): 3, ("F4", "missing"): 1})
        # More possible partners than are listed: none of them is called missing.
        venue = bx(*(bx_row(str(n), None, 0, "1") for n in range(1, 151)))
        mine = log(dict(at="09:00:00", quantity=2, order_id="O7"))
        self.assertEqual(outcomes(analyze([venue, mine], complete(venue, mine))), {("F3", "ambiguous"): 151})
        # A client identifier beside an empty order identifier links nothing either.
        venue = bx(bx_row("1", None, 0, "2", client_id="SYN-CLIENT-77"))
        order = log(dict(record="order", at="09:00:00", quantity=2, order_id="O7", client_order_id="C7", status="filled",
                         remaining_quantity=0, ended="09:00:01"))
        self.assertEqual(outcomes(analyze([venue, order], complete(venue))), {("O3", "ambiguous"): 1})
        # Neither a trade nor an order: not missing, whatever the log knows.
        venue = bx(bx_row("", None, 0, "2"))
        mine = log(dict(at="09:00:00", quantity=2, trade_id="T1", order_id="O7"))
        result = analyze([venue, mine], complete(venue, mine))
        self.assertEqual((outcomes(result), notes(result)), ({("F3", "ambiguous"): 2}, ["D10", "D7", "D8"]))

    def test_system_orders(self):
        # 3 ordinary and 5 from a system order. The order in the log is executed in full, half of it by the venue.
        self.assertEqual(sorted(SPELLED), ["COLLATERAL_CONVERSION", "FUTURE_EXPIRY", "LIQUIDATE_POSITION_ON_ADL", "LIQUIDATE_POSITION_ON_BACKSTOP",
                                           "LIQUIDATE_POSITION_ON_BOOK", "ORDER_BOOK_CLOSED"])
        for name in [*SYSTEM_TYPES, *SPELLED]:
            result = analyze([bx(bx_row("1", 1, 0, "3"), bx_row("2", None, 1, "5", system_order_type=name))])
            metric = result.content["metrics"]
            self.assertEqual([m["buy"]["quantity"] for m in metric["venue_fills"]], ["3"])
            self.assertEqual([(m["system_order_type"], m["buy"]["quantity"]) for m in metric["system_fills"]], [(SPELLED.get(name, name), "5")])
        order = dict(record="order", at="09:00:00", quantity=8, order_id="O1", status="filled", remaining_quantity=0, ended="09:00:02",
                     decision_price=9)
        for name, available in (("", True), ("USER", True), ("FutureExpiry", False), ("FUTURE_EXPIRY", False)):
            venue = bx(bx_row("1", 1, 0, "3"), bx_row("2", 1, 1, "5", system_order_type=name))
            result = analyze([venue, log(order)], complete(venue))
            self.assertEqual(outcomes(result), {("O3", "match"): 1})
            self.assertEqual(isinstance(result.content["metrics"]["orders"]["slippage"], list), available)
        # The empty identifier alone makes no system order.
        self.assertEqual(analyze([bx(bx_row("1", None, 0, "3"))]).content["metrics"]["system_fills"], [])

    def test_the_words_of_the_export(self):
        # 3 and 4 by the user, 5 by a system order. An empty field stays unknown and is counted, USER is not.
        file = bx(bx_row("1", 1, 0, "3", system_order_type="USER"), bx_row("2", 2, 1, "4", system_order_type="USER"),
                  bx_row("3", None, 2, "5", system_order_type="FUTURE_EXPIRY"))
        result = analyze([file])
        metric = result.content["metrics"]
        self.assertEqual([m["buy"]["quantity"] for m in metric["venue_fills"]], ["7"])
        self.assertEqual([(m["system_order_type"], m["buy"]["quantity"]) for m in metric["system_fills"]], [("FutureExpiry", "5")])
        self.assertEqual(notes(result), ["D7", "D9"])
        report = render(result).decode()
        for basis in ("The column system_order_type holds USER. The venue explains this word for the order updates",
                      "The column system_order_type holds FUTURE_EXPIRY, read as FutureExpiry. The venue documents"):
            self.assertEqual(sum(line.startswith(basis) for line in result.content["about"]), 1)
            self.assertIn(basis, report)
        # The report says nothing about words that the file does not hold.
        plain = analyze([bx(bx_row("1", 1, 0, "3"))])
        self.assertFalse(any("holds" in line for line in plain.content["about"]))
        # Only the exact words count. Everything else is still a question, words of the order stream included.
        for other in ("user", "User", "USER ", "FUTURE", "Future_Expiry", "LIQUIDATION_AUTOCLOSE"):
            self.stops(bx(bx_row("1", 1, 0, "3", system_order_type=other)), "system_order_type", Question)
        # What the user stated in an earlier result stays the basis that is shown. It never turns a system order into an ordinary fill.
        file = bx(bx_row("1", 1, 0, "3", system_order_type="USER"), bx_row("2", 2, 1, "4", system_order_type="FUTURE_EXPIRY"))
        stated = analyze([file], {"files": {file.sha256: {"ordinary_types": ["USER", "FUTURE_EXPIRY"]}}}).content
        self.assertEqual([line for line in stated["about"] if line.startswith("You stated")],
                         ["You stated that the system order type 'USER' marks an ordinary fill."])
        self.assertEqual([m["system_order_type"] for m in stated["metrics"]["system_fills"]], ["FutureExpiry"])

    def test_system_orders_in_the_api_files(self):
        fills = as_file([bp_fill(1, 1, 0, "3"), bp_fill(2, 2, 1, "5", systemOrderType="LiquidatePositionOnBook")], "synthetic-a.json")
        orders = as_file([bp_order(1, 0, "3", "3", "Filled"), bp_order(2, 0, "5", "5", "Filled", systemOrderType="LiquidatePositionOnBook")],
                         "synthetic-b.json")
        metric = analyze([fills, orders]).content["metrics"]
        self.assertEqual((metric["venue_fills"][0]["buy"]["quantity"], metric["system_fills"][0]["buy"]["quantity"]), ("3", "5"))
        self.assertEqual(metric["orders"]["fill_rate"]["venue_against_itself"][0]["ordered"], "3")
        self.stops(as_file([bp_fill(1, 1, 0, "3", systemOrderType="Vanished")]), "unknown_system order type", Question)

    @covers("GA-9")
    def test_an_unknown_system_type_asks(self):
        file = bx(bx_row("1", 1, 0, "3"), bx_row("2", 2, 1, "5", system_order_type="SYNORDINARY"))
        problem = self.stops(file, "system_order_type", Question)
        self.assertIn("Row 3: the system order type 'SYNORDINARY'", problem.message)
        # Only the user can say what it means. The answer is part of the result.
        result = analyze([file], {"files": {file.sha256: {"ordinary_types": ["SYNORDINARY"]}}})
        self.assertEqual(result.content["metrics"]["venue_fills"][0]["buy"]["quantity"], "8")
        self.assertIn("You stated that the system order type 'SYNORDINARY' marks an ordinary fill.", result.content["about"])
        self.assertIn("1 of its 2 fills", next(n["message"] for n in result.content["notes"] if n["rule"] == "D8"))
        for misplaced in (PRIVATE["user_id"], "x" * 61):
            self.stops(bx(bx_row("2", 2, 1, "5", system_order_type=misplaced)), "shifted_columns", Question)

    @covers("GA-1")
    def test_a_stated_account_holds_for_these_files_only(self):
        # Two accounts, A by time first. The log has a fill of account A that the export does not have.
        venue = bx(bx_row("1", 1, 0, "2"), bx_row("2", 2, 1, "2", subaccount_id="SYN-SUB-40127-B"))
        mine = log(dict(at="10:00:00", quantity=2, trade_id="T9", order_id="O9"))

        def found(files, names, stated_for, answered="account A"):
            hashes = sorted(i.sha256 for i in files)
            settings = {**complete(venue, records=["fill"], accounts=names, files=sorted(i.sha256 for i in stated_for)),
                        "accounts": {"files": hashes, "names": {"not named": answered}}}
            result = analyze(files, settings)
            return next(f.outcome for f in result.work.findings if f.left), "D11" in notes(result)

        self.assertEqual(found([venue, mine], ["account A"], [venue, mine]), ("missing", False))
        self.assertEqual(found([venue, mine], ["account B"], [venue, mine]), ("not_covered", False))
        # An older account is added and takes the name account A. The statement is not carried over to it.
        early = bx(bx_row("0", 9, 0, "1", timestamp="2026-01-01 00:00:00", subaccount_id="SYN-SUB-40127-C"))
        self.assertEqual(found([venue, mine, early], ["account A"], [venue, mine], "account B"), ("not_covered", True))

    @covers("GA-1")
    def test_a_file_that_was_cut_off(self):
        rows = [bx_row("1", 1, 0, "2")]
        mine = log(dict(at="09:00:00", quantity=2, trade_id="T1", order_id="O1"), dict(at="10:00:00", quantity=1, trade_id="T2", order_id="O2"))
        for end in (WARNING, f'"{WARNING}, 100000"', WARNING + "," * 13, "," * 13 + WARNING, "warning,not all rows are in this file\n"):
            venue = bx(*rows, end=end)
            result = analyze([venue, mine], complete(mine))
            self.assertEqual(outcomes(result), {("F1", "match"): 1, ("F4", "not_covered"): 1})
            self.assertEqual((notes(result), result.content["files"][0]["cut_off_at_row"]), (["D6", "D8"], 3))
            self.assertEqual(result.content["files"][0]["coverage"], {})
            report = Session()
            shown = json.loads(report.analyze([venue.data], "{}"))
            self.assertIn("<strong>File 1 is incomplete.</strong>", report.save(shown["sha256"], "html").decode())
            # Not even the user can call it complete.
            self.stops([venue, mine], "cut_off", settings=complete(venue, mine))
        # A fill that broke off, a stray number or a warning in the middle is not taken for the documented warning.
        broken = ",".join(str(v) for v in rows[0].values())[:40]
        for end in (broken, "100000", ",,,", "SYN-CLIENT-71,0.01,true"):
            self.stops(bx(*rows, end=end), "last_row", Question)
        for end in (WARNING + "\n" + WARNING, "\n\n" + WARNING):
            self.stops(bx(*rows, end=end), "broken_row")
        self.stops(bx(end=WARNING), "empty_file")
        # Without a warning the file is still not called complete.
        self.assertEqual(outcomes(analyze([bx(*rows), mine]))["F4", "not_covered"], 1)

    def test_private_values_are_never_shown(self):
        """The identifiers appear in no saved file, page, question, error or line of the command."""
        venue = bx(bx_row("11", 1, 0, "1"), bx_row("12", 2, 1, "2"), bx_row("13", None, 2, "3"), bx_row("13", 5, 3, "4"),
                   bx_row("", 5, 4, "4"), bx_row("16", 6, 5, "4", system_order_type="FutureExpiry"))
        # A log that uses the same identifiers, also in a column of its own and as the name of the account.
        rows = [dict(at="09:00:00", quantity=9, trade_id="T11", order_id="O1", client_order_id="C1"),
                dict(at="09:00:01", quantity=2, trade_id="T12", order_id="O5", client_order_id="C5"), dict(at="09:00:02", quantity=3),
                dict(at="11:00:02", quantity=3, client_order_id="C8"),
                dict(record="order", at="09:00:00", quantity=5, order_id="O5", client_order_id="C1", status="filled", remaining_quantity=0),
                dict(record="event", at="09:00:02", order_id="O5", status="cancelled", quantity="", price="", side="")]
        text = log(*rows).data.decode().splitlines()
        text = [text[0] + ",account,mynote", *(f"{line},{PRIVATE['subaccount_id']},{PRIVATE['user_id']}" for line in text[1:])]
        mine = Input("synthetic-own-log.csv", "\n".join(text).encode())
        api = as_file([bp_fill(77, "SYN-ORDER-95", 3, "4", clientId="SYN-CLIENT-75"),
                       bp_fill(78, "SYN-ORDER-95", 4, "4", clientId="SYN-CLIENT-75")], "synthetic-api.json")
        settings = {"files": {mine.sha256: {"ignore_fields": ["mynote"], **complete(mine, records=["fill", "order"])["files"][mine.sha256]}, **complete(venue)["files"]}}
        inputs = [venue, mine, api]
        session = Session()
        overview = session.analyze([i.data for i in inputs], json.dumps(settings))
        self.hides(overview)
        shown = json.loads(overview)
        pages = [session.page(shown["sha256"], line["comparison"], line["records"], outcome, 0, 1000)
                 for line in shown["content"]["summary"] for outcome in ("conflict", "missing", "ambiguous", "not_covered", "match")]
        found = {f["outcome"] for page in pages for f in json.loads(page)["findings"]}
        self.assertLessEqual({"conflict", "ambiguous", "not_covered"}, found)
        for text in (*pages, session.save(shown["sha256"], "html").decode(), session.save(shown["sha256"], "json").decode()):
            self.hides(text)
        self.assertIn("left out on purpose", session.save(shown["sha256"], "html").decode())
        # Every row, and the neutral names still show which rows belong together.
        for source in session.result.sources:
            for row in range(source.first_row, source.first_row + len(source.rows)):
                self.hides(json.dumps(source.raw(row)))
        first = session.result.raw(venue.sha256, 2)
        self.assertEqual((first["account"], first["order_id"]), ("account A", "order 1"))
        self.assertEqual({"client_id", "user_id", "subaccount_id"} & first.keys(), set())
        self.assertEqual(session.result.raw(mine.sha256, 2)["order_id"], "order 1")

    def test_messages_name_the_column_and_never_a_value(self):
        good = bx_row("1", 1, 0, "3")
        for column in EXPORT.split(","):
            if column in ("client_id", "order_id", "trade_id", "system_order_type"):
                continue
            for value in ("", PRIVATE["user_id"]) if column not in ("user_id", "subaccount_id") else ("",):
                with self.assertRaises(ImportStopped) as caught:
                    analyze([bx({**good, column: value})])
                self.assertIn(f"Row 2: the column {column} ", caught.exception.message)
                self.hides(asked(caught.exception))
        # The columns moved by one, no header at all, a repeated or an unknown column.
        lines = bx(good).data.decode().splitlines()
        moved = ",".join([*lines[1].split(",")[1:], lines[1].split(",")[0]])
        for text in (f"{lines[0]}\n{moved}", f"{lines[1]}\n{lines[1]}", f"{lines[0]},user_id\n{lines[1]},x",
                     f"{lines[0]},subaccount_name\n{lines[1]},SYNSUBNAME", lines[0].replace("user_id", "user") + "\n" + lines[1]):
            session = Session()
            answer = session.analyze([text.encode()], "{}")
            self.assertIn("problem", json.loads(answer))
            if "user_id" in text and text != f"{lines[1]}\n{lines[1]}":
                self.hides(answer)
            else:
                self.hides(json.dumps(json.loads(answer)["problem"]))
        # An unknown column the user chose to ignore can hold the name of the subaccount.
        extra = Input("synthetic.csv", f"{lines[0]},subaccount_name\n{lines[1]},SYNSUBNAME".encode())
        result = analyze([extra], {"files": {extra.sha256: {"ignore_fields": ["subaccount_name"]}}})
        self.hides(json.dumps(result.raw(extra.sha256, 2)))

    def test_accounts_stay_separate(self):
        other = {"subaccount_id": "SYN-SUB-40127-B"}
        venue = bx(bx_row("1", 1, 0, "3"), bx_row("2", 2, 1, "5", **other))
        metric = analyze([venue]).content["metrics"]["venue_fills"]
        self.assertEqual([(m["account"], m["buy"]["quantity"]) for m in metric], [("account A", "3"), ("account B", "5")])
        # The log does not say which account it is about: a question, with a hint from the shared trade.
        mine = log(dict(at="09:00:01", quantity=5, trade_id="T2", order_id="O2"))
        problem = self.stops([venue, mine], "which_account", Question)
        self.assertEqual(problem.details["accounts"][0]["choices"], ["account A", "account B", "not in the file"])
        self.assertEqual((problem.details["accounts"][0]["name"], problem.details["accounts"][0]["suggestion"]), ("not named", "account B"))
        both = sorted((venue.sha256, mine.sha256))
        for answer, expected in (("account B", {("F1", "match"): 1, ("F4", "not_covered"): 1}), ("not in the file", {("F4", "not_covered"): 3})):
            settings = {"accounts": {"files": both, "names": {"not named": answer}}}
            self.assertEqual(outcomes(analyze([venue, mine], settings)), expected)
        # With another file the letters can mean other accounts, so the old answer is not used.
        early = bx(bx_row("0", 9, 0, "1", timestamp="2026-01-01 00:00:00", subaccount_id="SYN-SUB-40127-C"))
        settings["accounts"]["names"]["not named"] = "account B"
        self.stops([venue, mine, early], "which_account", Question, settings)
        # One account in the export, but the log names another one.
        named = Input(mine.name, mine.data.replace(b"\n", b",account\n", 1) + b",SYNSUBNAME")
        self.stops([bx(bx_row("2", 2, 1, "5")), named], "which_account", Question)

    @covers("GA-4")
    def test_the_order_of_the_files_does_not_matter(self):
        a = bx(bx_row("1", 1, 5, "3"), bx_row("2", 2, 1, "5", subaccount_id="SYN-SUB-40127-B"))
        b = bx(bx_row("3", 3, 0, "3"), bx_row("1", 1, 5, "3"), name="synthetic_SYNSUBNAME_trades_2.csv")
        first, second = analyze([a, b]), analyze([b, a])
        self.assertEqual(first.as_json(), second.as_json())
        self.assertEqual(notes(first), ["D1", "D8", "D8"])  # the same fill in two exports counts once
        self.assertEqual(first.content["metrics"]["venue_fills"][0]["buy"]["quantity"], "6")
        self.assertEqual(set(first.names.values()), {"File 1", "File 2"})

    @covers("GA-1")
    @covers("GA-2")
    def test_random_records(self):
        """The random Kraken records as this export give the same answers. Without some of the orders, never a false one."""
        for seed in range(ROUNDS):
            r, venue, mine, planted = scenario(seed)
            if not venue or not mine:
                continue
            fills = [bx_row("1" + t[1:], None, 0, quantity, price, side, fee=fee, timestamp=f"2026-01-05 {time}", order_id=f"SYN-{o}")
                     for t, o, time, side, price, quantity, fee in venue]
            a, b, c = kraken(*venue), own(*mine), own(*({**row, "instrument": "SYN_USDC"} for row in mine))
            c = Input(c.name, c.data.replace(b",SYN-T", b",1"))
            r.shuffle(fills)
            d = bx(*fills)
            first, second = analyze([a, b], complete(a, b)), analyze([d, c], complete(d, c))
            self.assertEqual(outcomes(first), outcomes(second), seed)
            self.assertEqual(sum(outcomes(second).values()), sum(planted.values()), seed)
            e = bx(*({**row, "order_id": ""} if r.random() < 0.3 else row for row in fills))
            third = analyze([e, c], complete(e, c))
            for outcome in ("missing", "conflict"):
                count = [sum(n for (_, o), n in outcomes(x).items() if o == outcome) for x in (second, third)]
                self.assertLessEqual(count[1], count[0], (seed, outcome))

    def test_the_check_says_only_whether_it_worked(self):
        cases = ((bx(bx_row("1", 1, 0, "3")), 0, "Import: worked"), (bx(bx_row("1", 1, 0, "3"), end=WARNING), 0, "Cut off by the venue: yes"),
                 (bx(bx_row("1", 1, 0, "3", system_order_type="SYNNEW")), 2, "'SYNNEW'"),
                 (bx(bx_row("1", 1, 0, "3", price=PRIVATE["user_id"])), 2, "the column price is not a plain decimal number"))
        with tempfile.TemporaryDirectory() as folder:
            for file, code, expected in cases:
                path = Path(folder, file.name)
                path.write_bytes(file.data)
                said = io.StringIO()
                with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                    self.assertEqual(__main__.main(["--check", str(path)]), code)
                    __main__.main(["--check", str(path) + ".gone"])
                self.assertIn(expected, said.getvalue())
                self.hides(said.getvalue())
                if code == 0:
                    self.assertIn("any row shown: none", said.getvalue())


if __name__ == "__main__":
    unittest.main()
