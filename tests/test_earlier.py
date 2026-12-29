"""Adding files to an earlier analysis gives the result of all files at once."""
import json
import random
import unittest
from pathlib import Path

from synthetic import DAY, Input, analyze, as_file, bx, bx_row, complete, covers, hl_fill, kraken, own
from execution_audit import ImportStopped, Question, verify
from execution_audit.earlier import Earlier
from execution_audit.session import Session
from test_random_records import ROUNDS, scenario

SAVED = Path(__file__).parent / "saved"
VENUE = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 0), ("T2", "O2", "09:01:00", "buy", 100, 1, 0), ("T3", "O3", "09:02:00", "buy", 100, 1, 0))
LOG = own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1"), dict(at="09:01:00", quantity=2, price=100, trade_id="T2"))
MORE = Input("synthetic-more.csv", own(dict(at="09:02:00", quantity=1, price=100, trade_id="T3"),
                                       dict(at="09:03:00", quantity=1, price=100, trade_id="T4")).data)


def session(*inputs, settings=None):
    s = Session()
    return s, json.loads(s.analyze([i.data for i in inputs], json.dumps(settings or {})))


class Adding(unittest.TestCase):
    def test_what_is_new_and_what_changed(self):
        settings = complete(VENUE)
        first = analyze([VENUE, LOG], settings)
        saved = Input("synthetic-result.json", first.as_json())
        for order in ([saved, VENUE, LOG, MORE], [MORE, LOG, saved, VENUE]):
            s, shown = session(*order)
            # The settings of the earlier result are used without asking again.
            self.assertEqual(s.save(shown["sha256"], "json"), analyze([VENUE, LOG, MORE], settings).as_json())
            # T1 still agrees and T2 still conflicts. T3 was not covered and now agrees. T4 is only in the new file.
            lines = {line["outcome"]: (line["new"], line["changed"], line["same"]) for line in shown["earlier"]["lines"]}
            self.assertEqual(lines, {"match": (0, 1, 1), "conflict": (0, 0, 1), "missing": (1, 0, 0)})
            self.assertEqual((shown["earlier"]["added"], shown["earlier"]["gone"]), (["File 2"], 0))
            page = json.loads(s.page(shown["sha256"], "own_log_against_venue", "fill", "match", 0, 9, True))
            self.assertEqual([f["since"] for f in page["findings"]], ["changed, was not covered"])
        # Nothing added: nothing is new.
        _, shown = session(saved, VENUE, LOG)
        self.assertEqual({(line["new"], line["changed"]) for line in shown["earlier"]["lines"]}, {(0, 0)})
        # A newer answer of the user replaces the earlier one.
        _, shown = session(saved, VENUE, LOG, settings={"files": {VENUE.sha256: {}}})
        self.assertEqual(shown["content"]["settings"]["files"], {})

    @covers("GA-4")
    def test_random_files_in_any_order(self):
        for seed in range(ROUNDS):
            r, venue, mine, _ = scenario(seed)
            if len(venue) < 2 or len(mine) < 2:
                continue
            files = [make(*rows[part::2]) for make, rows in ((kraken, venue), (own, mine)) for part in (0, 1)]
            files = [Input(f"synthetic-{n}.csv", f.data) for n, f in enumerate(files)]
            settings = complete(*files)
            together = analyze(files, settings).as_json()
            r.shuffle(files)
            known = files[:r.randrange(1, 4)]
            chosen = {i.sha256: settings["files"][i.sha256] for i in known}
            saved = Input("synthetic-result.json", analyze(known, {"files": chosen}).as_json())
            everything = [saved, *files]
            r.shuffle(everything)
            s, shown = session(*everything, settings={"files": {i.sha256: settings["files"][i.sha256] for i in files if i not in known}})
            self.assertEqual(s.save(shown["sha256"], "json"), together, seed)

    def test_results_of_version_0_1_0rc2(self):
        """They keep their hash. Continued with this version, a changed conclusion says why."""
        head = "record,time,instrument,side,quantity,price,trade_id\n"
        log = Input("", (head + "".join(f"fill,2026-01-05T09:0{n}:00Z,SYN,buy,1,10,{200 + n}\n" for n in range(3))).encode())
        fills = as_file([hl_fill(200, 1, 0, "1"), hl_fill(202, 3, 120, "1")])
        old = (SAVED / "synthetic-result-0.1.0rc2-automatic-period.json").read_bytes()
        self.assertTrue(verify(old))
        content = json.loads(old)["content"]
        self.assertEqual([(f["identifier"], f["outcome"]) for f in content["findings"]], [("201", "missing")])
        # The old version took a filtered export for complete. Now 201 is not covered, until the user states the scope.
        s, shown = session(Input("", old), log, fills)
        self.assertEqual([(f.key, f.outcome) for f in s.result.work.findings if f.outcome != "match"], [("201", "not_covered")])
        lines = {line["outcome"]: (line["new"], line["changed"], line["same"]) for line in shown["earlier"]["lines"]}
        self.assertEqual(lines, {"match": (0, 0, 2), "not_covered": (0, 1, 0)})
        self.assertIn("filtered", shown["earlier"]["explanation"])
        self.assertNotIn("SYNNAMEMARKER", json.dumps(shown) + s.save(shown["sha256"], "json").decode() + s.save(shown["sha256"], "html").decode())
        s, _ = session(Input("", old), log, fills, settings=complete(fills))
        self.assertEqual([(f.key, f.outcome) for f in s.result.work.findings if f.outcome != "match"], [("201", "missing")])
        # A missing file is described without its name, which the old result still holds.
        self.assertIn(b"SYNNAMEMARKER", old)
        _, shown = session(Input("", old), log)
        self.assertNotIn("SYNNAMEMARKER", json.dumps(shown))
        self.assertIn("hyperliquid-fills-json, 2 records", shown["problem"]["message"])

        # The user of the old version stated a period, but nothing asked for its scope.
        venue = kraken(("T1", "O1", "09:00:00", "buy", 100, 1, 1))
        mine = own(dict(at="09:00:00", quantity=1, price=100, trade_id="T1", fee=9, fee_currency="USD"),
                   dict(at="10:00:00", quantity=1, price=100, trade_id="T2"))
        old = (SAVED / "synthetic-result-0.1.0rc2-stated-period.json").read_bytes()
        self.assertTrue(verify(old))
        s, shown = session(Input("", old), venue, mine)
        self.assertEqual([(f.key, f.outcome) for f in s.result.work.findings if f.outcome != "match"], [("SYN-T2", "not_covered")])
        self.assertEqual([n["rule"] for n in shown["content"]["notes"]], ["D11"])
        self.assertEqual(shown["content"]["settings"]["files"][venue.sha256], {"complete_from": DAY[0], "complete_to": DAY[1]})
        self.assertEqual(shown["content"]["fee_check"]["unchecked"], [
            {"reason": "The venue file does not state the currency of its fee.", "findings": 1, "matches": 1}])
        s, shown = session(Input("", old), venue, mine, settings=complete(venue))
        self.assertEqual([(f.key, f.outcome) for f in s.result.work.findings if f.outcome != "match"], [("SYN-T2", "missing")])
        # A result of this version needs no such explanation.
        _, shown = session(Input("", s.save(shown["sha256"], "json")), venue, mine)
        self.assertIsNone(shown["earlier"]["explanation"])

    def test_a_missing_file_and_a_damaged_result(self):
        saved = analyze([VENUE, LOG]).as_json()
        _, shown = session(Input("r.json", saved), LOG, MORE)
        self.assertEqual((shown["problem"]["kind"], shown["problem"]["code"]), ("question", "earlier_files"))
        self.assertIn(f"kraken-trades-csv, 3 records from 2026-01-05 to 2026-01-05, SHA-256 {VENUE.sha256[:12]}.", shown["problem"]["message"])
        self.assertNotIn("synthetic-kraken", json.dumps(shown))
        changed = saved.replace(b'"conflict"', b'"matching"')
        self.assertNotEqual(changed, saved)
        for data in (changed, b'{"content_sha256":1}', b'{"content":{},"content_sha256":"44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"}',
                     b'{"content":' * 5000 + b'"content_sha256"', b'{"content_sha256"'):
            with self.assertRaises(ImportStopped) as caught:
                Earlier(data)
            self.assertEqual((caught.exception.code, type(caught.exception)), ("saved_result", ImportStopped))
        _, shown = session(Input("r.json", saved), Input("q.json", analyze([LOG]).as_json()))
        self.assertEqual(shown["problem"]["code"], "saved_result")
        r = random.Random(1)
        for _ in range(200):  # random damage never gives a result that looks continued
            data = bytearray(saved)
            data[r.randrange(len(data))] = r.randrange(256)
            try:
                found = Earlier(bytes(data))
            except ImportStopped:
                continue
            self.assertEqual(found.sha256, json.loads(saved)["content_sha256"])

    def test_an_answer_about_accounts_is_asked_again(self):
        """With another file the neutral letters can mean other accounts."""
        venue = bx(bx_row("1", 1, 0, "1"), bx_row("2", 2, 1, "1", subaccount_id="SYN-SUB-B"))
        log = own(dict(at="09:00:00", quantity=1, price=10, trade_id="1", instrument="SYN_USDC"))
        settings = {"accounts": {"files": sorted((venue.sha256, log.sha256)), "names": {"not named": "account A"}}}
        saved = Input("r.json", analyze([venue, log], settings).as_json())
        self.assertIn("content", session(saved, venue, log)[1])
        early = bx(bx_row("0", 9, 0, "1", timestamp="2026-01-01 00:00:00", subaccount_id="SYN-SUB-C"))
        shown = session(saved, venue, log, early)[1]
        self.assertEqual(shown["problem"]["code"], "which_account")
        self.assertTrue(issubclass(Question, ImportStopped))


if __name__ == "__main__":
    unittest.main()
