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


def _request(method: str, path: str, body: object | None = None, prefer: str = "return=minimal") -> object:
    url, key = _config()  # type: ignore[misc]
    req = urllib.request.Request(
        f"{url}/rest/v1/{path}", method=method,
        data=None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "Prefer": prefer})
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


# --- reports kept in the server's file while Supabase was unreachable ---------------------------------

def upload_file_reports(reports_dir) -> int:
    """Move reports that were kept in the server's own file (Supabase not set up yet, or unreachable at the
    time) into Supabase, so the next restart of a free host cannot erase them. A report that cannot be sent
    stays in the file. Returns how many were moved."""
    from pathlib import Path
    if not configured():
        return 0
    moved = 0
    for path in sorted(Path(reports_dir).glob("*.jsonl")):
        keep = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                report = json.loads(line)
            except json.JSONDecodeError:
                keep.append(line)
                continue
            if _upsert(TABLE, {k: report.get(k) for k in FIELDS}):
                moved += 1
            else:
                keep.append(line)
        if keep:
            path.write_text("\n".join(keep) + "\n", encoding="utf-8")
        else:
            path.unlink()
    if moved:
        with _lock:
            _cache["rows"] = None
    return moved


def _upsert(table: str, row: dict) -> bool:
    """Insert, or replace the row with the same id. False if Supabase could not be reached."""
    try:
        _request("POST", f"{table}?on_conflict=id", row, prefer="resolution=merge-duplicates,return=minimal")
        return True
    except urllib.error.HTTPError as err:
        if err.code == 404 and table == SUBMISSIONS_TABLE:
            _warn_missing_table()
        return False
    except (urllib.error.URLError, OSError, ValueError):
        return False


# --- visitor reviews waiting for an owner ---------------------------------------------------------------
#
# backend/submissions.py keeps each visitor review as a small JSON file in pending/, approved/, rejected/ or
# ingested/. On a free host those files vanish at every restart, so each write is also kept in the
# `visitor_submissions` table (config/supabase_setup.sql, section 6), and a restarted server rebuilds the
# missing files from it before it lists or saves anything.

SUBMISSIONS_TABLE = "visitor_submissions"


_warned = {"missing_table": False}


def _warn_missing_table() -> None:
    if not _warned["missing_table"]:
        _warned["missing_table"] = True
        print(f"WARNING: Supabase has no {SUBMISSIONS_TABLE} table, so visitor reviews are kept only in this server's "
              "files and a restart of a free host will erase them. Run section 5 of config/supabase_setup.sql in the "
              "Supabase SQL Editor.", flush=True)


def save_submission(record: dict) -> bool:
    if not configured():
        return False
    return _upsert(SUBMISSIONS_TABLE, {"id": record["id"], "status": record.get("status"), "record": record,
                                       "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})


def all_submissions() -> list[dict] | None:
    """Every stored visitor review record; None if Supabase is not set up or not reachable."""
    if not configured():
        return None
    try:
        rows = _request("GET", f"{SUBMISSIONS_TABLE}?select=record&order=id.asc&limit=10000") or []
    except urllib.error.HTTPError as err:
        if err.code == 404:        # the table was never created: nothing to rebuild, and no point asking again
            _warn_missing_table()
            return []
        return None
    except (urllib.error.URLError, OSError, ValueError):
        return None
    return [r["record"] for r in rows if isinstance(r, dict) and isinstance(r.get("record"), dict)]
