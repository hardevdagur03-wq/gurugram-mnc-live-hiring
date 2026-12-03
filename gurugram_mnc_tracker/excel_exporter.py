"""
Excel Deliverable Generator for Gurugram Junior Data Analyst & Analyst Tracker.
Creates Gurugram_MNC_Live_Hiring.xlsx with:
- Sheet 1: Analyst_Job_Openings (individual junior analyst roles + resume match %)
- Sheet 2: Live_MNC_Hiring_Data (company-level summary across 128 Gurugram MNCs)
- Sheet 3: Summary_Metrics
"""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ats_clients import AnalystJobPosting, CompanyQueryResult

HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
SUBHEADER_FILL = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
SUBHEADER_FONT = Font(name="Calibri", size=11, bold=True, color="1F4E78")
LINK_FONT = Font(name="Calibri", size=10, color="0563C1", underline="single")
BODY_FONT = Font(name="Calibri", size=10, color="111111")
ACTIVE_GREEN_FILL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
ACTIVE_GREEN_FONT = Font(name="Calibri", size=10, bold=True, color="1E4620")
THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)


def _sort_key(res: CompanyQueryResult) -> tuple[int, int, int, str]:
    if isinstance(res.open_roles_48h, int):
        return (0, -res.open_roles_48h, -(res.best_match_pct or 0), res.company_name.lower())
    return (1, 0, 0, res.company_name.lower())


def _autofit_columns(ws, min_width: int = 14, max_width: int = 58) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            val = str(cell.value or "")
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[col_letter].width = max(min_width, min(max_len + 4, max_width))


def _style_header_row(ws, col_count: int) -> None:
    for col_idx in range(1, col_count + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[1].height = 28


def export_to_excel(
    results: Iterable[CompanyQueryResult],
    output_path: Path,
    run_timestamp_ist: str,
    duration_seconds: float,
) -> Path:
    sorted_results = sorted(results, key=_sort_key)
    all_postings: list[AnalystJobPosting] = []
    for r in sorted_results:
        all_postings.extend(r.job_postings)
    all_postings.sort(key=lambda p: (-p.match_pct, p.company_name.lower(), p.job_title.lower()))

    wb = Workbook()

    # --- Sheet 1: Analyst_Job_Openings ---
    ws_jobs = wb.active
    ws_jobs.title = "Analyst_Job_Openings"
    job_headers = [
        "Company Name",
        "Job Title",
        "Gurugram Office Hub",
        "Resume Match %",
        "Experience Fit",
        "Matched Resume Skills",
        "Direct Apply Link",
        "Data Source",
        "Last Checked (IST)",
    ]
    ws_jobs.append(job_headers)
    _style_header_row(ws_jobs, len(job_headers))

    for row_idx, job in enumerate(all_postings, start=2):
        skills_str = ", ".join(job.matched_skills) if job.matched_skills else "Title Match"
        ws_jobs.append(
            [
                job.company_name,
                job.job_title,
                job.hub,
                job.match_pct,
                job.experience_fit,
                skills_str,
                job.apply_url,
                job.data_source,
                job.last_checked_ist,
            ]
        )
        for col_idx in range(1, len(job_headers) + 1):
            cell = ws_jobs.cell(row=row_idx, column=col_idx)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="center")

        link_cell = ws_jobs.cell(row=row_idx, column=7)
        link_cell.hyperlink = job.apply_url
        link_cell.font = LINK_FONT

        ws_jobs.cell(row=row_idx, column=4).alignment = Alignment(horizontal="center", vertical="center")
        ws_jobs.cell(row=row_idx, column=9).alignment = Alignment(horizontal="center", vertical="center")

    max_job_row = max(2, len(all_postings) + 1)
    ws_jobs.freeze_panes = "A2"
    ws_jobs.auto_filter.ref = f"A1:I{max_job_row}"
    if all_postings:
        ws_jobs.conditional_formatting.add(
            f"A2:I{max_job_row}",
            FormulaRule(
                formula=["AND(ISNUMBER($D2),$D2>=60)"],
                fill=ACTIVE_GREEN_FILL,
                font=ACTIVE_GREEN_FONT,
            ),
        )
    _autofit_columns(ws_jobs)
    ws_jobs.column_dimensions["G"].width = 48

    # --- Sheet 2: Live_MNC_Hiring_Data ---
    ws_data = wb.create_sheet(title="Live_MNC_Hiring_Data")
    headers = [
        "Company Name",
        "Sector",
        "Gurugram Office Hub",
        "Direct Hiring Link (Gurugram Filtered)",
        "Total Open Roles (Last 2 Days)",
        "Best Resume Match %",
        "Top Matching Analyst Titles",
        "Data Source / API Used",
        "Last Checked (IST)",
    ]
    ws_data.append(headers)
    _style_header_row(ws_data, len(headers))

    for row_idx, item in enumerate(sorted_results, start=2):
        titles_str = " | ".join(item.sample_titles[:3]) if item.sample_titles else "-"
        best_match = item.best_match_pct if item.best_match_pct is not None else "-"
        ws_data.append(
            [
                item.company_name,
                item.sector,
                item.hub,
                item.careers_url,
                item.open_roles_48h,
                best_match,
                titles_str,
                item.data_source,
                item.last_checked_ist,
            ]
        )

        for col_idx in range(1, len(headers) + 1):
            cell = ws_data.cell(row=row_idx, column=col_idx)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="center")

        link_cell = ws_data.cell(row=row_idx, column=4)
        link_cell.hyperlink = item.careers_url
        link_cell.font = LINK_FONT

        ws_data.cell(row=row_idx, column=5).alignment = Alignment(horizontal="center", vertical="center")
        ws_data.cell(row=row_idx, column=6).alignment = Alignment(horizontal="center", vertical="center")
        ws_data.cell(row=row_idx, column=9).alignment = Alignment(horizontal="center", vertical="center")

    max_row = len(sorted_results) + 1
    ws_data.freeze_panes = "A2"
    ws_data.auto_filter.ref = f"A1:I{max_row}"
    if max_row >= 2:
        ws_data.conditional_formatting.add(
            f"A2:I{max_row}",
            FormulaRule(
                formula=["AND(ISNUMBER($E2),$E2>0)"],
                fill=ACTIVE_GREEN_FILL,
                font=ACTIVE_GREEN_FONT,
            ),
        )
    _autofit_columns(ws_data)
    ws_data.column_dimensions["D"].width = 48

    # --- Sheet 3: Summary_Metrics ---
    ws_sum = wb.create_sheet(title="Summary_Metrics")
    total_mncs = len(sorted_results)
    numeric_results = [r for r in sorted_results if isinstance(r.open_roles_48h, int)]
    active_hiring = [r for r in numeric_results if r.open_roles_48h > 0]
    total_roles_48h = sum(r.open_roles_48h for r in numeric_results)
    manual_checks = total_mncs - len(numeric_results)

    ws_sum.append(["Gurugram Junior Data Analyst & Analyst Hiring - Executive Summary", ""])
    ws_sum.merge_cells("A1:B1")
    ws_sum["A1"].fill = HEADER_FILL
    ws_sum["A1"].font = HEADER_FONT
    ws_sum["A1"].alignment = Alignment(horizontal="left", vertical="center")
    ws_sum.row_dimensions[1].height = 28

    kpis = [
        ("Candidate Profile", "Haradev Dagur (Data Analyst / Growth Analyst - Junior Roles Only)"),
        ("Last Checked (IST)", run_timestamp_ist),
        ("Total MNCs Tracked", total_mncs),
        ("Total Junior Analyst Roles (Last 48 Hours)", total_roles_48h),
        ("MNCs Actively Hiring Junior Analysts (> 0)", len(active_hiring)),
        ("MNCs Checked via Live API / Feed", len(numeric_results)),
        ("MNCs Marked Manual Check Required", manual_checks),
        ("Script Execution Duration (Seconds)", round(duration_seconds, 2)),
    ]
    for label, val in kpis:
        ws_sum.append([label, val])
        r = ws_sum.max_row
        ws_sum.cell(row=r, column=1).font = Font(name="Calibri", size=10, bold=True)
        ws_sum.cell(row=r, column=2).font = BODY_FONT
        ws_sum.cell(row=r, column=1).border = THIN_BORDER
        ws_sum.cell(row=r, column=2).border = THIN_BORDER

    ws_sum.append([])

    sector_roles: dict[str, int] = defaultdict(int)
    sector_companies: Counter[str] = Counter()
    for r in sorted_results:
        sector_companies[r.sector] += 1
        if isinstance(r.open_roles_48h, int):
            sector_roles[r.sector] += r.open_roles_48h

    ws_sum.append(["Top Hiring Sectors (Junior Analyst Roles - 48h)", "MNCs Tracked", "Open Analyst Roles"])
    hdr_row = ws_sum.max_row
    for c in range(1, 4):
        cell = ws_sum.cell(row=hdr_row, column=c)
        cell.fill = SUBHEADER_FILL
        cell.font = SUBHEADER_FONT
        cell.border = THIN_BORDER

    for sector, comp_cnt in sorted(
        sector_companies.items(), key=lambda x: (-sector_roles[x[0]], -x[1], x[0])
    ):
        ws_sum.append([sector, comp_cnt, sector_roles[sector]])
        rr = ws_sum.max_row
        for c in range(1, 4):
            ws_sum.cell(row=rr, column=c).font = BODY_FONT
            ws_sum.cell(row=rr, column=c).border = THIN_BORDER

    ws_sum.append([])

    source_counts = Counter(r.data_source for r in sorted_results)
    ws_sum.append(["Data Source / API Breakdown", "Company Count"])
    src_hdr = ws_sum.max_row
    for c in range(1, 3):
        cell = ws_sum.cell(row=src_hdr, column=c)
        cell.fill = SUBHEADER_FILL
        cell.font = SUBHEADER_FONT
        cell.border = THIN_BORDER

    for src, cnt in source_counts.most_common():
        ws_sum.append([src, cnt])
        rr = ws_sum.max_row
        for c in range(1, 3):
            ws_sum.cell(row=rr, column=c).font = BODY_FONT
            ws_sum.cell(row=rr, column=c).border = THIN_BORDER

    _autofit_columns(ws_sum, min_width=18, max_width=65)

    _ = pd.DataFrame(
        [{"company": r.company_name, "roles": r.open_roles_48h} for r in sorted_results]
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path
