"""Admin panel API — for the website's owners only.

Every route except `login` needs a valid owner token (`Authorization: Bearer ...`).
The owner's email always comes from the token, never from the request body, so a
decision is recorded under the address that is really signed in. Owners share one
password and each signs in with their own email (see backend/admin_auth.py).

What an owner can do: read pending reviews, approve (a new place also needs a
division) or reject with a reason, and add approved reviews to the dataset. On a
computer without a GitHub connection the last one runs the pipeline in a
background thread and reports progress (one run at a time). On the live site it
sends the approved reviews to the repository instead, and the next pipeline run
adds them.
"""

from __future__ import annotations

import importlib
import json
import re
import subprocess
import importlib.util
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend import admin_auth, submissions

REPO_ROOT = Path(__file__).resolve().parents[2]

# Packages the pipeline steps need. A slim public deployment may not have them.
PIPELINE_PACKAGES = ("rapidfuzz", "sklearn", "vaderSentiment", "langdetect")


def no_store(response: Response) -> None:
    """Admin responses hold private text; tell browsers and proxies not to keep them."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(no_store)])


def _token_of(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    return value.strip() if scheme.lower() == "bearer" and value.strip() else None


def require_admin(request: Request) -> str:
    """The logged-in owner's name, or a 401."""
    name = admin_auth.sessions.get(_token_of(request))
    if not name:
        raise HTTPException(status_code=401, detail="Please sign in.", headers={"WWW-Authenticate": "Bearer"})
    return name


# --- sign in / out ----------------------------------------------------------


class LoginIn(BaseModel):
    email: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1, max_length=300)


@router.post("/login")
def login(payload: LoginIn, request: Request) -> dict:
    if not admin_auth.enabled():
        raise HTTPException(
            status_code=503,
            detail="The admin panel is switched off because no owner password and email have been set up yet. "
                   "On the server run: python scripts/manage_admins.py set-password  and  "
                   "python scripts/manage_admins.py add-owner EMAIL",
        )
    client = request.client.host if request.client else "unknown"
    name_key = payload.email.strip().lower()
    if admin_auth.client_guard.blocked(client) or admin_auth.name_guard.blocked(name_key):
        raise HTTPException(status_code=429, detail="Too many failed sign-in attempts. Please wait 15 minutes and try again.")

    name = admin_auth.verify(payload.email, payload.password)
    if not name:
        admin_auth.client_guard.fail(client)
        admin_auth.name_guard.fail(name_key)
        # Same message for "not an owner's email" and "wrong password".
        raise HTTPException(status_code=401, detail="Wrong email or password.")

    admin_auth.name_guard.clear(name_key)
    token, expires = admin_auth.sessions.create(name)
    return {
        "token": token,
        "email": name,
        "expires_at_utc": datetime.fromtimestamp(expires, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "divisions": submissions.DIVISIONS,
    }


@router.post("/logout")
def logout(request: Request, _: str = Depends(require_admin)) -> dict:
    admin_auth.sessions.revoke(_token_of(request))
    return {"ok": True}


@router.get("/me")
def me(name: str = Depends(require_admin)) -> dict:
    return {"email": name, "divisions": submissions.DIVISIONS}


# --- reviews ------------------------------------------------------------------


def _public_record(record: dict) -> dict:
    return {k: v for k, v in record.items() if k != "text_hash"}


_added_sync = {"at": 0.0}


def _sync_added() -> None:
    """Mark as added every queued review a pipeline run has added (read from the repository at most once a minute)."""
    if not gh.configured() or time.time() - _added_sync["at"] < 60:
        return
    _added_sync["at"] = time.time()
    if not any(r.get("queued_at_utc") for r in submissions.list_submissions("approved")):
        return
    try:
        submissions.record_added(gh.visitor_reviews_added())
    except gh.GitHubError:
        pass  # GitHub problems are shown in the Pipeline box; this is tried again a minute later


@router.get("/summary")
def summary(_: str = Depends(require_admin)) -> dict:
    _sync_added()
    counts = {state: len(list(submissions.folder(state).glob("V*.json"))) for state in submissions.STATES}
    approved = submissions.list_submissions("approved")
    return {"counts": counts, "ingest": _job_snapshot(),
            # "pipeline": this server adds approved reviews through the next pipeline run (the live site);
            # "here": it adds them itself (a computer with the research packages and no GitHub connection).
            "mode": "pipeline" if gh.configured() else "here",
            "queued": sum(1 for r in approved if r.get("queued_at_utc")),
            "waiting": sum(1 for r in approved if not r.get("queued_at_utc"))}


@router.get("/submissions")
def list_reviews(status: str = "pending", _: str = Depends(require_admin)) -> dict:
    if status != "all" and status not in submissions.STATES:
        raise HTTPException(status_code=422, detail=f"status must be one of: all, {', '.join(submissions.STATES)}")
    rows = submissions.list_submissions(None if status == "all" else status)
    return {"status": status, "total": len(rows), "items": [_public_record(r) for r in rows]}


@router.get("/submissions/{submission_id}")
def get_review(submission_id: str, _: str = Depends(require_admin)) -> dict:
    try:
        record, _path = submissions.find(submission_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="No such review.") from None
    return _public_record(record)


class ApproveIn(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)
    division: str | None = Field(None, max_length=40)
    district: str | None = Field(None, max_length=80)
    city: str | None = Field(None, max_length=80)


class RejectIn(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)


def _decide(submission_id: str, state: str, by: str, reason: str, geography: dict | None = None) -> dict:
    try:
        record = submissions.decide(submission_id, state, by, reason, geography)
    except KeyError:
        raise HTTPException(status_code=404, detail="No such review.") from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return _public_record(record)


@router.post("/submissions/{submission_id}/approve")
def approve(submission_id: str, payload: ApproveIn, name: str = Depends(require_admin)) -> dict:
    geography = {"division": payload.division, "district": payload.district, "city": payload.city}
    return _decide(submission_id, "approved", name, payload.reason, geography)


@router.post("/submissions/{submission_id}/reject")
def reject(submission_id: str, payload: RejectIn, name: str = Depends(require_admin)) -> dict:
    return _decide(submission_id, "rejected", name, payload.reason)


# --- add approved reviews to the dataset ---------------------------------------

_job_lock = threading.Lock()
_job: dict = {"state": "idle"}


def _job_snapshot() -> dict:
    with _job_lock:
        snap = dict(_job)
        snap["steps"] = [dict(s) for s in _job.get("steps", [])]
        snap["log"] = list(_job.get("log", []))[-60:]
        return snap


def _scripts_module():
    scripts = str(REPO_ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    return importlib.import_module("process_submissions")


class IngestIn(BaseModel):
    offline: bool = False       # skip live OpenStreetMap / Wikidata lookups
    skip_funnel: bool = False   # only add + clean; skip the later pipeline steps


def _run_job(by: str, offline: bool, skip_funnel: bool) -> None:
    def report(line: str) -> None:
        with _job_lock:
            _job.setdefault("log", []).append(str(line))
            del _job["log"][:-200]

    def on_step(label: str, status: str, detail: str | None) -> None:
        with _job_lock:
            steps = _job.setdefault("steps", [])
            step = next((s for s in steps if s["label"] == label), None)
            if step is None:
                step = {"label": label, "status": status}
                steps.append(step)
            step["status"] = status
            if detail:
                step["detail"] = detail[-600:]

    try:
        outcome = _scripts_module().run_ingest(offline=offline, skip_funnel=skip_funnel,
                                               report=report, on_step=on_step)
        final = "done" if outcome["ok"] else "failed"
        with _job_lock:
            _job.update(state=final, result=outcome, error=outcome.get("error"),
                        finished_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    except Exception as exc:  # the thread must always finish with a visible result
        with _job_lock:
            _job.update(state="failed", error=f"{type(exc).__name__}: {exc}",
                        finished_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


def _queue_for_pipeline(owner: str) -> dict:
    """The live site has neither the research packages nor a disk that lasts, so approved reviews are written
    to the repository and the next pipeline run adds them (scripts/process_submissions.py --from-queue)."""
    waiting = submissions.waiting_to_queue()
    if not waiting:
        raise HTTPException(status_code=400, detail="There are no approved reviews waiting to be added.")
    for r in waiting:
        if r["is_new_place"] and not (r.get("geography") or {}).get("division"):
            raise HTTPException(status_code=422, detail=f"{r['place_name']} is a new place without a division: "
                                                        "approve it again and choose its division.")
    try:
        where = gh.queue_visitor_reviews([submissions.queue_entry(r) for r in waiting], owner)
    except gh.GitHubError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    for r in waiting:
        submissions.mark_queued(r["id"], owner, where)
    return {"state": "queued", "queued": len(waiting), "file": where,
            "next": "Sent. The next pipeline run adds them (a free refresh is enough); then they show on the site."}


@router.post("/ingest", status_code=202)
def start_ingest(payload: IngestIn, name: str = Depends(require_admin)) -> dict:
    if gh.configured():
        return _queue_for_pipeline(name)
    if not submissions.list_submissions("approved"):
        raise HTTPException(status_code=400, detail="There are no approved reviews waiting to be added.")
    if not payload.skip_funnel:
        missing = [m for m in PIPELINE_PACKAGES if importlib.util.find_spec(m) is None]
        if missing:
            raise HTTPException(
                status_code=400,
                detail="This server is missing packages the pipeline needs "
                       f"({', '.join(missing)}). Install requirements.txt, or tick \"only add and clean\".",
            )
    with _job_lock:
        if _job.get("state") == "running":
            raise HTTPException(status_code=409, detail="An ingest is already running.")
        _job.clear()
        _job.update(state="running", by=name, offline=payload.offline, skip_funnel=payload.skip_funnel,
                    started_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), steps=[], log=[])
    threading.Thread(target=_run_job, args=(name, payload.offline, payload.skip_funnel), daemon=True).start()
    return _job_snapshot()


@router.get("/ingest/status")
def ingest_status(_: str = Depends(require_admin)) -> dict:
    return _job_snapshot()


# --- review batches: integrity reports, spot-checks, accept / undo / restore ----
# Every scraped batch passes scripts/batch_checks.py on its way in. These routes
# show what the checks found and let an owner reverse any batch. Moving a batch
# changes which files Phase 2 reads, so each move re-runs Phase 2 in the
# background; the later pipeline steps run from the pipeline button.

_BATCH_NAME = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_batch_job: dict = {}
_batch_lock = threading.Lock()


def _batch_checks():
    scripts = str(REPO_ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    return importlib.import_module("batch_checks")


def _valid_batch(name: str) -> str:
    if not _BATCH_NAME.match(name or ""):
        raise HTTPException(status_code=422, detail="A batch name has only letters, digits, - and _.")
    return name


def _rerun_phase2(label: str) -> None:
    try:
        result = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "run_phase2_preprocessing.py")],
                                cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        state = "done" if result.returncode == 0 else "failed"
        detail = (result.stdout if result.returncode == 0 else result.stderr or result.stdout)[-600:]
    except Exception as exc:  # the thread must always finish with a visible result
        state, detail = "failed", f"{type(exc).__name__}: {exc}"
    with _batch_lock:
        _batch_job.update(state=state, detail=detail,
                          finished_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


@router.get("/batches")
def list_batches(_: str = Depends(require_admin)) -> dict:
    bc = _batch_checks()
    with _batch_lock:
        job = dict(_batch_job)
    return {"items": bc.list_batches(), "ledger": bc.read_ledger().tail(50).to_dict(orient="records"),
            "job": job or None}


@router.get("/batches/{name}/spotcheck")
def batch_spotcheck(name: str, _: str = Depends(require_admin)) -> dict:
    bc = _batch_checks()
    try:
        sample = bc.read_spotcheck(_valid_batch(name))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"batch": name, "items": sample.to_dict(orient="records")}


@router.post("/batches/{name}/{action}", status_code=202)
def move_batch(name: str, action: str, owner: str = Depends(require_admin)) -> dict:
    bc = _batch_checks()
    fn = {"accept": bc.accept_held, "undo": bc.undo, "restore": bc.restore}.get(action)
    if fn is None:
        raise HTTPException(status_code=404, detail="Unknown action. Use accept, undo or restore.")
    if gh.configured():
        # The live site's disk is not the repository: record the decision on GitHub,
        # and the next pipeline run carries it out (scripts/batch_checks.py --apply-decisions).
        try:
            waiting = gh.queue_batch_decision(_valid_batch(name), action, owner)
        except gh.GitHubError as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        return {"batch": name, "action": action, "queued": True, "waiting": waiting,
                "next": "Recorded. It is carried out at the start of the next pipeline run."}
    with _batch_lock:
        if _batch_job.get("state") == "running":
            raise HTTPException(status_code=409, detail="A batch change is still being applied. Try again shortly.")
        try:
            moved = fn(_valid_batch(name), by=owner)
        except (FileNotFoundError, FileExistsError) as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        _batch_job.clear()
        _batch_job.update(state="running", batch=name, action=action, by=owner,
                          started_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    threading.Thread(target=_rerun_phase2, args=(f"{action} {name}",), daemon=True).start()
    return {"batch": name, "action": action, "now_in": moved.parent.name,
            "next": "Phase 2 is re-running now. Run the pipeline afterwards so gems and the map catch up."}


# --- the pipeline: settings, keys, estimate, run, progress ---------------------
# The "Run the pipeline" button. Runs happen on GitHub Actions (.github/workflows/
# pipeline.yml), because the research steps need more than a free web host has.
# Settings live in config/pipeline_settings.json in the repository; keys live in
# GitHub's encrypted secrets and never come back to this server.
from backend import github_actions as gh  # noqa: E402
from backend import key_checks  # noqa: E402


def _pipeline():
    scripts = str(REPO_ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    return importlib.import_module("run_pipeline")


def _clean_settings(raw: dict) -> dict:
    rp = _pipeline()
    clean = json.loads(json.dumps(rp.DEFAULT_SETTINGS))
    for key, value in (raw or {}).items():
        if key not in clean:
            continue  # unknown keys are dropped, never stored
        if isinstance(clean[key], dict) and isinstance(value, dict):
            clean[key].update({k: v for k, v in value.items() if k in clean[key]})
        else:
            clean[key] = value
    problems = rp.validate_settings(clean)
    if problems:
        raise HTTPException(status_code=422, detail="; ".join(problems))
    return clean


def _current_settings() -> tuple[dict, str | None, str]:
    """Settings, their GitHub version, and where they came from."""
    if gh.configured():
        stored, sha = gh.read_settings()
        return _clean_settings(stored), sha, "github"
    return _pipeline().load_settings(), None, "local file"


class SettingsIn(BaseModel):
    settings: dict


class KeyIn(BaseModel):
    value: str = Field(..., min_length=1, max_length=400)


class RunIn(BaseModel):
    confirm: bool = False
    # "Refresh without collecting": never spends, never needs a confirmation.
    free_only: bool = False


@router.get("/pipeline")
def pipeline_overview(_: str = Depends(require_admin)) -> dict:
    rp = _pipeline()
    out: dict = {"connected": gh.configured(), "repo": gh.config()["repo"] or None,
                 "branch": gh.config()["branch"] if gh.configured() else None, "error": None,
                 "keys": None, "runs": [], "key_help": gh.KEY_NAMES}
    try:
        settings, _sha, source = _current_settings()
    except gh.GitHubError as exc:
        settings, source, out["error"] = rp.load_settings(), "local file", str(exc)
    out.update(settings=settings, settings_source=source, estimate=rp.estimate(settings),
               steps=[{"id": s.id, "label": s.label, "uses": s.uses, "skip": reason}
                      for s, reason in rp.plan(settings, allow_paid=False)])
    out["last_run"], out["failed_imports"] = None, []
    if gh.configured() and not out["error"]:
        try:
            out["keys"] = gh.keys_set()
            out["runs"] = gh.recent_runs(8)
            out["last_run"], _ = gh.read_json(LAST_RUN_FILE, missing={})
            out["failed_imports"], _ = gh.read_json(FAILED_IMPORTS_FILE, missing=[])
        except gh.GitHubError as exc:
            out["error"] = str(exc)
    else:
        if (REPO_ROOT / LAST_RUN_FILE).exists():
            out["last_run"] = json.loads((REPO_ROOT / LAST_RUN_FILE).read_text(encoding="utf-8"))
        if (REPO_ROOT / FAILED_IMPORTS_FILE).exists():
            out["failed_imports"] = json.loads((REPO_ROOT / FAILED_IMPORTS_FILE).read_text(encoding="utf-8"))
    return out


# The summary the last GitHub run saved: review counts before and after, and its warnings
# (a collected batch that failed to import, say), which must not hide behind a green run.
# A run that stopped early saves one too, saying where it stopped and what it kept.
LAST_RUN_FILE = "data/pipeline_runs/latest.json"
# Paid batches that failed to import; each pipeline run tries them again (scripts/import_apify_dataset.py).
FAILED_IMPORTS_FILE = "data/pipeline_runs/failed_imports.json"


@router.post("/pipeline/failed-imports/{index}/retry")
def retry_failed_import(index: int, owner: str = Depends(require_admin)) -> dict:
    """Queue a paid batch that was given up on for one more try at the next run, while Apify still keeps it."""
    def requeue(entries: list) -> dict:
        if not 0 <= index < len(entries):
            raise HTTPException(status_code=404, detail="There is no such failed import.")
        entry = entries[index]
        if entry.get("status") not in ("gave up", "needs a person"):
            raise HTTPException(status_code=409, detail=f"This batch is {entry.get('status')}; nothing to do.")
        if not all(p.get("dataset_id") for p in entry.get("parts", [])):
            raise HTTPException(status_code=409, detail="Apify did not say where it stored this batch, so it cannot "
                                                        "be imported again from here.")
        at = datetime.fromisoformat(str(entry.get("at")).replace("Z", "+00:00"))
        if (datetime.now(timezone.utc) - at).total_seconds() > 6.5 * 86400:
            raise HTTPException(status_code=409, detail="Apify deletes stored results after 7 days; this batch is gone.")
        entry.update(status="waiting", attempts=0, retry_requested_by=owner,
                     retry_requested_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        return entry

    if gh.configured():
        try:
            if any(r.get("status") != "completed" for r in gh.recent_runs(3)):
                raise HTTPException(status_code=409, detail="A pipeline run is in progress; try again when it ends.")
            entries, sha = gh.read_json(FAILED_IMPORTS_FILE, missing=[])
            entry = requeue(entries)
            gh.write_json(FAILED_IMPORTS_FILE, entries, sha,
                          f"Import of the {entry.get('source_name')} batch of {str(entry.get('at'))[:10]} "
                          f"queued again by {owner[:100]} in the admin panel")
        except gh.GitHubError as exc:
            raise HTTPException(status_code=502, detail=str(exc))
    else:
        path = REPO_ROOT / FAILED_IMPORTS_FILE
        entries = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        entry = requeue(entries)
        path.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"entry": entry, "next": "The next pipeline run (a free refresh is enough) tries to import it again."}


@router.put("/pipeline/settings")
def save_pipeline_settings(payload: SettingsIn, owner: str = Depends(require_admin)) -> dict:
    clean = _clean_settings(payload.settings)
    rp = _pipeline()
    if gh.configured():
        try:
            _old, sha = gh.read_settings()
            gh.save_settings(clean, sha, owner)
        except gh.GitHubError as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        where = "saved to GitHub"
    else:
        rp.SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        rp.SETTINGS_PATH.write_text(json.dumps(clean, indent=2) + "\n", encoding="utf-8")
        where = "saved to this computer (GitHub is not connected)"
    return {"settings": clean, "estimate": rp.estimate(clean), "saved": where}


@router.put("/pipeline/keys/{name}")
def save_pipeline_key(name: str, payload: KeyIn, _: str = Depends(require_admin)) -> dict:
    if name not in gh.KEY_NAMES:
        raise HTTPException(status_code=404, detail="That is not one of the keys the pipeline uses.")
    # A GitHub secret can never be read back, so this is the only moment the key can be tested.
    verdict, detail = key_checks.check(name, payload.value)
    if verdict == "refused":
        raise HTTPException(status_code=422, detail=f"Not saved: {detail}")
    try:
        gh.set_key(name, payload.value.strip())
    except gh.GitHubError as exc:
        raise HTTPException(status_code=502 if gh.configured() else 409, detail=str(exc))
    return {"name": name, "set": True, "check": verdict, "detail": detail}   # the value is never sent back


@router.post("/pipeline/run", status_code=202)
def start_pipeline(payload: RunIn, owner: str = Depends(require_admin)) -> dict:
    rp = _pipeline()
    if not gh.configured():
        # Say what is missing before showing any cost: nothing could start anyway.
        raise HTTPException(status_code=409, detail="GitHub is not connected yet: set GITHUB_TOKEN and GITHUB_REPO "
                                                    "on the server (see the handover guide).")
    try:
        settings, _sha, _source = _current_settings()
        cost = rp.estimate(settings)
        if cost["needs_confirmation"] and not payload.confirm and not payload.free_only:
            raise HTTPException(status_code=409, detail={"needs_confirmation": True, "estimate": cost})
        gh.start_run(owner, allow_paid=bool(payload.confirm and cost["needs_confirmation"] and not payload.free_only))
    except gh.GitHubError as exc:
        raise HTTPException(status_code=409 if not gh.configured() else 502, detail=str(exc))
    return {"started": True, "by": owner, "estimate": cost,
            "next": "The run takes about half an hour. Its steps appear below as GitHub works through them."}


@router.get("/pipeline/runs/{run_id}")
def pipeline_run_steps(run_id: int, _: str = Depends(require_admin)) -> dict:
    try:
        return {"run_id": run_id, "steps": gh.run_steps(run_id)}
    except gh.GitHubError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
