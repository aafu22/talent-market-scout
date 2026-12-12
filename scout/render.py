"""Turn a MarketBrief into readable Markdown."""
from .schemas import MarketBrief


def to_markdown(b: MarketBrief) -> str:
    L = [f"# Talent Market Brief: {b.role}, {b.location}", "", "## Summary", b.summary, "", "## Insights"]
    for i in b.insights:
        L.append(f"- **[{i.confidence}]** {i.statement} _(evidence: {i.evidence_count} postings{'' if i.confidence_reason == f'{i.evidence_count} postings' else '; ' + i.confidence_reason})_")
    r = b.recommendations
    L += ["", "## Recommendations", f"- **Suggested job title:** {r.job_title}"]
    if r.salary_band:
        s = r.salary_band
        L.append(f"- **Salary band (middle 50%):** {s.currency} {s.low:,.0f} - {s.high:,.0f} per {s.period} (median {s.median:,.0f})")
    else:
        L.append("- **Salary band:** not enough disclosed pay in the postings to recommend one")
    L.append(f"- **Lead the job description with:** {', '.join(r.top_skills) or 'n/a'}")
    L += ["", "## Hiring outlook", f"**{b.hiring_outlook.rating}**: {b.hiring_outlook.reason}", "",
          "## Top employers"]
    L += [f"- {e['name']} ({e['postings']} postings)" for e in b.top_employers] or ["- n/a"]
    L += ["", "## Most requested skills (counted once per posting)"]
    L += [f"- {s['skill']}: {s['postings']} postings" for s in b.top_skills[:10]] or ["- n/a"]
    L += ["", "## Sample postings (verify the evidence)"]
    L += [f"- [{p['title']} at {p['company']}]({p['url']})" for p in b.sample_postings] or ["- n/a"]
    n = b.run_notes
    L += ["", "## Run notes",
          f"- Postings fetched (after de-duplication): {n.postings_fetched}; analysed: {n.postings_analysed}",
          f"- Search attempts: {n.search_attempts}; queries: {'; '.join(n.queries_run) or 'n/a'}",
          f"- Skill extraction: {n.skill_extraction}"]
    if n.questions_asked:
        L.append("- Clarifying Q&A:")
        L += [f"  - Q: {q}  \n    A: {a or '(no answer)'}" for q, a in zip(n.questions_asked, n.answers_given)]
    else:
        L.append("- Clarifying questions: none (request was clear)")
    L += [f"- Assumption: {a}" for a in n.assumptions]
    L += [f"- Warning: {w}" for w in n.warnings]
    return "\n".join(L) + "\n"
