"""Streamlit UI: streamlit run app.py"""
import json
import os
import uuid

import streamlit as st

# Streamlit Community Cloud stores credentials in st.secrets. The CLI/local
# workflow still reads environment variables and .env through scout.config.
try:
    _streamlit_secrets = st.secrets
except Exception:
    _streamlit_secrets = {}

for _key in (
    "GOOGLE_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_FALLBACK_MODEL",
    "JOBS_PROVIDER",
    "JOOBLE_API_KEY",
    "ADZUNA_APP_ID",
    "ADZUNA_APP_KEY",
):
    if not os.getenv(_key) and _key in _streamlit_secrets:
        os.environ[_key] = str(_streamlit_secrets[_key])

from langgraph.types import Command

from scout import config
from scout.graph import build_graph, pending_questions

st.set_page_config(page_title="Talent Market Scout", page_icon="", layout="centered")


@st.cache_resource
def get_graph():
    """One graph + one MemorySaver for the whole server, so a paused run survives Streamlit reruns."""
    return build_graph()


graph = get_graph()
ss = st.session_state
ss.setdefault("phase", "form")       # form -> clarify -> done
ss.setdefault("thread_id", None)
ss.setdefault("questions", [])
ss.setdefault("result", {})


def drive(graph_input):
    """Run (or resume) the graph, then decide whether it paused or finished."""
    cfg = {"configurable": {"thread_id": ss.thread_id}}
    with st.spinner("The agent is working (this can take up to a minute)..."):
        try:
            graph.invoke(graph_input, cfg)
        except Exception as exc:  # last-resort guard so the UI never shows a stack trace
            ss.result = {"fatal_error": f"Unexpected error: {exc}"}
            ss.phase = "done"
            return
    qs = pending_questions(graph, cfg)
    if qs:
        ss.phase, ss.questions = "clarify", qs
    else:
        ss.phase, ss.result = "done", graph.get_state(cfg).values


st.title("Talent Market Scout")
st.caption("Enter a hiring request and get an evidence-backed market brief.")

missing = config.missing_credentials()
if missing:
    st.error(
        "Missing configuration: " + ", ".join(missing)
        + ". Add the keys to Streamlit app Secrets (deployed app) or your local .env file, then restart."
    )

if ss.phase == "form":
    with st.form("request"):
        role = st.text_input("Role *", placeholder="e.g. Data Analyst")
        location = st.text_input("Location *", placeholder="e.g. Bangalore")
        c1, c2, c3 = st.columns(3)
        seniority = c1.selectbox("Seniority", ["", "Junior", "Mid", "Senior", "Lead"])
        work_mode = c2.selectbox("Work mode", ["", "On-site", "Remote", "Hybrid"])
        currency = c3.text_input("Currency", placeholder="e.g. INR")
        target = st.slider("Target postings", 50, 400, config.DEFAULT_TARGET, step=50,
                           help="More than 200 postings are analysed in batches.")
        go = st.form_submit_button("Build market brief", type="primary", disabled=bool(missing))
    if go:
        if not role.strip() or not location.strip():
            st.warning("Please enter both a role and a location.")
        else:
            ss.thread_id = str(uuid.uuid4())
            drive({"request": {"role": role, "location": location, "seniority": seniority,
                               "work_mode": work_mode, "currency": currency, "target_postings": target}})
            st.rerun()

elif ss.phase == "clarify":
    st.info("The agent paused because your request is ambiguous. Please answer so it can continue.")
    with st.form("clarify"):
        answers = [st.text_input(q, key=f"ans_{i}") for i, q in enumerate(ss.questions)]
        sent = st.form_submit_button("Continue", type="primary")
    if sent:
        drive(Command(resume=answers))      # resumes the same checkpointed thread
        st.rerun()

else:
    r = ss.result
    if r.get("fatal_error"):
        st.error(r["fatal_error"])
    elif r.get("final_message"):
        st.warning(r["final_message"])
        if r.get("fetch_errors"):
            st.write("API errors:", r["fetch_errors"])
    else:
        tab_md, tab_json = st.tabs(["Brief", "JSON"])
        tab_md.markdown(r["markdown"])
        tab_md.download_button("Download Markdown", r["markdown"], "brief.md", "text/markdown")
        text = json.dumps(r["brief"], indent=2)
        tab_json.json(r["brief"])
        tab_json.download_button("Download JSON", text, "brief.json", "application/json")
    if st.button("Start a new request"):
        ss.phase, ss.thread_id, ss.questions, ss.result = "form", None, [], {}
        st.rerun()
