# LangGraph Architecture

This diagram uses the **actual nodes from `scout/graph.py`**, with plain-English descriptions so the workflow is easy to explain.

## Agent workflow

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

## What each node does

| Graph node | In simple words |
|---|---|
| `intake` | Receives the hiring request, cleans the input, and checks that API keys are configured. |
| `assess` | Checks whether the job role and location are specific enough. |
| `clarify` | Pauses the agent and asks the user for missing details. |
| `plan_search` | Decides which job titles and location to search. |
| `fetch_postings` | Calls the Jooble jobs tool and collects matching postings. |
| `broaden` | Makes the search wider when too few relevant jobs are found; it can retry up to two times. |
| `analyse` | Calculates market statistics and extracts skills from the postings. |
| `write_brief` | Creates the final validated market brief in JSON and Markdown. |
| `no_data` | Explains that no relevant jobs were found after the retries. |

## Easy interview explanation

"The graph starts by receiving the role and location. It checks whether the request is clear. If not, it pauses and asks the user questions, then continues after the answers. Next, it plans the search and fetches jobs from Jooble. If there are too few relevant jobs, it broadens the search and retries up to two times. Finally, it analyzes the postings and creates the market brief."

## Where to find the implementation

- [Graph state, nodes, routing and graph assembly](../scout/graph.py)
- [Jooble jobs tool](../scout/tools.py)
- [Pydantic output schemas](../scout/schemas.py)
- [Market calculations](../scout/analysis.py)
