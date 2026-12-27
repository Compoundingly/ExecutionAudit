"""Backpack account history as JSON: a list of fills or a list of orders, as the venue's API returns them.

Contract, from the venue's API documentation, "Get fill history" and "Get order history":
- side Bid buys and Ask sells; quantity is in the base asset
- times are written without a zone and are UTC
- a fill's fee is in feeSymbol. What a negative fee means is not documented for fills, so the sign is kept as it is
- systemOrderType names the venue's own order that caused a fill, one of six; null means that there was none
- tradeId can be null, and it was 0 for backstop liquidation fills before 2025-11-12: both mean no identifier
- executedQuantity is the quantity that was filled. An order placed for an amount of the quote currency,
  or one that waits for a trigger, may state no quantity to compare with
- the order history gives no time for the final state, so it cannot be shown that fills are missing
- both lists are pages chosen by the caller, so a file proves no absence by itself
The status Triggered is only in the venue's client library, bpx-api-types 0.23.0. The fields reduceOnly,
relatedOrderId and triggeredAt are documented for open orders, not for the history.
Not yet compared with a real file.
"""
from types import SimpleNamespace

from ..errors import ImportStopped
from ..model import BUY, CANCELLED, FILLED, OPEN, REJECTED, SELL, VENUE_FILE, Fill, Order, Source
from ..values import EXACT, number, utc_text
from .common import check_fields, not_negative, one_of, positive, present

VERSION = "1"
CHECKED = "2026-12-26"
DOCUMENTATION = "https://docs.backpack.exchange/"
VENUE = "backpack"
SIDES = {"Bid": BUY, "Ask": SELL}
SYSTEM_TYPES = frozenset(
    """CollateralConversion FutureExpiry LiquidatePositionOnAdl LiquidatePositionOnBook
    LiquidatePositionOnBackstop OrderBookClosed""".split()
)
SYSTEM_TYPE = {None: None, **{name: name for name in SYSTEM_TYPES}}
YES_NO = {True: True, False: False, None: None}
STATUSES = {
    "New": OPEN, "PartiallyFilled": OPEN, "TriggerPending": OPEN, "Triggered": OPEN,
    "Filled": FILLED, "Cancelled": CANCELLED, "Expired": CANCELLED, "TriggerFailed": REJECTED,
}

FILL_REQUIRED = frozenset("orderId symbol feeSymbol price quantity fee side timestamp isMaker".split())
FILL_KNOWN = FILL_REQUIRED | {"tradeId", "clientId", "systemOrderType"}
ORDER_REQUIRED = frozenset("id symbol side orderType status createdAt".split())
ORDER_KNOWN = ORDER_REQUIRED | frozenset(
    """clientId quantity executedQuantity quoteQuantity executedQuoteQuantity price reduceOnly postOnly timeInForce
    selfTradePrevention expiryReason relatedOrderId strategyId systemOrderType stopLossLimitPrice
    stopLossTriggerBy stopLossTriggerPrice takeProfitLimitPrice takeProfitTriggerBy
    takeProfitTriggerPrice triggerBy triggerPrice triggerQuantity triggeredAt
    slippageTolerance slippageToleranceType""".split()
)


def load_fills(data, sha256, header, rows, first_row, ignored):
    source = Source(sha256, len(data), fills.NAME, VENUE_FILE, VENUE, header, rows, first_row)
    names = set().union(*map(dict.keys, rows))
    source.ignored = check_fields(names, FILL_REQUIRED, FILL_KNOWN, ignored)
    for row_number, row in enumerate(rows, first_row):
        where = f"Record {row_number}"
        check_fields(set(row), FILL_REQUIRED, names, ignored)
        source.fills.append(Fill(
            ref=(sha256, row_number), venue=VENUE,
            instrument=text(row["symbol"], "symbol", where),
            side=one_of(row["side"], SIDES, "side", where),
            price=not_negative(number(row["price"], where), where),
            quantity=positive(number(row["quantity"], where), "quantity", where),
            time=time(row["timestamp"], "timestamp", where),
            trade_id=identifier(row.get("tradeId") or None, "tradeId", where),
            order_id=present(identifier(row["orderId"], "orderId", where), "orderId", where),
            client_id=identifier(row.get("clientId"), "clientId", where),
            liquidity=one_of(row["isMaker"], {True: "maker", False: "taker"}, "liquidity", where),
            fees=((number(row["fee"], where), text(row["feeSymbol"], "feeSymbol", where), "trading"),),
            system_type=one_of(row.get("systemOrderType"), SYSTEM_TYPE, "system order type", where),
        ))
    return source


def load_orders(data, sha256, header, rows, first_row, ignored):
    source = Source(sha256, len(data), orders.NAME, VENUE_FILE, VENUE, header, rows, first_row)
    names = set().union(*map(dict.keys, rows))
    source.ignored = check_fields(names, ORDER_REQUIRED, ORDER_KNOWN, ignored)
    for row_number, row in enumerate(rows, first_row):
        where = f"Record {row_number}"
        check_fields(set(row), ORDER_REQUIRED, names, ignored)
        executed = optional(row.get("executedQuantity"), where)
        if executed is not None and executed < 0:
            raise ImportStopped("not_positive", f"{where}: a quantity is negative.")
        quantity = None
        if row.get("quoteQuantity") is None:
            quantity = positive(optional(row.get("quantity"), where), "quantity", where)
        if None not in (quantity, executed) and executed > quantity:
            raise ImportStopped("impossible_quantity", f"{where}: more was executed than the order's quantity.")
        source.orders.append(Order(
            ref=(sha256, row_number), venue=VENUE,
            instrument=text(row["symbol"], "symbol", where),
            side=one_of(row["side"], SIDES, "side", where),
            quantity=quantity, executed=executed,
            remaining=None if None in (quantity, executed) else EXACT.subtract(quantity, executed),
            limit_price=positive(optional(row.get("price"), where), "price", where),
            time=time(row["createdAt"], "createdAt", where),
            status=one_of(row["status"], STATUSES, "status", where), source_status=row["status"],
            order_id=present(identifier(row["id"], "id", where), "id", where),
            client_id=identifier(row.get("clientId"), "clientId", where),
            order_type=text(row["orderType"], "orderType", where),
            reduce_only=one_of(row.get("reduceOnly"), YES_NO, "reduceOnly", where),
            system_type=one_of(row.get("systemOrderType"), SYSTEM_TYPE, "system order type", where),
        ))
    return source


def optional(value, where):
    return None if value is None else number(value, where)


def time(value, what, where):
    return utc_text(text(value, what, where), where, zone_required=False)


def identifier(value, what, where):
    """The API writes some identifiers as text and some as a number, also the same one in two lists."""
    if value is None:
        return None
    if type(value) is int:
        return str(value)
    return text(value, what, where)


def text(value, what, where):
    if not isinstance(value, str):
        raise ImportStopped("missing_value", f"{where}: {what} is not text.")
    return present(value, what, where)


IDENTIFIERS = {"orderId": "order", "id": "order", "relatedOrderId": "order", "clientId": "client", "strategyId": "client"}
fills = SimpleNamespace(
    NAME="backpack-fills-json", IDENTIFIERS=IDENTIFIERS, VERSION=VERSION, CHECKED=CHECKED, DOCUMENTATION=DOCUMENTATION,
    JSON=True, SIGNATURE=frozenset({"orderId", "symbol", "feeSymbol"}), load=load_fills,
)
orders = SimpleNamespace(
    NAME="backpack-orders-json", IDENTIFIERS=IDENTIFIERS, VERSION=VERSION, CHECKED=CHECKED, DOCUMENTATION=DOCUMENTATION,
    JSON=True, SIGNATURE=frozenset({"id", "symbol", "createdAt", "orderType"}), load=load_orders,
)
