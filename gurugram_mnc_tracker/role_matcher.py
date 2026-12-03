"""
Role Filter & Personalized Resume Matcher for Haradev Dagur (Data Analyst / Growth Analyst).
Filters job titles strictly for Data Analyst / Analyst roles and scores resume fit.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

PROFILE_PATH = Path(__file__).resolve().parent / "resume_profile.json"

with PROFILE_PATH.open("r", encoding="utf-8") as _f:
    RESUME_PROFILE = json.load(_f)

# Must contain "analyst" or "analytics" (when clearly an analyst-track role)
ANALYST_INCLUDE_RE = re.compile(
    r"\b("
    r"(data|business|growth|product|marketing|operations|ops|reporting|bi|"
    r"business intelligence|mis|seo|financial|research|risk|pricing|supply chain|"
    r"insights|digital|web|revenue|strategy|junior|associate|jr\.?)\s+analyst"
    r"|analyst(\s+[ivx1-3]+|\s*[-–/]\s*\w+)?"
    r"|data\s+analytics(\s+(intern|associate|specialist|engineer))?"
    r")\b",
    re.IGNORECASE,
)

# Exclude clearly non-data/non-business analyst roles unless "data" or "bi" or "analytics" is present
ANALYST_EXCLUDE_RE = re.compile(
    r"\b("
    r"soc\s+analyst|cyber\s*security\s+analyst|information\s+security\s+analyst|"
    r"vulnerability\s+analyst|network\s+analyst|helpdesk\s+analyst|service\s+desk\s+analyst|"
    r"legal\s+analyst|payroll\s+analyst|compensation\s+analyst|talent\s+analyst|"
    r"sap\s+analyst|workday\s+analyst|mainframe\s+analyst"
    r")\b",
    re.IGNORECASE,
)

SENIOR_RE = re.compile(
    r"\b(sr\.?|senior|lead|principal|staff|manager|director|vp|head|architect|iii|iv|3|4|5)\b",
    re.IGNORECASE,
)

ENTRY_RE = re.compile(
    r"\b(intern|trainee|fresher|entry|junior|jr\.?|associate|i\b|level\s*1)\b",
    re.IGNORECASE,
)

TITLE_BOOST_KEYWORDS: dict[str, int] = {
    "data analyst": 48,
    "growth analyst": 46,
    "bi analyst": 44,
    "business intelligence analyst": 44,
    "reporting analyst": 42,
    "product analyst": 42,
    "business analyst": 40,
    "marketing analyst": 38,
    "seo analyst": 38,
    "operations analyst": 36,
    "mis analyst": 36,
    "analytics": 34,
    "analyst": 30,
}


def is_analyst_role(title: str | None, description: str = "", junior_only: bool = True) -> bool:
    """Return True if the job title is a Junior/Early-Career Data Analyst / Analyst role."""
    if not title:
        return False
    t = title.strip()
    if not ANALYST_INCLUDE_RE.search(t):
        return False
    if ANALYST_EXCLUDE_RE.search(t) and not re.search(r"\b(data|bi|analytics)\b", t, re.I):
        return False
    if junior_only:
        if SENIOR_RE.search(t):
            return False
        if description and re.search(r"\b([3-9]|1[0-5])\+?\s*years?\b", description, re.I):
            return False
    return True


def classify_experience_fit(title: str, description: str = "") -> str:
    """Classify whether the role matches Haradev's early-career (0-2 yrs) profile."""
    if ENTRY_RE.search(title):
        return "High Fit (0-2 yrs / Entry)"
    if SENIOR_RE.search(title):
        return "Stretch (Senior / Lead)"
    # Check description for explicit 4+ / 5+ years if available
    if description:
        m = re.search(r"\b([4-9]|1[0-5])\+?\s*years?\b", description, re.I)
        if m:
            return "Stretch (4+ yrs)"
    return "Good Fit (Analyst)"


def score_resume_match(title: str, description: str = "") -> tuple[int, list[str], str]:
    """
    Score a job posting against Haradev Dagur's resume skills and experience.
    Returns (match_pct, matched_skills, experience_fit).
    """
    title_lower = (title or "").lower()
    combined = f"{title_lower}\n{(description or '').lower()}"

    # Base score from title alignment
    base_score = 30
    for phrase, pts in TITLE_BOOST_KEYWORDS.items():
        if phrase in title_lower:
            base_score = max(base_score, pts)
            break

    # Skill overlap from resume_profile.json
    matched_labels: list[str] = []
    skill_points = 0
    seen_labels: set[str] = set()
    for skill in RESUME_PROFILE["skills"]:
        kw = skill["keyword"]
        label = skill["label"]
        pattern = rf"\b{re.escape(kw)}\b"
        if re.search(pattern, combined):
            if label not in seen_labels:
                seen_labels.add(label)
                matched_labels.append(label)
                skill_points += skill["weight"]

    # If no description was returned by the ATS, infer core expected skills for Data/BI Analyst titles
    # but keep matched_labels strictly to explicitly matched skills (or title keywords)
    exp_fit = classify_experience_fit(title, description)
    fit_bonus = 12 if exp_fit.startswith("High Fit") else (6 if exp_fit.startswith("Good Fit") else -8)

    raw_score = base_score + min(skill_points, 45) + fit_bonus
    match_pct = max(15, min(98, raw_score))
    return match_pct, matched_labels[:8], exp_fit
