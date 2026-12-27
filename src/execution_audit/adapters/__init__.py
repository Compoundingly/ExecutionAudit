"""One module per source. Each holds its data contract and turns rows into canonical records."""
from ..errors import ImportStopped
from ..reading import read_csv, read_json_list
from . import backpack, hyperliquid, kraken, own_log

ADAPTERS = {
    module.NAME: module
    for module in (kraken, hyperliquid.fills, hyperliquid.orders, backpack.fills, backpack.orders, own_log)
}


def read(data, sha256, account, ignored=()):
    """Recognize the file by its exact field names and import it."""
    if data.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] in (b"[", b"{"):
        rows = read_json_list(data)
        names = set().union(*map(dict.keys, rows[:50]))
        header, first_row = None, 1
    else:
        header, rows = read_csv(data)
        names, first_row = set(header), 2
        if not rows:
            raise ImportStopped("empty_file", "The file has a header but no records.")
    for adapter in ADAPTERS.values():
        if adapter.SIGNATURE <= names and (header is None) == adapter.JSON:
            return adapter.load(data, sha256, account, header, rows, first_row, frozenset(ignored))
    raise ImportStopped(
        "unknown_format",
        "This file is not a format the tool knows. Supported: Kraken trades CSV, Hyperliquid and "
        "Backpack fills and order history JSON, and the own-log CSV.",
        columns=sorted(names)[:50],
    )
