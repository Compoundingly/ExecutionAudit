"""Crafted files: they stop with a sentence, or their content stays plain text. Nothing hangs."""
import io
import json
import re
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from html.parser import HTMLParser
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import mock

from synthetic import Input, analyze, as_file, complete, covers, hl_fill, hl_order, kraken, own
from execution_audit import ImportStopped, Question, reading
from execution_audit.__main__ import main
from execution_audit.report import render
from execution_audit.session import Session

GOOD = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0))


class Hostile(unittest.TestCase):
    def stops(self, data, code, kind=ImportStopped):
        started = time.monotonic()
        with self.assertRaises(kind) as caught:
            analyze([Input("synthetic", data)])
        self.assertEqual(caught.exception.code, code)
        self.assertLess(time.monotonic() - started, 5)
        return caught.exception

    @covers("GA-7")
    def test_broken_files(self):
        head = GOOD.data.split(b"\n")[0]
        for data, code in (
            (b"", "empty_file"), (b" \n ", "empty_file"), (b"PK\x03\x04\xff\xfe", "not_text"), (b"a,b\0c\n1,2", "not_text"),
            (head, "empty_file"), (head + b"\n1,2,3", "broken_row"), (head.replace(b",", b";") + b"\n1", "mapping"),
            (head + b",fee\n" + b"1," * 13 + b"1", "repeated_column"), (GOOD.data + b'\n"open', "broken_csv"),
            (b"[", "broken_json"), (b"[NaN]", "broken_json"), (b"{}", "not_a_list"), (b"[1]", "not_a_list"), (b"[]", "empty_file"),
            (b'[{"tid":1,"tid":2}]', "broken_json"), (b"[" + b"9" * 5000 + b"]", "broken_json"), (b"a,b\n1,2", "mapping"),
        ):
            with self.subTest(data[:30]):
                self.stops(data, code)

    @covers("GA-7")
    def test_size_and_nesting_limits(self):
        self.stops(b"[" * 3_000_000, "nested_too_deep")
        self.stops(b'[{"a":' * 9 + b"1" + b"}]" * 9, "nested_too_deep")
        self.stops(b",".join(b"c%d" % i for i in range(101)) + b"\n", "too_many_columns")
        self.stops(GOOD.data.replace(b"limit", b"x" * 20_000), "broken_csv")
        self.stops(as_file([hl_fill(1, 1, 0, "1", hash="x" * 20_000)]).data, "broken_json")
        with mock.patch.object(reading, "MAX_ROWS", 3):
            self.stops(GOOD.data.split(b"\n")[0] + (b"\n" + GOOD.data.split(b"\n")[1]) * 4, "too_many_rows")
            self.stops(as_file([hl_fill(i, i, i, "1") for i in range(4)]).data, "too_many_rows")
        with mock.patch.object(reading, "MAX_FILE_BYTES", 100):
            self.stops(GOOD.data, "file_too_large")

    def test_brackets_inside_text_are_not_nesting(self):
        analyze([as_file([hl_fill(1, 1, 0, "1", hash='[[[[[[[[[[{{{{\\"[[[[')])])

    @covers("GA-7")
    def test_numbers(self):
        for bad in (b"1e5", b"NaN", b"Infinity", b"1_000", b"0x10", b"=1+1", b"\xd9\xa1", b"1" * 31, b"", b"1.", b" 1"):
            with self.subTest(bad):
                self.stops(GOOD.data.replace(b",100,", b"," + bad + b","), "not_a_number")
        self.stops(GOOD.data.replace(b",100,", b",0,"), "not_positive")

    @covers("GA-9")
    def test_unknown_things_ask(self):
        extra = GOOD.data.replace(b"ledgers", b"ledgers,liquidation").replace(b",0,,", b",0,,,x")
        question = self.stops(extra, "unknown_field", Question)
        self.assertEqual(question.details["fields"], ["liquidation"])
        file = Input("synthetic", extra)
        answered = analyze([file], {"files": {file.sha256: {"ignore_fields": ["liquidation"]}}})
        self.assertEqual(answered.content["files"][0]["ignored_fields"], ["liquidation"])
        self.stops(GOOD.data.replace(b"buy", b"long"), "unknown_side", Question)
        self.stops(as_file([hl_order(1, 0, "1", "0", "vanished", 1)]).data, "unknown_status", Question)
        self.stops(as_file([{**hl_fill(1, 1, 0, "1"), "newField": 1}]).data, "unknown_field", Question)
        self.stops(as_file([{**hl_fill(1, 1, 0, "1"), "time": 1767603600}]).data, "time_unit", Question)
        self.stops(own(dict(at="09:00:00", quantity=1, price=1)).data.replace(b"00Z", b"00"), "time_zone", Question)
        self.stops(own(dict(at="09:00:00", quantity=1, price=1)).data.replace(b"2026-01-05T09:00:00Z", b"1767603600"), "time_format", Question)

    @covers("GA-9")
    def test_instrument_names_are_asked_not_guessed(self):
        log = Input("synthetic", own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1")).data.replace(b"SYNUSD", b"SYN/USD"))
        with self.assertRaises(Question) as caught:
            analyze([GOOD, log])
        self.assertEqual(caught.exception.details["instruments"], [{"name": "SYN/USD", "choices": ["SYNUSD"], "suggestion": "SYNUSD"}])
        self.assertEqual(analyze([GOOD, log], {"instruments": {"SYN/USD": "SYNUSD"}}).content["summary"][0]["match"], 1)

    @covers("GA-7")
    def test_markup_and_formulas_stay_text(self):
        attack = "</pre></table><script>alert(1)</script><img src=x onerror=alert(1)>&amp;'=HYPERLINK(1)\u202e"
        row = GOOD.data.decode().split("\n")[1].replace("SYN-T1", attack).replace("SYNUSD", attack)
        result = analyze([Input(attack, (GOOD.data.decode() + "\n" + row).encode()), own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1"))])
        page = render(result).decode()

        class Tags(HTMLParser):
            seen = set()

            def handle_starttag(self, tag, attributes):
                Tags.seen.add(tag)
                assert not [a for a, _ in attributes if a.startswith("on") or a in ("src", "href")], attributes

        Tags().feed(page)
        self.assertLessEqual(Tags.seen, set("html head meta title style body h1 h2 h3 p code table tr th td article pre strong".split()))
        self.assertNotIn("\u202e", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertFalse(re.search(r"https?:", page))

    @covers("GA-7")
    def test_a_broken_file_changes_no_other_result(self):
        before = analyze([GOOD]).sha256
        with self.assertRaises(ImportStopped) as caught:
            analyze([GOOD, Input("synthetic", b"[")])
        self.assertEqual(caught.exception.details["file"], Input("", b"[").sha256)
        self.assertEqual(analyze([GOOD]).sha256, before)

    @covers("GA-7")
    def test_repeated_identifiers_do_not_hang(self):
        """2,000 records on each side that could all belong together, and all of them in one time window."""
        count = 2000

        def rows(**ids):
            return [dict(at="09:00:00", quantity=n + 1, price=100, **ids) for n in range(count)]
        same_trade = kraken(*(("T1", "O1", "09:00:00", "buy", 100, n + 1, 0) for n in range(count)))
        same_order = kraken(*((f"T{n}", "O1", "09:00:00", "buy", 100, n + 1, 0) for n in range(count)))
        one_client = rows(client_order_id="C1") + [dict(record="order", at="09:00:00", quantity=9, price=1, client_order_id="C1")] * 2
        many_ids = [dict(record="order", at="09:00:00", quantity=9, price=1, client_order_id="C1", order_id=f"O{n}") for n in range(count)]
        for venue in (same_trade, same_order):
            for log in (rows(trade_id="T1"), rows(order_id="O1"), rows(), one_client, rows(client_order_id="C1") + many_ids):
                started = time.monotonic()
                analyze([venue, own(*log)]).as_json()
                self.assertLess(time.monotonic() - started, 4)
        orders = as_file([hl_order(n, 0, "9", "9", "canceled", 1, cloid="SYN-C1") for n in range(count)])
        log = own(*(many_ids + one_client))
        started = time.monotonic()
        analyze([orders, Input("synthetic", log.data.replace(b"SYNUSD", b"SYN").replace(b"SYN-O", b""))]).as_json()
        self.assertLess(time.monotonic() - started, 4)

    def test_settings_are_checked(self):
        for bad in ({"x": 1}, {"time_tolerance_ms": 0.5}, {"time_tolerance_ms": -1}, {"account": ""}, {"instruments": []},
                    {"files": {"0": {"ignore_fields": ["x"]}}}, {"files": {GOOD.sha256: {"x": 1}}}, {"files": {GOOD.sha256: {"complete_from": "2026-01-05T00:00:00Z"}}},
                    {"files": {GOOD.sha256: {"complete_from": 5, "complete_to": 6}}},
                    *({"files": {GOOD.sha256: {**complete(GOOD)["files"][GOOD.sha256], "complete_scope": scope}}} for scope in (
                        "all", [], {}, {"records": ["fill"]}, {"records": ["fill"], "accounts": "all", "instruments": "all"},
                        {"records": ["event"], "accounts": "in_file", "instruments": "all"}, {"records": ["order"], "accounts": "in_file", "instruments": "all"},
                        {"records": "fill", "accounts": "in_file", "instruments": "all"}, {"records": ["fill"], "accounts": "in_file", "instruments": "SYNUSD"},
                        {"records": ["fill"], "accounts": [1], "instruments": "all"}, {"records": ["fill"], "accounts": "in_file", "instruments": "all", "x": 1})),
                    {"files": {GOOD.sha256: {"complete_scope": {"records": ["fill"], "accounts": "in_file", "instruments": "all"}}}},
                    {"files": {GOOD.sha256: {"ignore_fields": "x"}}}):
            with self.subTest(bad), self.assertRaises(ImportStopped):
                analyze([GOOD], bad)


class BrowserSession(unittest.TestCase):
    def test_only_the_shown_result_is_given(self):
        session = Session()
        first = json.loads(session.analyze([GOOD.data], "{}"))["sha256"]
        self.assertEqual(json.loads(session.save(first, "json"))["content_sha256"], first)
        session.analyze([own(dict(at="09:00:00", quantity=1, price=1)).data], "{}")
        for call in (lambda: session.save(first, "json"), lambda: session.page(first, "", "", "", 0, 1)):
            self.assertRaises(RuntimeError, call)

    @covers("GA-6")
    def test_long_numbers_reach_the_page_exactly(self):
        fill = {**hl_fill(9007199254740993, 1, 0, "1"), "side": "A"}
        session = Session()
        shown = json.loads(session.analyze([as_file([fill]).data, as_file([hl_order(1, 0, "1", "0", "filled", 1)]).data], "{}"))
        page = json.loads(session.page(shown["sha256"], "venue_against_itself", "order", "conflict", 0, 1))
        self.assertEqual(page["findings"][0]["right"][0]["original"]["tid"], "9007199254740993")


class CommandLine(unittest.TestCase):
    def call(self, *arguments):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([str(a) for a in arguments])
        return code, out.getvalue() + err.getvalue()

    @covers("GA-4")
    def test_exit_codes_and_identical_files(self):
        with TemporaryDirectory() as folder:
            venue, log, bad = (Path(folder, n) for n in ("venue.csv", "log.csv", "bad.csv"))
            venue.write_bytes(GOOD.data)
            log.write_bytes(own(dict(at="09:00:00", quantity=2, price=100, trade_id="T1")).data)
            self.assertEqual(self.call(venue)[0], 0)
            for text, code in ((b"", 2), (b"a,b\n1,2", 3)):  # stopped, and asked what the columns mean
                bad.write_bytes(text)
                self.assertEqual(self.call(bad)[0], code)
            self.assertEqual(self.call(Path(folder, "absent.csv"))[0], 2)
            for wrong in (b"[]", b'{"files":[]}', b'{"instruments":[]}', b"{", b"\xff"):
                Path(folder, "settings.json").write_bytes(wrong)
                self.assertEqual(self.call(venue, "--settings", Path(folder, "settings.json"))[0], 2, wrong)
            with mock.patch("execution_audit.__main__.analyze", side_effect=RuntimeError):
                self.assertEqual(self.call(venue)[0], 2)
            saved = [Path(folder, n) for n in ("a.json", "a.html", "b.json", "b.html")]
            self.assertEqual(self.call(venue, log, "--json", saved[0], "--html", saved[1])[0], 1)
            self.assertEqual(self.call(log, venue, "--json", saved[2], "--html", saved[3])[0], 1)
            self.assertEqual(saved[0].read_bytes(), saved[2].read_bytes())
            self.assertEqual(saved[1].read_bytes(), saved[3].read_bytes())
            self.assertEqual(self.call("--verify", saved[0])[0], 0)
            changed = saved[0].read_bytes().replace(b'"conflict":1', b'"conflict":0')
            self.assertNotEqual(changed, saved[0].read_bytes())
            saved[0].write_bytes(changed)
            self.assertEqual(self.call("--verify", saved[0])[0], 1)
            log.write_bytes(log.read_bytes().replace(b"SYNUSD", b"OTHER"))
            code, text = self.call(venue, log)
            self.assertEqual((code, "suggestion 'SYNUSD'" in text), (3, True))
            same = "--instrument", "OTHER", "SYNUSD"
            period = "--complete", venue, "2026-01-05T00:00:00Z", "2026-01-06T00:00:00Z"
            # T2 is not in the venue's file. A date alone proves nothing, and the answer says so.
            log.write_bytes(own(dict(at="09:10:00", quantity=2, price=100, trade_id="T2", instrument="OTHER")).data)
            code, text = self.call(venue, log, *same, *period)
            self.assertEqual((code, "1: A complete period was stated without" in text.replace("File ", "")), (0, True))
            code, text = self.call(venue, log, *same, *period, "--scope", venue, "fills", "in-file", "all")
            self.assertEqual((code, "1 missing" in text), (1, True))
            self.assertEqual(self.call(venue, log, *same, *period, "--scope", venue, "fills", "main", "SYNUSD")[0], 1)
            self.assertEqual(self.call(venue, log, *same, *period, "--scope", venue, "fills", "main", "OTHER")[0], 0)
            self.assertEqual(self.call(venue, log, *same, *period, "--scope", venue, "everything", "main", "all")[0], 2)

    def test_what_was_not_checked_is_said(self):
        with TemporaryDirectory() as folder:
            venue, log, page, saved = (Path(folder, n) for n in ("SYNNAME-venue.csv", "SYNNAME-log.csv", "a.html", "a.json"))
            venue.write_bytes(kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 1)).data)
            log.write_bytes(own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1", fee=9, fee_currency="USD")).data)
            code, text = self.call(venue, log, "--html", page, "--json", saved)
            reason = "The venue file does not state the currency of its fee."
            self.assertEqual((code, f"0 equal, 0 different, 1 not checked (1: {reason})" in text), (0, True))
            shown = page.read_text()
            self.assertIn(f"<td>not checked</td><td>1</td><td>{reason}</td>", shown)
            self.assertIn("<pre>2:2 with 1:2</pre>", shown)
            self.assertIn("Keep this page private.", shown)
            for made in (text, shown, saved.read_text()):  # the names on the disk are in no output
                self.assertNotIn("SYNNAME", made)
            with self.assertRaises(SystemExit):
                self.call("--help")

    @covers("GA-6")
    def test_saved_result_leads_to_the_original_row(self):
        log = own(dict(at="08:00:00", quantity=1, price=99, trade_id="T0"), dict(at="09:00:00", quantity=2, price=100, trade_id="T1"))
        saved = json.loads(analyze([GOOD, log]).as_json())["content"]
        for finding in saved["findings"]:
            self.assertIn(finding["rule"], saved["rules"])
            self.assertTrue(finding["left"] or finding["right"])
            for side, source in (("left", log), ("right", GOOD)):
                for ref in finding[side]:
                    lines = source.data.decode().split("\n")
                    self.assertEqual(ref["file"], source.sha256)
                    self.assertEqual(ref["original"], dict(zip(lines[0].split(","), lines[ref["row"] - 1].split(","))))


if __name__ == "__main__":
    unittest.main()
