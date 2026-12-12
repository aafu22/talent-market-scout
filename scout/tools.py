"""Jobs API tool. One LangChain tool, `search_jobs`, backed by Jooble (default) or Adzuna (JOBS_PROVIDER)."""
import html
import os
import re
import time
from datetime import datetime, timedelta, timezone

import requests
from langchain_core.tools import tool

from . import config

ADZUNA_BASE = "https://api.adzuna.com/v1/api/jobs"
JOOBLE_BASE = "https://jooble.org/api"
VALID_COUNTRIES = {"gb", "us", "at", "au", "be", "br", "ca", "ch", "de", "es",
                   "fr", "in", "it", "mx", "nl", "nz", "pl", "sg", "za"}
COUNTRY_NAMES = {"us": "United States", "gb": "United Kingdom", "in": "India", "au": "Australia", "ca": "Canada",
                 "de": "Germany", "fr": "France", "es": "Spain", "it": "Italy", "nl": "Netherlands", "at": "Austria",
                 "be": "Belgium", "br": "Brazil", "ch": "Switzerland", "mx": "Mexico", "nz": "New Zealand",
                 "pl": "Poland", "sg": "Singapore", "za": "South Africa"}


class JobsAPIError(Exception):
    def __init__(self, message: str, fatal: bool = False):
        super().__init__(message)
        self.fatal = fatal  # fatal = bad credentials: retrying is pointless


AdzunaError = JobsAPIError  # backwards-compatible name


def _clean(text: str | None) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def _request(method: str, url: str, label: str, **kwargs) -> dict:
    """HTTP call with timeout + retry/backoff for rate limits and server errors. Never puts the URL
    (which contains the Jooble key) into error messages."""
    last = "unknown error"
    for attempt in range(1, 4):
        try:
            resp = requests.request(method, url, timeout=15, **kwargs)
        except (requests.Timeout, requests.ConnectionError) as exc:
            last = f"network problem: {type(exc).__name__}"
        else:
            if resp.status_code in (401, 403):
                raise JobsAPIError(f"{label} rejected the API credentials (check your .env).", fatal=True)
            if resp.status_code == 429 or resp.status_code >= 500:
                last = f"{label} returned HTTP {resp.status_code} (rate limit or server error)"
            elif resp.status_code != 200:
                raise JobsAPIError(f"{label} returned HTTP {resp.status_code}.")
            else:
                try:
                    return resp.json()
                except ValueError:
                    last = f"{label} returned invalid JSON"
        time.sleep(1.5 * attempt)
    raise JobsAPIError(f"{last} after 3 attempts")


# ================================================================ Adzuna
def _normalize_adzuna(r: dict) -> dict:
    return {
        "id": str(r.get("id", "")),
        "title": _clean(r.get("title")),
        "company": _clean((r.get("company") or {}).get("display_name")) or "Unknown",
        "location": _clean((r.get("location") or {}).get("display_name")),
        "created": r.get("created", ""),
        "salary_min": r.get("salary_min"),
        "salary_max": r.get("salary_max"),
        # Adzuna fills in *estimated* salaries; we must not treat those as disclosed pay.
        "salary_is_predicted": str(r.get("salary_is_predicted", "0")) == "1",
        "description": _clean(r.get("description")),
        "url": r.get("redirect_url", ""),
        "contract_time": r.get("contract_time", ""),
    }


def _fetch_page(country: str, page: int, what: str, where: str, max_days_old: int) -> dict:
    params = {"app_id": os.getenv("ADZUNA_APP_ID", ""), "app_key": os.getenv("ADZUNA_APP_KEY", ""),
              "results_per_page": config.PER_PAGE, "what": what, "max_days_old": max_days_old,
              "content-type": "application/json"}
    if where:
        params["where"] = where
    return _request("GET", f"{ADZUNA_BASE}/{country}/search/{page}", "Adzuna", params=params)


def _search_adzuna(what, where, country, days, pages):
    postings, total, error = [], 0, ""
    for page in range(1, pages + 1):
        try:
            data = _fetch_page(country, page, what, where, days)
        except JobsAPIError as exc:
            if exc.fatal or page == 1:
                raise
            error = f"page {page} failed: {exc}"   # keep what we already have
            break
        total = data.get("count", total) or total
        results = data.get("results", [])
        postings.extend(_normalize_adzuna(r) for r in results)
        if len(results) < config.PER_PAGE:
            break
        time.sleep(0.3)
    return postings, total, error


# ================================================================ Jooble
_UNIT = {"k": 1e3, "m": 1e6, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "lpa": 1e5,
         "cr": 1e7, "crore": 1e7, "crores": 1e7}
_NUM = re.compile(r"(\d+(?:\.\d+)?)\s*(lakhs?|lacs?|lpa|crores?|cr|k|m)?(?![a-z])")


def parse_salary(text: str | None) -> tuple[float, float] | None:
    """Parse Jooble's free-text salary into (min, max) ANNUAL amounts, or None if unclear.
    Handles '$90k - $110k', '₹12-15 lakh per year', '$40/hour', '£3,000 per month', '1,200,000 INR'.
    If no period is written, amounts >= 20,000 are assumed annual; smaller ones are discarded as ambiguous."""
    if not text:
        return None
    t = text.lower().replace(",", "")
    found = [(float(n), u) for n, u in _NUM.findall(t)][:2]
    if not found:
        return None
    units = [u for _, u in found]
    if len(found) == 2 and not units[0] and units[1]:      # "12-15 lakh": share the unit
        units[0] = units[1]
    vals = [n * _UNIT.get(u, 1) for (n, _), u in zip(found, units)]
    if re.search(r"\b(hour|hourly|hr|hrs)\b|/h\b|per h", t):
        factor = 2080
    elif re.search(r"\b(day|daily)\b", t):
        factor = 260
    elif re.search(r"\b(week|weekly|wk)\b", t):
        factor = 52
    elif re.search(r"\b(month|monthly|mo)\b", t):
        factor = 12
    elif re.search(r"\b(year|yearly|annum|annual|annually|yr|pa)\b|p\.a|lpa", t):
        factor = 1
    elif max(vals) >= 20000:
        factor = 1
    else:
        return None
    lo, hi = min(vals) * factor, max(vals) * factor
    return (lo, hi) if lo > 0 else None


def _iso(updated: str) -> str:
    m = re.match(r"(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}:\d{2}))?", updated or "")
    return f"{m.group(1)}T{m.group(2) or '00:00:00'}Z" if m else ""


def _normalize_jooble(j: dict) -> dict:
    sal = parse_salary(j.get("salary"))
    return {
        "id": str(j.get("id") or j.get("link", "")),
        "title": _clean(j.get("title")),
        "company": _clean(j.get("company")) or "Unknown",
        "location": _clean(j.get("location")),
        "created": _iso(j.get("updated", "")),   # Jooble only gives 'last updated'
        "salary_min": sal[0] if sal else None,
        "salary_max": sal[1] if sal else None,
        "salary_is_predicted": False,
        "description": _clean(j.get("snippet")),
        "url": j.get("link", ""),
        "contract_time": j.get("type", ""),
    }


def _fetch_jooble_page(what: str, where: str, page: int, size: int) -> dict:
    body = {"keywords": what, "location": where, "page": str(page), "ResultOnPage": str(size)}
    return _request("POST", f"{JOOBLE_BASE}/{os.getenv('JOOBLE_API_KEY', '')}", "Jooble", json=body)


def _location_variants(where: str, country: str) -> list[str]:
    """Jooble needs the country in the location text ('Bangalore' -> 0 jobs, 'Bangalore, India' -> jobs).
    Try 'place, Country' first, then the plain place."""
    name = COUNTRY_NAMES.get(country, "")
    if not where:
        return [name]
    if not name or name.lower() in where.lower():
        return [where]
    return [f"{where}, {name}", where]


def _search_jooble(what, where, country, days, pages):
    """Jooble has no country parameter or date filter: the location text carries the country, and the
    freshness window is applied here on the 'updated' date."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    postings, total, error = [], 0, ""
    chosen = None
    for page in range(1, pages + 1):
        if page == 1:
            data = {}
            for loc in _location_variants(where, country):      # errors on page 1 propagate
                data = _fetch_jooble_page(what, loc, 1, config.PER_PAGE)
                if data.get("jobs"):
                    chosen = loc
                    break
            if chosen is None:
                break                                           # nothing found for any variant
        else:
            try:
                data = _fetch_jooble_page(what, chosen, page, config.PER_PAGE)
            except JobsAPIError as exc:
                if exc.fatal:
                    raise
                error = f"page {page} failed: {exc}"
                break
        total = data.get("totalCount", total) or total
        jobs = data.get("jobs", [])
        for j in jobs:
            p = _normalize_jooble(j)
            if p["created"]:
                posted = datetime.fromisoformat(p["created"].replace("Z", "+00:00"))
                if posted < cutoff:
                    continue
            postings.append(p)
        if not jobs:
            break
        time.sleep(0.3)
    return postings, total, error


# ================================================================ the tool
@tool
def search_jobs(what: str, where: str = "", country: str = "us",
                max_days_old: int = 30, max_pages: int = 2) -> dict:
    """Search real job postings (Jooble or Adzuna, depending on configuration).

    Args:
        what: job title or keywords, e.g. "data analyst".
        where: location (city, state or region). Empty string = whole country.
        country: two-letter country code such as us, gb, in, au, ca.
        max_days_old: only return postings from within this many days.
        max_pages: number of result pages to fetch (50 postings per page).
    Returns a dict with ok, error, fatal, total_count and postings.
    """
    country = (country or "us").lower()
    if country not in VALID_COUNTRIES:
        return {"ok": False, "error": f"Unsupported country code '{country}'", "fatal": False,
                "total_count": 0, "postings": []}
    search = _search_jooble if config.jobs_provider() == "jooble" else _search_adzuna
    try:
        postings, total, error = search(what, where, country, int(max_days_old), max(1, int(max_pages)))
    except JobsAPIError as exc:
        return {"ok": False, "error": str(exc), "fatal": exc.fatal, "total_count": 0, "postings": []}
    return {"ok": True, "error": error, "fatal": False, "total_count": total, "postings": postings}