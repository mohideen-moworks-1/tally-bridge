"""
Abstract base mapper and MappingResult dataclass.
All Zoho module mappers inherit from BaseMapper.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import pandas as pd

from config.zoho_templates import ZohoColumn


@dataclass
class MappingResult:
    """Result of mapping Tally data to a Zoho module."""
    output_df: pd.DataFrame
    module_name: str  # e.g., "Invoices", "Bills"
    module_key: str   # e.g., "invoices", "bills"
    record_count: int = 0
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    skipped_records: List[Dict[str, Any]] = field(default_factory=list)


class BaseMapper(ABC):
    """
    Abstract base for all Tally→Zoho mappers.
    Subclasses implement map() to transform parsed Tally data into
    a DataFrame matching Zoho import column headers.
    """

    def __init__(self, field_map: Dict[str, str], zoho_columns: List[ZohoColumn],
                 module_name: str, module_key: str):
        self.field_map = field_map
        self.zoho_columns = zoho_columns
        self.module_name = module_name
        self.module_key = module_key
        self.column_names = [c.name for c in zoho_columns]

    @abstractmethod
    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        """
        Transform parsed Tally records into a Zoho-compatible DataFrame.

        Args:
            records: List of dicts from parser (one dict per Tally record/voucher)
            options: Optional configuration (currency, tax mode, etc.)

        Returns:
            MappingResult with output DataFrame, counts, and warnings
        """
        pass

    def _create_empty_result(self) -> MappingResult:
        """Create an empty MappingResult with correct columns."""
        return MappingResult(
            output_df=pd.DataFrame(columns=self.column_names),
            module_name=self.module_name,
            module_key=self.module_key,
        )

    def _create_empty_row(self) -> Dict[str, Any]:
        """Create a dict with all Zoho columns set to empty string."""
        return {col: "" for col in self.column_names}

    def _validate_required_fields(self, row: Dict[str, Any], row_idx: int) -> List[str]:
        """Check that all required Zoho fields have values. Return warnings."""
        warnings = []
        for col in self.zoho_columns:
            if col.required:
                val = row.get(col.name, "")
                if val is None or (isinstance(val, str) and val.strip() == ""):
                    warnings.append(
                        f"Row {row_idx}: Missing required field '{col.name}'"
                    )
        return warnings

    def _apply_field_map(self, source: Dict[str, Any]) -> Dict[str, Any]:
        """
        Apply field_map to translate source dict keys to Zoho column names.
        Only maps keys that exist in both source and field_map.
        """
        row = self._create_empty_row()
        for tally_key, zoho_col in self.field_map.items():
            if zoho_col.startswith("_"):
                # Internal field, not a Zoho column
                continue
            if tally_key in source and source[tally_key] is not None:
                val = source[tally_key]
                if zoho_col in row:
                    row[zoho_col] = val
        return row

    def _get_internal_field(self, source: Dict[str, Any], internal_key: str) -> Any:
        """Get a value mapped to an internal field (prefixed with _)."""
        for tally_key, zoho_col in self.field_map.items():
            if zoho_col == internal_key and tally_key in source:
                return source[tally_key]
        return None

    def _fill_missing_invoice_number(self, row: Dict[str, Any], row_idx: int,
                                      number_field: str) -> Optional[str]:
        """Generate a placeholder number if the invoice/bill/journal number is blank."""
        val = row.get(number_field, "")
        if val is None or (isinstance(val, str) and val.strip() == ""):
            generated = f"TALLY-IMPORT-{row_idx}"
            row[number_field] = generated
            return f"Row {row_idx}: Missing {number_field}, generated '{generated}'"
        return None

    def _fill_missing_party_name(self, row: Dict[str, Any], row_idx: int,
                                  name_field: str) -> Optional[str]:
        """Fill in 'Unknown Party' if party name is blank."""
        val = row.get(name_field, "")
        if val is None or (isinstance(val, str) and val.strip() == ""):
            placeholder = f"Unknown Party — Row {row_idx}"
            row[name_field] = placeholder
            return f"Row {row_idx}: Missing {name_field}, set to '{placeholder}'"
        return None

    def _build_result(self, rows: List[Dict[str, Any]], warnings: List[str],
                       skipped: List[Dict[str, Any]] = None) -> MappingResult:
        """Build a MappingResult from processed rows."""
        df = pd.DataFrame(rows, columns=self.column_names) if rows else pd.DataFrame(columns=self.column_names)
        return MappingResult(
            output_df=df,
            module_name=self.module_name,
            module_key=self.module_key,
            record_count=len(rows),
            warnings=warnings,
            skipped_records=skipped or [],
        )
