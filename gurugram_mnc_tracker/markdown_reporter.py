"""
Generates the live root README.md on GitHub tailored for Junior Data Analyst & Analyst
roles in Gurugram (Last 5 Days, split into Last 2 Days & 3-5 Days).
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from ats_clients import AnalystJobPosting, CompanyQueryResult


def _sort_key(res: CompanyQueryResult) -> tuple[int, int, str]:
    if isinstance(res.open_roles_48h, int):
        r35 = res.open_roles_3_5d if isinstance(res.open_roles_3_5d, int) else 0
        return (0, -(res.open_roles_48h + r35), res.company_name.lower())
    return (1, 0, res.company_name.lower())


def write_live_readme(
    results: Iterable[CompanyQueryResult],
    readme_path: Path,
    run_timestamp_ist: str,
) -> Path:
    sorted_results = sorted(results, key=_sort_key)
    numeric = [r for r in sorted_results if isinstance(r.open_roles_48h, int)]
    roles_48h = sum(r.open_roles_48h for r in numeric)
    roles_3_5d = sum(r.open_roles_3_5d for r in numeric if isinstance(r.open_roles_3_5d, int))
    active = [
        r
        for r in numeric
        if r.open_roles_48h > 0 or (isinstance(r.open_roles_3_5d, int) and r.open_roles_3_5d > 0)
    ]

    all_jobs: list[AnalystJobPosting] = []
    for r in sorted_results:
        all_jobs.extend(r.job_postings)
    all_jobs.sort(key=lambda j: (j.days_ago, -j.match_pct, j.company_name.lower()))

    lines: list[str] = [
        "# Gurugram MNC Junior Data Analyst & Analyst Live Tracker (Last 5 Days)",
        "",
        "[![Open Live Streamlit Dashboard](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://hardevdagur03-wq-gurugram-mnc-live-hiring-streamlit-app-xtaqed.streamlit.app/)",
        "",
        "🚀 **Live Interactive Dashboard:** https://hardevdagur03-wq-gurugram-mnc-live-hiring-streamlit-app-xtaqed.streamlit.app/",
        "",
        "Personalized autonomous tracker for **Junior / Early-Career Data Analyst & Analyst** roles "
        "across **128 MNCs** in Gurugram, scored against **Haradev Dagur's Resume**.",
        "",
        f"> **Last Updated:** `{run_timestamp_ist}` | **MNCs Tracked:** `{len(sorted_results)}` | "
        f"**Last 2 Days (<=48h):** `{roles_48h}` | **3 to 5 Days:** `{roles_3_5d}` | **Active MNCs:** `{len(active)}`",
        "",
        "📥 **[Download Full Formatted Excel Workbook (`Gurugram_MNC_Live_Hiring.xlsx`)](./gurugram_mnc_tracker/Gurugram_MNC_Live_Hiring.xlsx)**",
        "",
        "---",
        "",
        "## 🎯 Top Matching Junior Analyst Openings (Apply Directly)",
        "",
    ]

    if all_jobs:
        lines.extend(
            [
                "| # | Company | Job Title | Hub | Posted | Resume Match | Apply |",
                "|---:|---|---|---|---|---:|---|",
            ]
        )
        for idx, j in enumerate(all_jobs[:60], start=1):
            age_str = "Today" if j.days_ago == 0 else ("1d ago" if j.days_ago == 1 else f"{j.days_ago}d ago")
            lines.append(
                f"| {idx} | **{j.company_name}** | {j.job_title} | {j.hub} | "
                f"{age_str} | **{j.match_pct}%** | [Apply ↗]({j.apply_url}) |"
            )
    else:
        lines.append("_No junior Analyst openings detected in the last 5 days._")

    lines.extend(
        [
            "",
            "---",
            "",
            "<details>",
            f"<summary><strong>Full Gurugram MNC Directory ({len(sorted_results)} Companies)</strong></summary>",
            "",
            "| Company | Sector | Hub | Last 2d | 3-5d | Source | Direct Link |",
            "|---|---|---|---:|---:|---|---|",
        ]
    )

    for r in sorted_results:
        lines.append(
            f"| {r.company_name} | {r.sector} | {r.hub} | {r.open_roles_48h} | {r.open_roles_3_5d} | "
            f"{r.data_source} | [Careers]({r.careers_url}) |"
        )

    lines.extend(
        [
            "",
            "</details>",
            "",
            "---",
            "",
            "## Features & Architecture",
            "- **128 Gurugram MNCs Covered:** DLF Cyber City, Udyog Vihar, Golf Course Road, Golf Course Extension Road, Sohna Road, Sector 44, Candor TechSpace, and Aerocity / NH-48 Corridor.",
            "- **Junior Analyst Only:** Filters strictly for Data, Business, Growth, BI, Product, Operations, and Reporting Analyst roles (`Senior` / `Lead` / `Manager` / `3+ yrs` excluded).",
            "- **Personalized Resume Matching:** Scores every job against `resume_profile.json` (`SQL`, `Python`, `Pandas`, `Power BI`, `DAX`, `Looker Studio`, `Tableau`, `Excel`, `BigQuery`, `ETL`, `GA4`).",
            "- **5-Day Rolling Window:** Tracks postings from `Today (<=24h)`, `Last 2 Days (<=48h)`, and `3 to 5 Days`.",
            "- **Automated GitHub Actions:** Updates `Gurugram_MNC_Live_Hiring.xlsx` and `README.md` twice daily (08:00 AM & 08:00 PM IST).",
            "",
            "## Run Locally",
            "```bash",
            "pip install -r requirements.txt",
            "python gurugram_mnc_tracker/fetch_gurugram_mnc_jobs.py",
            "streamlit run streamlit_app.py",
            "```",
            "",
        ]
    )

    readme_path.write_text("\n".join(lines), encoding="utf-8")
    return readme_path
