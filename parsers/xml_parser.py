"""
Parser for Tally XML exports.

Supports both IMPORTDATA and REQUESTDATA/EXPORTDATA structures.  Handles
VOUCHER, LEDGER, and STOCKITEM master elements, extracting sub-entries
(ALLLEDGERENTRIES, ALLINVENTORYENTRIES) into flat record dicts.

Tally XML conventions:
    - Date format is ``YYYYMMDD`` (e.g. ``20240315``).
    - Amounts: **negative = debit**, **positive = credit**.
    - VCHTYPE may appear as an attribute or child element.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
from xml.etree import ElementTree as ET

import pandas as pd

from config.tally_constants import (
    VOUCHER_TYPES,
    XML_ALLLEDGERENTRIES,
    XML_ALLINVENTORYENTRIES,
    XML_AMOUNT,
    XML_ACTUALQTY,
    XML_BILLEDQTY,
    XML_BODY,
    XML_CLOSINGBALANCE,
    XML_COSTCENTRENAME,
    XML_COUNTRYNAME,
    XML_CURRENCYNAME,
    XML_DATA,
    XML_DATE,
    XML_EMAIL,
    XML_ENVELOPE,
    XML_EXCHANGERATE,
    XML_GSTREGISTRATIONTYPE,
    XML_IMPORTDATA,
    XML_ISDEEMEDPOSITIVE,
    XML_LEDGER,
    XML_LEDGERMOBILE,
    XML_LEDGERNAME,
    XML_LEDGERPHONE,
    XML_MAILINGNAME,
    XML_NARRATION,
    XML_OPENINGBALANCE,
    XML_PARENT,
    XML_PARTYLEDGERNAME,
    XML_PARTYGSTIN,
    XML_PINCODE,
    XML_RATE,
    XML_REFERENCE,
    XML_REQUESTDATA,
    XML_STATENAME,
    XML_STOCKITEM,
    XML_STOCKITEMNAME,
    XML_TALLYMESSAGE,
    XML_TAXNUMBER,
    XML_VATDEALERTYPE,
    XML_VCHTYPE,
    XML_VOUCHER,
    XML_VOUCHERNUMBER,
    XML_WEBSITE,
    XML_ADDRESS,
)
from parsers.base_parser import BaseParser, ParsedData
from parsers.detector import DetectionResult

logger = logging.getLogger(__name__)

# Tally date format: YYYYMMDD
_DATE_RE = re.compile(r"^\d{8}$")


def _parse_tally_date(raw: Optional[str]) -> Optional[str]:
    """Convert ``YYYYMMDD`` to ``YYYY-MM-DD``, or return *None*."""
    if not raw or not _DATE_RE.match(raw.strip()):
        return None
    try:
        dt = datetime.strptime(raw.strip(), "%Y%m%d")
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return None


def _text(element: Optional[ET.Element], tag: str) -> str:
    """Return stripped text of a child *tag*, or empty string."""
    if element is None:
        return ""
    child = element.find(tag)
    if child is not None and child.text:
        return child.text.strip()
    return ""


def _float(element: Optional[ET.Element], tag: str) -> Optional[float]:
    """Return float value of child *tag*, or None."""
    raw = _text(element, tag)
    if not raw:
        return None
    # Tally sometimes embeds currency info like "123.45 cr" -- strip that
    cleaned = re.sub(r"[^\d.\-+]", "", raw)
    try:
        return float(cleaned)
    except ValueError:
        return None


def _multi_text(element: ET.Element, tag: str) -> str:
    """Concatenate text from multiple child elements with the same tag."""
    parts = []
    for child in element.findall(tag):
        if child.text and child.text.strip():
            parts.append(child.text.strip())
    return ", ".join(parts)


class TallyXMLParser(BaseParser):
    """Parse Tally XML exports into :class:`ParsedData`."""

    # ------------------------------------------------------------------ #
    # BaseParser interface
    # ------------------------------------------------------------------ #

    def can_handle(self, detection: DetectionResult) -> bool:  # type: ignore[override]
        return detection.file_format == "xml"

    def parse(self, file_bytes: bytes, detection: DetectionResult) -> ParsedData:  # type: ignore[override]
        result = ParsedData()
        result.metadata.update(detection.metadata)
        result.metadata["source_format"] = "xml"

        # --- Parse XML tree -------------------------------------------
        encoding = detection.encoding or "utf-8"
        try:
            root = ET.fromstring(file_bytes)
        except ET.ParseError as exc:
            result.add_warning(f"XML parse error: {exc}")
            return result

        # --- Locate TALLYMESSAGE containers ---------------------------
        tallymessages = list(root.iter(XML_TALLYMESSAGE))
        if not tallymessages:
            result.add_warning("No TALLYMESSAGE elements found.")
            return result

        # --- Extract company info if available ------------------------
        self._extract_company_info(root, result)

        # --- Process each TALLYMESSAGE --------------------------------
        vouchers: List[Dict[str, Any]] = []
        ledgers: List[Dict[str, Any]] = []
        stockitems: List[Dict[str, Any]] = []

        for tmsg in tallymessages:
            for child in tmsg:
                tag = child.tag.upper()
                if tag == XML_VOUCHER:
                    vouchers.extend(self._parse_voucher(child, result))
                elif tag == XML_LEDGER:
                    rec = self._parse_ledger(child, result)
                    if rec:
                        ledgers.append(rec)
                elif tag == XML_STOCKITEM:
                    rec = self._parse_stockitem(child, result)
                    if rec:
                        stockitems.append(rec)

        # --- Assemble records -----------------------------------------
        all_records: List[Dict[str, Any]] = []
        all_records.extend(vouchers)
        all_records.extend(ledgers)
        all_records.extend(stockitems)

        result.records = all_records
        result.metadata["voucher_count"] = len(vouchers)
        result.metadata["ledger_count"] = len(ledgers)
        result.metadata["stockitem_count"] = len(stockitems)

        # --- Build raw DataFrame for debugging ------------------------
        if all_records:
            try:
                result.raw_df = pd.DataFrame(all_records)
            except Exception:
                pass  # Non-critical

        # --- Group vouchers by type -----------------------------------
        result.voucher_groups = self._group_vouchers(vouchers)

        return result

    # ------------------------------------------------------------------ #
    # Company info
    # ------------------------------------------------------------------ #

    @staticmethod
    def _extract_company_info(root: ET.Element, result: ParsedData) -> None:
        """Pull company metadata from the XML tree."""
        # SVCURRENTCOMPANY or COMPANY > NAME
        for tag in ("SVCURRENTCOMPANY", "CURRENTCOMPANY"):
            el = root.find(f".//{tag}")
            if el is not None and el.text and el.text.strip():
                result.metadata["company_name"] = el.text.strip()
                return
        for company_el in root.iter("COMPANY"):
            name_el = company_el.find("NAME")
            if name_el is not None and name_el.text:
                result.metadata["company_name"] = name_el.text.strip()
                return

    # ------------------------------------------------------------------ #
    # VOUCHER parsing
    # ------------------------------------------------------------------ #

    def _parse_voucher(
        self, elem: ET.Element, result: ParsedData
    ) -> List[Dict[str, Any]]:
        """Parse a single VOUCHER element into one or more flat records.

        A voucher with N ledger entries or inventory entries produces N
        records, each carrying the voucher-level fields plus the entry-level
        fields.
        """
        # Voucher-level fields
        vch_type = (
            elem.attrib.get(XML_VCHTYPE, "")
            or elem.attrib.get("VCHTYPE", "")
            or _text(elem, XML_VCHTYPE)
        )
        raw_date = _text(elem, XML_DATE)
        date = _parse_tally_date(raw_date) or raw_date
        voucher_number = _text(elem, XML_VOUCHERNUMBER)
        party_ledger = _text(elem, XML_PARTYLEDGERNAME)
        narration = _text(elem, XML_NARRATION)
        reference = _text(elem, XML_REFERENCE)
        currency = _text(elem, XML_CURRENCYNAME)
        exchange_rate = _float(elem, XML_EXCHANGERATE)
        cost_centre = _text(elem, XML_COSTCENTRENAME)

        base: Dict[str, Any] = {
            "_record_type": "voucher",
            "voucher_type": vch_type,
            "date": date,
            "voucher_number": voucher_number,
            "party_ledger": party_ledger,
            "narration": narration,
        }
        if reference:
            base["reference"] = reference
        if currency:
            base["currency"] = currency
        if exchange_rate is not None:
            base["exchange_rate"] = exchange_rate
        if cost_centre:
            base["cost_centre"] = cost_centre

        records: List[Dict[str, Any]] = []

        # --- Inventory entries ----------------------------------------
        inv_entries = list(elem.findall(XML_ALLINVENTORYENTRIES))
        for inv in inv_entries:
            rec = dict(base)
            rec["item_name"] = _text(inv, XML_STOCKITEMNAME)
            rec["rate"] = _float(inv, XML_RATE)
            rec["billed_qty"] = _float(inv, XML_BILLEDQTY)
            rec["actual_qty"] = _float(inv, XML_ACTUALQTY)
            raw_amt = _float(inv, XML_AMOUNT)
            if raw_amt is not None:
                # Tally: negative = debit, positive = credit
                rec["amount"] = abs(raw_amt)
                rec["is_debit"] = raw_amt < 0
            records.append(rec)

        # --- Ledger entries -------------------------------------------
        ledger_entries = list(elem.findall(XML_ALLLEDGERENTRIES))
        for le in ledger_entries:
            rec = dict(base)
            rec["ledger_name"] = _text(le, XML_LEDGERNAME)
            raw_amt = _float(le, XML_AMOUNT)
            if raw_amt is not None:
                rec["amount"] = abs(raw_amt)
                rec["is_debit"] = raw_amt < 0
                if raw_amt < 0:
                    rec["debit"] = abs(raw_amt)
                    rec["credit"] = 0.0
                else:
                    rec["debit"] = 0.0
                    rec["credit"] = raw_amt

            is_deemed = _text(le, XML_ISDEEMEDPOSITIVE)
            if is_deemed:
                rec["is_deemed_positive"] = is_deemed.upper() in ("YES", "TRUE")

            records.append(rec)

        # If no sub-entries, create a single record from voucher level
        if not records:
            result.add_warning(
                f"Voucher {voucher_number or '(no number)'} has no ledger "
                f"or inventory entries."
            )
            records.append(base)

        return records

    # ------------------------------------------------------------------ #
    # LEDGER master parsing
    # ------------------------------------------------------------------ #

    def _parse_ledger(
        self, elem: ET.Element, result: ParsedData
    ) -> Optional[Dict[str, Any]]:
        """Parse a LEDGER master element."""
        name = elem.attrib.get("NAME", "") or _text(elem, "NAME")
        if not name:
            # Tally sometimes puts ledger name in the NAME attribute
            name = _text(elem, XML_LEDGERNAME)
        if not name:
            result.add_warning("LEDGER element without a name; skipping.")
            return None

        parent_group = _text(elem, XML_PARENT)
        opening_balance = _float(elem, XML_OPENINGBALANCE)
        closing_balance = _float(elem, XML_CLOSINGBALANCE)

        # Address -- may have multiple ADDRESS lines
        address = _multi_text(elem, XML_ADDRESS)
        # Also check ADDRESS > ADDRESS.LIST pattern
        if not address:
            addr_list = elem.find("ADDRESS.LIST")
            if addr_list is not None:
                address = _multi_text(addr_list, "ADDRESS")

        rec: Dict[str, Any] = {
            "_record_type": "ledger",
            "ledger_name": name,
            "parent_group": parent_group,
        }

        if opening_balance is not None:
            rec["opening_balance"] = opening_balance
        if closing_balance is not None:
            rec["closing_balance"] = closing_balance
        if address:
            rec["address"] = address

        # Contact fields
        for xml_tag, key in (
            (XML_MAILINGNAME, "mailing_name"),
            (XML_COUNTRYNAME, "country"),
            (XML_STATENAME, "state"),
            (XML_PINCODE, "pincode"),
            (XML_LEDGERPHONE, "phone"),
            (XML_LEDGERMOBILE, "mobile"),
            (XML_EMAIL, "email"),
            (XML_WEBSITE, "website"),
            (XML_GSTREGISTRATIONTYPE, "gst_registration_type"),
            (XML_PARTYGSTIN, "gstin"),
            (XML_VATDEALERTYPE, "vat_dealer_type"),
            (XML_TAXNUMBER, "tax_number"),
            (XML_CURRENCYNAME, "currency"),
        ):
            val = _text(elem, xml_tag)
            if val:
                rec[key] = val

        return rec

    # ------------------------------------------------------------------ #
    # STOCKITEM master parsing
    # ------------------------------------------------------------------ #

    def _parse_stockitem(
        self, elem: ET.Element, result: ParsedData
    ) -> Optional[Dict[str, Any]]:
        """Parse a STOCKITEM master element."""
        name = elem.attrib.get("NAME", "") or _text(elem, "NAME")
        if not name:
            name = _text(elem, XML_STOCKITEMNAME)
        if not name:
            result.add_warning("STOCKITEM element without a name; skipping.")
            return None

        rec: Dict[str, Any] = {
            "_record_type": "stockitem",
            "item_name": name,
        }

        parent_group = _text(elem, XML_PARENT)
        if parent_group:
            rec["stock_group"] = parent_group

        # Unit of measure
        for tag in ("BASEUNITS", "ADDITIONALUNITS"):
            unit = _text(elem, tag)
            if unit:
                rec["unit"] = unit
                break

        # Rates & values
        opening_rate = _float(elem, "OPENINGRATE")
        if opening_rate is not None:
            rec["rate"] = opening_rate
        opening_value = _float(elem, "OPENINGVALUE")
        if opening_value is not None:
            rec["opening_value"] = opening_value
        opening_balance = _float(elem, "OPENINGBALANCE")
        if opening_balance is not None:
            rec["opening_balance"] = opening_balance

        # GST / HSN
        for tag in ("GSTDETAILS", "HSNDETAILS"):
            detail = elem.find(tag)
            if detail is not None:
                hsn = _text(detail, "HSNCODE")
                if hsn:
                    rec["hsn_code"] = hsn
                gst_rate = _float(detail, "TAXRATE") or _float(detail, "GSTRATE")
                if gst_rate is not None:
                    rec["gst_rate"] = gst_rate

        narration = _text(elem, XML_NARRATION)
        if narration:
            rec["narration"] = narration

        return rec

    # ------------------------------------------------------------------ #
    # Grouping
    # ------------------------------------------------------------------ #

    @staticmethod
    def _group_vouchers(
        vouchers: List[Dict[str, Any]],
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Group voucher records by their voucher type slug."""
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for rec in vouchers:
            raw_vt = str(rec.get("voucher_type", "")).strip()
            slug = VOUCHER_TYPES.get(raw_vt, "_unknown")
            groups.setdefault(slug, []).append(rec)
        return groups
