"""The documented entry point: files and settings in, one deterministic result out."""
import gc
import hashlib
import json
from collections import Counter, defaultdict

from . import __version__, adapters, mapping, metrics
from .earlier import FORMAT
from .errors import ImportStopped, Question
from .model import OWN_LOG, VENUE_FILE, Coverage
from .protect import is_private, name_the_accounts, name_the_orders, records
from .reconcile import DIFFERENT, EQUAL, MATCH, OUTCOMES, RULES, UNCHECKED, Reconciliation
from .values import show_time, utc_text

DEFAULTS = {"account": "main", "time_tolerance_ms": 5000, "instruments": {}, "files": {}, "accounts": {}}
FILE_SETTINGS = {"ignore_fields", "complete_from", "complete_to", "complete_scope", "ordinary_types", "mapping"}
SCOPE = {"records", "accounts", "instruments"}


class Input:
    """One file. The name is for the caller only: it reaches no result, report or message."""

    def __init__(self, name, data):
        self.name, self.data = name, bytes(data)
        self.sha256 = hashlib.sha256(self.data).hexdigest()


class Analysis:
    def __init__(self, sources, settings, work):
        self.sources, self.settings, self.work = sources, settings, work
        self.by_hash = {s.sha256: s for s in sources}
        self.number = {s.sha256: n for n, s in enumerate(sources, 1)}
        self.names = {sha256: f"File {n}" for sha256, n in self.number.items()}  # never the names on the disk
        rank = {outcome: n for n, outcome in enumerate(OUTCOMES)}
        work.findings.sort(key=lambda f: (rank[f.outcome], f.time, f.rule, f.comparison, self.refs(f.left), self.refs(f.right)))
        work.notes.sort(key=lambda n: (n.rule, self.refs(n.refs), n.message))
        self.content = self.build()
        self.sha256 = hashlib.sha256(canonical(self.content)).hexdigest()

    def refs(self, refs):
        return [[self.number[f], r] for f, r in refs]

    def raw(self, sha256, row):
        return self.by_hash[sha256].raw(row)

    def build(self):
        counts = defaultdict(Counter)
        for finding in self.work.findings:
            counts[finding.comparison, finding.kind][finding.outcome] += 1
        matches = [f for f in self.work.findings if f.outcome == MATCH]
        return {
            "format": FORMAT,
            "software": __version__,
            "settings": self.settings,
            "files": [self.describe(s) for s in self.sources],
            "summary": [
                {"comparison": c, "records": k, **{o: found[o] for o in OUTCOMES}}
                for (c, k), found in sorted(counts.items())
            ],
            "independent": any(c == "own_log_against_venue" for c, _ in counts),
            "about": sorted({line for s in self.sources for line in s.about}),
            "not_compared": self.work.not_compared,
            "findings": [self.describe_finding(f) for f in self.work.findings if f.outcome != "match"],
            "matches": [[f.rule, f.comparison, self.refs(f.left), self.refs(f.right)]
                        for f in matches],
            "fee_check": self.fee_check(matches),
            "notes": [{"rule": n.rule, "message": n.message, "records": self.refs(n.refs)} for n in self.work.notes],
            "metrics": {
                "venue_fills": metrics.fill_metrics(self.work.venue),
                "system_fills": metrics.system_fill_metrics(self.work.venue),
                "own_fills": metrics.fill_metrics(self.work.own),
                "orders": metrics.order_metrics(self.work, self.refs),
            },
            "rules": RULES,
        }

    def fee_check(self, matches):
        """How many linked fills had their fee compared. Unchecked ones by reason, with their places in "matches"."""
        verdicts = Counter(f.fee for f in self.work.findings if f.fee)
        places = defaultdict(list)
        for n, f in enumerate(matches):
            if f.fee and f.fee[0] == UNCHECKED:
                places[f.fee[1]].append(n)
        return {
            "equal": verdicts[EQUAL, None], "different": verdicts[DIFFERENT, None],
            "unchecked": [{"reason": reason, "findings": count, "matches": places[reason]}
                          for (state, reason), count in sorted(verdicts.items(), key=str) if state == UNCHECKED],
        }

    def describe(self, source):
        adapter = adapters.ADAPTERS[source.adapter]
        times = [r.time for r in (*source.fills, *source.orders, *source.events)]
        return {
            "number": self.number[source.sha256], "sha256": source.sha256, "bytes": source.size,
            "role": source.role, "venue": source.venue, "adapter": source.adapter, "adapter_version": adapter.VERSION,
            "accounts": sorted({r.account for r in (*source.fills, *source.orders, *source.events)}),
            "instruments": sorted({r.instrument for r in (*source.fills, *source.orders)}),
            "cut_off_at_row": source.cut_off, "contract_checked": adapter.CHECKED, "ignored_fields": source.ignored,
            "records": {"fills": len(source.fills), "orders": len(source.orders), "events": len(source.events)},
            "first_record": show_time(min(times)), "last_record": show_time(max(times)),
            "coverage": {k: {"from": show_time(c.start), "to": show_time(c.end), "basis": c.basis,
                             "accounts": sorted(account for _, account in c.accounts),
                             "instruments": "all" if c.instruments is None else sorted(c.instruments)}
                         for k, c in sorted(source.coverage.items())},
        }

    def describe_finding(self, f):
        return {
            "outcome": f.outcome, "rule": f.rule, "comparison": f.comparison, "records": f.kind,
            "identifier": f.key, "time": show_time(f.time), "message": f.message,
            "differences": [{"field": n, "left": a, "right": b} for n, a, b in f.fields],
            "left": self.evidence(f.left), "right": self.evidence(f.right),
            "candidates": self.evidence(f.candidates), "candidate_count": f.candidate_count,
            "fee": f.fee and {"state": f.fee[0], "reason": f.fee[1]},
        }

    def evidence(self, refs):
        return [{"file": sha, "row": row, "original": self.raw(sha, row)} for sha, row in refs]

    def as_json(self):
        """The saved result. Everything under "content" is hashed; the labels of the files are outside it."""
        return (b'{"content":' + canonical(self.content) + b',"content_sha256":"' + self.sha256.encode()
                + b'","file_names":' + canonical(self.names) + b"}\n")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str).encode()


def verify(data):
    """Does a saved result still have the hash it states?"""
    try:
        saved = json.loads(data)
        return hashlib.sha256(canonical(saved["content"])).hexdigest() == saved["content_sha256"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return False


def analyze(inputs, settings=None):
    """Import the files and compare them. Raises ImportStopped or Question; never returns half a result."""
    # Millions of small objects without cycles: the cycle collector finds nothing and costs seconds.
    collecting = gc.isenabled()
    gc.disable()
    try:
        return _analyze(inputs, settings)
    finally:
        if collecting:
            gc.enable()


def _analyze(inputs, settings):
    settings = read_settings(settings)
    unique = {i.sha256: i for i in reversed(list(inputs))}
    if not unique:
        raise ImportStopped("no_files", "No file was given.")
    unknown = sorted(settings["files"].keys() - unique.keys())
    if unknown:
        raise ImportStopped("settings", f"There are settings for a file that was not given: {str(unknown[0])[:64]}.")
    sources = []
    for sha256, item in unique.items():
        own = settings["files"].get(sha256, {})
        try:
            source = adapters.read(item.data, sha256, own.get("ignore_fields", ()), own.get("ordinary_types", ()), own.get("mapping"))
        except ImportStopped as problem:
            problem.details = {**problem.details, "file": sha256}
            raise
        sources.append(source)
    sources.sort(key=lambda s: (s.role != VENUE_FILE, s.adapter, s.sha256))
    name_the_venue(sources)
    name_the_accounts(sources, settings)
    name_the_orders(sources)
    name_the_instruments(sources, settings["instruments"])
    for source in sources:  # only now, because a scope names accounts and instruments as the result does
        try:
            state_period(source, settings["files"].get(source.sha256, {}), sources)
        except ImportStopped as problem:
            problem.details = {**problem.details, "file": source.sha256}
            raise
    work = Reconciliation(sources, settings["time_tolerance_ms"] * 1_000_000).run()
    check_nothing_was_lost(work)
    return Analysis(sources, settings, work)


def read_settings(given):
    if given is not None and not isinstance(given, dict):
        raise ImportStopped("settings", "The settings must be a JSON object.")
    settings = {**DEFAULTS, **(given or {})}
    unknown = sorted(settings.keys() - DEFAULTS.keys())
    tolerance = settings["time_tolerance_ms"]
    problem = (
        f"Unknown setting {unknown[0]!r}." if unknown
        else "time_tolerance_ms must be a whole number from 0 to 3600000."
        if type(tolerance) is not int or not 0 <= tolerance <= 3_600_000
        else "account must be a text." if not isinstance(settings["account"], str) or not settings["account"]
        else "instruments must map own names to venue names." if not isinstance(settings["instruments"], dict)
        or not all(isinstance(v, str) for v in settings["instruments"].values())
        else "accounts must hold the files it was answered for, and names."
        if not isinstance(settings["accounts"], dict) or settings["accounts"].keys() - {"files", "names"}
        or not isinstance(settings["accounts"].get("names", {}), dict)
        else "files must map a file hash to its settings." if not isinstance(settings["files"], dict)
        or any(not isinstance(v, dict) or v.keys() - FILE_SETTINGS for v in settings["files"].values())
        else None
    )
    if problem:
        raise ImportStopped("settings", problem)
    files = {}
    for sha256, own in settings["files"].items():
        lists = {name: own.get(name, []) for name in ("ignore_fields", "ordinary_types")}
        for name, value in lists.items():
            if not isinstance(value, (list, tuple)) or not all(isinstance(n, str) for n in value):
                raise ImportStopped("settings", f"{name} must be a list of texts.")
        if not all(isinstance(own.get(k, ""), str) for k in ("complete_from", "complete_to")):
            raise ImportStopped("settings", "A complete period must be written as text.")
        if "complete_scope" in own and not is_scope(own["complete_scope"]):
            raise ImportStopped("settings", "complete_scope needs records (a list of fill and order), accounts (in_file or a list of "
                                "names) and instruments (all or a list of names).")
        if "mapping" in own and (problem := mapping.check(own["mapping"])):
            raise ImportStopped("settings", problem)
        files[sha256] = {**{k: v for k, v in own.items() if k not in lists}, **{k: sorted(set(v)) for k, v in lists.items() if v}}
    files = {sha256: own for sha256, own in files.items() if own}
    return {**settings, "instruments": dict(settings["instruments"]), "files": files}


def is_scope(value):
    def names(entry):
        return isinstance(entry, (list, tuple)) and all(isinstance(n, str) for n in entry)

    return (
        isinstance(value, dict) and SCOPE <= value.keys() <= SCOPE | {"files"}
        and names(value["records"]) and set(value["records"]) <= {"fill", "order"} and names(value.get("files", []))
        and (value["accounts"] == "in_file" or names(value["accounts"]))
        and (value["instruments"] == "all" or names(value["instruments"]))
    )


def state_period(source, own, sources):
    """Only the user knows for which period, records, accounts and instruments a file is complete.

    What is not stated stays unknown and proves nothing: a date alone does not say whether a file was filtered.
    """
    start, end, scope = own.get("complete_from"), own.get("complete_to"), own.get("complete_scope")
    if start is None and end is None and scope is None:
        return
    if start is None or end is None:
        raise ImportStopped("settings", "A complete period needs a start and an end.")
    if source.cut_off:
        raise ImportStopped("cut_off", "The venue cut this file off, so it cannot be complete. Export shorter periods instead.")
    start, end = (utc_text(t, "Complete period", zone_required=True) for t in (start, end))
    if start >= end:
        raise ImportStopped("settings", "The complete period ends before it starts.")
    if scope is None:
        source.notes.append(("D11", "A complete period was stated without saying for which records, accounts and instruments. It proves "
                             "no absence until that is stated too.", (source.first_row,)))
        return
    # Neutral names of accounts are given anew when the files change, so a list of them holds for these files only.
    if scope["accounts"] != "in_file" and any(map(is_private, sources)) and sorted(scope.get("files", ())) != sorted(s.sha256 for s in sources):
        source.notes.append(("D11", "The stated complete period names accounts, and the files have changed since. The same neutral name can "
                             "now mean another account, so it proves no absence until it is stated again.", (source.first_row,)))
        return
    accounts = {(r.venue, r.account) for r in records(source)}
    if scope["accounts"] != "in_file":
        accounts = {(venue, name) for venue, name in accounts if name in scope["accounts"]}
    instruments = None if scope["instruments"] == "all" else frozenset(scope["instruments"])
    for kind, found in (("fill", source.fills), ("order", source.orders)):
        if kind not in scope["records"]:
            continue
        if not found:
            raise ImportStopped("settings", f"The file is stated to be complete for {kind}s, but it holds none.")
        begin, basis = start, "Stated by the user."
        if source.row_limit and len(found) >= source.row_limit:
            begin = max(start, min(r.time for r in found))
            basis = "Stated by the user, shortened to the oldest row because the list reached the venue's row limit."
        if begin < end:
            source.coverage[kind] = Coverage(begin, end, basis, accounts, instruments)


def name_the_venue(sources):
    """An own log that does not name the venue means the only venue that was loaded."""
    venues = sorted({s.venue for s in sources if s.role == VENUE_FILE})
    for source in sources:
        if source.role != OWN_LOG:
            continue
        for record in (*source.fills, *source.orders, *source.events):
            if record.venue is None:
                if len(venues) > 1:
                    raise Question("which_venue", "The own log does not name the venue, but files of several "
                                   "venues were loaded. Compare one venue at a time or add the column venue.",
                                   venues=venues, file=source.sha256)
                record.venue = venues[0] if venues else "not stated"


def name_the_instruments(sources, answers):
    """Never guess that two names mean the same instrument: ask, and suggest from shared identifiers."""
    venue_names, seen_by_id = defaultdict(set), {}
    for source in sources:
        if source.role == VENUE_FILE:
            for record in (*source.fills, *source.orders):
                venue_names[record.venue].add(record.instrument)
                seen_by_id[record.venue, "order", record.order_id] = record.instrument
                if getattr(record, "trade_id", None):
                    seen_by_id[record.venue, "trade", record.trade_id] = record.instrument
    open_names, suggestions = set(), defaultdict(Counter)
    for source in sources:
        if source.role != OWN_LOG:
            continue
        for record in (*source.fills, *source.orders, *source.events):
            name = record.instrument
            if name is None:  # only events may leave it out
                continue
            if name in answers:
                record.instrument = answers[name]
            elif venue_names[record.venue] and name not in venue_names[record.venue]:
                open_names.add((record.venue, name))
                same = seen_by_id.get((record.venue, "trade", getattr(record, "trade_id", None) or "")) \
                    or seen_by_id.get((record.venue, "order", record.order_id or ""))
                if same:
                    suggestions[name][same] += 1
    if open_names:
        names = [{"name": name, "choices": sorted(venue_names[venue])[:500],
                  "suggestion": min(suggestions[name], key=lambda n: (-suggestions[name][n], n)) if suggestions[name] else None}
                 for venue, name in sorted(open_names)[:200]]
        raise Question("which_instrument", "The own log uses instrument names that the venue's file does not have. "
                       "Which venue instrument does each one mean?", instruments=names)


def check_nothing_was_lost(work):
    """Every fill must be in exactly one fill finding, or be a removed copy. Otherwise give no result."""
    if not (work.own.fills and work.venue.fills):
        return
    seen = Counter(ref for f in work.findings if f.kind == "fill" for ref in (*f.left, *f.right))
    expected = {f.ref for side in (work.own, work.venue) for f in side.fills}
    if seen.keys() != expected or any(n != 1 for n in seen.values()):
        raise RuntimeError("Internal check failed: a fill was lost or counted twice. No result is given.")
