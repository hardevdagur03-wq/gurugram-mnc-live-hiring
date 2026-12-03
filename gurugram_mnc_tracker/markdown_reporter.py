"""
Generates the live root README.md on GitHub so the user can regularly open the repo,
check which Gurugram MNCs are actively hiring in the last 48 hours, and click to apply.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from ats_clients import CompanyQueryResult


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

    lines: list[str] = [
        "# Gurugram MNC Live Hiring Tracker (Last 48 Hours)",
        "",
        "Automated pipeline tracking **125+ Multinational Corporations (MNCs)** across Gurugram's major business hubs "
        "(DLF Cyber City, Udyog Vihar, Golf Course Road, Golf Course Extension Road, Sohna Road, Sector 44, Candor TechSpace, and Aerocity / NH-48 Corridor).",
        "",
        f"> **Last Updated:** `{run_timestamp_ist}` | **MNCs Tracked:** `{len(sorted_results)}` | "
        f"**Actively Hiring (48h):** `{len(active)}` | **Total Open Roles (48h):** `{total_roles}`",
        "",
        "📥 **[Download Full Formatted Excel Workbook (`Gurugram_MNC_Live_Hiring.xlsx`)](./gurugram_mnc_tracker/Gurugram_MNC_Live_Hiring.xlsx)**",
        "",
        "---",
        "",
        "## Actively Hiring MNCs (Posted in Last 48 Hours)",
        "",
    ]

    if active:
        lines.extend(
            [
                "| # | Company | Sector | Gurugram Hub | Open Roles (48h) | Source | Apply |",
                "|---:|---|---|---|---:|---|---|",
            ]
        )
        for idx, r in enumerate(active, start=1):
            lines.append(
                f"| {idx} | **{r.company_name}** | {r.sector} | {r.hub} | **{r.open_roles_48h}** | "
                f"{r.data_source} | [Apply / View Jobs]({r.careers_url}) |"
            )
    else:
        lines.append("_No active 48-hour openings detected in this run. Check the full directory below or re-run the workflow._")

    lines.extend(
        [
            "",
            "---",
            "",
            "<details>",
            f"<summary><strong>Full Gurugram MNC Directory ({len(sorted_results)} Companies)</strong></summary>",
            "",
            "| Company | Sector | Hub | Roles (48h) | Source | Direct Link |",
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
            "## How It Works",
            "- **GitHub Actions Schedule:** Runs automatically twice daily (08:00 AM IST & 08:00 PM IST) and can be triggered manually via **Actions -> Update Gurugram MNC Hiring -> Run workflow**.",
            "- **Local Run:**",
            "  ```bash",
            "  cd gurugram_mnc_tracker",
            "  python fetch_gurugram_mnc_jobs.py",
            "  ```",
            "",
        ]
    )

    readme_path.write_text("\n".join(lines), encoding="utf-8")
    return readme_path
