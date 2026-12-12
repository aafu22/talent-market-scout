"""Settings and environment handling. All secrets come from environment variables / .env."""
import os

from dotenv import load_dotenv

load_dotenv()

# --- Tunable agent behaviour -------------------------------------------------
MIN_POSTINGS = 15          # fewer relevant postings than this => broaden the search
MAX_RETRIES = 2            # broaden at most twice (spec)
MAX_CLARIFY_ROUNDS = 2     # never ask more than 2 rounds of questions
BATCH_SIZE = 100           # postings per LLM analysis call (spec: batch when > 200)
DEFAULT_TARGET = 100       # postings the plan aims for
PER_PAGE = 50              # Jooble results per page
CONFIDENCE_HIGH = 30       # evidence >= 30 postings => High
CONFIDENCE_MEDIUM = 10     # evidence 10-29 => Medium, < 10 => Low


def gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def gemini_fallback_model() -> str:
    return os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.5-flash-lite")


def missing_credentials() -> list[str]:
    """Names of required environment variables that are not set for Gemini and Jooble."""
    needed = ["GOOGLE_API_KEY", "JOOBLE_API_KEY"]
    placeholders = {"", "your-gemini-key-here", "your-jooble-api-key"}
    return [n for n in needed if os.getenv(n, "").strip() in placeholders]
