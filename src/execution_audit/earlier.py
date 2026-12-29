"""Adding files to an earlier analysis.

A saved result holds the settings and the hash of every file it used, but not the files. To go on, the same
files are read again together with the new ones, so the result is the one that all files at once give. What
is new against the earlier result is shown beside it and is never part of it.
"""
import hashlib
import json
from collections import defaultdict

from .errors import ImportStopped, Question
from .reading import text_of

FORMAT = "execution-audit-result/1"
# What changed with 0.1.0rc3, for people who continue a result of an earlier version.
BEFORE_RC3 = ("0.1.0.dev", "0.1.0rc1", "0.1.0rc2")
SINCE_RC3 = (
    "That version could say \"missing\" without knowing whether a file was filtered. Now a file proves absence only after you state "
    "for which period, records, accounts and instruments it is complete, so a finding can change from missing to not covered. "
    "It also did not say when a fee was not checked, and calculated slippage for orders whose side is in dispute."
)
GROUPS = {"F1": "F", "F2": "F", "F3": "F", "F4": "F", "O1": "O", "O2": "O"}  # rules that answer the same question


def is_saved_result(data):
    return data.lstrip()[:1] == b"{" and b'"content_sha256"' in data[-20_000_000:]


class Earlier:
    def __init__(self, data):
        from .analysis import canonical  # analysis builds results, this module only reads them

        try:
            saved = json.loads(text_of(data))
            content = saved["content"]
            if hashlib.sha256(canonical(content)).hexdigest() != saved["content_sha256"]:
                raise ImportStopped("saved_result", "This saved result does not match its hash. It was changed or damaged.")
            if content["format"] != FORMAT:
                raise ImportStopped("saved_result", "This saved result has a format that this version cannot continue.")
            self.sha256, self.software, self.settings = saved["content_sha256"], str(content["software"]), dict(content["settings"])
            # The names in file_names are not used: up to version 0.1.0rc2 they were the names on the disk.
            self.files = {f["sha256"]: {"sha256": str(f["sha256"]), "reader": str(f["adapter"]), "records": sum(f["records"].values()),
                                        "first": str(f["first_record"]), "last": str(f["last_record"])} for f in content["files"]}
            self.findings = list(findings(content))
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
            raise ImportStopped("saved_result", "This file is not a complete saved result.") from None

    def merged(self, settings):
        """The earlier answers, unless the user has given a newer one."""
        new = settings or {}
        return {**self.settings, **new, **{part: {**self.settings.get(part, {}), **new.get(part, {})} for part in ("instruments", "files")},
                "accounts": new.get("accounts") or self.settings.get("accounts", {})}

    def ask_for_files(self, inputs):
        missing = [f for sha256, f in self.files.items() if sha256 not in {i.sha256 for i in inputs}]
        if missing:
            names = "; ".join(f"{f['reader'][:40]}, {f['records']} records from {f['first'][:10]} to {f['last'][:10]}, SHA-256 {f['sha256'][:12]}"
                              for f in missing[:20])
            raise Question("earlier_files", "A saved result does not contain the files it was made from. Please choose these unchanged "
                           f"files again: {names}. Or remove the saved result to start anew.", missing=missing[:100])

    def explanation(self):
        """Why findings can differ although no file did, or None."""
        return SINCE_RC3 if self.software.startswith(BEFORE_RC3) else None

    def compare(self, result):
        """For every finding of the new result: new, changed with the earlier outcomes, or None if nothing changed."""
        before = defaultdict(set)
        for number, (key, refs, _, _) in enumerate(self.findings):
            for ref in refs:
                before[key, ref].add(number)
        states, seen = [], set()
        for key, refs, outcome, facts in findings(result.content):
            same = set().union(*(before.get((key, ref), ()) for ref in refs))
            seen |= same
            old = [self.findings[n] for n in sorted(same)]
            if not old:
                state = "new"
            elif len(old) == 1 and old[0][1:] == (refs, outcome, facts):
                state = None
            else:
                state = "changed, was " + " and ".join(sorted({o[2].replace("_", " ") for o in old}))
            states.append(state)
        return states, len(self.findings) - len(seen)


def findings(content):
    """(question, records, outcome, facts) of every finding, in the fixed order of a result: matches last."""
    files = {f["number"]: f["sha256"] for f in content["files"]}
    for f in content["findings"]:
        refs = tuple((side, r["file"], r["row"]) for side in ("left", "right") for r in f[side])
        facts = tuple((d["field"], d["left"], d["right"]) for d in f["differences"]) + (f["candidate_count"],)
        yield (f["comparison"], f["records"], GROUPS.get(f["rule"], f["rule"])), refs, f["outcome"], facts
    for rule, comparison, left, right in content["matches"]:
        refs = tuple((side, files[n], row) for side, found in (("left", left), ("right", right)) for n, row in found)
        kind = "fill" if rule.startswith("F") else "order"
        yield (comparison, kind, GROUPS.get(rule, rule)), refs, "match", (0,)
