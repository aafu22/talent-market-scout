# Talent Market Scout — Technical Write-up

**Joveo AI Enablement Intern Assessment** · Python · LangGraph · LangChain · Gemini · Jooble

## 1. How the agent works

Talent Market Scout helps a recruiter understand the job market for a role and location. It searches real job postings and creates a market brief.

I used a **LangGraph StateGraph**, which works like a flowchart. Each node has one task: `intake` receives the request; `assess` checks if it is clear; `clarify` asks questions when needed; `plan` prepares the search; `fetch` gets jobs from Jooble; `broaden` widens a search with too few results; `analyse` studies the postings; `write_brief` creates the report; and `no_data` handles searches with no results.

The graph passes information between nodes using a typed state called `ScoutState`. It stores the request, answers, search plan, job postings, analysis and final report.

I exposed the Jooble API as a LangChain `@tool` named `search_jobs` and connected it to Gemini. Gemini chooses job-title searches; the application controls the location and search limits. **Python calculates the numbers** (job counts, salaries, employers and skill frequencies). Gemini extracts skills and writes the summary. Pydantic checks that the structured output follows the required format.

## 2. How clarification works

For a clear request, such as “Data Analyst, Bangalore”, the agent goes straight to the search.

For an unclear request, such as “Engineer, Texas”, the `assess` node sends it to `clarify`. This node uses LangGraph's `interrupt()` to pause and show questions to the user. A `MemorySaver` checkpointer saves the paused state. After the user answers, the app resumes the same thread with `Command(resume=answers)`. The agent checks the updated request and continues.

## 3. Limitations

- The brief measures job-posting demand, not candidate availability, so the hiring outlook is based only on demand signals.
- Job descriptions from Jooble can be short. Title matching may include related roles or miss unusual titles.
- Salary information is often missing or unclear. Some salary periods may be misread, and the app does not convert currencies.
- Gemini or the jobs API can fail or return incomplete data. The app retries AI calls, can use a fallback model, and uses keyword matching if AI skill extraction fails.
- `MemorySaver` stores paused sessions in memory. A server restart can lose a session waiting for an answer.

## 4. Sample runs and next steps

The clear sample, **Data Analyst in Bangalore**, analysed **4 postings from 3 employers** without asking questions. None had usable salary data, so no salary band was suggested. Some results are related analyst roles, so this sample should be treated cautiously.

The ambiguous sample, **Engineer in Texas**, asked two questions. The user answered **Software** and **Houston**, and the agent continued as **Software Engineer in Houston, TX**. It analysed **91 postings from 60 employers**; 34 disclosed pay. The median was **USD 152,600 per year**, and the middle 50% ranged from **USD 123,256 to USD 194,019**. These are figures from the saved sample run, not a live market guarantee.

With more time, I would improve title matching and salary parsing, let recruiters review the search plan, and save paused sessions in persistent storage.
