"""Compare the product's results with an independent recomputation made from RULES.md alone.

    python3 tests/recompute/compare.py RESULTS.json [INPUTS.json]

RESULTS.json is the output of the other program, in the format described in RULES.md. If the inputs file lists
"rules", only the findings of these rules are compared, by RULES-BACKPACK.md. If it has "follows", the current
RULES.md is compared, otherwise the one the earlier programs were written from.
"""
import json
import sys
from collections import Counter
from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from execution_audit import Input, analyze, metrics, reconcile  # noqa: E402

LEFT_OUT = {"O5"}  # rules that RULES.md does not describe
REASONS = {  # the words of RULES.md for the sentences of the product
    None: None,
    "The quantities differ, so the fees were not compared.": "quantities_differ",
    "Neither file gives a fee.": "neither_gives_fee",
    "The own log gives no fee.": "own_gives_no_fee",
    "The venue file gives no fee.": "venue_gives_no_fee",
    "Not every fill gives a fee.": "not_every_fill",
    "Neither file states the currency of its fee.": "neither_names_currency",
    "The own log does not state the currency of its fee.": "own_names_no_currency",
    "The venue file does not state the currency of its fee.": "venue_names_no_currency",
    "The fees have several currencies or parts.": "several_currencies",
    metrics.DISPUTED: "disputed", metrics.NO_FILLS: "no_fills", metrics.UNPROVEN: "not_proven",
}
UNFILTERED = {"accounts": "in_file", "instruments": "all"}


def stated(case, current):
    """The case's periods as settings of the product."""
    files = {}
    for name, text in case["files"].items():
        kinds = {"kraken.csv": ["fill"], "fills.json": ["fill"], "orders.json": ["order"],
                 "backpack-fills.json": ["fill"], "backpack-orders.json": ["order"]}.get(name) \
            or [kind for kind in ("fill", "order") if f"\n{kind}," in text]
        entry = case["complete"].get(name)
        if current:
            if entry:
                files[name] = {"complete_from": entry["from"], "complete_to": entry["to"],
                               **({"complete_scope": {**UNFILTERED, **entry["scope"]}} if entry["scope"] else {})}
            continue
        if not entry and name == "fills.json":  # the rule before 0.1.0rc3: complete between its own first and last fill
            times = [datetime.fromtimestamp(row["time"] / 1000, UTC) for row in json.loads(text)]
            entry = [t.isoformat() for t in (min(times), max(times))] if min(times) < max(times) else None
        if entry:
            files[name] = {"complete_from": entry[0], "complete_to": entry[1], "complete_scope": {"records": kinds, **UNFILTERED}}
    return files


@contextmanager
def as_before():
    """independent.py follows RULES.md of 2026-12-26. Put back what changed since then, so its evidence can be repeated:

    sums had to be exactly equal, the lower of two middle values was the median, and a disputed side did not matter for a cost.
    """
    with mock.patch.object(reconcile.Precision, "sums_agree", lambda self, x, _, y, __: x == y), \
            mock.patch.object(metrics, "median", lambda ordered: ordered[(len(ordered) - 1) // 2]), \
            mock.patch.object(metrics, "in_dispute", lambda *_: False):
        yield


def product(case, rules=None, current=False):
    """The product's result for one case, in the format of RULES.md, or only the findings of some rules."""
    inputs = [Input(name, text.encode()) for name, text in case["files"].items()]
    names = {i.sha256: i.name for i in inputs}
    files = stated(case, current)
    with nullcontext() if rules or current else as_before():
        result = analyze(inputs, {"files": {i.sha256: files[i.name] for i in inputs if i.name in files}})

    def rows(refs):
        return [f"{names[sha256]}:{row}" for sha256, row in refs]

    findings = [{"rule": f.rule, "comparison": f.comparison, "outcome": f.outcome, "left": rows(f.left),
                 "right": rows(f.right), "differences": [currencies(d) if current else list(d) for d in f.fields],
                 **({"fee": [f.fee[0], REASONS[f.fee[1]]]} if current and f.fee else {})}
                for f in result.work.findings if (f.rule in rules if rules else f.rule not in LEFT_OUT)]
    if rules:
        return {"findings": findings}
    found = result.content["metrics"]
    orders = found["orders"]
    timing = orders["timing"]["sent_time_to_first_fill"]
    number = {f["number"]: names[f["sha256"]] for f in result.content["files"]}
    left_out = {}
    for m in orders["slippage_left_out"]:
        left_out.setdefault(m["instrument"], []).append([REASONS[m["reason"]], [f"{number[n]}:{row}" for n, row in m["records"]]])
    return {
        **({"slippage_left_out": left_out} if current else {}),
        "findings": findings,
        "fills": {side: {m["instrument"]: {
            "buy": m["buy"], "sell": m["sell"], "fees": [[f["amount"], f["currency"]] for f in m["fees"]["by_currency"]],
        } for m in found[f"{side}_fills"]} for side in ("venue", "own")},
        "fill_rate": {name: {m["instrument"]: {k: m[k] for k in ("orders", "ordered", "executed", "rate")} for m in rates}
                      for name, rates in orders["fill_rate"].items()} if "available" not in orders["fill_rate"] else {},
        "slippage": None if isinstance(orders["slippage"], dict) else {
            m["instrument"]: {"orders": m["orders"], "cost": m["cost_in_quote_currency"], "basis_points": m["basis_points"]}
            for m in orders["slippage"]},
        "sent_to_first_fill": {"orders": timing["orders"], **timing["milliseconds"]} if timing["available"] else None,
    }


def currencies(difference):
    """In a fee_currency difference RULES.md asks for the currencies. The product writes the amounts in front of them."""
    name, *values = difference
    return [name, *(v.split()[-1] for v in values)] if name == "fee_currency" else [name, *values]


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
    if "fills" not in result:
        return found
    fills = {side: {name: {**m, "fees": sorted(m["fees"], key=str)} for name, m in by.items()}
             for side, by in result["fills"].items()}
    found.update(flat({"fills": fills, **{k: result[k] for k in ("fill_rate", "slippage", "sent_to_first_fill")}}))
    if "slippage_left_out" in result:
        found.update(flat({"slippage_left_out": {name: sorted([why, sorted(rows)] for why, rows in m)
                                                 for name, m in result["slippage_left_out"].items()}}))
    return found


def main(path, inputs=HERE / "synthetic-inputs.json"):
    given = json.loads(Path(inputs).read_text())
    other = json.loads(Path(path).read_text())
    total = different = 0
    for case in given["cases"]:
        ours, theirs = statements(product(case, given.get("rules"), "follows" in given)), statements(other[case["name"]])
        total += sum(ours.values())
        if ours != theirs:
            different += 1
            print(f"{case['name']}: files {', '.join(case['files'])}; complete {', '.join(case['complete']) or 'none'}")
            for who, extra in (("only the product", ours - theirs), ("only the recomputation", theirs - ours)):
                for kind, text in sorted(extra):
                    print(f"  {who}: {kind} {text}")
    print(f"{total} statements in {len(given['cases'])} cases, {different} cases differ")
    return 1 if different or not total else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
