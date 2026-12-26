"""Exact numbers and UTC times. No binary float is ever created here."""
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Context, Decimal, Inexact, InvalidOperation, ROUND_HALF_EVEN
from functools import lru_cache

from .errors import ImportStopped, Question

# Input numbers have at most 30 digits on each side of the point, so a product has at most 120
# and a sum of a million products stays far below this precision. If a result ever did not fit,
# the trap raises instead of rounding silently.
EXACT = Context(prec=200, traps=[Inexact, InvalidOperation])
ROUNDED = Context(prec=16, rounding=ROUND_HALF_EVEN)
ZERO = Decimal(0)

_NUMBER = re.compile(r"[+-]?[0-9]{1,30}(?:\.[0-9]{1,30})?")
_TIME = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2})[T ]([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?"
    r"(Z|[+-][0-9]{2}:[0-9]{2})?"
)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
SECOND = 1_000_000_000
EARLIEST = 1230768000 * SECOND  # 2009-01-01
LATEST = 4102444800 * SECOND  # 2100-01-01


def number(text, where):
    """Read a plain decimal number. Thousands separators, exponents and words stop the import."""
    text = str(text)
    if not _NUMBER.fullmatch(text):
        raise ImportStopped("not_a_number", f"{where}: {text[:60]!r} is not a plain decimal number.")
    return Decimal(text)


def show(value):
    """Shortest plain notation, so 1.50 and 1.5 look the same in every output."""
    if value is None:
        return None
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def divide(a, b):
    """The only rounding operation: 16 significant digits, half to even."""
    return ROUNDED.divide(a, b)


def utc_text(text, where, zone_required):
    """Read a written time as nanoseconds since 1970 UTC."""
    match = _TIME.fullmatch(text)
    if not match:
        raise Question(
            "time_format",
            f"{where}: {text[:40]!r} is not a time this format knows. "
            "Expected for example 2026-01-31T09:30:00.250Z.",
        )
    day, hour, minute, second, fraction, zone = match.groups()
    if zone_required and not zone:
        raise Question(
            "time_zone", f"{where}: {text!r} has no time zone. Add Z for UTC or an offset such as +03:00."
        )
    day, hour, minute, second = day_number(day), int(hour), int(minute), int(second)
    if day is None or hour > 23 or minute > 59 or second > 59:
        raise ImportStopped("impossible_time", f"{where}: {text!r} is not a possible time.")
    seconds = day * 86400 + hour * 3600 + minute * 60 + second
    if zone and zone != "Z":
        hours, minutes = int(zone[1:3]), int(zone[4:6])
        if hours > 14 or minutes > 59:
            raise ImportStopped("impossible_time", f"{where}: {text!r} has an impossible offset.")
        offset = hours * 3600 + minutes * 60
        seconds += -offset if zone[0] == "+" else offset
    return plausible(seconds * SECOND + int((fraction or "").ljust(9, "0")), text, where)


@lru_cache(maxsize=4096)
def day_number(text):
    try:
        return date.fromisoformat(text).toordinal() - 719163  # 1970-01-01
    except ValueError:
        return None


def utc_milliseconds(value, where):
    """Read a whole number of milliseconds since 1970 UTC."""
    if type(value) is not int:
        raise Question("time_format", f"{where}: expected a whole number of milliseconds, got {str(value)[:40]!r}.")
    return plausible(value * 1_000_000, value, where)


def plausible(nanoseconds, original, where):
    if not EARLIEST <= nanoseconds < LATEST:
        raise Question(
            "time_unit",
            f"{where}: {original!r} would be a date outside 2009 to 2099. "
            "Is it written in another unit, for example seconds instead of milliseconds?",
        )
    return nanoseconds


def show_time(nanoseconds):
    if nanoseconds is None:
        return None
    seconds, rest = divmod(nanoseconds, SECOND)
    text = (_EPOCH + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%S")
    fraction = f"{rest:09d}".rstrip("0")
    return f"{text}.{fraction}Z" if fraction else f"{text}Z"
