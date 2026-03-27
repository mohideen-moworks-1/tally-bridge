"""
Amount normalization for Tally-to-Zoho conversion.

Handles Indian number formatting (lakh/crore grouping), Dr/Cr suffixes,
parenthesized negatives, currency symbol stripping, and journal debit/credit splitting.
"""

import re
from typing import Optional, Tuple

# Currency symbols and prefixes to strip before parsing
_CURRENCY_SYMBOLS = [
    "\u20b9",   # ₹ (Indian Rupee)
    "$",
    "\u00a3",   # £ (British Pound)
    "\u20ac",   # € (Euro)
    "\u00a5",   # ¥ (Yen/Yuan)
    "AED",
    "SAR",
    "INR",
    "USD",
    "GBP",
    "EUR",
    "JPY",
    "CAD",
    "AUD",
    "SGD",
    "MYR",
    "QAR",
    "OMR",
    "BHD",
    "KWD",
    "Rs.",
    "Rs",
    "Re.",
    "Re",
]

# Sort by length descending so longer prefixes match first (e.g. "AED" before "A")
_CURRENCY_SYMBOLS_SORTED = sorted(_CURRENCY_SYMBOLS, key=len, reverse=True)


def _strip_currency(text: str) -> str:
    """Remove currency symbols and codes from the string."""
    result = text.strip()
    for sym in _CURRENCY_SYMBOLS_SORTED:
        # Case-insensitive removal at start or end
        if result.upper().startswith(sym.upper()):
            result = result[len(sym):].strip()
        if result.upper().endswith(sym.upper()):
            result = result[: -len(sym)].strip()
    return result


def _parse_indian_number(text: str) -> Optional[float]:
    """
    Parse a number that may use Indian grouping (lakh/crore).

    Indian format uses commas after the first three digits from the right,
    then every two digits: 1,23,456.78 or 12,34,56,789.00

    Also handles standard Western grouping: 1,234,567.89
    """
    cleaned = text.strip()
    if not cleaned:
        return None

    # Remove all commas -- both Indian and Western grouping
    cleaned = cleaned.replace(",", "")

    # Remove spaces used as thousands separators
    cleaned = cleaned.replace(" ", "")

    try:
        return float(cleaned)
    except ValueError:
        return None


def normalize_amount(
    value, is_debit_column: bool = False
) -> Tuple[float, Optional[str]]:
    """
    Normalize a Tally amount value to a Python float.

    Handles:
        - Indian number format: "1,23,456.78" -> 123456.78
        - Dr/Cr suffix: "5000 Dr" -> positive, "3000 Cr" -> negative
        - Parenthesized negatives: "(5000)" -> -5000.0
        - Currency symbols: "Rs. 1,000" -> 1000.0, "$500" -> 500.0
        - Blank/empty/None -> 0.0
        - Tally XML sign convention: negative amounts represent debits in most contexts

    Args:
        value: The raw amount value (str, int, float, or None).
        is_debit_column: If True, the value comes from a dedicated Debit column
                         and should be returned as positive (absolute value).

    Returns:
        (amount_float, warning_or_none)
    """
    # Handle None, NaN, empty
    if value is None:
        return 0.0, None

    if isinstance(value, (int, float)):
        # Check for NaN
        if value != value:  # NaN check
            return 0.0, None
        result = float(value)
        if is_debit_column:
            result = abs(result)
        return result, None

    text = str(value).strip()
    if not text or text.lower() in ("", "-", "nan", "none", "null", "n/a"):
        return 0.0, None

    # Strip currency symbols
    text = _strip_currency(text)

    # Detect Dr/Cr suffix
    dr_cr_sign = None
    dr_match = re.search(r"\s*(Dr\.?|DR\.?)\s*$", text)
    cr_match = re.search(r"\s*(Cr\.?|CR\.?)\s*$", text)
    if dr_match:
        text = text[: dr_match.start()].strip()
        dr_cr_sign = 1.0  # Debit = positive
    elif cr_match:
        text = text[: cr_match.start()].strip()
        dr_cr_sign = -1.0  # Credit = negative

    # Detect parenthesized negative: "(5,000.00)" -> negative
    is_parenthesized = False
    paren_match = re.fullmatch(r"\(([^)]+)\)", text)
    if paren_match:
        text = paren_match.group(1).strip()
        is_parenthesized = True

    # Detect leading minus
    is_negative = False
    if text.startswith("-"):
        is_negative = True
        text = text[1:].strip()

    # Strip currency again in case it was after the sign
    text = _strip_currency(text)

    # Parse the numeric part
    parsed = _parse_indian_number(text)
    if parsed is None:
        return 0.0, f"Cannot parse amount: '{value}'"

    result = parsed

    # Apply sign
    if is_negative:
        result = -result
    if is_parenthesized:
        result = -abs(result)
    if dr_cr_sign is not None:
        result = abs(result) * dr_cr_sign

    if is_debit_column:
        result = abs(result)

    return result, None


def normalize_dr_cr(
    debit_val, credit_val
) -> Tuple[float, float, Optional[str]]:
    """
    Normalize separate Debit and Credit column values for journal entries.

    In Tally exports, journal entries often have separate Debit and Credit columns
    where one is populated and the other is blank/zero.

    Args:
        debit_val: Raw value from the Debit column.
        credit_val: Raw value from the Credit column.

    Returns:
        (debit_float, credit_float, warning_or_none)
        Both values are returned as non-negative floats.
    """
    warnings = []

    debit, dw = normalize_amount(debit_val, is_debit_column=True)
    if dw:
        warnings.append(f"Debit: {dw}")

    credit, cw = normalize_amount(credit_val, is_debit_column=True)
    if cw:
        warnings.append(f"Credit: {cw}")

    # Ensure non-negative
    debit = abs(debit)
    credit = abs(credit)

    # If both debit and credit have values, that is unusual but we keep them as-is
    # and issue a warning
    if debit > 0 and credit > 0:
        warnings.append(
            f"Both Debit ({debit}) and Credit ({credit}) have values in same row"
        )

    warning = "; ".join(warnings) if warnings else None
    return debit, credit, warning
