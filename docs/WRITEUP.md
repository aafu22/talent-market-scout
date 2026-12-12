# Talent Market Scout — Technical Design Write-up

**Assessment:** AI Enablement Intern · Joveo  
**Implementation:** Python, LangGraph, LangChain, Gemini, Jooble / Adzuna

## Architecture and state

The agent is an explicit LangGraph `StateGraph` with nine nodes: `intake`, `assess`, `clarify`, `plan`, `fetch`, `broaden`, `analyse`, `write_brief`, and `no_data`. Its `ScoutState` TypedDict carries the original request, the agent's resolved role/location, pending questions and Q&A history, search plan, retry level, fetched postings, computed statistics, extracted skills, warnings, assumptions, and final JSON/Markdown brief. Growing audit lists use `Annotated[..., operator.add]` reducers so nodes append information rather than overwrite earlier run history.

The graph owns the control flow through conditional edges. `route_clarity` decides whether to pause for clarification or continue to planning. `route_enough` decides whether to analyse the results, broaden the search (at most twice), or return a clear no-data message. The search tool is exposed as a LangChain `@tool`; Gemini receives it through `bind_tools` and selects title queries, while the application enforces the chosen location, country and date window. Jooble is the default provider and Adzuna is supported through the same `search_jobs` interface.

The design principle is **numbers from code, narrative from the model**. Python de-duplicates postings and computes posting counts, recency, employer rankings, salary disclosure rate, median and middle-50% pay. Gemini extracts skills from batches of up to 100 postings; aliases such as “Postgres” and “PostgreSQL” are merged and counted once per posting. Gemini then drafts the summary and hiring outlook from those computed facts. Pydantic schemas validate the intermediate LLM responses and the final `MarketBrief`, which is rendered as both JSON and Markdown.

## Human-in-the-loop

After intake, `assess` uses a structured LLM response to decide whether the role and location are specific enough. For an ambiguous request such as “Engineer, Texas”, the `clarify` node calls LangGraph `interrupt()` with one to three targeted questions. A `MemorySaver` checkpointer stores the paused state. The CLI and Streamlit UI display the questions, collect answers, and resume the **same thread** with `Command(resume=answers)`. On resumption, the answers are added to `qa_log`, the request is assessed again, and the search proceeds. Clarification is capped at two rounds; if ambiguity remains, the agent continues with an explicit best-effort assumption rather than looping indefinitely.

## Failure modes and limitations

- The market brief measures **job-posting demand**, not the available candidate supply. The hiring outlook is therefore a reasoned demand-side label, not a direct measure of talent scarcity.
- Jooble descriptions are snippets and its date represents last updated, not necessarily first published. The title-overlap relevance filter is intentionally simple; it can include adjacent roles or miss unusual titles.
- Salary data is incomplete and provider-specific. Jooble salary text is parsed heuristically, ambiguous amounts are discarded, hourly rates are annualised, and no foreign-exchange conversion is performed. Monthly figures can still be misclassified.
- Gemini can return transient errors (a live run encountered a 503); structured calls retry the primary model and then use a fallback model. Job API requests retry network, rate-limit and server errors. If model tool selection fails, the graph falls back to searching the planned titles directly.
- `MemorySaver` is in-memory, so a paused run cannot survive a server restart. Offline tests use fake LLM/API responses and verify graph logic; they are not a substitute for live market evidence.

## What I would improve next

I would add a second human checkpoint so a recruiter can approve or edit the search plan before API calls; replace title-word matching with semantic relevance scoring and validate a sample of matched postings; improve salary-period normalisation and optional FX conversion; and fetch fuller job descriptions for stronger skill extraction. For production use, I would add parallel batch analysis with LangGraph `Send`, persistent checkpointing (for example, SQLite or Postgres), saved user preferences through a LangGraph Store, and deploy the Streamlit interface.

## Live CLI exercise (12 December 2026)

The two assessment flows were exercised against the configured live jobs API and Gemini. The clear “Data Analyst, Bangalore” request skipped clarification and produced five analysed postings after two search expansions; no usable salary disclosures were found, so the brief marked the evidence Low confidence. The ambiguous “Engineer, Texas” request paused, collected “software” and “Houston”, resumed as “Software Engineer, Houston, TX”, and analysed 35 postings from 24 employers; 12 disclosed usable pay, with a reported median of USD 169,250/year and middle-50% range of USD 123,850–190,269. These are dated run snapshots, not guaranteed current market estimates. The Bangalore postings should be manually reviewed for role relevance because the simple title filter can admit adjacent analyst roles.

**Reproduction:** See [`samples/README.md`](../samples/README.md) for commands and checks. Review the actual posting URLs and generated sample files before submission.
