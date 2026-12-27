"""Checks every adapter shares."""
from ..errors import ImportStopped, Question


def check_fields(present, required, known, ignored):
    """Stop at a missing or unknown field. The user may answer that an unknown one is to be ignored."""
    missing = sorted(required - present)
    if missing:
        raise ImportStopped("missing_field", f"The field {missing[0]!r} is missing.", fields=missing)
    unknown = sorted(present - known - ignored)
    if unknown:
        names = ", ".join(repr(name[:60]) for name in unknown[:10])
        raise Question(
            "unknown_field",
            f"The file has fields this adapter does not know: {names}. "
            "Check what they mean before you choose to ignore them.",
            fields=unknown,
        )
    return sorted(present & ignored - known)


def one_of(value, table, what, where):
    try:
        return table[value]
    except (KeyError, TypeError):
        raise Question(
            f"unknown_{what}", f"{where}: the {what} {str(value)[:60]!r} is not known to this adapter."
        ) from None


def positive(value, what, where):
    if value is not None and value <= 0:
        raise ImportStopped("not_positive", f"{where}: the {what} must be greater than zero.")
    return value


def not_negative(value, where):
    """Zero is a real price: an outcome market can settle worthless (seen in Hyperliquid's records)."""
    if value < 0:
        raise ImportStopped("not_positive", f"{where}: the price is negative.")
    return value


def present(value, what, where):
    if value is None or value == "":
        raise ImportStopped("missing_value", f"{where}: the {what} is empty.")
    return value
