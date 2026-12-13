# Talent Market Scout — Technical Write-up

**Joveo AI Enablement Intern Assessment** · Python · LangGraph · LangChain · Gemini · Jooble

## 1. How the agent works

Talent Market Scout helps a recruiter understand the job market for a role and location. It searches real job postings and creates a market brief.

I used a **LangGraph StateGraph**, which works like a flowchart. Each node has one task: `intake` receives the request; `assess` checks if it is clear; `clarify` asks questions; `plan` prepares the search; `fetch` gets Jooble jobs; `broaden` widens a search with too few results; `analyse` studies the postings; `write_brief` creates the report; and `no_data` handles searches with no results.

The nodes share information through a typed state called `ScoutState`. It stores the request, answers, search plan, job postings, analysis and final report.

I made the Jooble API a LangChain `@tool` called `search_jobs` and connected it to Gemini. Gemini chooses job-title searches, while the app controls the location and search limits. **Python calculates the numbers** (job counts, salaries, employers and skill frequencies); Gemini extracts skills and writes the summary. Pydantic checks the structure of the final output.

## 2. How clarification works

A clear request, such as “Data Analyst, Bangalore”, goes straight to search. For an unclear request like “Engineer, Texas”, `assess` routes to `clarify`. This node uses LangGraph's `interrupt()` to pause and ask the user questions.

The `MemorySaver` checkpointer saves the paused state. After the user answers, the app resumes the same thread with `Command(resume=answers)`. The agent checks the updated request and continues.

## 3. Limitations

- The brief measures job-posting demand, not candidate availability. The hiring outlook is based only on demand signals.
- Jooble descriptions can be short, and title matching may include related roles or miss unusual ones.
- Salary details are often missing or unclear. Some salary periods may be misread, and currencies are not converted.
- Gemini or the jobs API can fail. The app retries AI calls, can use a fallback model, and uses keyword matching if AI skill extraction fails.
- `MemorySaver` stores paused sessions in memory, so a server restart can lose a session waiting for an answer.

## 4. Sample runs and next steps

The clear sample, **Data Analyst in Bangalore**, analysed **4 postings from 3 employers** without asking questions. None had usable salary data, so no salary band was suggested. Some results are related analyst roles, so this sample should be treated cautiously.

The ambiguous sample, **Engineer in Texas**, asked two questions. The user answered **Software** and **Houston**. The agent resumed as **Software Engineer in Houston, TX** and analysed **91 postings from 60 employers**. Of these, 34 disclosed pay: median **USD 152,600/year**, with a middle-50% range of **USD 123,256–194,019**. These figures describe the saved sample run, not a live market guarantee.

With more time, I would improve title matching and salary parsing, let recruiters review the search plan, and save paused sessions in persistent storage.
