# 2-3 minute demo script

1. **(0:00) Graph.** Open `scout/graph.py`, show `ScoutState` and `build_graph()`. Say: two routing decisions are
   conditional edges; numbers are computed in `analysis.py`, the LLM only judges, plans, extracts skills and writes.
2. **(0:40) Pause.** `streamlit run app.py`, enter "Engineer" + "Texas". Show the questions, point at `clarify()` and
   `interrupt()`, answer ("Software engineer", "Houston"). Explain `Command(resume=...)` + `MemorySaver` + `thread_id`.
3. **(1:30) Tool calling.** In `fetch_postings` show `bind_tools`; the model picks the `what` per title. Mention
   de-duplication, rate-limit retry in `tools.py`, and broadening (max 2) via `route_enough`.
4. **(2:00) Brief.** Show a finished brief: confidence tags, evidence counts, salary median + middle 50%, disclosure %,
   run notes. Click a sample posting link to prove traceability.
5. **(2:40) Honesty.** One line on limitations (demand-only outlook, truncated descriptions, no FX).
Record with Loom or an unlisted YouTube video and paste the link in your submission.
