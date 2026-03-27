"""
Payment Mapper: Tally Receipt/Payment vouchers → Zoho Customer/Vendor Payments.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import CUSTOMER_PAYMENT_FIELD_MAP, VENDOR_PAYMENT_FIELD_MAP
from config.zoho_templates import ZOHO_CUSTOMER_PAYMENTS, ZOHO_VENDOR_PAYMENTS
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.date_normalizer import normalize_date
from normalizers.amount_normalizer import normalize_amount
from normalizers.text_normalizer import normalize_ledger_name, clean_for_excel


class CustomerPaymentMapper(BaseMapper):
    """Tally Receipt vouchers → Zoho Customer Payments."""

    def __init__(self):
        super().__init__(
            field_map=CUSTOMER_PAYMENT_FIELD_MAP,
            zoho_columns=ZOHO_CUSTOMER_PAYMENTS,
            module_name="Customer Payments",
            module_key="customer_payments",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        rows = []
        warnings = []
        skipped = []

        for idx, record in enumerate(records, start=1):
            try:
                row, rw = self._map_receipt(record, idx)
                if row:
                    rows.append(row)
                    warnings.extend(rw)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping customer payment — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _map_receipt(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        row = self._create_empty_row()

        # Customer Name
        party = record.get("PARTYLEDGERNAME") or record.get("particulars", "")
        row["Customer Name"] = normalize_ledger_name(str(party))

        # Payment#
        vch_num = str(record.get("VOUCHERNUMBER") or record.get("voucher_number", "")).strip()
        row["Payment#"] = vch_num

        # Date
        raw_date = record.get("DATE") or record.get("date", "")
        pay_date, dw = normalize_date(str(raw_date))
        if dw:
            warnings.append(f"Row {idx}: {dw}")
        row["Payment Date"] = pay_date or ""

        # Description
        row["Description"] = clean_for_excel(str(record.get("NARRATION") or record.get("narration", "")))

        # Reference
        row["Reference#"] = str(record.get("REFERENCE") or record.get("reference", "")).strip()

        # Currency
        row["Currency"] = str(record.get("CURRENCYNAME") or record.get("currency", "")).strip()
        row["Exchange Rate"] = record.get("EXCHANGERATE") or record.get("exchange_rate", "")

        # Amount: from ledger entries or flat fields
        ledger_entries = record.get("ALLLEDGERENTRIES", [])
        if ledger_entries:
            # Find the bank/cash entry (the deposit account)
            party_name = str(party).strip()
            for entry in ledger_entries:
                ledger_name = str(entry.get("LEDGERNAME", "")).strip()
                if ledger_name != party_name:
                    amt_raw = entry.get("AMOUNT", 0)
                    amt, _ = normalize_amount(amt_raw)
                    row["Amount"] = abs(amt) if amt else ""
                    row["Deposit To"] = ledger_name
                    break
            # If not found, use first entry amount
            if not row["Amount"]:
                amt_raw = ledger_entries[0].get("AMOUNT", 0)
                amt, _ = normalize_amount(amt_raw)
                row["Amount"] = abs(amt) if amt else ""
        else:
            amt_raw = record.get("amount") or record.get("debit") or record.get("credit", "")
            if amt_raw:
                amt, _ = normalize_amount(amt_raw)
                row["Amount"] = abs(amt) if amt else ""

        # Payment Mode (infer from deposit account)
        deposit = str(row.get("Deposit To", "")).lower()
        if "bank" in deposit:
            row["Payment Mode"] = "Bank Transfer"
        elif "cash" in deposit:
            row["Payment Mode"] = "Cash"

        # Fill missing
        w = self._fill_missing_invoice_number(row, idx, "Payment#")
        if w:
            warnings.append(w)
        w = self._fill_missing_party_name(row, idx, "Customer Name")
        if w:
            warnings.append(w)

        return row, warnings


class VendorPaymentMapper(BaseMapper):
    """Tally Payment vouchers → Zoho Vendor Payments."""

    def __init__(self):
        super().__init__(
            field_map=VENDOR_PAYMENT_FIELD_MAP,
            zoho_columns=ZOHO_VENDOR_PAYMENTS,
            module_name="Vendor Payments",
            module_key="vendor_payments",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        rows = []
        warnings = []
        skipped = []

        for idx, record in enumerate(records, start=1):
            try:
                row, rw = self._map_payment(record, idx)
                if row:
                    rows.append(row)
                    warnings.extend(rw)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping vendor payment — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _map_payment(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        row = self._create_empty_row()

        party = record.get("PARTYLEDGERNAME") or record.get("particulars", "")
        row["Vendor Name"] = normalize_ledger_name(str(party))

        vch_num = str(record.get("VOUCHERNUMBER") or record.get("voucher_number", "")).strip()
        row["Payment#"] = vch_num

        raw_date = record.get("DATE") or record.get("date", "")
        pay_date, dw = normalize_date(str(raw_date))
        if dw:
            warnings.append(f"Row {idx}: {dw}")
        row["Payment Date"] = pay_date or ""

        row["Description"] = clean_for_excel(str(record.get("NARRATION") or record.get("narration", "")))
        row["Reference#"] = str(record.get("REFERENCE") or record.get("reference", "")).strip()
        row["Currency"] = str(record.get("CURRENCYNAME") or record.get("currency", "")).strip()
        row["Exchange Rate"] = record.get("EXCHANGERATE") or record.get("exchange_rate", "")

        ledger_entries = record.get("ALLLEDGERENTRIES", [])
        if ledger_entries:
            party_name = str(party).strip()
            for entry in ledger_entries:
                ledger_name = str(entry.get("LEDGERNAME", "")).strip()
                if ledger_name != party_name:
                    amt_raw = entry.get("AMOUNT", 0)
                    amt, _ = normalize_amount(amt_raw)
                    row["Amount"] = abs(amt) if amt else ""
                    row["Paid Through"] = ledger_name
                    break
            if not row["Amount"]:
                amt_raw = ledger_entries[0].get("AMOUNT", 0)
                amt, _ = normalize_amount(amt_raw)
                row["Amount"] = abs(amt) if amt else ""
        else:
            amt_raw = record.get("amount") or record.get("credit") or record.get("debit", "")
            if amt_raw:
                amt, _ = normalize_amount(amt_raw)
                row["Amount"] = abs(amt) if amt else ""

        paid_through = str(row.get("Paid Through", "")).lower()
        if "bank" in paid_through:
            row["Payment Mode"] = "Bank Transfer"
        elif "cash" in paid_through:
            row["Payment Mode"] = "Cash"

        w = self._fill_missing_invoice_number(row, idx, "Payment#")
        if w:
            warnings.append(w)
        w = self._fill_missing_party_name(row, idx, "Vendor Name")
        if w:
            warnings.append(w)

        return row, warnings
