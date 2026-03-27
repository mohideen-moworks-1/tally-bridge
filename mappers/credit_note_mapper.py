"""
Credit Note Mapper: Tally Credit Note vouchers → Zoho Books Credit Notes.
Debit Note Mapper: Tally Debit Note vouchers → Zoho Books Vendor Credits.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import CREDIT_NOTE_FIELD_MAP, VENDOR_CREDIT_FIELD_MAP
from config.zoho_templates import ZOHO_CREDIT_NOTES, ZOHO_VENDOR_CREDITS
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.date_normalizer import normalize_date
from normalizers.amount_normalizer import normalize_amount
from normalizers.text_normalizer import normalize_ledger_name, clean_for_excel
from normalizers.tax_normalizer import extract_tax_from_ledger_name


class CreditNoteMapper(BaseMapper):
    """Tally Credit Notes → Zoho Credit Notes (customer-side)."""

    def __init__(self):
        super().__init__(
            field_map=CREDIT_NOTE_FIELD_MAP,
            zoho_columns=ZOHO_CREDIT_NOTES,
            module_name="Credit Notes",
            module_key="credit_notes",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        rows = []
        warnings = []
        skipped = []

        for idx, record in enumerate(records, start=1):
            try:
                vrows, vwarns = self._map_voucher(record, idx)
                rows.extend(vrows)
                warnings.extend(vwarns)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping credit note — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _map_voucher(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        rows = []

        customer = normalize_ledger_name(str(record.get("PARTYLEDGERNAME") or record.get("particulars", "")))
        vch_num = str(record.get("VOUCHERNUMBER") or record.get("voucher_number", "")).strip()
        raw_date = record.get("DATE") or record.get("date", "")
        cn_date, dw = normalize_date(str(raw_date))
        if dw:
            warnings.append(f"Row {idx}: {dw}")

        narration = clean_for_excel(str(record.get("NARRATION") or record.get("narration", "")))
        currency = record.get("CURRENCYNAME") or record.get("currency", "")
        exchange_rate = record.get("EXCHANGERATE") or record.get("exchange_rate", "")

        inventory_entries = record.get("ALLINVENTORYENTRIES", [])
        ledger_entries = record.get("ALLLEDGERENTRIES", [])

        if inventory_entries:
            for entry in inventory_entries:
                row = self._create_empty_row()
                row["Customer Name"] = customer
                row["CreditNote#"] = vch_num
                row["CreditNote Date"] = cn_date or ""
                row["Currency"] = currency
                row["Exchange Rate"] = exchange_rate
                row["Notes"] = narration
                row["Item Name"] = normalize_ledger_name(str(entry.get("STOCKITEMNAME", "")))
                qty, _ = normalize_amount(entry.get("BILLEDQTY", ""))
                row["Quantity"] = abs(qty) if qty else 1
                rate, _ = normalize_amount(entry.get("RATE", ""))
                row["Item Price"] = abs(rate) if rate else ""
                amt, _ = normalize_amount(entry.get("AMOUNT", ""))
                row["Item Total"] = abs(amt) if amt else ""
                row["Usage unit"] = str(entry.get("UNIT", "")).strip()
                rows.append(row)
        elif ledger_entries:
            for entry in ledger_entries:
                ledger_name = str(entry.get("LEDGERNAME", ""))
                if ledger_name == customer:
                    continue
                tax_info = extract_tax_from_ledger_name(ledger_name)
                if tax_info[0]:
                    continue
                row = self._create_empty_row()
                row["Customer Name"] = customer
                row["CreditNote#"] = vch_num
                row["CreditNote Date"] = cn_date or ""
                row["Currency"] = currency
                row["Exchange Rate"] = exchange_rate
                row["Notes"] = narration
                row["Item Name"] = normalize_ledger_name(ledger_name)
                amt, _ = normalize_amount(entry.get("AMOUNT", 0))
                row["Item Price"] = abs(amt) if amt else ""
                row["Item Total"] = abs(amt) if amt else ""
                row["Quantity"] = 1
                rows.append(row)
        else:
            row = self._create_empty_row()
            row["Customer Name"] = customer
            row["CreditNote#"] = vch_num
            row["CreditNote Date"] = cn_date or ""
            row["Currency"] = currency
            row["Exchange Rate"] = exchange_rate
            row["Notes"] = narration
            row["Item Name"] = "Credit Note Item"
            amt_raw = record.get("amount") or record.get("debit", "")
            if amt_raw:
                amt, _ = normalize_amount(amt_raw)
                row["Item Price"] = abs(amt) if amt else ""
                row["Item Total"] = abs(amt) if amt else ""
            row["Quantity"] = 1
            rows.append(row)

        for r in rows:
            w = self._fill_missing_invoice_number(r, idx, "CreditNote#")
            if w:
                warnings.append(w)
            w = self._fill_missing_party_name(r, idx, "Customer Name")
            if w:
                warnings.append(w)

        return rows, warnings


class VendorCreditMapper(BaseMapper):
    """Tally Debit Notes → Zoho Vendor Credits (vendor-side)."""

    def __init__(self):
        super().__init__(
            field_map=VENDOR_CREDIT_FIELD_MAP,
            zoho_columns=ZOHO_VENDOR_CREDITS,
            module_name="Vendor Credits",
            module_key="vendor_credits",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        rows = []
        warnings = []
        skipped = []

        for idx, record in enumerate(records, start=1):
            try:
                vrows, vwarns = self._map_voucher(record, idx)
                rows.extend(vrows)
                warnings.extend(vwarns)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping vendor credit — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _map_voucher(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        rows = []

        vendor = normalize_ledger_name(str(record.get("PARTYLEDGERNAME") or record.get("particulars", "")))
        vch_num = str(record.get("VOUCHERNUMBER") or record.get("voucher_number", "")).strip()
        raw_date = record.get("DATE") or record.get("date", "")
        vc_date, dw = normalize_date(str(raw_date))
        if dw:
            warnings.append(f"Row {idx}: {dw}")

        narration = clean_for_excel(str(record.get("NARRATION") or record.get("narration", "")))
        currency = record.get("CURRENCYNAME") or record.get("currency", "")
        exchange_rate = record.get("EXCHANGERATE") or record.get("exchange_rate", "")

        inventory_entries = record.get("ALLINVENTORYENTRIES", [])
        ledger_entries = record.get("ALLLEDGERENTRIES", [])

        if inventory_entries:
            for entry in inventory_entries:
                row = self._create_empty_row()
                row["Vendor Name"] = vendor
                row["VendorCredit#"] = vch_num
                row["VendorCredit Date"] = vc_date or ""
                row["Currency"] = currency
                row["Exchange Rate"] = exchange_rate
                row["Notes"] = narration
                row["Item Name"] = normalize_ledger_name(str(entry.get("STOCKITEMNAME", "")))
                qty, _ = normalize_amount(entry.get("BILLEDQTY", ""))
                row["Quantity"] = abs(qty) if qty else 1
                rate, _ = normalize_amount(entry.get("RATE", ""))
                row["Item Price"] = abs(rate) if rate else ""
                amt, _ = normalize_amount(entry.get("AMOUNT", ""))
                row["Item Total"] = abs(amt) if amt else ""
                row["Unit"] = str(entry.get("UNIT", "")).strip()
                rows.append(row)
        elif ledger_entries:
            for entry in ledger_entries:
                ledger_name = str(entry.get("LEDGERNAME", ""))
                if ledger_name == vendor:
                    continue
                tax_info = extract_tax_from_ledger_name(ledger_name)
                if tax_info[0]:
                    continue
                row = self._create_empty_row()
                row["Vendor Name"] = vendor
                row["VendorCredit#"] = vch_num
                row["VendorCredit Date"] = vc_date or ""
                row["Currency"] = currency
                row["Exchange Rate"] = exchange_rate
                row["Notes"] = narration
                row["Item Name"] = normalize_ledger_name(ledger_name)
                amt, _ = normalize_amount(entry.get("AMOUNT", 0))
                row["Item Price"] = abs(amt) if amt else ""
                row["Item Total"] = abs(amt) if amt else ""
                row["Quantity"] = 1
                rows.append(row)
        else:
            row = self._create_empty_row()
            row["Vendor Name"] = vendor
            row["VendorCredit#"] = vch_num
            row["VendorCredit Date"] = vc_date or ""
            row["Currency"] = currency
            row["Exchange Rate"] = exchange_rate
            row["Notes"] = narration
            row["Item Name"] = "Vendor Credit Item"
            amt_raw = record.get("amount") or record.get("credit", "")
            if amt_raw:
                amt, _ = normalize_amount(amt_raw)
                row["Item Price"] = abs(amt) if amt else ""
                row["Item Total"] = abs(amt) if amt else ""
            row["Quantity"] = 1
            rows.append(row)

        for r in rows:
            w = self._fill_missing_invoice_number(r, idx, "VendorCredit#")
            if w:
                warnings.append(w)
            w = self._fill_missing_party_name(r, idx, "Vendor Name")
            if w:
                warnings.append(w)

        return rows, warnings
