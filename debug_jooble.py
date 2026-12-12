"""Find out why Jooble returns 0 jobs:  python debug_jooble.py   (about 8 Jooble calls; key is never printed)"""
import os

import requests

from scout import config  # loads .env

key = os.getenv("JOOBLE_API_KEY", "")
url = f"https://jooble.org/api/{key}"
variants = [
    ("minimal, Bangalore", {"keywords": "data analyst", "location": "Bangalore"}),
    ("with page", {"keywords": "data analyst", "location": "Bangalore", "page": "1"}),
    ("what the agent sends", {"keywords": "data analyst", "location": "Bangalore", "page": "1", "ResultOnPage": "50"}),
    ("Bengaluru spelling", {"keywords": "data analyst", "location": "Bengaluru"}),
    ("Bangalore, India", {"keywords": "data analyst", "location": "Bangalore, India"}),
    ("no location", {"keywords": "data analyst"}),
    ("India only", {"keywords": "data analyst", "location": "India"}),
    ("US sanity check", {"keywords": "data analyst", "location": "New York"}),
]
for name, body in variants:
    try:
        r = requests.post(url, json=body, timeout=20)
    except Exception as exc:
        print(f"{name:22} -> network error: {type(exc).__name__}")
        continue
    try:
        data = r.json()
        jobs = data.get("jobs", [])
        first = jobs[0].get("title", "")[:40] if jobs else "-"
        print(f"{name:22} -> HTTP {r.status_code} | totalCount={data.get('totalCount')} | jobs={len(jobs)} | first={first!r} | keys={list(data)[:4]}")
    except ValueError:
        print(f"{name:22} -> HTTP {r.status_code} | not JSON: {r.text[:150]!r}")
