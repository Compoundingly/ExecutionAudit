"""One module per source. Each holds its data contract and turns rows into canonical records."""
import re

from ..errors import ImportStopped, Question
from ..mapping import IGNORED, translate
from ..reading import broken_row, read_csv, read_json_list, shown_name
from . import backpack, backpack_export, hyperliquid, kraken, own_log

ADAPTERS = {
    module.NAME: module
    for module in (kraken, hyperliquid.fills, hyperliquid.orders, backpack.fills, backpack.orders,
                   backpack_export, own_log)
}

_VALUE = re.compile(r"true|false|[+-]?[0-9.]+|[0-9]{4}-[0-9]{2}-[0-9]{2}.*")


def has_private_columns(data):
    """Seen in the first line alone, so that it also holds for a file that cannot be imported."""
    return {b"user_id", b"subaccount_id"} <= set(re.findall(rb"\w+", data[:4096].split(b"\n")[0]))


def read(data, sha256, ignored=(), ordinary=(), mapping=None):
    """Recognize the file by its exact field names and import it."""
    if mapping is not None:
        return read_mapped(data, sha256, mapping)
    last = None
    if data.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] in (b"[", b"{"):
        rows = read_json_list(data)
        names = set().union(*map(dict.keys, rows[:50]))
        header, first_row = None, 1
    else:
        try:
            header, rows, last = read_csv(data)
        except ImportStopped as problem:
            if problem.code == "separator":
                raise unknown_log(data) from None
            raise
        names, first_row = set(header), 2
        if not rows and last is None:
            raise ImportStopped("empty_file", "The file has a header but no records.")
        if any(_VALUE.fullmatch(name) for name in header):
            raise ImportStopped("no_header", "The first row looks like a record, not like the names of the columns.")
    for adapter in ADAPTERS.values():
        if adapter.SIGNATURE <= names and (header is None) == adapter.JSON:
            if adapter is backpack_export:
                return adapter.load(data, sha256, header, rows, first_row, frozenset(ignored), last, ordinary)
            if last is not None:
                raise broken_row(first_row + len(rows), last, header)
            return adapter.load(data, sha256, header, rows, first_row, frozenset(ignored))
    if header:
        raise unknown_log(data, names)
    raise ImportStopped(
        "unknown_format",
        "This JSON file is not a format the tool knows. Supported as JSON: fills and order history of Hyperliquid "
        "and Backpack. An own log must be a CSV file.",
        columns=sorted(map(shown_name, names))[:50],
    )


def unknown_log(data, names=()):
    """The user may say what the columns mean, unless the file is another export with private columns."""
    known = "This file is not a format the tool knows. Supported: Kraken and Backpack trades CSV, Hyperliquid and " \
        "Backpack fills and order history JSON, and the own-log CSV."
    if has_private_columns(data):
        return ImportStopped("unknown_format", known, columns=sorted(map(shown_name, names))[:50])
    return Question("mapping", f"{known} If it is the log of your own system, say what its columns mean.", part="start", names=[])


def read_mapped(data, sha256, mapping):
    """An own log in another form. The original rows stay the evidence."""
    if has_private_columns(data):
        raise unknown_log(data)
    if "separator" not in mapping:
        raise Question("mapping", "Which sign separates the columns?", part="separator", names=[])
    try:
        header, rows, last = read_csv(data, mapping["separator"])
    except ImportStopped as problem:
        if problem.code == "separator":
            raise Question("mapping", problem.message, part="separator", names=[]) from None
        raise
    if last is not None:
        raise broken_row(2 + len(rows), last, header)
    if not rows:
        raise ImportStopped("empty_file", "The file has a header but no records.")
    names, translated, about = translate(mapping, header, rows)
    source = own_log.load(data, sha256, names, translated, 2, frozenset())
    source.header, source.rows, source.about, source.columns = header, rows, about, mapping["columns"]
    source.ignored = sorted(name for name, field in mapping["columns"].items() if field == IGNORED)
    return source


def preview(data, separator):
    """What a person needs to see to name the columns: the header and a few values of each column."""
    if has_private_columns(data):
        raise unknown_log(data)
    header, rows, _ = read_csv(data, separator)
    return [{"name": name, "examples": list(dict.fromkeys(row[i][:60] for row in rows[:200] if row[i]))[:3]}
            for i, name in enumerate(header)]
