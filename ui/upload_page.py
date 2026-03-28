"""
Upload Page: File uploader + auto-detection display.
"""

import streamlit as st
from parsers.detector import detect_file


def render_upload_page():
    """Render the file upload page."""
    st.header("Upload Tally Export")
    st.markdown(
        "Upload your Tally export file (CSV, XML, Excel, or Text) "
        "and TallyBridge will auto-detect its structure."
    )

    uploaded_file = st.file_uploader(
        "Choose a Tally export file",
        type=["csv", "xml", "xls", "xlsx", "txt"],
        help="Supported: CSV, XML, XLS, XLSX, TXT from Tally exports",
    )

    if uploaded_file is not None:
        file_bytes = uploaded_file.read()
        filename = uploaded_file.name

        with st.spinner("Analyzing file structure..."):
            detection = detect_file(file_bytes, filename)

        # Store in session state
        st.session_state.file_bytes = file_bytes
        st.session_state.filename = filename
        st.session_state.detection = detection

        # Display detection results
        st.success(f"File analyzed: **{filename}** ({len(file_bytes):,} bytes)")

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("File Format", detection.file_format.upper())
        with col2:
            report_type = detection.tally_report_type or "unknown"
            st.metric("Report Type", report_type.replace("_", " ").title())
        with col3:
            st.metric("Confidence", f"{detection.confidence:.0%}")

        st.metric("Rows Detected", f"{detection.row_count:,}")

        if detection.voucher_types_found:
            st.subheader("Voucher Types Found")
            vtype_list = sorted(detection.voucher_types_found)
            cols = st.columns(min(len(vtype_list), 4))
            for i, vtype in enumerate(vtype_list):
                with cols[i % len(cols)]:
                    st.info(vtype)

        if detection.warnings:
            with st.expander(f"Detection Warnings ({len(detection.warnings)})"):
                for w in detection.warnings:
                    st.warning(w)

        st.divider()

        if st.button("Proceed to Preview", type="primary", width="stretch"):
            st.session_state.stage = "preview"
            st.rerun()

    else:
        # Show supported formats info
        st.info(
            "**Supported Tally Export Types:**\n"
            "- Day Book (voucher transactions)\n"
            "- Ledger Vouchers\n"
            "- Trial Balance\n"
            "- Ledger Masters (Chart of Accounts / Contacts)\n"
            "- Stock Summary (Items)\n"
            "- Any Tally XML data dump"
        )
