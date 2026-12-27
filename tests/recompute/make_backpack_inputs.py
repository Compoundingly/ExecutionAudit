"""Write invented Backpack records for the recomputation of the rules in RULES-BACKPACK.md. Imports nothing of the product.

    python3 tests/recompute/make_backpack_inputs.py
"""
import json
import random
from decimal import Decimal
from pathlib import Path

from make_inputs import DAY, OWN, csv, cut, iso

CASES = 120
RULES = ["F1", "F2", "F3", "F4", "O3"]


def case(seed):
    r = random.Random(f"backpack-{seed}")
    coarse = r.random() < 0.5  # this log keeps fewer decimals than the venue
    fills, orders, log = [], [], []
    trade, start = 0, 0
    for n in range(r.randrange(2, 10)):
        start += r.choice((1_000, 3_000, 20_000, 60_000))  # some orders are close enough to be confused
        order = make_order(r, seed, n, start)
        for k in range(r.choice((0, 1, 2, 3, 3))):
            trade += 1
            fill = make_fill(r, order, start + 200 + k * r.choice((300, 2_000)), 700_000 + seed * 100 + trade)
            order["parts"].append(fill)
            if r.random() > 0.07:
                fills.append(fill)
                if fill["tradeId"] in (None, 0) and r.random() < 0.08:
                    fills.append(dict(fill))  # looks the same and still counts
        row = as_venue_order(r, order)
        if row and r.random() > 0.08:
            orders.append(row)
        log += own_order(r, order, coarse)
        log += own_fills(r, order, coarse)
    r.shuffle(fills)
    known = {row["symbol"] for row in (*fills, *orders)}
    log = sorted((row for row in log if row["instrument"] in known), key=lambda row: row["time"])
    files = {}
    if fills:
        files["backpack-fills.json"] = json.dumps([{k: v for k, v in f.items() if k != "at"} for f in fills])
    if orders:
        files["backpack-orders.json"] = json.dumps(orders)
    if log:
        files["own.csv"] = csv(OWN, log)
    return {"name": f"synthetic-backpack-{seed:03d}", "files": files, "complete": {name: DAY for name in files if r.random() < 0.7}}


def make_order(r, seed, n, start):
    return {"id": str(6_000 + n), "client": seed * 100 + n if r.random() < 0.8 else None, "symbol": r.choice(("SYN_USDC", "SYN_USDC", "SYNB_USDC")),
            "side": r.choice(("buy", "sell")), "start": start, "base": Decimal(r.randrange(5_000, 9_000_000)).scaleb(-r.choice((2, 4))),
            "named": r.choice(("all", "none", "none", "some")), "parts": []}


def make_fill(r, order, at, number):
    named = order["named"] == "all" or order["named"] == "some" and r.random() < 0.5
    return {"tradeId": number if named else r.choice((None, None, 0)), "orderId": order["id"], "clientId": order["client"],
            "symbol": order["symbol"], "side": "Bid" if order["side"] == "buy" else "Ask",
            "price": str(order["base"] + Decimal(r.randrange(-40, 40)).scaleb(-3)),
            "quantity": str(Decimal(r.randrange(1, 9_000_000)).scaleb(-r.choice((3, 5, 6)))),
            "timestamp": iso(at)[:-1], "fee": str(Decimal(r.randrange(-200, 9_000)).scaleb(-6)), "feeSymbol": "USDC",
            "isMaker": r.random() < 0.5, "at": at}


def executed(order):
    return sum((Decimal(f["quantity"]) for f in order["parts"]), Decimal(0))


def as_venue_order(r, order):
    done = executed(order)
    order["rest"] = Decimal(0) if done and r.random() < 0.6 else Decimal(r.randrange(1, 5_000)).scaleb(-2)
    order["status"] = "Filled" if not order["rest"] else r.choice(("Cancelled", "Expired", "PartiallyFilled"))
    order["quantity"] = done + order["rest"]
    stated = done
    if done and r.random() < 0.1:
        stated = max(Decimal(0), done + r.choice((Decimal("-0.001"), Decimal("0.0001"), Decimal(-1))))
    by_value = r.random() < 0.15  # placed for an amount of the quote currency
    return {"id": order["id"], "clientId": order["client"], "symbol": order["symbol"], "side": "Bid" if order["side"] == "buy" else "Ask",
            "orderType": "Limit", "price": str(order["base"]), "status": order["status"], "createdAt": iso(order["start"])[:-1],
            "quantity": None if by_value else str(max(order["quantity"], stated)), "quoteQuantity": "1000" if by_value else None,
            "executedQuantity": None if r.random() < 0.08 else str(stated)}


def rounded(text, places, coarse):
    return cut(text, places) if coarse and Decimal(text) > 1 else str(text)


def own_order(r, order, coarse):
    if r.random() < 0.3:
        return []
    row = {"record": "order", "time": iso(order["start"] + r.randrange(200)), "instrument": order["symbol"], "side": order["side"],
           "quantity": rounded(order["quantity"], 2, coarse), "order_id": order["id"], "client_order_id": order["client"] if r.random() < 0.6 else "",
           "status": {"Filled": "filled", "PartiallyFilled": "open"}.get(order["status"], "cancelled"),
           "status_time": iso(order["start"] + 9_000) if r.random() < 0.7 else "",
           "remaining_quantity": rounded(order["rest"], 2, coarse) if r.random() < 0.85 else ""}
    if row["client_order_id"] and r.random() < 0.2:
        row["order_id"] = ""
    elif r.random() < 0.08:
        row["order_id"] = str(9_000 + int(order["id"]))  # leads to no order of the venue
        row["client_order_id"] = ""
    return [row]


def own_fills(r, order, coarse):
    rows = []
    for number, fill in enumerate(order["parts"]):
        row = {"record": "fill", "time": iso(fill["at"] + r.randrange(-300, 300)), "instrument": order["symbol"], "side": order["side"],
               "quantity": rounded(fill["quantity"], 2, coarse), "price": rounded(fill["price"], 2, coarse), "order_id": order["id"],
               "client_order_id": order["client"] if r.random() < 0.3 else "", "trade_id": fill["tradeId"] or ""}
        if not row["trade_id"] and r.random() < 0.5:
            row["trade_id"] = f"SYN-{order['id']}-{number}"  # the log knows an identifier that the venue's file lacks
        if r.random() < 0.4 and not coarse:
            row.update(fee=fill["fee"], fee_currency="USDC", liquidity="maker" if fill["isMaker"] else "taker")
        change = r.choice([None] * 12 + ["lost", "quantity", "slightly", "price", "side", "time", "no trade", "only client", "nameless", "nameless", "copy"])
        if change == "lost":
            continue
        if change in ("quantity", "price"):
            row[change] = str(Decimal(row[change]) + r.choice((1, Decimal("0.05"))))
        elif change == "slightly":  # about as large as rounding
            row["quantity"] = str(Decimal(row["quantity"]) + r.choice((1, 2, 3)) * Decimal("0.01"))
        elif change == "side":
            row["side"] = "sell" if row["side"] == "buy" else "buy"
        elif change == "time":
            row["time"] = iso(fill["at"] + r.choice((5_000, 5_001, -5_000, 5_001, 3_600_000)))
        elif change == "no trade":
            row["trade_id"] = ""
        elif change in ("only client", "nameless"):
            row["order_id"] = ""
            row["client_order_id"] = order["client"] if change == "only client" else ""
            if r.random() < 0.5:
                row["trade_id"] = ""
        rows += [row, dict(row)] if change == "copy" and row["trade_id"] else [row]
    if len(rows) > 1 and r.random() < 0.2 and len({(w["side"], w["order_id"]) for w in rows}) == 1:
        quantity = sum(Decimal(w["quantity"]) for w in rows)
        value = sum(Decimal(w["quantity"]) * Decimal(w["price"]) for w in rows)
        if quantity:
            return [{**rows[0], "trade_id": "", "quantity": str(quantity), "fee": "", "fee_currency": "",
                     "price": str((value / quantity).quantize(Decimal("0.0001")))}]
    return [w for w in rows if Decimal(w["quantity"]) > 0]


if __name__ == "__main__":
    note = "Every record in this file is invented. No real trade, order or account."
    text = json.dumps({"note": note, "rules": RULES, "cases": [case(n) for n in range(CASES)]}, indent=1) + "\n"
    Path(__file__).with_name("synthetic-inputs-3.json").write_text(text)
