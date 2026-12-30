"""The second programs in tests/recompute must give the core's results on all invented cases."""
import io
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

FOLDER = Path(__file__).resolve().parent / "recompute"
sys.path.insert(0, str(FOLDER))
import compare  # noqa: E402


class Recomputation(unittest.TestCase):
    def test_both_programs_agree(self):
        for program, name in (("independent.py", "synthetic-inputs.json"), ("independent.py", "synthetic-inputs-2.json"),
                              ("independent_backpack.py", "synthetic-inputs-3.json"), ("independent_rc3.py", "synthetic-inputs-4.json")):
            with self.subTest(name), TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as out:
                results = Path(folder, "results.json")
                subprocess.run([sys.executable, "-I", FOLDER / program, FOLDER / name, results], check=True)
                self.assertEqual(compare.main(results, FOLDER / name), 0, out.getvalue())


if __name__ == "__main__":
    unittest.main()
