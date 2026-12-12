"""Command-line runner. Also used to generate the sample runs.

  python cli.py --role "Data Analyst" --location "Bangalore" --out samples/01_clear_data_analyst_bangalore
  python cli.py --role "Engineer" --location "Texas" --out samples/02_ambiguous_engineer_texas
Pass --answer once per expected question for non-interactive runs (otherwise you are asked in the terminal).
"""
import argparse
import json
import sys
import uuid
from pathlib import Path

from langgraph.types import Command

from scout import config
from scout.graph import build_graph, pending_questions


def run(request: dict, answers: list[str] | None = None, ask=input):
    graph = build_graph()
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}
    graph.invoke({"request": request}, cfg)
    answers = list(answers or [])
    while (qs := pending_questions(graph, cfg)) is not None:
        print("\nThe agent needs more information:")
        reply = []
        for q in qs:
            print(f"  - {q}")
            reply.append(answers.pop(0) if answers else ask("    your answer: "))
        graph.invoke(Command(resume=reply), cfg)      # resume the SAME thread from the pause
    return graph.get_state(cfg).values


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", required=True)
    ap.add_argument("--location", required=True)
    ap.add_argument("--seniority", default="")
    ap.add_argument("--work-mode", default="")
    ap.add_argument("--currency", default="")
    ap.add_argument("--target", type=int, default=config.DEFAULT_TARGET)
    ap.add_argument("--answer", action="append", help="pre-supplied answer to a clarifying question (repeatable)")
    ap.add_argument("--out", help="folder to save brief.json, brief.md and questions.json")
    a = ap.parse_args()
    req = {"role": a.role, "location": a.location, "seniority": a.seniority, "work_mode": a.work_mode,
           "currency": a.currency, "target_postings": a.target}
    state = run(req, a.answer)
    if state.get("fatal_error") or state.get("final_message"):
        print("\n" + (state.get("fatal_error") or state["final_message"]))
        sys.exit(1)
    print("\n" + state["markdown"])
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "brief.json").write_text(json.dumps(state["brief"], indent=2), encoding="utf-8")
        (out / "brief.md").write_text(state["markdown"], encoding="utf-8")
        qa = state.get("qa_log", [])
        (out / "questions.json").write_text(json.dumps(qa, indent=2), encoding="utf-8")
        print(f"Saved to {out}")


if __name__ == "__main__":
    main()
