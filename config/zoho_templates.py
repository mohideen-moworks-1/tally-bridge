"""
Zoho Books import templates: exact column headers, data types, and required flags.
Each module defines the columns Zoho Books expects during import.
"""

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ZohoColumn:
    name: str
    required: bool = False
    data_type: str = "str"  # str, date, float, int, bool
    max_length: Optional[int] = None
    allowed_values: Optional[List[str]] = None


# ── Invoices ──────────────────────────────────────────────────────────────────

ZOHO_INVOICES = [
    ZohoColumn("Customer Name", required=True),
    ZohoColumn("Invoice#", required=True),
    ZohoColumn("Invoice Date", required=True, data_type="date"),
    ZohoColumn("Due Date", data_type="date"),
    ZohoColumn("PO Number"),
    ZohoColumn("Currency"),
    ZohoColumn("Exchange Rate", data_type="float"),
    ZohoColumn("Item Name", required=True),
    ZohoColumn("Item Description"),
    ZohoColumn("Quantity", data_type="float"),
    ZohoColumn("Usage unit"),
    ZohoColumn("Item Price", required=True, data_type="float"),
    ZohoColumn("Discount", data_type="float"),
    ZohoColumn("Tax Name"),
    ZohoColumn("Tax Type"),
    ZohoColumn("Tax%", data_type="float"),
    ZohoColumn("Item Total", data_type="float"),
    ZohoColumn("Shipping Charge", data_type="float"),
    ZohoColumn("Shipping Tax Name"),
    ZohoColumn("Adjustment", data_type="float"),
    ZohoColumn("Total", data_type="float"),
    ZohoColumn("Notes"),
    ZohoColumn("Terms & Conditions"),
    ZohoColumn("Payment Terms"),
    ZohoColumn("Payment Terms Label"),
    ZohoColumn("Is Inclusive Tax"),
]

# ── Bills ─────────────────────────────────────────────────────────────────────

ZOHO_BILLS = [
    ZohoColumn("Vendor Name", required=True),
    ZohoColumn("Bill#", required=True),
    ZohoColumn("Bill Date", required=True, data_type="date"),
    ZohoColumn("Due Date", data_type="date"),
    ZohoColumn("PO Number"),
    ZohoColumn("Currency"),
    ZohoColumn("Exchange Rate", data_type="float"),
    ZohoColumn("Item Name", required=True),
    ZohoColumn("Item Description"),
    ZohoColumn("Quantity", data_type="float"),
    ZohoColumn("Unit"),
    ZohoColumn("Item Price", required=True, data_type="float"),
    ZohoColumn("Discount", data_type="float"),
    ZohoColumn("Tax Name"),
    ZohoColumn("Tax%", data_type="float"),
    ZohoColumn("Item Total", data_type="float"),
    ZohoColumn("Adjustment", data_type="float"),
    ZohoColumn("Total", data_type="float"),
    ZohoColumn("Notes"),
]

# ── Manual Journals ───────────────────────────────────────────────────────────

ZOHO_MANUAL_JOURNALS = [
    ZohoColumn("Journal Date", required=True, data_type="date"),
    ZohoColumn("Journal#", required=True),
    ZohoColumn("Reference#"),
    ZohoColumn("Notes"),
    ZohoColumn("Account", required=True),
    ZohoColumn("Description"),
    ZohoColumn("Contact"),
    ZohoColumn("Debit", data_type="float"),
    ZohoColumn("Credit", data_type="float"),
    ZohoColumn("Exchange Rate", data_type="float"),
    ZohoColumn("Currency"),
    ZohoColumn("Project Name"),
    ZohoColumn("Tax Name"),
    ZohoColumn("Tax Amount", data_type="float"),
    ZohoColumn("Tax Type"),
]

# ── Contacts ──────────────────────────────────────────────────────────────────

ZOHO_CONTACTS = [
    ZohoColumn("Display Name", required=True),
    ZohoColumn("Company Name"),
    ZohoColumn("Customer Type", allowed_values=["Customer", "Vendor"]),
    ZohoColumn("Currency Code"),
    ZohoColumn("Payment Terms"),
    ZohoColumn("Payment Terms Label"),
    ZohoColumn("Contact Address"),
    ZohoColumn("Street2"),
    ZohoColumn("City"),
    ZohoColumn("State"),
    ZohoColumn("Zip"),
    ZohoColumn("Country"),
    ZohoColumn("Phone"),
    ZohoColumn("Mobile"),
    ZohoColumn("Email"),
    ZohoColumn("Website"),
    ZohoColumn("GST Treatment"),
    ZohoColumn("GST Identification Number (GSTIN)"),
    ZohoColumn("VAT Treatment"),
    ZohoColumn("VAT Number"),
    ZohoColumn("Opening Balance", data_type="float"),
    ZohoColumn("Opening Balance Date", data_type="date"),
    ZohoColumn("Portal Status"),
]

# ── Chart of Accounts ─────────────────────────────────────────────────────────

ZOHO_CHART_OF_ACCOUNTS = [
    ZohoColumn("Account Name", required=True),
    ZohoColumn("Account Code"),
    ZohoColumn("Account Type", required=True,
               allowed_values=[
                   "Accounts Receivable", "Accounts Payable",
                   "Bank", "Cash", "Equity",
                   "Long Term Liability", "Other Current Liability",
                   "Other Liability", "Fixed Asset", "Other Asset",
                   "Other Current Asset", "Stock",
                   "Cost of Goods Sold", "Expense", "Other Expense",
                   "Income", "Other Income",
               ]),
    ZohoColumn("Description"),
    ZohoColumn("Parent Account"),
    ZohoColumn("Currency Code"),
    ZohoColumn("Is Active"),
]

# ── Items ─────────────────────────────────────────────────────────────────────

ZOHO_ITEMS = [
    ZohoColumn("Item Name", required=True),
    ZohoColumn("SKU"),
    ZohoColumn("Unit"),
    ZohoColumn("Selling Price", data_type="float"),
    ZohoColumn("Purchase Price", data_type="float"),
    ZohoColumn("Tax Name"),
    ZohoColumn("Tax%", data_type="float"),
    ZohoColumn("Description"),
    ZohoColumn("Item Type", allowed_values=["Goods", "Service"]),
    ZohoColumn("Account"),
    ZohoColumn("Purchase Account"),
    ZohoColumn("Purchase Description"),
]

# ── Credit Notes ──────────────────────────────────────────────────────────────

ZOHO_CREDIT_NOTES = [
    ZohoColumn("Customer Name", required=True),
    ZohoColumn("CreditNote#", required=True),
    ZohoColumn("CreditNote Date", required=True, data_type="date"),
    ZohoColumn("Reference#"),
    ZohoColumn("Currency"),
    ZohoColumn("Exchange Rate", data_type="float"),
    ZohoColumn("Item Name", required=True),
    ZohoColumn("Item Description"),
    ZohoColumn("Quantity", data_type="float"),
    ZohoColumn("Usage unit"),
    ZohoColumn("Item Price", required=True, data_type="float"),
    ZohoColumn("Discount", data_type="float"),
    ZohoColumn("Tax Name"),
    ZohoColumn("Tax%", data_type="float"),
    ZohoColumn("Item Total", data_type="float"),
    ZohoColumn("Total", data_type="float"),
    ZohoColumn("Notes"),
]

# ── Vendor Credits ────────────────────────────────────────────────────────────

ZOHO_VENDOR_CREDITS = [
    ZohoColumn("Vendor Name", required=True),
    ZohoColumn("VendorCredit#", required=True),
    ZohoColumn("VendorCredit Date", required=True, data_type="date"),
    ZohoColumn("Reference#"),
    ZohoColumn("Currency"),
    ZohoColumn("Exchange Rate", data_type="float"),
    ZohoColumn("Item Name", required=True),
    ZohoColumn("Item Description"),
    ZohoColumn("Quantity", data_type="float"),
    ZohoColumn("Unit"),
    ZohoColumn("Item Price", required=True, data_type="float"),
    ZohoColumn("Discount", data_type="float"),
    ZohoColumn("Tax Name"),
    ZohoColumn("Tax%", data_type="float"),
    ZohoColumn("Item Total", data_type="float"),
    ZohoColumn("Total", data_type="float"),
    ZohoColumn("Notes"),
]

# ── Customer Payments ─────────────────────────────────────────────────────────

ZOHO_CUSTOMER_PAYMENTS = [
    ZohoColumn("Customer Name", required=True),
    ZohoColumn("Payment#", required=True),
    ZohoColumn("Payment Date", required=True, data_type="date"),
    ZohoColumn("Payment Mode"),
    ZohoColumn("Amount", required=True, data_type="float"),
    ZohoColumn("Deposit To"),
    ZohoColumn("Invoice#"),
    ZohoColumn("Invoice Amount", data_type="float"),
    ZohoColumn("Reference#"),
    ZohoColumn("Description"),
    ZohoColumn("Currency"),
    ZohoColumn("Exchange Rate", data_type="float"),
]

# ── Vendor Payments ───────────────────────────────────────────────────────────

ZOHO_VENDOR_PAYMENTS = [
    ZohoColumn("Vendor Name", required=True),
    ZohoColumn("Payment#", required=True),
    ZohoColumn("Payment Date", required=True, data_type="date"),
    ZohoColumn("Payment Mode"),
    ZohoColumn("Amount", required=True, data_type="float"),
    ZohoColumn("Paid Through"),
    ZohoColumn("Bill#"),
    ZohoColumn("Bill Amount", data_type="float"),
    ZohoColumn("Reference#"),
    ZohoColumn("Description"),
    ZohoColumn("Currency"),
    ZohoColumn("Exchange Rate", data_type="float"),
]

# ── Opening Balances ──────────────────────────────────────────────────────────

ZOHO_OPENING_BALANCES = [
    ZohoColumn("Account Name", required=True),
    ZohoColumn("Account Code"),
    ZohoColumn("Debit", data_type="float"),
    ZohoColumn("Credit", data_type="float"),
    ZohoColumn("Currency"),
    ZohoColumn("Exchange Rate", data_type="float"),
]

# ── Bank Transactions ─────────────────────────────────────────────────────────

ZOHO_BANK_TRANSACTIONS = [
    ZohoColumn("Transaction Date", required=True, data_type="date"),
    ZohoColumn("Reference Number"),
    ZohoColumn("Description"),
    ZohoColumn("Debit", data_type="float"),
    ZohoColumn("Credit", data_type="float"),
    ZohoColumn("Account Name"),
    ZohoColumn("Payee"),
    ZohoColumn("Currency"),
]

# ── Module registry ───────────────────────────────────────────────────────────

ZOHO_MODULES = {
    "invoices": {
        "display_name": "Invoices",
        "columns": ZOHO_INVOICES,
        "sheet_name": "Invoices",
    },
    "bills": {
        "display_name": "Bills",
        "columns": ZOHO_BILLS,
        "sheet_name": "Bills",
    },
    "manual_journals": {
        "display_name": "Manual Journals",
        "columns": ZOHO_MANUAL_JOURNALS,
        "sheet_name": "Manual Journals",
    },
    "contacts": {
        "display_name": "Contacts",
        "columns": ZOHO_CONTACTS,
        "sheet_name": "Contacts",
    },
    "chart_of_accounts": {
        "display_name": "Chart of Accounts",
        "columns": ZOHO_CHART_OF_ACCOUNTS,
        "sheet_name": "Chart of Accounts",
    },
    "items": {
        "display_name": "Items",
        "columns": ZOHO_ITEMS,
        "sheet_name": "Items",
    },
    "credit_notes": {
        "display_name": "Credit Notes",
        "columns": ZOHO_CREDIT_NOTES,
        "sheet_name": "Credit Notes",
    },
    "vendor_credits": {
        "display_name": "Vendor Credits",
        "columns": ZOHO_VENDOR_CREDITS,
        "sheet_name": "Vendor Credits",
    },
    "customer_payments": {
        "display_name": "Customer Payments",
        "columns": ZOHO_CUSTOMER_PAYMENTS,
        "sheet_name": "Customer Payments",
    },
    "vendor_payments": {
        "display_name": "Vendor Payments",
        "columns": ZOHO_VENDOR_PAYMENTS,
        "sheet_name": "Vendor Payments",
    },
    "opening_balances": {
        "display_name": "Opening Balances",
        "columns": ZOHO_OPENING_BALANCES,
        "sheet_name": "Opening Balances",
    },
    "bank_transactions": {
        "display_name": "Bank Transactions",
        "columns": ZOHO_BANK_TRANSACTIONS,
        "sheet_name": "Bank Transactions",
    },
}


def get_column_names(module_key: str) -> list:
    """Return list of column name strings for a Zoho module."""
    return [c.name for c in ZOHO_MODULES[module_key]["columns"]]


def get_required_columns(module_key: str) -> list:
    """Return list of required column names for a Zoho module."""
    return [c.name for c in ZOHO_MODULES[module_key]["columns"] if c.required]
