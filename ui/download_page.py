"""
Download Page: Run mappers, generate Excel, show preview, provide download.
"""

import streamlit as st
import pandas as pd

from config.field_mappings import VOUCHER_TYPE_TO_MODULE
from generators.review_sheet import ReviewCollector
from generators.excel_generator import ZohoExcelGenerator
from normalizers.dedup import detect_duplicates

# Import all mappers
from mappers.invoice_mapper import InvoiceMapper
from mappers.bill_mapper import BillMapper
from mappers.journal_mapper import JournalMapper
from mappers.contact_mapper import ContactMapper
from mappers.coa_mapper import COAMapper
from mappers.item_mapper import ItemMapper
from mappers.credit_note_mapper import CreditNoteMapper, VendorCreditMapper
from mappers.payment_mapper import CustomerPaymentMapper, VendorPaymentMapper
from mappers.opening_balance_mapper import OpeningBalanceMapper
from mappers.bank_transaction_mapper import BankTransactionMapper


# Mapper registry — voucher_types use the slug keys from VOUCHER_TYPES
# (parsers group records under these slug keys: "sales", "purchase", etc.)
MAPPER_REGISTRY = {
    "invoices": {"mapper": InvoiceMapper, "voucher_types": ["sales"]},
    "bills": {"mapper": BillMapper, "voucher_types": ["purchase"]},
    "manual_journals": {"mapper": JournalMapper, "voucher_types": ["journal"]},
    "contacts": {"mapper": ContactMapper, "voucher_types": []},
    "chart_of_accounts": {"mapper": COAMapper, "voucher_types": []},
    "items": {"mapper": ItemMapper, "voucher_types": []},
    "credit_notes": {"mapper": CreditNoteMapper, "voucher_types": ["credit_note"]},
    "vendor_credits": {"mapper": VendorCreditMapper, "voucher_types": ["debit_note"]},
    "customer_payments": {"mapper": CustomerPaymentMapper, "voucher_types": ["receipt"]},
    "vendor_payments": {"mapper": VendorPaymentMapper, "voucher_types": ["payment"]},
    "opening_balances": {"mapper": OpeningBalanceMapper, "voucher_types": []},
    "bank_transactions": {"mapper": BankTransactionMapper, "voucher_types": ["contra"]},
}


def render_download_page():
    """Render the download page with generated output."""
    if "parsed_data" not in st.session_state or "processing_options" not in st.session_state:
        st.warning("No data to process. Please go back.")
        if st.button("Back to Upload"):
            st.session_state.stage = "upload"
            st.rerun()
        return

    parsed_data = st.session_state.parsed_data
    options = st.session_state.processing_options
    selected_modules = options["selected_modules"]

    st.header("Generated Output")

    # Run mapping pipeline
    if "mapping_results" not in st.session_state:
        review = ReviewCollector()
        sheets = {}
        results = {}

        progress_bar = st.progress(0, text="Processing...")
        total_steps = len(selected_modules)

        for step, module_key in enumerate(selected_modules):
            progress_bar.progress(
                (step + 1) / total_steps,
                text=f"Processing {MAPPER_REGISTRY[module_key]['mapper']().module_name}..."
            )

            reg = MAPPER_REGISTRY[module_key]
            mapper = reg["mapper"]()

            # Get records for this mapper
            records = _get_records_for_module(parsed_data, module_key, reg["voucher_types"])

            if not records:
                review.add(
                    module=mapper.module_name,
                    row=0,
                    field="",
                    issue=f"No records found for {mapper.module_name}",
                    original="",
                    fix="Check if the source file contains the expected voucher types",
                )
                continue

            # Run mapper
            result = mapper.map(records, options)
            results[module_key] = result

            # Add to sheets
            if not result.output_df.empty:
                sheets[mapper.module_name] = result.output_df

            # Collect warnings
            for w in result.warnings:
                # Parse warning into ReviewItem
                review.add(
                    module=mapper.module_name,
                    row=0,
                    field="",
                    issue=w,
                )

            # Duplicate detection
            if options.get("handle_duplicates") and not result.output_df.empty:
                key_cols = _get_dedup_keys(module_key)
                valid_keys = [k for k in key_cols if k in result.output_df.columns]
                if valid_keys:
                    _, dup_warnings = detect_duplicates(result.output_df, valid_keys)
                    for dw in dup_warnings:
                        review.add(
                            module=mapper.module_name,
                            row=0,
                            field="",
                            issue=dw,
                        )

        progress_bar.empty()

        # Generate Excel
        generator = ZohoExcelGenerator()
        excel_bytes = generator.generate(sheets, review)

        st.session_state.mapping_results = results
        st.session_state.review = review
        st.session_state.sheets = sheets
        st.session_state.excel_bytes = excel_bytes

    results = st.session_state.mapping_results
    review = st.session_state.review
    sheets = st.session_state.sheets
    excel_bytes = st.session_state.excel_bytes

    # Migration Summary
    st.subheader("Migration Summary")
    summary_data = []
    total_records = 0
    total_warnings = 0

    for module_key, result in results.items():
        summary_data.append({
            "Module": result.module_name,
            "Records Mapped": result.record_count,
            "Warnings": len(result.warnings),
            "Skipped": len(result.skipped_records),
        })
        total_records += result.record_count
        total_warnings += len(result.warnings)

    if summary_data:
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Records", f"{total_records:,}")
        with col2:
            st.metric("Modules Generated", len(sheets))
        with col3:
            st.metric("Warnings", total_warnings)

        st.dataframe(pd.DataFrame(summary_data), use_container_width=True, hide_index=True)

    # Output preview tabs
    if sheets:
        st.subheader("Output Preview")
        tab_names = list(sheets.keys()) + (["Review & Warnings"] if review.has_items() else [])
        tabs = st.tabs(tab_names)

        for i, (name, df) in enumerate(sheets.items()):
            with tabs[i]:
                st.dataframe(df.head(50), use_container_width=True, height=350)
                st.caption(f"Showing first 50 of {len(df)} rows")

        if review.has_items():
            with tabs[-1]:
                review_df = review.to_dataframe()
                st.dataframe(review_df, use_container_width=True, height=350)
                st.caption(f"{len(review_df)} items to review")

    # Download button
    st.divider()

    col1, col2 = st.columns([2, 1])
    with col1:
        st.download_button(
            label="Download Zoho Books Import File (.xlsx)",
            data=excel_bytes.getvalue(),
            file_name=f"TallyBridge_ZohoImport_{st.session_state.filename.rsplit('.', 1)[0]}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True,
        )
    with col2:
        if st.button("Start Over", use_container_width=True):
            # Clear all session state
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.session_state.stage = "upload"
            st.rerun()

    # Review details
    if review.has_items():
        st.subheader("Review & Warnings")
        st.markdown(
            "The following items need manual review before importing into Zoho Books:"
        )

        summary = review.get_summary()
        for category, count in sorted(summary.items(), key=lambda x: -x[1]):
            st.markdown(f"- **{category}**: {count} item(s)")

        with st.expander("View All Warnings"):
            review_df = review.to_dataframe()
            st.dataframe(review_df, use_container_width=True)


def _get_records_for_module(parsed_data, module_key: str, voucher_types: list) -> list:
    """Get the appropriate records for a module from parsed data."""
    if voucher_types:
        records = []
        for vtype in voucher_types:
            records.extend(parsed_data.voucher_groups.get(vtype, []))
        return records
    # For non-voucher modules (contacts, COA, items, opening balances),
    # use all records
    return parsed_data.records


def _get_dedup_keys(module_key: str) -> list:
    """Return deduplication key columns for a module."""
    dedup_keys = {
        "invoices": ["Invoice#", "Invoice Date", "Item Total"],
        "bills": ["Bill#", "Bill Date", "Item Total"],
        "manual_journals": ["Journal#", "Journal Date", "Debit"],
        "customer_payments": ["Payment#", "Payment Date", "Amount"],
        "vendor_payments": ["Payment#", "Payment Date", "Amount"],
        "credit_notes": ["CreditNote#", "CreditNote Date", "Item Total"],
        "vendor_credits": ["VendorCredit#", "VendorCredit Date", "Item Total"],
        "bank_transactions": ["Reference Number", "Transaction Date", "Debit"],
        "contacts": ["Display Name"],
        "chart_of_accounts": ["Account Name"],
        "items": ["Item Name"],
        "opening_balances": ["Account Name"],
    }
    return dedup_keys.get(module_key, [])
