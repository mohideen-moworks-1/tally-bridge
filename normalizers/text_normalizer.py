"""
Text normalization for Tally-to-Zoho conversion.

Provides string cleaning utilities for general text, ledger names,
and Excel-safe content.
"""

import re
import unicodedata
from typing import Optional


def normalize_text(value: str) -> str:
    """
    Clean and normalize a general text value from Tally data.

    Operations:
        - Convert to string if needed
        - Strip leading/trailing whitespace
        - Collapse multiple internal spaces to single space
        - Normalize unicode (NFC form -- composed characters)
        - Remove trailing punctuation (periods, commas, semicolons) unless meaningful
        - Strip zero-width characters

    Args:
        value: Raw text value.

    Returns:
        Cleaned text string. Returns empty string for None/empty input.
    """
    if value is None:
        return ""

    text = str(value)

    # Normalize unicode to NFC (composed form)
    text = unicodedata.normalize("NFC", text)

    # Remove zero-width characters
    text = re.sub(r"[\u200b\u200c\u200d\ufeff\u00ad]", "", text)

    # Strip leading/trailing whitespace
    text = text.strip()

    # Collapse multiple spaces/tabs/newlines into single space
    text = re.sub(r"\s+", " ", text)

    # Remove trailing punctuation that is likely extraneous (., ;)
    # but keep meaningful ones like ) or " or digits
    text = re.sub(r"[.,;]+$", "", text)

    return text


def normalize_ledger_name(value: str) -> str:
    """
    Normalize a Tally ledger name for consistent matching.

    This function strips extra whitespace and normalizes unicode but
    does NOT rename or alter the ledger name in any meaningful way.
    Ledger names must be preserved exactly as they appear in Tally
    to maintain mapping integrity with Zoho.

    Args:
        value: Raw ledger name from Tally data.

    Returns:
        Cleaned ledger name with consistent spacing and unicode normalization.
        Returns empty string for None/empty input.
    """
    if value is None:
        return ""

    text = str(value)

    # Normalize unicode to NFC
    text = unicodedata.normalize("NFC", text)

    # Remove zero-width characters
    text = re.sub(r"[\u200b\u200c\u200d\ufeff\u00ad]", "", text)

    # Strip leading/trailing whitespace
    text = text.strip()

    # Collapse multiple internal spaces to single space
    text = re.sub(r" {2,}", " ", text)

    return text


def clean_for_excel(value: str) -> str:
    """
    Remove characters that can cause issues in Excel/XLSX output.

    Operations:
        - Remove NULL bytes (\\x00)
        - Remove other ASCII control characters (0x01-0x08, 0x0B, 0x0C, 0x0E-0x1F)
        - Preserve tabs (0x09), newlines (0x0A), carriage returns (0x0D)
        - Remove Unicode control characters in the C0/C1 range
        - Truncate extremely long values to prevent Excel cell overflow (max 32767 chars)

    Excel's maximum characters per cell is 32,767. This function ensures
    the string is safe for openpyxl and xlsxwriter.

    Args:
        value: Text value to clean for Excel output.

    Returns:
        Excel-safe string. Returns empty string for None/empty input.
    """
    if value is None:
        return ""

    text = str(value)

    # Remove NULL bytes
    text = text.replace("\x00", "")

    # Remove ASCII control characters except tab (0x09), LF (0x0A), CR (0x0D)
    # Control chars: 0x00-0x08, 0x0B, 0x0C, 0x0E-0x1F
    text = re.sub(r"[\x01-\x08\x0b\x0c\x0e-\x1f]", "", text)

    # Remove Unicode control characters in the C1 range (0x80-0x9F)
    # These are technically control characters and can cause issues in some XML parsers
    text = re.sub(r"[\x80-\x9f]", "", text)

    # Remove the Unicode replacement character if present
    text = text.replace("\ufffd", "")

    # Excel max cell length is 32,767 characters
    max_excel_length = 32767
    if len(text) > max_excel_length:
        text = text[:max_excel_length]

    return text


def safe_str(value) -> str:
    """
    Convert any value to a safe string representation.

    Handles None, NaN (float), and ensures string output.

    Args:
        value: Any value to convert.

    Returns:
        String representation, or empty string for None/NaN.
    """
    if value is None:
        return ""
    if isinstance(value, float) and value != value:  # NaN check
        return ""
    return str(value).strip()


def truncate(value: str, max_length: int, suffix: str = "...") -> str:
    """
    Truncate a string to a maximum length, appending a suffix if truncated.

    Args:
        value: The string to truncate.
        max_length: Maximum allowed length (including suffix).
        suffix: String to append when truncated (default "...").

    Returns:
        The original string if within limits, or truncated string with suffix.
    """
    if value is None:
        return ""
    text = str(value)
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix
