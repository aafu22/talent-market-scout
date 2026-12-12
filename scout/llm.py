"""Thin Gemini wrapper: structured output with retries + fallback model, and tool calling."""
import sys
import time

from langchain_google_genai import ChatGoogleGenerativeAI

from . import config


class LLMError(Exception):
    pass


def get_llm(model: str | None = None) -> ChatGoogleGenerativeAI:
    # GOOGLE_API_KEY is read from the environment by the library.
    return ChatGoogleGenerativeAI(model=model or config.gemini_model(),
                                  max_retries=1, timeout=90)


def structured(schema, messages):
    """Return a validated Pydantic object. Tries the main model twice, then the fallback model."""
    attempts = [config.gemini_model(), config.gemini_model(), config.gemini_fallback_model()]
    last = None
    for i, model in enumerate(attempts):
        try:
            out = get_llm(model).with_structured_output(schema).invoke(messages)
            if out is None:
                raise ValueError("model returned nothing")
            return out if isinstance(out, schema) else schema.model_validate(out)
        except Exception as exc:  # malformed output, rate limit, timeout...
            last = exc
            print(f"[LLM] {model} attempt {i + 1} failed: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr)
            time.sleep(1.5 * (i + 1))
    raise LLMError(f"LLM failed after {len(attempts)} attempts: {last}")


def tool_calls(messages, tools) -> list[dict]:
    """Let the model decide which tool calls to make. Returns [{'name':..., 'args':{...}}]."""
    try:
        resp = get_llm().bind_tools(tools).invoke(messages)
        return list(resp.tool_calls or [])
    except Exception as exc:
        print(f"[LLM] tool calling failed: {type(exc).__name__}: {str(exc)[:300]}", file=sys.stderr)
        raise LLMError(f"tool calling failed: {exc}") from exc
