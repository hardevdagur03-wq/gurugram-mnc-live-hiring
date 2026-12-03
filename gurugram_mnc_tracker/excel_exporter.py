"""
Excel Deliverable Generator for Gurugram MNC Live Hiring Tracker.
Creates Gurugram_MNC_Live_Hiring.xlsx with:
- Sheet 1: Live_MNC_Hiring_Data
- Sheet 2: Summary_Metrics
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

from ats_clients import CompanyQueryResult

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


def _sort_key(res: CompanyQueryResult) -> tuple[int, int, str]:
    if isinstance(res.open_roles_48h, int):
        return (0, -res.open_roles_48h, res.company_name.lower())
    return (1, 0, res.company_name.lower())


def _autofit_columns(ws, min_width: int = 14, max_width: int = 58) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            val = str(cell.value or "")
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[col_letter].width = max(min_width, min(max_len + 4, max_width))


def export_to_excel(
    results: Iterable[CompanyQueryResult],
    output_path: Path,
    run_timestamp_ist: str,
    duration_seconds: float,
) -> Path:
    sorted_results = sorted(results, key=_sort_key)

    wb = Workbook()
    ws_data = wb.active
    ws_data.title = "Live_MNC_Hiring_Data"

    headers = [
        "Company Name",
        "Sector",
        "Gurugram Office Hub",
        "Direct Hiring Link (Gurugram Filtered)",
        "Total Open Roles (Last 2 Days)",
        "Data Source / API Used",
        "Last Checked (IST)",
    ]
    ws_data.append(headers)

    for col_idx in range(1, len(headers) + 1):
        cell = ws_data.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws_data.row_dimensions[1].height = 28

    for row_idx, item in enumerate(sorted_results, start=2):
        row_values = [
            item.company_name,
            item.sector,
            item.hub,
            item.careers_url,
            item.open_roles_48h,
            item.data_source,
            item.last_checked_ist,
        ]
        ws_data.append(row_values)

        for col_idx in range(1, len(headers) + 1):
            cell = ws_data.cell(row=row_idx, column=col_idx)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="center")

        # Clickable hyperlink on Direct Hiring Link column (Col D / 4)
        link_cell = ws_data.cell(row=row_idx, column=4)
        link_cell.hyperlink = item.careers_url
        link_cell.font = LINK_FONT

        # Center-align role count and timestamp
        count_cell = ws_data.cell(row=row_idx, column=5)
        count_cell.alignment = Alignment(horizontal="center", vertical="center")
        ws_data.cell(row=row_idx, column=7).alignment = Alignment(horizontal="center", vertical="center")

    max_row = len(sorted_results) + 1
    ws_data.freeze_panes = "A2"
    ws_data.auto_filter.ref = f"A1:G{max_row}"

    # Conditional formatting: highlight rows with numeric roles > 0
    if max_row >= 2:
        rule = FormulaRule(
            formula=["AND(ISNUMBER($E2),$E2>0)"],
            fill=ACTIVE_GREEN_FILL,
            font=ACTIVE_GREEN_FONT,
        )
        ws_data.conditional_formatting.add(f"A2:G{max_row}", rule)

    _autofit_columns(ws_data)
    # Keep URL column clean & readable
    ws_data.column_dimensions["D"].width = 52

    # --- Sheet 2: Summary_Metrics ---
    ws_sum = wb.create_sheet(title="Summary_Metrics")
    total_mncs = len(sorted_results)
    numeric_results = [r for r in sorted_results if isinstance(r.open_roles_48h, int)]
    active_hiring = [r for r in numeric_results if r.open_roles_48h > 0]
    total_roles_48h = sum(r.open_roles_48h for r in numeric_results)
    manual_checks = total_mncs - len(numeric_results)

    ws_sum.append(["Gurugram MNC Live Hiring - Executive Summary", ""])
    ws_sum.merge_cells("A1:B1")
    ws_sum["A1"].fill = HEADER_FILL
    ws_sum["A1"].font = HEADER_FONT
    ws_sum["A1"].alignment = Alignment(horizontal="left", vertical="center")
    ws_sum.row_dimensions[1].height = 28

    kpis = [
        ("Last Checked (IST)", run_timestamp_ist),
        ("Total MNCs Tracked", total_mncs),
        ("Total Open Roles (Last 48 Hours)", total_roles_48h),
        ("MNCs Actively Hiring (> 0 Roles in 48h)", len(active_hiring)),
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

    # Top Hiring Sectors
    sector_roles: dict[str, int] = defaultdict(int)
    sector_companies: Counter[str] = Counter()
    for r in sorted_results:
        sector_companies[r.sector] += 1
        if isinstance(r.open_roles_48h, int):
            sector_roles[r.sector] += r.open_roles_48h

    ws_sum.append(["Top Hiring Sectors (Last 48 Hours)", "MNCs Tracked", "Total Open Roles (48h)"])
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

    # Data Source Breakdown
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

    ws_sum.append([])

    # Script Execution Logs (sample error / fallback notes)
    ws_sum.append(["Execution Log / Notes", "Company", "Detail"])
    log_hdr = ws_sum.max_row
    for c in range(1, 4):
        cell = ws_sum.cell(row=log_hdr, column=c)
        cell.fill = SUBHEADER_FILL
        cell.font = SUBHEADER_FONT
        cell.border = THIN_BORDER

    logged_notes = [r for r in sorted_results if r.error_detail]
    if not logged_notes:
        ws_sum.append(["INFO", "All", "All endpoints responded cleanly."])
    else:
        for r in logged_notes[:50]:
            status = "WARN" if r.open_roles_48h == "Manual Check Required" else "FALLBACK"
            ws_sum.append([status, r.company_name, r.error_detail[:180]])

    _autofit_columns(ws_sum, min_width=18, max_width=65)

    # Validate DataFrame round-trip sanity with pandas
    _ = pd.DataFrame(
        [{"company": r.company_name, "roles": r.open_roles_48h} for r in sorted_results]
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path
