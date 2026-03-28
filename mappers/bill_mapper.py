"""
Bill Mapper: Tally Purchase vouchers → Zoho Books Bills.

Mirrors the invoice mapper structure but for the purchase side.
Vendor Name instead of Customer Name, Bill# instead of Invoice#, etc.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import BILL_FIELD_MAP
from config.zoho_templates import ZOHO_BILLS
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.date_normalizer import normalize_date
from normalizers.amount_normalizer import normalize_amount
from normalizers.text_normalizer import normalize_ledger_name, clean_for_excel
from normalizers.tax_normalizer import extract_tax_from_ledger_name


class BillMapper(BaseMapper):

    def __init__(self):
        super().__init__(
            field_map=BILL_FIELD_MAP,
            zoho_columns=ZOHO_BILLS,
            module_name="Bills",
            module_key="bills",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        options = options or {}
        rows = []
        warnings = []
        skipped = []

        grouped = self._group_csv_records(records)

        for idx, record in enumerate(grouped, start=1):
            try:
                voucher_rows, voucher_warnings = self._map_voucher(record, idx)
                rows.extend(voucher_rows)
                warnings.extend(voucher_warnings)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping bill — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _group_csv_records(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Group flat records by voucher number for Day Book / XML format."""
        if not records:
            return records
        first = records[0]
        if isinstance(first.get("ALLLEDGERENTRIES"), list) or isinstance(first.get("ALLINVENTORYENTRIES"), list):
            return records

        from collections import OrderedDict
        groups = OrderedDict()
        for rec in records:
            vnum = str(rec.get("voucher_number", "")).strip()
            if not vnum:
                groups[id(rec)] = [rec]
            else:
                groups.setdefault(vnum, []).append(rec)

        result = []
        for vnum, recs in groups.items():
            if len(recs) == 1:
                result.append(recs[0])
            else:
                compound = dict(recs[0])
                inv_entries = []
                ledger_entries = []
                party_name = compound.get("party_ledger") or compound.get("PARTYLEDGERNAME", "")

                for r in recs:
                    if r.get("item_name") and r.get("rate") is not None:
                        inv_entries.append({
                            "STOCKITEMNAME": r.get("item_name", ""),
                            "RATE": r.get("rate", ""),
                            "BILLEDQTY": r.get("billed_qty") or r.get("quantity", ""),
                            "AMOUNT": -(abs(r.get("amount", 0))) if r.get("amount") else "",
                            "UNIT": r.get("unit", ""),
                        })
                    elif r.get("ledger_name"):
                        entry = {
                            "LEDGERNAME": r.get("ledger_name", ""),
                            "AMOUNT": -r.get("debit", 0) if r.get("debit") else r.get("credit", 0),
                            "ISDEEMEDPOSITIVE": "Yes" if r.get("is_deemed_positive") or r.get("is_debit") else "No",
                            "_group": "",
                        }
                        ledger_entries.append(entry)
                        if not party_name and not r.get("is_deemed_positive") and not r.get("is_debit"):
                            party_name = r.get("ledger_name", "")
                    else:
                        dr = r.get("debit", 0)
                        cr = r.get("credit", 0)
                        name = str(r.get("particulars", "")).strip()
                        entry = {"LEDGERNAME": name, "_group": ""}
                        if cr and not party_name:
                            entry["AMOUNT"] = float(cr)
                            entry["ISDEEMEDPOSITIVE"] = "No"
                            party_name = name
                        elif dr:
                            entry["AMOUNT"] = -float(dr)
                            entry["ISDEEMEDPOSITIVE"] = "Yes"
                        elif cr:
                            entry["AMOUNT"] = float(cr)
                            entry["ISDEEMEDPOSITIVE"] = "No"
                        ledger_entries.append(entry)

                if inv_entries:
                    compound["ALLINVENTORYENTRIES"] = inv_entries
                if ledger_entries:
                    compound["ALLLEDGERENTRIES"] = ledger_entries
                if party_name:
                    compound["PARTYLEDGERNAME"] = party_name
                    compound["particulars"] = party_name
                result.append(compound)
        return result

    def _map_voucher(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        rows = []

        vendor = record.get("PARTYLEDGERNAME") or record.get("party_ledger") or record.get("particulars", "")
        vendor = normalize_ledger_name(str(vendor))

        vch_number = str(record.get("VOUCHERNUMBER") or record.get("voucher_number", "")).strip()

        raw_date = record.get("DATE") or record.get("date", "")
        bill_date, date_warn = normalize_date(str(raw_date))
        if date_warn:
            warnings.append(f"Row {idx}: {date_warn}")

        raw_due = record.get("DUE_DATE") or record.get("due_date", "")
        due_date = None
        if raw_due:
            due_date, due_warn = normalize_date(str(raw_due))
            if due_warn:
                warnings.append(f"Row {idx}: Due date — {due_warn}")

        narration = clean_for_excel(str(record.get("NARRATION") or record.get("narration", "")))
        currency = record.get("CURRENCYNAME") or record.get("currency", "")
        exchange_rate = record.get("EXCHANGERATE") or record.get("exchange_rate", "")
        po_number = record.get("PO_NUMBER") or record.get("po_number", "")

        inventory_entries = record.get("ALLINVENTORYENTRIES", [])
        ledger_entries = record.get("ALLLEDGERENTRIES", [])

        if inventory_entries:
            for entry in inventory_entries:
                row = self._create_empty_row()
                row["Vendor Name"] = vendor
                row["Bill#"] = vch_number
                row["Bill Date"] = bill_date or ""
                row["Due Date"] = due_date or ""
                row["PO Number"] = po_number
                row["Currency"] = currency
                row["Exchange Rate"] = exchange_rate
                row["Notes"] = narration

                row["Item Name"] = normalize_ledger_name(str(entry.get("STOCKITEMNAME", "")))
                row["Item Description"] = clean_for_excel(str(entry.get("DESCRIPTION", "")))

                qty_raw = entry.get("BILLEDQTY") or entry.get("ACTUALQTY", "")
                qty, _ = normalize_amount(qty_raw)
                row["Quantity"] = abs(qty) if qty else ""

                rate_raw = entry.get("RATE", "")
                rate, _ = normalize_amount(rate_raw)
                row["Item Price"] = abs(rate) if rate else ""

                amt_raw = entry.get("AMOUNT", "")
                amt, _ = normalize_amount(amt_raw)
                row["Item Total"] = abs(amt) if amt else ""

                row["Unit"] = str(entry.get("UNIT", "")).strip()
                rows.append(row)

            # Extract tax
            tax_name, tax_rate = self._extract_tax(ledger_entries)
            if tax_name:
                for r in rows:
                    r["Tax Name"] = tax_name
                    r["Tax%"] = tax_rate if tax_rate else ""

        elif ledger_entries:
            line_entries = []
            tax_entries = []

            for entry in ledger_entries:
                ledger_name = str(entry.get("LEDGERNAME", ""))
                tax_info = extract_tax_from_ledger_name(ledger_name)
                if tax_info[0]:
                    tax_entries.append((entry, tax_info))
                elif ledger_name != vendor:
                    line_entries.append(entry)

            if not line_entries:
                line_entries = [e for e in ledger_entries if str(e.get("LEDGERNAME", "")) != vendor]

            for entry in line_entries:
                row = self._create_empty_row()
                row["Vendor Name"] = vendor
                row["Bill#"] = vch_number
                row["Bill Date"] = bill_date or ""
                row["Due Date"] = due_date or ""
                row["PO Number"] = po_number
                row["Currency"] = currency
                row["Exchange Rate"] = exchange_rate
                row["Notes"] = narration
                row["Item Name"] = normalize_ledger_name(str(entry.get("LEDGERNAME", "")))

                amt_raw = entry.get("AMOUNT", 0)
                amt, _ = normalize_amount(amt_raw)
                row["Item Price"] = abs(amt) if amt else ""
                row["Item Total"] = abs(amt) if amt else ""
                row["Quantity"] = 1
                rows.append(row)

            if tax_entries and rows:
                combined_rate = sum(tr for _, (_, tr) in tax_entries if tr)
                tax_display = " + ".join(tn for _, (tn, _) in tax_entries if tn)
                for r in rows:
                    r["Tax Name"] = tax_display
                    r["Tax%"] = combined_rate if combined_rate else ""
        else:
            # CSV flat record
            row = self._create_empty_row()
            row["Vendor Name"] = vendor
            row["Bill#"] = vch_number
            row["Bill Date"] = bill_date or ""
            row["Due Date"] = due_date or ""
            row["PO Number"] = po_number
            row["Currency"] = currency
            row["Exchange Rate"] = exchange_rate
            row["Notes"] = narration

            item_name = record.get("item_name") or record.get("STOCKITEMNAME", "")
            row["Item Name"] = normalize_ledger_name(str(item_name)) if item_name else "General Purchase"

            qty_raw = record.get("quantity") or ""
            if qty_raw:
                qty, _ = normalize_amount(qty_raw)
                row["Quantity"] = abs(qty) if qty else 1
            else:
                row["Quantity"] = 1

            rate_raw = record.get("rate") or ""
            if rate_raw:
                rate, _ = normalize_amount(rate_raw)
                row["Item Price"] = abs(rate) if rate else ""

            amt_raw = record.get("credit") or record.get("amount") or record.get("AMOUNT", "")
            if amt_raw:
                amt, _ = normalize_amount(amt_raw)
                row["Item Total"] = abs(amt) if amt else ""
                if not row["Item Price"]:
                    row["Item Price"] = abs(amt) if amt else ""

            row["Unit"] = str(record.get("unit", "")).strip()
            rows.append(row)

        # Fill missing mandatory fields
        for r in rows:
            w = self._fill_missing_invoice_number(r, idx, "Bill#")
            if w:
                warnings.append(w)
            w = self._fill_missing_party_name(r, idx, "Vendor Name")
            if w:
                warnings.append(w)
            if not r.get("Item Name") or str(r["Item Name"]).strip() == "":
                r["Item Name"] = "General Purchase"
                warnings.append(f"Row {idx}: Missing Item Name, set to 'General Purchase'")

        return rows, warnings

    def _extract_tax(self, entries: list) -> tuple:
        tax_names = []
        total_rate = 0
        for entry in entries:
            ledger_name = str(entry.get("LEDGERNAME", ""))
            tname, trate = extract_tax_from_ledger_name(ledger_name)
            if tname:
                tax_names.append(tname)
                if trate:
                    total_rate += trate
        if tax_names:
            return " + ".join(tax_names), total_rate
        return None, None
