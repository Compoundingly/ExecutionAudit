"""Write the input files: invented records for the independent recomputation. Imports nothing of the product.

    python3 tests/recompute/make_inputs.py
"""
import json
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

FILES = {"synthetic-inputs.json": range(80), "synthetic-inputs-2.json": range(80, 160),
         "synthetic-inputs-4.json": range(160, 240)}  # one file per run; 3 is made by make_backpack_inputs.py
START = datetime(2026, 1, 5, 9, tzinfo=timezone.utc)
DAY = ["2026-01-05T00:00:00Z", "2026-01-06T00:00:00Z"]
OWN = ("record,time,instrument,side,quantity,price,order_id,client_order_id,trade_id,status,status_time,"
       "remaining_quantity,reduce_only,decision_price,sent_time,fee,fee_currency,liquidity").split(",")
KRAKEN = "txid,ordertxid,pair,time,type,ordertype,price,cost,fee,vol,margin,misc,ledgers".split(",")


def moment(ms):
    return START + timedelta(milliseconds=ms)


def iso(ms):
    return moment(ms).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"


def csv(names, rows):
    return "\n".join([",".join(names), *(",".join(str(row.get(n, "") or "") for n in names) for row in rows)]) + "\n"


def cut(text, places):
    """The same number as a log with fewer decimals would keep it."""
    return str(Decimal(text).quantize(Decimal(1).scaleb(-places)))


def case(seed):
    r = random.Random(f"recompute-{seed}")
    kraken = seed % 2 == 0
    coarse = r.random() < 0.3  # this log keeps fewer decimals than the venue
    coins = ["SYNUSD", "SYNEUR"] if kraken else ["SYN", "SYNB"]
    fills, orders, log = [], [], []
    trade = 0
    for n in range(r.randrange(3, 14)):
        start = n * 60_000 + r.randrange(40_000)
        coin, side = r.choice(coins), r.choice(("buy", "sell"))
        oid, cloid = 5000 + n, f"0x{seed:04x}{n:028x}"
        parts = [Decimal(r.randrange(1, 90_000)).scaleb(-r.choice((0, 1, 3, 4))) for _ in range(r.choice((0, 1, 1, 2, 3)))]
        base = Decimal(r.randrange(100, 9_000_000)).scaleb(-r.choice((1, 2, 4)))
        executed = sum(parts, Decimal(0))
        rest = Decimal(0) if parts and r.random() < 0.7 else Decimal(r.randrange(1, 5000)).scaleb(-2)
        status = "filled" if not rest else r.choice(("canceled", "canceled", "open"))
        quantity, end = executed + rest, start + 9_000
        shrunk = r.random() < 0.12  # a reduce-only order can lose quantity without a fill
        reduce_only = shrunk or r.random() < 0.15
        if shrunk:
            quantity += 1
        mine = []
        for k, size in enumerate(parts):
            trade += 1
            at = start + 200 + k * 2_000 + r.randrange(500)
            price = base + Decimal(r.randrange(-50, 50)).scaleb(-2)
            price = price if price > 0 else base
            row = {"tid": 900_000 + trade, "oid": oid, "cloid": cloid, "coin": coin, "side": side, "px": str(price),
                   "sz": str(size), "time": at, "fee": str(Decimal(r.randrange(-300, 9000)).scaleb(-5)),
                   "feeToken": "USDC" if r.random() < 0.95 else "SYNC", "taker": r.random() < 0.5}
            if r.random() > 0.06:
                fills.append(row)
                if r.random() < 0.05:
                    fills.append(row)
            mine.append(own_fill(r, row, kraken, coarse))
        if not kraken and r.random() > 0.08:
            orders.append({"order": {
                "coin": coin, "side": "B" if side == "buy" else "A", "limitPx": str(base), "sz": str(rest), "oid": oid,
                "timestamp": ms(start), "origSz": str(quantity), "reduceOnly": reduce_only, "orderType": "Limit",
                "tif": "Gtc", "cloid": cloid}, "status": status, "statusTimestamp": ms(end)})
        log += own_order(r, dict(coin=coin, side=side, quantity=quantity, base=base, oid=oid, cloid=cloid, start=start,
                                 end=end, rest=rest, status=status, reduce_only=reduce_only, kraken=kraken, coarse=coarse))
        log += grouped(r, mine)
    if seed >= 80:  # contradicting rows that name only the client identifier
        for a, b in zip(log, log[1:]):
            if a.get("trade_id") and a["trade_id"] == b.get("trade_id") and a.get("client_order_id") and r.random() < 0.5:
                a["order_id"] = b["order_id"] = ""
    if seed >= 160:
        change_for_0_1_0rc3(seed, fills, log)
    return as_files(r, seed, kraken, fills, orders, log)


def change_for_0_1_0rc3(seed, fills, log):
    """Disputed sides, fees that cannot be compared, and fees of whole orders."""
    r = random.Random(f"rc3-{seed}")
    for row in log:
        if row["record"] == "order":
            if r.random() < 0.15:
                row["side"] = "sell" if row["side"] == "buy" else "buy"
            if not row["decision_price"] and r.random() < 0.6:
                row["decision_price"] = str(r.randrange(1, 900))
            continue
        charged = [f for f in {f["tid"]: f for f in fills}.values() if row["order_id"].lstrip("SYN-O") == str(f["oid"])]
        if not row["trade_id"] and charged and r.random() < 0.7:
            row["fee"], row["fee_currency"] = str(sum(Decimal(f["fee"]) for f in charged)), charged[0]["feeToken"]
        if row.get("fee"):
            row["fee"] = r.choice([row["fee"]] * 8 + ["0", "", "-" + row["fee"].lstrip("-")])
            row["fee_currency"] = "" if not row["fee"] or r.random() < 0.1 else row["fee_currency"]


def scoped(seed, files, coins):
    """What the user states: nothing, a period alone, or a period with a scope that may be too narrow."""
    r, found = random.Random(f"scope-{seed}"), {}
    for name, text in files.items():
        if r.random() < 0.15:
            continue
        kinds = ["order"] if name == "orders.json" else ["fill"] if name != "own.csv" \
            else [k for k in ("fill", "order") if f"\n{k}," in text]
        begin, end = r.choice(([DAY[0], DAY[1]], [DAY[0], DAY[1]], [iso(150_000), DAY[1]], [DAY[0], iso(400_000)]))
        scope = {"records": kinds if r.random() < 0.8 else [r.choice(kinds)],
                 "instruments": r.choice(("all", "all", sorted(coins), [r.choice(sorted(coins))]))}
        found[name] = {"from": begin, "to": end, "scope": scope if r.random() < 0.85 else None}
    return found


def ms(offset):
    return int(START.timestamp()) * 1000 + offset


def own_fill(r, row, kraken, coarse):
    mine = {"record": "fill", "time": iso(row["time"] + r.randrange(-300, 300)), "instrument": row["coin"],
            "side": row["side"], "quantity": cut(row["sz"], 2) if coarse and Decimal(row["sz"]) > 1 else row["sz"],
            "price": cut(row["px"], 1) if coarse and Decimal(row["px"]) > 1 else row["px"],
            "order_id": name(row["oid"], kraken, "O"), "trade_id": name(row["tid"], kraken, "T")}
    if r.random() < 0.6:
        mine.update(fee=row["fee"], fee_currency=row["feeToken"], liquidity="taker" if row["taker"] else "maker")
    if r.random() < 0.3 and not kraken:
        mine["client_order_id"] = row["cloid"]
    change = r.choice([None] * 12 + ["price", "quantity", "side", "time", "fee", "currency", "lost", "copy", "claimed twice",
                                     "no trade", "no trade", "no trade", "only client", "nameless"])
    if change in ("price", "quantity"):
        mine[change] = str(Decimal(mine[change]) + Decimal(r.choice(("1", "0.1", "0.001"))))
    elif change == "side":
        mine["side"] = "sell" if mine["side"] == "buy" else "buy"
    elif change == "time":
        mine["time"] = iso(row["time"] + r.choice((5_000, 5_001, -5_000, -5_001, 3_600_000)))
    elif change == "fee" and mine.get("fee"):
        mine["fee"] = str(Decimal(mine["fee"]) + Decimal("0.00001"))
    elif change == "currency" and mine.get("fee"):
        mine["fee_currency"] = "SYNX"
    elif change == "lost":
        return []
    elif change == "copy":
        return [mine, mine]
    elif change == "claimed twice":
        return [mine, {**mine, "price": str(Decimal(mine["price"]) + 1)}]
    elif change:
        mine["trade_id"] = ""
        if change != "no trade":
            mine["order_id"] = ""
            mine["client_order_id"] = "" if change == "nameless" or kraken else row["cloid"]
    return [mine]


def grouped(r, mine):
    """Sometimes the log has one row for a whole order, with the average price."""
    flat = [m for rows in mine for m in rows]
    if len(flat) < 2 or r.random() > 0.25 or len({(m["side"], m["instrument"], m["order_id"]) for m in flat}) > 1:
        return flat
    quantity = sum(Decimal(m["quantity"]) for m in flat)
    value = sum(Decimal(m["quantity"]) * Decimal(m["price"]) for m in flat)
    return [{**flat[0], "trade_id": "", "quantity": str(quantity), "fee": "", "fee_currency": "",
             "price": str(max((value / quantity).quantize(Decimal("0.0001")), Decimal("0.0001")))}]


def name(number, kraken, letter):
    return f"SYN-{letter}{number}" if kraken else str(number)


def own_order(r, o):
    if r.random() < 0.15:
        return []
    row = {"record": "order", "time": iso(o["start"] + r.randrange(-200, 200)), "instrument": o["coin"], "side": o["side"],
           "quantity": str(o["quantity"]), "price": str(o["base"]) if r.random() < 0.8 else "",
           "order_id": name(o["oid"], o["kraken"], "O"),
           "client_order_id": o["cloid"] if r.random() < 0.7 else "",
           "status": {"canceled": "cancelled"}.get(o["status"], o["status"]),
           "status_time": iso(o["end"]) if r.random() < 0.9 else "",
           "remaining_quantity": str(o["rest"]) if r.random() < 0.85 else "",
           "reduce_only": r.choice(("yes" if o["reduce_only"] else "no", "")),
           "decision_price": str(o["base"] + Decimal(r.randrange(1, 40)).scaleb(-2)) if r.random() < 0.6 else "",
           "sent_time": iso(o["start"] + r.randrange(150)) if r.random() < 0.6 else ""}
    change = r.choice([None] * 10 + ["quantity", "status", "limit", "only client", "remaining", "reduce only"])
    if change == "quantity":
        row["quantity"] = str(o["quantity"] + 1)
    elif change == "status" and o["status"] != "open":
        row["status"] = "cancelled" if row["status"] == "filled" else "filled"
    elif change == "limit" and row["price"]:
        row["price"] = str(o["base"] + Decimal("0.5"))
    elif change == "reduce only":
        row["reduce_only"] = "no" if o["reduce_only"] else "yes"
    elif change == "only client" and row["client_order_id"]:
        row["order_id"] = ""
    elif change == "remaining" and row["remaining_quantity"] and o["quantity"] >= o["rest"] + 1:
        row["remaining_quantity"] = str(o["rest"] + 1)
    return [row]


def as_files(r, seed, kraken, fills, orders, log):
    r.shuffle(fills)
    known = {f["coin"] for f in fills} | {o["order"]["coin"] for o in orders}
    log = [row for row in log if row["instrument"] in known or not known]
    log.sort(key=lambda row: row["time"])
    files = {}
    if fills and kraken:
        files["kraken.csv"] = csv(KRAKEN, [{
            "txid": name(f["tid"], True, "T"), "ordertxid": name(f["oid"], True, "O"), "pair": f["coin"],
            "time": moment(f["time"]).strftime("%Y-%m-%d %H:%M:%S.") + f"{f['time'] % 1000:03d}0", "type": f["side"],
            "ordertype": "limit", "price": f["px"], "cost": "0", "fee": f["fee"].lstrip("-"), "vol": f["sz"], "margin": "0",
        } for f in fills])
    elif fills:
        files["fills.json"] = json.dumps([{
            "coin": f["coin"], "px": f["px"], "sz": f["sz"], "side": "B" if f["side"] == "buy" else "A", "time": ms(f["time"]),
            "startPosition": "0", "dir": "SYNTHETIC", "closedPnl": "0", "hash": "SYNTHETIC", "oid": f["oid"], "crossed": f["taker"],
            "fee": f["fee"], "tid": f["tid"], "cloid": f["cloid"], "feeToken": f["feeToken"]} for f in fills])
    if orders:
        files["orders.json"] = json.dumps(orders)
    if log:
        files["own.csv"] = csv(OWN, log)
    complete = {name: DAY for name in files if r.random() < 0.6}
    if seed >= 160:
        complete = scoped(seed, files, known)
    return {"name": f"synthetic-{seed:03d}", "files": files, "complete": complete}


if __name__ == "__main__":
    note = "Every record in this file is invented. No real trade, order or account."
    for file, seeds in FILES.items():
        rules = {"follows": "RULES.md for 0.1.0rc3"} if min(seeds) >= 160 else {}
        text = json.dumps({"note": note, **rules, "cases": [case(n) for n in seeds]}, indent=1) + "\n"
        Path(__file__).with_name(file).write_text(text)
