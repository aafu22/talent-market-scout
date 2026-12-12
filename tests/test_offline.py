"""Offline tests of the graph LOGIC (routing, pause/resume, broadening, batching, stats).

IMPORTANT: these use synthetic fixtures and a fake LLM/API so they run without keys.
Their output is NOT market data and must never be shown as results.
Run:  python -m unittest tests.test_offline -v
"""
import unittest
import uuid
from unittest.mock import patch

from langgraph.types import Command

from datetime import datetime, timedelta, timezone

from scout import analysis, config, graph as G, llm, tools
from scout.schemas import (BatchSkills, BriefNarrative, PostingSkills, RequestAssessment, SearchPlan)


def fake_postings(n, prefix="Data Analyst", with_pay=True):
    return [{"id": f"{prefix}-{i}", "title": f"{prefix} {i}", "company": f"Co{i % 7}", "location": "X",
             "created": "2026-12-01T00:00:00Z", "salary_min": 50000 + i * 100 if with_pay and i % 2 == 0 else None,
             "salary_max": 60000 + i * 100 if with_pay and i % 2 == 0 else None, "salary_is_predicted": False,
             "description": "Needs Python and Postgres", "url": f"http://x/{i}", "contract_time": ""} for i in range(n)]


class FakeEnv:
    """Fake LLM + fake jobs API. `supply` maps broaden level -> number of postings returned."""
    def __init__(self, ambiguous=False, supply=(40, 40, 40)):
        self.ambiguous, self.supply, self.batch_calls, self.api_calls = ambiguous, supply, 0, []

    def structured(self, schema, messages):
        text = str(messages[-1].content)
        if schema is RequestAssessment:
            if self.ambiguous and "none" in text.split("Clarifying Q&A so far:")[1][:10]:
                return RequestAssessment(is_clear=False, questions=["Which type of engineer?", "Whole state or a city?"],
                                         role="Engineer", location="Texas", country_code="us")
            return RequestAssessment(is_clear=True, role="Software Engineer" if self.ambiguous else "Data Analyst",
                                     location="Houston" if self.ambiguous else "Bangalore", country_code="us")
        if schema is SearchPlan:
            return SearchPlan(title_variants=["Data Analyst", "Business Analyst"], broader_titles=["Analyst"],
                              location_query="Bangalore", broader_location="", country_code="us", max_days_old=30)
        if schema is BatchSkills:
            self.batch_calls += 1
            ids = [int(l.split("]")[0][1:]) for l in text.splitlines() if l.startswith("[")]
            return BatchSkills(items=[PostingSkills(id=i, skills=["Postgres", "PostgreSQL", "Python"]) for i in ids])
        if schema is BriefNarrative:
            return BriefNarrative(summary="Test summary.", recommended_title="Data Analyst", outlook="Competitive",
                                  outlook_reason="test")
        raise AssertionError(schema)

    def tool_calls(self, messages, tools):
        return [{"name": "search_jobs", "args": {"what": "Data Analyst"}}]

    def api(self, country, page, what, where, days):
        level = 0 if days <= 30 else 1 if days <= 60 else 2
        self.api_calls.append((what, where, days))
        n = self.supply[level]
        return {"count": n, "results": [self._raw(p) for p in fake_postings(n, prefix=f"Data Analyst L{level}")]
                if page == 1 else []}

    @staticmethod
    def _raw(p):
        return {"id": p["id"], "title": p["title"], "company": {"display_name": p["company"]}, "location": {"display_name": "X"},
                "created": p["created"], "salary_min": p["salary_min"], "salary_max": p["salary_max"],
                "salary_is_predicted": "0", "description": p["description"], "redirect_url": p["url"]}


class GraphTests(unittest.TestCase):
    def test_engineer_texas_is_forced_to_clarify(self):
        # The required example must pause even if the LLM would otherwise call it clear.
        with patch.object(llm, "structured", side_effect=AssertionError("LLM should not decide this case")):
            update = G.assess({"request": {"role": "Engineer", "location": "Texas"}})
        self.assertFalse(update["is_clear"])
        self.assertEqual(len(update["questions"]), 2)
        self.assertIn("type of engineer", update["questions"][0].lower())
        self.assertIn("city or metro", update["questions"][1].lower())
        # Once a user has answered, reassessment is handed back to the LLM.
        self.assertEqual(
            G._required_clarifications(
                {"role": "Engineer", "location": "Texas"},
                [{"question": "Which engineer?", "answer": "Software Engineer"}],
            ),
            [],
        )
        # A sufficiently specific control example should bypass these deterministic guards.
        self.assertEqual(
            G._required_clarifications({"role": "Data Analyst", "location": "Bangalore"}, []),
            [],
        )

    def run_graph(self, env, request, resume=None):
        patches = [patch.object(llm, "structured", env.structured), patch.object(llm, "tool_calls", env.tool_calls),
                   patch("scout.tools._fetch_page", env.api), patch.object(config, "missing_credentials", lambda: []),
                   patch.object(config, "jobs_provider", lambda: "adzuna")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        g = G.build_graph()
        cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}
        g.invoke({"request": request}, cfg)
        paused = G.pending_questions(g, cfg)
        if resume is not None:
            g.invoke(Command(resume=resume), cfg)
        return g, cfg, paused

    def test_clear_request_skips_pause(self):
        g, cfg, paused = self.run_graph(FakeEnv(), {"role": "Data Analyst", "location": "Bangalore"})
        self.assertIsNone(paused)
        s = g.get_state(cfg).values
        self.assertEqual(s["brief"]["hiring_outlook"]["rating"], "Competitive")
        self.assertEqual(s["brief"]["run_notes"]["search_attempts"], 1)
        # Postgres + PostgreSQL merged and counted once per posting
        skills = {x["skill"]: x["postings"] for x in s["skill_counts"]}
        self.assertEqual(skills["PostgreSQL"], s["stats"]["postings_analysed"])

    def test_ambiguous_request_pauses_and_resumes_on_same_thread(self):
        env = FakeEnv(ambiguous=True)
        g, cfg, paused = self.run_graph(env, {"role": "Engineer", "location": "Texas"},
                                        resume=["Software engineer", "Houston"])
        self.assertEqual(
            paused,
            [
                "Which type of engineer do you mean (for example, software, civil, or mechanical)?",
                "Do you mean a particular city or metro area in Texas, or should I search statewide?",
            ],
        )
        s = g.get_state(cfg).values
        self.assertEqual(s["qa_log"][1]["answer"], "Houston")
        self.assertEqual(s["brief"]["run_notes"]["questions_asked"], paused)
        self.assertEqual(s["resolved"]["role"], "Software Engineer")

    def test_broadens_at_most_twice_then_continues(self):
        env = FakeEnv(supply=(3, 4, 5))
        g, cfg, _ = self.run_graph(env, {"role": "Data Analyst", "location": "Bangalore"})
        s = g.get_state(cfg).values
        self.assertEqual(s["broaden_level"], 2)
        self.assertEqual(len(env.api_calls), 3)
        self.assertTrue(any("Only" in w for w in s["brief"]["run_notes"]["warnings"]))
        self.assertTrue(all(i["confidence"] != "High" for i in s["brief"]["insights"]))

    def test_zero_postings_ends_gracefully(self):
        g, cfg, _ = self.run_graph(FakeEnv(supply=(0, 0, 0)), {"role": "Data Analyst", "location": "Nowhere"})
        s = g.get_state(cfg).values
        self.assertIn("No relevant job postings", s["final_message"])
        self.assertNotIn("brief", s)

    def test_over_200_postings_are_batched(self):
        env = FakeEnv(supply=(250, 0, 0))
        g, cfg, _ = self.run_graph(env, {"role": "Data Analyst", "location": "Bangalore"})
        self.assertEqual(env.batch_calls, 3)    # 250 postings / 100 per batch
        self.assertEqual(g.get_state(cfg).values["stats"]["postings_analysed"], 250)

    def test_missing_credentials_stop_the_run(self):
        g = G.build_graph()
        cfg = {"configurable": {"thread_id": "t"}}
        with patch.object(config, "missing_credentials", lambda: ["GOOGLE_API_KEY"]):
            g.invoke({"request": {"role": "x", "location": "y"}}, cfg)
        self.assertIn("GOOGLE_API_KEY", g.get_state(cfg).values["fatal_error"])


class JoobleTests(unittest.TestCase):
    def test_salary_parser(self):
        self.assertEqual(tools.parse_salary("₹12-15 lakh per year"), (1_200_000, 1_500_000))
        self.assertEqual(tools.parse_salary("$90k - $110k"), (90_000, 110_000))
        self.assertEqual(tools.parse_salary("$40/hour"), (40 * 2080, 40 * 2080))
        self.assertEqual(tools.parse_salary("£3,000 per month"), (36_000, 36_000))
        self.assertEqual(tools.parse_salary("1,200,000 INR"), (1_200_000, 1_200_000))
        self.assertIsNone(tools.parse_salary("17,600 UAH"))      # no period and small: ambiguous -> dropped
        self.assertIsNone(tools.parse_salary("Negotiable"))
        self.assertIsNone(tools.parse_salary(""))

    def test_search_normalises_and_filters_by_date(self):
        now = datetime.now(timezone.utc)
        recent = (now - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S.0000000")
        raw = {"totalCount": 2, "jobs": [
            {"id": 1, "title": "<b>Data</b> Analyst", "location": "Bangalore", "snippet": "SQL <b>Python</b>",
             "salary": "₹12-15 lakh per year", "type": "Full-time", "link": "http://l/1", "company": "Acme", "updated": recent},
            {"id": 2, "title": "Old Data Analyst", "location": "Bangalore", "snippet": "x", "salary": "", "link": "http://l/2",
             "company": "Old Co", "updated": "2020-01-01T00:00:00.0000000"}]}
        pages = lambda what, where, page, size: raw if page == 1 else {"jobs": []}
        with patch.object(config, "jobs_provider", lambda: "jooble"), patch("scout.tools._fetch_jooble_page", pages):
            res = tools.search_jobs.invoke({"what": "data analyst", "where": "", "country": "in", "max_days_old": 30, "max_pages": 3})
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["postings"]), 1)                 # the 2020 posting is filtered out
        p = res["postings"][0]
        self.assertEqual((p["title"], p["salary_min"], p["salary_max"]), ("Data Analyst", 1_200_000, 1_500_000))
        self.assertEqual(analysis.annual_salary(p), 1_350_000)
        self.assertFalse(p["salary_is_predicted"])

    def test_bad_key_is_fatal_and_clean(self):
        def boom(*a):
            raise tools.JobsAPIError("Jooble rejected the API credentials (check your .env).", fatal=True)
        with patch.object(config, "jobs_provider", lambda: "jooble"), patch("scout.tools._fetch_jooble_page", boom):
            res = tools.search_jobs.invoke({"what": "x", "where": "y", "country": "us"})
        self.assertFalse(res["ok"])
        self.assertTrue(res["fatal"])

    def test_provider_defaults_and_credentials(self):
        with patch.dict("os.environ", {"JOBS_PROVIDER": "", "GOOGLE_API_KEY": "k", "JOOBLE_API_KEY": ""}):
            self.assertEqual(config.jobs_provider(), "jooble")
            self.assertEqual(config.missing_credentials(), ["JOOBLE_API_KEY"])


class AnalysisTests(unittest.TestCase):
    def test_salary_median_quartiles_and_disclosure(self):
        ps = [{"id": str(i), "title": "t", "company": "c", "location": "", "created": "", "salary_min": v, "salary_max": v,
               "salary_is_predicted": False} for i, v in enumerate([40000, 50000, 60000, 70000, 80000])]
        ps.append({"id": "p", "title": "t", "company": "c2", "location": "", "created": "", "salary_min": 99999,
                   "salary_max": 99999, "salary_is_predicted": True})          # estimated -> excluded
        ps.append({"id": "q", "title": "t", "company": "c3", "location": "", "created": "", "salary_min": None,
                   "salary_max": None, "salary_is_predicted": False})
        s = analysis.compute_stats(ps, "us")["salary"]
        self.assertEqual((s["median"], s["p25"], s["p75"]), (60000, 50000, 70000))
        self.assertEqual(s["n_disclosed"], 5)
        self.assertAlmostEqual(s["disclosure_pct"], 71.4, places=1)

    def test_hourly_is_annualised_and_junk_dropped(self):
        self.assertEqual(analysis.annual_salary({"salary_min": 25, "salary_max": 35, "salary_is_predicted": False}), 30 * 2080)
        self.assertIsNone(analysis.annual_salary({"salary_min": 700, "salary_max": 700, "salary_is_predicted": False}))

    def test_confidence_thresholds(self):
        self.assertEqual(analysis.confidence_for(30)[0], "High")
        self.assertEqual(analysis.confidence_for(12)[0], "Medium")
        self.assertEqual(analysis.confidence_for(4)[0], "Low")
        self.assertEqual(analysis.confidence_for(50, broadened=True)[0], "Medium")

    def test_relevance_uses_head_word(self):
        wanted = ["Data Analyst", "Business Data Analyst"]
        self.assertTrue(analysis.is_relevant("Senior Data Analyst - MIS", wanted))
        self.assertTrue(analysis.is_relevant("Data Analysts", wanted))
        self.assertFalse(analysis.is_relevant("AWS Data Engineer", wanted))
        self.assertFalse(analysis.is_relevant("Lead Data Scientist", wanted))

    def test_skill_aliases_and_dedupe(self):
        self.assertEqual(analysis.canonical_skill("Postgres"), "PostgreSQL")
        p = fake_postings(3)
        self.assertEqual(len(analysis.dedupe(p + p)), 3)


if __name__ == "__main__":
    unittest.main()
