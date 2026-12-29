"""What the browser app needs from the core: results in pages, as JSON text. No calculation happens here."""
import json

from . import adapters
from .analysis import Input, analyze
from .earlier import Earlier, is_saved_result
from .errors import ImportStopped
from .report import render

LEFT_OUT = ("findings", "matches", "fee_check", "rules")


class Session:
    def __init__(self):
        self.result = None
        self.inputs = {}
        self.states = None  # what changed against an earlier result, one entry for each finding

    def analyze(self, buffers, settings):
        """Returns an overview, or the question or problem that stopped the import.

        "chosen" has the hash of every buffer in its order, so the page can name the files by its own labels.
        The names on the disk never get here.
        """
        self.result = None
        inputs = [Input("", data) for data in buffers]
        chosen = [i.sha256 for i in inputs]
        self.inputs = {i.sha256: i for i in inputs}
        settings = json.loads(settings)
        present = {i.sha256 for i in inputs}  # the page keeps answers for files that were removed again
        self.states, earlier, gone = None, None, 0
        try:
            saved = [i for i in inputs if is_saved_result(i.data)]
            if len(saved) > 1:
                raise ImportStopped("saved_result", "Only one saved result can be continued at a time.", file=saved[1].sha256)
            if saved:
                inputs.remove(saved[0])
                earlier = read_earlier(saved[0])
                settings = earlier.merged(settings)
                earlier.ask_for_files(inputs)
            settings["files"] = {k: v for k, v in settings.get("files", {}).items() if k in present}
            self.result = analyze(inputs, settings)
        except ImportStopped as problem:
            return dump({"problem": problem.as_dict(), "chosen": chosen, "settings": settings})
        if earlier:
            self.states, gone = earlier.compare(self.result)
        content = self.result.content
        return dump({
            "content": {**{k: v for k, v in content.items() if k not in LEFT_OUT}, "fee_check": {
                **content["fee_check"], "unchecked": [{**u, "matches": len(u["matches"])} for u in content["fee_check"]["unchecked"]]}},
            "chosen": chosen,
            "sha256": self.result.sha256, "file_names": self.result.names, "settings": content["settings"],
            "earlier": earlier and self.since(earlier, gone),
        })

    def since(self, earlier, gone):
        counts = {}
        for finding, state in zip(self.result.work.findings, self.states, strict=True):
            key = finding.comparison, finding.kind, finding.outcome
            line = counts.setdefault(key, {"comparison": key[0], "records": key[1], "outcome": key[2], "new": 0, "changed": 0, "same": 0})
            line["same" if state is None else "new" if state == "new" else "changed"] += 1
        added = [name for sha256, name in self.result.names.items() if sha256 not in earlier.files]
        return {"sha256": earlier.sha256, "software": earlier.software, "explanation": earlier.explanation(), "added": sorted(added), "gone": gone,
                "lines": [counts[key] for key in sorted(counts)]}

    def shown(self, sha256):
        """The page names the result it shows. Another result must never be taken for it."""
        if self.result is None or self.result.sha256 != sha256:
            raise RuntimeError("The files changed. This result is no longer available.")
        return self.result

    def columns(self, sha256, separator):
        """The columns of a file the user is about to name, with a few values of each."""
        try:
            return dump({"columns": adapters.preview(self.inputs[sha256].data, separator)})
        except ImportStopped as problem:
            return dump({"problem": problem.message})

    def page(self, sha256, comparison, records, outcome, start, count, only_new=False):
        """Findings of one kind, in the order of the saved result, with their original records."""
        result = self.shown(sha256)
        states = self.states or [None] * len(result.work.findings)
        chosen = [(f, state) for f, state in zip(result.work.findings, states, strict=True)
                  if (f.comparison, f.kind, f.outcome) == (comparison, records, outcome) and (state or not only_new)]
        return dump({
            "total": len(chosen),
            "findings": [{**as_text(result.describe_finding(f)), "meaning": result.content["rules"][f.rule], "since": state}
                         for f, state in chosen[start:start + count]],
        })

    def save(self, sha256, kind):
        result = self.shown(sha256)
        return result.as_json() if kind == "json" else render(result)


def read_earlier(item):
    try:
        return Earlier(item.data)
    except ImportStopped as problem:
        problem.details["file"] = item.sha256
        raise


def as_text(finding):
    """Original values as text, because JavaScript would round long numbers."""
    for side in ("left", "right", "candidates"):
        for entry in finding[side]:
            entry["original"] = {k: v if isinstance(v, str) else json.dumps(v, default=str, ensure_ascii=False)
                                 for k, v in entry["original"].items()}
    return finding


def dump(value):
    return json.dumps(value, default=str)
