"""Repository safety checks. Standard library only; reads files, runs nothing.

A pull request can change this file too, so a green result never replaces reading the diff.
"""
import re
import subprocess
import sys
from pathlib import Path

MAX_BYTES = 1_000_000
HIDDEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")
CREDENTIAL = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}"
    r"|\bAKIA[0-9A-Z]{16}\b|\bsk-[A-Za-z0-9_-]{30,}"
)
PINNED = re.compile(r"^(\./\S+|[\w.-]+/[\w./-]+@[0-9a-f]{40})$")
FORBIDDEN_IN_WORKFLOW = {
    r"\bpull_request_target\b": "privileged trigger",
    r"\bworkflow_run\b": "privileged trigger",
    r"\bsecrets\b": "uses secrets",
    r"\bself-hosted\b": "self-hosted runner",
    r":\s*write\b|\bwrite-all\b": "write permission",
}


def check_text(name, text):
    """Return the problems in one file as readable lines."""
    problems = []
    if HIDDEN.search(text):
        problems.append(f"{name}: hidden or direction-changing character")
    if CREDENTIAL.search(text):
        problems.append(f"{name}: looks like a credential")
    if name.startswith(".github/workflows/"):
        problems += check_workflow(name, text)
    return problems


def check_workflow(name, text):
    code = "\n".join(re.sub(r"(^|\s)#.*", "", line) for line in text.splitlines())
    problems = [
        f"{name}: {why}" for pattern, why in FORBIDDEN_IN_WORKFLOW.items() if re.search(pattern, code)
    ]
    if not re.search(r"^permissions:", code, re.MULTILINE):
        problems.append(f"{name}: no top-level permissions")
    for target in re.findall(r"\buses:\s*['\"]?([^\s'\"]+)", code):
        if not PINNED.match(target):
            problems.append(f"{name}: action not pinned to a full commit: {target}")
    return problems


def tracked_files():
    """Yield (mode, path) from the Git index."""
    listing = subprocess.run(["git", "ls-files", "-s", "-z"], check=True, capture_output=True).stdout
    for entry in filter(None, listing.decode().split("\0")):
        details, path = entry.split("\t", 1)
        yield details.split()[0], path


def main():
    problems = []
    for mode, path in tracked_files():
        if mode in ("120000", "160000"):
            problems.append(f"{path}: symbolic links and submodules are not allowed")
            continue
        data = Path(path).read_bytes()
        if len(data) > MAX_BYTES:
            problems.append(f"{path}: larger than {MAX_BYTES} bytes")
        try:
            problems += check_text(path, data.decode())
        except UnicodeDecodeError:
            problems.append(f"{path}: binary file, needs an explicit exception")
    print("\n".join(problems) or "repository checks passed")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
