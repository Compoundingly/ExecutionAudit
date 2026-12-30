"""Command line. Exit codes: 0 nothing wrong found, 1 conflicts or missing records, 2 stopped, 3 a question."""
import argparse
import json
import sys
import traceback
from pathlib import Path

from . import __version__
from .analysis import Input, analyze, read_settings, verify
from .check import check
from .earlier import Earlier
from .errors import ImportStopped, Question
from .reading import MAX_FILE_BYTES
from .report import PRIVATE_CONTENT, render


def load(path):
    with open(path, "rb") as file:
        return Input(Path(path).name, file.read(MAX_FILE_BYTES + 1))


def parse(arguments):
    parser = argparse.ArgumentParser(prog="execution_audit", description="Check trading records against each other.")
    parser.add_argument("files", nargs="*", help="exports and own logs")
    parser.add_argument("--settings", help="JSON file with settings, as in a saved result")
    parser.add_argument("--complete", nargs=3, action="append", default=[], metavar=("FILE", "FROM", "TO"),
                        help="you state that FILE is complete between two UTC times. Proves absence only together with --scope")
    parser.add_argument("--scope", nargs=4, action="append", default=[], metavar=("FILE", "RECORDS", "ACCOUNTS", "INSTRUMENTS"),
                        help="what the complete period of FILE holds for: RECORDS is fills, orders or fills,orders. ACCOUNTS is in-file for "
                             "every account in it, or names with commas. INSTRUMENTS is all if FILE was not filtered, or the venue's names with commas")
    parser.add_argument("--ignore", nargs=2, action="append", default=[], metavar=("FILE", "FIELD"))
    parser.add_argument("--instrument", nargs=2, action="append", default=[], metavar=("OWN", "VENUE"))
    parser.add_argument("--earlier", metavar="RESULT",
                        help="add files to a saved result: give it here, and all its files together with the new ones")
    parser.add_argument("--mapping", nargs=2, action="append", default=[], metavar=("FILE", "MAPPING"),
                        help="read FILE as an own log by a mapping saved from the browser app")
    parser.add_argument("--account", nargs=2, action="append", default=[], metavar=("NAME", "ACCOUNT"),
                        help="your answer to the question which account is meant")
    parser.add_argument("--ordinary-type", nargs=2, action="append", default=[], metavar=("FILE", "TYPE"),
                        help="you state that this system order type marks an ordinary fill")
    parser.add_argument("--check", action="store_true",
                        help="only say whether the import works, without any record, number, file name or identifier")
    parser.add_argument("--json", help=f"save the full result here. {PRIVATE_CONTENT} Keep it private")
    parser.add_argument("--html", help=f"save the readable report here. {PRIVATE_CONTENT} Keep it private")
    parser.add_argument("--verify", metavar="RESULT", help="check the hash of a saved JSON result and exit")
    parser.add_argument("--version", action="version", version=__version__)
    return parser.parse_args(arguments)


def main(arguments=None):
    options = parse(arguments)
    try:
        if options.verify:
            good = verify(load(options.verify).data)
            print("The result matches its hash." if good else "The result does not match its hash.")
            return 0 if good else 1
        return run(options)
    except ImportStopped as problem:
        print(problem.message, file=sys.stderr)
        for entry in problem.details.get("instruments", ()):
            print(f"  {entry['name']!a}: suggestion {entry['suggestion']!a}", file=sys.stderr)
        for entry in problem.details.get("accounts", ()):
            print(f"  --account {entry['name']!a} with one of {', '.join(map(ascii, entry['choices']))}: "
                  f"suggestion {entry['suggestion']!a}", file=sys.stderr)
        return 3 if isinstance(problem, Question) else 2
    except (OSError, ValueError) as problem:
        print(f"Could not be read ({type(problem).__name__})." if options.check else problem, file=sys.stderr)
        return 2
    except Exception as problem:  # an unforeseen error must not look like exit code 1, "conflicts found"
        if options.check:  # its text could hold a value from the file
            place = traceback.extract_tb(problem.__traceback__)[-1]
            print(f"Internal error: {type(problem).__name__} at {Path(place.filename).name}:{place.lineno}", file=sys.stderr)
        else:
            traceback.print_exc()
        return 2


def run(options):
    inputs = {path: load(path) for path in options.files}
    settings = json.loads(Path(options.settings).read_text()) if options.settings else {}
    read_settings(settings)
    earlier = Earlier(load(options.earlier).data) if options.earlier else None
    if earlier:
        settings = earlier.merged(settings)
        earlier.ask_for_files(inputs.values())
    files = settings.setdefault("files", {})
    for path, start, end in options.complete:
        files.setdefault(inputs_hash(inputs, path), {}).update(complete_from=start, complete_to=end)
    for path, records, accounts, instruments in options.scope:
        files.setdefault(inputs_hash(inputs, path), {})["complete_scope"] = {
            "records": [{"fills": "fill", "orders": "order"}.get(r, r) for r in records.split(",")],
            "instruments": "all" if instruments == "all" else instruments.split(","),
            **({"accounts": "in_file"} if accounts == "in-file"
               else {"accounts": accounts.split(","), "files": sorted({i.sha256 for i in inputs.values()})})}
    for path, field in options.ignore:
        files.setdefault(inputs_hash(inputs, path), {}).setdefault("ignore_fields", []).append(field)
    for path, saved in options.mapping:
        files.setdefault(inputs_hash(inputs, path), {})["mapping"] = json.loads(Path(saved).read_text())
    for path, name in options.ordinary_type:
        files.setdefault(inputs_hash(inputs, path), {}).setdefault("ordinary_types", []).append(name)
    settings.setdefault("instruments", {}).update(dict(options.instrument))
    if options.account:
        settings["accounts"] = {"files": sorted({i.sha256 for i in inputs.values()}), "names": dict(options.account)}
    if options.check:
        lines, worked = check(list(inputs.values()), settings)
        print("\n".join(lines))
        return 0 if worked else 2
    result = analyze(inputs.values(), settings)
    if options.json:
        Path(options.json).write_bytes(result.as_json())
    if options.html:
        Path(options.html).write_bytes(render(result))
    for line in result.content["summary"]:
        counts = ", ".join(f"{line[o]} {o.replace('_', ' ')}" for o in ("match", "conflict", "missing", "ambiguous", "not_covered"))
        print(f"{line['comparison'].replace('_', ' ')}, {line['records']}: {counts}")
    fees = result.content["fee_check"]
    if any(fees.values()):
        reasons = " ".join(f"{u['findings']}: {u['reason']}" for u in fees["unchecked"])
        print(f"fees of linked fills: {fees['equal']} equal, {fees['different']} different, "
              f"{sum(u['findings'] for u in fees['unchecked'])} not checked{f' ({reasons})' if reasons else ''}")
    for row in result.content["metrics"]["orders"]["slippage_left_out"]:
        print(f"slippage, orders left out: {row['orders']}. {row['reason']}")
    for note in result.content["notes"]:
        if note["rule"] == "D11":
            print(f"File {note['records'][0][0]}: {note['message']}")
    print(f"result hash {result.sha256}")
    if earlier:
        states, gone = earlier.compare(result)
        print(f"since the earlier result: {states.count('new')} new, {len(states) - states.count('new') - states.count(None)} changed, {gone} gone")
        if earlier.explanation():
            print(f"The earlier result came from version {ascii(earlier.software)[1:-1]}. {earlier.explanation()}")
    return 1 if any(line["conflict"] or line["missing"] for line in result.content["summary"]) else 0


def inputs_hash(inputs, path):
    if path not in inputs:
        raise ImportStopped("settings", f"{path} is not one of the given files.")
    return inputs[path].sha256


if __name__ == "__main__":
    sys.exit(main())
