"""
Journal Mapper: Tally Journal vouchers → Zoho Books Manual Journals.

Each ALLLEDGERENTRIES in a Tally journal voucher becomes a row with either
Debit or Credit populated. All rows in one voucher share the same Journal#.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import JOURNAL_FIELD_MAP
from config.zoho_templates import ZOHO_MANUAL_JOURNALS
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.date_normalizer import normalize_date
from normalizers.amount_normalizer import normalize_amount
from normalizers.text_normalizer import normalize_ledger_name, clean_for_excel


class JournalMapper(BaseMapper):

    def __init__(self):
        super().__init__(
            field_map=JOURNAL_FIELD_MAP,
            zoho_columns=ZOHO_MANUAL_JOURNALS,
            module_name="Manual Journals",
            module_key="manual_journals",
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
                warnings.append(f"Row {idx}: Error mapping journal — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _group_csv_records(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Group flat records by voucher number for Day Book / XML format."""
        if not records:
            return records
        first = records[0]
        if isinstance(first.get("ALLLEDGERENTRIES"), list):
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
                entries = []
                for r in recs:
                    if r.get("ledger_name"):
                        # XML-flattened record
                        entry = {
                            "LEDGERNAME": r.get("ledger_name", ""),
                            "AMOUNT": -r.get("debit", 0) if r.get("debit") else r.get("credit", 0),
                            "ISDEEMEDPOSITIVE": "Yes" if r.get("is_deemed_positive") or r.get("is_debit") else "No",
                        }
                    else:
                        # CSV Day Book style
                        dr = r.get("debit", 0)
                        cr = r.get("credit", 0)
                        name = str(r.get("particulars", "")).strip()
                        entry = {"LEDGERNAME": name}
                        if dr:
                            entry["AMOUNT"] = -float(dr)
                            entry["ISDEEMEDPOSITIVE"] = "Yes"
                        elif cr:
                            entry["AMOUNT"] = float(cr)
                            entry["ISDEEMEDPOSITIVE"] = "No"
                    entries.append(entry)
                compound["ALLLEDGERENTRIES"] = entries
                result.append(compound)
        return result

    def _map_voucher(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        rows = []

        # Voucher-level fields
        raw_date = record.get("DATE") or record.get("date", "")
        journal_date, date_warn = normalize_date(str(raw_date))
        if date_warn:
            warnings.append(f"Row {idx}: {date_warn}")

        journal_num = str(record.get("VOUCHERNUMBER") or record.get("voucher_number", "")).strip()
        reference = str(record.get("REFERENCE") or record.get("reference", "")).strip()
        narration = clean_for_excel(str(record.get("NARRATION") or record.get("narration", "")))
        currency = record.get("CURRENCYNAME") or record.get("currency", "")
        exchange_rate = record.get("EXCHANGERATE") or record.get("exchange_rate", "")
        cost_centre = record.get("COSTCENTRENAME") or record.get("cost_centre", "")

        ledger_entries = record.get("ALLLEDGERENTRIES", [])

        if ledger_entries:
            # XML-style: expand each ledger entry into a journal row
            total_debit = 0.0
            total_credit = 0.0

            for entry in ledger_entries:
                row = self._create_empty_row()
                row["Journal Date"] = journal_date or ""
                row["Journal#"] = journal_num
                row["Reference#"] = reference
                row["Notes"] = narration
                row["Currency"] = currency
                row["Exchange Rate"] = exchange_rate
                row["Project Name"] = cost_centre

                ledger_name = normalize_ledger_name(str(entry.get("LEDGERNAME", "")))
                row["Account"] = ledger_name
                row["Description"] = clean_for_excel(str(entry.get("NARRATION", "")))

                # Contact: if it's a party ledger
                is_party = entry.get("_is_party", False)
                if is_party:
                    row["Contact"] = ledger_name

                # Tally XML convention: negative AMOUNT = debit, positive = credit
                amt_raw = entry.get("AMOUNT", 0)
                amt, amt_warn = normalize_amount(amt_raw)
                if amt_warn:
                    warnings.append(f"Row {idx}: Amount for '{ledger_name}' — {amt_warn}")

                is_deemed_positive = str(entry.get("ISDEEMEDPOSITIVE", "")).strip().upper()

                if is_deemed_positive == "YES" or amt < 0:
                    row["Debit"] = abs(amt)
                    row["Credit"] = ""
                    total_debit += abs(amt)
                else:
                    row["Debit"] = ""
                    row["Credit"] = abs(amt)
                    total_credit += abs(amt)

                # Cost centre from entry level
                entry_cc = entry.get("COSTCENTRENAME", "")
                if entry_cc:
                    row["Project Name"] = str(entry_cc).strip()

                rows.append(row)

            # Balance check
            if abs(total_debit - total_credit) > 0.01:
                warnings.append(
                    f"Row {idx}: Journal '{journal_num}' is unbalanced — "
                    f"Debit={total_debit:.2f}, Credit={total_credit:.2f}, "
                    f"Difference={abs(total_debit - total_credit):.2f}"
                )
        else:
            # CSV-style: single row with debit/credit columns
            row = self._create_empty_row()
            row["Journal Date"] = journal_date or ""
            row["Journal#"] = journal_num
            row["Reference#"] = reference
            row["Notes"] = narration
            row["Currency"] = currency
            row["Exchange Rate"] = exchange_rate
            row["Project Name"] = cost_centre

            account = record.get("particulars") or record.get("LEDGERNAME", "")
            row["Account"] = normalize_ledger_name(str(account))

            # Debit
            dr_raw = record.get("debit") or record.get("Dr", "")
            if dr_raw:
                dr, _ = normalize_amount(dr_raw)
                row["Debit"] = abs(dr) if dr else ""
            else:
                row["Debit"] = ""

            # Credit
            cr_raw = record.get("credit") or record.get("Cr", "")
            if cr_raw:
                cr, _ = normalize_amount(cr_raw)
                row["Credit"] = abs(cr) if cr else ""
            else:
                row["Credit"] = ""

            # If neither debit nor credit, use amount with sign
            if not row["Debit"] and not row["Credit"]:
                amt_raw = record.get("amount") or record.get("AMOUNT", "")
                if amt_raw:
                    amt, _ = normalize_amount(amt_raw)
                    if amt < 0:
                        row["Debit"] = abs(amt)
                    elif amt > 0:
                        row["Credit"] = amt

            rows.append(row)

        # Fill missing journal number
        for r in rows:
            w = self._fill_missing_invoice_number(r, idx, "Journal#")
            if w:
                warnings.append(w)

        return rows, warnings
