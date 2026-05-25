"""Parse and validate booking dates — fixes wrong years from the LLM."""

from __future__ import annotations

import re
from contextvars import ContextVar
from datetime import date, datetime, timedelta

# Set in graph.chat() before the agent runs; tools read this to correct bad LLM years.
_user_date_hints: ContextVar[dict[str, str] | None] = ContextVar("_user_date_hints", default=None)

_DATE_DMY = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
_DATE_YMD = re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b")


def today() -> date:
    return datetime.now().date()


def _to_iso(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def parse_iso_date(text: str) -> str | None:
    """Normalize a single date string to YYYY-MM-DD, or None."""
    text = text.strip()
    if not text:
        return None

    m = _DATE_YMD.search(text)
    if m:
        return _to_iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    m = _DATE_DMY.search(text)
    if m:
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return _to_iso(year, month, day)

    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def extract_dates_from_message(text: str) -> list[str]:
    """All dates found in user text, in order, as YYYY-MM-DD."""
    found: list[str] = []
    for pattern in (_DATE_DMY, _DATE_YMD):
        for match in pattern.finditer(text):
            if pattern is _DATE_DMY:
                iso = _to_iso(int(match.group(3)), int(match.group(2)), int(match.group(1)))
            else:
                iso = _to_iso(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            if iso and iso not in found:
                found.append(iso)
    return found


def date_range_from_message(text: str) -> dict[str, str] | None:
    """
    check_in / check_out from user message.
    One date -> one night (check_out = check_in + 1 day).
    Two+ dates -> first and second as range.
    """
    dates = extract_dates_from_message(text)
    if not dates:
        return None

    check_in = dates[0]
    if len(dates) >= 2:
        check_out = dates[1]
    else:
        d = datetime.strptime(check_in, "%Y-%m-%d").date()
        check_out = (d + timedelta(days=1)).isoformat()

    if check_out <= check_in:
        d = datetime.strptime(check_in, "%Y-%m-%d").date()
        check_out = (d + timedelta(days=1)).isoformat()

    return {"check_in": check_in, "check_out": check_out}


def set_user_date_hints(hints: dict[str, str] | None) -> None:
    _user_date_hints.set(hints)


def get_user_date_hints() -> dict[str, str] | None:
    return _user_date_hints.get()


def build_date_context_for_user(user_message: str) -> str:
    """Extra system text: today's date + parsed dates from this message."""
    t = today()
    lines = [
        "",
        f"Today's date is {t.isoformat()} (current year is {t.year}).",
        "When the user gives a date, use their exact year — never replace it with 2024 or another old year.",
        "Pass dates to tools as YYYY-MM-DD only.",
    ]

    hints = date_range_from_message(user_message)
    if hints:
        lines.append(
            f"For this message you MUST call availability/booking tools with "
            f"check_in={hints['check_in']} and check_out={hints['check_out']} "
            f"(do not change the year or day)."
        )
    return "\n".join(lines)


def apply_user_date_hints(check_in: str, check_out: str) -> tuple[str, str]:
    """If the user gave dates in this message, tools must use those exactly."""
    hints = get_user_date_hints()
    if hints:
        return hints["check_in"], hints["check_out"]
    return check_in, check_out


def normalize_tool_dates(check_in: str, check_out: str) -> tuple[str, str, str | None]:
    """
    Parse tool args, apply user hints, ensure check_out > check_in.
    Returns (check_in, check_out, error_message).
    """
    check_in = (check_in or "").strip()
    check_out = (check_out or "").strip()

    ci_iso = parse_iso_date(check_in) or check_in
    co_iso = parse_iso_date(check_out) if check_out else None

    if not parse_iso_date(ci_iso):
        return check_in, check_out, "check_in must be a valid date in YYYY-MM-DD format."

    check_in = ci_iso
    if co_iso:
        check_out = co_iso
    else:
        d = datetime.strptime(check_in, "%Y-%m-%d").date()
        check_out = (d + timedelta(days=1)).isoformat()

    check_in, check_out = apply_user_date_hints(check_in, check_out)

    try:
        ci = datetime.strptime(check_in, "%Y-%m-%d").date()
        co = datetime.strptime(check_out, "%Y-%m-%d").date()
    except ValueError:
        return check_in, check_out, "Dates must be valid YYYY-MM-DD values."

    if co <= ci:
        check_out = (ci + timedelta(days=1)).isoformat()
        co = datetime.strptime(check_out, "%Y-%m-%d").date()

    t = today()
    if ci.year < t.year - 1:
        return (
            check_in,
            check_out,
            f"The year {ci.year} is too far in the past. Today is {t.isoformat()} — "
            "use the year the user asked for.",
        )

    return check_in, check_out, None
