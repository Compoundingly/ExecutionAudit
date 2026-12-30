"""Keeps the table of guarantees in docs/SPEC.md and the tests together, and tests the tests."""
import io
import os
import re
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

import synthetic  # noqa: F401  puts the product on the path
from execution_audit import analysis, metrics, model, reconcile, report
from execution_audit.adapters import kraken

ROOT = Path(__file__).resolve().parents[1]
IN_BROWSER = {"GA-8": "web/tests/privacy.spec.ts"}

real_aliases, real_canonical = reconcile.Reconciliation.client_aliases, analysis.canonical


def previous_row(source, row):
    entry = source.rows[max(row - source.first_row - 1, 0)]
    return dict(zip(source.header, entry)) if source.header else entry


# One realistic mistake per guarantee. The marked tests must fail when it is made.
SABOTAGE = {
    "GA-1": lambda: mock.patch.object(model.Coverage, "includes", lambda *_: True),
    "GA-2": lambda: mock.patch.object(
        reconcile.Reconciliation, "client_aliases", lambda s: {k: {min(v)} for k, v in real_aliases(s).items()}),
    "GA-3": lambda: mock.patch.object(reconcile.Side, "without_copies", lambda s, records, kind: list(records)),
    "GA-4": lambda: mock.patch.object(analysis, "canonical", lambda v: real_canonical({"v": v, "x": os.urandom(4).hex()})),
    "GA-5": lambda: mock.patch.object(metrics, "notional", lambda fills: Decimal(sum(float(f.price) * float(f.quantity) for f in fills))),
    "GA-6": lambda: mock.patch.object(model.Source, "raw", previous_row),
    "GA-7": lambda: mock.patch.object(report, "safe", str),
    "GA-9": lambda: mock.patch.object(kraken, "check_fields", lambda *_: []),
    "GA-10": lambda: mock.patch.object(reconcile, "INTERNAL", reconcile.INDEPENDENT),
    "GA-11": lambda: mock.patch.object(reconcile, "UNCHECKED", reconcile.EQUAL),
}


def marked_tests():
    found = {}

    def walk(suite):
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                walk(item)
            else:
                for name in getattr(getattr(item, item._testMethodName), "guarantees", ()):
                    found.setdefault(name, []).append(item)

    for name in ("test_cases", "test_hostile_input", "test_random_records"):
        walk(unittest.defaultTestLoader.loadTestsFromName(name))
    return found


class Guarantees(unittest.TestCase):
    def test_every_guarantee_has_tests(self):
        stated = set(re.findall(r"^\| (GA-\d+) \|", (ROOT / "docs/SPEC.md").read_text(), re.MULTILINE))
        in_browser = {n for n, path in IN_BROWSER.items() if n in (ROOT / path).read_text()}
        self.assertEqual(stated, set(marked_tests()) | in_browser)
        self.assertEqual(stated, set(SABOTAGE) | in_browser)

    def test_the_tests_notice_a_broken_core(self):
        tests = marked_tests()
        for name, sabotage in SABOTAGE.items():
            with self.subTest(name), sabotage():
                result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.TestSuite(tests[name]))
                self.assertFalse(result.wasSuccessful(), f"{name}: the tests did not notice")


if __name__ == "__main__":
    unittest.main()
