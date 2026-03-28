"""
Chart of Accounts Mapper: Tally ledger/group masters → Zoho Books Chart of Accounts.

Maps Tally groups to Zoho account types using the account_type_map config.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import COA_FIELD_MAP
from config.zoho_templates import ZOHO_CHART_OF_ACCOUNTS
from config.account_type_map import get_zoho_account_type
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.text_normalizer import normalize_ledger_name, clean_for_excel


class COAMapper(BaseMapper):

    def __init__(self):
        super().__init__(
            field_map=COA_FIELD_MAP,
            zoho_columns=ZOHO_CHART_OF_ACCOUNTS,
            module_name="Chart of Accounts",
            module_key="chart_of_accounts",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        options = options or {}
        rows = []
        warnings = []
        skipped = []

        for idx, record in enumerate(records, start=1):
            try:
                row, row_warnings = self._map_account(record, idx)
                if row:
                    rows.append(row)
                    warnings.extend(row_warnings)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping account — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _map_account(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        row = self._create_empty_row()

        # Account Name
        name = record.get("LEDGERNAME") or record.get("ledger_name") or record.get("particulars") or record.get("NAME", "")
        name = normalize_ledger_name(str(name))
        row["Account Name"] = name

        if not name or name.strip() == "":
            warnings.append(f"Row {idx}: Missing account name, skipping")
            return None, warnings

        # Account Code (if available)
        code = record.get("LEDGERCODE") or record.get("account_code", "")
        row["Account Code"] = str(code).strip() if code else ""

        # Parent Account / Group
        parent = record.get("PARENT") or record.get("parent_group") or record.get("group") or ""
        parent = str(parent).strip()
        row["Parent Account"] = parent

        # Account Type (mapped from Tally group)
        account_type = get_zoho_account_type(parent)
        row["Account Type"] = account_type

        if account_type == "Expense" and parent and parent not in ("Indirect Expenses", "Suspense A/c"):
            # Flag if we used the fallback mapping
            warnings.append(
                f"Row {idx}: Tally group '{parent}' not in standard mapping, "
                f"defaulted Account Type to 'Expense'"
            )

        # Description
        desc = record.get("DESCRIPTION") or record.get("description", "")
        row["Description"] = clean_for_excel(str(desc)) if desc else ""

        # Currency
        currency = record.get("CURRENCYNAME") or record.get("currency", "")
        row["Currency Code"] = str(currency).strip()

        # Active status
        row["Is Active"] = "TRUE"

        return row, warnings
