"""Turn hostile bytes into plain rows, or stop. Nothing here knows about trading."""
import csv
import io
import json
import re
from decimal import Decimal

from .errors import ImportStopped

MAX_FILE_BYTES = 100_000_000
MAX_ROWS = 500_000
MAX_COLUMNS = 100
MAX_FIELD = 16_384
MAX_NESTING = 8

_STRUCTURE = b'"\\[]{}'
_NOT_STRUCTURE = bytes(b for b in range(256) if b not in _STRUCTURE)
_STRING = re.compile(rb'"(?:\\.|[^"\\])*"', re.DOTALL)


def text_of(data):
    if len(data) > MAX_FILE_BYTES:
        raise ImportStopped("file_too_large", f"The file is larger than {MAX_FILE_BYTES // 1_000_000} MB.")
    if not data.strip():
        raise ImportStopped("empty_file", "The file is empty.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportStopped("not_text", "The file is not UTF-8 text. Was it saved as a spreadsheet?") from None
    if "\0" in text:
        raise ImportStopped("not_text", "The file contains binary data.")
    return text


def read_csv(data, separator=","):
    """Return (header, rows, last). Row 1 is the header, as in a spreadsheet, so rows[0] is row 2.

    last is a last row with another number of fields, or None. Only an adapter can say what it means.
    """
    csv.field_size_limit(MAX_FIELD)
    reader = csv.reader(io.StringIO(text_of(data), newline=""), delimiter=separator, strict=True)
    rows = []
    header = last = None
    number = 0
    try:
        for number, row in enumerate(reader, 1):
            if header is None:
                header = check_header(row, separator)
                continue
            if last is not None:
                raise broken_row(number - 1, last, header)
            if len(row) != len(header):
                last = row
                continue
            if len(rows) >= MAX_ROWS:
                raise ImportStopped("too_many_rows", f"The file has more than {MAX_ROWS} rows.")
            rows.append(row)
    except csv.Error as error:
        raise ImportStopped("broken_csv", f"Row {number + 1} cannot be read as CSV: {error}.") from None
    return header, rows, last


def broken_row(number, row, header):
    return ImportStopped("broken_row", f"Row {number} has {len(row)} fields, the header has {len(header)}.")


def shown_name(name):
    """A header cell as text for a message. A file without a header would show the values of a record."""
    return "(a value, not shown)" if re.search(r"[0-9]{3}", name) else name[:60]


def check_header(row, separator):
    if len(row) > MAX_COLUMNS:
        raise ImportStopped("too_many_columns", f"The file has more than {MAX_COLUMNS} columns.")
    if len(row) == 1 and any(other in row[0] for other in ",;\t|"):
        raise ImportStopped("separator", "The columns are separated by another sign.")
    repeated = sorted({name for name in row if row.count(name) > 1})
    if repeated:
        raise ImportStopped("repeated_column", f"The column {shown_name(repeated[0])!r} appears more than once.")
    return row


def read_json_list(data):
    """Return the objects of a JSON list. The first entry is row 1."""
    text = text_of(data)
    check_nesting(data)
    try:
        value = json.loads(
            text, object_pairs_hook=_unique, parse_float=Decimal, parse_constant=_no_constant
        )
    except (ValueError, RecursionError) as error:
        raise ImportStopped("broken_json", f"The file cannot be read as JSON: {str(error)[:200]}.") from None
    if not isinstance(value, list) or not all(isinstance(entry, dict) for entry in value):
        raise ImportStopped("not_a_list", "The JSON file is not a list of records.")
    if not value:
        raise ImportStopped("empty_file", "The list in the file is empty.")
    if len(value) > MAX_ROWS:
        raise ImportStopped("too_many_rows", f"The file has more than {MAX_ROWS} records.")
    return value


def check_nesting(data):
    """Refuse deep nesting before the JSON parser sees it."""
    depth = 0
    for byte in _STRING.sub(b"", data.translate(None, _NOT_STRUCTURE)):
        if byte in b"[{":
            depth += 1
            if depth > MAX_NESTING:
                raise ImportStopped("nested_too_deep", f"The file is nested deeper than {MAX_NESTING} levels.")
        elif byte in b"]}":
            depth -= 1


def _unique(pairs):
    found = dict(pairs)
    if any(type(value) is str and len(value) > MAX_FIELD for value in found.values()):
        raise ValueError(f"a text is longer than {MAX_FIELD} characters")
    if len(found) != len(pairs):
        raise ValueError("a field name is repeated inside one record")
    return found


def _no_constant(name):
    raise ValueError(f"{name} is not a number")
