"""Builders for small synthetic files. Every identifier starts with SYN and every number is invented."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from execution_audit import Input, analyze  # noqa: E402

KRAKEN = "txid,ordertxid,pair,time,type,ordertype,price,cost,fee,vol,margin,misc,ledgers"
OWN = "record,time,instrument,side,quantity,price,order_id,client_order_id,trade_id,status,status_time," \
      "remaining_quantity,reduce_only,decision_price,sent_time,fee,fee_currency"
DAY = ("2026-01-05T00:00:00Z", "2026-01-06T00:00:00Z")
BASE = 1767603600000  # 2026-01-05T09:00:00Z in milliseconds


def covers(name):
    """Marks a test as evidence for a guarantee in docs/SPEC.md. test_guarantees.py checks the marks."""
    def mark(test):
        test.guarantees = (*getattr(test, "guarantees", ()), name)
        return test
    return mark


def kraken(*rows):
    """Rows of (trade, order, 'HH:MM:SS', side, price, quantity, fee)."""
    lines = [KRAKEN]
    for trade, order, time, side, price, quantity, fee in rows:
        lines.append(f"SYN-{trade},SYN-{order},SYNUSD,2026-01-05 {time},{side},limit,{price},0,{fee},{quantity},0,,")
    return Input("synthetic-kraken.csv", "\n".join(lines).encode())


def own(*rows):
    """Rows as dictionaries; 'at' is HH:MM:SS on 2026-01-05."""
    names = OWN.split(",")
    lines = [OWN]
    for row in rows:
        row = {"record": "fill", "instrument": "SYNUSD", "side": "buy", **row}
        row["time"] = f"2026-01-05T{row.pop('at')}Z"
        if "ended" in row:
            row["status_time"] = f"2026-01-05T{row.pop('ended')}Z"
        for key in ("order_id", "trade_id", "client_order_id"):
            if row.get(key):
                row[key] = f"SYN-{row[key]}"
        assert set(row) <= set(names), row
        lines.append(",".join(str(row.get(n, "")) for n in names))
    return Input("synthetic-own-log.csv", "\n".join(lines).encode())


def hl_fill(tid, oid, second, sz, px="10", side="B", fee="0.1", token="USDC", **more):
    return {"coin": "SYN", "px": px, "sz": sz, "side": side, "time": BASE + second * 1000, "oid": oid, "tid": tid,
            "fee": fee, "feeToken": token, "crossed": True, "startPosition": "0", "dir": "Open Long",
            "closedPnl": "0", "hash": "SYN", **more}


def hl_order(oid, second, original, remaining, status, end, reduce_only=False, **more):
    order = {"coin": "SYN", "side": "B", "limitPx": "10", "sz": remaining, "oid": oid, "timestamp": BASE + second * 1000,
             "origSz": original, "reduceOnly": reduce_only, "orderType": "Limit", "tif": "Gtc", "cloid": None, **more}
    return {"order": order, "status": status, "statusTimestamp": BASE + end * 1000}


def as_file(rows, name="synthetic-hyperliquid.json"):
    return Input(name, json.dumps(rows).encode())


def bp_fill(trade, order, second, quantity, price="10", side="Bid", **more):
    return {"clientId": None, "fee": "0.01", "feeSymbol": "USDC", "isMaker": False, "orderId": str(order), "price": price,
            "quantity": quantity, "side": side, "symbol": "SYN_USDC", "systemOrderType": None,
            "timestamp": bp_time(second), "tradeId": trade, **more}


def bp_order(order, second, quantity, executed, status, **more):
    return {"clientId": None, "createdAt": bp_time(second), "executedQuantity": executed, "executedQuoteQuantity": "0",
            "expiryReason": None, "id": str(order), "orderType": "Limit", "postOnly": False, "price": "10", "quantity": quantity,
            "quoteQuantity": None, "selfTradePrevention": "RejectTaker", "side": "Bid", "status": status, "strategyId": None,
            "symbol": "SYN_USDC", "systemOrderType": None, "timeInForce": "GTC", "triggerPrice": None, "triggerQuantity": None, **more}


EXPORT = "client_id,fee,is_bid,is_maker,order_id,price,quantity,subaccount_id,symbol,system_order_type,timestamp,trade_id,user_id,fee_asset"
PRIVATE = {"user_id": "SYN-USER-83519", "subaccount_id": "SYN-SUB-40127", "client_id": "SYN-CLIENT-7{}", "order_id": "SYN-ORDER-9{}"}


def bx_row(trade, order, second, quantity, price="10", side="buy", **more):
    """One fill of Backpack's website export, as a dictionary. An order of None leaves both identifiers empty."""
    ids = {k: "" if order is None else PRIVATE[k].format(order) for k in ("client_id", "order_id")}
    return {**ids, "fee": "0.01", "is_bid": "true" if side == "buy" else "false", "is_maker": "false", "price": price,
            "quantity": quantity, "subaccount_id": PRIVATE["subaccount_id"], "symbol": "SYN_USDC", "system_order_type": "",
            "timestamp": bp_time(second), "trade_id": trade, "user_id": PRIVATE["user_id"], "fee_asset": "USDC", **more}


def bx(*rows, end="", name="synthetic_SYNSUBNAME_trades.csv"):
    """The export itself; end is a text after the last fill."""
    names = EXPORT.split(",")
    lines = [EXPORT, *(",".join(str(row[n]) for n in names) for row in rows)]
    return Input(name, ("\n".join(lines) + "\n" + end).encode())


def bp_time(second):
    return f"2026-01-05T{9 + second // 3600:02d}:{second // 60 % 60:02d}:{second % 60:02d}.250"


def complete(*inputs, period=DAY, **scope):
    """Settings in which the user states that these files are complete for the synthetic day.

    Unless a test says otherwise, for every kind of record in the file, every account in it, and unfiltered.
    """
    files = {}
    for i in inputs:
        about = analyze([i]).content["files"][0]["records"] if "records" not in scope else {}
        kinds = [kind for kind in ("fill", "order") if about.get(f"{kind}s")]
        files[i.sha256] = {"complete_from": period[0], "complete_to": period[1],
                           "complete_scope": {"records": kinds, "accounts": "in_file", "instruments": "all", **scope}}
    return {"files": files}


def outcomes(result, comparison="own_log_against_venue"):
    """Count of (rule, outcome), matches included."""
    found = {}
    for f in result.work.findings:
        if f.comparison == comparison:
            found[f.rule, f.outcome] = found.get((f.rule, f.outcome), 0) + 1
    return found


def notes(result):
    return sorted(n["rule"] for n in result.content["notes"])


__all__ = ["BASE", "DAY", "EXPORT", "PRIVATE", "Input", "analyze", "as_file", "bp_fill", "bp_order", "bx", "bx_row", "complete", "covers", "hl_fill", "hl_order", "kraken",
           "notes", "outcomes", "own"]
