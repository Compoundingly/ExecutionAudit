"""Compare the product's results with an independent recomputation made from RULES.md alone.

    python3 tests/recompute/compare.py RESULTS.json [INPUTS.json]

RESULTS.json is the output of the other program, in the format described in RULES.md.
"""
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from execution_audit import Input, analyze  # noqa: E402

LEFT_OUT = {"O5"}  # rules that RULES.md does not describe


def cases(path):
    return json.loads(Path(path).read_text())["cases"]


def product(case):
    """The product's result for one case, in the format of RULES.md."""
    inputs = [Input(name, text.encode()) for name, text in case["files"].items()]
    names = {i.sha256: i.name for i in inputs}
    stated = {i.sha256: dict(zip(("complete_from", "complete_to"), case["complete"][i.name]))
              for i in inputs if i.name in case["complete"]}
    result = analyze(inputs, {"files": stated})
    metrics = result.content["metrics"]

    def rows(refs):
        return [f"{names[sha256]}:{row}" for sha256, row in refs]

    orders = metrics["orders"]
    timing = orders["timing"]["sent_time_to_first_fill"]
    return {
        "findings": [{"rule": f.rule, "comparison": f.comparison, "outcome": f.outcome, "left": rows(f.left),
                      "right": rows(f.right), "differences": [list(d) for d in f.fields]}
                     for f in result.work.findings if f.rule not in LEFT_OUT],
        "fills": {side: {m["instrument"]: {
            "buy": m["buy"], "sell": m["sell"], "fees": [[f["amount"], f["currency"]] for f in m["fees"]["by_currency"]],
        } for m in metrics[f"{side}_fills"]} for side in ("venue", "own")},
        "fill_rate": {name: {m["instrument"]: {k: m[k] for k in ("orders", "ordered", "executed", "rate")} for m in found}
                      for name, found in orders["fill_rate"].items() if found} if "available" not in orders["fill_rate"] else {},
        "slippage": None if isinstance(orders["slippage"], dict) else {
            m["instrument"]: {"orders": m["orders"], "cost": m["cost_in_quote_currency"], "basis_points": m["basis_points"]}
            for m in orders["slippage"]},
        "sent_to_first_fill": {"orders": timing["orders"], **timing["milliseconds"]} if timing["available"] else None,
    }


def flat(value, path=""):
    """Every single statement of a result as (path, value), with lists in any order."""
    if isinstance(value, dict) and value:
        for key in value:
            yield from flat(value[key], f"{path}/{key}")
    else:
        yield path, json.dumps(value, sort_keys=True)


def statements(result):
    found = Counter()
    for f in result["findings"]:
        found["finding", json.dumps({**f, "left": sorted(f["left"]), "right": sorted(f["right"]),
                                     "differences": sorted(f["differences"], key=str)}, sort_keys=True)] += 1
    fills = {side: {name: {**m, "fees": sorted(m["fees"], key=str)} for name, m in by.items()}
             for side, by in result["fills"].items()}
    found.update(flat({"fills": fills, **{k: result[k] for k in ("fill_rate", "slippage", "sent_to_first_fill")}}))
    return found


def main(path, inputs=HERE / "synthetic-inputs.json"):
    given = cases(inputs)
    other = json.loads(Path(path).read_text())
    total = different = 0
    for case in given:
        ours, theirs = statements(product(case)), statements(other[case["name"]])
        total += sum(ours.values())
        if ours != theirs:
            different += 1
            print(f"{case['name']}: files {', '.join(case['files'])}; complete {', '.join(case['complete']) or 'none'}")
            for who, extra in (("only the product", ours - theirs), ("only the recomputation", theirs - ours)):
                for kind, text in sorted(extra):
                    print(f"  {who}: {kind} {text}")
    print(f"{total} statements in {len(given)} cases, {different} cases differ")
    return 1 if different or not total else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
