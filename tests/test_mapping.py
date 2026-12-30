"""Own logs in other forms. The expected answer is always the one of the documented form of the same records."""
import contextlib
import io
import itertools
import json
import tempfile
import unittest
from pathlib import Path

from synthetic import PRIVATE, Input, analyze, bx, bx_row, complete, covers, kraken, outcomes, own
from execution_audit import ImportStopped, Question, __main__
from execution_audit.session import Session
from test_random_records import ROUNDS, scenario

LOG = """When;Coin;B/S;Amount;Px;Exchange no.;Note
05.01.2026 10:00:00,250;SYNUSD;L;1,5;100,5;SYN-O1;x
05.01.2026 11:30;SYNUSD;S;2;101;SYN-O2;
"""
MAPPING = {
    "separator": ";", "decimal": ",", "time_format": "day-month-year", "time_zone": "+01:00", "constants": {"record": "fill"},
    "columns": {"When": "time", "Coin": "instrument", "B/S": "side", "Amount": "quantity", "Px": "price", "Exchange no.": "order_id", "Note": "ignored"},
    "values": {"side": {"L": "buy", "S": "sell"}},
}
VENUE = kraken(("T1", "O1", "09:00:00.25", "buy", "100.5", "1.5", 0), ("T2", "O2", "10:30:00", "sell", 101, 2, 0))


def read(text, mapping, *others, settings=None):
    file = Input("synthetic-log.csv", text.encode())
    files = {**(settings or {}).get("files", {}), file.sha256: {"mapping": mapping}}
    return analyze([file, *others], {"files": files})


class Mapping(unittest.TestCase):
    def asks(self, part, text=LOG, says="", **changes):
        mapping = {**MAPPING, **changes}
        with self.assertRaises(Question) as caught:
            read(text, {k: v for k, v in mapping.items() if v is not None})
        self.assertEqual((caught.exception.code, caught.exception.details["part"]), ("mapping", part))
        self.assertIn(says, caught.exception.message)
        return caught.exception

    def test_another_separator_time_and_words(self):
        result = read(LOG, MAPPING, VENUE)
        self.assertEqual(outcomes(result), {("F2", "match"): 2})
        source = next(s for s in result.sources if s.role == "own")
        self.assertEqual([(f.time - 1767603600 * 10**9, str(f.price), str(f.quantity), f.side) for f in source.fills],
                         [(250_000_000, "100.5", "1.5", "buy"), (5400 * 10**9, "101", "2", "sell")])
        # The evidence is the row as the user's file has it.
        self.assertEqual(source.raw(2), {"When": "05.01.2026 10:00:00,250", "Coin": "SYNUSD", "B/S": "L", "Amount": "1,5", "Px": "100,5",
                                         "Exchange no.": "SYN-O1", "Note": "x"})
        self.assertEqual(result.content["files"][1]["ignored_fields"], ["Note"])
        # 5 January could be 1 May: the report says what was stated.
        self.assertTrue(any("You stated day-month-year" in line for line in result.content["about"]))

    @covers("GA-9")
    def test_an_unclear_mapping_asks(self):
        without = {k: v for k, v in MAPPING["columns"].items() if k != "Note"}
        self.asks("columns", columns=without, says="'Note'")
        self.asks("columns", columns={**MAPPING["columns"], "Gone": "fee"}, says="'Gone'")
        self.asks("fields", columns={**MAPPING["columns"], "Note": "price"}, says="'price'")
        self.asks("fields", columns={**MAPPING["columns"], "Coin": "ignored"}, says="'instrument'")
        self.asks("fields", constants={}, says="'record'")
        self.asks("separator", separator=None)
        self.asks("separator", separator=",")
        self.asks("time_format", time_format=None)
        self.asks("time_zone", time_zone=None, says="no time zone")
        self.asks("decimal", decimal=None)
        self.asks("decimal", decimal=".", says="'1,5' contains a comma")
        self.asks("decimal", LOG.replace("1,5", "1.000,5"), says="thousands")
        problem = self.asks("values", values={}, says="side: 'L', 'S'")
        self.assertEqual(problem.details["words"], [{"field": "side", "values": ["L", "S"], "choices": ["buy", "sell"]}])
        # Prices as the side: not a list of forty questions.
        many = LOG + "".join(f"05.01.2026 11:30;SYNUSD;{n};2;101;;\n" for n in range(40))
        self.asks("columns", many, says="different words")
        # A date that the stated order cannot be, and one that fits no order.
        self.asks("time_format", LOG.replace("05.01.2026 11", "31.01.2026 11"), time_format="month-day-year", says="another order")
        self.asks("time_format", time_format="year-month-day")
        self.asks("time_format", LOG.replace("2026", "26"))
        with self.assertRaises(Question) as caught:  # seconds stated as milliseconds
            read(LOG.replace("05.01.2026 10:00:00,250", "1767603600").replace("05.01.2026 11:30", "1767609000"), {**MAPPING, "time_format": "milliseconds"})
        self.assertEqual(caught.exception.code, "time_unit")

    def test_every_time_format(self):
        # 2026-01-05T21:07:08.5Z, written in all supported ways.
        moment = 1767647228
        for text, how, zone in (
            ("2026-01-05T21:07:08.5Z", "year-month-day", None), ("2026/1/5 21:07:08.500", "year-month-day", "UTC"),
            ("2026-01-06 02:37:08.5 +0530", "year-month-day", "-03:00"), ("01/05/2026, 4:07:08.5 PM", "month-day-year", "-05:00"),
            ("5.1.2026 21:07:08,5 UTC", "day-month-year", None), (f"{moment}.5", "seconds", None), (f"{moment}500", "milliseconds", None),
            (f"{moment}500000", "microseconds", None), (f"{moment}500000000", "nanoseconds", "+01:00"),
        ):
            mapping = {**MAPPING, "separator": "|", "decimal": ".", "time_format": how, "time_zone": zone}
            line = f"When|Coin|B/S|Amount|Px|Exchange no.|Note\n{text}|SYN|S|1|1||"
            result = read(line, {k: v for k, v in mapping.items() if v})
            self.assertEqual(result.content["files"][0]["first_record"], "2026-01-05T21:07:08.5Z", text)
        for text, code in (("13:07:08 PM", "impossible_time"), ("24:07:08", "impossible_time")):
            with self.assertRaises(ImportStopped) as caught:
                read(LOG.replace("11:30", text), MAPPING)
            self.assertEqual(caught.exception.code, code)
        # The date in a column of its own.
        mapping = {**MAPPING, "columns": {**MAPPING["columns"], "Note": "date"}}
        text = LOG.replace("05.01.2026 ", "").replace("SYN-O1;x", "SYN-O1;05.01.2026").replace("SYN-O2;", "SYN-O2;05.01.2026")
        self.assertEqual(outcomes(read(text, mapping, VENUE)), {("F2", "match"): 2})

    def test_wrong_settings(self):
        for wrong in ([], {"colums": {}}, {"columns": {"a": "nonsense"}}, {"columns": {"a": 1}}, {"constants": {"account": "x"}}, {"constants": {"record": "x"}},
                      {"values": {"side": {"L": "long"}}}, {"values": {"price": {"1": "2"}}}, {"separator": "x"}, {"decimal": 1}, {"time_format": []},
                      {"time_zone": "Mars"}):
            with self.assertRaises(ImportStopped) as caught:
                read(LOG, wrong)
            self.assertEqual(caught.exception.code, "settings", wrong)

    @covers("GA-1")
    @covers("GA-2")
    def test_random_logs(self):
        """The random records of the Kraken test, with every separator, order of columns and time format, give the same answers."""
        styles = itertools.cycle(itertools.product(";\t|,", ("day-month-year", "month-day-year", "year-month-day"), ".,"))
        for seed, (separator, how, decimal) in zip(range(ROUNDS), styles):
            r, venue, mine, _ = scenario(seed)
            if not venue or not mine:
                continue
            documented = own(*mine)
            header, *rows = [line.split(",") for line in documented.data.decode().splitlines()]
            order = r.sample(range(len(header)), len(header))
            columns = {f"Column {i}": header[i] for i in order}
            date = {"day-month-year": "05.01.2026", "month-day-year": "01/05/2026", "year-month-day": "2026-01-05"}[how]
            lines = [separator.join(columns)]
            for row in rows:
                cells = [c.replace(".", decimal) if header[i] in ("quantity", "price", "fee", "decision_price") else c for i, c in enumerate(row)]
                cells = [c.replace("2026-01-05T", f"{date} ").replace("Z", "") if "time" in header[i] else c for i, c in enumerate(cells)]
                lines.append(separator.join(f'"{cells[i]}"' for i in order))
            mapping = {"separator": separator, "columns": columns, "time_format": how, "time_zone": "UTC", "decimal": decimal}
            file, books = Input("synthetic-other.csv", "\n".join(lines).encode()), kraken(*venue)
            settings = {"files": {**complete(books)["files"], **complete(file, records=["fill"])["files"]}}
            settings["files"][file.sha256]["mapping"] = mapping
            first, second = analyze([books, documented], complete(books, documented)), analyze([books, file], settings)
            for part in ("summary", "metrics", "matches"):
                self.assertEqual(first.content[part], second.content[part], seed)

    def test_the_same_saved_mapping_in_the_app_and_the_command(self):
        file = Input("synthetic-log.csv", LOG.encode())
        session = Session()
        problem = json.loads(session.analyze([file.data], "{}"))["problem"]
        self.assertEqual((problem["kind"], problem["code"]), ("question", "mapping"))
        self.assertEqual(json.loads(session.columns(file.sha256, ";"))["columns"][2], {"name": "B/S", "examples": ["L", "S"]})
        self.assertIn("another sign", json.loads(session.columns(file.sha256, ","))["problem"])
        shown = json.loads(session.analyze([file.data], json.dumps({"files": {file.sha256: {"mapping": MAPPING}}})))
        with tempfile.TemporaryDirectory() as folder:
            paths = {name: str(Path(folder, name)) for name in ("synthetic-log.csv", "mapping.json", "result.json")}
            Path(paths["synthetic-log.csv"]).write_bytes(file.data)
            Path(paths["mapping.json"]).write_text(json.dumps(MAPPING))
            with contextlib.redirect_stdout(io.StringIO()):
                __main__.main([paths["synthetic-log.csv"], "--mapping", paths["synthetic-log.csv"], paths["mapping.json"], "--json", paths["result.json"]])
            self.assertEqual(json.loads(Path(paths["result.json"]).read_bytes())["content_sha256"], shown["sha256"])

    def test_beside_a_file_with_private_columns(self):
        """A mapped log is cleaned like the documented one, and an export with private columns cannot be mapped."""
        venue = bx(bx_row("1", 1, 3600, "1.5", "100", symbol="SYN_USDC"))
        text = f"When;Coin;B/S;Amount;Px;Exchange no.;Note\n05.01.2026 11:00;SYN_USDC;L;1,5;99;SYN-ORDER-91;{PRIVATE['user_id']}\n"
        result = read(text, MAPPING, venue)
        saved = result.as_json().decode()
        self.assertEqual(outcomes(result), {("F2", "conflict"): 1})
        for secret in ("SYN-ORDER", "SYN-USER", "SYN-SUB", "SYN-CLIENT"):
            self.assertNotIn(secret, saved)
        self.assertIn('"Exchange no.":"order 1"', saved)
        with self.assertRaises(ImportStopped) as caught:
            analyze([venue], {"files": {venue.sha256: {"mapping": MAPPING}}})
        self.assertEqual((caught.exception.code, type(caught.exception)), ("unknown_format", ImportStopped))


if __name__ == "__main__":
    unittest.main()
