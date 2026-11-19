"""The district officer's toolkit: register, nominations, decisions, brief.

Master plan section 3 ("DC nomination toolkit", CORE): Deputy Commissioners
have been asked to identify new tourist destinations in their districts. For
one district this serves, side by side:

  * the district's own official list (its portal's দর্শনীয় স্থান page), each
    spot with how much travellers in our data actually talk about it;
  * reviewed places the official list does not include;
  * gem candidates found in reviews written in the district, with the
    reviewers' own sentences, fragility, whether the official list has them,
    and their verification state;
  * names on no list at all, found by their shape (open-set discovery);
  * review volume by year.

Every route needs an owner sign-in (the admin panel's token). The register
holds `sensitive` and unverified items, which must never reach the public site.

Decisions go through scripts/verification_queue.py's append-only log, so the
toolkit records exactly what the command line does: who (from the token, never
the request body), when, which state, and a required reason. States shown here
are read from that log live; the public site reflects them after the next
database rebuild, which is when they are re-checked as a whole.
"""

from __future__ import annotations

import importlib
import sqlite3
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend import db
from backend.routers.admin import no_store, require_admin

REPO_ROOT = Path(__file__).resolve().parents[2]

router = APIRouter(prefix="/api/officer", tags=["officer"], dependencies=[Depends(no_store)])

EVIDENCE_PER_GEM = 3


def _queue():
    scripts = str(REPO_ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    return importlib.import_module("verification_queue")


def _live_states() -> dict[str, dict]:
    vq = _queue()
    return vq.current_states(vq.read_log())


def _district(conn: sqlite3.Connection, name: str) -> dict:
    row = db.one(conn, "SELECT * FROM district_coverage WHERE LOWER(district) = LOWER(?)", [name])
    if row is None:
        raise HTTPException(status_code=404, detail=f"no district {name!r}")
    return row


@router.get("/districts")
def districts(conn: sqlite3.Connection = Depends(db.get_conn), _: str = Depends(require_admin)) -> dict:
    """Every district with its official-list size and how much is waiting for a decision."""
    rows = db.rows(conn, "SELECT district, division, places, reviews, status FROM district_coverage "
                         "ORDER BY division, district")
    official = {r["district"]: r for r in db.rows(
        conn, "SELECT district, COUNT(*) AS official_spots, SUM(match != 'none') AS mentioned "
              "FROM official_spots GROUP BY district")}
    waiting = {r["found_in_district"]: r["n"] for r in db.rows(
        conn, "SELECT m.found_in_district, COUNT(DISTINCT g.entity_id) AS n FROM v_mention_evidence m "
              "JOIN gems g ON g.entity_id = m.entity_id GROUP BY m.found_in_district")}
    for r in rows:
        r.update(official_spots=(official.get(r["district"]) or {}).get("official_spots", 0),
                 official_mentioned=(official.get(r["district"]) or {}).get("mentioned", 0),
                 gem_candidates=waiting.get(r["district"], 0))
    return {"districts": rows}


@router.get("/district/{district}")
def district_register(district: str, conn: sqlite3.Connection = Depends(db.get_conn),
                      _: str = Depends(require_admin)) -> dict:
    """Everything an officer needs to nominate, verify or protect places in one district."""
    info = _district(conn, district)
    name = info["district"]
    live = _live_states()

    official = db.rows(conn, "SELECT title, location, transportation, publish_date, detail_url, match, "
                             "traveller_id, traveller_name, traveller_kind FROM official_spots "
                             "WHERE district = ? ORDER BY match = 'none', title", [name])
    corpus_reviews = {r["place_name"]: r["review_count"] for r in db.rows(
        conn, "SELECT place_name, review_count FROM v_place_stats WHERE district = ?", [name])}
    entity_reviews = {r["entity_id"]: r["n_reviews"] for r in db.rows(
        conn, "SELECT entity_id, n_reviews FROM v_entity_evidence")}
    for o in official:
        o["traveller_reviews"] = (corpus_reviews.get(o["traveller_name"]) if o["traveller_kind"] == "reviewed_place"
                                  else entity_reviews.get(o["traveller_id"])) or 0

    linked = {r["traveller_id"] for r in db.rows(conn, "SELECT traveller_id FROM official_links WHERE district = ?",
                                                 [name])}
    popularity = {r["place_name"]: r["google_review_count"] for r in db.rows(
        conn, "SELECT place_name, google_review_count FROM place_popularity")}
    not_listed = [dict(p, google_reviews=popularity.get(p["place_name"])) for p in db.rows(
        conn, "SELECT place_name, place_kind, review_count, avg_review_rating, last_review_date "
              "FROM v_place_stats WHERE district = ? ORDER BY review_count DESC", [name])
        if p["place_name"] not in linked and p["place_kind"] == "attraction"]

    fragility = {r["name"].lower(): r for r in db.rows(conn, "SELECT * FROM fragility_flags")}
    candidates = db.rows(
        conn,
        "SELECT g.entity_id, g.canonical_name, g.gem_score, g.visibility, g.visibility_reason, "
        "       g.already_official, g.on_official_list, g.official_titles, g.state, g.freshness, "
        "       g.last_evidence_year, COUNT(DISTINCT m.review_id) AS reviews_here "
        "FROM v_gems g JOIN v_mention_evidence m ON m.entity_id = g.entity_id "
        "WHERE m.found_in_district = ? GROUP BY g.entity_id "
        "ORDER BY g.already_official, reviews_here DESC, g.gem_score DESC", [name])
    for c in candidates:
        decision = live.get(c["entity_id"])
        if decision:
            c.update(state=decision["state"], decided_by=decision["decided_by"],
                     decided_at_utc=decision["decided_at_utc"], decision_reason=decision["reason"])
        flag = fragility.get(c["canonical_name"].lower(), {})
        c.update(fragility=flag.get("fragility", "unknown"),
                 fragility_detail="; ".join(filter(None, [flag.get("protected_areas"),
                                                         flag.get("eca") and f"ECA: {flag['eca']}"])) or None,
                 suggested_state=flag.get("suggested_state") or None)
        c["evidence"] = db.rows(
            conn, "SELECT sentence, language, found_in_place, review_date FROM v_mention_evidence "
                  "WHERE entity_id = ? AND found_in_district = ? ORDER BY review_date DESC LIMIT ?",
            [c["entity_id"], name, EVIDENCE_PER_GEM])

    unlisted = db.rows(conn, "SELECT candidate, spellings, n_reviews, district_share, found_in, "
                             "example_sentence, decision FROM unlisted_candidates "
                             "WHERE top_district = ? AND status = 'new' ORDER BY n_reviews DESC", [name])
    trends = db.rows(
        conn, "SELECT r.review_year AS year, COUNT(*) AS reviews, "
              "SUM(l.language_label IN ('bn', 'bn-latn', 'mixed')) AS bangla_or_banglish "
              "FROM reviews r JOIN places p ON p.place_id = r.place_id "
              "LEFT JOIN review_language l ON l.review_id = r.review_id "
              "WHERE p.district = ? AND r.review_year IS NOT NULL GROUP BY r.review_year ORDER BY year", [name])
    return {
        "district": info,
        "official": official,
        "official_summary": {"spots": len(official), "mentioned": sum(o["match"] != "none" for o in official)},
        "reviewed_not_listed": not_listed,
        "candidates": candidates,
        "unlisted": unlisted,
        "trends": trends,
        "states": _queue().VERIFICATION_STATES,
        "state_help": _queue().VERIFICATION_HELP,
    }


class DecisionIn(BaseModel):
    entity_id: str = Field(..., min_length=1, max_length=40)
    state: str = Field(..., min_length=1, max_length=20)
    reason: str = Field(..., min_length=3, max_length=500)


@router.post("/decide")
def decide(payload: DecisionIn, conn: sqlite3.Connection = Depends(db.get_conn),
           name: str = Depends(require_admin)) -> dict:
    """Record a verification decision; the officer's email comes from the sign-in."""
    vq = _queue()
    known = {r["entity_id"] for r in db.rows(conn, "SELECT entity_id FROM gems")}
    if payload.entity_id not in known:
        raise HTTPException(status_code=404, detail=f"no gem {payload.entity_id!r}")
    try:
        vq.record_decision(payload.entity_id, payload.state, name, payload.reason.strip(), known)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"entity_id": payload.entity_id, **_live_states()[payload.entity_id],
            "note": "Recorded. The public site shows it after the next database rebuild."}
