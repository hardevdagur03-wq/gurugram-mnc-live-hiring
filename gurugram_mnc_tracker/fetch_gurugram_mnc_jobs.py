"""
Main Orchestrator: Gurugram MNC Live Hiring Tracker
Queries 125+ Gurugram MNCs for roles posted in the last 48 hours,
exports Gurugram_MNC_Live_Hiring.xlsx, updates root README.md, and prints Top 20 summary.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import aiohttp
from dotenv import load_dotenv

from ats_clients import CompanyQueryResult, query_company
from excel_exporter import export_to_excel
from markdown_reporter import write_live_readme

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
COMPANIES_FILE = BASE_DIR / "companies.json"
EXCEL_OUTPUT = BASE_DIR / "Gurugram_MNC_Live_Hiring.xlsx"
README_OUTPUT = ROOT_DIR / "README.md"


async def run_pipeline(enable_linkedin_fallback: bool = True) -> list[CompanyQueryResult]:
    with COMPANIES_FILE.open("r", encoding="utf-8") as f:
        companies = json.load(f)

    ist_tz = ZoneInfo("Asia/Kolkata")
    now_ist = datetime.now(ist_tz)
    now_utc = now_ist.astimezone(ZoneInfo("UTC"))
    ist_str = now_ist.strftime("%Y-%m-%d %H:%M IST")

    api_semaphore = asyncio.Semaphore(12)
    li_semaphore = asyncio.Semaphore(2)
    connector = aiohttp.TCPConnector(limit=20, ssl=False)

    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [
            query_company(
                session=session,
                company=comp,
                now_utc=now_utc,
                ist_str=ist_str,
                api_semaphore=api_semaphore,
                li_semaphore=li_semaphore,
                enable_linkedin_fallback=enable_linkedin_fallback,
            )
            for comp in companies
        ]
        results = await asyncio.gather(*tasks)

    return list(results)


def print_top_20(results: list[CompanyQueryResult], ist_str: str, duration: float) -> None:
    numeric = [r for r in results if isinstance(r.open_roles_48h, int)]
    numeric_sorted = sorted(numeric, key=lambda r: (-r.open_roles_48h, r.company_name.lower()))
    total_roles = sum(r.open_roles_48h for r in numeric)
    active_count = sum(1 for r in numeric if r.open_roles_48h > 0)
    manual_count = len(results) - len(numeric)

    print("\n" + "=" * 105)
    print(f" GURUGRAM MNC LIVE HIRING TRACKER (LAST 48 HOURS) | {ist_str} | {duration:.1f}s")
    print("=" * 105)
    print(
        f" Tracked: {len(results)} | Active (>0 roles): {active_count} | "
        f"Total 48h Roles: {total_roles} | Manual Check Required: {manual_count}"
    )
    print("-" * 105)
    print(f" {'#':<3} {'Company Name':<32} {'Hub':<26} {'Roles(48h)':>10}  {'Data Source'}")
    print("-" * 105)

    for idx, r in enumerate(numeric_sorted[:20], start=1):
        print(
            f" {idx:<3} {r.company_name[:31]:<32} {r.hub[:25]:<26} "
            f"{r.open_roles_48h:>10}  {r.data_source}"
        )
    print("=" * 105 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch live 48h Gurugram MNC hiring data.")
    parser.add_argument(
        "--no-linkedin-fallback",
        action="store_true",
        help="Disable LinkedIn Guest API fallback for custom/blocked portals.",
    )
    args = parser.parse_args()

    load_dotenv(BASE_DIR / ".env")
    start_time = time.perf_counter()
    ist_str = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M IST")

    results = asyncio.run(
        run_pipeline(enable_linkedin_fallback=not args.no_linkedin_fallback)
    )
    duration = time.perf_counter() - start_time

    export_to_excel(
        results=results,
        output_path=EXCEL_OUTPUT,
        run_timestamp_ist=ist_str,
        duration_seconds=duration,
    )
    write_live_readme(
        results=results,
        readme_path=README_OUTPUT,
        run_timestamp_ist=ist_str,
    )
    print_top_20(results, ist_str, duration)
    print(f"Saved Excel deliverable to: {EXCEL_OUTPUT}")
    print(f"Updated GitHub README at:   {README_OUTPUT}")


if __name__ == "__main__":
    main()
