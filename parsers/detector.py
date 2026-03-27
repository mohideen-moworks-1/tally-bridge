"""
File format and Tally report-type detection.

``detect_file()`` inspects raw bytes + filename and returns a
:class:`DetectionResult` that tells the rest of the pipeline which parser
to invoke and what kind of Tally data to expect.
"""

from __future__ import annotations

import io
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple
from xml.etree import ElementTree as ET

import pandas as pd

from config.tally_constants import (
    REPORT_SIGNATURES,
    TALLY_COLUMN_ALIASES,
    VOUCHER_TYPES,
    XML_ENVELOPE,
    XML_TALLYMESSAGE,
    XML_VOUCHER,
    XML_VCHTYPE,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Detection result
# ---------------------------------------------------------------------------

@dataclass
class DetectionResult:
    """Outcome of inspecting a file's format and Tally structure.

    Attributes:
        file_format:          One of ``"xml"``, ``"csv"``, ``"excel"``,
                              ``"text"``, or ``"unknown"``.
        tally_report_type:    Best-guess report type slug (e.g.
                              ``"day_book"``, ``"trial_balance"``), or
                              ``None`` when undetermined.
        voucher_types_found:  Set of Tally voucher type names discovered
                              (e.g. ``{"Sales", "Purchase"}``).
        encoding:             Detected text encoding (e.g. ``"utf-8"``).
        row_count:            Approximate data-row count (``0`` for XML).
        confidence:           Float in ``[0.0, 1.0]`` expressing overall
                              detection confidence.
        warnings:             Non-fatal notes produced during detection.
        column_map:           For tabular files: mapping of canonical column
                              name to the original header string that matched.
        raw_columns:          Original column headers found in tabular files.
        metadata:             Extra info extracted during sniffing (e.g.
                              company name from the first CSV row).
    """

    file_format: str = "unknown"
    tally_report_type: Optional[str] = None
    voucher_types_found: Set[str] = field(default_factory=set)
    encoding: str = "utf-8"
    row_count: int = 0
    confidence: float = 0.0
    warnings: List[str] = field(default_factory=list)
    column_map: Dict[str, str] = field(default_factory=dict)
    raw_columns: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Magic bytes / signatures
# ---------------------------------------------------------------------------

_XLSX_MAGIC = b"PK\x03\x04"          # ZIP (Office Open XML)
_XLS_MAGIC = b"\xd0\xcf\x11\xe0"     # OLE2 Compound Document
_XML_DECL = b"<?xml"
_XML_BOM_UTF8 = b"\xef\xbb\xbf"

# File-extension to format mapping
_EXT_MAP: Dict[str, str] = {
    ".xml": "xml",
    ".xlsx": "excel",
    ".xls": "excel",
    ".csv": "csv",
    ".tsv": "text",
    ".txt": "text",
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _detect_encoding(raw: bytes) -> str:
    """Return the most likely encoding for *raw* bytes."""
    try:
        import chardet
        result = chardet.detect(raw[:10_000])
        enc = (result or {}).get("encoding") or "utf-8"
        # chardet sometimes returns odd aliases; normalise
        return enc.lower().replace("-", "_")
    except ImportError:
        # chardet not installed -- fall back to heuristics
        if raw.startswith(_XML_BOM_UTF8):
            return "utf-8-sig"
        try:
            raw[:4096].decode("utf-8")
            return "utf-8"
        except UnicodeDecodeError:
            return "latin-1"


def _fuzzy_column_match(header: str) -> Optional[str]:
    """Return the canonical column name if *header* matches any known alias.

    Matching is case-insensitive and ignores leading/trailing whitespace,
    dots, and underscores. Exact matches are prioritised over substring matches.
    """
    normalised = header.strip().lower().replace("_", " ").replace(".", " ").strip()
    if not normalised:
        return None

    # Pass 1: exact match (highest priority)
    for canonical, aliases in TALLY_COLUMN_ALIASES.items():
        for alias in aliases:
            alias_norm = alias.strip().lower().replace("_", " ").replace(".", " ").strip()
            if normalised == alias_norm:
                return canonical

    # Pass 2: substring containment (lower priority, stricter length check)
    for canonical, aliases in TALLY_COLUMN_ALIASES.items():
        for alias in aliases:
            alias_norm = alias.strip().lower().replace("_", " ").replace(".", " ").strip()
            if len(normalised) >= 4 and (normalised in alias_norm or alias_norm in normalised):
                if abs(len(normalised) - len(alias_norm)) <= 3:
                    return canonical
    return None


def _score_report_type(matched_canonical: Set[str]) -> Tuple[Optional[str], float]:
    """Compare *matched_canonical* columns against REPORT_SIGNATURES.

    Returns the best-matching report type and a confidence score.
    """
    best_type: Optional[str] = None
    best_score: float = 0.0

    for report_type, required_cols in REPORT_SIGNATURES.items():
        if not required_cols:
            continue
        overlap = matched_canonical & required_cols
        if not overlap:
            continue
        # Jaccard-like score weighted toward required coverage
        coverage = len(overlap) / len(required_cols)
        # Bonus for having extra recognised columns
        breadth = len(matched_canonical) / max(len(TALLY_COLUMN_ALIASES), 1)
        score = 0.8 * coverage + 0.2 * min(breadth, 1.0)
        if score > best_score:
            best_score = score
            best_type = report_type

    return best_type, round(best_score, 4)


def _detect_tabular_columns(
    raw: bytes,
    encoding: str,
    sep: str = ",",
) -> Tuple[Dict[str, str], List[str], int, Optional[str], float, List[str], Dict[str, Any]]:
    """Detect header row and match columns for a delimited file.

    Returns:
        (column_map, raw_columns, row_count, report_type,
         confidence, warnings, metadata)
    """
    warnings: List[str] = []
    metadata: Dict[str, Any] = {}
    text = raw.decode(encoding, errors="replace")
    lines = text.splitlines()

    # Tally CSVs often have company name in row 0, report title in row 1,
    # and actual column headers in row 2 or 3.  We try rows 0-5 and pick
    # the one with the best column match score.
    best_header_idx = 0
    best_map: Dict[str, str] = {}
    best_matched: Set[str] = set()

    candidate_rows = min(6, len(lines))
    for idx in range(candidate_rows):
        row_text = lines[idx]
        # Quick split to get candidate column names
        cells = [c.strip().strip('"').strip("'") for c in row_text.split(sep)]
        cells = [c for c in cells if c]
        if not cells:
            continue

        current_map: Dict[str, str] = {}
        matched_set: Set[str] = set()
        for cell in cells:
            canonical = _fuzzy_column_match(cell)
            if canonical and canonical not in matched_set:
                current_map[canonical] = cell
                matched_set.add(canonical)

        if len(matched_set) > len(best_matched):
            best_matched = matched_set
            best_map = current_map
            best_header_idx = idx

    # Extract metadata from rows above the header
    for i in range(best_header_idx):
        line_stripped = lines[i].strip().strip('"').strip("'").strip()
        if line_stripped:
            if i == 0:
                metadata["company_name"] = line_stripped
            elif i == 1:
                metadata["report_title"] = line_stripped
            else:
                metadata.setdefault("header_lines", []).append(line_stripped)

    # Parse full dataframe to get row count
    try:
        df = pd.read_csv(
            io.StringIO(text),
            sep=sep,
            header=best_header_idx,
            dtype=str,
            keep_default_na=False,
            on_bad_lines="skip",
        )
        raw_columns = [str(c).strip() for c in df.columns.tolist()]
        row_count = len(df)
    except Exception as exc:
        warnings.append(f"Pandas read failed: {exc}")
        raw_columns = list(best_map.values())
        row_count = max(len(lines) - best_header_idx - 1, 0)

    # Determine report type
    report_type, confidence = _score_report_type(best_matched)

    if not best_matched:
        confidence = 0.0
        warnings.append("No Tally column names recognised.")

    return best_map, raw_columns, row_count, report_type, confidence, warnings, metadata


def _detect_xml(raw: bytes, encoding: str) -> Tuple[
    Optional[str], Set[str], float, List[str], Dict[str, Any]
]:
    """Inspect XML bytes for Tally structures.

    Returns:
        (report_type, voucher_types_found, confidence, warnings, metadata)
    """
    warnings: List[str] = []
    metadata: Dict[str, Any] = {}
    voucher_types: Set[str] = set()
    report_type: Optional[str] = None
    confidence: float = 0.0

    text = raw.decode(encoding, errors="replace")

    # Quick tag scanning before full parse
    has_envelope = "<ENVELOPE" in text.upper() or f"<{XML_ENVELOPE}" in text
    has_tallymsg = f"<{XML_TALLYMESSAGE}" in text or "<TALLYMESSAGE" in text.upper()

    if not has_envelope and not has_tallymsg:
        warnings.append("No ENVELOPE or TALLYMESSAGE tags found; may not be a Tally XML.")
        return report_type, voucher_types, confidence, warnings, metadata

    # Full parse
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        warnings.append(f"XML parse error: {exc}")
        return report_type, voucher_types, 0.1, warnings, metadata

    # Walk TALLYMESSAGE children to discover element types
    has_vouchers = False
    has_ledgers = False
    has_stockitems = False

    for tallymsg in root.iter(XML_TALLYMESSAGE):
        for child in tallymsg:
            tag = child.tag.upper()
            if tag == XML_VOUCHER:
                has_vouchers = True
                vtype = child.attrib.get(XML_VCHTYPE, "") or child.attrib.get("VCHTYPE", "")
                if not vtype:
                    # Sometimes VCHTYPE is a child element
                    vtype_el = child.find(XML_VCHTYPE)
                    if vtype_el is not None and vtype_el.text:
                        vtype = vtype_el.text.strip()
                if vtype:
                    voucher_types.add(vtype)
            elif tag == "LEDGER":
                has_ledgers = True
            elif tag == "STOCKITEM":
                has_stockitems = True

    # Determine report type from content
    if has_vouchers:
        report_type = "day_book"
        confidence = 0.9
    elif has_ledgers and not has_stockitems:
        report_type = "ledger_master"
        confidence = 0.85
    elif has_stockitems and not has_ledgers:
        report_type = "stock_summary"
        confidence = 0.80
    elif has_ledgers and has_stockitems:
        report_type = "ledger_master"
        confidence = 0.70
        warnings.append("XML contains both LEDGERs and STOCKITEMs; defaulting to ledger_master.")
    else:
        confidence = 0.3
        warnings.append("TALLYMESSAGE found but no VOUCHER/LEDGER/STOCKITEM children.")

    # Try to extract company name
    for company_el in root.iter("COMPANY"):
        name_el = company_el.find("NAME")
        if name_el is not None and name_el.text:
            metadata["company_name"] = name_el.text.strip()
            break
    # Alternative: SVCURRENTCOMPANY
    if "company_name" not in metadata:
        for el in root.iter("SVCURRENTCOMPANY"):
            if el.text and el.text.strip():
                metadata["company_name"] = el.text.strip()
                break

    return report_type, voucher_types, confidence, warnings, metadata


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect_file(file_bytes: bytes, filename: str) -> DetectionResult:
    """Detect the format and Tally report type of a file.

    Parameters:
        file_bytes: Complete file content.
        filename:   Original filename (used for extension-based hints).

    Returns:
        A :class:`DetectionResult` with all fields populated.
    """
    result = DetectionResult()
    ext = os.path.splitext(filename)[1].lower() if filename else ""

    # ----- Step 1: Determine file format via magic bytes + extension -----
    head = file_bytes[:16]

    if head.startswith(_XLSX_MAGIC) or ext == ".xlsx":
        result.file_format = "excel"
    elif head.startswith(_XLS_MAGIC) or ext == ".xls":
        result.file_format = "excel"
    elif (
        head.lstrip(_XML_BOM_UTF8).lstrip().startswith(_XML_DECL)
        or head.lstrip(_XML_BOM_UTF8).lstrip().startswith(b"<ENVELOPE")
        or head.lstrip(_XML_BOM_UTF8).lstrip().startswith(b"<envelope")
        or ext == ".xml"
    ):
        result.file_format = "xml"
    elif ext in (".csv",):
        result.file_format = "csv"
    elif ext in (".tsv", ".txt"):
        result.file_format = "text"
    else:
        # Fallback: sniff content
        result.encoding = _detect_encoding(file_bytes)
        try:
            sample = file_bytes[:4096].decode(result.encoding, errors="replace")
        except Exception:
            sample = ""
        if "<ENVELOPE" in sample.upper() or "<TALLYMESSAGE" in sample.upper():
            result.file_format = "xml"
        elif "\t" in sample and sample.count("\t") > sample.count(","):
            result.file_format = "text"
        elif "," in sample:
            result.file_format = "csv"
        else:
            result.file_format = "unknown"
            result.warnings.append(
                f"Could not determine file format for '{filename}'."
            )
            return result

    # ----- Step 2: Detect encoding (for text-based formats) -----
    if result.file_format in ("xml", "csv", "text"):
        result.encoding = _detect_encoding(file_bytes)

    # ----- Step 3: Format-specific inspection -----
    if result.file_format == "xml":
        (
            result.tally_report_type,
            result.voucher_types_found,
            result.confidence,
            xml_warnings,
            xml_meta,
        ) = _detect_xml(file_bytes, result.encoding)
        result.warnings.extend(xml_warnings)
        result.metadata.update(xml_meta)

    elif result.file_format == "csv":
        (
            result.column_map,
            result.raw_columns,
            result.row_count,
            result.tally_report_type,
            result.confidence,
            csv_warnings,
            csv_meta,
        ) = _detect_tabular_columns(file_bytes, result.encoding, sep=",")
        result.warnings.extend(csv_warnings)
        result.metadata.update(csv_meta)

    elif result.file_format == "text":
        # Try tab-delimited first
        (
            col_map,
            raw_cols,
            row_count,
            report_type,
            confidence,
            txt_warnings,
            txt_meta,
        ) = _detect_tabular_columns(file_bytes, result.encoding, sep="\t")

        if confidence < 0.3:
            # Retry with comma (may be a mis-labelled .txt)
            (
                col_map2,
                raw_cols2,
                row_count2,
                report_type2,
                confidence2,
                txt_warnings2,
                txt_meta2,
            ) = _detect_tabular_columns(file_bytes, result.encoding, sep=",")
            if confidence2 > confidence:
                col_map, raw_cols, row_count = col_map2, raw_cols2, row_count2
                report_type, confidence = report_type2, confidence2
                txt_warnings, txt_meta = txt_warnings2, txt_meta2
                result.warnings.append("Tab-delimited detection weak; using comma-delimited.")

        result.column_map = col_map
        result.raw_columns = raw_cols
        result.row_count = row_count
        result.tally_report_type = report_type
        result.confidence = confidence
        result.warnings.extend(txt_warnings)
        result.metadata.update(txt_meta)

    elif result.file_format == "excel":
        # For Excel, we need to read at least the first sheet
        try:
            engine = "openpyxl" if ext == ".xlsx" or head.startswith(_XLSX_MAGIC) else "xlrd"
            df = pd.read_excel(
                io.BytesIO(file_bytes),
                engine=engine,
                header=None,
                dtype=str,
                nrows=10,
            )
            # Convert to CSV-like bytes for column detection
            buf = io.StringIO()
            df.to_csv(buf, index=False, header=False)
            csv_bytes = buf.getvalue().encode("utf-8")

            (
                result.column_map,
                result.raw_columns,
                _partial_count,
                result.tally_report_type,
                result.confidence,
                xl_warnings,
                xl_meta,
            ) = _detect_tabular_columns(csv_bytes, "utf-8", sep=",")
            result.warnings.extend(xl_warnings)
            result.metadata.update(xl_meta)

            # Get actual row count from full read
            df_full = pd.read_excel(
                io.BytesIO(file_bytes),
                engine=engine,
                dtype=str,
            )
            result.row_count = len(df_full)
        except Exception as exc:
            result.warnings.append(f"Excel inspection failed: {exc}")
            result.confidence = 0.1

    # ----- Step 4: Detect voucher types from tabular column values -----
    if result.file_format in ("csv", "text", "excel") and "voucher_type" in result.column_map:
        try:
            if result.file_format == "excel":
                engine = "openpyxl" if ext == ".xlsx" or head.startswith(_XLSX_MAGIC) else "xlrd"
                df = pd.read_excel(io.BytesIO(file_bytes), engine=engine, dtype=str)
            else:
                sep = "\t" if result.file_format == "text" else ","
                df = pd.read_csv(
                    io.BytesIO(file_bytes),
                    sep=sep,
                    dtype=str,
                    keep_default_na=False,
                    on_bad_lines="skip",
                )
            vt_col = result.column_map["voucher_type"]
            if vt_col in df.columns:
                unique_vts = df[vt_col].dropna().unique()
                for vt in unique_vts:
                    vt_stripped = str(vt).strip()
                    if vt_stripped and vt_stripped in VOUCHER_TYPES:
                        result.voucher_types_found.add(vt_stripped)
        except Exception:
            pass  # non-critical; move on

    logger.info(
        "Detection: format=%s  report=%s  confidence=%.2f  vouchers=%s",
        result.file_format,
        result.tally_report_type,
        result.confidence,
        result.voucher_types_found or "none",
    )
    return result
