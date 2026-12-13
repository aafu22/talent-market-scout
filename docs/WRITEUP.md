# Talent Market Scout — Technical Design

**Joveo AI Enablement Intern assessment** · Python · LangGraph · LangChain · Gemini · Jooble

## Architecture and state

Talent Market Scout is a LangGraph `StateGraph` with nine nodes: `intake`, `assess`, `clarify`, `plan`, `fetch`, `broaden`, `analyse`, `write_brief`, and `no_data`. Its typed `ScoutState` carries the hiring request, resolved role and location, clarification history, search plan, retry count, postings, analysis, warnings, and final brief. Conditional edges keep the two main decisions explicit: whether to clarify, and whether there are enough postings to analyse or the search should broaden.

The Jooble jobs API is exposed as a LangChain `@tool` and bound to Gemini with `bind_tools`. Gemini selects job-title queries; the graph controls the location and search window. Python de-duplicates postings and calculates counts, recency, employers, salaries, and skill frequencies. Gemini extracts skills and writes the narrative. Pydantic validates structured outputs and the final `MarketBrief`. The guiding principle is **numbers from code, narrative from the model**.

## Human-in-the-loop

The `assess` node checks whether the role and location are specific enough. For an ambiguous request such as “Engineer, Texas”, `clarify` calls LangGraph `interrupt()` and pauses with targeted questions. `MemorySaver` checkpoints the state; the app or CLI resumes the same thread using `Command(resume=answers)`. The answers are added to the state and the graph reassesses the request. Clarification is bounded to two rounds.

## Failure modes and limitations

- The brief measures job-posting demand, not candidate supply; the hiring outlook is therefore a demand-side judgement.
- Jooble descriptions can be short, and title matching can include adjacent roles or miss unusual titles.
- Salary data is incomplete and parsed heuristically. Ambiguous amounts are dropped, hourly pay is annualised, monthly amounts can be misclassified, and no FX conversion is performed.
- Gemini or API calls can time out or be rate-limited. The code retries structured LLM calls, uses a fallback model, and falls back to keyword skill extraction when needed.
- `MemorySaver` is in-memory, so paused runs do not survive a server restart.

## Sample runs and next steps

The committed clear sample, “Data Analyst, Bangalore”, proceeds without clarification and analyses **4 postings** from 3 employers; none has usable salary data, so the brief gives no salary band and marks the evidence Low confidence. The ambiguous sample, “Engineer, Texas”, asks two questions, receives “Software” and “Houston”, and resumes as “Software Engineer, Houston, TX”. It analyses **91 postings** from 60 employers; 34 disclose pay, with a median of **USD 152,600/year** and a middle-50% range of **USD 123,256–194,019**. These are snapshots from the saved runs, not guarantees about the current market. The Bangalore sample includes adjacent analyst titles and should be interpreted cautiously.

With more time, I would add recruiter approval of the search plan, semantic relevance scoring, stronger salary normalisation, fuller job descriptions, parallel analysis with LangGraph `Send`, persistent checkpointing, and better run monitoring.
