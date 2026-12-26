import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from check_repo import check_text  # noqa: E402

SAFE = "on: pull_request\npermissions:\n  contents: read\njobs:\n  a:\n    steps:\n      - uses: a/b@" + "0" * 40 + " # v1\n"
WORKFLOW = ".github/workflows/x.yml"


class CheckRepo(unittest.TestCase):
    def assert_found(self, text, part, name=WORKFLOW):
        self.assertTrue(any(part in p for p in check_text(name, text)), check_text(name, text))

    def test_safe_workflow_passes(self):
        self.assertEqual(check_text(WORKFLOW, SAFE), [])

    def test_comment_may_name_a_forbidden_trigger(self):
        self.assertEqual(check_text(WORKFLOW, "# never pull_request_target\n" + SAFE), [])

    def test_unsafe_workflows_are_found(self):
        self.assert_found(SAFE.replace("pull_request", "pull_request_target"), "privileged trigger")
        self.assert_found(SAFE.replace("contents: read", "contents: write"), "write permission")
        self.assert_found(SAFE.replace("0" * 40, "v1"), "not pinned")
        self.assert_found(SAFE.replace("permissions:\n  contents: read\n", ""), "no top-level permissions")
        self.assert_found(SAFE + "      - run: echo ${{ secrets.X }}\n", "uses secrets")

    def test_hidden_character_and_credential_are_found(self):
        self.assert_found("a = 1 \u202e", "hidden", "a.py")
        self.assert_found("AKIA" + "A" * 16, "credential", "a.txt")

    def test_ordinary_text_passes(self):
        self.assertEqual(check_text("README.md", "Fees in several currencies: write them down."), [])


if __name__ == "__main__":
    unittest.main()
