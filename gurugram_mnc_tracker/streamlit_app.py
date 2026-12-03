"""
Streamlit Dashboard for Gurugram MNC Live Hiring Tracker (Last 48 Hours).
Run locally:
    streamlit run gurugram_mnc_tracker/streamlit_app.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
EXCEL_PATH = BASE_DIR / "Gurugram_MNC_Live_Hiring.xlsx"
FETCH_SCRIPT = BASE_DIR / "fetch_gurugram_mnc_jobs.py"

st.set_page_config(
    page_title="Gurugram MNC Live Hiring Tracker",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(ttl=300)
def load_hiring_data(excel_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    df_data = pd.read_excel(excel_path, sheet_name="Live_MNC_Hiring_Data")
    df_summary = pd.read_excel(excel_path, sheet_name="Summary_Metrics")
    df_data["Roles_Numeric"] = pd.to_numeric(
        df_data["Total Open Roles (Last 2 Days)"], errors="coerce"
    )
    return df_data, df_summary


def main() -> None:
    st.title("💼 Gurugram MNC Live Hiring Tracker (Last 48 Hours)")
    st.caption(
        "Track live 48-hour job openings across 125+ Multinational Corporations in Gurugram "
        "and click straight through to apply."
    )

    if not EXCEL_PATH.exists():
        st.warning("No hiring data found yet. Click **Refresh Live Data** in the sidebar to run the scraper.")
        if st.button("Run Initial Scrape"):
            with st.spinner("Fetching live Gurugram MNC hiring data..."):
                subprocess.run([sys.executable, str(FETCH_SCRIPT)], check=True)
            st.cache_data.clear()
            st.rerun()
        return

    df_data, _ = load_hiring_data(EXCEL_PATH)

    # --- Sidebar Filters & Actions ---
    with st.sidebar:
        st.header("🔍 Filters & Controls")

        search_query = st.text_input("Search Company", placeholder="e.g., Google, Mastercard, MongoDB")

        only_active = st.checkbox("Only Actively Hiring (> 0 roles)", value=True)

        all_hubs = sorted(df_data["Gurugram Office Hub"].dropna().unique().tolist())
        selected_hubs = st.multiselect("Gurugram Office Hub", options=all_hubs, default=[])

        all_sectors = sorted(df_data["Sector"].dropna().unique().tolist())
        selected_sectors = st.multiselect("Industry Sector", options=all_sectors, default=[])

        all_sources = sorted(df_data["Data Source / API Used"].dropna().unique().tolist())
        selected_sources = st.multiselect("Data Source", options=all_sources, default=[])

        st.divider()

        if st.button("🔄 Refresh Live Data Now", use_container_width=True):
            with st.spinner("Querying 125+ MNC career APIs (takes ~60-90s)..."):
                proc = subprocess.run(
                    [sys.executable, str(FETCH_SCRIPT)],
                    capture_output=True,
                    text=True,
                )
            if proc.returncode == 0:
                st.cache_data.clear()
                st.success("Live data refreshed!")
                st.rerun()
            else:
                st.error(f"Refresh failed:\n{proc.stderr[:400]}")

        with open(EXCEL_PATH, "rb") as f:
            st.download_button(
                label="📥 Download Excel Workbook",
                data=f.read(),
                file_name="Gurugram_MNC_Live_Hiring.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )

    # --- Apply Filters ---
    filtered = df_data.copy()
    if search_query.strip():
        filtered = filtered[
            filtered["Company Name"].str.contains(search_query.strip(), case=False, na=False)
        ]
    if only_active:
        filtered = filtered[filtered["Roles_Numeric"].fillna(0) > 0]
    if selected_hubs:
        filtered = filtered[filtered["Gurugram Office Hub"].isin(selected_hubs)]
    if selected_sectors:
        filtered = filtered[filtered["Sector"].isin(selected_sectors)]
    if selected_sources:
        filtered = filtered[filtered["Data Source / API Used"].isin(selected_sources)]

    # --- Top KPIs ---
    total_tracked = len(df_data)
    active_mncs = int((df_data["Roles_Numeric"].fillna(0) > 0).sum())
    total_roles_48h = int(df_data["Roles_Numeric"].fillna(0).sum())
    last_checked = (
        str(df_data["Last Checked (IST)"].dropna().iloc[0])
        if not df_data["Last Checked (IST)"].dropna().empty
        else "N/A"
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("MNCs Tracked", total_tracked)
    k2.metric("Actively Hiring (48h)", active_mncs)
    k3.metric("Total Open Roles (48h)", total_roles_48h)
    k4.metric("Last Checked (IST)", last_checked)

    st.divider()

    # --- Main Interactive Table ---
    st.subheader(f"📋 Matching Companies ({len(filtered)})")
    display_cols = [
        "Company Name",
        "Sector",
        "Gurugram Office Hub",
        "Total Open Roles (Last 2 Days)",
        "Direct Hiring Link (Gurugram Filtered)",
        "Data Source / API Used",
        "Last Checked (IST)",
    ]
    st.dataframe(
        filtered[display_cols],
        use_container_width=True,
        hide_index=True,
        height=520,
        column_config={
            "Direct Hiring Link (Gurugram Filtered)": st.column_config.LinkColumn(
                "Apply / Careers Link",
                display_text="Apply / View Jobs ↗",
            ),
            "Total Open Roles (Last 2 Days)": st.column_config.TextColumn(
                "Open Roles (48h)",
            ),
        },
    )

    # --- Visual Breakdown ---
    st.divider()
    c1, c2 = st.columns(2)

    active_df = df_data[df_data["Roles_Numeric"].fillna(0) > 0].copy()
    with c1:
        st.subheader("📍 Open Roles by Gurugram Hub")
        if not active_df.empty:
            hub_chart = (
                active_df.groupby("Gurugram Office Hub")["Roles_Numeric"]
                .sum()
                .sort_values(ascending=False)
            )
            st.bar_chart(hub_chart)
        else:
            st.info("No active roles to chart.")

    with c2:
        st.subheader("🏢 Top Hiring Sectors (48h)")
        if not active_df.empty:
            sector_chart = (
                active_df.groupby("Sector")["Roles_Numeric"]
                .sum()
                .sort_values(ascending=False)
                .head(10)
            )
            st.bar_chart(sector_chart)
        else:
            st.info("No active roles to chart.")


if __name__ == "__main__":
    main()
