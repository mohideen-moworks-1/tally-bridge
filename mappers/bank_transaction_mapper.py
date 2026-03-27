"""
Bank Transaction Mapper: Tally Contra/Bank vouchers → Zoho Books Bank Transactions.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import BANK_TRANSACTION_FIELD_MAP
from config.zoho_templates import ZOHO_BANK_TRANSACTIONS
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.date_normalizer import normalize_date
from normalizers.amount_normalizer import normalize_amount
from normalizers.text_normalizer import normalize_ledger_name, clean_for_excel


class BankTransactionMapper(BaseMapper):

    def __init__(self):
        super().__init__(
            field_map=BANK_TRANSACTION_FIELD_MAP,
            zoho_columns=ZOHO_BANK_TRANSACTIONS,
            module_name="Bank Transactions",
            module_key="bank_transactions",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        rows = []
        warnings = []
        skipped = []

        for idx, record in enumerate(records, start=1):
            try:
                vrows, vwarns = self._map_transaction(record, idx)
                rows.extend(vrows)
                warnings.extend(vwarns)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping bank transaction — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _map_transaction(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        rows = []

        raw_date = record.get("DATE") or record.get("date", "")
        txn_date, dw = normalize_date(str(raw_date))
        if dw:
            warnings.append(f"Row {idx}: {dw}")

        ref = str(record.get("VOUCHERNUMBER") or record.get("voucher_number", "")).strip()
        narration = clean_for_excel(str(record.get("NARRATION") or record.get("narration", "")))
        currency = record.get("CURRENCYNAME") or record.get("currency", "")

        ledger_entries = record.get("ALLLEDGERENTRIES", [])

        if ledger_entries:
            # Each ledger entry becomes a bank transaction row
            for entry in ledger_entries:
                row = self._create_empty_row()
                row["Transaction Date"] = txn_date or ""
                row["Reference Number"] = ref
                row["Description"] = narration
                row["Currency"] = currency

                ledger_name = normalize_ledger_name(str(entry.get("LEDGERNAME", "")))
                row["Account Name"] = ledger_name
                row["Payee"] = ledger_name

                amt_raw = entry.get("AMOUNT", 0)
                amt, _ = normalize_amount(amt_raw)

                is_deemed_positive = str(entry.get("ISDEEMEDPOSITIVE", "")).strip().upper()
                if is_deemed_positive == "YES" or amt < 0:
                    row["Debit"] = abs(amt)
                    row["Credit"] = ""
                else:
                    row["Debit"] = ""
                    row["Credit"] = abs(amt)

                rows.append(row)
        else:
            # CSV flat record
            row = self._create_empty_row()
            row["Transaction Date"] = txn_date or ""
            row["Reference Number"] = ref
            row["Description"] = narration
            row["Currency"] = currency

            account = record.get("particulars") or record.get("LEDGERNAME", "")
            row["Account Name"] = normalize_ledger_name(str(account))
            row["Payee"] = row["Account Name"]

            dr_raw = record.get("debit") or ""
            cr_raw = record.get("credit") or ""

            if dr_raw:
                dr, _ = normalize_amount(dr_raw)
                row["Debit"] = abs(dr) if dr else ""
            if cr_raw:
                cr, _ = normalize_amount(cr_raw)
                row["Credit"] = abs(cr) if cr else ""

            if not row["Debit"] and not row["Credit"]:
                amt_raw = record.get("amount") or ""
                if amt_raw:
                    amt, _ = normalize_amount(amt_raw)
                    if amt < 0:
                        row["Debit"] = abs(amt)
                    else:
                        row["Credit"] = amt

            rows.append(row)

        return rows, warnings
