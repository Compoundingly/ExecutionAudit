"""Backpack's website export "Trades", CSV: a list of fills, without orders.

Known from the venue's help page "Export Statements": the file holds only fills, is UTF-8 and separated by
commas, its times are UTC, a very large export is cut off and gets a warning row at its end, and the file
name contains the name of the subaccount.
Known from one real export, read by its owner: the header, the plain decimals, true and false in small
letters, that order_id and client_id can be empty, that system_order_type holds the word USER, and that it
writes the API's system order types in capitals with underscores.
USER is not in the API's fill history. The venue explains it as the origin of an update in its order stream:
the user placed or changed the order. It is read in that sense here too. The venue explains neither the word
nor the other spelling for this file, so the report names both as its basis.
Not documented by the venue, so asked or shown as unknown, never guessed:
- what the columns mean. They are read like the fields of the same name in the API's fill history, with
  is_bid as its side Bid
- what an empty system_order_type means, and any word that the venue explains nowhere
- why order_id can be empty, and what a negative fee means. The sign is kept
- the text and the shape of the warning row

The columns in PRIVATE never leave this module's records in any output, and no message shows a value of
this file, except an unknown system order type.
"""
import re

from ..errors import ImportStopped, Question
from ..model import BUY, SELL, VENUE_FILE, Fill, Source
from ..values import number, utc_text
from .backpack import SYSTEM_TYPES, VENUE
from .common import check_fields, not_negative, positive, present

NAME = "backpack-trades-csv"
VERSION = "1"
CHECKED = "2026-12-27"
DOCUMENTATION = "https://support.backpack.exchange/exchange/exchange-account/account-functions/export-statements"
JSON = False
FIELDS = frozenset(
    """client_id fee is_bid is_maker order_id price quantity subaccount_id symbol system_order_type
    timestamp trade_id user_id fee_asset""".split()
)
SIGNATURE = frozenset({"is_bid", "system_order_type", "subaccount_id"})
PRIVATE = frozenset({"user_id", "subaccount_id", "client_id"})
IDENTIFIERS = {"order_id": "order"}
ABOUT = (
    "The columns user_id, subaccount_id and client_id and the file name of the Backpack export were left out on "
    "purpose. Accounts and orders have neutral names instead, in every file. The row number leads to the original.",
    "The venue does not document the columns of this export. They are read like the fields of the same name in its "
    "API, and is_bid as the side.",
)
USER = "USER"
SPELLED = {re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name).upper(): name for name in SYSTEM_TYPES}  # FUTURE_EXPIRY: FutureExpiry
SIDES = {"true": BUY, "false": SELL}
LIQUIDITY = {"true": "maker", "false": "taker"}
KINDS = {
    "not_a_number": "is not a plain decimal number", "time_format": "is not a time this format knows",
    "impossible_time": "is not a possible time", "time_unit": "is a date outside 2009 to 2099",
    "not_positive": "is zero or negative", "missing_value": "is empty",
}
_WORDS = re.compile(r"[^\W\d_]{2,} [^\W\d_]{2,}")
_NAME = re.compile(r"(?=.*[A-Za-z])[A-Za-z0-9_.:/]{1,80}")


def load(data, sha256, header, rows, first_row, ignored, last_row, ordinary):
    """last_row is a last row with another number of fields; ordinary are type names the user explained."""
    source = Source(sha256, len(data), NAME, VENUE_FILE, VENUE, header, rows, first_row)
    source.ignored = check_fields(set(header), FIELDS, FIELDS, ignored)
    source.about = list(ABOUT)
    if last_row is None and rows and is_warning(rows[-1]):
        last_row = rows.pop()
    if last_row is not None:
        source.cut_off = first_row + len(rows)
        if not is_warning(last_row):
            raise Question("last_row", f"Row {source.cut_off}, the last one, is neither a fill nor a warning this tool "
                           "recognizes. Was the download interrupted? Its content is not shown here.")
        source.notes.append(("D6", f"The venue cut this file off: row {source.cut_off} is a warning, not a fill. "
                             "The file is incomplete, and nothing can be called missing because of it.",
                             [source.cut_off]))
    if not rows:
        raise ImportStopped("empty_file", "The file has a header but no fills.")
    at = {name: header.index(name) for name in FIELDS}
    no_order, no_type, no_trade, system, words = [], [], [], [], set()
    for row_number, row in enumerate(rows, first_row):
        fill, kind = read_fill({name: row[i] for name, i in at.items()}, (sha256, row_number))
        words.add(kind)
        if kind in SYSTEM_TYPES or kind in SPELLED:
            fill.system_type = SPELLED.get(kind, kind)
            system.append(row_number)
        elif not kind:
            no_type.append(row_number)
        elif kind != USER and kind not in ordinary:
            ask_about_type(kind, row, header, row_number)
        if not fill.order_id:
            no_order.append(row_number)
        if not fill.trade_id:
            no_trade.append(row_number)
        source.fills.append(fill)
    for rule, found, text in (
        ("D7", no_order, "The file gives no order for {} of its {} fills. They are linked to no order."),
        ("D8", no_type, "The file states no system order type for {} of its {} fills. What an empty field "
         "means is not documented, so it is not known whether all of them are ordinary."),
        ("D9", system, "{} of its {} fills come from a system order. They are shown apart and stay out of the fill "
         "rate, slippage and timing."),
        ("D10", no_trade, "The file gives no trade identifier for {} of its {} fills."),
    ):
        if found:
            source.notes.append((rule, text.format(len(found), len(rows)), found[:10]))
    source.about += [f"You stated that the system order type {kind!r} marks an ordinary fill."
                     for kind in sorted(words & set(ordinary) - SYSTEM_TYPES - SPELLED.keys() - {""})]
    if USER in words and USER not in ordinary:
        source.about.append("The column system_order_type holds USER. The venue explains this word for the order updates of its "
                            "API, not for this file: the user placed or changed the order. These fills are read as ordinary.")
    spelled = sorted(words & SPELLED.keys())
    if spelled:
        source.about.append("The column system_order_type holds " + ", ".join(f"{word}, read as {SPELLED[word]}" for word in spelled) +
                            ". The venue documents these system orders for its API in the second spelling, not for this file.")
    return source


def is_warning(row):
    """A sentence with most of the columns empty. A cut or shifted fill never looks like this."""
    return sum(cell != "" for cell in row) <= len(FIELDS) // 2 and any(_WORDS.search(cell) for cell in row)


def read_fill(cell, ref):
    column = None

    def value(name):
        nonlocal column
        column = name
        return present(cell[name], name, "")

    try:
        user, subaccount = value("user_id"), value("subaccount_id")
        order = cell["order_id"] or None
        return Fill(
            ref=ref, venue=VENUE, account=(user, subaccount),
            side=choice(value("is_bid"), SIDES), liquidity=choice(value("is_maker"), LIQUIDITY),
            price=not_negative(number(value("price"), ""), ""),
            quantity=positive(number(value("quantity"), ""), "", ""),
            time=utc_text(value("timestamp").removesuffix(" UTC"), "", zone_required=False),
            instrument=name_of(value("symbol")),
            fees=((number(value("fee"), ""), name_of(value("fee_asset")), "trading"),),
            trade_id=None if cell["trade_id"] in ("", "0") else cell["trade_id"],  # 0: see backpack.py
            order_id=order, client_id=cell["client_id"] or None if order else None,
        ), cell["system_order_type"]
    except ImportStopped as problem:
        kind = KINDS.get(problem.code, problem.message)
        raise type(problem)(problem.code, f"Row {ref[1]}: the column {column} {kind}. The value is not shown here.",
                            column=column) from None


def choice(text, table):
    if text not in table:
        raise Question("unknown_value", "is neither true nor false")
    return table[text]


def name_of(text):
    if not _NAME.fullmatch(text):
        raise Question("unknown_name", "does not look like the name of an asset or a market")
    return text


def ask_about_type(kind, row, header, row_number):
    private = {row[header.index(name)] for name in PRIVATE}
    if kind in private or len(kind) > 60:
        raise Question("shifted_columns", f"Row {row_number}: the column system_order_type holds something that belongs in "
                       "another column. The value is not shown here.", column="system_order_type")
    raise Question("system_order_type", f"Row {row_number}: the system order type {kind!r} is not a word that the "
                   "venue documents. What does it mean?", value=kind)
