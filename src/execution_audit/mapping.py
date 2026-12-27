"""Reads any order log as the documented own-log format, by a mapping that the user stated completely.

Nothing is guessed: every column is either named or left out on purpose, and every word for a side, a status
or a kind of record that is not one of the documented words is asked about. The original file stays the evidence.
"""
import re
from collections import Counter

from .errors import ImportStopped, Question
from .values import SECOND, day_number, number, plausible, show_time, utc_text

SEPARATORS = {",": "comma", ";": "semicolon", "\t": "tab", "|": "vertical bar"}
IGNORED = "ignored"
WORDS = {
    "record": ("order", "event", "fill"), "side": ("buy", "sell"), "status": ("open", "filled", "cancelled", "rejected"),
    "reduce_only": ("yes", "no"), "liquidity": ("maker", "taker"),
    "venue": ("kraken", "hyperliquid", "backpack", "another venue"),
}
TIMES = ("time", "status_time", "decision_time", "sent_time")
NUMBERS = ("quantity", "price", "remaining_quantity", "decision_price", "fee")
TEXTS = ("instrument", "order_id", "client_order_id", "trade_id", "order_type", "fee_currency", "account")
FIELDS = (*WORDS, *TIMES, "date", *NUMBERS, *TEXTS)
CONSTANTS = ("record", "instrument", "venue", "fee_currency")  # an account is never written into settings
NEEDED = ("record", "time", "instrument", "side", "quantity")
FORMATS = {
    "year-month-day": (0, 1, 2), "day-month-year": (2, 1, 0), "month-day-year": (2, 0, 1),
    "seconds": 9, "milliseconds": 6, "microseconds": 3, "nanoseconds": 0,
}
KEYS = {"separator", "columns", "constants", "values", "time_format", "time_zone", "decimal"}
_ZONE = re.compile(r"UTC|[+-](?:0[0-9]|1[0-4]):[0-5][0-9]")
_DATE = re.compile(
    r"([0-9]{1,4})[-./]([0-9]{1,2})[-./]([0-9]{1,4})(?:T|,? +)([0-9]{1,2}):([0-9]{2})(?::([0-9]{2})(?:[.,]([0-9]{1,9}))?)?"
    r"(?: ?([AaPp][Mm]))?(?: ?(Z|UTC|[+-][0-9]{2}:?[0-9]{2}))?"
)


def check(mapping):
    """The form of a mapping, before any file is read with it. Returns the problem or None."""
    if not isinstance(mapping, dict) or mapping.keys() - KEYS:
        return "A mapping has only the parts " + ", ".join(sorted(KEYS)) + "."
    columns, constants, values = (mapping.get(k, {}) for k in ("columns", "constants", "values"))
    if not all(isinstance(part, dict) for part in (columns, constants, values)) \
            or not all(isinstance(v, str) for part in (columns, constants) for v in part.values()) \
            or not all(isinstance(v, dict) and all(isinstance(w, str) for w in v.values()) for v in values.values()):
        return "columns, constants and values of a mapping must map texts to texts."
    wrong = [f for f in columns.values() if f not in (*FIELDS, IGNORED)] + [f for f in constants if f not in CONSTANTS] \
        + [w for f, words in values.items() for w in words.values() if w not in WORDS.get(f, ())] \
        + [w for f, w in constants.items() if f in WORDS and w not in WORDS[f]]
    if wrong:
        return f"The mapping names {wrong[0][:60]!r}, which the own-log format does not have."
    for key, known in (("separator", SEPARATORS), ("time_format", FORMATS), ("decimal", (".", ","))):
        if key in mapping and mapping[key] not in tuple(known):
            return f"The mapping has an unknown {key.replace('_', ' ')}."
    if "time_zone" in mapping and not (isinstance(mapping["time_zone"], str) and _ZONE.fullmatch(mapping["time_zone"])):
        return "The time zone of a mapping must be UTC or an offset such as +03:00."
    return None


def translate(mapping, header, rows):
    """Header and rows in the own-log format, and sentences for the report."""
    columns, constants = mapping.get("columns", {}), mapping.get("constants", {})
    open_columns = [name for name in header if name not in columns]
    if open_columns:
        ask("columns", f"The mapping does not say what these columns are: {quoted(open_columns)}.", open_columns)
    gone = sorted(columns.keys() - set(header))
    if gone:
        ask("columns", f"The mapping names columns that this file does not have: {quoted(gone)}. Is it for another log?", gone)
    used = [f for f in (*columns.values(), *constants) if f != IGNORED]
    twice = sorted(f for f, n in Counter(used).items() if n > 1)
    if twice:
        ask("fields", f"More than one column or answer is named {quoted(twice)}. Which one is right?", twice)
    missing = [f for f in NEEDED if f not in used]
    if "price" not in used and constants.get("record") != "order":
        missing.append("price")
    if missing:
        ask("fields", f"The mapping does not say where to find: {quoted(missing)}.", missing)
    if "time_format" not in mapping:
        ask("time_format", "How are the times written?")
    decimal = mapping.get("decimal")
    if decimal is None:
        ask("decimal", "Is the decimal sign of the numbers a point or a comma?")

    fields = [(f, header.index(c)) for c, f in columns.items() if f != IGNORED]
    at = dict(fields)
    words = known_words(mapping, at, rows)
    reader = Times(mapping)
    result = []
    for row_number, row in enumerate(rows, 2):
        where, cells = f"Row {row_number}", []
        for field, i in fields:
            value = row[i].strip()
            if not value or field == "date":
                pass
            elif field in words:
                value = words[field][value]
            elif field in TIMES:
                if field == "time" and "date" in at:
                    value = f"{row[at['date']].strip()} {value}"
                value = reader.read(value, where)
            elif field in NUMBERS:
                value = decimal_text(value, decimal, field, where)
            cells.append(value)
        result.append(cells + list(constants.values()))
    names = [f for f, _ in fields] + list(constants)
    if "price" not in names:
        names.append("price")
        for cells in result:
            cells.append("")
    if "date" in at:
        position = names.index("date")
        for cells in (names, *result):
            del cells[position]
    return names, result, ["The columns of an own log were named by the user. The mapping is part of the settings.", *reader.remarks()]


def known_words(mapping, at, rows):
    """The documented word for every word in the file. All unknown ones are asked about at once."""
    words, unknown = {}, {}
    for field in WORDS.keys() & at.keys():
        given = mapping.get("values", {}).get(field, {})
        found = {row[at[field]].strip() for row in rows} - {""}
        words[field] = {w: given.get(w, w) for w in found}
        rest = sorted(w for w, word in words[field].items() if word not in WORDS[field])
        if rest:
            unknown[field] = rest
    if unknown:
        many = next((f for f, rest in sorted(unknown.items()) if len(rest) > 30), None)
        if many:
            ask("columns", f"The column for {many} holds {len(unknown[many])} different words. Is it another column?", [many])
        listed = "; ".join(f"{field}: {quoted(rest)}" for field, rest in sorted(unknown.items()))
        ask("values", f"What do these words mean? {listed}.", words=[
            {"field": field, "values": rest, "choices": list(WORDS[field])} for field, rest in sorted(unknown.items())])
    return words


class Times:
    def __init__(self, mapping):
        self.format, self.zone = mapping["time_format"], mapping.get("time_zone")
        self.shift = None
        if self.zone:
            sign = -1 if self.zone[0] == "+" else 1
            self.shift = 0 if self.zone == "UTC" else sign * (int(self.zone[1:3]) * 3600 + int(self.zone[4:6]) * 60)
        self.either_order = self.format in ("day-month-year", "month-day-year")

    def read(self, text, where):
        kind = FORMATS[self.format]
        if isinstance(kind, int):
            exact = number(text, where).scaleb(kind)
            if exact != exact.to_integral_value():
                raise ImportStopped("impossible_time", f"{where}: {text[:40]!r} is finer than a nanosecond.")
            return show_time(plausible(int(exact), text[:40], where))
        found = _DATE.fullmatch(text)
        if not found:
            ask("time_format", f"{where}: {text[:40]!r} is not a time in the order {self.format}, with hours and minutes.")
        *parts, hour, minute, second, fraction, half, zone = found.groups()
        year, month, day = (parts[i] for i in kind)
        if len(year) != 4 or len(day) > 2:
            ask("time_format", f"{where}: {text[:40]!r} does not have the order {self.format} with a year of four digits.")
        if self.either_order and int(parts[0]) != int(parts[1]) and max(int(parts[0]), int(parts[1])) > 12:
            self.either_order = False
        if day_number(f"{year}-{int(month):02d}-{int(day):02d}") is None:
            ask("time_format", f"{where}: {text[:40]!r} is no possible date in the order {self.format}. Is it another order?")
        hour = int(hour)
        if half:
            if not 1 <= hour <= 12:
                raise ImportStopped("impossible_time", f"{where}: {text[:40]!r} is not a possible time.")
            hour = hour % 12 + (12 if half.lower() == "pm" else 0)
        if not zone and self.shift is None:
            ask("time_zone", f"{where}: {text[:40]!r} has no time zone. In which one does your log write its times?")
        zone = "Z" if zone in (None, "Z", "UTC") else f"{zone[:3]}:{zone[-2:]}"
        plain = f"{year}-{int(month):02d}-{int(day):02d}T{hour:02d}:{minute}:{second or '00'}.{fraction or 0}{zone}"
        time = utc_text(plain, where, zone_required=True)
        if found[9] is None:
            time = plausible(time + self.shift * SECOND, text[:40], where)
        return show_time(time)

    def remarks(self):
        if self.either_order:
            yield f"Every date in this log could also have day and month the other way round. You stated {self.format}."


def decimal_text(text, decimal, field, where):
    other = "," if decimal == "." else "."
    if other in text:
        ask("decimal", f"{where}: the {field.replace('_', ' ')} {text[:40]!r} contains a {'comma' if other == ',' else 'point'}, but the decimal "
            f"sign was stated to be a {'point' if decimal == '.' else 'comma'}. Numbers with separators for thousands are not read.")
    return text.replace(",", ".")


def quoted(names):
    return ", ".join(repr(name[:60]) for name in names[:20]) + (f" and {len(names) - 20} more" if len(names) > 20 else "")


def ask(part, message, names=(), **details):
    raise Question("mapping", message, part=part, names=list(names)[:100], **details)
