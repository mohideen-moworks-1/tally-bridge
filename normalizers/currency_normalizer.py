"""
Currency normalization for Tally-to-Zoho conversion.

Maps Tally currency names and symbols to ISO 4217 codes,
and parses exchange rate strings to floats.
"""

import re
from typing import Optional

# Mapping from Tally currency names, symbols, and common variations to ISO 4217 codes.
# Tally stores currency as descriptive names or symbols in different export formats.
_CURRENCY_MAP = {
    # Indian Rupee
    "\u20b9": "INR",        # ₹
    "rs": "INR",
    "rs.": "INR",
    "re": "INR",
    "re.": "INR",
    "inr": "INR",
    "indian rupee": "INR",
    "indian rupees": "INR",
    "rupee": "INR",
    "rupees": "INR",

    # US Dollar
    "$": "USD",
    "usd": "USD",
    "us dollar": "USD",
    "us dollars": "USD",
    "dollar": "USD",
    "dollars": "USD",

    # UAE Dirham
    "aed": "AED",
    "uae dirham": "AED",
    "dirham": "AED",
    "dirhams": "AED",

    # Saudi Riyal
    "sar": "SAR",
    "saudi riyal": "SAR",
    "riyal": "SAR",
    "riyals": "SAR",

    # British Pound
    "\u00a3": "GBP",        # £
    "gbp": "GBP",
    "british pound": "GBP",
    "pound sterling": "GBP",
    "pound": "GBP",
    "pounds": "GBP",

    # Euro
    "\u20ac": "EUR",        # €
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",

    # Japanese Yen
    "\u00a5": "JPY",        # ¥
    "jpy": "JPY",
    "yen": "JPY",
    "japanese yen": "JPY",

    # Chinese Yuan
    "cny": "CNY",
    "rmb": "CNY",
    "yuan": "CNY",
    "chinese yuan": "CNY",

    # Canadian Dollar
    "cad": "CAD",
    "canadian dollar": "CAD",
    "canadian dollars": "CAD",
    "c$": "CAD",

    # Australian Dollar
    "aud": "AUD",
    "australian dollar": "AUD",
    "australian dollars": "AUD",
    "a$": "AUD",

    # Singapore Dollar
    "sgd": "SGD",
    "singapore dollar": "SGD",
    "singapore dollars": "SGD",
    "s$": "SGD",

    # Malaysian Ringgit
    "myr": "MYR",
    "ringgit": "MYR",
    "malaysian ringgit": "MYR",
    "rm": "MYR",

    # Qatari Riyal
    "qar": "QAR",
    "qatari riyal": "QAR",

    # Omani Rial
    "omr": "OMR",
    "omani rial": "OMR",

    # Bahraini Dinar
    "bhd": "BHD",
    "bahraini dinar": "BHD",

    # Kuwaiti Dinar
    "kwd": "KWD",
    "kuwaiti dinar": "KWD",

    # Swiss Franc
    "chf": "CHF",
    "swiss franc": "CHF",
    "franc": "CHF",

    # South African Rand
    "zar": "ZAR",
    "rand": "ZAR",
    "south african rand": "ZAR",

    # Thai Baht
    "thb": "THB",
    "baht": "THB",
    "thai baht": "THB",

    # Hong Kong Dollar
    "hkd": "HKD",
    "hong kong dollar": "HKD",
    "hk$": "HKD",

    # New Zealand Dollar
    "nzd": "NZD",
    "new zealand dollar": "NZD",
    "nz$": "NZD",

    # Bangladesh Taka
    "bdt": "BDT",
    "taka": "BDT",
    "bangladeshi taka": "BDT",

    # Sri Lankan Rupee
    "lkr": "LKR",
    "sri lankan rupee": "LKR",

    # Nepalese Rupee
    "npr": "NPR",
    "nepalese rupee": "NPR",

    # Pakistani Rupee
    "pkr": "PKR",
    "pakistani rupee": "PKR",
}


def normalize_currency_code(value: str) -> str:
    """
    Map a Tally currency name or symbol to an ISO 4217 currency code.

    Args:
        value: Currency string from Tally data (e.g. "₹", "Rs", "INR",
               "US Dollar", "AED", "$").

    Returns:
        ISO 4217 currency code (e.g. "INR", "USD", "AED").
        Returns the original value stripped and uppercased if no mapping is found,
        on the assumption that it may already be an ISO code.
    """
    if not value:
        return ""

    text = str(value).strip()
    if not text:
        return ""

    # Try exact lookup (case-insensitive)
    lookup_key = text.lower()
    if lookup_key in _CURRENCY_MAP:
        return _CURRENCY_MAP[lookup_key]

    # Try without trailing periods
    stripped = lookup_key.rstrip(".")
    if stripped in _CURRENCY_MAP:
        return _CURRENCY_MAP[stripped]

    # If the value is already a 3-letter ISO code, return it uppercased
    if re.fullmatch(r"[A-Za-z]{3}", text):
        return text.upper()

    # Try matching the first word (handles "INR - Indian Rupee" style)
    first_word = text.split()[0].lower().rstrip(".")
    if first_word in _CURRENCY_MAP:
        return _CURRENCY_MAP[first_word]

    # Return original uppercased as a best effort
    return text.upper()


def normalize_exchange_rate(value) -> Optional[float]:
    """
    Parse an exchange rate string to a float.

    Handles formats like:
        - "1.0"
        - "83.12"
        - "₹ 83.12" (with currency prefix)
        - "1 INR = 83.12 USD" (cross-rate description)
        - "" or None -> None

    Args:
        value: The raw exchange rate value (str, int, float, or None).

    Returns:
        The exchange rate as a float, or None if not parseable or empty.
    """
    if value is None:
        return None

    if isinstance(value, (int, float)):
        if value != value:  # NaN
            return None
        rate = float(value)
        return rate if rate > 0 else None

    text = str(value).strip()
    if not text or text.lower() in ("", "nan", "none", "null", "-"):
        return None

    # Try direct float parse first
    try:
        rate = float(text)
        return rate if rate > 0 else None
    except ValueError:
        pass

    # Remove currency symbols and commas
    cleaned = text
    for sym in ["\u20b9", "$", "\u00a3", "\u20ac", "\u00a5", "Rs.", "Rs", "INR", "USD"]:
        cleaned = cleaned.replace(sym, "")
    cleaned = cleaned.replace(",", "").strip()

    # Try parsing "1 INR = 83.12 USD" style -- extract the numeric part after "="
    eq_match = re.search(r"=\s*([\d,.]+)", cleaned)
    if eq_match:
        try:
            rate = float(eq_match.group(1).replace(",", ""))
            return rate if rate > 0 else None
        except ValueError:
            pass

    # Extract any floating point number from the string
    num_match = re.search(r"(\d+(?:[.,]\d+)?)", cleaned)
    if num_match:
        try:
            rate = float(num_match.group(1).replace(",", ""))
            return rate if rate > 0 else None
        except ValueError:
            pass

    return None
