"""
Parser for Tally Excel exports (``.xlsx`` and ``.xls``).

Re-uses column detection and normalisation logic from
:mod:`parsers.csv_parser` to keep behaviour consistent across tabular
formats.  Additionally handles merged cells (forward-fill) and multi-row
headers that are common in Tally spreadsheet exports.
"""

from __future__ import annotations

import io
import logging
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from config.tally_constants import TALLY_COLUMN_ALIASES, VOUCHER_TYPES
from parsers.base_parser import BaseParser, ParsedData
from parsers.csv_parser import TallyCSVParser
from parsers.detector import DetectionResult

logger = logging.getLogger(__name__)

# Shared helper instances
_csv_helper = TallyCSVParser()

# Magic bytes for engine selection
_XLSX_MAGIC = b"PK\x03\x04"


class TallyExcelParser(BaseParser):
    """Parse Tally ``.xlsx`` / ``.xls`` exports into :class:`ParsedData`."""

    # ------------------------------------------------------------------ #
    # BaseParser interface
    # ------------------------------------------------------------------ #

    def can_handle(self, detection: DetectionResult) -> bool:  # type: ignore[override]
        return detection.file_format == "excel"

    def parse(self, file_bytes: bytes, detection: DetectionResult) -> ParsedData:  # type: ignore[override]
        result = ParsedData()
        result.metadata.update(detection.metadata)
        result.metadata["source_format"] = "excel"

        engine = self._pick_engine(file_bytes)

        # --- Load raw (headerless) to find header row -----------------
        try:
            df_raw = pd.read_excel(
                io.BytesIO(file_bytes),
                engine=engine,
                header=None,
                dtype=str,
                keep_default_na=False,
            )
        except Exception as exc:
            result.add_warning(f"Excel read failed ({engine}): {exc}")
            return result

        # --- Forward-fill merged cells --------------------------------
        df_raw = self._forward_fill_merged(df_raw)

        # --- Detect header row ----------------------------------------
        header_idx, col_map, meta = self._detect_header_row(df_raw)
        result.metadata.update(meta)

        # --- Reload with correct header -------------------------------
        try:
            df = pd.read_excel(
                io.BytesIO(file_bytes),
                engine=engine,
                header=header_idx,
                dtype=str,
                keep_default_na=False,
            )
        except Exception as exc:
            result.add_warning(f"Excel reload failed: {exc}")
            return result

        result.raw_df = df.copy()

        # --- Normalise columns (reuse CSV logic) ----------------------
        df, col_map = _csv_helper._normalize_columns(df, col_map)

        # --- Strip blanks & totals (reuse CSV logic) ------------------
        df = _csv_helper._strip_non_data_rows(df, result)

        # --- Parse Indian numbers -------------------------------------
        for col in ("debit", "credit", "amount", "quantity", "rate",
                     "tax_amount", "opening_balance", "closing_balance",
                     "exchange_rate"):
            if col in df.columns:
                df[col] = df[col].apply(_csv_helper._parse_indian_number)

        # --- Build records --------------------------------------------
        records: List[Dict[str, Any]] = []
        for _, row in df.iterrows():
            record = {
                k: v for k, v in row.items()
                if pd.notna(v) and str(v).strip() != ""
            }
            if record:
                records.append(record)

        result.records = records
        result.metadata["row_count"] = len(records)
        result.metadata["column_map"] = col_map

        # --- Group by voucher type ------------------------------------
        result.voucher_groups = _csv_helper._group_by_voucher_type(records)

        return result

    # ------------------------------------------------------------------ #
    # Engine selection
    # ------------------------------------------------------------------ #

    @staticmethod
    def _pick_engine(file_bytes: bytes) -> str:
        """Return the appropriate pandas Excel engine name."""
        if file_bytes[:4] == _XLSX_MAGIC:
            return "openpyxl"
        return "xlrd"

    # ------------------------------------------------------------------ #
    # Merged cell handling
    # ------------------------------------------------------------------ #

    @staticmethod
    def _forward_fill_merged(df: pd.DataFrame) -> pd.DataFrame:
        """Forward-fill NaN values caused by merged cells.

        Only fills object (string) columns to avoid corrupting numeric data.
        """
        for col in df.columns:
            if df[col].dtype == object:
                df[col] = df[col].replace("", pd.NA).ffill()
        return df

    # ------------------------------------------------------------------ #
    # Header row detection
    # ------------------------------------------------------------------ #

    @staticmethod
    def _detect_header_row(
        df_raw: pd.DataFrame,
    ) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        """Scan the first several rows for the best column-name match.

        Returns:
            (header_row_index, column_map, metadata)
        """
        metadata: Dict[str, Any] = {}
        best_idx = 0
        best_map: Dict[str, str] = {}
        best_count = 0

        scan_limit = min(8, len(df_raw))
        for idx in range(scan_limit):
            cells = [
                str(v).strip()
                for v in df_raw.iloc[idx].tolist()
                if pd.notna(v) and str(v).strip()
            ]
            if not cells:
                continue
            current_map, match_count = _csv_helper._match_columns(cells)
            if match_count > best_count:
                best_count = match_count
                best_map = current_map
                best_idx = idx

        # Extract metadata from rows above header
        for i in range(best_idx):
            cells = [
                str(v).strip()
                for v in df_raw.iloc[i].tolist()
                if pd.notna(v) and str(v).strip()
            ]
            text = " ".join(cells).strip()
            if text:
                if "company_name" not in metadata:
                    metadata["company_name"] = text
                elif "report_title" not in metadata:
                    metadata["report_title"] = text

        return best_idx, best_map, metadata
