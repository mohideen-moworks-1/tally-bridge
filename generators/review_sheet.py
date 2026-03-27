"""
Review collector for TallyBridge: accumulates warnings and issues from all
processing stages (parse, normalize, map) and produces a structured DataFrame
suitable for the "Review & Warnings" sheet in the final XLSX output.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import pandas as pd


@dataclass
class ReviewItem:
    """A single review/warning entry."""

    module: str           # "Invoices", "Bills", etc.
    row_number: int       # Original row in source (1-based)
    field: str            # Field name with the issue
    issue: str            # "Date unparseable", "Missing required field", etc.
    original_value: str   # What was in the source
    suggested_fix: str    # What TallyBridge did or suggests


class ReviewCollector:
    """Accumulates warnings from all stages (parse, normalize, map).

    Thread-safe for single-threaded Streamlit use. Items are stored in
    insertion order and can be exported as a pandas DataFrame for the
    review sheet.
    """

    def __init__(self) -> None:
        self._items: List[ReviewItem] = []

    # ── Primary add method ────────────────────────────────────────────────

    def add(
        self,
        module: str,
        row: int,
        field: str,
        issue: str,
        original: str = "",
        fix: str = "",
    ) -> None:
        """Add a structured review item.

        Parameters
        ----------
        module : str
            Zoho module display name (e.g. "Invoices", "Bills").
        row : int
            1-based row number in the original source data.
        field : str
            The field/column name where the issue was found.
        issue : str
            Short description of the problem (e.g. "Date unparseable").
        original : str
            The original value from the source, if available.
        fix : str
            What TallyBridge did automatically or suggests the user do.
        """
        self._items.append(
            ReviewItem(
                module=str(module),
                row_number=int(row),
                field=str(field),
                issue=str(issue),
                original_value=str(original) if original is not None else "",
                suggested_fix=str(fix) if fix is not None else "",
            )
        )

    # ── Convenience: parse a simple warning string ────────────────────────

    # Expected formats:
    #   "Invoices row 5: Date unparseable for field 'Invoice Date' (value='abc')"
    #   "Bills: Missing required field 'Vendor Name'"
    #   "General warning text"
    _WARNING_PATTERN = re.compile(
        r"^(?P<module>\w[\w\s]*?)\s+"           # module name
        r"(?:row\s+(?P<row>\d+):\s*)?"          # optional row number
        r"(?P<issue>.+?)$",                      # rest is the issue
        re.IGNORECASE,
    )

    _FIELD_EXTRACT = re.compile(
        r"(?:field|column)\s+['\"](?P<field>[^'\"]+)['\"]",
        re.IGNORECASE,
    )

    _VALUE_EXTRACT = re.compile(
        r"(?:value|original)\s*=\s*['\"](?P<value>[^'\"]*)['\"]",
        re.IGNORECASE,
    )

    def add_warning(self, warning_str: str) -> None:
        """Parse a simple warning string and add it as a review item.

        Best-effort extraction of module, row, field, and value from free-text
        warnings produced by parsers/normalizers. Falls back gracefully when
        the string does not match expected patterns.
        """
        if not warning_str or not warning_str.strip():
            return

        warning_str = warning_str.strip()

        module = "General"
        row = 0
        field_name = ""
        issue = warning_str
        original = ""

        # Try structured parse
        m = self._WARNING_PATTERN.match(warning_str)
        if m:
            module = m.group("module").strip()
            if m.group("row"):
                row = int(m.group("row"))
            issue = m.group("issue").strip()

        # Extract field name if present
        fm = self._FIELD_EXTRACT.search(warning_str)
        if fm:
            field_name = fm.group("field")

        # Extract original value if present
        vm = self._VALUE_EXTRACT.search(warning_str)
        if vm:
            original = vm.group("value")

        self.add(
            module=module,
            row=row,
            field=field_name,
            issue=issue,
            original=original,
            fix="",
        )

    # ── Summary / statistics ──────────────────────────────────────────────

    def get_summary(self) -> Dict[str, Dict[str, int]]:
        """Return counts grouped by module and issue category.

        Returns
        -------
        dict
            Structure: ``{"by_module": {"Invoices": 3, ...},
            "by_issue": {"Missing required field": 5, ...},
            "total": 12}``
        """
        by_module: Dict[str, int] = {}
        by_issue: Dict[str, int] = {}

        for item in self._items:
            by_module[item.module] = by_module.get(item.module, 0) + 1
            # Normalize issue to a short category key
            issue_key = self._categorize_issue(item.issue)
            by_issue[issue_key] = by_issue.get(issue_key, 0) + 1

        return {
            "by_module": by_module,
            "by_issue": by_issue,
            "total": len(self._items),
        }

    @staticmethod
    def _categorize_issue(issue: str) -> str:
        """Collapse an issue string to a short category for summaries."""
        lower = issue.lower()
        if "missing" in lower and "required" in lower:
            return "Missing required field"
        if "date" in lower and ("unparseable" in lower or "invalid" in lower or "parse" in lower):
            return "Date unparseable"
        if "duplicate" in lower:
            return "Duplicate"
        if "type" in lower and ("mismatch" in lower or "invalid" in lower or "conversion" in lower):
            return "Type mismatch"
        if "empty" in lower or "blank" in lower:
            return "Empty value"
        if "unmapped" in lower or "unknown" in lower:
            return "Unmapped value"
        if "truncat" in lower:
            return "Value truncated"
        if "format" in lower:
            return "Format issue"
        # Return the original (capped at 60 chars) as fallback
        return issue[:60] if len(issue) > 60 else issue

    # ── Export ────────────────────────────────────────────────────────────

    def to_dataframe(self) -> pd.DataFrame:
        """Convert all collected items to a DataFrame.

        Columns match the Review & Warnings sheet specification:
        Module, Row#, Field, Issue, Original Value, Suggested Fix
        """
        if not self._items:
            return pd.DataFrame(
                columns=["Module", "Row#", "Field", "Issue", "Original Value", "Suggested Fix"]
            )

        records = [
            {
                "Module": item.module,
                "Row#": item.row_number,
                "Field": item.field,
                "Issue": item.issue,
                "Original Value": item.original_value,
                "Suggested Fix": item.suggested_fix,
            }
            for item in self._items
        ]
        return pd.DataFrame(records)

    # ── Introspection ────────────────────────────────────────────────────

    def has_items(self) -> bool:
        """Return True if any review items have been collected."""
        return len(self._items) > 0

    def __len__(self) -> int:
        """Return the number of collected review items."""
        return len(self._items)

    def __repr__(self) -> str:
        return f"ReviewCollector({len(self._items)} items)"

    def clear(self) -> None:
        """Remove all collected items."""
        self._items.clear()

    @property
    def items(self) -> List[ReviewItem]:
        """Read-only access to the underlying item list."""
        return list(self._items)
