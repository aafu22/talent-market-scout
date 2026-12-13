# LangGraph Architecture

This is the simple view of how Talent Market Scout works.

## How the agent flows

```mermaid
flowchart TD
    A([Start]) --> B["Get hiring request"]
    B --> C{"Request clear?"}
    C -->|"No"| D["Ask questions and pause"]
    D -->|"User answers - resume"| C
    C -->|"Yes"| E["Plan job search"]
    E --> F["Fetch jobs from Jooble"]
    F --> G{"Enough job postings?"}
    G -->|"No - retry available"| H["Broaden the search"]
    H --> F
    G -->|"Yes or retries used up"| I["Analyze jobs"]
    G -->|"No results after retries"| J["Show no-results message"]
    I --> K["Create market brief"]
    K --> L([End])
    J --> L
```

## Explain it in simple words

1. **Get the request:** The user enters a job role and location.
2. **Check clarity:** If something is vague, the agent asks questions and pauses. It resumes after the user answers.
3. **Search for jobs:** The agent plans the search and fetches real postings from Jooble.
4. **Check the results:** If there are too few postings, it broadens the search and retries up to two times.
5. **Analyze and write:** It calculates market statistics, extracts skills, and creates the final brief in JSON and Markdown.

## Where this happens in the code

| Step | Code |
|---|---|
| Request and graph state | `ScoutState` in [`scout/graph.py`](../scout/graph.py) |
| Clarity check and pause | `assess`, `clarify`, and `route_clarity` in [`scout/graph.py`](../scout/graph.py) |
| Search planning and job fetching | `plan_search` and `fetch_postings` in [`scout/graph.py`](../scout/graph.py) |
| Jooble API tool | `search_jobs` in [`scout/tools.py`](../scout/tools.py) |
| Retry decision | `route_enough` and `broaden` in [`scout/graph.py`](../scout/graph.py) |
| Analysis and final brief | `analyse` and `write_brief` in [`scout/graph.py`](../scout/graph.py) |

The graph keeps the workflow and routing decisions explicit. `ScoutState` carries the request, clarification answers, search results, analysis, and final output between nodes.
