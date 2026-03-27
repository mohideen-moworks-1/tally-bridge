"""
Mapping from Tally ledger groups to Zoho Books account types.
"""

TALLY_GROUP_TO_ZOHO_ACCOUNT_TYPE = {
    # Liabilities
    "Sundry Creditors": "Accounts Payable",
    "Current Liabilities": "Other Current Liability",
    "Duties & Taxes": "Other Current Liability",
    "Provisions": "Other Current Liability",
    "Loans (Liability)": "Long Term Liability",
    "Secured Loans": "Long Term Liability",
    "Unsecured Loans": "Long Term Liability",
    "Bank OD A/c": "Bank",

    # Assets
    "Sundry Debtors": "Accounts Receivable",
    "Bank Accounts": "Bank",
    "Cash-in-Hand": "Cash",
    "Fixed Assets": "Fixed Asset",
    "Investments": "Other Asset",
    "Current Assets": "Other Current Asset",
    "Deposits (Asset)": "Other Current Asset",
    "Loans & Advances (Asset)": "Other Current Asset",
    "Stock-in-Hand": "Stock",
    "Misc. Expenses (ASSET)": "Other Current Asset",

    # Equity
    "Capital Account": "Equity",
    "Reserves & Surplus": "Equity",
    "Branch / Divisions": "Equity",

    # Income
    "Sales Accounts": "Income",
    "Direct Incomes": "Other Income",
    "Indirect Incomes": "Other Income",

    # Expenses
    "Direct Expenses": "Cost of Goods Sold",
    "Purchase Accounts": "Cost of Goods Sold",
    "Indirect Expenses": "Expense",
    "Suspense A/c": "Expense",
}


def get_zoho_account_type(tally_group: str) -> str:
    """
    Map a Tally group name to a Zoho Books account type.
    Falls back to 'Expense' for unrecognized groups.
    """
    if not tally_group:
        return "Expense"
    # Exact match
    if tally_group in TALLY_GROUP_TO_ZOHO_ACCOUNT_TYPE:
        return TALLY_GROUP_TO_ZOHO_ACCOUNT_TYPE[tally_group]
    # Case-insensitive match
    tally_lower = tally_group.strip().lower()
    for key, value in TALLY_GROUP_TO_ZOHO_ACCOUNT_TYPE.items():
        if key.lower() == tally_lower:
            return value
    return "Expense"


def is_party_group(tally_group: str) -> bool:
    """Check if a Tally group represents a party (debtor/creditor)."""
    if not tally_group:
        return False
    group_lower = tally_group.strip().lower()
    return group_lower in ("sundry debtors", "sundry creditors")


def get_contact_type(tally_group: str) -> str:
    """Return 'Customer' or 'Vendor' based on Tally group."""
    if not tally_group:
        return "Customer"
    group_lower = tally_group.strip().lower()
    if group_lower == "sundry creditors":
        return "Vendor"
    return "Customer"
