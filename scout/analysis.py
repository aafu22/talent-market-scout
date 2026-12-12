"""Deterministic number-crunching. Every figure in the brief is computed here from real postings,
never invented by the LLM."""
import re
from collections import Counter
from datetime import datetime, timezone

from . import config

CURRENCY = {"us": "USD", "gb": "GBP", "in": "INR", "au": "AUD", "ca": "CAD", "nz": "NZD", "sg": "SGD",
            "ch": "CHF", "pl": "PLN", "br": "BRL", "mx": "MXN", "za": "ZAR",
            "de": "EUR", "fr": "EUR", "es": "EUR", "it": "EUR", "nl": "EUR", "at": "EUR", "be": "EUR"}

# Spelling variants -> one canonical name (lower-case keys).
SKILL_ALIASES = {
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "postgre sql": "PostgreSQL",
    "mysql": "MySQL", "ms sql": "SQL Server", "mssql": "SQL Server", "sql server": "SQL Server",
    "js": "JavaScript", "javascript": "JavaScript", "node": "Node.js", "nodejs": "Node.js", "node.js": "Node.js",
    "reactjs": "React", "react.js": "React", "react": "React", "ts": "TypeScript", "typescript": "TypeScript",
    "py": "Python", "python3": "Python", "python": "Python", "sql": "SQL",
    "powerbi": "Power BI", "power bi": "Power BI", "ms excel": "Excel", "microsoft excel": "Excel",
    "excel": "Excel", "tableau": "Tableau", "aws": "AWS", "amazon web services": "AWS",
    "gcp": "GCP", "google cloud": "GCP", "google cloud platform": "GCP", "azure": "Azure",
    "ml": "Machine Learning", "machine learning": "Machine Learning", "k8s": "Kubernetes", "kubernetes": "Kubernetes",
    "docker": "Docker", "git": "Git", "java": "Java", "c++": "C++", "c#": "C#", "golang": "Go",
    "scikit-learn": "scikit-learn", "sklearn": "scikit-learn", "pyspark": "Spark", "spark": "Spark",
    "apache spark": "Spark", "r": "R", "looker": "Looker", "dbt": "dbt", "etl": "ETL",
    "autocad": "AutoCAD", "revit": "Revit", "sap": "SAP", "salesforce": "Salesforce",
}
# Used only if the LLM cannot extract skills (fallback). Matched as whole words.
FALLBACK_SKILLS = ["Python", "SQL", "Excel", "Tableau", "Power BI", "R", "Java", "JavaScript", "TypeScript",
                   "React", "Node.js", "AWS", "Azure", "GCP", "Docker", "Kubernetes", "Git", "PostgreSQL",
                   "MySQL", "Machine Learning", "Spark", "ETL", "Looker", "AutoCAD", "Revit", "SAP", "Salesforce", "C++", "C#"]


def canonical_skill(raw: str) -> str:
    s = re.sub(r"\s+", " ", raw.strip().strip(".,;:()"))
    alias = SKILL_ALIASES.get(s.lower())
    if alias:
        return alias
    if s.islower():                       # "tensorflow" -> "Tensorflow", "go" -> "GO"
        return s.title() if len(s) > 3 else s.upper()
    return s


def keyword_skills(text: str) -> set[str]:
    found = set()
    for skill in FALLBACK_SKILLS:
        if re.search(r"(?<![\w+#.])" + re.escape(skill) + r"(?![\w+#])", text, flags=re.I if len(skill) > 2 else 0):
            found.add(skill)
    return found


# ------------------------------------------------------------- postings
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).strip()


def dedupe(postings: list[dict]) -> list[dict]:
    """Remove duplicates by id, and by (title, company, location) for the same job on several boards."""
    seen_ids, seen_keys, out = set(), set(), []
    for p in postings:
        key = (_norm(p["title"]), _norm(p["company"]), _norm(p["location"]))
        if (p["id"] and p["id"] in seen_ids) or key in seen_keys:
            continue
        seen_ids.add(p["id"])
        seen_keys.add(key)
        out.append(p)
    return out


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def is_relevant(title: str, wanted_titles: list[str]) -> bool:
    """Relevant if the posting title contains the HEAD word (last word, e.g. 'analyst') of a wanted title
    AND at least half of that title's words. 'Data Engineer' therefore does not match 'Data Analyst'."""
    words = {_stem(t) for t in _norm(title).split()}
    for wanted in wanted_titles:
        w = [_stem(t) for t in _norm(wanted).split() if t]
        if w and w[-1] in words and sum(t in words for t in w) / len(w) >= 0.5:
            return True
    return False


# ------------------------------------------------------------- salary
def annual_salary(p: dict) -> float | None:
    """Midpoint annual salary for a posting with *disclosed* pay, else None."""
    if p.get("salary_is_predicted"):
        return None
    vals = [v for v in (p.get("salary_min"), p.get("salary_max")) if v]
    if not vals:
        return None
    mid = sum(vals) / len(vals)
    if mid < 300:        # looks hourly -> annualise (2,080 working hours)
        mid *= 2080
    if mid < 5000 or mid > 20_000_000:   # monthly figures / typos / junk
        return None
    return mid


def percentile(sorted_vals: list[float], q: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo, hi = int(pos), min(int(pos) + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _age_days(created: str, now: datetime) -> float | None:
    try:
        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max((now - dt).total_seconds() / 86400, 0)
    except (ValueError, AttributeError):
        return None


def compute_stats(postings: list[dict], country: str, market_total: int = 0, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    n = len(postings)
    ages = [a for a in (_age_days(p.get("created", ""), now) for p in postings) if a is not None]
    employers = Counter(p["company"] for p in postings if p["company"] != "Unknown")
    salaries = sorted(s for s in (annual_salary(p) for p in postings) if s is not None)
    flagged = sum(1 for p in postings if (p.get("salary_min") or p.get("salary_max")) and not p.get("salary_is_predicted"))
    stats = {
        "postings_analysed": n,
        "market_total_reported": market_total,
        "distinct_employers": len(employers),
        "top_employers": [{"name": k, "postings": v} for k, v in employers.most_common(5)],
        "recency": {
            "with_date": len(ages),
            "posted_last_7d": sum(a <= 7 for a in ages),
            "posted_last_30d": sum(a <= 30 for a in ages),
            "median_age_days": round(percentile(sorted(ages), 0.5), 1) if ages else None,
        },
        "salary": {
            "currency": CURRENCY.get(country, "local currency"), "period": "year",
            "n_disclosed": len(salaries),
            "n_unusable": max(flagged - len(salaries), 0),
            "disclosure_pct": round(100 * len(salaries) / n, 1) if n else 0.0,
        },
    }
    if salaries:
        median = percentile(salaries, 0.5)
        stats["salary"].update({
            "median": round(median), "p25": round(percentile(salaries, 0.25)),
            "p75": round(percentile(salaries, 0.75)), "min": round(salaries[0]), "max": round(salaries[-1]),
            "spread": round((percentile(salaries, 0.75) - percentile(salaries, 0.25)) / median, 2),
        })
    return stats


# ------------------------------------------------------------- skills & confidence
def count_skills(per_posting: dict[int, set[str]]) -> list[dict]:
    """Count each skill once per posting, after merging spelling variants."""
    counter = Counter()
    for skills in per_posting.values():
        counter.update({canonical_skill(s) for s in skills if s.strip()})
    return [{"skill": k, "postings": v} for k, v in counter.most_common(15)]


def confidence_for(n: int, broadened: bool = False, spread: float | None = None) -> tuple[str, str]:
    """Confidence from evidence size. Thresholds: >=30 High, 10-29 Medium, <10 Low.
    Downgrades: very wide pay spread (mixed evidence) and broadened searches (lower relevance)."""
    levels = ["Low", "Medium", "High"]
    idx = 2 if n >= config.CONFIDENCE_HIGH else 1 if n >= config.CONFIDENCE_MEDIUM else 0
    reasons = [f"{n} postings"]
    if spread is not None and spread > 0.5 and idx > 0:
        idx -= 1
        reasons.append("wide pay spread = mixed evidence")
    if broadened and idx > 1:
        idx = 1
        reasons.append("search had to be broadened")
    return levels[idx], "; ".join(reasons)
