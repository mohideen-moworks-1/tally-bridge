"""
Config Page: Module selection, mapping overrides, processing options.
"""

import streamlit as st

from config.field_mappings import VOUCHER_TYPE_TO_MODULE
from config.zoho_templates import ZOHO_MODULES


# Map report types to default modules
REPORT_TYPE_DEFAULT_MODULES = {
    "day_book": ["invoices", "bills", "manual_journals", "customer_payments", "vendor_payments"],
    "ledger_vouchers": ["invoices", "bills", "manual_journals"],
    "trial_balance": ["opening_balances"],
    "balance_sheet": ["opening_balances"],
    "profit_loss": ["opening_balances"],
    "stock_summary": ["items"],
    "ledger_master": ["contacts", "chart_of_accounts"],
    "group_master": ["chart_of_accounts"],
    "group_summary": ["chart_of_accounts"],
    "unknown": [],
}


def render_config_page():
    """Render the configuration page."""
    if "parsed_data" not in st.session_state:
        st.warning("No data parsed. Please go back.")
        if st.button("Back to Upload"):
            st.session_state.stage = "upload"
            st.rerun()
        return

    parsed_data = st.session_state.parsed_data
    detection = st.session_state.detection

    st.header("Configure Output")
    st.caption("Select which Zoho Books modules to generate and configure options.")

    # Determine which modules to suggest
    suggested_modules = set()

    # From voucher types found (group keys are slugs like "sales", "purchase")
    slug_to_module = {
        "sales": "invoices",
        "purchase": "bills",
        "journal": "manual_journals",
        "payment": "vendor_payments",
        "receipt": "customer_payments",
        "contra": "bank_transactions",
        "credit_note": "credit_notes",
        "debit_note": "vendor_credits",
    }
    for vtype in parsed_data.voucher_groups.keys():
        vtype_clean = vtype.strip()
        if vtype_clean in slug_to_module:
            suggested_modules.add(slug_to_module[vtype_clean])
        elif vtype_clean in VOUCHER_TYPE_TO_MODULE:
            suggested_modules.add(VOUCHER_TYPE_TO_MODULE[vtype_clean])

    # From report type
    report_type = detection.tally_report_type
    if report_type in REPORT_TYPE_DEFAULT_MODULES:
        suggested_modules.update(REPORT_TYPE_DEFAULT_MODULES[report_type])

    # If nothing detected, suggest common ones
    if not suggested_modules:
        suggested_modules = {"invoices", "bills", "manual_journals"}

    # Module selection
    st.subheader("Zoho Books Modules")
    st.markdown("Select which import files to generate:")

    selected_modules = {}
    cols = st.columns(3)
    module_keys = list(ZOHO_MODULES.keys())

    for i, key in enumerate(module_keys):
        module = ZOHO_MODULES[key]
        with cols[i % 3]:
            default = key in suggested_modules
            selected_modules[key] = st.checkbox(
                module["display_name"],
                value=default,
                key=f"mod_{key}",
            )

    # Processing options
    st.subheader("Processing Options")

    col1, col2 = st.columns(2)

    with col1:
        date_format = st.selectbox(
            "Output Date Format",
            ["DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"],
            index=0,
            help="Date format for the output Excel file",
        )

        tax_mode = st.selectbox(
            "Tax Region",
            ["Auto-detect", "India (GST)", "GCC (VAT)", "None"],
            index=0,
            help="Tax handling mode",
        )

    with col2:
        base_currency = st.text_input(
            "Base Currency (ISO code)",
            value="INR",
            help="Default currency if not specified in data",
        )

        handle_duplicates = st.checkbox(
            "Flag duplicate transactions",
            value=True,
            help="Detect and flag potential duplicate entries",
        )

    # Summary of what will be generated
    active_modules = [k for k, v in selected_modules.items() if v]

    if active_modules:
        st.subheader("Generation Summary")
        st.markdown(f"**{len(active_modules)} modules** will be generated:")
        for key in active_modules:
            module = ZOHO_MODULES[key]
            # Count records for this module (slug keys from parsers)
            count = 0
            slug_map = {
                "invoices": ["sales"],
                "bills": ["purchase"],
                "manual_journals": ["journal"],
                "customer_payments": ["receipt"],
                "vendor_payments": ["payment"],
                "credit_notes": ["credit_note"],
                "vendor_credits": ["debit_note"],
                "bank_transactions": ["contra"],
            }
            if key in slug_map:
                for vt in slug_map[key]:
                    count += len(parsed_data.voucher_groups.get(vt, []))
            else:
                count = len(parsed_data.records)

            count_str = f" (~{count} records)" if count > 0 else ""
            st.markdown(f"- {module['display_name']}{count_str}")

    # Store options
    st.session_state.processing_options = {
        "selected_modules": active_modules,
        "date_format": date_format,
        "tax_mode": tax_mode,
        "base_currency": base_currency,
        "handle_duplicates": handle_duplicates,
    }

    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Back to Preview", use_container_width=True):
            st.session_state.stage = "preview"
            st.rerun()
    with col2:
        if active_modules:
            if st.button("Generate Zoho Files", type="primary", use_container_width=True):
                st.session_state.stage = "download"
                st.rerun()
        else:
            st.warning("Please select at least one module to generate.")
