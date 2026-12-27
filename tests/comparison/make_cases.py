"""Writes the three invented cases and their planted errors. Usage: make_cases.py FOLDER"""
import json
import random
import sys
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

KRAKEN = "txid,ordertxid,pair,time,type,ordertype,price,cost,fee,vol,margin,misc,ledgers"
BACKPACK = "client_id,fee,is_bid,is_maker,order_id,price,quantity,subaccount_id,symbol,system_order_type,timestamp,trade_id,user_id,fee_asset"
LOG = "record,time,instrument,side,quantity,price,order_id,trade_id,status,status_time,remaining_quantity,reduce_only"
DAY = "2026-01-05"
ROUNDS = "All fees are in USD. The log rounds prices and quantities to fewer decimals than the exchange. A difference that is only rounding is fine."


def clock(milliseconds):
    s, ms = divmod(milliseconds, 1000)
    return f"{DAY} {s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}.{ms:03d}"


def rounded(value, places):
    return value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_EVEN)


class Case:
    """Venue fills and log rows as dictionaries. Errors point to these dictionaries until the rows are numbered."""

    def __init__(self, seed, fills, places, log_places):
        self.r, self.venue, self.log, self.errors, self.either, self.places = random.Random(seed), [], [], [], [], places
        self.log_places = log_places  # decimals of price and quantity in the log
        time, number = 1_000_000, 0
        gap = 80_000_000 // fills
        while len(self.venue) < fills:
            number += 1
            side = self.r.choice(("buy", "sell"))
            for _ in range(self.r.choice((1, 1, 2, 3))):
                time += self.r.randrange(gap // 2, gap)
                self.venue.append({"trade": f"SYN-T{len(self.venue) + 1:05d}", "order": f"SYN-O{number:05d}", "time": time, "side": side,
                                   "price": self.amount(100, 4), "quantity": self.amount(1, places), "fee": self.amount(0, 6)})
        del self.venue[fills:]

    def amount(self, whole, places):
        return Decimal(self.r.randrange(10**places * whole + 10**(places - 1), 10**places * (whole + 2))).scaleb(-places)

    def copy_to_log(self, fill, **changes):
        row = {"record": "fill", "time": fill["time"] + self.r.randrange(0, 900), "side": fill["side"], "quantity": self.in_log(fill, "quantity"),
               "price": self.in_log(fill, "price"), "order": fill["order"], "trade": fill["trade"], **changes}
        self.log.append(row)
        return row

    def in_log(self, fill, field):
        return rounded(fill[field], self.log_places[field == "quantity"])

    def error(self, kind, *rows):
        self.errors.append((kind, rows))

    def write(self, folder, lines, end="", facts="", settings=None):
        exchange_header, exchange_line = lines
        self.log.sort(key=lambda row: row["time"])
        rows = {id(row): ("exchange.csv", n) for n, row in enumerate(self.venue, 2)} | {id(row): ("log.csv", n) for n, row in enumerate(self.log, 2)}
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "exchange.csv").write_text("\n".join([exchange_header, *map(exchange_line, self.venue)]) + "\n" + end)
        (folder / "log.csv").write_text("\n".join([LOG, *map(log_line, self.log)]) + "\n")
        once = list({f["trade"]: f for f in self.venue}.values())
        fees = {}
        for f in once:
            fees[f.get("asset", "USD")] = fees.get(f.get("asset", "USD"), Decimal(0)) + f["fee"]
        return {"errors": [{"kind": kind, "rows": [rows[id(row)] for row in found]} for kind, found in self.errors],
                "either": [rows[id(row)] for row in self.either],
                "bought": str(sum(f["quantity"] for f in once if f["side"] == "buy")), "sold": str(sum(f["quantity"] for f in once if f["side"] == "sell")),
                "fees": {k: str(v) for k, v in fees.items()}, "facts": facts, "settings": settings}


def log_line(row):
    def stamp(value):
        return clock(value).replace(" ", "T") + "Z" if value is not None else ""
    return ",".join(str(v) for v in (row["record"], stamp(row["time"]), "SYN_USD", row["side"], row["quantity"], row["price"], row["order"] or "",
                                     row["trade"] or "", row.get("status", ""), stamp(row.get("ended")), row.get("left", ""), row.get("reduce", "")))


def kraken_line(f):
    return f"{f['trade']},{f['order']},SYN_USD,{clock(f['time'])},{f['side']},limit,{f['price']},{f['price'] * f['quantity']},{f['fee']},{f['quantity']},0,,"


def backpack_line(f):
    order = f["shown"]
    return ",".join((order and order.replace("SYN-O", "SYN-C"), str(f["fee"]), "true" if f["side"] == "buy" else "false", "false", order, str(f["price"]),
                     str(f["quantity"]), "SYN-SUB-1", "SYN_USD", f.get("system", ""), clock(f["time"]).replace(" ", "T") + "+00:00", f["trade"],
                     "SYN-USER-1", f.get("asset", "USDC")))


def plant(case, fills, counts):
    """The ordinary errors: another price, quantity or side, a fill in one file only. The rest is copied."""
    wrong = case.r.sample(fills, sum(counts.values()))
    kinds = [kind for kind, n in counts.items() for _ in range(n)]
    chosen = {id(f): kind for f, kind in zip(wrong, kinds)}
    for f in fills:
        kind = chosen.get(id(f))
        if kind == "price":
            case.error("conflict", case.copy_to_log(f, price=case.in_log(f, "price") + Decimal("0.01")), f)
        elif kind == "quantity":
            case.error("conflict", case.copy_to_log(f, quantity=case.in_log(f, "quantity") + Decimal("0.0001")), f)
        elif kind == "side":
            case.error("conflict", case.copy_to_log(f, side="sell" if f["side"] == "buy" else "buy"), f)
        elif kind == "gone":
            case.error("missing_in_log", f)
        elif kind == "extra":
            case.copy_to_log(f)
            case.error("missing_at_exchange", case.copy_to_log(f, trade=f["trade"].replace("T", "X"), time=f["time"] + 1500))
        else:
            case.copy_to_log(f)


def case_a(folder):
    c = Case(11, 60, 8, (3, 6))
    start = c.venue[9]["time"] + 20_000  # the bot's log begins after the first ten fills
    plant(c, c.venue[10:], {"price": 1, "quantity": 1, "side": 1, "gone": 2, "extra": 1})
    for n in (20, 45):
        again = dict(c.venue[n])
        c.error("duplicate", c.venue[n], again)
        c.venue.insert(n + 1, again)
    begin = clock(start - start % 1000).replace(" ", "T") + "Z"
    return c.write(folder, (KRAKEN, kraken_line), facts=f"The export holds all my trades of {DAY}. The bot's log is complete from {begin} to the end of that day; "
                   "before that the bot did not write a log. " + ROUNDS,
                   settings={"exchange.csv": [f"{DAY}T00:00:00Z", "2026-01-06T00:00:00Z"], "log.csv": [begin, "2026-01-06T00:00:00Z"]})


def case_b(folder):
    c = Case(12, 120, 24, (4, 24))
    for f in c.venue:
        f["shown"], f["asset"] = f["order"], "USDC"
    for f in c.r.sample(c.venue[5:100], 6):
        f["asset"] = "SYN"
    orders = {}
    for f in c.venue:
        orders.setdefault(f["order"], []).append(f)
    several = [fills for fills in orders.values() if len(fills) > 1]
    summed = c.r.sample(several[2:-2], 8)  # the bot logs one row for all fills of these orders
    taken = {id(f) for fills in summed for f in fills}
    single = [f for f in c.venue if id(f) not in taken]
    for f in c.r.sample(single[3:-3], 5):  # the exchange gives no order for these
        f["shown"] = ""
    liquidated = c.r.choice(single[20:60])
    liquidated.update(shown="", system="LiquidatePositionOnBook")
    c.either.append(liquidated)  # the bot did not place it: whether its log should hold it is a matter of opinion
    for n, fills in enumerate(summed):
        quantity = sum(f["quantity"] for f in fills)
        value = sum(f["quantity"] * f["price"] for f in fills)
        row = c.copy_to_log(fills[0], trade="", quantity=quantity, price=(value / quantity).quantize(Decimal(1).scaleb(-12)))
        if n < 2:  # differs only in the last of 24 decimals
            row["quantity"] -= Decimal(1).scaleb(-24)
            c.error("conflict", row, *fills)
    plant(c, [f for f in single if f is not liquidated], {"price": 2, "quantity": 1, "gone": 1})
    # In the log only. The exchange left rows out, so the files cannot show whether these are errors.
    late = c.venue[-1]
    for n in range(1, 7):
        c.copy_to_log(late, time=late["time"] + n * 60_000, trade=f"SYN-T9{n:04d}", order=f"SYN-O9{n:04d}")
    lost = c.copy_to_log(c.venue[50], trade="SYN-T80000", order="SYN-O80000")
    lost["time"] += 100
    return c.write(folder, (BACKPACK, backpack_line), end="WARNING: row limit reached, some rows are not in this file\n",
                   facts=f"The bot's log is complete for {DAY} and does not round. The exchange left out some rows, as the last line of its file says. "
                   "For some orders the bot wrote one row with the total quantity and the average price of all fills, without a trade_id.",
                   settings={"log.csv": [f"{DAY}T00:00:00Z", "2026-01-06T00:00:00Z"]})


def case_c(folder):
    c = Case(13, 4000, 8, (3, 6))
    plant(c, c.venue, {"price": 4, "quantity": 4, "side": 2, "gone": 5, "extra": 3})
    touched = {id(row) for _, rows in c.errors for row in rows}
    broken = {f["order"] for f in c.venue if id(f) in touched} | {row["order"] for _, rows in c.errors for row in rows}
    orders = {}
    for f in c.venue:
        orders.setdefault(f["order"], []).append(f)
    names = [name for name in orders if name not in broken]
    unfilled, reduced = set(c.r.sample(names, 6)), set(c.r.sample(names, 5))
    for name, fills in orders.items():
        if name in broken:
            continue
        done = sum(f["quantity"] for f in fills)
        left = Decimal("0.5") if c.r.random() < 0.3 else Decimal(0)
        row = {"record": "order", "time": fills[0]["time"] - 400, "side": fills[0]["side"], "quantity": done + left, "price": "", "order": name, "trade": "",
               "status": "cancelled" if left else "filled", "ended": fills[-1]["time"] + 400, "left": left, "reduce": "no"}
        if name in unfilled:  # the log says that more was executed than the exchange lists
            row["quantity"] += Decimal("0.25")
            c.error("conflict", row, *fills)
        elif name in reduced:  # may shrink without a fill, so this shows nothing
            row.update(quantity=row["quantity"] + Decimal("0.25"), reduce="yes")
        c.log.append(row)
    for n in (700, 1900, 3300):
        again = dict(c.venue[n])
        c.error("duplicate", c.venue[n], again)
        c.venue.insert(n + 1, again)
    return c.write(folder, (KRAKEN, kraken_line), facts=f"Both files are complete for {DAY}. In the log, an order's executed quantity is quantity minus remaining_quantity. "
                   "A reduce-only order can lose quantity without a fill, so for these the sum shows nothing. " + ROUNDS,
                   settings={"exchange.csv": [f"{DAY}T00:00:00Z", "2026-01-06T00:00:00Z"], "log.csv": [f"{DAY}T00:00:00Z", "2026-01-06T00:00:00Z"]})


def main(target):
    for name, make in (("A", case_a), ("B", case_b), ("C", case_c)):
        truth = make(Path(target, name))
        Path(target, f"truth-{name}.json").write_text(json.dumps(truth, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
