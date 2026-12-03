"""
Streamlit Dashboard for Gurugram Junior Data Analyst & Analyst Live Hiring Tracker
Personalized for Haradev Dagur (Data Analyst / Growth Analyst).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
EXCEL_PATH = BASE_DIR / "Gurugram_MNC_Live_Hiring.xlsx"
FETCH_SCRIPT = BASE_DIR / "fetch_gurugram_mnc_jobs.py"
RESUME_PATH = BASE_DIR / "resume_profile.json"

st.set_page_config(
    page_title="Gurugram Junior Data Analyst Live Tracker",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(ttl=300)
def load_hiring_data(excel_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    xl = pd.ExcelFile(excel_path)
    df_jobs = (
        pd.read_excel(xl, sheet_name="Analyst_Job_Openings")
        if "Analyst_Job_Openings" in xl.sheet_names
        else pd.DataFrame()
    )
    df_companies = pd.read_excel(xl, sheet_name="Live_MNC_Hiring_Data")
    df_companies["Roles_Numeric"] = pd.to_numeric(
        df_companies["Total Open Roles (Last 2 Days)"], errors="coerce"
    )
    return df_jobs, df_companies


def load_resume_profile() -> dict:
    if RESUME_PATH.exists():
        return json.loads(RESUME_PATH.read_text(encoding="utf-8"))
    return {"candidate_name": "Haradev Dagur", "headline": "Data Analyst", "skills": []}


def main() -> None:
    profile = load_resume_profile()
    st.title("📊 Gurugram Junior Data Analyst & Analyst Live Tracker")
    st.caption(
        f"Personalized for **{profile.get('candidate_name', 'Candidate')}** "
        f"({profile.get('headline', 'Data Analyst')}) — Junior / Early-Career Analyst roles posted in the **last 48 hours**."
    )

    if not EXCEL_PATH.exists():
        st.warning("No hiring data found yet. Click **Run Initial Scrape** to fetch live Analyst roles.")
        if st.button("Run Initial Scrape"):
            with st.spinner("Querying 128 Gurugram MNCs for Junior Analyst roles..."):
                subprocess.run([sys.executable, str(FETCH_SCRIPT)], check=True)
            st.cache_data.clear()
            st.rerun()
        return

    df_jobs, df_companies = load_hiring_data(EXCEL_PATH)

    # --- Sidebar ---
    with st.sidebar:
        st.header("👤 Resume Profile")
        st.markdown(
            f"**{profile.get('candidate_name')}**\n\n"
            f"*{profile.get('headline')}*\n\n"
            "Core Stack: `SQL`, `Python`, `Pandas`, `Power BI`, `DAX`, `Looker Studio`, "
            "`Tableau`, `Excel`, `BigQuery`, `ETL`, `GA4`"
        )
        st.divider()
        st.header("🔍 Filters & Controls")

        search_query = st.text_input(
            "Search Company, Title, or Skill",
            placeholder="e.g., Data Analyst, Power BI, Google",
        )
        min_match = st.slider("Minimum Resume Match %", min_value=0, max_value=95, value=0, step=5)

        all_hubs = sorted(df_companies["Gurugram Office Hub"].dropna().unique().tolist())
        selected_hubs = st.multiselect("Gurugram Office Hub", options=all_hubs, default=[])

        all_sectors = sorted(df_companies["Sector"].dropna().unique().tolist())
        selected_sectors = st.multiselect("Industry Sector", options=all_sectors, default=[])

        only_active_companies = st.checkbox("Company Tab: Only Hiring (> 0 roles)", value=True)

        st.divider()
        if st.button("🔄 Refresh Live Data Now", use_container_width=True):
            with st.spinner("Scanning 128 Gurugram MNCs for Junior Analyst roles (~60-90s)..."):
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

    # --- Top KPIs ---
    total_tracked = len(df_companies)
    active_mncs = int((df_companies["Roles_Numeric"].fillna(0) > 0).sum())
    total_analyst_roles = int(df_companies["Roles_Numeric"].fillna(0).sum())
    last_checked = (
        str(df_companies["Last Checked (IST)"].dropna().iloc[0])
        if not df_companies["Last Checked (IST)"].dropna().empty
        else "N/A"
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("MNCs Tracked", total_tracked)
    k2.metric("MNCs Hiring Junior Analysts", active_mncs)
    k3.metric("Junior Analyst Roles (48h)", total_analyst_roles)
    k4.metric("Last Checked (IST)", last_checked)

    st.divider()

    tab_jobs, tab_companies = st.tabs(
        ["🎯 Junior Analyst Openings (Apply Now)", "🏢 Company-Level Tracker (128 MNCs)"]
    )

    # --- Tab 1: Individual Job Openings ---
    with tab_jobs:
        if df_jobs.empty:
            st.info("No individual Junior Analyst job postings found in the current 48h window. Try refreshing or check the Company-Level tab.")
        else:
            f_jobs = df_jobs.copy()
            if search_query.strip():
                q = search_query.strip()
                mask = (
                    f_jobs["Company Name"].str.contains(q, case=False, na=False)
                    | f_jobs["Job Title"].str.contains(q, case=False, na=False)
                    | f_jobs["Matched Resume Skills"].str.contains(q, case=False, na=False)
                )
                f_jobs = f_jobs[mask]
            if min_match > 0:
                f_jobs = f_jobs[pd.to_numeric(f_jobs["Resume Match %"], errors="coerce").fillna(0) >= min_match]
            if selected_hubs:
                f_jobs = f_jobs[f_jobs["Gurugram Office Hub"].isin(selected_hubs)]

            st.subheader(f"Matching Junior Analyst Roles ({len(f_jobs)})")
            st.dataframe(
                f_jobs,
                use_container_width=True,
                hide_index=True,
                height=520,
                column_config={
                    "Resume Match %": st.column_config.ProgressColumn(
                        "Resume Match %",
                        format="%d%%",
                        min_value=0,
                        max_value=100,
                    ),
                    "Direct Apply Link": st.column_config.LinkColumn(
                        "Apply",
                        display_text="Apply ↗",
                    ),
                },
            )

    # --- Tab 2: Company-Level Tracker ---
    with tab_companies:
        f_comp = df_companies.copy()
        if search_query.strip():
            q = search_query.strip()
            f_comp = f_comp[
                f_comp["Company Name"].str.contains(q, case=False, na=False)
                | f_comp["Top Matching Analyst Titles"].astype(str).str.contains(q, case=False, na=False)
            ]
        if only_active_companies:
            f_comp = f_comp[f_comp["Roles_Numeric"].fillna(0) > 0]
        if selected_hubs:
            f_comp = f_comp[f_comp["Gurugram Office Hub"].isin(selected_hubs)]
        if selected_sectors:
            f_comp = f_comp[f_comp["Sector"].isin(selected_sectors)]

        display_cols = [
            "Company Name",
            "Sector",
            "Gurugram Office Hub",
            "Total Open Roles (Last 2 Days)",
            "Best Resume Match %",
            "Top Matching Analyst Titles",
            "Direct Hiring Link (Gurugram Filtered)",
            "Data Source / API Used",
        ]
        st.subheader(f"Companies ({len(f_comp)})")
        st.dataframe(
            f_comp[display_cols],
            use_container_width=True,
            hide_index=True,
            height=480,
            column_config={
                "Direct Hiring Link (Gurugram Filtered)": st.column_config.LinkColumn(
                    "Careers Link",
                    display_text="View Jobs ↗",
                ),
                "Total Open Roles (Last 2 Days)": st.column_config.TextColumn(
                    "Analyst Roles (48h)"
                ),
            },
        )

        st.divider()
        c1, c2 = st.columns(2)
        active_df = df_companies[df_companies["Roles_Numeric"].fillna(0) > 0].copy()
        with c1:
            st.subheader("📍 Junior Analyst Roles by Hub")
            if not active_df.empty:
                st.bar_chart(
                    active_df.groupby("Gurugram Office Hub")["Roles_Numeric"]
                    .sum()
                    .sort_values(ascending=False)
                )
        with c2:
            st.subheader("🏢 Top Hiring Sectors (Junior Analysts)")
            if not active_df.empty:
                st.bar_chart(
                    active_df.groupby("Sector")["Roles_Numeric"]
                    .sum()
                    .sort_values(ascending=False)
                    .head(10)
                )


if __name__ == "__main__":
    main()
