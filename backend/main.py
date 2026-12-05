"""Phase 8 — TouristinBD backend API.

Read-only FastAPI service over `data/touristinbd.db`, which is built from the
Phase 2-7 pipeline artifacts by `scripts/build_phase8_database.py`.

Run:
    .venv/bin/python -m backend.main            # or
    .venv/bin/uvicorn backend.main:app --reload --port 8000

Interactive docs: http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import os
from pathlib import Path

# The owner pastes keys into .env (GITHUB_TOKEN, GITHUB_REPO, SUPABASE_URL, ...); a host such as
# Render sets them as environment variables instead, which always win over the file.
def _load_env_file(path: Path) -> None:
    """KEY=value lines; # comments and blank lines skipped; quotes around a value removed.
    Read here rather than with python-dotenv, which the slim deployment does not install."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def _running_a_test() -> bool:
    """A test script (scripts/test_*.py) must never reach the owner's real GitHub repository or
    Supabase project: with the keys loaded, the admin panel's tests would commit to the repository.
    Tests run without .env, exactly as they do on GitHub's CI."""
    import sys
    return Path(sys.argv[0] if sys.argv else "").name.startswith("test_")


if not _running_a_test():
    _load_env_file(Path(__file__).resolve().parents[1] / ".env")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend import db
from backend.routers import (
    admin,
    analytics,
    browse,
    chat,
    discovery,
    entities,
    gems,
    itinerary,
    meta,
    places,
    research,
    reviews,
    submissions,
    taxonomy,
    valve,
    nearby,
    tiers,
    alerts,
    changes,
    account,
)

DESCRIPTION = """
Read-only API over the TouristinBD review corpus and its preference taxonomy.

**Pipeline lineage**: raw scrapes → cleaned reviews (Phase 2) → BERTopic topics
(Phase 3) → 4-stage LLM preference classification (Phase 4) → bidirectional
validation (Phase 5) → sensitivity analysis (Phase 6) → aggregates (Phase 7) →
this API (Phase 8).

Every aggregate is a SQL view, so re-running the pipeline with more reviews and
rebuilding the database refreshes all endpoints with no code change.
"""

app = FastAPI(
    title="TouristinBD API",
    version="1.0.0",
    description=DESCRIPTION,
    openapi_tags=[
        {"name": "meta", "description": "Health, build provenance, dataset overview."},
        {"name": "places", "description": "Places and cities with review statistics."},
        {"name": "reviews", "description": "Review-level retrieval and filtering."},
        {"name": "taxonomy", "description": "Topics and the preference hierarchy."},
        {"name": "analytics", "description": "Aggregates equivalent to the Phase 7 tables."},
        {"name": "research", "description": "Phase 5 validation and Phase 6 sensitivity."},
        {"name": "discovery", "description": "Search, preference ranking, place comparison."},
        {"name": "gems", "description": "Hidden-gem register, map points, what each place offers, and how fresh the evidence is."},
        {"name": "browse", "description": "Division -> district -> where to go, what to eat, what to do, access and tips."},
        {"name": "valve", "description": "Pressure valve: quieter, non-fragile, public alternatives to a full, closed or out-of-season place."},
        {"name": "itinerary", "description": "Day-by-day trip planning on review evidence."},
        {"name": "chat", "description": "Retrieval-based chatbot built on the discovery endpoints."},
        {"name": "admin", "description": "Owner-only: sign in, approve or reject visitor reviews, add them to the dataset."},
        {"name": "submissions", "description": "Visitor reviews: saved as pending in their own folder until a person approves them."},
    ],
)

# The frontend demo is opened straight from disk (file://) and later served from
# a different host, so allow any origin — the API is read-only except for /api/chat and /api/submissions
# (which only ever writes to its own pending folder).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(db.DatabaseUnavailable)
async def db_unavailable_handler(_: Request, exc: db.DatabaseUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


# Phase 11: the frontend is plain static files with no build step, so the same
# service can serve both the API and the interface — one process, one URL, which
# is what the Phase 12 deployment relies on. Opening frontend/index.html straight
# from disk still works; the page falls back to http://127.0.0.1:8000 then.
FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
FRONTEND_AVAILABLE = (FRONTEND_DIR / "index.html").exists()

if FRONTEND_AVAILABLE:
    app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


@app.get("/admin", include_in_schema=False)
def admin_page() -> RedirectResponse:
    """The owners' page. It is just static HTML; every action it takes needs a login."""
    return RedirectResponse(url="/app/admin.html")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """The interface when it is present, the API docs otherwise."""
    return RedirectResponse(url="/app/" if FRONTEND_AVAILABLE else "/docs")


app.include_router(meta.router)
app.include_router(places.router)
app.include_router(reviews.router)
app.include_router(taxonomy.router)
app.include_router(analytics.router)
app.include_router(research.router)
app.include_router(discovery.router)
app.include_router(entities.router)
app.include_router(gems.router)
app.include_router(browse.router)
app.include_router(valve.router)
app.include_router(nearby.router)
app.include_router(tiers.router)
app.include_router(alerts.router)
app.include_router(changes.router)
app.include_router(account.router)
app.include_router(itinerary.router)
app.include_router(chat.router)
app.include_router(submissions.router)
app.include_router(admin.router)


def run() -> None:
    """Entry point for local runs and for the Phase 12 container.

    HOST/PORT come from the environment because managed hosts (Render, Fly,
    Railway, Cloud Run) assign the port at start-up and require binding to
    0.0.0.0; the local default stays loopback-only.
    """
    import uvicorn

    try:
        info = db.check_schema()
        print(
            f"database ready — schema v{info['schema_version']}, "
            f"built {info['built_at_utc']}"
        )
    except db.DatabaseUnavailable as exc:
        print(f"WARNING: {exc}")

    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"serving on http://{host}:{port}  (interface at /app/, docs at /docs)")
    uvicorn.run("backend.main:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    run()
