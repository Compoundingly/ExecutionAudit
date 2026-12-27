"""The documentation stays true: its examples run, and its lists are complete."""
import contextlib
import io
import os
import re
import shlex
import tempfile
import unittest
from pathlib import Path

import synthetic  # noqa: F401  puts src on the path

import execution_audit
from execution_audit.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
API = (ROOT / "docs/PYTHON-API.md").read_text()


class Documentation(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(ROOT)

    def test_the_python_examples_run(self):
        blocks = re.findall(r"```python\n(.*?)```", API, re.DOTALL)
        self.assertEqual(len(blocks), 2)
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            first, second = ({} for _ in blocks)
            exec(blocks[0], first)
            exec(blocks[1], second)
        # By hand: the own log has 101.30 for T3, the export 101.20. T9 is only in the log, and the export was stated to be complete.
        self.assertIn("conflict F1 SYNTHETIC-T3 ", said.getvalue())
        self.assertIn("missing F4 SYNTHETIC-T9 ", said.getvalue())
        self.assertTrue(first["page"].lower().startswith(b"<!doctype html>"))
        self.assertEqual(second["gone"], 0)
        self.assertIn("new", second["states"])

    def test_the_command_in_the_readme_runs(self):
        command = next(line for line in (ROOT / "README.md").read_text().splitlines() if "--html report.html" in line)
        words = shlex.split(command)
        self.assertEqual(words[:4], ["PYTHONPATH=src", "python3", "-m", "execution_audit"])
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            out = {name: str(Path(folder, name)) for name in ("report.html", "result.json")}
            self.assertEqual(main([out.get(word, word) for word in words[4:]]), 1)  # 1: the example has conflicts
            self.assertTrue(all(Path(path).stat().st_size for path in out.values()))

    def test_the_lists_are_complete(self):
        source = "\n".join(path.read_text() for path in (ROOT / "src").rglob("*.py"))
        table = API.split("## Stops and questions")[1].split("## The result")[0]
        for kind in ("Question", "ImportStopped"):
            row = next(line for line in table.splitlines() if line.startswith(f"| `{kind}`"))
            raised = set(re.findall(kind + r"\(\s*\"([a-z_]+)\"", source))
            self.assertEqual(raised, set(re.findall(r"`([a-z_]+)`", row.split("|")[2])), kind)
        for name in execution_audit.__all__:
            if name != "__version__":
                self.assertIn(f"`{name}", API)
        for name in execution_audit.analysis.DEFAULTS.keys() | execution_audit.analysis.FILE_SETTINGS:
            self.assertIn(f"`{name}`", API)

    def test_links_lead_to_public_files(self):
        for page in (p for p in ROOT.rglob("*.md") if not {"node_modules", "internal"} & set(p.parts)):
            for target in re.findall(r"\]\((?!https?:|#|mailto:)([^)#\s]+)", page.read_text()):
                with self.subTest(f"{page.name}: {target}"):
                    self.assertTrue((page.parent / target).exists())
                    self.assertNotIn("internal", target)

    def test_every_key_of_a_result_is_described(self):
        names = ("synthetic-kraken-trades.csv", "synthetic-own-log.csv")
        inputs = [execution_audit.Input(n, (ROOT / "examples" / n).read_bytes()) for n in names]
        result = execution_audit.analyze(inputs, {"instruments": {"SYN/USD": "SYNUSD"}})
        for key in result.content:
            self.assertIn(f"`{key}`", API)


if __name__ == "__main__":
    unittest.main()
