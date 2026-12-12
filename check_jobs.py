"""Check your jobs provider key with ONE API call:  python check_jobs.py"""
from scout import config
from scout.tools import parse_salary, search_jobs

print("Provider:", config.jobs_provider(), "| missing keys:", config.missing_credentials() or "none")
res = search_jobs.invoke({"what": "data analyst", "where": "Bangalore", "country": "in", "max_days_old": 30, "max_pages": 1})
print("ok:", res["ok"], "| error:", res["error"] or "-", "| total reported:", res["total_count"], "| returned:", len(res["postings"]))
for p in res["postings"][:5]:
    print(f"- {p['title']} @ {p['company']} | created={p['created'][:10]} | pay(annual)={p['salary_min']}-{p['salary_max']}")
print("salary parser self-check:", parse_salary("₹12-15 lakh per year"), parse_salary("$40/hour"), parse_salary("$90k - $110k"))
