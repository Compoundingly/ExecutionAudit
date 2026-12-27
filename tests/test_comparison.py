"""The invented cases of the comparison with a language model: the product must find what was planted, and nothing else."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent / "comparison"))
import make_cases  # noqa: E402
import score  # noqa: E402


class Comparison(unittest.TestCase):
    def test_the_product_on_the_three_cases(self):
        with TemporaryDirectory() as folder:
            make_cases.main(folder)
            for case in score.CASES:
                truth = json.loads(Path(folder, f"truth-{case}.json").read_text())
                results = [score.score(score.product(Path(folder, case), truth, turn), truth) for turn in (1, 2)]
                self.assertEqual((results[0][0]["correct"], results[0][0]["false"]), (results[0][0]["of"], 0), results[0][0])
                self.assertEqual(results[0], results[1])

    def test_the_scoring(self):
        truth = {"errors": [{"kind": "conflict", "rows": [["log.csv", 5], ["exchange.csv", 7]]}, {"kind": "duplicate", "rows": [["exchange.csv", 2]]}],
                 "either": [["exchange.csv", 9]], "bought": "1.50", "sold": "2", "fees": {"USD": "0.1"}}
        answer = {"errors": [{"kind": "conflict", "file": "exchange.csv", "row": 7}, {"kind": "conflict", "file": "log.csv", "row": 5},
                             {"kind": "missing_in_log", "file": "exchange.csv", "row": 9}, {"kind": "conflict", "file": "exchange.csv", "row": 2}],
                  "bought": "1.5", "sold": "2.0000001", "fees": {"USD": "0.10"}}
        found = score.score(answer, truth)[0]
        self.assertEqual((found["correct"], found["of"], found["false"], found["wrong_figures"]), (3, 5, 1, 1))
        with TemporaryDirectory() as folder:
            path = Path(folder, "x-A-1.txt")
            path.write_text("words ```json\n" + json.dumps(answer) + "\n``` more")
            self.assertEqual(score.read(path)["bought"], "1.5")
            path.write_text("no answer")
            self.assertEqual(score.read(path)["errors"], [])


if __name__ == "__main__":
    unittest.main()
