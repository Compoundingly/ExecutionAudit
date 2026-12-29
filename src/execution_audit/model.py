"""Canonical records. A field the source does not give stays None."""
from dataclasses import dataclass
from decimal import Decimal
from operator import attrgetter

BUY, SELL = "buy", "sell"
OPEN, FILLED, CANCELLED, REJECTED = "open", "filled", "cancelled", "rejected"
FINAL = (FILLED, CANCELLED, REJECTED)

VENUE_FILE, OWN_LOG = "venue", "own"


class Record:
    __slots__ = ()

    @property
    def file(self):
        return self.ref[0]

    @property
    def row(self):
        return self.ref[1]


def record(cls):
    """A compact class whose fields are None unless given; ref is (file hash, row number), its evidence."""
    cls = dataclass(slots=True, eq=False, kw_only=True)(cls)
    cls.content = attrgetter(*cls.__slots__[1:])  # everything except ref
    return cls


@record
class Fill(Record):
    """One execution. Times are nanoseconds since 1970 UTC; price and quantity are exact decimals."""

    ref: tuple
    venue: str = None
    account: str = None
    instrument: str = None
    side: str = None
    price: Decimal = None
    quantity: Decimal = None
    time: int = None
    trade_id: str = None
    order_id: str = None
    client_id: str = None
    liquidity: str = None
    fees: tuple = ()  # (amount, currency or None, kind), with the sign of the source
    system_type: str = None  # the venue's own order that caused this fill


@record
class Order(Record):
    ref: tuple
    venue: str = None
    account: str = None
    instrument: str = None
    side: str = None
    quantity: Decimal = None
    limit_price: Decimal = None
    remaining: Decimal = None
    executed: Decimal = None  # only if the source states it
    time: int = None
    status: str = None
    source_status: str = None
    status_time: int = None
    order_id: str = None
    client_id: str = None
    order_type: str = None
    reduce_only: bool = None
    system_type: str = None
    decision_price: Decimal = None
    decision_time: int = None
    sent_time: int = None


@record
class Event(Record):
    ref: tuple
    venue: str = None
    account: str = None
    instrument: str = None
    time: int = None
    status: str = None
    source_status: str = None
    order_id: str = None
    client_id: str = None


class Coverage:
    """The period and the scope in which a file can prove that a record is absent."""

    __slots__ = ("start", "end", "basis", "accounts", "instruments")

    def __init__(self, start, end, basis, accounts, instruments):
        self.start, self.end, self.basis = start, end, basis
        self.accounts = accounts  # (venue, account) pairs
        self.instruments = instruments  # names, or None if the user stated that the file is not filtered

    def covers(self, record):
        return (record.venue, record.account) in self.accounts and (
            self.instruments is None or record.instrument in self.instruments)

    def includes(self, time, margin):
        return (
            time is not None
            and self.start is not None
            and self.start + margin <= time <= self.end - margin
        )


class Source:
    """One imported file: its records, its untouched rows and what it can prove."""

    def __init__(self, sha256, size, adapter, role, venue, header, rows, first_row):
        self.sha256, self.size = sha256, size
        self.adapter, self.role, self.venue = adapter, role, venue
        self.header, self.rows, self.first_row = header, rows, first_row
        self.fills, self.orders, self.events = [], [], []
        self.coverage = {}  # "fill" or "order" -> Coverage
        self.row_limit = None
        self.ignored = []
        self.cut_off = None  # the row in which the venue says that it left out the rest
        self.notes = []  # (rule, message, rows)
        self.about = []  # sentences every result with this file must carry
        self.columns = {}  # column in the file -> own-log field, if the user named them
        self.view = None  # cleans a row before it is shown

    def raw(self, row):
        """The original record, as the file has it, without identifiers if a file holds private ones."""
        entry = self.rows[row - self.first_row]
        entry = dict(zip(self.header, entry)) if self.header else entry
        return self.view(entry, row) if self.view else entry
