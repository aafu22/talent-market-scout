# Talent Market Scout — Technical Design

**Joveo AI Enablement Intern assessment** · Python · LangGraph · LangChain · Gemini · Jooble

## Architecture and state

The agent is a LangGraph `StateGraph` with nine nodes: `intake`, `assess`, `clarify`, `plan`, `fetch`, `broaden`, `analyse`, `write_brief`, and `no_data`. The typed `ScoutState` records the request and resolved role/location, search plan, clarification Q&A, retry level, postings, analysis results, warnings, assumptions and final brief. Growing audit lists use `operator.add` reducers to preserve run history.

Conditional routes keep decisions in the graph: `route_clarity` decides whether to ask questions; `route_enough` decides whether to analyse, broaden (maximum two retries), or return a no-data response. The jobs API is a LangChain `@tool` (`search_jobs`) bound to Gemini with `bind_tools`. Gemini selects title queries; the graph controls location, country and date window. Jooble is the jobs data provider.

The design principle is **numbers from code, narrative from the model**. Python de-duplicates postings and calculates counts, recency, employers and salary statistics. Gemini extracts skills in batches of up to 100; code merges aliases such as “Postgres” and “PostgreSQL” and counts each skill once per posting. Gemini writes the summary and outlook from computed facts. Pydantic validates model responses and the final `MarketBrief`, rendered as JSON and Markdown.

## Human-in-the-loop

The `assess` node checks whether role and location are specific enough. For “Engineer, Texas”, `clarify` calls LangGraph `interrupt()` with one to three questions. `MemorySaver` checkpoints the paused state; the CLI and Streamlit UI resume the **same thread** with `Command(resume=answers)`. Answers are appended to `qa_log`, then the graph reassesses the request. Clarification is capped at two rounds; any remaining ambiguity is recorded as an assumption.

## Failure modes and limitations

- The brief measures job-posting demand, not candidate supply; hiring outlook is a demand-side judgement.
- Jooble provides snippets and last-updated dates. Title-overlap matching can include adjacent roles or miss unusual titles.
- Salary data is incomplete and parsed heuristically; ambiguous amounts are dropped, hourly pay is annualised, monthly amounts can be misclassified, and no FX conversion is performed.
- Gemini and jobs APIs can time out or rate-limit. Structured LLM calls retry the primary model and then use a fallback; jobs requests retry transient failures. If tool selection fails, planned titles are searched directly.
- `MemorySaver` is in-memory, so paused runs do not survive a server restart. Offline tests use fake LLM/API responses and validate logic, not market data.

## What I would improve next

I would add recruiter approval of the search plan, semantic relevance scoring, stronger salary normalisation, fuller job descriptions, parallel analysis with LangGraph `Send`, persistent checkpointing, long-term user preferences, and richer run persistence and monitoring for the deployed Streamlit UI.

## Live CLI exercise — 12 December 2026

Both flows ran against the configured jobs API and Gemini. “Data Analyst, Bangalore” skipped clarification and returned five postings after two search expansions, with no usable salary disclosures (Low confidence). “Engineer, Texas” paused, collected “software” and “Houston”, resumed as “Software Engineer, Houston, TX”, and analysed 35 postings from 24 employers. Twelve disclosed pay: median USD 169,250/year; middle-50% range USD 123,850–190,269. These are dated snapshots, not current-market guarantees. Bangalore matches need manual relevance review because the title filter can include adjacent analyst roles.

**Reproduction:** See [`samples/README.md`](../samples/README.md); verify posting links and generated files before submission.
