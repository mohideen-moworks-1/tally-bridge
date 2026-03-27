"""
Normalizers package for TallyBridge.

Provides data normalization utilities for converting Tally data formats
to Zoho Books-compatible formats.
"""

from normalizers.date_normalizer import normalize_date
from normalizers.amount_normalizer import normalize_amount, normalize_dr_cr
from normalizers.text_normalizer import (
    normalize_text,
    normalize_ledger_name,
    clean_for_excel,
    safe_str,
    truncate,
)
from normalizers.tax_normalizer import (
    extract_tax_from_ledger_name,
    sum_gst_components,
    map_tally_tax_to_zoho,
)
from normalizers.currency_normalizer import (
    normalize_currency_code,
    normalize_exchange_rate,
)
from normalizers.dedup import detect_duplicates, detect_similar_names

__all__ = [
    "normalize_date",
    "normalize_amount",
    "normalize_dr_cr",
    "normalize_text",
    "normalize_ledger_name",
    "clean_for_excel",
    "safe_str",
    "truncate",
    "extract_tax_from_ledger_name",
    "sum_gst_components",
    "map_tally_tax_to_zoho",
    "normalize_currency_code",
    "normalize_exchange_rate",
    "detect_duplicates",
    "detect_similar_names",
]
