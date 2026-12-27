"""Kraken account history export, type Trades, CSV.

Contract, from the venue's support page "Trades History FAQ":
- one row per execution; txid names the execution, ordertxid the order
- time is UTC, written YYYY-MM-DD HH:MM:SS.ffff
- price and cost are in the quote currency, vol in the base currency
- the export does not say in which currency the fee was charged, so the currency stays empty
- the export does not say which period was requested, so it proves no absence by itself
"""
from ..model import BUY, SELL, VENUE_FILE, Fill, Source
from ..values import number, utc_text
from .common import check_fields, one_of, positive, present

NAME = "kraken-trades-csv"
VERSION = "1"
CHECKED = "2026-12-26"
IDENTIFIERS = {"ordertxid": "order"}
DOCUMENTATION = "https://support.kraken.com/articles/360001184886"
JSON = False
SIGNATURE = frozenset({"txid", "ordertxid", "pair", "vol"})
FIELDS = frozenset(
    "txid ordertxid pair time type ordertype price cost fee vol margin misc ledgers".split()
)
SIDES = {"buy": BUY, "sell": SELL}


def load(data, sha256, header, rows, first_row, ignored):
    source = Source(sha256, len(data), NAME, VENUE_FILE, "kraken", header, rows, first_row)
    source.ignored = check_fields(set(header), FIELDS, FIELDS, ignored)
    at = {name: header.index(name) for name in FIELDS}
    for row_number, row in enumerate(rows, first_row):
        where = f"Row {row_number}"
        source.fills.append(Fill(
            ref=(sha256, row_number), venue="kraken",
            instrument=present(row[at["pair"]], "pair", where),
            side=one_of(row[at["type"]], SIDES, "side", where),
            price=positive(number(row[at["price"]], where), "price", where),
            quantity=positive(number(row[at["vol"]], where), "volume", where),
            time=utc_text(row[at["time"]], where, zone_required=False),
            trade_id=present(row[at["txid"]], "txid", where),
            order_id=present(row[at["ordertxid"]], "ordertxid", where),
            fees=((number(row[at["fee"]], where), None, "trading"),),
        ))
    return source
