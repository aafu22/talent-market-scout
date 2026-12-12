# Talent Market Scout Agent

A human-in-the-loop AI agent (LangGraph + LangChain + Gemini) that turns a hiring request such as
"Data Analyst, Bangalore" into an evidence-backed market brief built from **real Jooble (or Adzuna) job postings**:
demand, pay, in-demand skills, recommendations and a hiring outlook.

## How it works

```
START -> intake -> assess --unclear--> clarify (interrupt) -> assess ...
                      \--clear--> plan -> fetch --enough--> analyse -> write_brief -> END
                                            \--too few (max 2x)--> broaden -> fetch
                                            \--none after retries--> no_data -> END
```

| Requirement | Where |
|---|---|
| Typed `StateGraph` state | `scout/graph.py` -> `ScoutState` (every field commented) |
| Pause with `interrupt()` / resume with `Command(resume=...)` | `clarify` node; `cli.py` and `app.py` resume |
| `MemorySaver` checkpointer | `build_graph()`; one thread id per run |
| Two conditional routes | `route_clarity`, `route_enough` |
| Jobs API as `@tool` bound to the model | `scout/tools.py` `search_jobs` (Jooble default, Adzuna optional via `JOBS_PROVIDER`); `fetch_postings` uses `bind_tools` |
| Pydantic structured output | `scout/schemas.py` (LLM outputs + final `MarketBrief`) |
| Batch analysis (>200 postings) | `analyse` node, `BATCH_SIZE=100` in `scout/config.py` |
| Retry / fallback model | `scout/llm.py` `structured()` (main x2, then fallback model) |

Design rule: **numbers come from code, words come from the LLM.** Counts, salary median/quartiles, disclosure
rate, recency and employer ranking are computed in `scout/analysis.py` from the postings. The LLM extracts skills
per posting (merged and counted once per posting in code) and writes the summary/outlook from supplied numbers.

## Setup (Windows, VS Code terminal / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # then edit .env with your keys
```
If activation is blocked: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

Keys (free): Gemini https://aistudio.google.com/app/apikey and Jooble https://jooble.org/api/about (no card).
Adzuna is optional (`JOBS_PROVIDER=adzuna`): its free trial is only 25 calls.

## Run

```powershell
streamlit run app.py                                  # web UI
python cli.py --role "Data Analyst" --location "Bangalore"   # terminal
python check_llm.py                                   # verify Gemini (3 calls)
python check_jobs.py                                  # verify the jobs key (1 call)
python -m unittest tests.test_offline -v              # offline logic tests (no keys needed)
```

Generate the two sample runs (needs real keys):
```powershell
python cli.py --role "Data Analyst" --location "Bangalore" --out samples/01_clear_data_analyst_bangalore
python cli.py --role "Engineer" --location "Texas" --out samples/02_ambiguous_engineer_texas
```
The second one pauses and asks questions in the terminal; type answers (e.g. "Software engineer", "Houston").

## Confidence thresholds (my choice)

| Tag | Rule |
|---|---|
| High | evidence from >= 30 postings |
| Medium | 10-29 postings |
| Low | < 10 postings |

Downgrades: one level if the pay spread is wide (IQR / median > 0.5, "mixed evidence"); capped at Medium if the
search had to be broadened (relevance is lower). 30 is the usual rule of thumb where a sample proportion stops
being very noisy.

## Known limitations

- **Demand side only.** Adzuna shows postings, not the supply of candidates, so the hiring outlook is a judgement
  from demand signals and is stated as such. When evidence is thin the agent says "Competitive" and explains why.
- Job descriptions are **snippets** (a few hundred characters), so skills are only those visible there.
- **Jooble salary is free text** (e.g. "₹12-15 lakh per year"), parsed in `parse_salary`. If no period is written, amounts >= 20,000 are assumed annual and smaller ones are discarded as ambiguous. Jooble has no date filter or country parameter, so the date window is applied client-side on its *last updated* date and the country is carried by the location text.
- Pay: midpoint of each posting's range; hourly pay (<300) is annualised at 2,080 h; Adzuna's *predicted* salaries
  are excluded (Adzuna provider); values under 5,000 or absurdly large are dropped. Monthly salaries can slip through. Currency is the
  market's local currency; **no FX conversion** (a different requested currency is noted as an assumption).
- Relevance filter is a simple title-word overlap, so unusual titles can be missed or off-topic ones kept.
- Free-tier Gemini limits can slow runs; the agent retries, falls back to a smaller model, then to keyword matching.
- `MemorySaver` is in-memory: paused runs are lost if the server restarts.
- Sample runs are **not included pre-generated** because they must come from real API calls; see `samples/README.md`.
