"""
Parser for Tally plain-text exports (tab-delimited and fixed-width).

Tally can export reports as ``.txt`` or ``.tsv`` files.  These are most
often tab-delimited, but some older exports use fixed-width columns.  This
parser tries tab-delimited first and falls back to fixed-width detection
when tab parsing yields poor column matches.

Column normalisation and number parsing are shared with
:mod:`parsers.csv_parser`.
"""

from __future__ import annotations

import io
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from config.tally_constants import TALLY_COLUMN_ALIASES, VOUCHER_TYPES
from parsers.base_parser import BaseParser, ParsedData
from parsers.csv_parser import TallyCSVParser
from parsers.detector import DetectionResult

logger = logging.getLogger(__name__)

# Shared CSV helper for column matching and number parsing
_csv_helper = TallyCSVParser()


class TallyTextParser(BaseParser):
    """Parse Tally tab-delimited and fixed-width text exports."""

    # ------------------------------------------------------------------ #
    # BaseParser interface
    # ------------------------------------------------------------------ #

    def can_handle(self, detection: DetectionResult) -> bool:  # type: ignore[override]
        return detection.file_format == "text"

    def parse(self, file_bytes: bytes, detection: DetectionResult) -> ParsedData:  # type: ignore[override]
        result = ParsedData()
        result.metadata.update(detection.metadata)
        result.metadata["source_format"] = "text"

        # --- Decode ---------------------------------------------------
        encoding = detection.encoding or "utf-8"
        try:
            text = file_bytes.decode(encoding, errors="replace")
        except Exception:
            encoding = "latin-1"
            text = file_bytes.decode(encoding, errors="replace")
            result.add_warning("Fell back to latin-1 encoding.")

        # --- Try tab-delimited first ----------------------------------
        df, col_map, meta, method = self._try_tab_delimited(text, result)

        if df is None or col_map is None or len(col_map) == 0:
            # --- Fall back to fixed-width -----------------------------
            df, col_map, meta, method = self._try_fixed_width(text, result)

        if df is None or df.empty:
            result.add_warning("Could not parse text file as tab-delimited or fixed-width.")
            return result

        result.metadata.update(meta)
        result.metadata["parse_method"] = method
        result.raw_df = df.copy()

        # --- Normalise columns ----------------------------------------
        df, col_map = _csv_helper._normalize_columns(df, col_map)

        # --- Strip blanks & totals ------------------------------------
        df = _csv_helper._strip_non_data_rows(df, result)

        # --- Parse numbers --------------------------------------------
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
    # Tab-delimited parsing
    # ------------------------------------------------------------------ #

    def _try_tab_delimited(
        self, text: str, result: ParsedData
    ) -> Tuple[Optional[pd.DataFrame], Optional[Dict[str, str]], Dict[str, Any], str]:
        """Attempt to parse *text* as tab-delimited.

        Returns:
            (DataFrame | None, column_map | None, metadata, method_name)
        """
        # Quick check: are there enough tabs?
        first_lines = text.splitlines()[:10]
        tab_counts = [line.count("\t") for line in first_lines if line.strip()]
        if not tab_counts or max(tab_counts) < 1:
            return None, None, {}, "tab_delimited"

        header_idx, col_map, meta = _csv_helper._detect_header_row(text, sep="\t")

        try:
            df = pd.read_csv(
                io.StringIO(text),
                sep="\t",
                header=header_idx,
                dtype=str,
                keep_default_na=False,
                on_bad_lines="skip",
                skip_blank_lines=False,
            )
        except Exception as exc:
            result.add_warning(f"Tab-delimited read failed: {exc}")
            return None, None, meta, "tab_delimited"

        if df.empty:
            return None, None, meta, "tab_delimited"

        return df, col_map, meta, "tab_delimited"

    # ------------------------------------------------------------------ #
    # Fixed-width parsing
    # ------------------------------------------------------------------ #

    def _try_fixed_width(
        self, text: str, result: ParsedData
    ) -> Tuple[Optional[pd.DataFrame], Optional[Dict[str, str]], Dict[str, Any], str]:
        """Attempt to parse *text* as a fixed-width table.

        Uses ``pandas.read_fwf`` with inferred column positions, then
        applies the same header-detection logic.

        Returns:
            (DataFrame | None, column_map | None, metadata, method_name)
        """
        meta: Dict[str, Any] = {}
        lines = text.splitlines()
        if len(lines) < 2:
            return None, None, meta, "fixed_width"

        # --- Detect column boundaries from whitespace patterns --------
        colspecs = self._infer_colspecs(lines)

        if not colspecs:
            # Let pandas try its heuristics
            try:
                df = pd.read_fwf(
                    io.StringIO(text),
                    header=None,
                    dtype=str,
                    keep_default_na=False,
                )
            except Exception as exc:
                result.add_warning(f"Fixed-width read (auto) failed: {exc}")
                return None, None, meta, "fixed_width"
        else:
            try:
                df = pd.read_fwf(
                    io.StringIO(text),
                    colspecs=colspecs,
                    header=None,
                    dtype=str,
                    keep_default_na=False,
                )
            except Exception as exc:
                result.add_warning(f"Fixed-width read failed: {exc}")
                return None, None, meta, "fixed_width"

        if df.empty:
            return None, None, meta, "fixed_width"

        # --- Find the header row inside the DataFrame -----------------
        best_idx = 0
        best_map: Dict[str, str] = {}
        best_count = 0

        scan_limit = min(8, len(df))
        for idx in range(scan_limit):
            cells = [
                str(v).strip()
                for v in df.iloc[idx].tolist()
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
                for v in df.iloc[i].tolist()
                if pd.notna(v) and str(v).strip()
            ]
            line_text = " ".join(cells).strip()
            if line_text:
                if "company_name" not in meta:
                    meta["company_name"] = line_text
                elif "report_title" not in meta:
                    meta["report_title"] = line_text

        # Promote header row
        if best_count > 0 and best_idx < len(df):
            new_headers = [str(v).strip() for v in df.iloc[best_idx].tolist()]
            df = df.iloc[best_idx + 1:].reset_index(drop=True)
            df.columns = new_headers[: len(df.columns)]

        return df, best_map, meta, "fixed_width"

    # ------------------------------------------------------------------ #
    # Fixed-width column boundary inference
    # ------------------------------------------------------------------ #

    @staticmethod
    def _infer_colspecs(
        lines: List[str], min_gap: int = 2
    ) -> Optional[List[Tuple[int, int]]]:
        """Infer fixed-width column boundaries from whitespace patterns.

        Scans a sample of lines and identifies positions that are
        consistently whitespace, indicating column separators.

        Parameters:
            lines:   All lines of text.
            min_gap: Minimum consecutive space characters to count as a
                     column boundary.

        Returns:
            List of ``(start, end)`` tuples suitable for
            ``pd.read_fwf(colspecs=...)``, or ``None`` if detection fails.
        """
        # Sample the middle rows (skip potential header/footer noise)
        sample_start = min(3, len(lines))
        sample_end = min(sample_start + 30, len(lines))
        sample = lines[sample_start:sample_end]
        if len(sample) < 3:
            return None

        max_len = max(len(line) for line in sample) if sample else 0
        if max_len < 10:
            return None

        # Build a "space frequency" bitmap: how many sample lines have a
        # space at each character position
        space_freq = [0] * max_len
        for line in sample:
            for i, ch in enumerate(line):
                if ch == " ":
                    space_freq[i] += 1

        threshold = len(sample) * 0.7  # 70 % of lines must have space

        # Find runs of positions that are mostly spaces
        in_gap = False
        gap_start = 0
        boundaries: List[int] = [0]

        for i in range(max_len):
            is_space = space_freq[i] >= threshold
            if is_space and not in_gap:
                gap_start = i
                in_gap = True
            elif not is_space and in_gap:
                gap_len = i - gap_start
                if gap_len >= min_gap:
                    # Column boundary at the midpoint of the gap
                    boundaries.append(i)
                in_gap = False

        if len(boundaries) < 2:
            return None

        colspecs: List[Tuple[int, int]] = []
        for idx in range(len(boundaries)):
            start = boundaries[idx]
            end = boundaries[idx + 1] if idx + 1 < len(boundaries) else max_len
            colspecs.append((start, end))

        return colspecs
