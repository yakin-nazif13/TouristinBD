"""
The admin panel's link to GitHub: start the pipeline, read its progress, save
API keys as encrypted repository secrets, and save the pipeline settings.

Configuration comes from the server's environment, never from the repository:

    GITHUB_TOKEN    a token allowed to run workflows, write secrets and write
                    contents on the repository (see docs/ADMIN_PANEL.md)
    GITHUB_REPO     owner/name, e.g. yakin-nazif13/TouristinBD
    GITHUB_BRANCH   default: main

API keys are encrypted here with the repository's public key (libsodium sealed
box) and sent straight to GitHub. The server never writes them to disk, never
logs them, and GitHub never returns them: the panel can only see whether a key
is set.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

API = "https://api.github.com"
WORKFLOW = "pipeline.yml"
SETTINGS_FILE = "config/pipeline_settings.json"
# The only secrets the panel may write. A typo or an attacker cannot create others.
KEY_NAMES = {
    "APIFY_TOKEN": "Apify (Google Maps, Booking.com, TripAdvisor collection)",
    "YOUTUBE_API_KEY": "YouTube Data API (videos and comments)",
    "GEMINI_API_KEY": "Gemini (naming topics, splitting transcripts)",
    "OPENAI_API_KEY": "OpenAI (optional instead of Gemini)",
}


class GitHubError(RuntimeError):
    """A plain-language failure the panel can show as it is."""


def config() -> dict:
    return {
        "token": os.environ.get("GITHUB_TOKEN", "").strip(),
        "repo": os.environ.get("GITHUB_REPO", "").strip(),
        "branch": os.environ.get("GITHUB_BRANCH", "main").strip() or "main",
    }


def configured() -> bool:
    c = config()
    return bool(c["token"] and c["repo"] and "/" in c["repo"])


def _request(method: str, path: str, body: dict | None = None) -> dict | None:
    c = config()
    if not configured():
        raise GitHubError("GitHub is not connected yet: set GITHUB_TOKEN and GITHUB_REPO on the server.")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        f"{API}/repos/{c['repo']}{path}", data=data, method=method,
        headers={"Authorization": f"Bearer {c['token']}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "touristinbd-admin"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        hints = {401: "the GitHub token is wrong or has expired",
                 403: "the GitHub token is not allowed to do this (check its permissions)",
                 404: "GitHub cannot find the repository or workflow (check GITHUB_REPO, and that pipeline.yml is pushed)",
                 422: "GitHub refused the request"}
        raise GitHubError(f"GitHub said no: {hints.get(exc.code, f'error {exc.code}')}.") from None
    except urllib.error.URLError:
        raise GitHubError("Cannot reach GitHub right now. Check the server's internet connection.") from None


# --- runs --------------------------------------------------------------------
def start_run(requested_by: str, allow_paid: bool) -> None:
    _request("POST", f"/actions/workflows/{WORKFLOW}/dispatches", {
        "ref": config()["branch"],
        "inputs": {"requested_by": requested_by[:100], "allow_paid": bool(allow_paid)},
    })


def recent_runs(limit: int = 10) -> list[dict]:
    body = _request("GET", f"/actions/workflows/{WORKFLOW}/runs?per_page={int(limit)}") or {}
    return [{
        "id": r["id"], "status": r["status"], "conclusion": r.get("conclusion"),
        "event": r.get("event"), "started_at": r.get("run_started_at") or r.get("created_at"),
        "updated_at": r.get("updated_at"), "url": r.get("html_url"),
        "title": r.get("display_title"),
    } for r in body.get("workflow_runs", [])]


def run_steps(run_id: int) -> list[dict]:
    body = _request("GET", f"/actions/runs/{int(run_id)}/jobs") or {}
    out = []
    for job in body.get("jobs", []):
        for step in job.get("steps", []):
            out.append({"name": step["name"], "status": step["status"], "conclusion": step.get("conclusion"),
                        "number": step.get("number")})
    return out


# --- keys ---------------------------------------------------------------------
def keys_set() -> dict[str, bool]:
    body = _request("GET", "/actions/secrets?per_page=100") or {}
    present = {s["name"] for s in body.get("secrets", [])}
    return {name: name in present for name in KEY_NAMES}


def set_key(name: str, value: str) -> None:
    if name not in KEY_NAMES:
        raise GitHubError("That is not one of the keys the pipeline uses.")
    value = (value or "").strip()
    if not 8 <= len(value) <= 400 or any(c.isspace() for c in value):
        raise GitHubError("That does not look like an API key (no spaces, 8-400 characters).")
    from nacl import encoding, public  # imported here so a server without PyNaCl still starts

    key = _request("GET", "/actions/secrets/public-key")
    sealed = public.SealedBox(public.PublicKey(key["key"].encode("utf-8"), encoding.Base64Encoder()))
    encrypted = base64.b64encode(sealed.encrypt(value.encode("utf-8"))).decode("utf-8")
    _request("PUT", f"/actions/secrets/{name}", {"encrypted_value": encrypted, "key_id": key["key_id"]})


# --- small JSON files in the repository -------------------------------------------
DECISIONS_FILE = "data/batch_decisions.json"


def read_json(path: str, missing=None) -> tuple:
    """A JSON file in the repository and its version (needed to save it back)."""
    try:
        body = _request("GET", f"/contents/{path}?ref={config()['branch']}")
    except GitHubError as exc:
        if missing is not None and "cannot find" in str(exc):
            return missing, None
        raise
    return json.loads(base64.b64decode(body["content"]).decode("utf-8")), body.get("sha")


def write_json(path: str, value, sha: str | None, message: str) -> None:
    content = base64.b64encode((json.dumps(value, indent=2) + "\n").encode("utf-8")).decode("utf-8")
    payload = {"message": message[:200], "content": content, "branch": config()["branch"]}
    if sha:
        payload["sha"] = sha
    _request("PUT", f"/contents/{path}", payload)


def read_settings() -> tuple[dict, str | None]:
    return read_json(SETTINGS_FILE)


def save_settings(settings: dict, sha: str | None, by: str) -> None:
    write_json(SETTINGS_FILE, settings, sha, f"Pipeline settings changed by {by[:100]} in the admin panel")


# Visitor reviews approved on the live site. Each press of the button writes a NEW file, and only the
# pipeline writes added.json, so the panel and a running pipeline never edit the same file.
VISITOR_QUEUE_DIR = "data/visitor_queue"
VISITOR_ADDED_FILE = f"{VISITOR_QUEUE_DIR}/added.json"


def queue_visitor_reviews(entries: list[dict], by: str) -> str:
    """Write approved reviews for the next pipeline run to add. Returns the file's path."""
    import secrets
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    path = f"{VISITOR_QUEUE_DIR}/q{now.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}.json"
    write_json(path, {"queued_by": by[:100], "queued_at_utc": now.isoformat(timespec="seconds"), "reviews": entries},
               None, f"{len(entries)} approved visitor review(s) queued by {by[:100]} in the admin panel")
    return path


def visitor_reviews_added() -> dict:
    """{review id: {"batch", "at_utc", "note"}} for every queued review a pipeline run has added."""
    added, _sha = read_json(VISITOR_ADDED_FILE, missing={})
    return added


def queue_batch_decision(batch: str, action: str, by: str) -> int:
    """Record accept / undo / restore for the next pipeline run to apply. Returns how many are waiting."""
    from datetime import datetime, timezone

    decisions, sha = read_json(DECISIONS_FILE, missing=[])
    decisions.append({"batch": batch, "action": action, "by": by[:100],
                      "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "applied": None})
    write_json(DECISIONS_FILE, decisions, sha, f"Batch {action} of {batch} requested by {by[:100]} in the admin panel")
    return sum(1 for d in decisions if not d.get("applied"))
