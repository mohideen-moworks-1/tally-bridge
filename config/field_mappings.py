"""
Central field mapping registry: maps Tally field names to Zoho column headers.
Used by mappers to translate parsed Tally data into Zoho-compatible rows.

For XML data, keys use dot notation for nested elements (e.g., 'ALLLEDGERENTRIES.LEDGERNAME').
For CSV data, keys use canonical names from tally_constants.TALLY_COLUMN_ALIASES.
"""

# ── Invoice (Sales Voucher → Zoho Invoices) ──────────────────────────────────

INVOICE_FIELD_MAP = {
    # Voucher-level fields
    "PARTYLEDGERNAME": "Customer Name",
    "VOUCHERNUMBER": "Invoice#",
    "DATE": "Invoice Date",
    "NARRATION": "Notes",
    "CURRENCYNAME": "Currency",
    "EXCHANGERATE": "Exchange Rate",
    # Inventory entry fields (one row per line item)
    "ALLINVENTORYENTRIES.STOCKITEMNAME": "Item Name",
    "ALLINVENTORYENTRIES.RATE": "Item Price",
    "ALLINVENTORYENTRIES.BILLEDQTY": "Quantity",
    "ALLINVENTORYENTRIES.AMOUNT": "Item Total",
    # Ledger entry fields (for non-inventory invoices)
    "ALLLEDGERENTRIES.LEDGERNAME": "Item Name",
    "ALLLEDGERENTRIES.AMOUNT": "Item Total",
    # CSV canonical names
    "date": "Invoice Date",
    "voucher_number": "Invoice#",
    "particulars": "Customer Name",
    "narration": "Notes",
    "amount": "Item Total",
    "quantity": "Quantity",
    "rate": "Item Price",
    "item_name": "Item Name",
    "due_date": "Due Date",
    "po_number": "PO Number",
    "currency": "Currency",
    "exchange_rate": "Exchange Rate",
}

# ── Bill (Purchase Voucher → Zoho Bills) ─────────────────────────────────────

BILL_FIELD_MAP = {
    "PARTYLEDGERNAME": "Vendor Name",
    "VOUCHERNUMBER": "Bill#",
    "DATE": "Bill Date",
    "NARRATION": "Notes",
    "CURRENCYNAME": "Currency",
    "EXCHANGERATE": "Exchange Rate",
    "ALLINVENTORYENTRIES.STOCKITEMNAME": "Item Name",
    "ALLINVENTORYENTRIES.RATE": "Item Price",
    "ALLINVENTORYENTRIES.BILLEDQTY": "Quantity",
    "ALLINVENTORYENTRIES.AMOUNT": "Item Total",
    "ALLLEDGERENTRIES.LEDGERNAME": "Item Name",
    "ALLLEDGERENTRIES.AMOUNT": "Item Total",
    # CSV
    "date": "Bill Date",
    "voucher_number": "Bill#",
    "particulars": "Vendor Name",
    "narration": "Notes",
    "amount": "Item Total",
    "quantity": "Quantity",
    "rate": "Item Price",
    "item_name": "Item Name",
    "due_date": "Due Date",
    "po_number": "PO Number",
    "currency": "Currency",
    "exchange_rate": "Exchange Rate",
}

# ── Manual Journal (Journal Voucher → Zoho Manual Journals) ──────────────────

JOURNAL_FIELD_MAP = {
    "DATE": "Journal Date",
    "VOUCHERNUMBER": "Journal#",
    "REFERENCE": "Reference#",
    "NARRATION": "Notes",
    "ALLLEDGERENTRIES.LEDGERNAME": "Account",
    "COSTCENTRENAME": "Project Name",
    "CURRENCYNAME": "Currency",
    "EXCHANGERATE": "Exchange Rate",
    # CSV
    "date": "Journal Date",
    "voucher_number": "Journal#",
    "reference": "Reference#",
    "narration": "Notes",
    "particulars": "Account",
    "debit": "Debit",
    "credit": "Credit",
    "cost_centre": "Project Name",
    "currency": "Currency",
    "exchange_rate": "Exchange Rate",
}

# ── Contact (Ledger Master → Zoho Contacts) ──────────────────────────────────

CONTACT_FIELD_MAP = {
    "LEDGERNAME": "Display Name",
    "MAILINGNAME": "Company Name",
    "PARENT": "_tally_group",  # Used to determine Customer Type
    "ADDRESS": "Contact Address",
    "COUNTRYNAME": "Country",
    "STATENAME": "State",
    "PINCODE": "Zip",
    "LEDGERPHONE": "Phone",
    "LEDGERMOBILE": "Mobile",
    "EMAIL": "Email",
    "WEBSITE": "Website",
    "PARTYGSTIN": "GST Identification Number (GSTIN)",
    "GSTREGISTRATIONTYPE": "GST Treatment",
    "TAXNUMBER": "VAT Number",
    "OPENINGBALANCE": "Opening Balance",
    "CURRENCYNAME": "Currency Code",
    # CSV
    "particulars": "Display Name",
    "group": "_tally_group",
    "opening_balance": "Opening Balance",
    "gstin": "GST Identification Number (GSTIN)",
    "currency": "Currency Code",
}

# ── Chart of Accounts (Ledger/Group Master → Zoho COA) ───────────────────────

COA_FIELD_MAP = {
    "LEDGERNAME": "Account Name",
    "PARENT": "Parent Account",
    "OPENINGBALANCE": "_opening_balance",  # Used to determine Dr/Cr
    "CURRENCYNAME": "Currency Code",
    # CSV
    "particulars": "Account Name",
    "group": "Parent Account",
    "opening_balance": "_opening_balance",
    "currency": "Currency Code",
}

# ── Items (Stock Item Master → Zoho Items) ───────────────────────────────────

ITEM_FIELD_MAP = {
    "STOCKITEMNAME": "Item Name",
    "BASEUNITS": "Unit",
    "OPENINGRATE": "Selling Price",
    "OPENINGVALUE": "Purchase Price",
    "NARRATION": "Description",
    "PARENT": "_stock_group",
    # CSV
    "item_name": "Item Name",
    "unit": "Unit",
    "rate": "Selling Price",
    "quantity": "_opening_stock",
}

# ── Credit Note → Zoho Credit Notes ──────────────────────────────────────────

CREDIT_NOTE_FIELD_MAP = {
    "PARTYLEDGERNAME": "Customer Name",
    "VOUCHERNUMBER": "CreditNote#",
    "DATE": "CreditNote Date",
    "NARRATION": "Notes",
    "CURRENCYNAME": "Currency",
    "EXCHANGERATE": "Exchange Rate",
    "ALLINVENTORYENTRIES.STOCKITEMNAME": "Item Name",
    "ALLINVENTORYENTRIES.RATE": "Item Price",
    "ALLINVENTORYENTRIES.BILLEDQTY": "Quantity",
    "ALLINVENTORYENTRIES.AMOUNT": "Item Total",
    "ALLLEDGERENTRIES.LEDGERNAME": "Item Name",
    "ALLLEDGERENTRIES.AMOUNT": "Item Total",
    # CSV
    "date": "CreditNote Date",
    "voucher_number": "CreditNote#",
    "particulars": "Customer Name",
    "narration": "Notes",
    "amount": "Item Total",
}

# ── Debit Note → Zoho Vendor Credits ─────────────────────────────────────────

VENDOR_CREDIT_FIELD_MAP = {
    "PARTYLEDGERNAME": "Vendor Name",
    "VOUCHERNUMBER": "VendorCredit#",
    "DATE": "VendorCredit Date",
    "NARRATION": "Notes",
    "CURRENCYNAME": "Currency",
    "EXCHANGERATE": "Exchange Rate",
    "ALLINVENTORYENTRIES.STOCKITEMNAME": "Item Name",
    "ALLINVENTORYENTRIES.RATE": "Item Price",
    "ALLINVENTORYENTRIES.BILLEDQTY": "Quantity",
    "ALLINVENTORYENTRIES.AMOUNT": "Item Total",
    "ALLLEDGERENTRIES.LEDGERNAME": "Item Name",
    "ALLLEDGERENTRIES.AMOUNT": "Item Total",
    # CSV
    "date": "VendorCredit Date",
    "voucher_number": "VendorCredit#",
    "particulars": "Vendor Name",
    "narration": "Notes",
    "amount": "Item Total",
}

# ── Receipt Voucher → Zoho Customer Payments ─────────────────────────────────

CUSTOMER_PAYMENT_FIELD_MAP = {
    "PARTYLEDGERNAME": "Customer Name",
    "VOUCHERNUMBER": "Payment#",
    "DATE": "Payment Date",
    "NARRATION": "Description",
    "CURRENCYNAME": "Currency",
    "EXCHANGERATE": "Exchange Rate",
    "REFERENCE": "Reference#",
    # CSV
    "date": "Payment Date",
    "voucher_number": "Payment#",
    "particulars": "Customer Name",
    "narration": "Description",
    "amount": "Amount",
    "reference": "Reference#",
    "currency": "Currency",
    "exchange_rate": "Exchange Rate",
}

# ── Payment Voucher → Zoho Vendor Payments ───────────────────────────────────

VENDOR_PAYMENT_FIELD_MAP = {
    "PARTYLEDGERNAME": "Vendor Name",
    "VOUCHERNUMBER": "Payment#",
    "DATE": "Payment Date",
    "NARRATION": "Description",
    "CURRENCYNAME": "Currency",
    "EXCHANGERATE": "Exchange Rate",
    "REFERENCE": "Reference#",
    # CSV
    "date": "Payment Date",
    "voucher_number": "Payment#",
    "particulars": "Vendor Name",
    "narration": "Description",
    "amount": "Amount",
    "reference": "Reference#",
    "currency": "Currency",
    "exchange_rate": "Exchange Rate",
}

# ── Trial Balance → Zoho Opening Balances ────────────────────────────────────

OPENING_BALANCE_FIELD_MAP = {
    "LEDGERNAME": "Account Name",
    "OPENINGBALANCE": "_balance",
    # CSV
    "particulars": "Account Name",
    "opening_balance": "_balance",
    "debit": "Debit",
    "credit": "Credit",
}

# ── Contra / Bank → Zoho Bank Transactions ───────────────────────────────────

BANK_TRANSACTION_FIELD_MAP = {
    "DATE": "Transaction Date",
    "VOUCHERNUMBER": "Reference Number",
    "NARRATION": "Description",
    "ALLLEDGERENTRIES.LEDGERNAME": "Account Name",
    # CSV
    "date": "Transaction Date",
    "voucher_number": "Reference Number",
    "narration": "Description",
    "particulars": "Account Name",
    "debit": "Debit",
    "credit": "Credit",
    "currency": "Currency",
}

# ── Voucher type → Mapper module routing ──────────────────────────────────────

VOUCHER_TYPE_TO_MODULE = {
    "Sales": "invoices",
    "Purchase": "bills",
    "Journal": "manual_journals",
    "Payment": "vendor_payments",
    "Receipt": "customer_payments",
    "Contra": "bank_transactions",
    "Credit Note": "credit_notes",
    "Debit Note": "vendor_credits",
}

# ── GST treatment mapping ────────────────────────────────────────────────────

TALLY_GST_TO_ZOHO = {
    "Regular": "business_gst",
    "Composition": "business_gst",
    "Consumer": "consumer",
    "Unregistered": "business_none",
    "Unknown": "business_none",
}
