"""
Async ATS & Job Board Clients for Gurugram MNC Data Analyst & Analyst Tracker.
Filters strictly for Gurugram/Gurgaon, <= 48 hours, and Data Analyst / Analyst titles,
and scores each job against Haradev Dagur's resume profile.
"""

from __future__ import annotations

import asyncio
import html
import os
import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus

import aiohttp

from role_matcher import is_analyst_role, score_resume_match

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
class AnalystJobPosting:
    company_name: str
    sector: str
    hub: str
    job_title: str
    apply_url: str
    match_pct: int
    experience_fit: str
    matched_skills: list[str]
    data_source: str
    last_checked_ist: str


@dataclass
class CompanyQueryResult:
    company_name: str
    sector: str
    hub: str
    careers_url: str
    open_roles_48h: int | str  # int or "Manual Check Required"
    data_source: str
    last_checked_ist: str
    best_match_pct: int | None = None
    sample_titles: list[str] = field(default_factory=list)
    job_postings: list[AnalystJobPosting] = field(default_factory=list)
    error_detail: str = ""


def is_gurugram_text(text: str | None) -> bool:
    if not text:
        return False
    return bool(GURUGRAM_RE.search(text))


def strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    return html.unescape(re.sub(r"<[^>]+>", " ", raw))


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


def _make_posting(
    company: dict[str, Any],
    title: str,
    apply_url: str,
    source: str,
    ist_str: str,
    description: str = "",
) -> AnalystJobPosting:
    match_pct, matched_skills, exp_fit = score_resume_match(title, description)
    return AnalystJobPosting(
        company_name=company["company_name"],
        sector=company["sector"],
        hub=company["hub"],
        job_title=title.strip(),
        apply_url=apply_url,
        match_pct=match_pct,
        experience_fit=exp_fit,
        matched_skills=matched_skills,
        data_source=source,
        last_checked_ist=ist_str,
    )


async def fetch_workday_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
    ist_str: str,
) -> tuple[list[AnalystJobPosting] | None, str, str]:
    cfg = company.get("ats_config", {})
    tenant = cfg.get("tenant")
    wd = cfg.get("wd")
    site = cfg.get("site")
    if not (tenant and wd and site):
        return None, "", "Missing Workday config"

    url = f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": f"https://{tenant}.{wd}.myworkdayjobs.com",
    }

    seen_paths: set[str] = set()
    postings_out: list[AnalystJobPosting] = []

    for term in ("Gurugram", "Gurgaon"):
        offset = 0
        limit = 20
        for _ in range(4):
            payload = {
                "appliedFacets": {},
                "limit": limit,
                "offset": offset,
                "searchText": term,
            }
            try:
                async with session.post(url, json=payload, headers=headers, timeout=15) as resp:
                    if resp.status != 200:
                        return None, "", f"Workday HTTP {resp.status}"
                    data = await resp.json(content_type=None)
            except Exception as exc:
                return None, "", f"Workday error: {exc}"

            jobs = data.get("jobPostings") or []
            if not jobs:
                break

            for job in jobs:
                ext_path = job.get("externalPath") or job.get("title", "")
                if ext_path in seen_paths:
                    continue
                posted_on = (job.get("postedOn") or "").strip().lower()
                loc_text = job.get("locationsText") or ""
                title = job.get("title") or ""
                if posted_on not in WORKDAY_48H_VALUES:
                    continue
                if not is_analyst_role(title):
                    continue
                if is_gurugram_text(loc_text) or "location" in loc_text.lower() or not loc_text:
                    seen_paths.add(ext_path)
                    apply_url = (
                        f"https://{tenant}.{wd}.myworkdayjobs.com/en-US/{site}{ext_path}"
                        if isinstance(ext_path, str) and ext_path.startswith("/")
                        else company["careers_url"]
                    )
                    postings_out.append(
                        _make_posting(
                            company, title, apply_url, "Workday CXS JSON API", ist_str
                        )
                    )

            total = data.get("total", 0)
            offset += limit
            if offset >= total:
                break

    return postings_out, "Workday CXS JSON API", ""


async def fetch_greenhouse_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
    ist_str: str,
) -> tuple[list[AnalystJobPosting] | None, str, str]:
    board = company.get("ats_config", {}).get("board")
    if not board:
        return None, "", "Missing Greenhouse board"

    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    try:
        async with session.get(url, headers={"User-Agent": USER_AGENT}, timeout=15) as resp:
            if resp.status != 200:
                return None, "", f"Greenhouse HTTP {resp.status}"
            data = await resp.json(content_type=None)
    except Exception as exc:
        return None, "", f"Greenhouse error: {exc}"

    postings_out: list[AnalystJobPosting] = []
    for job in data.get("jobs") or []:
        title = job.get("title") or ""
        if not is_analyst_role(title):
            continue
        loc_name = (job.get("location") or {}).get("name", "")
        if not is_gurugram_text(loc_name):
            continue
        dt = parse_iso_datetime(job.get("updated_at") or job.get("first_published"))
        if is_within_48h(dt, now_utc):
            desc = strip_html(job.get("content"))
            apply_url = job.get("absolute_url") or company["careers_url"]
            postings_out.append(
                _make_posting(
                    company, title, apply_url, "Greenhouse Public API", ist_str, desc
                )
            )

    return postings_out, "Greenhouse Public API", ""


async def fetch_smartrecruiters_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
    ist_str: str,
) -> tuple[list[AnalystJobPosting] | None, str, str]:
    company_id = company.get("ats_config", {}).get("company_id")
    if not company_id:
        return None, "", "Missing SmartRecruiters company_id"

    seen_ids: set[str] = set()
    postings_out: list[AnalystJobPosting] = []

    for term in ("Gurugram", "Gurgaon"):
        url = f"https://api.smartrecruiters.com/v1/companies/{company_id}/postings"
        params = {"q": term, "limit": 100}
        try:
            async with session.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=15) as resp:
                if resp.status != 200:
                    return None, "", f"SmartRecruiters HTTP {resp.status}"
                data = await resp.json(content_type=None)
        except Exception as exc:
            return None, "", f"SmartRecruiters error: {exc}"

        for job in data.get("content") or []:
            jid = str(job.get("id") or "")
            if not jid or jid in seen_ids:
                continue
            title = job.get("name") or ""
            if not is_analyst_role(title):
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
                apply_url = f"https://jobs.smartrecruiters.com/{company_id}/{jid}"
                postings_out.append(
                    _make_posting(
                        company, title, apply_url, "SmartRecruiters Public API", ist_str
                    )
                )

    return postings_out, "SmartRecruiters Public API", ""


async def fetch_lever_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
    ist_str: str,
) -> tuple[list[AnalystJobPosting] | None, str, str]:
    slug = company.get("ats_config", {}).get("slug")
    if not slug:
        return None, "", "Missing Lever slug"

    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    try:
        async with session.get(url, headers={"User-Agent": USER_AGENT}, timeout=15) as resp:
            if resp.status != 200:
                return None, "", f"Lever HTTP {resp.status}"
            jobs = await resp.json(content_type=None)
    except Exception as exc:
        return None, "", f"Lever error: {exc}"

    if not isinstance(jobs, list):
        return None, "", "Unexpected Lever response"

    postings_out: list[AnalystJobPosting] = []
    for job in jobs:
        title = job.get("text") or ""
        if not is_analyst_role(title):
            continue
        loc = (job.get("categories") or {}).get("location", "")
        if not is_gurugram_text(loc):
            continue
        created_ms = job.get("createdAt")
        if created_ms:
            dt = datetime.fromtimestamp(created_ms / 1000.0, tz=timezone.utc)
            if is_within_48h(dt, now_utc):
                desc = job.get("descriptionPlain") or ""
                apply_url = job.get("hostedUrl") or company["careers_url"]
                postings_out.append(
                    _make_posting(
                        company, title, apply_url, "Lever Public API", ist_str, desc
                    )
                )

    return postings_out, "Lever Public API", ""


async def fetch_eightfold_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    now_utc: datetime,
    ist_str: str,
) -> tuple[list[AnalystJobPosting] | None, str, str]:
    domain = company.get("ats_config", {}).get("domain")
    if not domain:
        return None, "", "Missing Eightfold domain"

    seen_ids: set[str] = set()
    postings_out: list[AnalystJobPosting] = []

    for term in ("Gurugram", "Gurgaon"):
        url = (
            f"https://{domain}/api/apply/v2/jobs"
            f"?domain={domain}&location={quote_plus(term)}&num=50&start=0&sort_by=newest"
        )
        try:
            async with session.get(url, headers={"User-Agent": USER_AGENT}, timeout=15) as resp:
                if resp.status != 200:
                    return None, "", f"Eightfold HTTP {resp.status}"
                data = await resp.json(content_type=None)
        except Exception as exc:
            return None, "", f"Eightfold error: {exc}"

        for pos in data.get("positions") or []:
            pid = str(pos.get("id") or pos.get("display_job_id") or "")
            if not pid or pid in seen_ids:
                continue
            title = pos.get("name") or ""
            if not is_analyst_role(title):
                continue
            loc_str = " ".join(pos.get("locations") or []) + " " + str(pos.get("location") or "")
            if not is_gurugram_text(loc_str):
                continue
            ts = pos.get("t_create") or pos.get("posted_ts")
            if ts:
                dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
                if is_within_48h(dt, now_utc):
                    seen_ids.add(pid)
                    apply_url = f"https://{domain}/careers/job/{pid}"
                    postings_out.append(
                        _make_posting(
                            company, title, apply_url, "Eightfold AI API", ist_str
                        )
                    )

    return postings_out, "Eightfold AI API", ""


async def fetch_serpapi_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    ist_str: str,
) -> tuple[list[AnalystJobPosting] | None, str, str]:
    api_key = os.getenv("SERPAPI_KEY", "").strip()
    if not api_key:
        return None, "", "No SERPAPI_KEY"

    query = f"{company['company_name']} Data Analyst OR Analyst Gurugram"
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
                return None, "", f"SerpApi HTTP {resp.status}"
            data = await resp.json(content_type=None)
    except Exception as exc:
        return None, "", f"SerpApi error: {exc}"

    postings_out: list[AnalystJobPosting] = []
    comp_lower = company["company_name"].lower().split("(")[0].strip()
    for r in data.get("jobs_results") or []:
        title = r.get("title") or ""
        if not is_analyst_role(title):
            continue
        comp_name = (r.get("company_name") or "").lower()
        loc = r.get("location") or ""
        posted = ((r.get("detected_extensions") or {}).get("posted_at") or "").lower()
        if comp_lower[:6] in comp_name and (is_gurugram_text(loc) or "india" in loc.lower()):
            if any(k in posted for k in ("hour", "1 day", "2 day", "today", "yesterday")):
                apply_opts = r.get("apply_options") or []
                apply_url = (
                    apply_opts[0].get("link")
                    if apply_opts and apply_opts[0].get("link")
                    else r.get("share_link") or company["careers_url"]
                )
                desc = r.get("description") or ""
                postings_out.append(
                    _make_posting(
                        company, title, apply_url, "SerpApi Google Jobs (48h)", ist_str, desc
                    )
                )

    return postings_out, "SerpApi Google Jobs (48h)", ""


async def fetch_linkedin_guest_48h(
    session: aiohttp.ClientSession,
    company: dict[str, Any],
    li_semaphore: asyncio.Semaphore,
    ist_str: str,
) -> tuple[list[AnalystJobPosting] | None, str, str]:
    """
    Queries LinkedIn's public guest jobs endpoint with Analyst keyword + f_TPR=r172800 (48h)
    and Gurugram location. Rate-limited via li_semaphore.
    """
    clean_name = re.sub(r"\s*\([^)]*\)", "", company["company_name"]).strip()
    url = (
        "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
        f"?keywords={quote_plus(clean_name + ' Analyst')}"
        "&location=Gurugram%2C%20Haryana%2C%20India"
        "&f_TPR=r172800&start=0"
    )
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
    }

    async with li_semaphore:
        await asyncio.sleep(random.uniform(0.6, 1.2))
        try:
            async with session.get(url, headers=headers, timeout=15) as resp:
                if resp.status != 200:
                    return None, "", f"LinkedIn Guest HTTP {resp.status}"
                body = await resp.text()
        except Exception as exc:
            return None, "", f"LinkedIn Guest error: {exc}"

    cards = re.findall(r"<li[^>]*>(.*?)</li>", body, flags=re.DOTALL)
    if not cards:
        if "base-search-card" not in body and len(body.strip()) < 200:
            return [], "LinkedIn Guest API (48h)", ""

    comp_tokens = [t.lower() for t in re.split(r"[\s&,/]+", clean_name) if len(t) > 2]
    primary_token = comp_tokens[0] if comp_tokens else clean_name.lower()

    postings_out: list[AnalystJobPosting] = []
    seen_urls: set[str] = set()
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
        link_m = re.search(
            r'class="base-card__full-link[^"]*"[^>]*href="([^"]+)"', card, flags=re.DOTALL
        )

        title = html.unescape(re.sub(r"<[^>]+>", "", title_m.group(1))).strip() if title_m else ""
        subtitle = html.unescape(re.sub(r"<[^>]+>", "", sub_m.group(1))).strip().lower() if sub_m else ""
        location = html.unescape(re.sub(r"<[^>]+>", "", loc_m.group(1))).strip() if loc_m else ""
        job_url = html.unescape(link_m.group(1)).split("?")[0] if link_m else company["careers_url"]

        if (
            primary_token in subtitle
            and is_gurugram_text(location)
            and is_analyst_role(title)
            and job_url not in seen_urls
        ):
            seen_urls.add(job_url)
            postings_out.append(
                _make_posting(
                    company, title, job_url, "LinkedIn Guest API (48h)", ist_str
                )
            )

    return postings_out, "LinkedIn Guest API (48h)", ""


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
        postings: list[AnalystJobPosting] | None = None
        source = ""
        err = ""

        if ats_type == "workday":
            postings, source, err = await fetch_workday_48h(session, company, now_utc, ist_str)
        elif ats_type == "greenhouse":
            postings, source, err = await fetch_greenhouse_48h(session, company, now_utc, ist_str)
        elif ats_type == "smartrecruiters":
            postings, source, err = await fetch_smartrecruiters_48h(session, company, now_utc, ist_str)
        elif ats_type == "lever":
            postings, source, err = await fetch_lever_48h(session, company, now_utc, ist_str)
        elif ats_type == "eightfold":
            postings, source, err = await fetch_eightfold_48h(session, company, now_utc, ist_str)

        if err:
            errors.append(err)

        if postings is None and os.getenv("SERPAPI_KEY"):
            postings, source, err = await fetch_serpapi_48h(session, company, ist_str)
            if err:
                errors.append(err)

    if postings is None and enable_linkedin_fallback:
        postings, source, err = await fetch_linkedin_guest_48h(
            session, company, li_semaphore, ist_str
        )
        if err:
            errors.append(err)

    if postings is None:
        return CompanyQueryResult(
            company_name=company["company_name"],
            sector=company["sector"],
            hub=company["hub"],
            careers_url=company["careers_url"],
            open_roles_48h="Manual Check Required",
            data_source="Manual Check Required",
            last_checked_ist=ist_str,
            best_match_pct=None,
            sample_titles=[],
            job_postings=[],
            error_detail=" | ".join(errors) if errors else "No public 48h API endpoint",
        )

    postings.sort(key=lambda p: (-p.match_pct, p.job_title.lower()))
    best_match = postings[0].match_pct if postings else None
    sample_titles = [p.job_title for p in postings[:5]]

    return CompanyQueryResult(
        company_name=company["company_name"],
        sector=company["sector"],
        hub=company["hub"],
        careers_url=company["careers_url"],
        open_roles_48h=len(postings),
        data_source=source,
        last_checked_ist=ist_str,
        best_match_pct=best_match,
        sample_titles=sample_titles,
        job_postings=postings,
        error_detail=" | ".join(errors) if errors else "",
    )
