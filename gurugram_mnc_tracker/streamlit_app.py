"""
Streamlit Dashboard for Gurugram Junior Data Analyst & Analyst Live Hiring Tracker
Personalized for Haradev Dagur (Data Analyst / Growth Analyst).
Includes Day Filter (Today, Last 2 Days, 3 to 5 Days, All 5 Days) & One-Click Daily Refresh.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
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
    if not df_jobs.empty and "Days Ago" in df_jobs.columns:
        df_jobs["Days_Numeric"] = pd.to_numeric(df_jobs["Days Ago"], errors="coerce").fillna(2).astype(int)
    df_companies = pd.read_excel(xl, sheet_name="Live_MNC_Hiring_Data")
    df_companies["Roles_48h_Num"] = pd.to_numeric(
        df_companies["Total Open Roles (Last 2 Days)"], errors="coerce"
    )
    if "Roles (3 to 5 Days)" in df_companies.columns:
        df_companies["Roles_3_5d_Num"] = pd.to_numeric(
            df_companies["Roles (3 to 5 Days)"], errors="coerce"
        )
    else:
        df_companies["Roles_3_5d_Num"] = 0
    return df_jobs, df_companies


def load_resume_profile() -> dict:
    if RESUME_PATH.exists():
        return json.loads(RESUME_PATH.read_text(encoding="utf-8"))
    return {"candidate_name": "Haradev Dagur", "headline": "Data Analyst", "skills": []}


def format_compact_ist(raw: str) -> str:
    try:
        clean = raw.replace(" IST", "").strip()
        dt = datetime.strptime(clean, "%Y-%m-%d %H:%M")
        return dt.strftime("%d %b, %H:%M IST")
    except Exception:
        return raw


def run_daily_refresh() -> bool:
    with st.status("Refreshing live Junior Analyst jobs from 128 Gurugram MNCs...", expanded=True) as status:
        st.write("Querying Workday, Greenhouse, SmartRecruiters, Lever, Eightfold & LinkedIn (5-day window)...")
        proc = subprocess.run(
            [sys.executable, str(FETCH_SCRIPT)],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            st.cache_data.clear()
            status.update(label="Live data refreshed successfully!", state="complete", expanded=False)
            return True
        status.update(label="Refresh failed", state="error", expanded=True)
        st.error(proc.stderr[:500] or "Unknown error during refresh.")
        return False


def main() -> None:
    profile = load_resume_profile()
    st.title("📊 Gurugram Junior Data Analyst & Analyst Live Tracker")
    st.caption(
        f"Personalized for **{profile.get('candidate_name', 'Candidate')}** "
        f"({profile.get('headline', 'Data Analyst')}) — Junior / Early-Career Analyst roles (Last 5 Days)."
    )

    if not EXCEL_PATH.exists():
        st.warning("No hiring data found yet. Click **Run Initial Scrape** to fetch live Analyst roles.")
        if st.button("Run Initial Scrape"):
            if run_daily_refresh():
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

        day_filter = st.radio(
            "📅 Posted Date Filter (from present)",
            options=[
                "All (Last 5 Days)",
                "Last 2 Days (<= 48h)",
                "3 to 5 Days",
                "Today (<= 24h)",
            ],
            index=0,
        )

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
        if st.button("🔄 Refresh Live Data Now", use_container_width=True, type="primary"):
            if run_daily_refresh():
                st.rerun()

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
    roles_2d = int(df_companies["Roles_48h_Num"].fillna(0).sum())
    roles_3_5d = int(df_companies["Roles_3_5d_Num"].fillna(0).sum())
    raw_checked = (
        str(df_companies["Last Checked (IST)"].dropna().iloc[0])
        if not df_companies["Last Checked (IST)"].dropna().empty
        else "N/A"
    )
    last_checked = format_compact_ist(raw_checked)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("MNCs Tracked", total_tracked)
    k2.metric("Last 2 Days (<=48h)", roles_2d)
    k3.metric("3 to 5 Days", roles_3_5d)
    k4.metric("Last Checked (IST)", last_checked)

    st.divider()

    tab_jobs, tab_companies = st.tabs(
        ["🎯 Junior Analyst Openings (Apply Now)", "🏢 Company-Level Tracker (128 MNCs)"]
    )

    # --- Tab 1: Individual Job Openings ---
    with tab_jobs:
        if df_jobs.empty:
            st.info("No individual Junior Analyst job postings found. Click **Refresh Live Data Now** in the sidebar.")
        else:
            f_jobs = df_jobs.copy()
            if "Days_Numeric" in f_jobs.columns:
                if day_filter == "Today (<= 24h)":
                    f_jobs = f_jobs[f_jobs["Days_Numeric"] == 0]
                elif day_filter == "Last 2 Days (<= 48h)":
                    f_jobs = f_jobs[f_jobs["Days_Numeric"] <= 2]
                elif day_filter == "3 to 5 Days":
                    f_jobs = f_jobs[(f_jobs["Days_Numeric"] >= 3) & (f_jobs["Days_Numeric"] <= 5)]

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

            st.subheader(f"Matching Junior Analyst Roles — {day_filter} ({len(f_jobs)})")
            display_job_cols = [
                c
                for c in [
                    "Company Name",
                    "Job Title",
                    "Gurugram Office Hub",
                    "Days Ago",
                    "Posted Window",
                    "Resume Match %",
                    "Experience Fit",
                    "Matched Resume Skills",
                    "Direct Apply Link",
                    "Data Source",
                ]
                if c in f_jobs.columns
            ]
            st.dataframe(
                f_jobs[display_job_cols],
                use_container_width=True,
                hide_index=True,
                height=520,
                column_config={
                    "Days Ago": st.column_config.NumberColumn("Days Ago", format="%d d"),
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
            if day_filter == "Last 2 Days (<= 48h)":
                f_comp = f_comp[f_comp["Roles_48h_Num"].fillna(0) > 0]
            elif day_filter == "3 to 5 Days":
                f_comp = f_comp[f_comp["Roles_3_5d_Num"].fillna(0) > 0]
            else:
                f_comp = f_comp[
                    (f_comp["Roles_48h_Num"].fillna(0) > 0)
                    | (f_comp["Roles_3_5d_Num"].fillna(0) > 0)
                ]
        if selected_hubs:
            f_comp = f_comp[f_comp["Gurugram Office Hub"].isin(selected_hubs)]
        if selected_sectors:
            f_comp = f_comp[f_comp["Sector"].isin(selected_sectors)]

        display_cols = [
            c
            for c in [
                "Company Name",
                "Sector",
                "Gurugram Office Hub",
                "Total Open Roles (Last 2 Days)",
                "Roles (3 to 5 Days)",
                "Best Resume Match %",
                "Top Matching Analyst Titles",
                "Direct Hiring Link (Gurugram Filtered)",
                "Data Source / API Used",
            ]
            if c in f_comp.columns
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
                    "Last 2 Days (<=48h)"
                ),
            },
        )


if __name__ == "__main__":
    main()
