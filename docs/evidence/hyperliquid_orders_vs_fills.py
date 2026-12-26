"""Exploratory check: do a venue's own order list and fill list agree?

Uses only the public Hyperliquid info endpoint and the Python standard library.
Both lists come from one venue, so agreement here is not an independent reconciliation.
Prints totals only. Addresses are never printed or saved.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from decimal import Decimal

ENDPOINT = "https://api.hyperliquid.xyz/info"
ROW_LIMIT = 2000
COINS = ("BTC", "ETH", "SOL", "HYPE", "XRP", "DOGE")


def ask(kind, **fields):
    """One read-only request; waits and retries when the venue limits requests."""
    body = json.dumps({"type": kind, **fields}).encode()
    for attempt in range(3):
        request = urllib.request.Request(ENDPOINT, data=body)
        request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=20) as reply:
                return json.load(reply)
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(15 * (attempt + 1))


def covered_from(rows, times):
    """A list at its row limit proves nothing before its oldest entry."""
    return min(times) if len(rows) >= ROW_LIMIT else 0


def compare(orders, fills, totals):
    executed = defaultdict(Decimal)
    for fill in fills:
        executed[fill["oid"]] += Decimal(fill["sz"])
    history = defaultdict(list)
    for row in orders:
        history[row["order"]["oid"]].append(row)

    start = max(
        covered_from(orders, [r["order"]["timestamp"] for r in orders]),
        covered_from(fills, [f["time"] for f in fills]),
    )
    totals["fills"] += len(fills)
    totals["orders"] += len(history)
    totals["orders with fills but no order row (any period)"] += sum(o not in history for o in executed)

    for oid, rows in history.items():
        last = max(rows, key=lambda r: r["statusTimestamp"])
        order, status = last["order"], last["status"]
        if order["timestamp"] <= start:
            continue
        group = "filled" if status == "filled" else "cancelled" if "ancel" in status else None
        if group is None:
            continue
        original, remaining = Decimal(order["origSz"]), Decimal(order["sz"])
        agrees = original - remaining == executed[oid]
        kind = "reduce-only" if order["reduceOnly"] else "ordinary"
        totals[f"{group}, {kind}: {'agrees' if agrees else 'DISAGREES'}"] += 1
        if group == "filled" and remaining:
            totals["filled with an unfilled remainder"] += 1


def main(wanted):
    seen = Counter()
    for coin in COINS:
        for trade in ask("recentTrades", coin=coin):
            seen.update(trade["users"])
    totals = Counter()
    for account, _ in seen.most_common():
        if totals["accounts"] == wanted:
            break
        orders = ask("historicalOrders", user=account)
        fills = ask("userFills", user=account)
        if len(orders) < 20 or len(fills) < 20:
            continue
        totals["accounts"] += 1
        compare(orders, fills, totals)
    for name, count in totals.items():
        print(f"{count:>8}  {name}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 12)
