"""
Tally constants: voucher types, XML tags, column name aliases, group names.
These are used by parsers and mappers to recognize Tally data structures.
"""

# Tally voucher type names as they appear in exports
VOUCHER_TYPES = {
    "Sales": "sales",
    "Purchase": "purchase",
    "Payment": "payment",
    "Receipt": "receipt",
    "Journal": "journal",
    "Contra": "contra",
    "Credit Note": "credit_note",
    "Debit Note": "debit_note",
    "Sales Order": "sales_order",
    "Purchase Order": "purchase_order",
    "Delivery Note": "delivery_note",
    "Receipt Note": "receipt_note",
    "Stock Journal": "stock_journal",
    "Physical Stock": "physical_stock",
    "Memorandum": "memorandum",
    "Reversing Journal": "reversing_journal",
}

# Reverse lookup: normalized key -> display name
VOUCHER_TYPE_DISPLAY = {v: k for k, v in VOUCHER_TYPES.items()}

# Tally XML tag names
XML_ENVELOPE = "ENVELOPE"
XML_HEADER = "HEADER"
XML_BODY = "BODY"
XML_DATA = "DATA"
XML_IMPORTDATA = "IMPORTDATA"
XML_REQUESTDATA = "REQUESTDATA"
XML_TALLYMESSAGE = "TALLYMESSAGE"
XML_VOUCHER = "VOUCHER"
XML_LEDGER = "LEDGER"
XML_STOCKITEM = "STOCKITEM"
XML_GROUP = "GROUP"
XML_UNIT = "UNIT"
XML_CURRENCY = "CURRENCY"
XML_COSTCENTRE = "COSTCENTRE"
XML_GODOWN = "GODOWN"
XML_COMPANY = "COMPANY"

# Voucher sub-elements
XML_ALLLEDGERENTRIES = "ALLLEDGERENTRIES"
XML_ALLINVENTORYENTRIES = "ALLINVENTORYENTRIES"
XML_LEDGERNAME = "LEDGERNAME"
XML_STOCKITEMNAME = "STOCKITEMNAME"
XML_AMOUNT = "AMOUNT"
XML_RATE = "RATE"
XML_BILLEDQTY = "BILLEDQTY"
XML_ACTUALQTY = "ACTUALQTY"
XML_NARRATION = "NARRATION"
XML_VOUCHERNUMBER = "VOUCHERNUMBER"
XML_DATE = "DATE"
XML_VCHTYPE = "VCHTYPE"
XML_PARTYLEDGERNAME = "PARTYLEDGERNAME"
XML_REFERENCE = "REFERENCE"
XML_BASICBUYERNAME = "BASICBUYERNAME"
XML_COSTCENTRENAME = "COSTCENTRENAME"
XML_CATEGORYNAME = "CATEGORYNAME"

# Ledger sub-elements
XML_PARENT = "PARENT"
XML_OPENINGBALANCE = "OPENINGBALANCE"
XML_CLOSINGBALANCE = "CLOSINGBALANCE"
XML_MAILINGNAME = "MAILINGNAME"
XML_ADDRESS = "ADDRESS"
XML_COUNTRYNAME = "COUNTRYNAME"
XML_STATENAME = "STATENAME"
XML_PINCODE = "PINCODE"
XML_LEDGERPHONE = "LEDGERPHONE"
XML_LEDGERMOBILE = "LEDGERMOBILE"
XML_EMAIL = "EMAIL"
XML_WEBSITE = "WEBSITE"
XML_GSTREGISTRATIONTYPE = "GSTREGISTRATIONTYPE"
XML_PARTYGSTIN = "PARTYGSTIN"
XML_VATDEALERTYPE = "VATDEALERTYPE"
XML_TAXNUMBER = "TAXNUMBER"
XML_CURRENCYNAME = "CURRENCYNAME"
XML_EXCHANGERATE = "EXCHANGERATE"
XML_ISDEEMEDPOSITIVE = "ISDEEMEDPOSITIVE"

# Known Tally CSV/Excel column name variants (for flexible detection)
# Keys are canonical names; values are lists of possible column headers
TALLY_COLUMN_ALIASES = {
    "date": [
        "Date", "Voucher Date", "Vch Date", "Transaction Date", "Txn Date",
        "Vch. Date", "Trans Date", "V. Date",
    ],
    "voucher_type": [
        "Voucher Type", "Vch Type", "Type", "Voucher Type Name", "Vch. Type",
        "VoucherTypeName", "V. Type",
    ],
    "voucher_number": [
        "Voucher No", "Vch No", "Voucher Number", "Vch No.", "Invoice No",
        "Bill No", "Ref No", "Reference No", "Vch. No.", "V. No.",
        "VoucherNumber", "Invoice Number",
    ],
    "particulars": [
        "Particulars", "Ledger Name", "Ledger", "Party Name", "Account Name",
        "Party's Name", "Party Ledger Name", "Account", "Name", "Buyer",
        "PartyLedgerName", "LedgerName",
    ],
    "debit": [
        "Debit", "Debit Amount", "Dr", "Dr Amount", "Dr.", "Debit Amt",
        "Dr Amt", "Debit (Dr)", "Dr. Amount",
    ],
    "credit": [
        "Credit", "Credit Amount", "Cr", "Cr Amount", "Cr.", "Credit Amt",
        "Cr Amt", "Credit (Cr)", "Cr. Amount",
    ],
    "amount": [
        "Amount", "Ledger Amount", "Net Amount", "Total Amount", "Value",
        "Gross Amount", "Net Value",
    ],
    "narration": [
        "Narration", "Narrations", "Description", "Notes", "Remarks",
        "Memo", "Particulars (Narration)",
    ],
    "quantity": [
        "Qty", "Quantity", "Units", "Billed Qty", "Actual Qty",
        "No. of Items", "Nos",
    ],
    "rate": [
        "Rate", "Price", "Unit Price", "Rate/Unit", "Amount per unit",
        "Unit Rate", "Selling Price",
    ],
    "item_name": [
        "Item Name", "Stock Item", "Stock Item Name", "Product",
        "Product Name", "Inventory Item", "StockItemName",
    ],
    "unit": [
        "Unit", "UOM", "Unit of Measure", "Measure", "Per",
    ],
    "tax_amount": [
        "Tax Amount", "Tax Amt", "GST", "VAT", "Tax", "IGST", "CGST",
        "SGST", "TAX AMT", "Total Tax",
    ],
    "gstin": [
        "GSTIN", "GST No", "GST Number", "GST Identification Number",
        "Party GSTIN", "GSTIN/UIN",
    ],
    "currency": [
        "Currency", "Curr", "Currency Code", "Forex Currency",
    ],
    "exchange_rate": [
        "Exchange Rate", "Forex Rate", "Rate of Exchange",
    ],
    "cost_centre": [
        "Cost Centre", "Cost Center", "CC", "Project", "Department",
    ],
    "opening_balance": [
        "Opening Balance", "OB", "Op. Bal", "Op Balance", "Opening Bal",
        "Op. Balance",
    ],
    "closing_balance": [
        "Closing Balance", "CB", "Cl. Bal", "Cl Balance", "Closing Bal",
    ],
    "group": [
        "Group", "Under", "Parent", "Ledger Group", "Under Group",
        "Group Name",
    ],
    "due_date": [
        "Due Date", "Payment Due", "Credit Period", "Due On",
    ],
    "reference": [
        "Reference", "Ref", "Ref No", "Ref.", "Reference Number",
        "Bill Ref", "Against",
    ],
    "po_number": [
        "PO Number", "PO No", "Purchase Order No", "Order No",
        "Order Number", "PO#",
    ],
}

# Tally ledger group names (primary groups)
TALLY_PRIMARY_GROUPS = [
    "Branch / Divisions",
    "Capital Account",
    "Reserves & Surplus",
    "Current Liabilities",
    "Loans (Liability)",
    "Secured Loans",
    "Unsecured Loans",
    "Bank Accounts",
    "Bank OD A/c",
    "Cash-in-Hand",
    "Current Assets",
    "Deposits (Asset)",
    "Fixed Assets",
    "Investments",
    "Loans & Advances (Asset)",
    "Misc. Expenses (ASSET)",
    "Stock-in-Hand",
    "Sundry Creditors",
    "Sundry Debtors",
    "Duties & Taxes",
    "Provisions",
    "Direct Expenses",
    "Direct Incomes",
    "Indirect Expenses",
    "Indirect Incomes",
    "Sales Accounts",
    "Purchase Accounts",
    "Suspense A/c",
]

# Tally group names that indicate party ledgers
DEBTOR_GROUPS = ["Sundry Debtors"]
CREDITOR_GROUPS = ["Sundry Creditors"]

# Tally group names that indicate tax ledgers
TAX_GROUPS = ["Duties & Taxes"]

# Tally group names that indicate bank/cash ledgers
BANK_GROUPS = ["Bank Accounts", "Bank OD A/c"]
CASH_GROUPS = ["Cash-in-Hand"]

# Tally report type detection signatures
# (column combinations that identify specific report types)
REPORT_SIGNATURES = {
    "day_book": {"date", "voucher_type", "voucher_number"},
    "ledger_vouchers": {"date", "voucher_type", "particulars"},
    "trial_balance": {"particulars", "opening_balance", "closing_balance"},
    "balance_sheet": {"particulars", "amount"},
    "profit_loss": {"particulars", "amount"},
    "stock_summary": {"item_name", "quantity", "rate"},
    "ledger_master": {"particulars", "group"},
    "group_summary": {"group", "amount"},
}
