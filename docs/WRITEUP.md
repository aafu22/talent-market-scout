# Talent Market Scout: Architecture and Design Write-up

## Architecture
A LangGraph `StateGraph` with nine nodes: `intake -> assess -> (clarify) -> plan -> fetch -> (broaden) -> analyse ->
write_brief`, plus `no_data`. The typed `ScoutState` holds the raw `request`, the agent's `resolved` interpretation,
the `search_plan`, `postings`, computed `stats`, `skill_counts` and the final `brief`. List fields that grow over time
(`qa_log`, `warnings`, `assumptions`, `queries_run`, `fetch_errors`) use an `operator.add` reducer so nodes only
append. Routing lives in the graph, not in prompts: `route_clarity` (clear or ask) and `route_enough` (analyse,
broaden at most twice, or stop with a clear message).

**Numbers from code, words from the LLM.** Postings are de-duplicated (id and title+company+location), filtered for
relevance, and all statistics (counts, recency, employers, salary median and middle 50%, disclosure share) are
computed in plain Python. The LLM does three things: judge request clarity, plan titles, and extract skills per
posting in batches of 100 (so >200 postings never overflow the context window). Skill variants are merged in code
("Postgres" -> "PostgreSQL") and counted once per posting. The LLM then writes the summary and outlook from the
supplied numbers, and every insight carries an evidence count and a confidence tag set by fixed thresholds
(>=30 High, 10-29 Medium, <10 Low, with downgrades for wide pay spread or a broadened search). The final output is a
validated Pydantic `MarketBrief`, rendered to JSON and Markdown, with sample posting links for verification.

## Human-in-the-loop
`assess` asks the LLM whether role and location are specific enough ("Engineer", "Texas"). If not, `clarify` calls
`interrupt({"questions": ...})`; the MemorySaver checkpoints the state and the run stops. The UI/CLI shows 1-3 questions
and resumes with `Command(resume=answers)` on the same `thread_id`. LangGraph re-enters `clarify` and `interrupt()`
returns the answers, which are appended to `qa_log`; control returns to `assess`, which re-resolves the request. Questions
are capped at two rounds, after which the agent proceeds with a recorded assumption, so a vague answer cannot loop forever.

## Failure modes (honest)
- The hiring outlook is inferred from demand only; there is no supply-side data, so it can be wrong.
- Job descriptions are snippets, so skills are undercounted; the keyword fallback is crude. Jooble pay is free text parsed by rules; ambiguous amounts are dropped and its dates are 'last updated', not 'first posted'.
- I started on Adzuna but its free tier is only 25 calls, so the jobs tool supports Jooble and Adzuna behind one `search_jobs` interface (`JOBS_PROVIDER`).
- Title-overlap relevance can mix in adjacent roles or miss unusual titles; broadening lowers relevance (confidence is capped).
- Salary normalisation is heuristic: monthly pay can be mistaken for annual; no currency conversion.
- The clarity check is an LLM judgement: it may over-ask or under-ask. Sample coverage was not tested live in my sandbox
  (no network access to Gemini/Adzuna); logic is covered by offline tests with a fake LLM/API.

## What's next
A second pause to approve the search plan; parallel batch analysis with `Send`; a LangGraph Store for user preferences
(currency, seniority); FX conversion; fetching full job descriptions; semantic relevance scoring; a persistent
checkpointer (SQLite/Postgres) and a deployed Streamlit app.
