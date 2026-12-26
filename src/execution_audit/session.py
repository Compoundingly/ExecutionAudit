"""What the browser app needs from the core: results in pages, as JSON text. No calculation happens here."""
import json

from .analysis import Input, analyze
from .errors import ImportStopped
from .report import render

LEFT_OUT = ("findings", "matches", "rules")


class Session:
    def __init__(self):
        self.result = None

    def analyze(self, names, buffers, settings):
        """Returns an overview, or the question or problem that stopped the import."""
        self.result = None
        inputs = [Input(name, data) for name, data in zip(names, buffers, strict=True)]
        settings = json.loads(settings)
        present = {i.sha256 for i in inputs}  # the page keeps answers for files that were removed again
        settings["files"] = {k: v for k, v in settings.get("files", {}).items() if k in present}
        try:
            self.result = analyze(inputs, settings)
        except ImportStopped as problem:
            return dump({"problem": problem.as_dict(), "file_names": {i.sha256: i.name for i in inputs}})
        content = self.result.content
        return dump({
            "content": {k: v for k, v in content.items() if k not in LEFT_OUT},
            "sha256": self.result.sha256, "file_names": self.result.names,
        })

    def shown(self, sha256):
        """The page names the result it shows. Another result must never be taken for it."""
        if self.result is None or self.result.sha256 != sha256:
            raise RuntimeError("The files changed. This result is no longer available.")
        return self.result

    def page(self, sha256, comparison, records, outcome, start, count):
        """Findings of one kind, in the order of the saved result, with their original records."""
        result = self.shown(sha256)
        chosen = [f for f in result.work.findings
                  if (f.comparison, f.kind, f.outcome) == (comparison, records, outcome)]
        return dump({
            "total": len(chosen),
            "findings": [{**as_text(result.describe_finding(f)), "meaning": result.content["rules"][f.rule]}
                         for f in chosen[start:start + count]],
        })

    def save(self, sha256, kind):
        result = self.shown(sha256)
        return result.as_json() if kind == "json" else render(result)


def as_text(finding):
    """Original values as text, because JavaScript would round long numbers."""
    for side in ("left", "right", "candidates"):
        for entry in finding[side]:
            entry["original"] = {k: v if isinstance(v, str) else json.dumps(v, default=str, ensure_ascii=False)
                                 for k, v in entry["original"].items()}
    return finding


def dump(value):
    return json.dumps(value, default=str)
