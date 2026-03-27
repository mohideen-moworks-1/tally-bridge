"""
Item Mapper: Tally stock items → Zoho Books Items.

Infers Item Type (Goods vs Service) from the unit field.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import ITEM_FIELD_MAP
from config.zoho_templates import ZOHO_ITEMS
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.amount_normalizer import normalize_amount
from normalizers.text_normalizer import normalize_ledger_name, clean_for_excel


# Units that typically indicate services
SERVICE_UNITS = {"hrs", "hr", "hour", "hours", "day", "days", "month", "months", "job", "jobs"}


class ItemMapper(BaseMapper):

    def __init__(self):
        super().__init__(
            field_map=ITEM_FIELD_MAP,
            zoho_columns=ZOHO_ITEMS,
            module_name="Items",
            module_key="items",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        options = options or {}
        rows = []
        warnings = []
        skipped = []

        for idx, record in enumerate(records, start=1):
            try:
                row, row_warnings = self._map_item(record, idx)
                if row:
                    rows.append(row)
                    warnings.extend(row_warnings)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping item — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _map_item(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        row = self._create_empty_row()

        # Item Name
        name = record.get("STOCKITEMNAME") or record.get("item_name") or record.get("NAME", "")
        name = normalize_ledger_name(str(name))
        row["Item Name"] = name

        if not name or name.strip() == "":
            warnings.append(f"Row {idx}: Missing item name, skipping")
            return None, warnings

        # SKU
        sku = record.get("SKU") or record.get("PARTNO") or ""
        row["SKU"] = str(sku).strip()

        # Unit
        unit = record.get("BASEUNITS") or record.get("unit") or record.get("UNIT", "")
        unit = str(unit).strip()
        row["Unit"] = unit

        # Item Type: infer from unit
        if unit.lower() in SERVICE_UNITS:
            row["Item Type"] = "Service"
        else:
            row["Item Type"] = "Goods"

        # Selling Price
        sell_raw = record.get("OPENINGRATE") or record.get("SELLINGRATE") or record.get("rate", "")
        if sell_raw:
            sell, _ = normalize_amount(sell_raw)
            row["Selling Price"] = abs(sell) if sell else ""

        # Purchase Price
        buy_raw = record.get("OPENINGVALUE") or record.get("PURCHASERATE") or record.get("purchase_rate", "")
        if buy_raw:
            buy, _ = normalize_amount(buy_raw)
            row["Purchase Price"] = abs(buy) if buy else ""

        # Tax
        tax_name = record.get("TAX_NAME") or record.get("tax_name", "")
        row["Tax Name"] = str(tax_name).strip()

        tax_rate = record.get("TAX_RATE") or record.get("tax_rate", "")
        if tax_rate:
            rate, _ = normalize_amount(tax_rate)
            row["Tax%"] = rate if rate else ""

        # Description
        desc = record.get("DESCRIPTION") or record.get("NARRATION") or record.get("description", "")
        row["Description"] = clean_for_excel(str(desc)) if desc else ""

        # Accounts
        row["Account"] = "Sales"
        row["Purchase Account"] = "Cost of Goods Sold"

        # Purchase Description
        purchase_desc = record.get("PURCHASE_DESCRIPTION") or ""
        row["Purchase Description"] = clean_for_excel(str(purchase_desc)) if purchase_desc else ""

        return row, warnings
