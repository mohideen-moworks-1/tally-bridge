"""
TallyBridge — Convert Tally exports to Zoho Books import files.

Run with: streamlit run app.py
"""

import sys
import os

# Add project root to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import streamlit as st

from ui.upload_page import render_upload_page
from ui.preview_page import render_preview_page
from ui.config_page import render_config_page
from ui.download_page import render_download_page


def main():
    st.set_page_config(
        page_title="TallyBridge — Tally to Zoho Books",
        page_icon="\U0001f309",  # bridge at night emoji
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    # Custom styling
    st.markdown("""
    <style>
        .stApp { max-width: 1200px; margin: 0 auto; }
        div[data-testid="stMetric"] {
            background-color: #f0f2f6;
            padding: 12px 16px;
            border-radius: 8px;
        }
    </style>
    """, unsafe_allow_html=True)

    # Header
    st.title("TallyBridge")
    st.caption("Convert Tally exports to Zoho Books-compatible import files")

    # Initialize session state
    if "stage" not in st.session_state:
        st.session_state.stage = "upload"

    # Progress indicator
    stages = ["upload", "preview", "configure", "download"]
    stage_labels = ["Upload", "Preview", "Configure", "Download"]
    current_idx = stages.index(st.session_state.stage)

    cols = st.columns(len(stages))
    for i, (stage, label) in enumerate(zip(stages, stage_labels)):
        with cols[i]:
            if i < current_idx:
                st.markdown(f"~~{i+1}. {label}~~")
            elif i == current_idx:
                st.markdown(f"**{i+1}. {label}**")
            else:
                st.markdown(f"{i+1}. {label}")

    st.divider()

    # Route to current page
    if st.session_state.stage == "upload":
        render_upload_page()
    elif st.session_state.stage == "preview":
        render_preview_page()
    elif st.session_state.stage == "configure":
        render_config_page()
    elif st.session_state.stage == "download":
        render_download_page()

    # Footer
    st.divider()
    st.caption("TallyBridge | Tally data migration tool for Zoho Books")


if __name__ == "__main__":
    main()
