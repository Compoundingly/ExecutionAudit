"""Accounts and orders get neutral names before anything is compared, if a file holds private identifiers.

After this step no record carries an original account, order or client identifier, so no finding, message
or metric can show one. Original rows shown as evidence are cleaned in the same way.
"""
from collections import Counter, defaultdict

from . import adapters
from .errors import Question
from .model import OWN_LOG

NOT_NAMED = "not named"
ELSEWHERE = "not in the file"


def records(source):
    return (*source.fills, *source.orders, *source.events)


def is_private(source):
    return bool(getattr(adapters.ADAPTERS[source.adapter], "PRIVATE", ()))


def name_the_accounts(sources, settings):
    """A file that names no account belongs to the account of the settings, unless a file holds several."""
    private = [s for s in sources if is_private(s)]
    if not private:
        for source in sources:
            for record in records(source):
                record.account = record.account or settings["account"]
        return
    labels = in_order_of_time((r.account, r.time) for s in private for r in s.fills)
    labels = {account: f"account {letters(n)}" for account, n in labels.items()}
    hints = shared_identifiers(private, labels)
    for source in private:
        for record in source.fills:
            record.account = labels[record.account]
    venue = private[0].venue
    own_names = in_order_of_time((r.account, r.time) for s in sources if s.role == OWN_LOG for r in records(s) if r.account)
    by_id = defaultdict(set)
    for (_, subaccount), label in labels.items():
        by_id[subaccount].add(label)
    everything = sorted(s.sha256 for s in sources)
    answers = settings["accounts"].get("names", {}) if settings["accounts"].get("files") == everything else {}
    choices, open_names = sorted(labels.values(), key=lambda n: (len(n), n)), {}
    for source in sources:
        if source in private:
            continue
        for record in records(source):
            other = f"log account {own_names[record.account]}" if record.account else settings["account"]
            if record.venue != venue:
                record.account = other
                continue
            key = other if record.account else NOT_NAMED if source.role == OWN_LOG else f"file {source.sha256}"
            same = by_id.get(record.account, ())
            answer = answers.get(key)
            if len(same) == 1:
                found = min(same)
            elif record.account is None and len(choices) == 1:
                found = choices[0]
            elif answer in choices or answer == ELSEWHERE:
                found = other if answer == ELSEWHERE else answer
            else:
                entry = open_names.setdefault(key, {"name": key, "file": source.sha256, "row": record.row, "hints": Counter()})
                for kind, name in (("trade", getattr(record, "trade_id", None)), ("order", record.order_id)):
                    if (kind, name) in hints:
                        entry["hints"][hints[kind, name]] += 1
                continue
            record.account = found
    if open_names:
        raise Question(
            "which_account", "The Backpack export holds other account identifiers than the other files, or several accounts. "
            "Which account does each one mean?", files=everything,
            accounts=[{"name": e["name"], "file": e["file"], "row": e["row"], "choices": [*choices, ELSEWHERE],
                       "suggestion": min(e["hints"], key=lambda n: (-e["hints"][n], n)) if e["hints"] else None}
                      for e in list(open_names.values())[:100]])


def shared_identifiers(private, labels):
    found = {}
    for source in private:
        for fill in source.fills:
            for kind, name in (("trade", fill.trade_id), ("order", fill.order_id)):
                if name:
                    found[kind, name] = labels[fill.account]
    return found


def name_the_orders(sources):
    """Neutral names in the order of time, the same for the same files in any order."""
    if not any(map(is_private, sources)):
        return
    names = {}
    for kind, field, word in (("order", "order_id", "order"), ("client", "client_id", "client order")):
        numbers = in_order_of_time((getattr(r, field), r.time) for s in sources for r in records(s) if getattr(r, field))
        names[kind] = {name: f"{word} {n}" for name, n in numbers.items()}
        for source in sources:
            for record in records(source):
                if getattr(record, field):
                    setattr(record, field, names[kind][getattr(record, field)])
    for source in sources:
        source.view = View(source, names)


class View:
    """An original row without what identifies an account or an order."""

    def __init__(self, source, names):
        adapter = adapters.ADAPTERS[source.adapter]
        self.names, self.identifiers = names, adapter.IDENTIFIERS
        self.hidden = {"account", *getattr(adapter, "PRIVATE", ()), *source.ignored}
        if source.columns:
            self.identifiers = {name: adapter.IDENTIFIERS[f] for name, f in source.columns.items() if f in adapter.IDENTIFIERS}
            self.hidden = {*source.ignored, *(name for name, f in source.columns.items() if f == "account")}
        self.accounts = {r.row: r.account for r in records(source)}

    def __call__(self, entry, row):
        return {**self.clean(entry), "account": self.accounts.get(row)}

    def clean(self, entry):
        return {name: self.cell(name, value) for name, value in entry.items() if name not in self.hidden}

    def cell(self, name, value):
        if isinstance(value, dict):
            return self.clean(value)
        if name not in self.identifiers or value in (None, ""):
            return value
        return self.names[self.identifiers[name]].get(str(value).strip(), "left out")


def in_order_of_time(pairs):
    """Number each name by its first time. Equal times are ordered by the name itself."""
    first = {}
    for name, time in pairs:
        if name not in first or time < first[name]:
            first[name] = time
    return {name: n for n, name in enumerate(sorted(first, key=lambda name: (first[name], name)), 1)}


def letters(number):
    text = ""
    while number:
        number, rest = divmod(number - 1, 26)
        text = chr(65 + rest) + text
    return text
