"""
Async ATS & Job Board Clients for Gurugram MNC Live Hiring Tracker.
Supports Workday CXS, Greenhouse, SmartRecruiters, Lever, Eightfold AI,
optional SerpApi / Adzuna, LinkedIn Public Guest API (48h filter), and Playwright fallback.
"""

from __future__ import annotations

import asyncio
import html
import os
import random
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus

import aiohttp

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

GURUGRAM_RE = re.compile(r"\b(gurugram|gurgaon)\b", re.IGNORECASE)
WORKDAY_48H_VALUES = {
    "posted today",
    "posted yesterday",
    "posted 1 day ago",
    "posted 2 days ago",
    "today",
    "yesterday",
}


@dataclass
class CompanyQueryResult:
    company_name: str
    sector: str
    hub: str
    careers_url: str
    open_roles_48h: int | str  # int or "Manual Check Required"
    data_source: str
    last_checked_ist: str
    sample_titles: list[str]
    error_detail: str = ""


def is_gurugram_text(text: str | None) -> bool:
    if not text:
        return False
    return bool(GURUGRAM_RE.search(text))


def parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def is_within_48h(dt: datetime | None, now_utc: datetime) -> bool:
    if dt is None:
        return False
    return dt >= (now_utc - timedelta(hours=48))


async def fetch_workday_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
) -> tuple[int | None, str, list[str], str]:
    cfg = company.get("ats_config", {})
    tenant = cfg.get("tenant")
    wd = cfg.get("wd")
    site = cfg.get("site")
    if not (tenant and wd and site):
        return None, "", [], "Missing Workday config"

    url = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": f"https://{tenant}.{wd}.myworkdayjobs.com",
    }

    seen_paths: set[str] = set()
    matched_titles: list[str] = []

    for term in ("Gurugram", "Gurgaon"):
        offset = 0
        limit = 20
        for _ in range(3):  # up to 60 recent matches per query term
            payload = {
                "appliedFacets": {},
                "limit": limit,
                "offset": offset,
                "searchText": term,
            }
            try:
                async with session.post(url, json=payload, headers=headers, timeout=15) as resp:
                    if resp.status != 200:
                        return None, "", [], f"Workday HTTP {resp.status}"
                    data = await resp.json(content_type=None)
            except Exception as exc:
                return None, "", [], f"Workday error: {exc}"

            postings = data.get("jobPostings") or []
            if not postings:
                break

            for job in postings:
                ext_path = job.get("externalPath") or job.get("title", "")
                if ext_path in seen_paths:
                    continue
                posted_on = (job.get("postedOn") or "").strip().lower()
                loc_text = job.get("locationsText") or ""
                if posted_on not in WORKDAY_48H_VALUES:
                    continue
                # Accept if Gurugram/Gurgaon is in locationsText or multi-location ("2 Locations")
                if is_gurugram_text(loc_text) or "location" in loc_text.lower() or not loc_text:
                    seen_paths.add(ext_path)
                    if job.get("title"):
                        matched_titles.append(job["title"])

            total = data.get("total", 0)
            offset += limit
            if offset >= total:
                break

    return len(seen_paths), "Workday CXS JSON API", matched_titles[:5], ""


async def fetch_greenhouse_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
) -> tuple[int | None, str, list[str], str]:
    board = company.get("ats_config", {}).get("board")
    if not board:
        return None, "", [], "Missing Greenhouse board"

    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=false"
    try:
        async with session.get(url, headers={"User-Agent": USER_AGENT}, timeout=15) as resp:
            if resp.status != 200:
                return None, "", [], f"Greenhouse HTTP {resp.status}"
            data = await resp.json(content_type=None)
    except Exception as exc:
        return None, "", [], f"Greenhouse error: {exc}"

    jobs = data.get("jobs") or []
    matched_titles: list[str] = []
    count = 0
    for job in jobs:
        loc_name = (job.get("location") or {}).get("name", "")
        if not is_gurugram_text(loc_name):
            continue
        dt = parse_iso_datetime(job.get("updated_at") or job.get("first_published"))
        if is_within_48h(dt, now_utc):
            count += 1
            if job.get("title"):
                matched_titles.append(job["title"])

    return count, "Greenhouse Public API", matched_titles[:5], ""


async def fetch_smartrecruiters_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
) -> tuple[int | None, str, list[str], str]:
    company_id = company.get("ats_config", {}).get("company_id")
    if not company_id:
        return None, "", [], "Missing SmartRecruiters company_id"

    seen_ids: set[str] = set()
    matched_titles: list[str] = []

    for term in ("Gurugram", "Gurgaon"):
        url = f"https://api.smartrecruiters.com/v1/companies/{company_id}/postings"
        params = {"q": term, "limit": 100}
        try:
            async with session.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=15) as resp:
                if resp.status != 200:
                    return None, "", [], f"SmartRecruiters HTTP {resp.status}"
                data = await resp.json(content_type=None)
        except Exception as exc:
            return None, "", [], f"SmartRecruiters error: {exc}"

        for job in data.get("content") or []:
            jid = str(job.get("id") or "")
            if not jid or jid in seen_ids:
                continue
            loc = job.get("location") or {}
            loc_str = " ".join(
                str(loc.get(k) or "") for k in ("city", "region", "country", "fullLocation")
            )
            if not is_gurugram_text(loc_str):
                continue
            dt = parse_iso_datetime(job.get("releasedDate"))
            if is_within_48h(dt, now_utc):
                seen_ids.add(jid)
                if job.get("name"):
                    matched_titles.append(job["name"])

    return len(seen_ids), "SmartRecruiters Public API", matched_titles[:5], ""


async def fetch_lever_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
) -> tuple[int | None, str, list[str], str]:
    slug = company.get("ats_config", {}).get("slug")
    if not slug:
        return None, "", [], "Missing Lever slug"

    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    try:
        async with session.get(url, headers={"User-Agent": USER_AGENT}, timeout=15) as resp:
            if resp.status != 200:
                return None, "", [], f"Lever HTTP {resp.status}"
            jobs = await resp.json(content_type=None)
    except Exception as exc:
        return None, "", [], f"Lever error: {exc}"

    if not isinstance(jobs, list):
        return None, "", [], "Unexpected Lever response"

    count = 0
    matched_titles: list[str] = []
    for job in jobs:
        loc = (job.get("categories") or {}).get("location", "")
        if not is_gurugram_text(loc):
            continue
        created_ms = job.get("createdAt")
        if created_ms:
            dt = datetime.fromtimestamp(created_ms / 1000.0, tz=timezone.utc)
            if is_within_48h(dt, now_utc):
                count += 1
                if job.get("text"):
                    matched_titles.append(job["text"])

    return count, "Lever Public API", matched_titles[:5], ""


async def fetch_eightfold_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
) -> tuple[int | None, str, list[str], str]:
    domain = company.get("ats_config", {}).get("domain")
    if not domain:
        return None, "", [], "Missing Eightfold domain"

    seen_ids: set[str] = set()
    matched_titles: list[str] = []

    for term in ("Gurugram", "Gurgaon"):
        url = (
            f"https://{domain}/api/apply/v2/jobs"
            f"?domain={domain}&location={quote_plus(term)}&num=50&start=0&sort_by=newest"
        )
        try:
            async with session.get(url, headers={"User-Agent": USER_AGENT}, timeout=15) as resp:
                if resp.status != 200:
                    return None, "", [], f"Eightfold HTTP {resp.status}"
                data = await resp.json(content_type=None)
        except Exception as exc:
            return None, "", [], f"Eightfold error: {exc}"

        positions = data.get("positions") or []
        for pos in positions:
            pid = str(pos.get("id") or pos.get("display_job_id") or "")
            if not pid or pid in seen_ids:
                continue
            loc_str = " ".join(pos.get("locations") or []) + " " + str(pos.get("location") or "")
            if not is_gurugram_text(loc_str):
                continue
            ts = pos.get("t_create") or pos.get("posted_ts")
            if ts:
                dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
                if is_within_48h(dt, now_utc):
                    seen_ids.add(pid)
                    if pos.get("name"):
                        matched_titles.append(pos["name"])

    return len(seen_ids), "Eightfold AI API", matched_titles[:5], ""


async def fetch_serpapi_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
) -> tuple[int | None, str, list[str], str]:
    api_key = os.getenv("SERPAPI_KEY", "").strip()
    if not api_key:
        return None, "", [], "No SERPAPI_KEY"

    query = f"{company['company_name']} jobs Gurugram"
    params = {
        "engine": "google_jobs",
        "q": query,
        "location": "Gurugram, Haryana, India",
        "chips": "date_posted:3days",
        "api_key": api_key,
    }
    try:
        async with session.get("https://serpapi.com/search.json", params=params, timeout=15) as resp:
            if resp.status != 200:
                return None, "", [], f"SerpApi HTTP {resp.status}"
            data = await resp.json(content_type=None)
    except Exception as exc:
        return None, "", [], f"SerpApi error: {exc}"

    results = data.get("jobs_results") or []
    titles: list[str] = []
    comp_lower = company["company_name"].lower().split("(")[0].strip()
    for r in results:
        comp_name = (r.get("company_name") or "").lower()
        loc = r.get("location") or ""
        posted = ((r.get("detected_extensions") or {}).get("posted_at") or "").lower()
        if comp_lower[:6] in comp_name and (is_gurugram_text(loc) or "india" in loc.lower()):
            if any(k in posted for k in ("hour", "1 day", "2 day", "today", "yesterday")):
                titles.append(r.get("title", ""))

    return len(titles), "SerpApi Google Jobs (48h)", titles[:5], ""


async def fetch_linkedin_guest_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    li_semaphore: asyncio.Semaphore,
) -> tuple[int | None, str, list[str], str]:
    """
    Queries LinkedIn's public guest jobs endpoint with f_TPR=r172800 (exact 48-hour filter)
    and Gurugram location. Rate-limited via li_semaphore.
    """
    clean_name = re.sub(r"\s*\([^)]*\)", "", company["company_name"]).strip()
    url = (
        "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
        f"?keywords={quote_plus(clean_name)}&location=Gurugram%2C%20Haryana%2C%20India"
        "&f_TPR=r172800&start=0"
    )
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
    }

    async with li_semaphore:
        await asyncio.sleep(random.uniform(0.6, 1.3))
        try:
            async with session.get(url, headers=headers, timeout=15) as resp:
                if resp.status != 200:
                    return None, "", [], f"LinkedIn Guest HTTP {resp.status}"
                body = await resp.text()
        except Exception as exc:
            return None, "", [], f"LinkedIn Guest error: {exc}"

    cards = re.findall(r"<li[^>]*>(.*?)</li>", body, flags=re.DOTALL)
    if not cards:
        if "base-search-card" not in body and len(body.strip()) < 200:
            return 0, "LinkedIn Guest API (48h)", [], ""

    comp_tokens = [t.lower() for t in re.split(r"[\s&,/]+", clean_name) if len(t) > 2]
    primary_token = comp_tokens[0] if comp_tokens else clean_name.lower()

    matched_titles: list[str] = []
    for card in cards:
        title_m = re.search(
            r'class="base-search-card__title[^"]*"[^>]*>(.*?)</h3>', card, flags=re.DOTALL
        )
        sub_m = re.search(
            r'class="base-search-card__subtitle[^"]*"[^>]*>(.*?)</h4>', card, flags=re.DOTALL
        )
        loc_m = re.search(
            r'class="job-search-card__location[^"]*"[^>]*>(.*?)</span>', card, flags=re.DOTALL
        )
        title = html.unescape(re.sub(r"<[^>]+>", "", title_m.group(1))).strip() if title_m else ""
        subtitle = html.unescape(re.sub(r"<[^>]+>", "", sub_m.group(1))).strip().lower() if sub_m else ""
        location = html.unescape(re.sub(r"<[^>]+>", "", loc_m.group(1))).strip() if loc_m else ""

        if primary_token in subtitle and is_gurugram_text(location):
            matched_titles.append(title)

    return len(matched_titles), "LinkedIn Guest API (48h)", matched_titles[:5], ""


async def query_company(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
    ist_str: str,
    api_semaphore: asyncio.Semaphore,
    li_semaphore: asyncio.Semaphore,
    enable_linkedin_fallback: bool = True,
) -> CompanyQueryResult:
    ats_type = (company.get("ats_type") or "custom").lower()
    errors: list[str] = []

    async with api_semaphore:
        count: int | None = None
        source = ""
        titles: list[str] = []
        err = ""

        if ats_type == "workday":
            count, source, titles, err = await fetch_workday_48h(session, company, now_utc)
        elif ats_type == "greenhouse":
            count, source, titles, err = await fetch_greenhouse_48h(session, company, now_utc)
        elif ats_type == "smartrecruiters":
            count, source, titles, err = await fetch_smartrecruiters_48h(session, company, now_utc)
        elif ats_type == "lever":
            count, source, titles, err = await fetch_lever_48h(session, company, now_utc)
        elif ats_type == "eightfold":
            count, source, titles, err = await fetch_eightfold_48h(session, company, now_utc)

        if err:
            errors.append(err)

        # Fallback 1: SerpApi if configured in .env
        if count is None and os.getenv("SERPAPI_KEY"):
            count, source, titles, err = await fetch_serpapi_48h(session, company)
            if err:
                errors.append(err)

    # Fallback 2: LinkedIn Guest 48h API (uses its own rate-limited semaphore)
    if count is None and enable_linkedin_fallback:
        count, source, titles, err = await fetch_linkedin_guest_48h(session, company, li_semaphore)
        if err:
            errors.append(err)

    if count is None:
        return CompanyQueryResult(
            company_name=company["company_name"],
            sector=company["sector"],
            hub=company["hub"],
            careers_url=company["careers_url"],
            open_roles_48h="Manual Check Required",
            data_source="Manual Check Required",
            last_checked_ist=ist_str,
            sample_titles=[],
            error_detail=" | ".join(errors) if errors else "No public 48h API endpoint",
        )

    return CompanyQueryResult(
        company_name=company["company_name"],
        sector=company["sector"],
        hub=company["hub"],
        careers_url=company["careers_url"],
        open_roles_48h=count,
        data_source=source,
        last_checked_ist=ist_str,
        sample_titles=titles,
        error_detail=" | ".join(errors) if errors else "",
    )
