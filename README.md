# Talent Market Scout Agent

A human-in-the-loop AI agent (LangGraph + LangChain + Gemini) that turns a hiring request such as
"Data Analyst, Bangalore" into an evidence-backed market brief built from **real Jooble job postings**:
demand, pay, in-demand skills, recommendations and a hiring outlook.

## How it works

```mermaid
flowchart TD
    S([Start]) --> A["Receive request<br/>intake"]
    A --> B["Check role and location<br/>assess"]
    B --> C{"Is the request clear?"}
    C -->|"No"| D["Ask the user and pause<br/>clarify"]
    D -->|"User answers"| B
    C -->|"Yes"| E["Plan the job search<br/>plan_search"]
    E --> F["Fetch jobs from Jooble<br/>fetch_postings"]
    F --> G{"Enough relevant jobs?"}
    G -->|"No - up to 2 retries"| H["Broaden the search<br/>broaden"]
    H --> F
    G -->|"Yes"| I["Analyze jobs and calculate metrics<br/>analyse"]
    G -->|"Some jobs after final retry"| I
    G -->|"Zero jobs after final retry"| J["Explain that no results were found<br/>no_data"]
    I --> K["Create the final market brief<br/>write_brief"]
    K --> T([End])
    J --> T
```

| Requirement | Where |
|---|---|
| Typed `StateGraph` state | `scout/graph.py` -> `ScoutState` (every field commented) |
| Pause with `interrupt()` / resume with `Command(resume=...)` | `clarify` node; `cli.py` and `app.py` resume |
| `MemorySaver` checkpointer | `build_graph()`; one thread id per run |
| Two conditional routes | `route_clarity`, `route_enough` |
| Jobs API as `@tool` bound to the model | `scout/tools.py` `search_jobs` (Jooble API); `fetch_postings` uses `bind_tools` |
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

## Run

```powershell
streamlit run app.py                                  # web UI
python cli.py --role "Data Analyst" --location "Bangalore"   # terminal
python check_llm.py                                   # verify Gemini (3 calls)
python check_jobs.py                                  # verify the jobs key (1 call)
python -m unittest tests.test_offline -v              # offline logic tests (no keys needed)
```

Generate both assessment sample runs (requires real Gemini and Jooble API keys in `.env`):
```powershell
.\samples\generate_samples.ps1
```
The script runs the clear Bangalore request and the ambiguous Texas request, prompts for the agent's actual clarification questions, then checks the six expected files and key scenario conditions. Suggested Texas answers: "Software Engineer" and "Austin, Texas". Review posting links and run notes manually before committing. See [samples/README.md](samples/README.md) for validation details. The earlier mismatched Delhi run is retained only under `samples/archive/`.

## Deploy the web app (Streamlit Community Cloud)

The repository includes a Streamlit UI in `app.py`. To publish it:

1. Push the latest `main` branch to GitHub.
2. Sign in at https://share.streamlit.io with GitHub and choose **Create app**.
3. Select repository `aafu22/talent-market-scout`, branch `main`, and entrypoint `app.py`.
4. In **Advanced settings**, choose Python **3.12** and add the secrets below.
5. Deploy the app. Keep these credentials in Streamlit's Secrets settings; never commit them to GitHub.

Paste this TOML into the **Secrets** field, replacing the placeholders with your own API keys:

```toml
GOOGLE_API_KEY = "your-gemini-api-key"
GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_FALLBACK_MODEL = "gemini-2.5-flash-lite"
JOOBLE_API_KEY = "your-jooble-api-key"
```

The app reads Gemini and Jooble credentials from Streamlit Secrets when deployed, and continues to support `.env` locally.

## Live Demo

Try the deployed Streamlit application: https://talent-market-scoutt.streamlit.app/


## Assessment documents

- [LangGraph architecture diagram](docs/ARCHITECTURE.md) — visual node-and-arrow flow, state overview and routing decisions.
- [One-page technical design write-up](docs/WRITEUP.md) — architecture, graph state, human-in-the-loop flow, limitations and next steps.
- [2–3 minute demo walkthrough script](docs/DEMO.md) — suggested screen-share sequence for the technical interview.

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

- **Demand side only.** Jooble shows postings, not the supply of candidates, so the hiring outlook is a judgement
  from demand signals and is stated as such. When evidence is thin the agent says "Competitive" and explains why.
- Job descriptions are **snippets** (a few hundred characters), so skills are only those visible there.
- **Jooble salary is free text** (e.g. "₹12-15 lakh per year"), parsed in `parse_salary`. If no period is written, amounts >= 20,000 are assumed annual and smaller ones are discarded as ambiguous. Jooble has no date filter or country parameter, so the date window is applied client-side on its *last updated* date and the country is carried by the location text.
- Pay: Jooble salary text is parsed into annual ranges; the midpoint is used, hourly pay (<300) is annualised at 2,080 h, and values under 5,000 or above 20,000,000 are dropped. Monthly amounts can be misclassified. Currency is the Monthly salaries can slip through. Currency is the
  market's local currency; **no FX conversion** (a different requested currency is noted as an assumption).
- Relevance filter is a simple title-word overlap, so unusual titles can be missed or off-topic ones kept.
- Free-tier Gemini limits can slow runs; the agent retries, falls back to a smaller model, then to keyword matching.
- `MemorySaver` is in-memory: paused runs are lost if the server restarts.
- Sample runs are **not included pre-generated** because they must come from real API calls; see `samples/README.md`.
