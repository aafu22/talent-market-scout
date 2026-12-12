"""Diagnose Gemini problems:  python check_llm.py   (uses 3 Gemini calls, no Adzuna calls)"""
from pydantic import BaseModel

from scout import config
from scout.llm import get_llm


class Ping(BaseModel):
    answer: str


print("Model:", config.gemini_model(), "| missing keys:", config.missing_credentials() or "none")
for name, fn in [("plain call", lambda: get_llm().invoke("Say OK").content),
                 ("structured output", lambda: get_llm().with_structured_output(Ping).invoke("Say OK")),
                 ("fallback model", lambda: get_llm(config.gemini_fallback_model()).invoke("Say OK").content)]:
    try:
        print(f"PASS  {name}: {str(fn())[:60]}")
    except Exception as exc:
        print(f"FAIL  {name}: {type(exc).__name__}: {str(exc)[:400]}")
