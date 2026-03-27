"""
Preview Page: Show parsed data + column mapping preview.
"""

import streamlit as st
import pandas as pd

from parsers.detector import DetectionResult
from parsers.csv_parser import TallyCSVParser
from parsers.xml_parser import TallyXMLParser
from parsers.excel_parser import TallyExcelParser
from parsers.text_parser import TallyTextParser


def get_parser(detection: DetectionResult):
    """Return the appropriate parser based on detection."""
    parsers = [
        TallyCSVParser(),
        TallyXMLParser(),
        TallyExcelParser(),
        TallyTextParser(),
    ]
    for parser in parsers:
        if parser.can_handle(detection):
            return parser
    return TallyCSVParser()  # fallback


def render_preview_page():
    """Render the data preview page."""
    if "detection" not in st.session_state:
        st.warning("No file uploaded. Please go back to upload.")
        if st.button("Back to Upload"):
            st.session_state.stage = "upload"
            st.rerun()
        return

    detection = st.session_state.detection
    file_bytes = st.session_state.file_bytes
    filename = st.session_state.filename

    st.header("Data Preview")
    st.caption(f"File: {filename} | Format: {detection.file_format.upper()} | Type: {detection.tally_report_type.replace('_', ' ').title()}")

    # Parse the file
    if "parsed_data" not in st.session_state:
        with st.spinner("Parsing file..."):
            parser = get_parser(detection)
            parsed_data = parser.parse(file_bytes, detection)
            st.session_state.parsed_data = parsed_data

    parsed_data = st.session_state.parsed_data

    # Show raw data preview
    st.subheader("Raw Data")
    if not parsed_data.raw_df.empty:
        st.dataframe(
            parsed_data.raw_df.head(100),
            use_container_width=True,
            height=400,
        )
        st.caption(f"Showing first 100 of {len(parsed_data.raw_df)} rows")
    else:
        st.info("No tabular data to preview (XML data parsed into structured records)")

    # Column mapping preview
    if parsed_data.raw_df is not None and not parsed_data.raw_df.empty:
        st.subheader("Column Detection")
        col_data = []
        from config.tally_constants import TALLY_COLUMN_ALIASES
        for col in parsed_data.raw_df.columns:
            canonical = "—"
            col_lower = str(col).strip().lower()
            for canon, aliases in TALLY_COLUMN_ALIASES.items():
                if col_lower in [a.lower() for a in aliases]:
                    canonical = canon
                    break
            col_data.append({
                "Original Column": str(col),
                "Detected As": canonical,
                "Sample Values": str(parsed_data.raw_df[col].dropna().head(3).tolist()),
            })
        st.dataframe(pd.DataFrame(col_data), use_container_width=True, hide_index=True)

    # Voucher type breakdown
    if parsed_data.voucher_groups:
        st.subheader("Voucher Type Breakdown")
        breakdown = {k: len(v) for k, v in parsed_data.voucher_groups.items()}
        breakdown_df = pd.DataFrame(
            [{"Voucher Type": k, "Count": v} for k, v in sorted(breakdown.items(), key=lambda x: -x[1])]
        )
        col1, col2 = st.columns([2, 1])
        with col1:
            st.dataframe(breakdown_df, use_container_width=True, hide_index=True)
        with col2:
            st.bar_chart(breakdown_df.set_index("Voucher Type"))

    # Parse warnings
    if parsed_data.warnings:
        with st.expander(f"Parse Warnings ({len(parsed_data.warnings)})"):
            for w in parsed_data.warnings:
                st.warning(w)

    # Metadata
    if parsed_data.metadata:
        with st.expander("File Metadata"):
            for k, v in parsed_data.metadata.items():
                st.text(f"{k}: {v}")

    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Back to Upload", use_container_width=True):
            # Clear parsed data on back
            for key in ["parsed_data", "detection", "file_bytes", "filename"]:
                st.session_state.pop(key, None)
            st.session_state.stage = "upload"
            st.rerun()
    with col2:
        if st.button("Configure & Generate", type="primary", use_container_width=True):
            st.session_state.stage = "configure"
            st.rerun()
