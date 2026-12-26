"""Hyperliquid public account records as JSON: a list of fills or a list of orders.

Contract, from the venue's public API documentation:
- time is in milliseconds since 1970 UTC, sz is a quantity in the base asset, side B buys and A sells
- a fill's fee is the total in feeToken; a negative fee is a rebate
- an order's origSz is the quantity when placed and sz the quantity that remained
- both lists return the newest rows up to a limit, so nothing before the oldest row is provable
Measured, see docs/evidence/FEASIBILITY.md:
- orders with fills can be absent from the order list even when they are recent, so the order list
  never proves by itself that an order is absent
"""
from types import SimpleNamespace

from ..errors import ImportStopped
from ..model import (
    BUY, CANCELLED, FILLED, OPEN, REJECTED, SELL, VENUE_FILE, Coverage, Fill, Order, Source,
)
from ..values import number, utc_milliseconds
from .common import check_fields, one_of, positive, present

VERSION = "1"
CHECKED = "2026-12-26"
DOCUMENTATION = "https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint"
VENUE = "hyperliquid"
ROW_LIMIT = 2000
SIDES = {"B": BUY, "A": SELL}

FILL_REQUIRED = frozenset("coin px sz side time oid tid fee feeToken crossed".split())
FILL_KNOWN = FILL_REQUIRED | frozenset(
    "startPosition dir closedPnl hash builderFee cloid liquidation twapId".split()
)
ROW_KNOWN = frozenset({"order", "status", "statusTimestamp"})
ORDER_REQUIRED = frozenset("coin side limitPx sz oid timestamp origSz reduceOnly".split())
ORDER_KNOWN = ORDER_REQUIRED | frozenset(
    "triggerCondition isTrigger triggerPx children isPositionTpsl orderType tif cloid".split()
)
_CANCELLED = """canceled marginCanceled vaultWithdrawalCanceled openInterestCapCanceled
selfTradeCanceled reduceOnlyCanceled siblingFilledCanceled delistedCanceled liquidatedCanceled
scheduledCancel""".split()
_REJECTED = """rejected tickRejected minTradeNtlRejected perpMarginRejected reduceOnlyRejected
badAloPxRejected iocCancelRejected badTriggerPxRejected marketOrderNoLiquidityRejected
positionIncreaseAtOpenInterestCapRejected positionFlipAtOpenInterestCapRejected
tooAggressiveAtOpenInterestCapRejected openInterestIncreaseRejected
insufficientSpotBalanceRejected oracleRejected perpMaxPositionRejected""".split()
# Seen in real records on 2026-12-26, not in the documentation's list on that day.
_REJECTED.append("tooManyOpenOrdersRejected")
STATUSES = {
    "open": OPEN, "triggered": OPEN, "filled": FILLED,
    **dict.fromkeys(_CANCELLED, CANCELLED), **dict.fromkeys(_REJECTED, REJECTED),
}


def load_fills(data, sha256, account, header, rows, first_row, ignored):
    source = Source(sha256, len(data), fills.NAME, VENUE_FILE, VENUE, header, rows, first_row)
    names = set().union(*map(dict.keys, rows))
    source.ignored = check_fields(names, FILL_REQUIRED, FILL_KNOWN, ignored)
    for row_number, row in enumerate(rows, first_row):
        where = f"Record {row_number}"
        check_fields(set(row), FILL_REQUIRED, names, ignored)
        source.fills.append(Fill(
            ref=(sha256, row_number), venue=VENUE, account=account,
            instrument=name(row["coin"], "coin", where),
            side=one_of(row["side"], SIDES, "side", where),
            price=not_negative(number(row["px"], where), where),
            quantity=positive(number(row["sz"], where), "size", where),
            time=utc_milliseconds(row["time"], where),
            trade_id=identifier(row["tid"], "tid", where),
            order_id=identifier(row["oid"], "oid", where),
            client_id=client(row.get("cloid"), where),
            liquidity=one_of(row["crossed"], {True: "taker", False: "maker"}, "liquidity", where),
            fees=((number(row["fee"], where), name(row["feeToken"], "feeToken", where), "trading"),),
        ))
    times = [fill.time for fill in source.fills]
    source.row_limit = ROW_LIMIT
    source.coverage["fill"] = Coverage(
        min(times), max(times),
        "The venue returns its newest fills without gaps, so the file is complete between its own "
        "oldest and newest fill. Not true if the file was filtered.",
    )
    return source


def load_orders(data, sha256, account, header, rows, first_row, ignored):
    source = Source(sha256, len(data), orders.NAME, VENUE_FILE, VENUE, header, rows, first_row)
    source.row_limit = ROW_LIMIT
    found = set()
    for row_number, row in enumerate(rows, first_row):
        where = f"Record {row_number}"
        found.update(check_fields(set(row), ROW_KNOWN, ROW_KNOWN, ignored))
        order = row["order"]
        if not isinstance(order, dict):
            raise ImportStopped("missing_value", f"{where}: the order is not a record.")
        found.update(check_fields(set(order), ORDER_REQUIRED, ORDER_KNOWN, ignored))
        original = number(order["origSz"], where)
        remaining = number(order["sz"], where)
        if original < 0 or remaining < 0:
            raise ImportStopped("not_positive", f"{where}: a quantity is negative.")
        source.orders.append(Order(
            ref=(sha256, row_number), venue=VENUE, account=account,
            instrument=name(order["coin"], "coin", where),
            side=one_of(order["side"], SIDES, "side", where),
            quantity=original, remaining=remaining,
            limit_price=number(order["limitPx"], where),
            time=utc_milliseconds(order["timestamp"], where),
            status=one_of(row["status"], STATUSES, "status", where),
            source_status=row["status"],
            status_time=utc_milliseconds(row["statusTimestamp"], where),
            order_id=identifier(order["oid"], "oid", where),
            client_id=client(order.get("cloid"), where),
            order_type=str(order.get("orderType") or "") or None,
            reduce_only=one_of(order["reduceOnly"], {True: True, False: False}, "reduceOnly", where),
        ))
    source.ignored = sorted(found)
    return source


def not_negative(value, where):
    """Zero is a real price here: an outcome market can settle worthless (seen in real records)."""
    if value < 0:
        raise ImportStopped("not_positive", f"{where}: the price is negative.")
    return value


def identifier(value, what, where):
    if type(value) is not int:
        raise ImportStopped("missing_value", f"{where}: {what} is not a whole number.")
    return str(value)


def name(value, what, where):
    if not isinstance(value, str):
        raise ImportStopped("missing_value", f"{where}: {what} is not text.")
    return present(value, what, where)


def client(value, where):
    return None if value is None else name(value, "cloid", where)


fills = SimpleNamespace(
    NAME="hyperliquid-fills-json", VERSION=VERSION, CHECKED=CHECKED, DOCUMENTATION=DOCUMENTATION,
    JSON=True, SIGNATURE=frozenset({"tid", "px", "sz"}), load=load_fills,
)
orders = SimpleNamespace(
    NAME="hyperliquid-orders-json", VERSION=VERSION, CHECKED=CHECKED, DOCUMENTATION=DOCUMENTATION,
    JSON=True, SIGNATURE=ROW_KNOWN, load=load_orders,
)
