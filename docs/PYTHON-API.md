# Python API

For version 0.1. Python 3.13 or newer, standard library only. There is no package to install yet: put the repository's `src` folder on the path, for example with `PYTHONPATH=src`.

Only the names on this page are meant for other programs. Everything else in `execution_audit` can change without notice.

```python
from pathlib import Path
from execution_audit import ImportStopped, Input, Question, analyze, render, verify

files = [Input(path.name, path.read_bytes()) for path in (
    Path("examples/synthetic-kraken-trades.csv"), Path("examples/synthetic-own-log.csv"))]
settings = {
    "instruments": {"SYN/USD": "SYNUSD"},  # own name: the venue's name
    "files": {files[0].sha256: {"complete_from": "2026-01-05T00:00:00Z", "complete_to": "2026-01-06T00:00:00Z"}},
}
try:
    result = analyze(files, settings)
except Question as question:  # only you can decide this: ask, add the answer to the settings, call again
    raise SystemExit(f"{question.code}: {question.message}")
except ImportStopped as problem:  # a file cannot be used
    raise SystemExit(f"{problem.code}: {problem.message}")

for finding in result.content["findings"]:
    print(finding["outcome"], finding["rule"], finding["identifier"], finding["message"])

saved = result.as_json()       # bytes, the full result
page = render(result)          # bytes, the readable HTML report
assert verify(saved)           # the saved result still has the hash it states
```

| Name | What it does |
|---|---|
| `Input(name, data)` | One file: a label and its bytes. `.sha256` is its hash. The name is no part of the hashed result |
| `analyze(inputs, settings=None)` | Reads and compares the files. Gives a result, or raises `Question` or `ImportStopped`. Never half a result. The order of the files does not matter |
| `result.content` | The result as plain dictionaries, lists and texts, see below |
| `result.sha256` | Hash of the content. Same files, settings and version: same hash |
| `result.as_json()` | The content with its hash and the file names, as bytes |
| `render(result)` | The report as one HTML page without scripts or outside links, as bytes |
| `verify(data)` | Whether a saved JSON result has the hash it states. Not a signature: someone who changes the result can also write a new hash |
| `Earlier(data)` | A saved JSON result to continue, see below |
| `ImportStopped`, `Question` | `.code` for programs, `.message` for people, `.details` with more. `Question` is a kind of `ImportStopped`, so catch it first |

## Settings
All are optional. The settings are part of the result, so another person can repeat it.

| Setting | Meaning |
|---|---|
| `account` | Label for files that name no account, `main` if not given |
| `time_tolerance_ms` | How far apart two times may be, 5000 if not given, at most one hour |
| `instruments` | Own instrument name to the venue's name |
| `accounts` | Answer to the question which account is meant: `files`, the hashes of exactly the files it was answered for, and `names`, own name to neutral name |
| `files` | Hash of a file to the settings of this file, next table |

| Setting of one file | Meaning |
|---|---|
| `complete_from`, `complete_to` | You state that the file holds every record of this period, with time zone. Only then a record can be "missing" from it |
| `ignore_fields` | Unknown columns to leave out |
| `ordinary_types` | System order types that you state to be ordinary fills |
| `mapping` | What the columns of any own log mean. Make it in the browser app and save it |

## Stops and questions
More codes can be added.

| Raised | Codes |
|---|---|
| `Question` | `earlier_files`, `last_row`, `mapping`, `shifted_columns`, `system_order_type`, `time_format`, `time_unit`, `time_zone`, `unknown_field`, `unknown_name`, `unknown_value`, `which_account`, `which_instrument`, `which_venue` |
| `ImportStopped` | `broken_csv`, `broken_json`, `broken_row`, `cut_off`, `empty_file`, `file_too_large`, `impossible_quantity`, `impossible_time`, `missing_field`, `missing_value`, `nested_too_deep`, `no_files`, `no_header`, `not_a_list`, `not_a_number`, `not_positive`, `not_text`, `repeated_column`, `saved_result`, `separator`, `settings`, `too_many_columns`, `too_many_rows`, `unknown_format` |

If a file has private columns, messages about it name the row and the column, never the value. For other files a message can hold a value from the file. Do not write messages to a log that others read.

## The result, format `execution-audit-result/1`
Numbers are texts with exact decimals. Times are UTC. A finding points to a record by file hash and row; a CSV's header is row 1. The number after the slash changes when a program that reads the format would have to change.

| Key | Holds |
|---|---|
| `format`, `software`, `settings`, `rules` | What made this result, and the meaning of every rule |
| `files` | Per file: number, hash, reader, accounts, record counts, first and last time, periods it can prove, `cut_off_at_row` if the venue cut it off |
| `summary` | Counts of the five outcomes per comparison and kind of record |
| `independent` | `true` only if an own log was compared with a venue file |
| `findings` | Every finding except matches: outcome, rule, identifier, time, message, `differences`, and the original rows in `left`, `right` and `candidates`. The own log, or the order, is `left` |
| `matches` | Every match in short form: rule, comparison, left and right as pairs of file number and row |
| `not_compared`, `notes`, `about` | What was not compared and why, repeated records and other remarks on the data |
| `metrics` | Fills, fees, fill rate, slippage and timing. What cannot be calculated says `"available": false` and names what it `needs` |

## Adding files to an earlier result
A saved result holds the settings and hashes, not the files. Give the same files again, together with the new ones.

```python
from pathlib import Path
from execution_audit import Earlier, Input, analyze

log = Input("own.csv", Path("examples/synthetic-own-log.csv").read_bytes())
export = Input("export.csv", Path("examples/synthetic-kraken-trades.csv").read_bytes())
earlier = Earlier(analyze([log]).as_json())

files = [log, export]
earlier.ask_for_files(files)   # raises Question if a file of the earlier result is not here
settings = earlier.merged({"instruments": {"SYN/USD": "SYNUSD"}})  # earlier answers, new ones win
result = analyze(files, settings)
states, gone = earlier.compare(result)  # per finding, matches last: "new", "changed, was ...", or None
```
