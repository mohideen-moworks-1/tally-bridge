"""
Opening Balance Mapper: Tally Trial Balance → Zoho Books Opening Balances.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import OPENING_BALANCE_FIELD_MAP
from config.zoho_templates import ZOHO_OPENING_BALANCES
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.amount_normalizer import normalize_amount
from normalizers.text_normalizer import normalize_ledger_name


class OpeningBalanceMapper(BaseMapper):

    def __init__(self):
        super().__init__(
            field_map=OPENING_BALANCE_FIELD_MAP,
            zoho_columns=ZOHO_OPENING_BALANCES,
            module_name="Opening Balances",
            module_key="opening_balances",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        rows = []
        warnings = []
        skipped = []

        for idx, record in enumerate(records, start=1):
            try:
                row, rw = self._map_balance(record, idx)
                if row:
                    rows.append(row)
                    warnings.extend(rw)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping opening balance — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        # Verify total debits = total credits
        total_debit = sum(float(r.get("Debit") or 0) for r in rows)
        total_credit = sum(float(r.get("Credit") or 0) for r in rows)
        if abs(total_debit - total_credit) > 0.01:
            warnings.append(
                f"Opening balances unbalanced: Total Debit={total_debit:.2f}, "
                f"Total Credit={total_credit:.2f}, Difference={abs(total_debit - total_credit):.2f}"
            )

        return self._build_result(rows, warnings, skipped)

    def _map_balance(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        row = self._create_empty_row()

        # Account Name
        name = record.get("LEDGERNAME") or record.get("particulars") or record.get("NAME", "")
        name = normalize_ledger_name(str(name))
        row["Account Name"] = name

        if not name or name.strip() == "":
            warnings.append(f"Row {idx}: Missing account name, skipping")
            return None, warnings

        # Account Code
        code = record.get("LEDGERCODE") or record.get("account_code", "")
        row["Account Code"] = str(code).strip() if code else ""

        # Currency
        currency = record.get("CURRENCYNAME") or record.get("currency", "")
        row["Currency"] = str(currency).strip()

        exchange_rate = record.get("EXCHANGERATE") or record.get("exchange_rate", "")
        row["Exchange Rate"] = exchange_rate

        # Debit/Credit from explicit columns
        dr_raw = record.get("debit") or record.get("Dr", "")
        cr_raw = record.get("credit") or record.get("Cr", "")

        if dr_raw:
            dr, _ = normalize_amount(dr_raw)
            row["Debit"] = abs(dr) if dr else ""
        if cr_raw:
            cr, _ = normalize_amount(cr_raw)
            row["Credit"] = abs(cr) if cr else ""

        # If neither Dr/Cr explicit, use opening balance with sign
        if not row["Debit"] and not row["Credit"]:
            ob_raw = record.get("OPENINGBALANCE") or record.get("opening_balance") or record.get("_balance", "")
            if ob_raw:
                ob, ob_warn = normalize_amount(ob_raw)
                if ob_warn:
                    warnings.append(f"Row {idx}: Opening Balance — {ob_warn}")

                # Tally convention: negative = debit, positive = credit
                # But also check Dr/Cr suffix
                ob_str = str(ob_raw).strip()
                if ob_str.upper().endswith("DR") or ob_str.upper().endswith("DR."):
                    row["Debit"] = abs(ob)
                    row["Credit"] = ""
                elif ob_str.upper().endswith("CR") or ob_str.upper().endswith("CR."):
                    row["Debit"] = ""
                    row["Credit"] = abs(ob)
                elif ob < 0:
                    row["Debit"] = abs(ob)
                    row["Credit"] = ""
                elif ob > 0:
                    row["Debit"] = ""
                    row["Credit"] = ob
                else:
                    # Zero balance, skip
                    return None, []

        # Skip zero-balance rows
        debit_val = float(row.get("Debit") or 0)
        credit_val = float(row.get("Credit") or 0)
        if debit_val == 0 and credit_val == 0:
            return None, []

        return row, warnings
