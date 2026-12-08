from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any

from openpyxl.utils.datetime import from_excel


MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}


def normalize_date(value: Any, *, default_year: int | None = None) -> str | None:
    """Convert Excel dates and common text dates to an ISO date string."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (int, float)) and value > 0:
        try:
            converted = from_excel(value)
            return converted.date().isoformat() if isinstance(converted, datetime) else converted.isoformat()
        except (ValueError, OverflowError, TypeError):
            pass

    text = " ".join(str(value).split())
    if not text:
        return None
    year = default_year or date.today().year
    # Excel files may contain ordinal dates such as 15th Dec 26.
    text = re.sub(r"(?i)\b(\d{1,2})(st|nd|rd|th)\b", r"\1", text)
    compact = re.fullmatch(r"(\d{1,2})[\s\-/]([A-Za-z]{3,9})(?:[\s\-/](\d{2,4}))?", text)
    if compact:
        day, month_name, parsed_year = compact.groups()
        month = MONTHS.get(month_name.lower()[:4].rstrip("t")) or MONTHS.get(month_name.lower()[:3])
        if month:
            final_year = int(parsed_year) if parsed_year else year
            if final_year < 100:
                final_year += 2000
            return date(final_year, month, int(day)).isoformat()

    # Dotted dates are day-first, matching the deployment spreadsheets.
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d.%m.%y", "%m/%d/%Y", "%Y/%m/%d", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Unsupported date value: {text}")

