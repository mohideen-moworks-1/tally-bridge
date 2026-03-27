"""
Abstract base class for all Tally file parsers.

Every parser (CSV, XML, Excel, Text) inherits from BaseParser and produces
a standardised ParsedData result that downstream mappers can consume.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List

import pandas as pd

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Parsed output container
# ---------------------------------------------------------------------------

@dataclass
class ParsedData:
    """Normalised output produced by every parser.

    Attributes:
        records:        Flat list of dicts, one per logical row / line-item.
        raw_df:         Original data loaded into a DataFrame (before
                        normalisation).  Useful for debugging or fallback.
        metadata:       Contextual information extracted during parsing
                        (company name, report title, date range, source
                        format, etc.).
        warnings:       Non-fatal issues noticed during parsing (skipped
                        rows, encoding quirks, ambiguous columns, ...).
        voucher_groups: Records grouped by voucher type.  Keys are the
                        *canonical* voucher type slug (e.g. ``"sales"``,
                        ``"journal"``).  Values are lists of the same dicts
                        that appear in *records*.
    """

    records: List[Dict[str, Any]] = field(default_factory=list)
    raw_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    metadata: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    voucher_groups: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)

    # Convenience helpers ------------------------------------------------

    @property
    def record_count(self) -> int:
        """Total number of parsed records."""
        return len(self.records)

    @property
    def voucher_type_counts(self) -> Dict[str, int]:
        """Mapping of voucher type slug to the number of records."""
        return {k: len(v) for k, v in self.voucher_groups.items()}

    def add_warning(self, message: str) -> None:
        """Append a warning and log it."""
        self.warnings.append(message)
        logger.warning(message)

    def is_empty(self) -> bool:
        """Return True when no records were extracted."""
        return len(self.records) == 0


# ---------------------------------------------------------------------------
# Abstract base parser
# ---------------------------------------------------------------------------

class BaseParser(ABC):
    """Contract that every format-specific parser must fulfil."""

    @abstractmethod
    def parse(self, file_bytes: bytes, detection: Any) -> ParsedData:
        """Parse raw file bytes into a :class:`ParsedData` result.

        Parameters:
            file_bytes: The complete file content as bytes.
            detection:  A :class:`~parsers.detector.DetectionResult` produced
                        by the file-detection step.  Parsers may use it to
                        skip redundant format checks.

        Returns:
            A fully-populated :class:`ParsedData` instance.
        """

    @abstractmethod
    def can_handle(self, detection: Any) -> bool:
        """Return ``True`` if this parser is appropriate for *detection*.

        Parameters:
            detection: A :class:`~parsers.detector.DetectionResult`.

        Returns:
            Whether this parser should be used for the detected file.
        """
