# Talent Market Scout — Technical Write-up

**Joveo AI Enablement Intern Assessment**  
Built with Python, LangGraph, LangChain, Google Gemini and the Jooble Jobs API.

## 1. How the agent works

Talent Market Scout helps a recruiter understand the job market for a role in a particular location. The recruiter enters a job title and location, and the agent creates a short report using real job postings.

I built the workflow with **LangGraph StateGraph**. You can think of it as a flowchart: each box does one job, and the graph decides which box should run next.

The graph has these nodes:

- **intake** — receives the role and location and checks that the API keys are configured.
- **assess** — checks whether the request is clear enough to search.
- **clarify** — asks the user questions and pauses when details are missing.
- **plan** — prepares job-title variations and the search location.
- **fetch** — uses the Jooble search tool to collect job postings.
- **broaden** — widens the search when too few relevant postings are found. It can retry up to two times.
- **analyse** — calculates market statistics and extracts skills.
- **write_brief** — creates the final report.
- **no_data** — explains when no relevant postings are found after the retries.

The information passed between these steps is stored in a typed object called `ScoutState`. It keeps the original request, answers to questions, search details, job postings, results and final report.

For job searches, I created a LangChain `@tool` called `search_jobs` and made it available to Gemini using tool binding. Gemini chooses the job-title searches, while the application controls the location and search limits.

**An important design choice:** Python calculates figures such as job counts, salary statistics, employers and skill frequencies. Gemini helps interpret the job descriptions, extract skills and write the summary. Pydantic models check that the structured results follow the expected format.

## 2. How the agent asks questions and resumes

A request like “Data Analyst, Bangalore” is specific enough, so the agent can start searching directly.

A request like “Engineer, Texas” is unclear: the recruiter may mean software, civil or mechanical engineering, and may have a particular city in mind. The `assess` node sends this request to `clarify`.

The `clarify` node uses LangGraph's `interrupt()` to pause and show questions to the user. The state is saved with a `MemorySaver` checkpointer. When the user answers, the app resumes the same conversation using `Command(resume=answers)` and the same thread ID. The agent then checks the updated request and continues.

## 3. Limitations and possible errors

- The report shows job-posting demand, not how many suitable candidates are available. The hiring outlook is therefore an estimate based on demand signals.
- Some Jooble descriptions are short or incomplete. The title-matching step can also include related roles or miss unusual job titles.
- Not every posting includes salary. Salary text can be unclear, and the application may misread some monthly amounts. It does not convert currencies.
- Gemini and the jobs API can fail or return incomplete data. The application retries structured AI calls, can use a fallback model, and uses keyword matching if AI skill extraction fails.
- The checkpointer stores paused sessions in memory. A server restart can therefore lose a session that was waiting for an answer.

## 4. Sample results and what I would improve

The clear sample, **Data Analyst in Bangalore**, went straight to search and analysed **4 postings from 3 employers**. None had usable salary information, so the report does not recommend a salary band. Some results are related analyst roles, so this sample should be treated cautiously.

The ambiguous sample, **Engineer in Texas**, asked two questions. The user answered **Software** and **Houston**, and the agent continued with **Software Engineer in Houston, TX**. It analysed **91 postings from 60 employers**. Of these, 34 included usable pay; the median was **USD 152,600 per year**, and the middle 50% ranged from **USD 123,256 to USD 194,019**. These figures describe the saved sample run, not a live or guaranteed market estimate.

With more time, I would improve job-title matching, make salary parsing more reliable, let recruiters review the search plan before fetching jobs, and save paused sessions in persistent storage.
