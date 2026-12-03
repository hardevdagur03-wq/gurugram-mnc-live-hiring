"""
Generates the live root README.md on GitHub tailored for Junior Data Analyst & Analyst
roles in Gurugram (matched to Haradev Dagur's resume).
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from ats_clients import AnalystJobPosting, CompanyQueryResult


def _sort_key(res: CompanyQueryResult) -> tuple[int, int, str]:
    if isinstance(res.open_roles_48h, int):
        return (0, -res.open_roles_48h, res.company_name.lower())
    return (1, 0, res.company_name.lower())


def write_live_readme(
    results: Iterable[CompanyQueryResult],
    readme_path: Path,
    run_timestamp_ist: str,
) -> Path:
    sorted_results = sorted(results, key=_sort_key)
    numeric = [r for r in sorted_results if isinstance(r.open_roles_48h, int)]
    active = [r for r in numeric if r.open_roles_48h > 0]
    total_roles = sum(r.open_roles_48h for r in numeric)

    all_jobs: list[AnalystJobPosting] = []
    for r in sorted_results:
        all_jobs.extend(r.job_postings)
    all_jobs.sort(key=lambda j: (-j.match_pct, j.company_name.lower(), j.job_title.lower()))

    lines: list[str] = [
        "# Gurugram MNC Junior Data Analyst & Analyst Live Tracker (Last 48 Hours)",
        "",
        "Personalized autonomous tracker for **Junior / Early-Career Data Analyst & Analyst** roles "
        "across **128 MNCs** in Gurugram, scored against **Haradev Dagur's Resume** "
        "(`SQL`, `Python`, `Power BI`, `DAX`, `Looker Studio`, `Tableau`, `Excel`, `BigQuery`, `ETL`, `GA4`).",
        "",
        f"> **Last Updated:** `{run_timestamp_ist}` | **MNCs Tracked:** `{len(sorted_results)}` | "
        f"**MNCs Hiring Junior Analysts (48h):** `{len(active)}` | **Total Junior Analyst Roles (48h):** `{total_roles}`",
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
                "| # | Company | Job Title | Hub | Resume Match | Experience Fit | Apply |",
                "|---:|---|---|---|---:|---|---|",
            ]
        )
        for idx, j in enumerate(all_jobs[:60], start=1):
            lines.append(
                f"| {idx} | **{j.company_name}** | {j.job_title} | {j.hub} | "
                f"**{j.match_pct}%** | {j.experience_fit} | [Apply ↗]({j.apply_url}) |"
            )
    else:
        lines.append("_No junior Analyst openings detected in the last 48 hours. Check the full directory below or re-run the workflow._")

    lines.extend(
        [
            "",
            "---",
            "",
            "<details>",
            f"<summary><strong>Full Gurugram MNC Directory ({len(sorted_results)} Companies)</strong></summary>",
            "",
            "| Company | Sector | Hub | Analyst Roles (48h) | Source | Direct Link |",
            "|---|---|---|---:|---|---|",
        ]
    )

    for r in sorted_results:
        lines.append(
            f"| {r.company_name} | {r.sector} | {r.hub} | {r.open_roles_48h} | "
            f"{r.data_source} | [Careers]({r.careers_url}) |"
        )

    lines.extend(
        [
            "",
            "</details>",
            "",
            "---",
            "",
            "## Run Locally (Streamlit UI & Scraper)",
            "```bash",
            "cd gurugram_mnc_tracker",
            "python fetch_gurugram_mnc_jobs.py",
            "streamlit run streamlit_app.py",
            "```",
            "",
        ]
    )

    readme_path.write_text("\n".join(lines), encoding="utf-8")
    return readme_path
