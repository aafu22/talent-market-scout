"""The LangGraph agent: typed state, nodes, routing functions and graph assembly.

    START -> intake -> assess --(unclear)--> clarify [interrupt] --> assess ...
                          \\--(clear)--> plan -> fetch --(enough)--> analyse -> write_brief -> END
                                                    \\--(too few, retries left)--> broaden -> fetch
                                                    \\--(zero after retries)--> no_data -> END
"""
import math
import operator
from typing import Annotated, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from . import analysis, config, llm
from .render import to_markdown
from .schemas import (BatchSkills, BriefNarrative, HiringOutlook, Insight, MarketBrief,
                      Recommendations, RequestAssessment, RunNotes, SalaryBand, SearchPlan)
from .tools import VALID_COUNTRIES, search_jobs


# ----------------------------------------------------------------- state
class ScoutState(TypedDict, total=False):
    request: dict            # what the user typed: role, location, seniority, work_mode, currency, target_postings
    resolved: dict           # the agent's interpretation: role, location, country_code, seniority
    is_clear: bool           # result of the latest clarity check
    questions: list[str]     # pending clarifying questions (shown at the pause)
    clarify_rounds: int      # how many pauses have happened (bounded)
    qa_log: Annotated[list[dict], operator.add]       # every {question, answer} pair, appended over time
    assumptions: Annotated[list[str], operator.add]   # assumptions made along the way
    warnings: Annotated[list[str], operator.add]      # things the reader of the brief should know
    search_plan: dict        # SearchPlan as a dict
    broaden_level: int       # 0 = first search, 1-2 = broadened retries
    queries_run: Annotated[list[str], operator.add]   # audit trail of API queries
    fetch_errors: Annotated[list[str], operator.add]  # API errors (rate limits, timeouts)
    postings: list[dict]     # de-duplicated, relevant postings
    postings_fetched: int    # distinct postings before the relevance filter
    market_total: int        # total matches Jooble reports (largest single query)
    stats: dict              # computed numbers (demand, recency, employers, salary)
    skill_counts: list[dict] # skills counted once per posting
    skill_method: str        # how skills were extracted
    brief: dict              # final MarketBrief as a dict
    markdown: str            # final brief as Markdown
    fatal_error: str         # stops the run with a clear message (e.g. missing credentials)
    final_message: str       # explanation when no brief could be produced


COUNTRY_HINTS = {"india": "in", "bangalore": "in", "bengaluru": "in", "mumbai": "in", "delhi": "in",
                 "hyderabad": "in", "pune": "in", "chennai": "in", "uk": "gb", "london": "gb",
                 "canada": "ca", "toronto": "ca", "australia": "au", "sydney": "au", "texas": "us"}

# Generic role labels and US state-only locations need clarification for the assessment flow.
_GENERIC_ROLE_QUESTIONS = {
    "engineer": "Which type of engineer do you mean (for example, software, civil, or mechanical)?",
    "developer": "What type of developer are you looking for (for example, frontend, backend, or full-stack)?",
    "manager": "What kind of manager role do you mean?",
    "analyst": "Which type of analyst do you mean (for example, data, business, or financial)?",
    "designer": "Which kind of designer role do you mean (for example, product, UX/UI, or graphic)?",
}
_US_STATE_ABBREVIATIONS = {
    "al": "Alabama", "ak": "Alaska", "az": "Arizona", "ar": "Arkansas", "ca": "California",
    "co": "Colorado", "ct": "Connecticut", "de": "Delaware", "fl": "Florida", "ga": "Georgia",
    "hi": "Hawaii", "id": "Idaho", "il": "Illinois", "in": "Indiana", "ia": "Iowa",
    "ks": "Kansas", "ky": "Kentucky", "la": "Louisiana", "me": "Maine", "md": "Maryland",
    "ma": "Massachusetts", "mi": "Michigan", "mn": "Minnesota", "ms": "Mississippi", "mo": "Missouri",
    "mt": "Montana", "ne": "Nebraska", "nv": "Nevada", "nh": "New Hampshire", "nj": "New Jersey",
    "nm": "New Mexico", "ny": "New York", "nc": "North Carolina", "nd": "North Dakota", "oh": "Ohio",
    "ok": "Oklahoma", "or": "Oregon", "pa": "Pennsylvania", "ri": "Rhode Island", "sc": "South Carolina",
    "sd": "South Dakota", "tn": "Tennessee", "tx": "Texas", "ut": "Utah", "vt": "Vermont",
    "va": "Virginia", "wa": "Washington", "wv": "West Virginia", "wi": "Wisconsin", "wy": "Wyoming",
}
_US_STATE_NAMES = set(_US_STATE_ABBREVIATIONS.values())


def _required_clarifications(req: dict, qa: list[dict]) -> list[str]:
    """Apply deterministic guards for obviously broad role/location inputs.

    Once the user has answered a clarification, let the LLM reassess the refined request.
    """
    if qa:
        return []
    role = str(req.get("role", "")).strip().casefold()
    location = str(req.get("location", "")).strip().casefold()
    questions = []

    role_question = _GENERIC_ROLE_QUESTIONS.get(role)
    if role_question:
        questions.append(role_question)

    # Treat a state-only location (optionally followed by the country) as broad.
    for suffix in (", united states", ", usa", ", us"):
        if location.endswith(suffix):
            location = location[:-len(suffix)].strip()
            break
    state_name = _US_STATE_ABBREVIATIONS.get(location, location.title())
    if state_name in _US_STATE_NAMES:
        questions.append(
            f"Do you mean a particular city or metro area in {state_name}, or should I search statewide?"
        )
    return questions[:3]


# ----------------------------------------------------------------- nodes
def intake(state: ScoutState) -> dict:
    """Normalise the request and stop early if API credentials are missing."""
    req = {k: (v.strip() if isinstance(v, str) else v) for k, v in state["request"].items()}
    missing = config.missing_credentials()
    if missing:
        return {"fatal_error": "Missing configuration: " + ", ".join(missing) +
                ". Copy .env.example to .env and fill in your keys."}
    return {"request": req, "clarify_rounds": 0, "broaden_level": 0, "postings": []}


def _heuristic_assessment(req: dict) -> RequestAssessment:
    """Used only when the LLM is unavailable."""
    loc = req.get("location", "")
    country = next((c for k, c in COUNTRY_HINTS.items() if k in loc.lower()), "us")
    clear = len(req.get("role", "").split()) >= 2 and bool(loc)
    return RequestAssessment(
        is_clear=clear, questions=[] if clear else ["Which specific job title do you mean, and in which city or country?"],
        role=req.get("role", ""), location=loc, country_code=country, seniority=req.get("seniority", ""),
        assumptions=["LLM unavailable: used a simple rule-based request check"])


def assess(state: ScoutState) -> dict:
    """LLM decides whether the request is clear and resolves role/location using any answers so far."""
    req, qa = state["request"], state.get("qa_log", [])

    # Do not let model variability skip the assessment's clear ambiguous example.
    # These guards run only before any clarification answers have been supplied.
    required_questions = _required_clarifications(req, qa)
    if required_questions:
        loc = str(req.get("location", "")).strip()
        country = next((code for hint, code in COUNTRY_HINTS.items() if hint in loc.lower()), "us")
        return {
            "is_clear": False,
            "questions": required_questions,
            "resolved": {
                "role": str(req.get("role", "")).strip(),
                "location": loc,
                "country_code": country,
                "seniority": req.get("seniority", ""),
            },
            "assumptions": [],
        }

    system = (
        "You check hiring requests before a job-market search. Decide if the role and location are specific "
        "enough to search. A role is vague if it could mean very different professions (e.g. 'Engineer' = software, "
        "civil or mechanical; 'Manager', 'Developer' without a domain). A location is vague if it is a whole state/"
        "region where the user may mean one city, or if the country cannot be determined. Ask 1-3 short, targeted "
        "questions ONLY about things that change the search. If the user already answered, accept any reasonable "
        "answer (including 'anywhere' / 'statewide') and do NOT ask again; set is_clear=true. If answers were "
        "vague, make your best interpretation, set is_clear=true and list the assumption. "
        "Always fill role, location and country_code with your best interpretation.")
    human = f"Request: {req}\nClarifying Q&A so far: {qa or 'none'}"
    try:
        a = llm.structured(RequestAssessment, [SystemMessage(system), HumanMessage(human)])
    except llm.LLMError:
        a = _heuristic_assessment(req)
    country = a.country_code.lower() if a.country_code.lower() in VALID_COUNTRIES else "us"
    questions = [q for q in a.questions if q.strip()][:3]
    if not a.is_clear and not questions:
        questions = ["Could you give more detail about the role (domain/specialty) and location?"]
    update = {
        "is_clear": a.is_clear, "questions": questions,
        "resolved": {"role": a.role or req.get("role", ""), "location": a.location or req.get("location", ""),
                     "country_code": country, "seniority": a.seniority or req.get("seniority", "")},
        "assumptions": a.assumptions,
    }
    if country != a.country_code.lower():
        update["assumptions"] = a.assumptions + [f"Country code '{a.country_code}' unsupported; defaulted to 'us'"]
    return update


def clarify(state: ScoutState) -> dict:
    """HUMAN-IN-THE-LOOP. interrupt() pauses the graph and checkpoints the state. When the caller resumes
    with Command(resume=answers), execution restarts at the top of this node and interrupt() returns the
    answers. Nothing before interrupt() has side effects, so the restart is safe."""
    questions = state["questions"]
    rounds = state.get("clarify_rounds", 0)
    answers = interrupt({"questions": questions, "round": rounds + 1})
    if isinstance(answers, str):
        answers = [answers]
    answers = [str(a).strip() for a in (answers or [])]
    answers += [""] * (len(questions) - len(answers))
    return {"qa_log": [{"question": q, "answer": a} for q, a in zip(questions, answers)],
            "clarify_rounds": rounds + 1, "questions": []}


def plan_search(state: ScoutState) -> dict:
    res, req = state["resolved"], state["request"]
    extra = []
    if not state.get("is_clear"):
        extra.append(f"Request stayed vague after {state.get('clarify_rounds', 0)} round(s) of questions; "
                     f"proceeded with best interpretation: '{res['role']}' in '{res['location']}'.")
    system = ("You plan a job-posting search. Give 2-4 close title variants, 1-3 broader titles, the location, a "
              "wider fallback location (state or country; empty string = whole country), and max_days_old "
              "(30 is a good default). Titles must be realistic job titles used in ads.")
    human = f"Role: {res['role']}\nSeniority: {res['seniority'] or 'any'}\nLocation: {res['location']}\n" \
            f"Country code: {res['country_code']}\nWork mode: {req.get('work_mode') or 'any'}"
    try:
        p = llm.structured(SearchPlan, [SystemMessage(system), HumanMessage(human)])
        plan = p.model_dump()
    except llm.LLMError:
        base = res["role"]
        plan = {"title_variants": [base], "broader_titles": [base.split()[-1]] if " " in base else [],
                "location_query": res["location"], "broader_location": "", "country_code": res["country_code"],
                "max_days_old": 30}
        extra.append("LLM unavailable for planning: used a basic search plan")
    plan["country_code"] = res["country_code"]
    plan["title_variants"] = list(dict.fromkeys(t.strip() for t in plan["title_variants"] if t.strip()))[:4] or [res["role"]]
    plan["broader_titles"] = [t for t in dict.fromkeys(plan["broader_titles"]) if t.strip()][:3]
    plan["max_days_old"] = min(max(int(plan["max_days_old"]), 7), 90)
    return {"search_plan": plan, "assumptions": extra}


def search_spec(plan: dict, level: int) -> tuple[list[str], str, int]:
    """Deterministic broadening: level 1 adds broader titles + longer window, level 2 also widens location."""
    titles = list(plan["title_variants"])
    if level >= 1:
        titles += [t for t in plan["broader_titles"] if t not in titles]
    where = plan["broader_location"] if level >= 2 else plan["location_query"]
    return titles, where, min(plan["max_days_old"] * (1 + level), 180)


def fetch_postings(state: ScoutState) -> dict:
    """The model decides which tool calls to make (via bind_tools); we execute them, merge and de-duplicate."""
    plan, level = state["search_plan"], state.get("broaden_level", 0)
    titles, where, days = search_spec(plan, level)
    country = plan["country_code"]
    target = state["request"].get("target_postings") or config.DEFAULT_TARGET
    pages = max(1, min(3, math.ceil(target / config.PER_PAGE / len(titles))))
    system = ("You are a job-search agent with one tool, search_jobs. Call it once for EACH of the job titles "
              "listed by the user message, using the 'what' argument. Use the given location, country and days.")
    human = (f"Titles: {titles}\nLocation: '{where}' (empty = whole country)\nCountry: {country}\n"
             f"max_days_old: {days}\nmax_pages: {pages}")
    out: dict = {"warnings": [], "fetch_errors": [], "queries_run": []}
    try:
        calls = llm.tool_calls([SystemMessage(system), HumanMessage(human)], [search_jobs])
    except llm.LLMError:
        calls = []
    calls = [c for c in calls if c.get("name") == "search_jobs"]
    if not calls:
        out["warnings"].append("Model made no tool calls; searched every planned title directly.")
        calls = [{"args": {"what": t}} for t in titles]
    seen, new, market_total = set(), [], state.get("market_total", 0)
    for call in calls[:6]:
        what = str(call.get("args", {}).get("what") or titles[0]).strip()
        if what.lower() in seen:
            continue
        seen.add(what.lower())
        # The model chooses 'what'; location/country/window are enforced so retries behave predictably.
        res = search_jobs.invoke({"what": what, "where": where, "country": country,
                                  "max_days_old": days, "max_pages": pages})
        out["queries_run"].append(f"'{what}' in '{where or country}' (<= {days} days)")
        if res["error"]:
            out["fetch_errors"].append(f"'{what}': {res['error']}")
        if res["fatal"]:
            out["fatal_error"] = res["error"]
            return out
        new += res["postings"]
        market_total = max(market_total, res["total_count"])
    merged = analysis.dedupe(state.get("postings", []) + new)
    relevant = [p for p in merged if analysis.is_relevant(p["title"], titles)]
    out.update({"postings": relevant, "postings_fetched": len(merged), "market_total": market_total})
    return out


def broaden(state: ScoutState) -> dict:
    level = state.get("broaden_level", 0) + 1
    note = {1: "added broader job titles and doubled the date window",
            2: "widened the location and tripled the date window"}[level]
    return {"broaden_level": level, "warnings": [f"Too few postings, so the search was broadened (attempt {level + 1}): {note}."]}


def no_data(state: ScoutState) -> dict:
    return {"final_message": "No relevant job postings were found even after broadening the search twice. "
                             "Try a different job title, a larger location, or check the API errors in the run log.",
            "markdown": ""}


def analyse(state: ScoutState) -> dict:
    """Numbers come from code (analysis.py). The LLM only extracts skills, in batches, per posting."""
    postings = state["postings"]
    stats = analysis.compute_stats(postings, state["search_plan"]["country_code"], state.get("market_total", 0))
    per_posting: dict[int, set[str]] = {}
    llm_n = kw_n = batches = 0
    warnings = []
    system = ("Extract the skills, tools, technologies and certifications each job posting asks for. Use short "
              "canonical names (PostgreSQL not Postgres, JavaScript not JS). Return one item per posting id; "
              "skills may be empty. Only list skills the CANDIDATE must have or use; ignore buzzwords from the company description or product marketing. Do not invent skills that are not in the text.")
    for start in range(0, len(postings), config.BATCH_SIZE):
        chunk = postings[start:start + config.BATCH_SIZE]
        batches += 1
        text = "\n".join(f"[{start + i}] {p['title']} | {p['description'][:500]}" for i, p in enumerate(chunk))
        try:
            result = llm.structured(BatchSkills, [SystemMessage(system), HumanMessage(text)])
            for item in result.items:
                if start <= item.id < start + len(chunk):
                    per_posting[item.id] = set(item.skills)
        except llm.LLMError:
            warnings.append(f"Skill extraction by LLM failed for batch {batches}; used keyword matching instead.")
        for i, p in enumerate(chunk):                     # fill gaps with keyword matching
            if start + i not in per_posting:
                per_posting[start + i] = analysis.keyword_skills(p["title"] + " " + p["description"])
                kw_n += 1
            else:
                llm_n += 1
    return {"stats": stats, "skill_counts": analysis.count_skills(per_posting), "warnings": warnings,
            "skill_method": f"{llm_n} postings by Gemini, {kw_n} by keyword fallback, in {batches} batch(es) of up to {config.BATCH_SIZE}"}


def _insights(stats: dict, skills: list[dict], broadened: bool) -> list[Insight]:
    n, sal, rec = stats["postings_analysed"], stats["salary"], stats["recency"]
    out = []
    conf, why = analysis.confidence_for(n, broadened)
    pct30 = round(100 * rec["posted_last_30d"] / rec["with_date"]) if rec["with_date"] else 0
    out.append(Insight(statement=f"{n} relevant postings from {stats['distinct_employers']} employers; {pct30}% posted in the last 30 days"
                       f" (median age {rec['median_age_days']} days).", confidence=conf, evidence_count=n, confidence_reason=why))
    if stats["top_employers"]:
        top = ", ".join(f"{e['name']} ({e['postings']})" for e in stats["top_employers"][:3])
        out.append(Insight(statement=f"Top hiring employers: {top}.", confidence=conf, evidence_count=n, confidence_reason=why))
    d = sal["n_disclosed"]
    c2, w2 = analysis.confidence_for(n, broadened)
    out.append(Insight(statement=f"{sal['disclosure_pct']}% of postings disclose usable pay ({d} of {n}).",
                       confidence=c2, evidence_count=n, confidence_reason=w2))
    if d >= 3:
        c3, w3 = analysis.confidence_for(d, broadened, sal.get("spread"))
        out.append(Insight(statement=f"Median pay {sal['currency']} {sal['median']:,}/year; middle 50% {sal['p25']:,}-{sal['p75']:,}.",
                           confidence=c3, evidence_count=d, confidence_reason=w3))
    elif d > 0:
        out.append(Insight(statement=f"Only {d} posting(s) disclose pay (median {sal['currency']} {sal['median']:,}/year): directional only.",
                           confidence="Low", evidence_count=d, confidence_reason=f"{d} postings"))
    else:
        out.append(Insight(statement="No postings disclose usable pay, so no salary band can be given.",
                           confidence="Low", evidence_count=0, confidence_reason="0 postings with pay"))
    if skills:
        txt = ", ".join(f"{s['skill']} ({s['postings']})" for s in skills[:5])
        out.append(Insight(statement=f"Most requested skills (postings mentioning each): {txt}.",
                           confidence=conf, evidence_count=n, confidence_reason=why))
    return out


def write_brief(state: ScoutState) -> dict:
    stats, skills, res = state["stats"], state["skill_counts"], state["resolved"]
    level, n = state.get("broaden_level", 0), stats["postings_analysed"]
    warnings, assumptions = [], []
    if n < config.MIN_POSTINGS:
        warnings.append(f"Only {n} relevant postings were found (target {config.MIN_POSTINGS}+); treat findings as directional.")
    if state.get("fetch_errors"):
        warnings.append(f"{len(state['fetch_errors'])} API error(s) occurred during fetching; data may be incomplete.")
    if stats["salary"]["n_disclosed"] == 0:
        warnings.append("No usable salary data in the postings.")
    want = (state["request"].get("currency") or "").upper()
    if want and want != stats["salary"]["currency"]:
        assumptions.append(f"You asked for {want}, but pay is reported in the market's local currency "
                           f"({stats['salary']['currency']}); no FX conversion was applied.")
    assumptions.append("Pay uses the midpoint of each parsed Jooble salary range; hourly pay was annualised at "
                       "2,080 hours. Jooble salary text can be incomplete or ambiguous.")
    facts_stats = {k: v for k, v in stats.items() if k != "market_total_reported"}  # not an analysed count
    facts = {"role": res["role"], "location": res["location"], "stats": facts_stats, "top_skills": skills[:8],
             "search_was_broadened": level > 0, "target_postings": config.MIN_POSTINGS}
    system = ("You write a talent-market brief for a recruitment-marketing manager. Use ONLY the numbers in the "
              "facts JSON (postings_analysed is the sample size); never invent figures. summary: 2-3 sentences; say 'median pay' for salary and 'share of postings disclosing pay' for disclosure, and quote only postings_analysed as the sample size. recommended_title: the most common, "
              "searchable title. outlook: Favourable (plenty of talent relative to demand, standard pay competitive), "
              "Competitive (many employers chasing the same profile; pay and ad quality matter) or Hard to fill "
              "(scarce talent or high demand). You only see demand-side data, so if evidence is thin choose "
              "Competitive and say that in the reason. outlook_reason: one line citing the numbers.")
    try:
        nar = llm.structured(BriefNarrative, [SystemMessage(system), HumanMessage(str(facts))])
    except llm.LLMError:
        nar = BriefNarrative(
            summary=f"{n} relevant {res['role']} postings were analysed in {res['location']}, from {stats['distinct_employers']} employers.",
            recommended_title=state["search_plan"]["title_variants"][0], outlook="Competitive",
            outlook_reason="Default rating: the language model was unavailable, so no judgement beyond the raw numbers was made.")
        warnings.append("Narrative written by fallback rules because the LLM was unavailable.")
    sal = stats["salary"]
    band = SalaryBand(low=sal["p25"], median=sal["median"], high=sal["p75"], currency=sal["currency"]) \
        if sal["n_disclosed"] >= 3 else None
    ordered = sorted(state["postings"], key=lambda p: p.get("created", ""), reverse=True)[:8]
    qa = state.get("qa_log", [])
    brief = MarketBrief(
        role=res["role"], location=res["location"], summary=nar.summary,
        insights=_insights(stats, skills, level > 0),
        recommendations=Recommendations(job_title=nar.recommended_title, salary_band=band,
                                        top_skills=[s["skill"] for s in skills[:8]]),
        hiring_outlook=HiringOutlook(rating=nar.outlook, reason=nar.outlook_reason),
        top_employers=stats["top_employers"], top_skills=skills,
        sample_postings=[{"title": p["title"], "company": p["company"], "url": p["url"]} for p in ordered],
        run_notes=RunNotes(
            questions_asked=[x["question"] for x in qa], answers_given=[x["answer"] for x in qa],
            search_attempts=level + 1, queries_run=state.get("queries_run", []),
            postings_fetched=state.get("postings_fetched", n), postings_analysed=n,
            skill_extraction=state.get("skill_method", ""), assumptions=list(dict.fromkeys(state.get("assumptions", []) + assumptions)),
            warnings=state.get("warnings", []) + warnings))
    return {"brief": brief.model_dump(), "markdown": to_markdown(brief)}


# ------------------------------------------------------- routing decisions
def route_after_intake(state: ScoutState) -> str:
    return "end" if state.get("fatal_error") else "assess"


def route_clarity(state: ScoutState) -> str:
    """Decision 1: request clear? Never loop forever: stop asking after MAX_CLARIFY_ROUNDS."""
    if not state.get("is_clear") and state.get("clarify_rounds", 0) < config.MAX_CLARIFY_ROUNDS:
        return "clarify"
    return "plan"


def route_enough(state: ScoutState) -> str:
    """Decision 2: enough postings? Otherwise broaden (max 2 times), then continue with what we have."""
    if state.get("fatal_error"):
        return "end"
    n = len(state.get("postings", []))
    if n >= config.MIN_POSTINGS:
        return "analyse"
    if state.get("broaden_level", 0) < config.MAX_RETRIES:
        return "broaden"
    return "analyse" if n > 0 else "no_data"


# ----------------------------------------------------------------- graph
def build_graph(checkpointer=None):
    g = StateGraph(ScoutState)
    for name, fn in [("intake", intake), ("assess", assess), ("clarify", clarify), ("plan", plan_search),
                     ("fetch", fetch_postings), ("broaden", broaden), ("analyse", analyse),
                     ("write_brief", write_brief), ("no_data", no_data)]:
        g.add_node(name, fn)
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", route_after_intake, {"assess": "assess", "end": END})
    g.add_conditional_edges("assess", route_clarity, {"clarify": "clarify", "plan": "plan"})
    g.add_edge("clarify", "assess")
    g.add_edge("plan", "fetch")
    g.add_conditional_edges("fetch", route_enough, {"analyse": "analyse", "broaden": "broaden",
                                                    "no_data": "no_data", "end": END})
    g.add_edge("broaden", "fetch")
    g.add_edge("analyse", "write_brief")
    g.add_edge("write_brief", END)
    g.add_edge("no_data", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())


def pending_questions(graph, config_) -> list[str] | None:
    """Questions of the current interrupt, or None if the run is not paused."""
    snap = graph.get_state(config_)
    for task in snap.tasks:
        for it in task.interrupts:
            return list(it.value["questions"])
    return None
