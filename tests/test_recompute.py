"""The second program in tests/recompute/independent.py must give the core's results on all invented cases."""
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
        for name in ("synthetic-inputs.json", "synthetic-inputs-2.json"):
            with self.subTest(name), TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as out:
                results = Path(folder, "results.json")
                subprocess.run([sys.executable, "-I", FOLDER / "independent.py", FOLDER / name, results], check=True)
                self.assertEqual(compare.main(results, FOLDER / name), 0, out.getvalue())


if __name__ == "__main__":
    unittest.main()
