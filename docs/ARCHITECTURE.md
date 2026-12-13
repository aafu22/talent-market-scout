# LangGraph Architecture

This diagram reflects the graph assembled in `scout/graph.py`. GitHub renders the Mermaid diagram below directly.

## Node and routing diagram

```mermaid
flowchart TD
    START([START]) --> intake["intake<br/>Normalize request<br/>Check API credentials"]

    intake -->|Missing credentials| END([END])
    intake -->|Ready| assess["assess<br/>Deterministic ambiguity checks<br/>+ Gemini structured assessment"]

    assess --> clarity{"Request clear?"}
    clarity -->|No, clarification rounds remain| clarify["clarify<br/>interrupt() pauses for 1–3 answers"]
    clarify --> resume["Resume same thread<br/>Command(resume=answers)"]
    resume --> assess
    clarity -->|Yes, or pause limit reached| plan["plan_search<br/>Create structured SearchPlan"]

    plan --> fetch["fetch_postings<br/>Gemini tool-calls search_jobs (@tool)<br/>Jooble results, deduplication, relevance filter"]

    fetch --> fetch_check{"Fetch result / posting count"}
    fetch_check -->|Fatal API error| END
    fetch_check -->|Continue| enough{"Enough relevant postings?"}

    enough -->|Yes| analyse["analyse<br/>Compute metrics in Python<br/>Extract skills in batches with fallback"]
    enough -->|"No - retries remain, up to 2"| broaden["broaden<br/>Expand titles and date window<br/>Then widen location on retry 2"]
    broaden --> fetch
    enough -->|Retries exhausted, some postings| analyse
    enough -->|No postings after retries| no_data["no_data<br/>Return clear no-results message"]

    analyse --> write["write_brief<br/>Validate Pydantic MarketBrief<br/>Render JSON + Markdown"]
    write --> END
    no_data --> END
```

## Typed graph state

`ScoutState` is a `TypedDict` declared in `scout/graph.py`. It carries the request and its interpretation, clarification history, search plan and retry counter, fetched postings, computed market statistics, extracted skills, warnings and errors, and the final brief in JSON/Markdown form.

Some list fields use LangGraph reducers (for example, `qa_log`, `assumptions`, `warnings`, `queries_run`, and `fetch_errors`) so updates from graph nodes are appended to the existing state.

## Key design decisions

- **Clarify before searching:** `assess` routes unclear requests to `clarify`. The `clarify` node calls `interrupt()`; the UI/CLI resumes with `Command(resume=...)` using the same thread ID and the `MemorySaver` checkpointer.
- **Keep routing explicit and bounded:** `route_clarity` chooses whether to clarify or plan. `route_enough` checks fatal errors, the minimum posting threshold, and the maximum of two broadening retries.
- **Use a real jobs tool:** `search_jobs` in `scout/tools.py` is a LangChain `@tool` for Jooble. The model chooses title queries; the graph enforces the planned location, country, and date window.
- **Separate calculations from language generation:** demand, recency, employer counts, salary statistics, and skill frequency aggregation are computed in Python. Gemini extracts skills and drafts narrative text; Pydantic schemas validate structured outputs.
- **Fail visibly:** the graph ends with a clear error when credentials or the jobs API fail fatally, and produces a no-results message if broadening still finds no postings.

## Code map

- [`ScoutState`, nodes, routing functions, and graph assembly](../scout/graph.py)
- [Jooble `search_jobs` tool](../scout/tools.py)
- [Pydantic output schemas](../scout/schemas.py)
- [Deterministic market calculations](../scout/analysis.py)
- [Streamlit pause/resume handling](../app.py)
