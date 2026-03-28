"""
Contact Mapper: Tally ledger masters (Sundry Debtors/Creditors) → Zoho Books Contacts.

Infers Customer vs Vendor from Tally group. Extracts address, GSTIN, phone, email.
"""

from typing import Any, Dict, List, Optional

from config.field_mappings import CONTACT_FIELD_MAP
from config.zoho_templates import ZOHO_CONTACTS
from config.account_type_map import get_contact_type
from mappers.base_mapper import BaseMapper, MappingResult
from normalizers.date_normalizer import normalize_date
from normalizers.amount_normalizer import normalize_amount
from normalizers.text_normalizer import normalize_ledger_name, clean_for_excel


class ContactMapper(BaseMapper):

    def __init__(self):
        super().__init__(
            field_map=CONTACT_FIELD_MAP,
            zoho_columns=ZOHO_CONTACTS,
            module_name="Contacts",
            module_key="contacts",
        )

    def map(self, records: List[Dict[str, Any]], options: Optional[Dict[str, Any]] = None) -> MappingResult:
        options = options or {}
        rows = []
        warnings = []
        skipped = []

        for idx, record in enumerate(records, start=1):
            try:
                row, row_warnings = self._map_contact(record, idx)
                if row:
                    rows.append(row)
                    warnings.extend(row_warnings)
            except Exception as e:
                warnings.append(f"Row {idx}: Error mapping contact — {str(e)}")
                skipped.append({"row": idx, "reason": str(e), "data": record})

        return self._build_result(rows, warnings, skipped)

    def _map_contact(self, record: Dict[str, Any], idx: int) -> tuple:
        warnings = []
        row = self._create_empty_row()

        # Display Name
        name = record.get("LEDGERNAME") or record.get("ledger_name") or record.get("particulars") or record.get("NAME", "")
        name = normalize_ledger_name(str(name))
        row["Display Name"] = name

        if not name or name.strip() == "":
            row["Display Name"] = f"Unknown Party — Row {idx}"
            warnings.append(f"Row {idx}: Missing contact name, set to 'Unknown Party — Row {idx}'")

        # Company Name
        mailing_name = record.get("MAILINGNAME") or record.get("mailing_name") or record.get("company", "")
        row["Company Name"] = clean_for_excel(str(mailing_name)) if mailing_name else name

        # Customer Type (inferred from Tally group)
        tally_group = record.get("PARENT") or record.get("parent_group") or record.get("group") or record.get("_tally_group", "")
        tally_group = str(tally_group).strip()
        row["Customer Type"] = get_contact_type(tally_group)

        # Currency
        currency = record.get("CURRENCYNAME") or record.get("currency", "")
        row["Currency Code"] = str(currency).strip()

        # Address fields
        address = record.get("ADDRESS") or record.get("address", "")
        if isinstance(address, list):
            # Tally XML ADDRESS.LIST returns a list of lines
            address_lines = [str(a).strip() for a in address if a]
            row["Contact Address"] = address_lines[0] if len(address_lines) > 0 else ""
            row["Street2"] = address_lines[1] if len(address_lines) > 1 else ""
            row["City"] = address_lines[2] if len(address_lines) > 2 else ""
        elif address:
            row["Contact Address"] = clean_for_excel(str(address))

        row["State"] = clean_for_excel(str(record.get("STATENAME") or record.get("state", "")))
        row["Country"] = clean_for_excel(str(record.get("COUNTRYNAME") or record.get("country", "")))
        row["Zip"] = str(record.get("PINCODE") or record.get("pincode") or record.get("zip", "")).strip()

        # Contact details
        row["Phone"] = str(record.get("LEDGERPHONE") or record.get("phone", "")).strip()
        row["Mobile"] = str(record.get("LEDGERMOBILE") or record.get("mobile", "")).strip()
        row["Email"] = str(record.get("EMAIL") or record.get("email", "")).strip()
        row["Website"] = str(record.get("WEBSITE") or record.get("website", "")).strip()

        # GST fields
        gstin = record.get("PARTYGSTIN") or record.get("gstin", "")
        row["GST Identification Number (GSTIN)"] = str(gstin).strip()

        gst_type = record.get("GSTREGISTRATIONTYPE") or record.get("gst_registration_type") or record.get("gst_treatment", "")
        if gst_type:
            row["GST Treatment"] = self._map_gst_treatment(str(gst_type))
        elif gstin:
            row["GST Treatment"] = "business_gst"

        # VAT fields
        vat_number = record.get("TAXNUMBER") or record.get("tax_number") or record.get("vat_number", "")
        row["VAT Number"] = str(vat_number).strip()
        if vat_number:
            row["VAT Treatment"] = "vat_registered"

        # Opening Balance
        ob_raw = record.get("OPENINGBALANCE") or record.get("opening_balance", "")
        if ob_raw:
            ob, ob_warn = normalize_amount(ob_raw)
            if ob_warn:
                warnings.append(f"Row {idx}: Opening Balance — {ob_warn}")

            # Correct direction: Debtors = positive, Creditors = negative
            if row["Customer Type"] == "Vendor":
                # Payable: should be negative in Zoho
                row["Opening Balance"] = -abs(ob) if ob else ""
                if ob > 0:
                    warnings.append(
                        f"Row {idx}: Opening balance for vendor '{name}' was positive ({ob}), "
                        f"converted to negative (-{abs(ob)})"
                    )
            else:
                # Receivable: should be positive
                row["Opening Balance"] = abs(ob) if ob else ""
                if ob < 0:
                    warnings.append(
                        f"Row {idx}: Opening balance for customer '{name}' was negative ({ob}), "
                        f"converted to positive ({abs(ob)})"
                    )

        # Opening Balance Date
        ob_date_raw = record.get("OPENINGBALANCEDATE") or record.get("ob_date", "")
        if ob_date_raw:
            ob_date, _ = normalize_date(str(ob_date_raw))
            row["Opening Balance Date"] = ob_date or ""

        return row, warnings

    def _map_gst_treatment(self, tally_gst_type: str) -> str:
        """Map Tally GST registration type to Zoho GST Treatment."""
        mapping = {
            "regular": "business_gst",
            "composition": "business_gst",
            "consumer": "consumer",
            "unregistered": "business_none",
            "unknown": "business_none",
        }
        return mapping.get(tally_gst_type.strip().lower(), "business_none")
