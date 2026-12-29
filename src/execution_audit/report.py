"""The readable report: one HTML file without scripts, links or outside resources."""
import json
import re
from html import escape

MAX_SHOWN = 1000
PRIVATE_CONTENT = "It holds prices, sizes, times, identifiers, your settings and original rows from your files."
TITLES = {
    "conflict": "Conflict", "missing": "Missing", "ambiguous": "Ambiguous",
    "not_covered": "Not covered", "match": "Match",
}
COMPARISONS = {
    "own_log_against_venue": "Own log against venue",
    "venue_against_itself": "Venue's own lists against each other",
    "own_log_against_itself": "Own log against itself",
}
SIDES = {
    "own_log_against_venue": ("Own log", "Venue"),
    "venue_against_itself": ("Venue order", "Venue fills"),
    "own_log_against_itself": ("Own order", "Own fills"),
}
_INVISIBLE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]")
STYLE = """body{font:15px/1.5 system-ui,sans-serif;max-width:70rem;margin:2rem auto;padding:0 1rem;color:#1b1f24}
table{border-collapse:collapse;margin:.5rem 0 1.5rem;width:100%}th,td{border:1px solid #c9ced6;padding:.3rem .6rem;
text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#f1f3f6}td.n{text-align:right}
article{border:1px solid #c9ced6;border-left:6px solid #6b7280;padding:.6rem 1rem;margin:.8rem 0}
article.conflict,article.missing{border-left-color:#b42318}article.ambiguous{border-left-color:#b54708}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f6f7f9;padding:.5rem;margin:.3rem 0}h3{margin:.2rem 0}"""


def safe(value):
    """Text from a file: never markup, and no invisible or direction-changing characters."""
    if value is None:
        return "not available"
    return escape(_INVISIBLE.sub(lambda m: f"\\u{ord(m[0]):04x}", str(value)))


def table(head, rows):
    top = "".join(f"<th>{safe(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{safe(c)}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><tr>{top}</tr>{body}</table>"


def render(analysis):
    c = analysis.content
    files = {f["sha256"]: f["number"] for f in c["files"]}
    parts = [
        "<h1>Trading record check</h1>",
        f"<p>Result hash <code>{analysis.sha256}</code>, software {safe(c['software'])}. "
        "The same files and settings give the same hash. The hash does not show that a file is complete, genuine or right.</p>",
        f"<p><strong>Keep this page private.</strong> {PRIVATE_CONTENT}</p>",
        "" if c["independent"] else "<p><strong>No independent reconciliation.</strong> This needs an own log and "
        "a venue file. Checking a venue's lists against each other shows only that they agree with each other.</p>",
        "<h2>Files</h2>",
        *(f"<p>{safe(line)}</p>" for line in c["about"]),
        *(f"<p><strong>File {f['number']} is incomplete.</strong> The venue cut it off at row {f['cut_off_at_row']}. "
          "It proves no absence.</p>" for f in c["files"] if f["cut_off_at_row"]),
        table(["No.", "Type", "Accounts", "Fills", "Orders", "Events", "SHA-256"], [
            [f["number"], f["adapter"], ", ".join(f["accounts"]), f["records"]["fills"], f["records"]["orders"],
             f["records"]["events"], f["sha256"]] for f in c["files"]]),
        "<h2>What each file can prove</h2>",
        table(["File", "Records", "Complete from", "Complete to", "Accounts", "Instruments", "Why"],
              [[f["number"], kind, v["from"], v["to"], ", ".join(v["accounts"]) or "none",
                "all, not filtered" if v["instruments"] == "all" else ", ".join(v["instruments"]) or "none", v["basis"]]
               for f in c["files"] for kind, v in f["coverage"].items()]
              or [["all", "all", None, None, None, None, "No file is stated to be complete, so nothing can be called missing."]]),
        "<h2>Result</h2>",
        table(["Comparison", "Records", *TITLES.values()],
              [[COMPARISONS[s["comparison"]], s["records"], *(s[o] for o in TITLES)] for s in c["summary"]]),
        *(f"<p>{safe(line)}</p>" for line in c["not_compared"]),
        *fees(c),
    ]
    if c["notes"]:
        parts += ["<h2>Data quality</h2>", table(["Rule", "Note", "File and row"], [
            [n["rule"], n["message"], ", ".join(f"{f}:{r}" for f, r in n["records"])] for n in c["notes"][:MAX_SHOWN]])]
        parts.append(shortened(c["notes"], "notes"))
    parts += ["<h2>Metrics</h2>", *metrics(c["metrics"]), "<h2>Findings</h2>"]
    parts += [finding(f, files) for f in c["findings"][:MAX_SHOWN]] or [f"<p>{'Nothing except matches.' if c['summary'] else 'Nothing was compared.'}</p>"]
    parts.append(shortened(c["findings"], "findings"))
    parts += ["<h2>Settings</h2>", f"<pre>{safe(json.dumps(c['settings'], indent=1, sort_keys=True))}</pre>",
              "<h2>Rules</h2>", table(["Rule", "Meaning"], sorted(c["rules"].items()))]
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        f"<title>Trading record check</title><style>{STYLE}</style></head><body>{''.join(parts)}</body></html>\n"
    ).encode()


def fees(c):
    """Whether the fees of linked fills agree. What was not compared is never counted as an agreement."""
    check = c["fee_check"]
    if not (check["equal"] or check["different"] or check["unchecked"]):
        return
    yield "<h2>Fees of linked fills</h2>"
    yield table(["Fee", "Linked fills or orders", "Reason"], [
        ["compared, equal", check["equal"], ""], ["compared, different", check["different"], "See the conflicts."],
        *(["not checked", u["findings"], u["reason"]] for u in check["unchecked"])])
    for u in check["unchecked"]:
        if u["matches"]:
            shown = "; ".join(" with ".join(", ".join(f"{file}:{row}" for file, row in side) for side in c["matches"][n][2:])
                              for n in u["matches"][:MAX_SHOWN])
            yield f"<p>Matches whose fee was not checked, own log with venue, as file:row. {safe(u['reason'])}</p><pre>{safe(shown)}</pre>"
            yield shortened(u["matches"], "of these")


def shortened(rows, what):
    if len(rows) <= MAX_SHOWN:
        return ""
    return f"<p><strong>Only the first {MAX_SHOWN} of {len(rows)} {what} are shown.</strong> The JSON result has all of them.</p>"


def finding(f, files):
    left, right = SIDES[f["comparison"]]
    parts = [
        f'<article class="{f["outcome"]}"><h3>{TITLES[f["outcome"]]}: {safe(f["records"])} {safe(f["identifier"] or "without identifier")}</h3>',
        f"<p>{safe(f['time'])}. {safe(f['message'])} Rule {f['rule']}.</p>",
        f"<p>Fee not checked. {safe(f['fee']['reason'])}</p>" if f["fee"] and f["fee"]["state"] == "unchecked" else "",
        table(["Field", left, right], [[d["field"], d["left"], d["right"]] for d in f["differences"]]) if f["differences"] else "",
    ]
    for title, refs in ((left, f["left"]), (right, f["right"]), (f"Possible partner, {f['candidate_count']} in total", f["candidates"])):
        parts += [f"<p>{safe(title)}, file {files[r['file']]}, row {r['row']}</p>"
                  f"<pre>{safe(json.dumps(r['original'], ensure_ascii=False, default=str))}</pre>" for r in refs[:20]]
        if len(refs) > 20:
            parts.append(f"<p>and {len(refs) - 20} more, listed in the JSON result</p>")
    return "".join(parts) + "</article>"


def named(e, several):
    """An instrument, with the account if there are several and with the system order that caused the fills."""
    return ", ".join([e["instrument"], *([e["account"]] if several else ()), *([e["system_order_type"]] if "system_order_type" in e else ())])


def metrics(m):
    several = len({e["account"] for name in ("venue_fills", "system_fills", "own_fills") for e in m[name]}) > 1
    for title, name in (("Venue fills", "venue_fills"), ("Venue fills from system orders, shown apart", "system_fills"),
                        ("Own log fills", "own_fills")):
        if not m[name]:
            continue
        yield f"<h3>{title}</h3>"
        yield table(["Instrument", "Side", "Fills", "Quantity", "Average price", "Value"], [
            [named(e, several), s, e[s]["fills"], e[s]["quantity"], e[s]["average_price"], e[s]["notional"]]
            for e in m[name] for s in ("buy", "sell") if e[s]])
        yield table(["Instrument", "Fee", "Currency", "Fills without a fee, not included"], [
            [named(e, several), r["amount"], r["currency"] or "not stated in the file", e["fees"]["fills_without_fee"]]
            for e in m[name] for r in e["fees"]["by_currency"]] or [["all", None, None, "all"]])
    orders = m["orders"]
    yield "<h3>Orders</h3>"
    rows = []
    if "available" in orders["fill_rate"]:
        rows.append(["Fill rate", "", None, f"Needs {orders['fill_rate']['needs']}."])
    else:
        rows += [["Fill rate", named(r, several), r["rate"], f"{COMPARISONS[c]}, {r['orders']} orders, {r['executed']} of {r['ordered']}"]
                 for c, group in orders["fill_rate"].items() for r in group]
    if isinstance(orders["slippage"], dict):
        rows.append(["Slippage", "", None, f"Needs {orders['slippage']['needs']}."])
    else:
        rows += [["Slippage", named(r, several), f"{r['basis_points']} basis points",
                  f"{r['orders']} orders, cost {r['cost_in_quote_currency']} in the quote currency. Positive is worse."]
                 for r in orders["slippage"]]
    rows += [["Slippage, left out", named(r, several), None, f"Orders: {r['orders']}. {r['reason']} "
              f"File:row {', '.join(f'{file}:{row}' for file, row in r['records'][:MAX_SHOWN])}"] for r in orders["slippage_left_out"]]
    for name, label in (("sent_time_to_first_fill", "Sending to first fill"), ("decision_time_to_first_fill", "Decision to first fill")):
        t = orders["timing"][name]
        rows.append([label, "", f"{t['milliseconds']['median']} ms median", f"{t['orders']} orders, from {t['milliseconds']['smallest']} "
                     f"to {t['milliseconds']['largest']} ms, between two clocks"] if t["available"] else [label, "", None, f"Needs {t['needs']}."])
    rows.append(["Cost against a market benchmark", "", None, f"Needs {orders['market_benchmark']['needs']}."])
    yield table(["Metric", "Instrument", "Value", "Basis"], rows)
    yield "<p>With an even number of orders, the median is the point halfway between the two middle times.</p>"
