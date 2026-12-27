"""The user's own log in one documented CSV layout, see docs/OWN-LOG.md."""
from ..errors import ImportStopped
from ..model import (
    BUY, CANCELLED, FILLED, OPEN, OWN_LOG, REJECTED, SELL, Event, Fill, Order, Source,
)
from ..values import number, utc_text
from .common import check_fields, one_of, positive, present

NAME = "own-log-csv"
VERSION = "1"
CHECKED = "2026-12-26"
IDENTIFIERS = {"order_id": "order", "client_order_id": "client"}
DOCUMENTATION = "docs/OWN-LOG.md"
JSON = False
REQUIRED = frozenset("record time instrument side quantity price".split())
SIGNATURE = frozenset({"record", "instrument", "quantity"})
KNOWN = REQUIRED | frozenset(
    """venue account order_id client_order_id trade_id status status_time remaining_quantity
    order_type reduce_only decision_price decision_time sent_time liquidity fee fee_currency""".split()
)
SIDES = {"buy": BUY, "sell": SELL}
STATUSES = {"open": OPEN, "filled": FILLED, "cancelled": CANCELLED, "rejected": REJECTED}
YES_NO = {"yes": True, "no": False}
LIQUIDITY = {"maker": "maker", "taker": "taker"}


def load(data, sha256, header, rows, first_row, ignored):
    source = Source(sha256, len(data), NAME, OWN_LOG, None, header, rows, first_row)
    source.ignored = check_fields(set(header), REQUIRED, KNOWN, ignored)
    positions = [(name, header.index(name)) for name in sorted(KNOWN) if name in header]
    blank = dict.fromkeys(KNOWN)
    for row_number, row in enumerate(rows, first_row):
        where = f"Row {row_number}"
        cell = blank | {name: row[i] or None for name, i in positions}
        common = dict(
            ref=(sha256, row_number), venue=cell["venue"], account=cell["account"],
            instrument=cell["instrument"], time=time(cell["time"], where),
            order_id=cell["order_id"], client_id=cell["client_order_id"],
        )
        kind = one_of(cell["record"], {k: k for k in ("order", "event", "fill")}, "record", where)
        present(cell["time"], "time", where)
        if kind == "fill":
            source.fills.append(read_fill(cell, common, where))
        elif kind == "order":
            source.orders.append(read_order(cell, common, where))
        else:
            source.events.append(Event(
                **common, status=one_of(cell["status"], STATUSES, "status", where),
                source_status=cell["status"],
            ))
    return source


def read_fill(cell, common, where):
    present(cell["instrument"], "instrument", where)
    fees = ()
    if cell["fee"] is not None:
        fees = ((number(cell["fee"], where), cell["fee_currency"], "trading"),)
    elif cell["fee_currency"]:
        raise ImportStopped("missing_value", f"{where}: a fee currency without a fee.")
    return Fill(
        **common, side=one_of(cell["side"], SIDES, "side", where),
        price=positive(amount(cell["price"], "price", where, True), "price", where),
        quantity=positive(amount(cell["quantity"], "quantity", where, True), "quantity", where),
        trade_id=cell["trade_id"], fees=fees,
        liquidity=cell["liquidity"] and one_of(cell["liquidity"], LIQUIDITY, "liquidity", where),
    )


def read_order(cell, common, where):
    present(cell["instrument"], "instrument", where)
    quantity = positive(amount(cell["quantity"], "quantity", where, True), "quantity", where)
    remaining = amount(cell["remaining_quantity"], "remaining quantity", where)
    if remaining is not None and not 0 <= remaining <= quantity:
        raise ImportStopped("impossible_quantity", f"{where}: the remaining quantity is not between 0 and the quantity.")
    return Order(
        **common, side=one_of(cell["side"], SIDES, "side", where),
        quantity=quantity, remaining=remaining,
        limit_price=positive(amount(cell["price"], "price", where), "price", where),
        status=cell["status"] and one_of(cell["status"], STATUSES, "status", where),
        source_status=cell["status"], status_time=time(cell["status_time"], where),
        order_type=cell["order_type"],
        reduce_only=cell["reduce_only"] and one_of(cell["reduce_only"], YES_NO, "reduce_only", where),
        decision_price=positive(amount(cell["decision_price"], "decision price", where), "decision price", where),
        decision_time=time(cell["decision_time"], where), sent_time=time(cell["sent_time"], where),
    )


def amount(text, what, where, required=False):
    if required:
        present(text, what, where)
    return None if text is None else number(text, where)


def time(text, where):
    return None if text is None else utc_text(text, where, zone_required=True)
