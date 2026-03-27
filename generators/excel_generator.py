"""
Zoho-compatible XLSX generator for TallyBridge.

Produces a multi-sheet workbook where each sheet matches the exact column
headers expected by Zoho Books import, plus a final "Review & Warnings"
sheet summarising any issues found during processing.

Uses openpyxl for Excel generation. Dates are written as DD/MM/YYYY strings
(not native Excel date objects) and amounts are plain numbers (no currency
symbols, no thousand separators).
"""

from __future__ import annotations

import math
from io import BytesIO
from typing import Dict, Optional

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from generators.review_sheet import ReviewCollector


# ── Style constants ───────────────────────────────────────────────────────────

_HEADER_FILL_BLUE = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
_HEADER_FILL_YELLOW = PatternFill(start_color="FFC000", end_color="FFC000", fill_type="solid")
_HEADER_FONT_WHITE = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_HEADER_FONT_BLACK = Font(name="Calibri", size=11, bold=True, color="000000")
_DATA_FONT = Font(name="Calibri", size=11)
_HEADER_ALIGNMENT = Alignment(horizontal="center", vertical="center", wrap_text=True)
_DATA_ALIGNMENT = Alignment(vertical="top")
_NUMBER_ALIGNMENT = Alignment(horizontal="right", vertical="top")
_THIN_BORDER = Border(
    bottom=Side(style="thin", color="D9D9D9"),
)

_COL_MIN_WIDTH = 10
_COL_MAX_WIDTH = 50
_COL_PADDING = 3  # Extra character width for padding


class ZohoExcelGenerator:
    """Generate multi-sheet XLSX output with Zoho-compatible formatting.

    Usage::

        gen = ZohoExcelGenerator()
        buf = gen.generate(
            sheets={"Invoices": invoices_df, "Bills": bills_df},
            review_collector=collector,
        )
        # buf is a BytesIO ready for st.download_button or save to disk
    """

    def generate(
        self,
        sheets: Dict[str, pd.DataFrame],
        review_collector: Optional[ReviewCollector] = None,
    ) -> BytesIO:
        """Create a multi-sheet XLSX workbook.

        Parameters
        ----------
        sheets : dict[str, pd.DataFrame]
            Mapping of sheet name to DataFrame. Each DataFrame's columns
            must already match the Zoho column headers for that module.
        review_collector : ReviewCollector, optional
            If provided and has items, a "Review & Warnings" sheet is
            appended at the end.

        Returns
        -------
        BytesIO
            In-memory buffer containing the .xlsx file, seeked to position 0
            and ready for download or writing to disk.
        """
        wb = Workbook()
        # Remove the default sheet created by openpyxl
        wb.remove(wb.active)

        # Write one sheet per Zoho module
        for sheet_name, df in sheets.items():
            if df is None or df.empty:
                continue
            ws = wb.create_sheet(title=self._safe_sheet_name(sheet_name))
            self._write_data_sheet(ws, df, sheet_name)

        # Write review sheet if there are items
        if review_collector is not None and review_collector.has_items():
            review_df = review_collector.to_dataframe()
            ws_review = wb.create_sheet(title="Review & Warnings")
            self._write_review_sheet(ws_review, review_df)

        # If no sheets were written at all, create an empty info sheet
        if len(wb.sheetnames) == 0:
            ws = wb.create_sheet(title="Info")
            ws["A1"] = "No data to export."
            ws["A1"].font = _DATA_FONT

        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf

    # ── Data sheet writing ────────────────────────────────────────────────

    def _write_data_sheet(self, ws, df: pd.DataFrame, sheet_name: str) -> None:
        """Write a single Zoho module DataFrame to a worksheet.

        - Header row: blue background (#4472C4), white bold text
        - Data rows: plain formatting, dates as DD/MM/YYYY strings, numbers
          as plain floats
        - No merged cells, no blank rows between data
        """
        columns = list(df.columns)

        # -- Header row (row 1) --
        for col_idx, col_name in enumerate(columns, start=1):
            cell = ws.cell(row=1, column=col_idx, value=str(col_name))
            cell.fill = _HEADER_FILL_BLUE
            cell.font = _HEADER_FONT_WHITE
            cell.alignment = _HEADER_ALIGNMENT

        # -- Data rows (starting row 2) --
        for row_idx, (_, row) in enumerate(df.iterrows(), start=2):
            for col_idx, col_name in enumerate(columns, start=1):
                raw_value = row[col_name]
                cell_value = self._format_cell_value(raw_value, col_name)
                cell = ws.cell(row=row_idx, column=col_idx, value=cell_value)
                cell.font = _DATA_FONT
                cell.border = _THIN_BORDER

                # Right-align numbers
                if isinstance(cell_value, (int, float)):
                    cell.alignment = _NUMBER_ALIGNMENT
                else:
                    cell.alignment = _DATA_ALIGNMENT

        # Freeze the header row
        ws.freeze_panes = "A2"

        # Auto-fit column widths
        self._auto_width(ws)

    # ── Review sheet writing ──────────────────────────────────────────────

    def _write_review_sheet(self, ws, review_df: pd.DataFrame) -> None:
        """Write the Review & Warnings DataFrame with yellow header styling.

        Columns: Module, Row#, Field, Issue, Original Value, Suggested Fix
        """
        columns = list(review_df.columns)

        # -- Header row --
        for col_idx, col_name in enumerate(columns, start=1):
            cell = ws.cell(row=1, column=col_idx, value=str(col_name))
            cell.fill = _HEADER_FILL_YELLOW
            cell.font = _HEADER_FONT_BLACK
            cell.alignment = _HEADER_ALIGNMENT

        # -- Data rows --
        for row_idx, (_, row) in enumerate(review_df.iterrows(), start=2):
            for col_idx, col_name in enumerate(columns, start=1):
                raw_value = row[col_name]
                # Row# should be an integer, everything else is a string
                if col_name == "Row#":
                    cell_value = int(raw_value) if pd.notna(raw_value) else 0
                else:
                    cell_value = str(raw_value) if pd.notna(raw_value) else ""
                cell = ws.cell(row=row_idx, column=col_idx, value=cell_value)
                cell.font = _DATA_FONT
                cell.border = _THIN_BORDER
                if isinstance(cell_value, (int, float)):
                    cell.alignment = _NUMBER_ALIGNMENT
                else:
                    cell.alignment = _DATA_ALIGNMENT

        # Freeze header
        ws.freeze_panes = "A2"

        # Auto-fit
        self._auto_width(ws)

    # ── Column auto-width ─────────────────────────────────────────────────

    def _auto_width(self, ws) -> None:
        """Set column widths based on content, clamped between min and max."""
        for col_cells in ws.columns:
            max_length = 0
            col_letter = get_column_letter(col_cells[0].column)

            for cell in col_cells:
                if cell.value is not None:
                    # Account for multi-line cells
                    cell_str = str(cell.value)
                    for line in cell_str.split("\n"):
                        max_length = max(max_length, len(line))

            adjusted = min(max(max_length + _COL_PADDING, _COL_MIN_WIDTH), _COL_MAX_WIDTH)
            ws.column_dimensions[col_letter].width = adjusted

    # ── Value formatting helpers ──────────────────────────────────────────

    @staticmethod
    def _format_cell_value(value, col_name: str):
        """Convert a raw DataFrame value to its Excel-ready representation.

        Rules:
        - NaN / None -> empty string
        - Dates (datetime/Timestamp) -> DD/MM/YYYY string
        - Numeric values -> plain float (no symbols, no commas)
        - Strings containing only whitespace -> empty string
        - Everything else -> stripped string
        """
        # Handle missing values
        if value is None:
            return ""
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return ""
        try:
            if pd.isna(value):
                return ""
        except (TypeError, ValueError):
            pass

        # Handle pandas Timestamp / datetime
        if isinstance(value, pd.Timestamp):
            return value.strftime("%d/%m/%Y")
        import datetime
        if isinstance(value, (datetime.datetime, datetime.date)):
            return value.strftime("%d/%m/%Y")

        # Handle numeric values — write as plain numbers
        if isinstance(value, (int,)):
            return value
        if isinstance(value, float):
            # Round to 2 decimal places to avoid floating-point noise
            # but preserve integers (e.g. 100.0 stays as 100.0 float)
            return round(value, 2)

        # Handle strings
        str_value = str(value).strip()
        if not str_value:
            return ""

        # Try to detect date strings already in common formats and normalize
        # to DD/MM/YYYY. Handles DD-MM-YYYY, YYYY-MM-DD, DD/MM/YYYY, etc.
        if _looks_like_date_column(col_name):
            normalized = _try_normalize_date_string(str_value)
            if normalized is not None:
                return normalized

        # Try to return as a number if the string is purely numeric
        cleaned = _strip_currency_symbols(str_value)
        if cleaned:
            try:
                num = float(cleaned)
                if not (math.isnan(num) or math.isinf(num)):
                    return round(num, 2)
            except (ValueError, OverflowError):
                pass

        return str_value

    @staticmethod
    def _safe_sheet_name(name: str) -> str:
        """Ensure the sheet name is valid for Excel (max 31 chars, no special chars)."""
        # Remove characters not allowed in Excel sheet names
        invalid_chars = ["\\", "/", "*", "?", ":", "[", "]"]
        clean = name
        for ch in invalid_chars:
            clean = clean.replace(ch, "_")
        # Truncate to 31 characters (Excel limit)
        return clean[:31]


# ── Module-level helpers ──────────────────────────────────────────────────────

# Column name substrings that indicate a date field
_DATE_KEYWORDS = {"date", "due", "period"}


def _looks_like_date_column(col_name: str) -> bool:
    """Heuristic: does this column name suggest it holds dates?"""
    lower = col_name.lower()
    return any(kw in lower for kw in _DATE_KEYWORDS)


def _try_normalize_date_string(value: str) -> Optional[str]:
    """Attempt to parse a date string and return DD/MM/YYYY, or None."""
    import datetime

    # Common Tally date formats to try
    formats = [
        "%d/%m/%Y",     # 25/03/2024
        "%d-%m-%Y",     # 25-03-2024
        "%d.%m.%Y",     # 25.03.2024
        "%Y-%m-%d",     # 2024-03-25 (ISO)
        "%Y/%m/%d",     # 2024/03/25
        "%d-%b-%Y",     # 25-Mar-2024
        "%d %b %Y",     # 25 Mar 2024
        "%d-%B-%Y",     # 25-March-2024
        "%d %B %Y",     # 25 March 2024
        "%Y%m%d",       # 20240325 (Tally compact)
        "%m/%d/%Y",     # 03/25/2024 (US format, tried last)
    ]
    for fmt in formats:
        try:
            dt = datetime.datetime.strptime(value.strip(), fmt)
            return dt.strftime("%d/%m/%Y")
        except ValueError:
            continue

    # Try pandas as a last resort for unusual formats
    try:
        dt = pd.to_datetime(value, dayfirst=True)
        if pd.notna(dt):
            return dt.strftime("%d/%m/%Y")
    except (ValueError, TypeError):
        pass

    return None


def _strip_currency_symbols(value: str) -> str:
    """Remove common currency symbols and thousand separators for numeric parsing.

    Examples:
        "Rs. 1,234.56"  -> "1234.56"
        "$1,000"         -> "1000"
        "1,00,000.00"   -> "100000.00"  (Indian numbering)
        "(500.00)"       -> "-500.00"    (accounting negative)
    """
    if not value:
        return value

    s = value.strip()

    # Handle accounting-style negatives: (500.00) -> -500.00
    is_negative = False
    if s.startswith("(") and s.endswith(")"):
        s = s[1:-1].strip()
        is_negative = True
    elif s.startswith("-"):
        s = s[1:].strip()
        is_negative = True

    # Remove currency symbols and prefixes
    currency_prefixes = [
        "Rs.", "Rs", "INR", "USD", "EUR", "GBP", "AED", "SAR",
        "$", "\u20b9", "\u00a3", "\u20ac", "\u00a5",  # ₹ £ € ¥
    ]
    for prefix in currency_prefixes:
        if s.startswith(prefix):
            s = s[len(prefix):].strip()
            break

    # Remove thousand separators (commas)
    # Handle Indian numbering (1,00,000) and Western (100,000)
    s = s.replace(",", "")

    # Re-apply negative sign
    if is_negative and s:
        s = "-" + s

    return s
