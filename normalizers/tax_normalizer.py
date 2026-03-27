"""
Tax normalization for Tally-to-Zoho conversion.

Parses Tally tax ledger names to extract tax type and rate, sums GST components,
and maps to Zoho Books-compatible tax names and types.
"""

import re
from typing import Dict, List, Optional, Tuple

# Patterns for extracting tax type and rate from Tally ledger names.
# Tally uses names like "CGST @ 9%", "Output SGST 9%", "Input IGST 18%", "VAT @ 5%"
_TAX_PATTERNS = [
    # "CGST @ 9%", "SGST @ 9%", "IGST @ 18%"
    re.compile(
        r"(?:Output\s+|Input\s+)?(?P<type>CGST|SGST|IGST|UTGST|Cess)\s*@?\s*(?P<rate>\d+(?:\.\d+)?)\s*%?",
        re.IGNORECASE,
    ),
    # "VAT @ 5%", "VAT 15%", "Output VAT 5%"
    re.compile(
        r"(?:Output\s+|Input\s+)?(?P<type>VAT)\s*@?\s*(?P<rate>\d+(?:\.\d+)?)\s*%?",
        re.IGNORECASE,
    ),
    # "Service Tax @ 15%", "Excise Duty @ 12.5%"
    re.compile(
        r"(?P<type>Service\s+Tax|Excise\s+Duty|CST)\s*@?\s*(?P<rate>\d+(?:\.\d+)?)\s*%?",
        re.IGNORECASE,
    ),
    # Generic "Tax @ N%" pattern
    re.compile(
        r"(?P<type>Tax|Duty)\s*@?\s*(?P<rate>\d+(?:\.\d+)?)\s*%?",
        re.IGNORECASE,
    ),
]

# Canonical tax type names (uppercase)
_CANONICAL_TYPE = {
    "cgst": "CGST",
    "sgst": "SGST",
    "igst": "IGST",
    "utgst": "UTGST",
    "cess": "Cess",
    "vat": "VAT",
    "service tax": "Service Tax",
    "excise duty": "Excise Duty",
    "cst": "CST",
    "tax": "Tax",
    "duty": "Duty",
}


def extract_tax_from_ledger_name(
    ledger_name: str,
) -> Tuple[Optional[str], Optional[float]]:
    """
    Parse a Tally tax ledger name to extract the tax type and rate.

    Examples:
        "CGST @ 9%"        -> ("CGST", 9.0)
        "Output SGST 9%"   -> ("SGST", 9.0)
        "IGST @ 18%"       -> ("IGST", 18.0)
        "Input IGST 18%"   -> ("IGST", 18.0)
        "VAT @ 5%"         -> ("VAT", 5.0)
        "VAT 15%"          -> ("VAT", 15.0)
        "Service Tax @ 15%"-> ("Service Tax", 15.0)
        "General Expenses"  -> (None, None)

    Args:
        ledger_name: The Tally ledger name that may contain tax information.

    Returns:
        (tax_type, tax_rate) where tax_type is a canonical name string and
        tax_rate is a float percentage. Both are None if no tax pattern is found.
    """
    if not ledger_name:
        return None, None

    name = str(ledger_name).strip()

    for pattern in _TAX_PATTERNS:
        match = pattern.search(name)
        if match:
            raw_type = match.group("type").strip()
            rate = float(match.group("rate"))
            # Normalize the type name
            canonical = _CANONICAL_TYPE.get(raw_type.lower(), raw_type)
            return canonical, rate

    return None, None


def sum_gst_components(
    components: List[Dict],
) -> Tuple[str, float, float]:
    """
    Sum GST components (CGST+SGST or IGST) into a single tax entry.

    For intra-state transactions, Tally splits GST into CGST and SGST at equal rates.
    For inter-state transactions, Tally uses a single IGST entry.
    This function aggregates them for Zoho's combined tax representation.

    Each component dict should have:
        - "type": str (e.g. "CGST", "SGST", "IGST")
        - "rate": float (percentage, e.g. 9.0)
        - "amount": float (tax amount)

    Args:
        components: List of dicts with "type", "rate", and "amount" keys.

    Returns:
        (tax_name, combined_rate, total_amount)
        For CGST+SGST: tax_name="GST", combined_rate = CGST_rate + SGST_rate
        For IGST: tax_name="IGST", combined_rate = IGST rate
        For mixed/other: best effort aggregation
    """
    if not components:
        return "", 0.0, 0.0

    # Categorize components
    cgst_rate = 0.0
    cgst_amount = 0.0
    sgst_rate = 0.0
    sgst_amount = 0.0
    igst_rate = 0.0
    igst_amount = 0.0
    utgst_rate = 0.0
    utgst_amount = 0.0
    cess_amount = 0.0
    other_amount = 0.0

    for comp in components:
        ctype = str(comp.get("type", "")).upper()
        rate = float(comp.get("rate", 0.0))
        amount = float(comp.get("amount", 0.0))

        if ctype == "CGST":
            cgst_rate = rate
            cgst_amount += amount
        elif ctype == "SGST":
            sgst_rate = rate
            sgst_amount += amount
        elif ctype == "UTGST":
            utgst_rate = rate
            utgst_amount += amount
        elif ctype == "IGST":
            igst_rate = rate
            igst_amount += amount
        elif ctype == "CESS":
            cess_amount += amount
        else:
            other_amount += amount

    # Determine the combined tax representation
    if igst_rate > 0 or igst_amount != 0:
        total_amount = igst_amount + cess_amount + other_amount
        return "IGST", igst_rate, total_amount

    if cgst_rate > 0 or cgst_amount != 0:
        combined_rate = cgst_rate + sgst_rate + utgst_rate
        total_amount = cgst_amount + sgst_amount + utgst_amount + cess_amount + other_amount
        return "GST", combined_rate, total_amount

    if utgst_rate > 0 or utgst_amount != 0:
        combined_rate = cgst_rate + utgst_rate
        total_amount = cgst_amount + utgst_amount + cess_amount + other_amount
        return "GST", combined_rate, total_amount

    # Fallback: return sum of everything
    total_amount = (
        cgst_amount + sgst_amount + igst_amount + utgst_amount + cess_amount + other_amount
    )
    total_rate = max(cgst_rate + sgst_rate, igst_rate, utgst_rate + cgst_rate)
    return "Tax", total_rate, total_amount


def map_tally_tax_to_zoho(
    tax_name: str, rate: float
) -> Tuple[str, str]:
    """
    Map a Tally tax to Zoho Books-compatible Tax Name and Tax Type.

    Zoho Books expects specific tax name formats and a Tax Type field that
    indicates how the tax should be applied.

    Args:
        tax_name: The tax type (e.g. "GST", "IGST", "CGST", "SGST", "VAT").
        rate: The tax rate as a percentage (e.g. 18.0).

    Returns:
        (zoho_tax_name, zoho_tax_type)
        - zoho_tax_name: e.g. "GST18", "IGST18", "VAT5"
        - zoho_tax_type: e.g. "IGST", "GST", "VAT"
    """
    if not tax_name or rate is None or rate == 0:
        return "", ""

    name_upper = tax_name.strip().upper()

    # Format rate: use integer representation if it's a whole number
    if rate == int(rate):
        rate_str = str(int(rate))
    else:
        rate_str = f"{rate:.1f}".rstrip("0").rstrip(".")

    # GST (combined CGST+SGST)
    if name_upper == "GST":
        zoho_name = f"GST{rate_str}"
        return zoho_name, "GST"

    # IGST (inter-state)
    if name_upper == "IGST":
        zoho_name = f"IGST{rate_str}"
        return zoho_name, "IGST"

    # Individual CGST/SGST (kept separate if needed)
    if name_upper in ("CGST", "SGST", "UTGST"):
        zoho_name = f"{name_upper}{rate_str}"
        return zoho_name, name_upper

    # VAT
    if name_upper == "VAT":
        zoho_name = f"VAT{rate_str}"
        return zoho_name, "VAT"

    # Cess
    if name_upper == "CESS":
        zoho_name = f"CESS{rate_str}"
        return zoho_name, "CESS"

    # Service Tax, Excise Duty, CST, and others
    # Use a simplified name
    simplified = name_upper.replace(" ", "")
    zoho_name = f"{simplified}{rate_str}"
    return zoho_name, simplified
