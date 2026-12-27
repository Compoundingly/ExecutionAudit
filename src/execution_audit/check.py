"""Try an import and say only whether it worked. What this prints is safe to pass on.

It shows no record, no number, no file name and no identifier. The one exception is asked for on purpose:
an unknown system order type, because nobody can help without that word.
"""
import csv
import io
import json
import re

from . import adapters
from .analysis import analyze
from .errors import ImportStopped
from .report import render

SHOWN = {"system_order_type", "unknown_field", "missing_field"}  # these quote names of columns or of a type


def check(inputs, settings=None):
    """Lines to print, and whether the import worked."""
    try:
        first, second = analyze(inputs, settings), analyze(list(reversed(list(inputs))), settings)
    except ImportStopped as problem:
        message = problem.message if problem.code in SHOWN else re.sub(r"'[^']*'|\"[^\"]*\"", "(not shown)", problem.message)
        return ["Import: stopped", f"{problem.kind.capitalize()} ({problem.code}): {message}"], False
    outputs = [first.as_json(), render(first)]
    rules = {n["rule"] for n in first.content["notes"]}
    lines = [
        "Import: worked",
        f"Formats: {', '.join(f['adapter'] for f in first.content['files'])}",
        f"Same result twice: {'yes' if outputs == [second.as_json(), render(second)] else 'NO'}",
        f"Cut off by the venue: {'yes' if any(f['cut_off_at_row'] for f in first.content['files']) else 'no warning row found'}",
        f"Rows without an order: {'yes' if 'D7' in rules else 'no'}",
        f"Rows without a system order type: {'yes' if 'D8' in rules else 'no'}",
        f"Rows from a documented system order: {'yes' if 'D9' in rules else 'no'}",
    ]
    private = [i for i in inputs if adapters.has_private_columns(i.data)]
    if private:
        everything = "\n".join(map(bytes.decode, outputs)) + json.dumps(
            [source.raw(row) for source in first.sources for row in range(source.first_row, source.first_row + len(source.rows))],
            default=str)
        found = leaks(private, everything)
        lines.append(f"Private values in the report, the saved result or any row shown: {'none' if not found else 'FOUND, ' + found}")
        return lines, not found
    return lines, True


def leaks(inputs, text):
    """Names of private columns whose values occur in the text.

    A value of fewer than six characters, or one that a shown column also holds, says nothing by itself.
    For those only the names of the columns are looked for.
    """
    words = set(re.findall(r"[A-Za-z0-9_-]+", text))
    found = set()
    for item in inputs:
        if item.name in text:
            found.add("file name")
        rows = list(csv.DictReader(io.StringIO(item.data.decode("utf-8-sig"))))
        hidden = ("user_id", "subaccount_id", "client_id", "order_id")
        shown = {value for row in rows for name, value in row.items() if name not in hidden and isinstance(value, str)}
        for row in rows:
            for column in hidden:
                value = row.get(column) or ""
                if len(value) >= 6 and value not in shown and (value in words if re.fullmatch(r"[A-Za-z0-9_-]+", value) else value in text):
                    found.add(column)
    names = set(re.findall(r'"(user_id|subaccount_id|client_id)"\s*:', text))
    return ", ".join(sorted(found | names))
