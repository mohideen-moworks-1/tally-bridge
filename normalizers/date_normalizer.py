"""
Date normalization for Tally-to-Zoho conversion.

Handles all common Tally date formats and converts to Zoho's expected DD/MM/YYYY format.
"""

import re
from datetime import datetime
from typing import Optional, Tuple

# Zoho Books expects dates in this format
ZOHO_DATE_FORMAT = "%d/%m/%Y"

# Month abbreviation and full name mappings (case-insensitive)
_MONTH_ABBR = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

_MONTH_FULL = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}


def _parse_month(month_str: str) -> Optional[int]:
    """Resolve a month string (abbreviation or full name) to an integer 1-12."""
    key = month_str.strip().lower().rstrip(".")
    if key in _MONTH_ABBR:
        return _MONTH_ABBR[key]
    if key in _MONTH_FULL:
        return _MONTH_FULL[key]
    return None


def _resolve_two_digit_year(yy: int) -> int:
    """Convert a 2-digit year to 4-digit. 00-49 -> 2000-2049, 50-99 -> 1950-1999."""
    if yy < 50:
        return 2000 + yy
    return 1900 + yy


def _safe_date(year: int, month: int, day: int) -> Optional[datetime]:
    """Construct a datetime, returning None if the values are invalid."""
    try:
        return datetime(year, month, day)
    except (ValueError, OverflowError):
        return None


def normalize_date(value: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Parse a date string from Tally data and return it in Zoho DD/MM/YYYY format.

    Supported Tally formats:
        - YYYYMMDD        (Tally XML compact format, e.g. "20240401")
        - DD-MMM-YY       (e.g. "01-Apr-24")
        - DD-MMM-YYYY     (e.g. "01-Apr-2024")
        - D-MMM-YY        (e.g. "1-Apr-24")
        - D-MMM-YYYY      (e.g. "1-Apr-2024")
        - DD/MM/YYYY      (e.g. "01/04/2024")
        - MM/DD/YYYY      (e.g. "04/01/2024" -- ambiguous, tried as DD/MM first)
        - YYYY-MM-DD      (ISO format, e.g. "2024-04-01")
        - DD-MM-YYYY      (e.g. "01-04-2024")
        - DD MM YYYY      (space-separated)
        - DD MMMM YYYY    (e.g. "01 April 2024")
        - D MMMM YYYY     (e.g. "1 April 2024")

    Returns:
        (date_string, warning) where date_string is DD/MM/YYYY or None,
        and warning is a message string or None.
    """
    if value is None:
        return None, "Date is None"

    raw = str(value).strip()
    if not raw:
        return None, "Date is empty"

    dt = None

    # ── 1. YYYYMMDD (Tally XML compact) ──────────────────────────────────────
    if re.fullmatch(r"\d{8}", raw):
        year = int(raw[:4])
        month = int(raw[4:6])
        day = int(raw[6:8])
        dt = _safe_date(year, month, day)
        if dt:
            return dt.strftime(ZOHO_DATE_FORMAT), None
        return None, f"Invalid Tally XML date: '{raw}'"

    # ── 2. DD-MMM-YY or DD-MMM-YYYY (with optional leading zero) ─────────────
    m = re.fullmatch(r"(\d{1,2})[-\s]([A-Za-z]{3,9})[-\s](\d{2,4})", raw)
    if m:
        day = int(m.group(1))
        month = _parse_month(m.group(2))
        year_raw = int(m.group(3))
        if month is not None:
            year = year_raw if year_raw >= 100 else _resolve_two_digit_year(year_raw)
            dt = _safe_date(year, month, day)
            if dt:
                return dt.strftime(ZOHO_DATE_FORMAT), None
            return None, f"Invalid date components in '{raw}': day={day}, month={month}, year={year}"

    # ── 3. YYYY-MM-DD (ISO format) ───────────────────────────────────────────
    m = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", raw)
    if m:
        year = int(m.group(1))
        month = int(m.group(2))
        day = int(m.group(3))
        if 1 <= month <= 12 and 1 <= day <= 31:
            dt = _safe_date(year, month, day)
            if dt:
                return dt.strftime(ZOHO_DATE_FORMAT), None

    # ── 4. DD/MM/YYYY or DD-MM-YYYY ──────────────────────────────────────────
    # Also handles MM/DD/YYYY (ambiguous). We prefer DD/MM/YYYY as that is the
    # Indian convention used by Tally. If day > 12, it's unambiguously DD/MM.
    # If month > 12, it must be MM/DD (American-style data in Tally export).
    m = re.fullmatch(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", raw)
    if m:
        a = int(m.group(1))
        b = int(m.group(2))
        year = int(m.group(3))

        # Try DD/MM/YYYY first (Indian convention)
        if 1 <= a <= 31 and 1 <= b <= 12:
            dt = _safe_date(year, b, a)
            if dt:
                return dt.strftime(ZOHO_DATE_FORMAT), None

        # Fall back to MM/DD/YYYY
        if 1 <= a <= 12 and 1 <= b <= 31:
            dt = _safe_date(year, a, b)
            if dt:
                return dt.strftime(ZOHO_DATE_FORMAT), None

        return None, f"Cannot resolve ambiguous date '{raw}'"

    # ── 5. DD/MM/YY or DD-MM-YY (2-digit year) ──────────────────────────────
    m = re.fullmatch(r"(\d{1,2})[-/](\d{1,2})[-/](\d{2})", raw)
    if m:
        a = int(m.group(1))
        b = int(m.group(2))
        year = _resolve_two_digit_year(int(m.group(3)))

        if 1 <= a <= 31 and 1 <= b <= 12:
            dt = _safe_date(year, b, a)
            if dt:
                return dt.strftime(ZOHO_DATE_FORMAT), None

        if 1 <= a <= 12 and 1 <= b <= 31:
            dt = _safe_date(year, a, b)
            if dt:
                return dt.strftime(ZOHO_DATE_FORMAT), None

        return None, f"Cannot resolve ambiguous date '{raw}'"

    # ── 6. strptime fallback for additional edge cases ───────────────────────
    fallback_formats = [
        "%d %B %Y",    # "01 April 2024"
        "%d %b %Y",    # "01 Apr 2024"
        "%B %d, %Y",   # "April 01, 2024"
        "%b %d, %Y",   # "Apr 01, 2024"
        "%d.%m.%Y",    # "01.04.2024"
        "%d.%m.%y",    # "01.04.24"
    ]
    for fmt in fallback_formats:
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.strftime(ZOHO_DATE_FORMAT), None
        except ValueError:
            continue

    return None, f"Unparseable date format: '{raw}'"
