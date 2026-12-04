"""The pressure valve: when a place is full, closed or out of season, where else.

Master plan section 3, the flagship demo feature: "When Sajek is full, closed
or unsafe, or Saint Martin is out of season, suggest 2-3 verified nearby
alternatives with review evidence, access and season notes, and a fragility
tag." It is built from parts that already exist: place coordinates, the
preference profile of each place's reviews, the activities reviewers mention,
the places reviews mention together, Google review counts, the fragility flags
and the verification queue.

An alternative must be:

  * public: a reviewed place (on Google Maps by definition), or a gem a person
    has `verified`. Unverified gems appear only with include_unverified=true,
    labelled, for an officer's preview;
  * not fragile: nothing inside a protected area or an ECA, and nothing
    `limited`, `sensitive` or itself restricted. Sending a crowd to a fragile
    place is the harm the valve exists to prevent;
  * less crowded than where the crowd is: fewer Google reviews than the origin.

Among those, five terms with weights fixed in advance (VALVE_WEIGHTS), each
returned per alternative so a suggestion can be explained:

    nearby     exp(-km / 60), nothing beyond MAX_KM
    similar    preference-profile cosine (0.6) + shared activities (0.4)
    linked     reviews that mention both places (log-scaled)
    quieter    how much less reviewed than the origin (log-scaled)
    fresh      has a review in the recency window
"""

from __future__ import annotations

import math
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from backend import db

router = APIRouter(prefix="/api/pressure-valve", tags=["valve"])

VALVE_WEIGHTS = {"nearby": 0.30, "similar": 0.25, "linked": 0.20, "quieter": 0.15, "fresh": 0.10}
MAX_KM = 150.0
NEARBY_SCALE_KM = 60.0
PROMOTABLE = {"verified"}
SEASON_WORDS = ("best time", "season", "winter", "monsoon", "rainy", "summer", "november", "december",
                "january", "february", "march", "april", "may", "june", "july", "august", "september",
                "october", "বর্ষা", "শীত", "গ্রীষ্ম", "সময়")


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def cosine(a: dict, b: dict) -> float:
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return db.scalar(conn, "SELECT 1 FROM sqlite_master WHERE name = ?", [name]) is not None


def _status(conn: sqlite3.Connection) -> dict[str, dict]:
    if not _table_exists(conn, "place_status"):
        return {}
    return {r["place"].lower(): r for r in db.rows(conn, "SELECT * FROM place_status")}


def _fragility(conn: sqlite3.Connection) -> dict[str, dict]:
    if not _table_exists(conn, "fragility_flags"):
        return {}
    return {str(r["name"]).lower(): r for r in db.rows(conn, "SELECT * FROM fragility_flags")}


def restriction_now(status: dict | None, month: int) -> dict | None:
    """What the restriction means this month, or None if there is none."""
    if not status:
        return None
    open_months = [int(m) for m in str(status.get("months_open") or "").split("|") if m.strip()]
    overnight = [int(m) for m in str(status.get("months_overnight") or "").split("|") if m.strip()]
    closed = bool(open_months) and month not in open_months
    return {
        "status": status["status"],
        "closed_this_month": closed,
        "overnight_allowed": (month in overnight) if overnight else None,
        "daily_cap": status.get("daily_cap"),
        "permit": status.get("permit") or None,
        "note": status.get("note"),
        "as_of": status.get("as_of"),
        "source": status.get("source"),
    }


def _origin(conn: sqlite3.Connection, name: str) -> dict:
    place = db.one(conn, "SELECT p.place_id, p.place_name AS name, p.district, p.division, p.lat, p.lng "
                         "FROM places p WHERE LOWER(p.place_name) = LOWER(?)", [name])
    if place:
        place["kind"] = "reviewed_place"
        return place
    gem = db.one(conn, "SELECT entity_id, canonical_name AS name, lat, lng, divisions AS division "
                       "FROM gems WHERE LOWER(canonical_name) = LOWER(?) OR LOWER(entity_id) = LOWER(?)",
                 [name, name])
    if gem:
        gem.update(kind="gem", place_id=None, district=None)
        return gem
    raise HTTPException(status_code=404, detail=f"no place or gem called {name!r}")


@router.get("/places")
def valve_places(conn: sqlite3.Connection = Depends(db.get_conn)) -> dict:
    """Places with a recorded restriction, and the busiest reviewed places, to start from."""
    month = date.today().month
    restricted = [{"place": r["place"], **(restriction_now(r, month) or {})} for r in _status(conn).values()]
    busiest = db.rows(conn, "SELECT p.place_name, p.district, pop.google_review_count "
                            "FROM places p JOIN place_popularity pop ON pop.place_name = p.place_name "
                            "WHERE p.place_kind = 'attraction' AND p.lat IS NOT NULL "
                            "ORDER BY pop.google_review_count DESC LIMIT 12") \
        if _table_exists(conn, "place_popularity") else []
    return {"month": month, "restricted": restricted, "busiest": busiest}


@router.get("")
def pressure_valve(
    place: str = Query(..., description="The crowded, closed or out-of-season place, e.g. Sajek Valley"),
    conn: sqlite3.Connection = Depends(db.get_conn),
    k: int = Query(3, ge=1, le=10),
    month: int | None = Query(None, ge=1, le=12, description="Month to judge seasons by (default: this month)"),
    include_unverified: bool = Query(False, description="Kept for old links; gems now publish by the tier rules"),
    news: bool = Query(True, description="Skip alternatives with a news warning in the last 7 days (needs internet)"),
) -> dict:
    """2-3 quieter, non-fragile, public alternatives near a place, each with its evidence."""
    month = month or date.today().month
    origin = _origin(conn, place)
    statuses, fragility = _status(conn), _fragility(conn)
    popularity = {r["place_name"]: r["google_review_count"] for r in db.rows(
        conn, "SELECT place_name, google_review_count FROM place_popularity")} \
        if _table_exists(conn, "place_popularity") else {}
    origin_reviews = popularity.get(origin["name"]) or db.scalar(
        conn, "SELECT maps_review_count FROM gems WHERE LOWER(canonical_name) = LOWER(?)", [origin["name"]])

    profiles: dict[int, dict] = {}
    for r in db.rows(conn, "SELECT place_id, preference_id, review_count FROM v_venue_preference_rollup"):
        profiles.setdefault(r["place_id"], {})[r["preference_id"]] = r["review_count"]
    activities: dict[str, set] = {}
    for r in db.rows(conn, "SELECT place_name, entity_id FROM place_attributes WHERE entity_type = 'ACTIVITY'"):
        activities.setdefault(r["place_name"], set()).add(r["entity_id"])
    links: dict[str, int] = {}
    for r in db.rows(conn, "SELECT place_a, place_b, n_reviews FROM place_connections "
                           "WHERE LOWER(place_a) = LOWER(?) OR LOWER(place_b) = LOWER(?)",
                     [origin["name"], origin["name"]]):
        other = r["place_b"] if r["place_a"].lower() == origin["name"].lower() else r["place_a"]
        links[other] = max(links.get(other, 0), r["n_reviews"])
    max_link = max(links.values(), default=0)
    recent = {r["place_name"] for r in db.rows(
        conn, "SELECT DISTINCT p.place_name FROM reviews r JOIN places p ON p.place_id = r.place_id, "
              "(SELECT date(MAX(review_date), '-3 years') AS since FROM reviews) b WHERE r.review_date >= b.since")}

    origin_xy = (origin["lat"], origin["lng"]) if origin["lat"] is not None else None
    origin_profile = profiles.get(origin["place_id"], {})
    origin_acts = activities.get(origin["name"], set())

    pool = [dict(r, kind="reviewed_place", state="public") for r in db.rows(
        conn, "SELECT place_id, place_name AS name, district, division, lat, lng FROM places "
              "WHERE place_kind = 'attraction'")]
    # Gems publish by the tier rules, not by a person approving them (no yearly verifier): a place
    # found in reviews is an alternative when the rules call it a hidden gem or lesser-known.
    from backend.routers.tiers import tier_fields, tier_index  # tiers imports this module
    tiers = tier_index(conn)
    for g in db.rows(conn, "SELECT entity_id, canonical_name AS name, lat, lng, coord_source, state, visibility, "
                           "already_official, divisions FROM gems WHERE lat IS NOT NULL"):
        if g["name"] in {p["name"] for p in pool}:
            continue
        item = tiers["by_entity"].get(g["entity_id"])
        if item and item["kind"] == "mentioned_place" and item["tier"] in ("gem", "lesser_known"):
            pool.append(dict(g, kind="gem", place_id=None, district=item.get("district"), division=g["divisions"]))
    for c in pool:
        c.update(tier_fields(tiers["by_name"].get(c["name"].casefold())
                             or tiers["by_entity"].get(c.get("entity_id"))))

    held_back = {"fragile": [], "restricted": [], "not_quieter": [], "unverified": 0, "news_warning": []}
    from backend.routers.tiers import norm
    origin_key = norm(origin["name"])
    scored = []
    for c in pool:
        key = norm(c["name"])
        if key == origin_key or (min(len(key), len(origin_key)) >= 5
                                 and (key.startswith(origin_key) or origin_key.startswith(key)
                                      or key.replace(" ", "").startswith(origin_key.replace(" ", ""))
                                      or origin_key.replace(" ", "").startswith(key.replace(" ", "")))):
            continue  # "Lala Khal Zero Point" is Lalakhal itself, not somewhere else to go
        if origin_xy and c["lat"] is not None:
            distance = km(origin_xy, (c["lat"], c["lng"]))
            if distance > MAX_KM:
                continue
        elif c["name"] not in links:
            continue  # no coordinates and no co-mention: nothing says it is nearby
        else:
            distance = None
        flag = fragility.get(c["name"].lower(), {})
        if flag.get("fragility") in ("protected", "eca") or c.get("state") in ("limited", "sensitive", "rejected"):
            held_back["fragile"].append(c["name"])
            continue
        restriction = restriction_now(statuses.get(c["name"].lower()), month)
        if restriction:
            held_back["restricted"].append(c["name"])
            continue
        reviews = popularity.get(c["name"])
        if origin_reviews and reviews and reviews >= origin_reviews:
            held_back["not_quieter"].append(c["name"])
            continue
        if c.get("tier") == "popular" or c.get("tier") is None:
            held_back["not_quieter"].append(c["name"])
            continue

        terms = {
            "nearby": math.exp(-distance / NEARBY_SCALE_KM) if distance is not None else 0.0,
            "similar": 0.6 * cosine(origin_profile, profiles.get(c["place_id"], {}))
                       + 0.4 * jaccard(origin_acts, activities.get(c["name"], set())),
            "linked": math.log1p(links.get(c["name"], 0)) / math.log1p(max_link) if max_link else 0.0,
            "quieter": (1 - math.log1p(reviews) / math.log1p(origin_reviews)) if origin_reviews and reviews
                       else (1.0 if c["kind"] == "gem" else 0.5),
            "fresh": 1.0 if c["name"] in recent or c["kind"] == "gem" else 0.0,
        }
        score = sum(VALVE_WEIGHTS[t] * v for t, v in terms.items())
        scored.append({**c, "distance_km": round(distance, 1) if distance is not None else None,
                       "google_reviews": reviews, "score": round(score, 4),
                       "terms": {t: round(v, 3) for t, v in terms.items()},
                       "fragility": flag.get("fragility", "unknown"),
                       "managed_area": flag.get("managed_areas") or None,
                       "co_mentions": links.get(c["name"], 0)})
    scored.sort(key=lambda s: -s["score"])
    # Never send people somewhere the news says is blocked or unsafe this week. The origin's own
    # news warning becomes its "heads up" when there is no recorded restriction.
    warnings = _news_warnings([origin["name"]] + [s["name"] for s in scored[:3 * k]]) if news else {}
    chosen = []
    for alt in scored:
        if alt["name"] in warnings:
            held_back["news_warning"].append(alt["name"])
            continue
        chosen.append(alt)
        if len(chosen) == k:
            break
    for alt in chosen:
        alt.update(_evidence(conn, origin["name"], alt))
    origin_restriction = restriction_now(statuses.get(origin["name"].lower()), month) or warnings.get(origin["name"])
    origin_flag = fragility.get(origin["name"].lower(), {})
    return {
        "origin": {**{k_: origin.get(k_) for k_ in ("name", "kind", "district", "division", "lat", "lng")},
                   "google_reviews": origin_reviews, "restriction": origin_restriction,
                   "fragility": origin_flag.get("fragility"), "eca": origin_flag.get("eca") or None,
                   "protected_areas": origin_flag.get("protected_areas") or None},
        "month": month,
        "alternatives": [{k_: v for k_, v in a.items() if k_ not in ("place_id", "coord_source", "divisions")}
                         for a in chosen],
        "considered": len(scored),
        "held_back": {**held_back, "fragile": sorted(set(held_back["fragile"])),
                      "restricted": sorted(set(held_back["restricted"]))},
        "weights": VALVE_WEIGHTS,
        "include_unverified": include_unverified,
        "rule": "Alternatives are hidden gems or lesser-known places (by the tier rules), outside protected areas "
                "and ECAs, unrestricted this month, less reviewed than the origin, and with no news warning in the "
                "last 7 days.",
    }


def _news_warnings(names: list[str]) -> dict[str, dict]:
    """name -> the newest news warning of the last 7 days, shaped like a restriction. Offline: {}."""
    from concurrent.futures import ThreadPoolExecutor

    from backend.routers.alerts import news_for  # alerts imports tiers, which imports this module
    names = list(dict.fromkeys(names))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda n: news_for(n, None, 7, own_name_only=True), names))
    out = {}
    for name, news in zip(names, results):
        w = next((i for i in news["items"] if i["warning"]), None)
        if w:
            out[name] = {"status": "In the news this week", "closed_this_month": False,
                         "source": "news, last 7 days", "note": w["title"], "link": w["link"],
                         "published": w["published"], "as_of": w["published"][:10], "outlet": w["outlet"]}
    return out


def _evidence(conn: sqlite3.Connection, origin: str, alt: dict) -> dict:
    """Why a traveller would go: a sentence linking the two, access and season notes."""
    link = db.one(conn, "SELECT example_sentence, n_reviews FROM place_connections "
                        "WHERE (LOWER(place_a) = LOWER(?) AND LOWER(place_b) = LOWER(?)) "
                        "   OR (LOWER(place_a) = LOWER(?) AND LOWER(place_b) = LOWER(?)) "
                        "ORDER BY n_reviews DESC LIMIT 1", [origin, alt["name"], alt["name"], origin])
    if alt["kind"] == "gem":
        quote = db.one(conn, "SELECT sentence, found_in_place, review_date, review_id FROM v_mention_evidence "
                             "WHERE entity_id = ? ORDER BY review_date DESC LIMIT 1", [alt["entity_id"]])
        attrs = []
    else:
        quote = db.one(conn, "SELECT example_sentence AS sentence, example_year AS year, example_review_id AS review_id FROM place_attributes "
                             "WHERE place_name = ? AND entity_type IN ('ACTIVITY', 'FOOD') "
                             "ORDER BY n_reviews DESC LIMIT 1", [alt["name"]])
        attrs = db.rows(conn, "SELECT entity_type, name, n_reviews, n_recent_reviews, example_sentence, "
                              "example_year, example_review_id FROM place_attributes WHERE place_name = ? "
                              "AND entity_type IN ('ACCESS', 'TIP') ORDER BY n_reviews DESC", [alt["name"]])
    access = [dict(a, stale=not a["n_recent_reviews"]) for a in attrs if a["entity_type"] == "ACCESS"][:3]
    season = [dict(a, stale=not a["n_recent_reviews"]) for a in attrs if a["entity_type"] == "TIP"
              and any(w in f"{a['name']} {a['example_sentence']}".lower() for w in SEASON_WORDS)][:2]
    return {"link_sentence": link["example_sentence"] if link else None,
            "evidence": quote, "access": access, "season": season}
