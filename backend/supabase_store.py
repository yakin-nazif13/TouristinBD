"""Permanent storage for traveller problem reports, in the owner's Supabase project.

The free hosting wipes the server's disk on every restart, so a report written to a file there would
disappear. When the owner has set

    SUPABASE_URL=https://<project>.supabase.co
    SUPABASE_SERVICE_KEY=<the project's service_role key>   (secret: server only, never in a page)

reports are kept in the `problem_reports` table (config/supabase_setup.sql). Without them, or if
Supabase cannot be reached, the server keeps using its own file, so the site never stops working.
Reads are cached for a minute: the alerts page asks about dozens of places at once.

Only the standard library is used (no extra package to install).
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

TABLE = "problem_reports"
CACHE_SECONDS = 60
TIMEOUT_SECONDS = 6
FIELDS = ("id", "place", "tier", "kind", "text", "reported_at", "source")

_lock = threading.Lock()
_cache: dict = {"at": 0.0, "days": 0, "rows": None}


def _config() -> tuple[str, str] | None:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
    return (url, key) if url.startswith("https://") and key else None


def configured() -> bool:
    return _config() is not None


def _request(method: str, path: str, body: object | None = None) -> object:
    url, key = _config()  # type: ignore[misc]
    req = urllib.request.Request(
        f"{url}/rest/v1/{path}", method=method,
        data=None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "Prefer": "return=minimal"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as res:
        raw = res.read()
    return json.loads(raw) if raw else None


def save_report(report: dict) -> bool:
    """Keep one report. True if Supabase has it; False means the caller should keep it itself."""
    if not configured():
        return False
    try:
        _request("POST", TABLE, {k: report.get(k) for k in FIELDS})
    except (urllib.error.URLError, OSError, ValueError):
        return False
    with _lock:
        _cache["rows"] = None
    return True


def recent_reports(since_iso: str, days: int) -> list[dict] | None:
    """Every report since `since_iso`, newest first; None if Supabase is not set up or not reachable."""
    if not configured():
        return None
    with _lock:
        fresh = _cache["rows"] is not None and time.time() - _cache["at"] < CACHE_SECONDS and _cache["days"] >= days
        if fresh:
            return [r for r in _cache["rows"] if r["reported_at"] >= since_iso]
    query = urllib.parse.urlencode({"select": ",".join(FIELDS), "reported_at": f"gte.{since_iso}",
                                    "order": "reported_at.desc", "limit": "2000"})
    try:
        rows = _request("GET", f"{TABLE}?{query}") or []
    except (urllib.error.URLError, OSError, ValueError):
        return None
    for r in rows:   # Supabase returns "+00:00" timestamps; keep them comparable with the file's
        r["reported_at"] = str(r.get("reported_at") or "")
    with _lock:
        _cache.update(at=time.time(), days=days, rows=rows)
    return list(rows)
