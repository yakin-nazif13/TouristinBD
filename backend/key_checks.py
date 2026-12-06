"""Check a pipeline key with its provider before the admin panel saves it.

Keys are kept as GitHub secrets, which can never be read back, so the only moment a key can be tested is
when an owner pastes it. Each check is the provider's cheapest "who am I" request:

    APIFY_TOKEN      GET api.apify.com/v2/users/me               free, starts no actor
    YOUTUBE_API_KEY  GET youtube/v3/i18nRegions                  1 unit of the free 10,000 a day
    GEMINI_API_KEY   GET generativelanguage .../v1beta/models     free, generates nothing
    OPENAI_API_KEY   GET api.openai.com/v1/models                 free, generates nothing

The answer is one of
    ("ok", what the provider said)          the provider accepted the key
    ("refused", why, in plain words)        the provider said the key is wrong: it is not saved
    ("unchecked", why)                      no answer (no internet, provider down): it is saved anyway

Nothing here prints, logs or returns the key itself. Only the standard library is used.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 8


def _get(url: str, headers: dict | None = None) -> tuple[int, dict]:
    """(HTTP status, JSON body or {}). Raises OSError when there is no answer at all."""
    req = urllib.request.Request(url, headers={"User-Agent": "TouristinBD-admin/1.0", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            status, raw = res.status, res.read()
    except urllib.error.HTTPError as err:
        status, raw = err.code, err.read()
    try:
        body = json.loads(raw or b"{}")
    except ValueError:
        body = {}
    return status, body if isinstance(body, dict) else {}


def _google_reason(body: dict) -> str:
    err = body.get("error") or {}
    reasons = " ".join(str(e.get("reason", "")) for e in err.get("errors", []) if isinstance(e, dict))
    return f"{err.get('status', '')} {reasons} {err.get('message', '')}".lower()


def _apify(key: str):
    status, body = _get("https://api.apify.com/v2/users/me", {"Authorization": f"Bearer {key}"})
    if status == 200:
        data = body.get("data") or {}
        plan = (data.get("plan") or {}).get("id") or "unknown plan"
        return "ok", f"Apify accepted the key (account {data.get('username', '?')}, {plan})."
    if status in (401, 403):
        return "refused", "Apify says this token is wrong or has been revoked. Copy it again from Apify → Settings → API & Integrations."
    return "unchecked", f"Apify answered {status}; the key was saved but could not be checked."


def _youtube(key: str):
    status, body = _get("https://www.googleapis.com/youtube/v3/i18nRegions?" + urllib.parse.urlencode({"part": "snippet", "hl": "en", "key": key}))
    reason = _google_reason(body)
    if status == 200:
        return "ok", "YouTube accepted the key (this check used 1 of the 10,000 free daily units)."
    if "quota" in reason:
        return "ok", "YouTube accepted the key, but today's free quota is used up; collection works again after midnight Pacific time (2 pm in Bangladesh)."
    if status == 400 and ("keyinvalid" in reason or "api key not valid" in reason or "invalid_argument" in reason):
        return "refused", "Google says this is not a valid API key. Copy it again from Google Cloud → APIs & Services → Credentials."
    if status == 403 and ("accessnotconfigured" in reason or "has not been used" in reason or "disabled" in reason):
        return "refused", "The key is real, but YouTube Data API v3 is not switched on for its Google Cloud project. Enable it there, then save again."
    if status == 403:
        return "refused", "Google refused the key for YouTube (it may be limited to other APIs or websites). Check the key's restrictions."
    return "unchecked", f"YouTube answered {status}; the key was saved but could not be checked."


def _gemini(key: str):
    status, body = _get("https://generativelanguage.googleapis.com/v1beta/models?" + urllib.parse.urlencode({"key": key, "pageSize": 1}))
    reason = _google_reason(body)
    if status == 200:
        return "ok", "Gemini accepted the key."
    if "quota" in reason or status == 429:
        return "ok", "Gemini accepted the key, but its free quota is used up for now."
    if status in (400, 401, 403):
        return "refused", "Google says this Gemini key is not valid. Create one at aistudio.google.com → Get API key."
    return "unchecked", f"Gemini answered {status}; the key was saved but could not be checked."


def _openai(key: str):
    status, _ = _get("https://api.openai.com/v1/models", {"Authorization": f"Bearer {key}"})
    if status == 200:
        return "ok", "OpenAI accepted the key."
    if status in (401, 403):
        return "refused", "OpenAI says this key is wrong or has been revoked."
    if status == 429:
        return "ok", "OpenAI accepted the key, but the account is out of credit or over its rate limit."
    return "unchecked", f"OpenAI answered {status}; the key was saved but could not be checked."


CHECKS = {"APIFY_TOKEN": _apify, "YOUTUBE_API_KEY": _youtube, "GEMINI_API_KEY": _gemini, "OPENAI_API_KEY": _openai}


def check(name: str, key: str) -> tuple[str, str]:
    fn = CHECKS.get(name)
    if fn is None:
        return "unchecked", "There is no check for this key."
    key = key.strip()
    try:
        return fn(key)
    except (OSError, ValueError) as exc:   # no internet, DNS, timeout
        return "unchecked", f"The provider could not be reached ({type(exc).__name__}); the key was saved but not checked."
