"""A small client for the AI model, without the research stack.

The Phase 4 module has the same calls, but it imports sentence-transformers
(and so torch) at the top, which cannot load on every machine. This module needs
only `openai` and `python-dotenv`, so the "understand reviews" step runs
anywhere the website runs.

Keys come from the environment (.env locally, repository secrets on GitHub):

    GEMINI_API_KEY   preferred; Gemini through its OpenAI-compatible endpoint
    OPENAI_API_KEY   used when there is no Gemini key, or LLM_PROVIDER=openai

The model comes from, in order: the GEMINI_MODEL / OPENAI_MODEL environment
variable, then `gemini_model` in config/pipeline_settings.json, then a default.
"""

from __future__ import annotations

import json
import os
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_PATH = REPO_ROOT / "config" / "pipeline_settings.json"

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_GEMINI_MODEL = "gemini-flash-latest"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"

# Transient conditions worth waiting out. Anything else (bad key, unknown
# model) fails the same way on every retry, so it fails fast.
RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
MAX_OUTPUT_TOKENS = 65536

SYSTEM_PROMPT = (
    "You extract travel knowledge from reviews. Always respond with a single raw "
    "JSON object only: no markdown code fences, no explanation text."
)


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - dotenv is in requirements-api.txt
        return
    load_dotenv(REPO_ROOT / ".env")


def _settings_model() -> str | None:
    try:
        return json.loads(SETTINGS_PATH.read_text(encoding="utf-8")).get("gemini_model") or None
    except (OSError, ValueError):
        return None


@dataclass
class LLM:
    client: object
    model: str
    provider: str  # gemini | openai


class NoKey(RuntimeError):
    """No usable API key is configured."""


def which_provider() -> tuple[str | None, str | None]:
    """(provider, model) that would be used, without creating a client or calling anything."""
    _load_dotenv()
    gemini, openai_key = os.getenv("GEMINI_API_KEY"), os.getenv("OPENAI_API_KEY")
    wanted = (os.getenv("LLM_PROVIDER") or "").strip().lower()
    if wanted == "openai" and openai_key or (not gemini and openai_key):
        return "openai", os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
    if gemini:
        return "gemini", os.getenv("GEMINI_MODEL") or _settings_model() or DEFAULT_GEMINI_MODEL
    return None, None


def connect() -> LLM:
    provider, model = which_provider()
    if provider is None:
        raise NoKey(
            "No AI key is set. Paste a Gemini key (free at aistudio.google.com) into the "
            "admin panel, or put GEMINI_API_KEY=... in the .env file."
        )
    from openai import OpenAI

    # max_retries=0: the library would otherwise retry on its own, unseen, and every
    # retry spends one request of a free daily allowance. Retries happen in call_json,
    # where they are counted and spaced. A long answer (100 reviews) takes minutes,
    # so the timeout is generous.
    opts = {"max_retries": 0, "timeout": float(os.getenv("LLM_TIMEOUT_SECONDS", "900"))}
    if provider == "openai":
        return LLM(OpenAI(api_key=os.environ["OPENAI_API_KEY"], **opts), model, "openai")
    return LLM(OpenAI(api_key=os.environ["GEMINI_API_KEY"], base_url=GEMINI_BASE_URL, **opts), model, "gemini")


def preflight(llm: LLM) -> str:
    """Check the key and the model without generating anything (listing models costs no quota)."""
    names = {m.id.split("/")[-1] for m in llm.client.models.list()}
    if llm.model not in names:
        close = sorted(n for n in names if llm.model.split("-")[0] in n and "flash" in n)[:8]
        raise RuntimeError(f"the key works, but model '{llm.model}' is not offered to it. Close matches: {close}")
    return f"key works; model '{llm.model}' is available"


class TruncatedResponse(ValueError):
    """The model ran out of output budget mid-answer."""

    def __init__(self, message: str, partial: str = ""):
        super().__init__(message)
        self.partial = partial


class QuotaExhausted(RuntimeError):
    """The provider's daily (or monthly) allowance is used up. Retrying only burns more of it."""


_DAILY_QUOTA = re.compile(r"per\s*day|PerDay|daily|quota exceeded.*(day|month)", re.IGNORECASE)


def is_daily_quota(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    return status == 429 and bool(_DAILY_QUOTA.search(str(exc)))


def parse_json_object(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*", "", text.strip())
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    if not cleaned.startswith("{") and "{" in cleaned:
        cleaned = cleaned[cleaned.find("{"): cleaned.rfind("}") + 1]
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"the model's answer is not valid JSON: {text[:200]}") from exc
    if not isinstance(value, dict):
        raise ValueError("the model's answer is not a JSON object")
    return value


def _call(llm: LLM, prompt: str, max_tokens: int, reasoning_effort: str | None = None) -> str:
    kwargs = {
        "model": llm.model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": max_tokens,
        "temperature": 0.0,
    }
    if llm.provider == "openai":
        kwargs["response_format"] = {"type": "json_object"}
    if reasoning_effort:
        # Gemini counts its thinking against max_tokens; less thinking leaves room for the answer.
        kwargs["reasoning_effort"] = reasoning_effort
    response = llm.client.chat.completions.create(**kwargs)
    choice = response.choices[0]
    if getattr(choice, "finish_reason", None) == "length":
        raise TruncatedResponse(f"answer hit the {max_tokens}-token limit", choice.message.content or "")
    if choice.message.content is None:
        raise ValueError("the model returned nothing")
    return choice.message.content.strip()


def salvage_reviews(text: str) -> dict:
    """The complete review objects at the start of a cut-off {"reviews": [...]} answer.

    A long answer that hits the output limit still holds every review it finished; those are
    kept, and only the unfinished ones are asked again."""
    start = text.find("[", text.find('"reviews"')) if '"reviews"' in text else -1
    found: list[dict] = []
    if start < 0:
        return {"reviews": found}
    decoder, i = json.JSONDecoder(), start + 1
    while True:
        while i < len(text) and text[i] in " \t\r\n,":
            i += 1
        try:
            obj, i = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            break
        if isinstance(obj, dict):
            found.append(obj)
    return {"reviews": found}


def _status(exc: Exception) -> int | None:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    return int(status) if status is not None else None


def _retryable(exc: Exception) -> bool:
    status = _status(exc)
    if status is not None:
        return status in RETRYABLE_STATUS
    return isinstance(exc, (ValueError, ConnectionError, TimeoutError)) or "timed out" in str(exc).lower() \
        or type(exc).__name__ in {"APIConnectionError", "APITimeoutError"}


def _wait_before_retry(exc: Exception, attempt: int) -> float:
    """A per-minute limit clears in a minute; an overloaded server needs longer; waiting
    briefly only spends another request of the daily allowance on a refusal."""
    status = _status(exc)
    if status == 429:
        return 65.0
    if status in (500, 502, 503, 504):
        return min(30.0 * 2 ** (attempt - 1), 240.0) + random.uniform(0, 5.0)
    return min(5.0 * 2 ** (attempt - 1), 60.0) + random.uniform(0, 2.0)


def call_json(llm: LLM, prompt: str, max_tokens: int = 4000, retries: int = 6, *,
              salvage: bool = False, reasoning_effort: str | None = None,
              sleep=time.sleep) -> tuple[dict, str]:
    """One JSON answer, retried with spaced waits.

    A cut-off answer: with `salvage`, the reviews it finished are returned (marked
    `_truncated`) instead of asking again, since the same request would be cut off again;
    without it, the request is repeated with a bigger budget."""
    last: Exception | None = None
    budget = max_tokens
    effort = reasoning_effort
    for attempt in range(1, retries + 1):
        try:
            raw = _call(llm, prompt, budget, effort)
            try:
                return parse_json_object(raw), raw
            except ValueError:
                if not salvage:
                    raise
                # A long answer with one broken spot: keep every complete review before it
                # rather than paying for the whole answer again.
                answer = salvage_reviews(raw)
                if not answer["reviews"]:
                    raise
                answer["_truncated"] = True
                return answer, raw
        except Exception as exc:  # noqa: BLE001 - network, API and parse failures
            last = exc
            if is_daily_quota(exc):
                # Every retry would be refused too, and on some plans refused
                # requests still count against the allowance. Stop now.
                raise QuotaExhausted(
                    "The AI service's daily allowance is used up. The run stopped; "
                    "unfinished reviews will be read on the next run."
                ) from exc
            if isinstance(exc, TruncatedResponse) and salvage:
                partial = exc.partial
                answer = salvage_reviews(partial)
                answer["_truncated"] = True
                return answer, partial
            if effort and _status(exc) == 400 and re.search(r"reasoning|thinking", str(exc), re.IGNORECASE):
                print(f"    this model does not take reasoning_effort={effort}; asking without it")
                effort = None
                continue
            if not _retryable(exc):
                raise RuntimeError(f"the AI call failed and would fail again: {exc}") from exc
            if attempt == retries:
                break
            if isinstance(exc, TruncatedResponse):
                budget = min(budget * 2, MAX_OUTPUT_TOKENS)
                continue
            delay = _wait_before_retry(exc, attempt)
            print(f"    retry {attempt}/{retries - 1} in {delay:.0f}s: {str(exc)[:120]}")
            sleep(delay)
    raise RuntimeError(f"the AI call failed after {retries} attempts: {last}") from last
