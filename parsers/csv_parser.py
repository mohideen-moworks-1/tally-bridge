"""
Parser for Tally CSV exports.

Handles the many quirks of Tally-generated CSV files:
- Multi-row headers (company name in row 0, report title in row 1, column
  headers in row 2 or 3).
- Indian number formatting (``1,23,456.78``).
- Blank separator rows and summary/total rows at the bottom.
- Column name variations resolved via ``TALLY_COLUMN_ALIASES``.
"""

from __future__ import annotations

import io
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

import pandas as pd

from config.tally_constants import (
    REPORT_SIGNATURES,
    TALLY_COLUMN_ALIASES,
    VOUCHER_TYPES,
)
from parsers.base_parser import BaseParser, ParsedData
from parsers.detector import DetectionResult

logger = logging.getLogger(__name__)

# Regex that matches the Indian numbering system: 1,23,45,678.90
_INDIAN_NUMBER_RE = re.compile(
    r"^[+-]?\s*(?:\d{1,3}(?:,\d{2})*(?:,\d{3})?|\d+)(?:\.\d+)?$"
)

# Strings that mark summary / total rows (case-insensitive)
_TOTAL_MARKERS = {
    "total", "grand total", "net total", "sub total", "closing balance",
    "opening balance", "difference in opening balances",
}


class TallyCSVParser(BaseParser):
    """Parse Tally CSV exports into :class:`ParsedData`."""

    # ------------------------------------------------------------------ #
    # BaseParser interface
    # ------------------------------------------------------------------ #

    def can_handle(self, detection: DetectionResult) -> bool:  # type: ignore[override]
        return detection.file_format == "csv"

    def parse(self, file_bytes: bytes, detection: DetectionResult) -> ParsedData:  # type: ignore[override]
        result = ParsedData()
        result.metadata.update(detection.metadata)
        result.metadata["source_format"] = "csv"

        # --- Detect encoding ------------------------------------------
        encoding = detection.encoding or "utf-8"
        try:
            text = file_bytes.decode(encoding, errors="replace")
        except Exception:
            encoding = "latin-1"
            text = file_bytes.decode(encoding, errors="replace")
            result.add_warning(f"Fell back to latin-1 encoding.")

        # --- Detect header row ----------------------------------------
        header_row, col_map, meta = self._detect_header_row(text, sep=",")
        result.metadata.update(meta)

        # --- Load with pandas -----------------------------------------
        try:
            df = pd.read_csv(
                io.StringIO(text),
                sep=",",
                header=header_row,
                dtype=str,
                keep_default_na=False,
                on_bad_lines="skip",
                skip_blank_lines=False,
            )
        except Exception as exc:
            result.add_warning(f"CSV pandas read failed: {exc}")
            return result

        result.raw_df = df.copy()

        # --- Normalise columns ----------------------------------------
        df, col_map = self._normalize_columns(df, col_map)

        # --- Strip blank & summary rows -------------------------------
        df = self._strip_non_data_rows(df, result)

        # --- Parse numbers --------------------------------------------
        for col in ("debit", "credit", "amount", "quantity", "rate",
                     "tax_amount", "opening_balance", "closing_balance",
                     "exchange_rate"):
            if col in df.columns:
                df[col] = df[col].apply(self._parse_indian_number)

        # --- Build records --------------------------------------------
        records: List[Dict[str, Any]] = []
        for _, row in df.iterrows():
            record = {k: v for k, v in row.items() if pd.notna(v) and str(v).strip() != ""}
            if record:
                records.append(record)

        result.records = records
        result.metadata["row_count"] = len(records)
        result.metadata["column_map"] = col_map

        # --- Group by voucher type ------------------------------------
        result.voucher_groups = self._group_by_voucher_type(records)

        return result

    # ------------------------------------------------------------------ #
    # Header row detection
    # ------------------------------------------------------------------ #

    def _detect_header_row(
        self,
        text: str,
        sep: str = ",",
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        """Find the row index that best matches Tally column aliases.

        Tally CSVs often have:
            Row 0 = company name
            Row 1 = report title
            Row 2-3 = column headers

        Returns:
            (header_row_index, column_map, metadata_dict)
        """
        lines = text.splitlines()
        metadata: Dict[str, Any] = {}
        best_idx = 0
        best_map: Dict[str, str] = {}
        best_count = 0

        scan_limit = min(8, len(lines))
        for idx in range(scan_limit):
            cells = [c.strip().strip('"').strip("'") for c in lines[idx].split(sep)]
            cells = [c for c in cells if c]
            if not cells:
                continue
            current_map, match_count = self._match_columns(cells)
            if match_count > best_count:
                best_count = match_count
                best_map = current_map
                best_idx = idx

        # Grab metadata from rows above header
        for i in range(best_idx):
            stripped = lines[i].strip().strip('"').strip("'").strip()
            if stripped:
                if "company_name" not in metadata:
                    metadata["company_name"] = stripped
                elif "report_title" not in metadata:
                    metadata["report_title"] = stripped

        return best_idx, best_map, metadata

    # ------------------------------------------------------------------ #
    # Column normalisation
    # ------------------------------------------------------------------ #

    @staticmethod
    def _match_columns(cells: List[str]) -> Tuple[Dict[str, str], int]:
        """Match a list of header cell strings to canonical names.

        Uses two passes: exact match first, then fuzzy substring.
        This prevents 'Date' from matching 'due_date' before 'date'.

        Returns:
            (mapping of canonical_name -> original_header, number of matches)
        """
        col_map: Dict[str, str] = {}
        matched_cells: set = set()

        # Pass 1: exact matches only
        for cell in cells:
            if cell in matched_cells:
                continue
            normalised = cell.strip().lower().replace("_", " ").replace(".", " ").strip()
            for canonical, aliases in TALLY_COLUMN_ALIASES.items():
                if canonical in col_map:
                    continue
                for alias in aliases:
                    alias_norm = alias.strip().lower().replace("_", " ").replace(".", " ").strip()
                    if normalised == alias_norm:
                        col_map[canonical] = cell
                        matched_cells.add(cell)
                        break

        # Pass 2: fuzzy substring matches for unmatched cells
        for cell in cells:
            if cell in matched_cells:
                continue
            normalised = cell.strip().lower().replace("_", " ").replace(".", " ").strip()
            for canonical, aliases in TALLY_COLUMN_ALIASES.items():
                if canonical in col_map:
                    continue
                for alias in aliases:
                    alias_norm = alias.strip().lower().replace("_", " ").replace(".", " ").strip()
                    if (
                        len(normalised) >= 4
                        and (normalised in alias_norm or alias_norm in normalised)
                        and abs(len(normalised) - len(alias_norm)) <= 3
                    ):
                        col_map[canonical] = cell
                        matched_cells.add(cell)
                        break

        return col_map, len(col_map)

    @staticmethod
    def _normalize_columns(
        df: pd.DataFrame,
        col_map: Dict[str, str],
    ) -> Tuple[pd.DataFrame, Dict[str, str]]:
        """Rename DataFrame columns from original headers to canonical names.

        Unrecognised columns are kept as-is.
        """
        # Build reverse map: original -> canonical
        reverse: Dict[str, str] = {}
        for canonical, original in col_map.items():
            # Handle case where detection found the match on stripped names
            for c in df.columns:
                if str(c).strip() == original.strip():
                    reverse[c] = canonical
                    break

        # If col_map was empty (e.g. detection skipped), try matching now
        if not reverse:
            # Pass 1: exact matches
            for c in df.columns:
                normalised = str(c).strip().lower().replace("_", " ").replace(".", " ").strip()
                for canonical, aliases in TALLY_COLUMN_ALIASES.items():
                    if canonical in reverse.values():
                        continue
                    for alias in aliases:
                        alias_norm = alias.strip().lower().replace("_", " ").replace(".", " ").strip()
                        if normalised == alias_norm:
                            reverse[c] = canonical
                            col_map[canonical] = str(c)
                            break
            # Pass 2: fuzzy for remaining
            for c in df.columns:
                if c in reverse:
                    continue
                normalised = str(c).strip().lower().replace("_", " ").replace(".", " ").strip()
                for canonical, aliases in TALLY_COLUMN_ALIASES.items():
                    if canonical in reverse.values():
                        continue
                    for alias in aliases:
                        alias_norm = alias.strip().lower().replace("_", " ").replace(".", " ").strip()
                        if (
                            len(normalised) >= 4
                            and (normalised in alias_norm or alias_norm in normalised)
                            and abs(len(normalised) - len(alias_norm)) <= 3
                        ):
                            reverse[c] = canonical
                            col_map[canonical] = str(c)
                            break

        df = df.rename(columns=reverse)
        return df, col_map

    # ------------------------------------------------------------------ #
    # Indian number parsing
    # ------------------------------------------------------------------ #

    @staticmethod
    def _parse_indian_number(value: Any) -> Any:
        """Convert an Indian-formatted number string to a float.

        Examples::

            '1,23,456.78'  -> 123456.78
            '(5,000.00)'   -> -5000.00
            'Dr 1,000'     -> -1000.0   (Tally convention: Dr = debit = negative)
            'Cr 1,000'     -> 1000.0

        Non-numeric values are returned unchanged.
        """
        if not isinstance(value, str):
            return value

        s = value.strip()
        if not s:
            return value

        # Handle Dr/Cr prefixes (Tally convention)
        is_debit = False
        upper = s.upper()
        if upper.startswith("DR") or upper.endswith("DR"):
            is_debit = True
            s = re.sub(r"(?i)\bdr\.?\b", "", s).strip()
        elif upper.startswith("CR") or upper.endswith("CR"):
            s = re.sub(r"(?i)\bcr\.?\b", "", s).strip()

        # Handle parenthesised negatives: (1,234.56) -> -1234.56
        negative = False
        if s.startswith("(") and s.endswith(")"):
            negative = True
            s = s[1:-1].strip()
        elif s.startswith("-"):
            negative = True
            s = s[1:].strip()

        # Remove all commas (Indian or Western grouping)
        s = s.replace(",", "")

        # Remove currency symbols / whitespace
        s = re.sub(r"[^\d.\-+]", "", s)

        if not s:
            return value

        try:
            num = float(s)
        except ValueError:
            return value

        if negative or is_debit:
            num = -abs(num)

        return num

    # ------------------------------------------------------------------ #
    # Row filtering
    # ------------------------------------------------------------------ #

    @staticmethod
    def _strip_non_data_rows(df: pd.DataFrame, result: ParsedData) -> pd.DataFrame:
        """Remove blank rows and summary/total rows from the bottom.

        Modifies *result.warnings* when rows are dropped.
        """
        # Drop fully blank rows
        df = df.dropna(how="all")
        df = df[~df.apply(lambda r: all(str(v).strip() == "" for v in r), axis=1)]

        if df.empty:
            return df

        # Detect summary rows by checking the first text column
        text_cols = [c for c in df.columns if df[c].dtype == object]
        if not text_cols:
            return df

        first_text_col = text_cols[0]
        drop_mask = df[first_text_col].apply(
            lambda v: str(v).strip().lower() in _TOTAL_MARKERS
        )
        dropped = drop_mask.sum()
        if dropped:
            result.add_warning(f"Stripped {dropped} summary/total row(s).")
            df = df[~drop_mask]

        return df.reset_index(drop=True)

    # ------------------------------------------------------------------ #
    # Voucher grouping
    # ------------------------------------------------------------------ #

    @staticmethod
    def _group_by_voucher_type(
        records: List[Dict[str, Any]],
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Group records by the ``voucher_type`` field.

        Uses the canonical slug from ``VOUCHER_TYPES`` as the group key.
        Records without a voucher type are placed under ``"_unknown"``.
        """
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for rec in records:
            raw_vt = str(rec.get("voucher_type", "")).strip()
            slug = VOUCHER_TYPES.get(raw_vt, "_unknown")
            groups.setdefault(slug, []).append(rec)
        return groups
