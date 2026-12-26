"""R1: do orders that do not add up follow the account's position?

    python3 docs/evidence/r1_reduce_only.py collect 100   public records into /local-data/, random labels only
    python3 docs/evidence/r1_reduce_only.py check         totals, from the product's own adapters and rules

Uses the public Hyperliquid info endpoint without a key. Addresses are never printed or saved.
"""
import json
import secrets
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from execution_audit import ImportStopped, Input, analyze  # noqa: E402

FOLDER = ROOT / "local-data" / "r1"
ENDPOINT = "https://api.hyperliquid.xyz/info"
COINS = ("BTC", "ETH", "SOL", "HYPE", "XRP", "DOGE", "SUI", "AAVE", "LINK", "FARTCOIN")
PAUSE = 5  # seconds between requests, to stay below the public limit


def ask(kind, **fields):
    request = urllib.request.Request(ENDPOINT, json.dumps({"type": kind, **fields}).encode(), {"Content-Type": "application/json"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(request, timeout=30) as reply:
                return reply.read()
        except (urllib.error.URLError, TimeoutError):
            time.sleep(15 * (attempt + 1))
    raise SystemExit("The venue did not answer.")


def collect(wanted):
    FOLDER.mkdir(parents=True, exist_ok=True)
    users = Counter()
    for coin in COINS:
        for trade in json.loads(ask("recentTrades", coin=coin)):
            users.update(trade["users"])
    done = len(list(FOLDER.glob("*-orders.json")))
    for user in sorted(users, key=lambda _: secrets.randbits(32)):
        if done >= wanted:
            break
        orders = ask("historicalOrders", user=user)
        time.sleep(PAUSE)
        if len(json.loads(orders)) < 20:
            continue
        fills = ask("userFills", user=user)
        time.sleep(PAUSE)
        if len(json.loads(fills)) < 20:
            continue
        label = secrets.token_hex(4)
        (FOLDER / f"{label}-orders.json").write_bytes(orders)
        (FOLDER / f"{label}-fills.json").write_bytes(fills)
        done += 1
    print("accounts saved:", done)


def positions(fills, coin):
    """(time, position after all fills of that millisecond) from the venue's own startPosition, oldest first."""
    moments = {}
    for fill in fills:
        if fill["coin"] == coin:
            start = Decimal(fill["startPosition"])
            moments.setdefault(fill["time"], []).append((start, start + (1 if fill["side"] == "B" else -1) * Decimal(fill["sz"])))
    path = []
    for moment, steps in sorted(moments.items()):
        # Fills of one millisecond form a chain. Its end is the one position from which no other fill starts.
        starts, ends = Counter(a for a, _ in steps), Counter(b for _, b in steps)
        last = list((ends - starts).elements())
        path.append((moment, last[0] if len(last) == 1 else steps[0][1]))
    return path


def explain(row, rows, fills, shift=0):
    """Which position explains the lost quantity? Exact equality only, nothing close.

    With shift=1 the remaining quantity is changed by one unit of its last decimal. Whatever still
    "explains" that wrong number does so by chance, so this shows how much the equality is worth.
    """
    order, end = row["order"], row["statusTimestamp"]
    remaining, original = Decimal(order["sz"]), Decimal(order["origSz"])
    remaining += shift * Decimal(1).scaleb(original.as_tuple().exponent)
    mine = [f for f in fills if f["oid"] == order["oid"]]
    if mine and not remaining:
        first = max(mine, key=lambda f: abs(Decimal(f["startPosition"])))
        if abs(Decimal(first["startPosition"])) == sum(Decimal(f["sz"]) for f in mine):
            return "A. filled the whole position, which was smaller than the order"
    path = positions(fills, order["coin"])
    held = [p for t, p in path if t <= order["timestamp"]][-1:] + [p for t, p in path if order["timestamp"] < t <= end]
    # A sell can reduce only a long position, a buy only a short one.
    held = [max(p if order["side"] == "A" else -p, Decimal(0)) for p in held]
    if not held:
        return "D. position not known from the fills"
    if remaining + sum(Decimal(f["sz"]) for f in mine) in held:
        return "B. cut to the size of the position"
    others = [(Decimal(r["order"]["origSz"]), Decimal(r["order"]["sz"])) for r in rows if r["order"]["oid"] != order["oid"]
              and r["order"]["reduceOnly"] and r["order"]["coin"] == order["coin"] and r["order"]["side"] == order["side"]
              and r["order"]["timestamp"] <= end and r["statusTimestamp"] >= order["timestamp"]
              and "eject" not in r["status"]]
    sizes = {size for pair in others for size in pair} | {sum(size) for size in zip(*others)}
    if any(p - other == remaining for p in held for other in sizes):
        return "C. cut to the position minus one or all other reduce-only orders resting at that time"
    if any(p - original == remaining for p in held):
        return "C2. cut to the position minus one more order of its own size, which is not in the list"
    return "E. not explained"


def check():
    totals, cases, chance, stopped = Counter(), Counter(), Counter(), Counter()
    seen = set()
    for path in sorted(FOLDER.glob("*-orders.json")):
        files = [Input(p.name, p.read_bytes()) for p in (path, path.with_name(path.name.replace("orders", "fills")))]
        rows, fills = (json.loads(f.data) for f in files)
        ids = {row["order"]["oid"] for row in rows}
        if ids & seen:  # order identifiers are unique at the venue, so this is an account sampled twice
            totals["accounts sampled twice, left out"] += 1
            continue
        seen |= ids
        try:
            result = analyze(files)
        except ImportStopped as problem:
            stopped[f"{problem.code}: {problem.message}"] += 1
            continue
        totals["accounts"] += 1
        totals["orders"] += len(result.work.venue_orders)
        totals["fills"] += len(fills)
        orders = {o.ref: o for o in result.work.venue_orders}
        disagreeing = Counter()
        for finding in result.work.findings:
            if finding.rule != "O3":
                continue
            order = orders[finding.left[0]]
            kind = "reduce-only" if order.reduce_only else "ordinary"
            shrank = finding.outcome == "not_covered" and finding.message.startswith("Quantity check not available")
            totals[f"{order.status}, {kind}: {'shrank without a fill' if shrank else finding.outcome}"] += 1
            if shrank:
                disagreeing[order.source_status] += 1
                cases[f"{order.status}, {explain(rows[order.row - 1], rows, fills)}"] += 1
                chance[explain(rows[order.row - 1], rows, fills, 1)] += 1
            elif finding.outcome in ("conflict", "missing"):
                totals[f"to explain: {order.source_status}, {kind}, {finding.outcome}"] += 1
        totals["accounts with a shrunken order"] += bool(disagreeing)
    for title, counts in (("totals", totals), ("shrunken orders against the position", cases), 
                          ("the same test on numbers that are wrong by one unit", chance), ("stopped", stopped)):
        print(f"\n{title}")
        for name, count in sorted(counts.items()):
            print(f"{count:>8}  {name}")


if __name__ == "__main__":
    collect(int(sys.argv[2])) if sys.argv[1] == "collect" else check()
