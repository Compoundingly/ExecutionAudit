"""Scores answers against the planted errors. Usage: score.py CASES ANSWERS
CASES is the folder of make_cases.py. ANSWERS holds NAME-CASE-RUN.txt, each with one JSON block at its end.
Without ANSWERS only the product is run and scored."""
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = "ABC"
SCOPE = {"records": ["fill"], "accounts": "in_file", "instruments": "all"}  # what the question told the models too


def product(folder, truth, turn):
    """The product's answer in the same form."""
    sys.path.insert(0, str(ROOT / "src"))
    from execution_audit import Input, analyze

    files = {name: Input(name, (folder / name).read_bytes()) for name in ("exchange.csv", "log.csv")}
    settings = {"files": {files[name].sha256: {"complete_from": a, "complete_to": b, "complete_scope": SCOPE} for name, (a, b) in truth["settings"].items()}}
    result = analyze(list(files.values())[:: 1 if turn % 2 else -1], settings)
    names = {i.sha256: name for name, i in files.items()}
    errors = []
    for f in result.work.findings:
        if f.outcome in ("conflict", "missing"):
            sha, row = (f.left or f.right)[0]
            kind = "conflict" if f.outcome == "conflict" or f.rule == "O3" else "missing_at_exchange" if f.left else "missing_in_log"
            errors.append({"kind": kind, "file": names[sha], "row": row})
    errors += [{"kind": "duplicate", "file": names[n.refs[1][0]], "row": n.refs[1][1]} for n in result.work.notes if n.rule == "D1"]
    totals, fees = {"buy": Decimal(0), "sell": Decimal(0)}, {}
    metrics = result.content["metrics"]
    for entry in metrics["venue_fills"] + metrics["system_fills"]:
        for side in totals:
            totals[side] += Decimal(entry[side]["quantity"]) if entry[side] else 0
        for fee in entry["fees"]["by_currency"]:
            name = fee["currency"] or "USD"  # Kraken's file does not name it, the question does
            fees[name] = fees.get(name, Decimal(0)) + Decimal(fee["amount"])
    return {"errors": errors, "bought": str(totals["buy"]), "sold": str(totals["sell"]), "fees": {k: str(v) for k, v in fees.items()}}


def read(path):
    blocks = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", path.read_text(), re.DOTALL)
    try:
        answer = json.loads(blocks[-1])
        return {"errors": [{"kind": str(e["kind"]), "file": str(e["file"]), "row": int(e["row"])} for e in answer["errors"]],
                "bought": str(answer["bought"]), "sold": str(answer["sold"]), "fees": {str(k): str(v) for k, v in answer["fees"].items()}}
    except (IndexError, KeyError, TypeError, ValueError, AttributeError):
        return {"errors": [], "bought": "", "sold": "", "fees": {}}


def exact(text):
    try:
        return Decimal(text).normalize()
    except InvalidOperation:
        return None


def score(answer, truth):
    found, false = set(), []
    for error in answer["errors"]:
        hit = [n for n, planted in enumerate(truth["errors"])
               if planted["kind"] == error["kind"] and [error["file"], error["row"]] in [list(r) for r in planted["rows"]]]
        if hit:
            found.add(hit[0])
        elif [error["file"], error["row"]] not in truth["either"]:
            false.append((error["kind"], error["file"], error["row"]))
    figures = [exact(answer[k]) == exact(truth[k]) for k in ("bought", "sold")]
    figures += [exact(answer["fees"].get(k, "")) == exact(v) for k, v in truth["fees"].items()]
    total = len(truth["errors"]) + len(figures)
    same = (tuple(sorted(found)), tuple(sorted(set(false))), tuple(str(exact(answer[k])) for k in ("bought", "sold")),
            tuple(sorted((k, str(exact(v))) for k, v in answer["fees"].items())))
    missed = [truth["errors"][n] for n in range(len(truth["errors"])) if n not in found]
    return {"correct": len(found) + sum(figures), "of": total, "false": len(set(false)), "wrong_figures": figures.count(False),
            "missed": [f"{m['kind']} {m['rows'][0][0]}:{m['rows'][0][1]}" for m in missed], "alarms": sorted(set(false))}, same


def main(cases, answers=None):
    runs = {}
    for case in CASES:
        truth = json.loads((cases / f"truth-{case}.json").read_text())
        for turn in (1, 2, 3):
            runs.setdefault("product", {}).setdefault(case, []).append(score(product(cases / case, truth, turn), truth))
        for path in sorted(answers.glob(f"*-{case}-*.txt")) if answers else ():
            runs.setdefault(path.name.split(f"-{case}-")[0], {}).setdefault(case, []).append(score(read(path), truth))
    for name, by_case in runs.items():
        everything = [s for found in by_case.values() for s, _ in found]
        print(f"\n{name}")
        for case, found in by_case.items():
            for turn, (s, _) in enumerate(found, 1):
                print(f"  {case}{turn}: {s['correct']} of {s['of']} correct, {s['false']} false alarms, {s['wrong_figures']} wrong figures")
                for what in ("missed", "alarms"):
                    if s[what]:
                        print(f"      {what}: {s[what][:12]}{' and more' if len(s[what]) > 12 else ''}")
        different = sum(len({same for _, same in found}) > 1 for found in by_case.values())
        share = sum(s["correct"] / s["of"] for s in everything) / len(everything)
        alarms = sum(s["false"] for s in everything) / len(everything)
        behind = (share < 0.95) + (alarms >= 1) + (different >= 2)
        print(f"  all: {share:.1%} correct on average, {alarms:.2f} false alarms per run, another answer in {different} of {len(by_case)} cases, "
              f"behind on {behind} of 3 measures")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
