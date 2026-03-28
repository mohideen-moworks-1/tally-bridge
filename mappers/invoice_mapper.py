"""
Invoice Mapper: Tally Sales vouchers → Zoho Books Invoices.

Handles both inventory-mode (with stock items) and voucher-mode (ledger entries only) sales.
Each line item in a Tally voucher becomes a separate row in the Zoho output,
sharing the same Invoice#, Customer Name, and Invoice Date.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import INVOICE_FIELD_MAP
from config.zoho_templates import ZOHO_INVOICES
from config.tally_constants import TAX_GROUPS
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.date_normalizer import normalize_date
from normalizers.amount_normalizer import normalize_amount
from normalizers.text_normalizer import normalize_ledger_name, clean_for_excel
from normalizers.tax_normalizer import extract_tax_from_ledger_name


class InvoiceMapper(BaseMapper):

    def __init__(self):
        super().__init__(
            field_map=INVOICE_FIELD_MAP,
            zoho_columns=ZOHO_INVOICES,
            module_name="Invoices",
            module_key="invoices",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        options = options or {}
        rows = []
        warnings = []
        skipped = []

        # If records are CSV-style flat (no ALLLEDGERENTRIES), group by voucher number
        # to reconstruct compound vouchers from Day Book format
        grouped = self._group_csv_records(records)

        for idx, record in enumerate(grouped, start=1):
            try:
                voucher_rows, voucher_warnings = self._map_voucher(record, idx)
                rows.extend(voucher_rows)
                warnings.extend(voucher_warnings)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping voucher — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _group_csv_records(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Group flat records by voucher number into compound voucher dicts.

        Handles both CSV Day Book format and XML-flattened records.
        Records with ALLLEDGERENTRIES already set are returned as-is.
        """
        if not records:
            return records
        # Check if already structured (pre-grouped XML with list sub-entries)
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
                # Combine into compound voucher
                compound = dict(recs[0])
                inv_entries = []
                ledger_entries = []
                party_name = compound.get("party_ledger") or compound.get("PARTYLEDGERNAME", "")

                for r in recs:
                    # XML-flattened records have item_name for inventory entries
                    if r.get("item_name") and r.get("rate") is not None:
                        inv_entries.append({
                            "STOCKITEMNAME": r.get("item_name", ""),
                            "RATE": r.get("rate", ""),
                            "BILLEDQTY": r.get("billed_qty") or r.get("quantity", ""),
                            "AMOUNT": -(abs(r.get("amount", 0))) if r.get("amount") else "",
                            "UNIT": r.get("unit", ""),
                        })
                    elif r.get("ledger_name"):
                        # XML-flattened ledger entry
                        entry = {
                            "LEDGERNAME": r.get("ledger_name", ""),
                            "AMOUNT": -r.get("debit", 0) if r.get("debit") else r.get("credit", 0),
                            "ISDEEMEDPOSITIVE": "Yes" if r.get("is_deemed_positive") or r.get("is_debit") else "No",
                            "_group": "",
                        }
                        ledger_entries.append(entry)
                        if not party_name and r.get("is_deemed_positive"):
                            party_name = r.get("ledger_name", "")
                    else:
                        # CSV Day Book style
                        dr = r.get("debit", 0)
                        cr = r.get("credit", 0)
                        name = str(r.get("particulars", "")).strip()
                        entry = {"LEDGERNAME": name, "_group": ""}
                        if dr:
                            entry["AMOUNT"] = -float(dr)
                            entry["ISDEEMEDPOSITIVE"] = "Yes"
                            if not party_name:
                                party_name = name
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
        """Map a single Tally sales voucher to one or more Zoho invoice rows."""
        warnings = []
        rows = []

        # Extract voucher-level fields
        customer = record.get("PARTYLEDGERNAME") or record.get("party_ledger") or record.get("particulars", "")
        customer = normalize_ledger_name(str(customer))

        vch_number = record.get("VOUCHERNUMBER") or record.get("voucher_number", "")
        vch_number = str(vch_number).strip()

        raw_date = record.get("DATE") or record.get("date", "")
        inv_date, date_warn = normalize_date(str(raw_date))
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

        # Check for inventory entries (XML parsed vouchers)
        inventory_entries = record.get("ALLINVENTORYENTRIES", [])
        ledger_entries = record.get("ALLLEDGERENTRIES", [])

        if inventory_entries:
            # Inventory-mode: each stock item becomes a row
            for entry in inventory_entries:
                row = self._create_empty_row()
                row["Customer Name"] = customer
                row["Invoice#"] = vch_number
                row["Invoice Date"] = inv_date or ""
                row["Due Date"] = due_date or ""
                row["PO Number"] = po_number
                row["Currency"] = currency
                row["Exchange Rate"] = exchange_rate
                row["Notes"] = narration

                row["Item Name"] = normalize_ledger_name(str(entry.get("STOCKITEMNAME", "")))
                row["Item Description"] = clean_for_excel(str(entry.get("DESCRIPTION", "")))

                qty_raw = entry.get("BILLEDQTY") or entry.get("ACTUALQTY", "")
                qty, qty_warn = normalize_amount(qty_raw)
                if qty_warn:
                    warnings.append(f"Row {idx}: Quantity — {qty_warn}")
                row["Quantity"] = abs(qty) if qty else ""

                rate_raw = entry.get("RATE", "")
                rate, rate_warn = normalize_amount(rate_raw)
                if rate_warn:
                    warnings.append(f"Row {idx}: Rate — {rate_warn}")
                row["Item Price"] = abs(rate) if rate else ""

                amt_raw = entry.get("AMOUNT", "")
                amt, amt_warn = normalize_amount(amt_raw)
                if amt_warn:
                    warnings.append(f"Row {idx}: Amount — {amt_warn}")
                row["Item Total"] = abs(amt) if amt else ""

                row["Usage unit"] = str(entry.get("UNIT", "")).strip()

                rows.append(row)

            # Extract tax from ledger entries
            tax_name, tax_rate, tax_amount = self._extract_tax_from_ledger_entries(ledger_entries)
            if tax_name and rows:
                for r in rows:
                    if r["Invoice#"] == vch_number:
                        r["Tax Name"] = tax_name
                        r["Tax%"] = tax_rate if tax_rate else ""

        elif ledger_entries:
            # Voucher-mode: non-inventory invoice
            # Separate party entry from income/expense entries
            party_entries = []
            line_entries = []
            tax_entries = []

            for entry in ledger_entries:
                ledger_name = str(entry.get("LEDGERNAME", ""))
                group = str(entry.get("_group", "")).strip()
                tax_info = extract_tax_from_ledger_name(ledger_name)

                if tax_info[0]:
                    tax_entries.append((entry, tax_info))
                elif ledger_name == customer or group in ("Sundry Debtors",):
                    party_entries.append(entry)
                else:
                    line_entries.append(entry)

            if not line_entries:
                # Fallback: treat all non-party entries as line items
                line_entries = [e for e in ledger_entries if str(e.get("LEDGERNAME", "")) != customer]

            for entry in line_entries:
                row = self._create_empty_row()
                row["Customer Name"] = customer
                row["Invoice#"] = vch_number
                row["Invoice Date"] = inv_date or ""
                row["Due Date"] = due_date or ""
                row["PO Number"] = po_number
                row["Currency"] = currency
                row["Exchange Rate"] = exchange_rate
                row["Notes"] = narration

                row["Item Name"] = normalize_ledger_name(str(entry.get("LEDGERNAME", "")))

                amt_raw = entry.get("AMOUNT", 0)
                amt, amt_warn = normalize_amount(amt_raw)
                if amt_warn:
                    warnings.append(f"Row {idx}: Amount — {amt_warn}")
                row["Item Price"] = abs(amt) if amt else ""
                row["Item Total"] = abs(amt) if amt else ""
                row["Quantity"] = 1

                rows.append(row)

            # Apply tax info from tax entries
            if tax_entries and rows:
                total_tax = 0
                combined_rate = 0
                tax_names = []
                for entry, (tname, trate) in tax_entries:
                    amt_raw = entry.get("AMOUNT", 0)
                    amt, _ = normalize_amount(amt_raw)
                    total_tax += abs(amt)
                    if trate:
                        combined_rate += trate
                    tax_names.append(tname)

                tax_display = " + ".join(tax_names) if tax_names else ""
                for r in rows:
                    if r["Invoice#"] == vch_number:
                        r["Tax Name"] = tax_display
                        r["Tax%"] = combined_rate if combined_rate else ""

        else:
            # CSV-style flat record: one row per record
            row = self._create_empty_row()
            row["Customer Name"] = customer
            row["Invoice#"] = vch_number
            row["Invoice Date"] = inv_date or ""
            row["Due Date"] = due_date or ""
            row["PO Number"] = po_number
            row["Currency"] = currency
            row["Exchange Rate"] = exchange_rate
            row["Notes"] = narration

            item_name = record.get("item_name") or record.get("STOCKITEMNAME", "")
            row["Item Name"] = normalize_ledger_name(str(item_name)) if item_name else "General Sales"

            qty_raw = record.get("quantity") or record.get("BILLEDQTY", "")
            if qty_raw:
                qty, _ = normalize_amount(qty_raw)
                row["Quantity"] = abs(qty) if qty else 1
            else:
                row["Quantity"] = 1

            rate_raw = record.get("rate") or record.get("RATE", "")
            if rate_raw:
                rate, _ = normalize_amount(rate_raw)
                row["Item Price"] = abs(rate) if rate else ""

            # Amount from debit or amount column
            amt_raw = record.get("debit") or record.get("amount") or record.get("AMOUNT", "")
            if amt_raw:
                amt, _ = normalize_amount(amt_raw)
                row["Item Total"] = abs(amt) if amt else ""
                if not row["Item Price"]:
                    row["Item Price"] = abs(amt) if amt else ""

            unit = record.get("unit") or record.get("UNIT", "")
            row["Usage unit"] = str(unit).strip()

            rows.append(row)

        # Fill missing mandatory fields
        for r in rows:
            w = self._fill_missing_invoice_number(r, idx, "Invoice#")
            if w:
                warnings.append(w)
            w = self._fill_missing_party_name(r, idx, "Customer Name")
            if w:
                warnings.append(w)
            if not r.get("Item Name") or str(r["Item Name"]).strip() == "":
                r["Item Name"] = "General Sales"
                warnings.append(f"Row {idx}: Missing Item Name, set to 'General Sales'")

        return rows, warnings

    def _extract_tax_from_ledger_entries(self, entries: list) -> tuple:
        """Extract combined tax name, rate, and amount from ledger entries."""
        tax_name_parts = []
        total_rate = 0
        total_amount = 0

        for entry in entries:
            ledger_name = str(entry.get("LEDGERNAME", ""))
            tname, trate = extract_tax_from_ledger_name(ledger_name)
            if tname:
                amt_raw = entry.get("AMOUNT", 0)
                amt, _ = normalize_amount(amt_raw)
                total_amount += abs(amt)
                if trate:
                    total_rate += trate
                tax_name_parts.append(tname)

        if tax_name_parts:
            return " + ".join(tax_name_parts), total_rate, total_amount
        return None, None, 0
