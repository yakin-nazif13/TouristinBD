"""
"I'm here. What would a local tell me?"

One answer for wherever a traveller is standing: the hidden spots nearby, the
food this area is known for, places to eat, and how people get around, each
backed by a sentence a real reviewer wrote.

    GET /api/near?lat=24.31&lng=91.73          (from the phone's location)
    GET /api/near?place=Srimangal Tea Garden   (or from a place they pick)

Rules, so the answer is safe to act on:

  * Hidden spots are verified gems first, then gems still awaiting a check
    (labelled "not yet checked by our team"), then quieter reviewed places.
    Nothing inside a protected area or an ECA, nothing an officer marked
    limited/sensitive/rejected, and nothing closed this month is suggested;
    those are listed under `held_back` so the omission is visible.
  * Quotes are chosen, not taken at random: "why" quotes come from reviews
    rated 4 or more, and a "getting there" quote is shown only when it carries
    something useful (a fare, distance, time, route or vehicle). Otherwise the
    vehicle alone is shown.
  * Every place to eat names its source and licence.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from concurrent.futures import ThreadPoolExecutor

from backend import db
from backend.routers.tiers import copied_review_ids, tier_fields, tier_index
from backend.routers.valve import km, restriction_now

# Near me suggests places a traveller would not find on their own: hidden gems, then
# lesser-known places. Popular places are what they already know about.
SUGGEST_TIERS = ("gem", "lesser_known")


def _news_warnings(names: list[str], area_names: list[str]) -> tuple[dict[str, dict], list[dict]]:
    """Last-7-day news warnings per suggested place, and for the area (the nearest place and its district).

    Free Google News, cached for an hour; if the news cannot be reached the page still loads.
    """
    from backend.routers.alerts import news_for  # alerts imports tiers; imported late to keep startup light
    area_only = [a for a in dict.fromkeys(area_names) if a and a not in names]
    targets = list(dict.fromkeys(names)) + area_only
    with ThreadPoolExecutor(max_workers=8) as pool:
        # A suggested spot is judged by news naming it; the area by news naming the town or district.
        results = list(pool.map(lambda n: news_for(n, None, 7, own_name_only=n not in area_only), targets))
    per_place: dict[str, dict] = {}
    area: list[dict] = []
    seen: set[str] = set()
    for name, news in zip(targets, results):
        warnings = [i for i in news["items"] if i["warning"]]
        if name in area_only:
            for w in warnings:
                if w["title"] not in seen:
                    seen.add(w["title"])
                    area.append({**w, "about": name})
        elif warnings:
            w = warnings[0]
            per_place[name] = {"status": "warning", "closed_this_month": False, "source": "news, last 7 days",
                               "note": f"In the news this week: {w['title']}", "link": w["link"],
                               "published": w["published"], "as_of": w["published"][:10], "outlet": w["outlet"],
                               "more": len(warnings) - 1}
    area.sort(key=lambda w: w["published"], reverse=True)
    return per_place, area[:6]

router = APIRouter(prefix="/api", tags=["nearby"])

DEFAULT_RADIUS_KM = 50.0
MAX_RADIUS_KM = 150.0
MAX_ITEMS = 6
HIDE_STATES = {"limited", "sensitive", "rejected"}
HIDDEN_LEVELS = ("V0", "V1", "V2")   # the gem engine's own visibility scale; V3 = well documented
FRAGILE = {"protected", "eca"}
QUIET_REVIEW_COUNT = 3000      # Google reviews; above this a place is not "hidden"
SENTENCE_LEN = (30, 280)

# A directions or tip sentence earns its place by carrying one of these: a
# number, a fare, a distance or time, a route, or advice. A vehicle name alone
# ("we took a CNG") does not count, because the vehicle is already the entry.
USEFUL_CUES = re.compile(
    r"\d|[০-৯]|৳|taka|\btk\b|টাকা|ভাড়া|ভাড়া|\bfare\b|\bkm\b|কিমি|কিলো|minute|মিনিট|\bhours?\b|ঘণ্টা|ঘন্টা|"
    # "থেকে" alone is left out: it also means "already" (আগে থেকেই).
    r"\bfrom\b|\bvia\b|\broute\b|হয়ে|যাওয়া যায়|যাওয়া যায়|যেতে হবে|নিতে হবে|রিজার্ভ|reserve|"
    r"\bbest time\b|season|শীতকাল|বর্ষা|"
    r"\bbring\b|\bcarry\b|নিয়ে যাবেন|\bavoid\b|don't|do not|\bmust\b|অবশ্যই|সাবধান|careful",
    re.IGNORECASE,
)


def _rows(conn: sqlite3.Connection, sql: str, params: list | tuple = ()) -> list[dict]:
    return db.rows(conn, sql, list(params))


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name = ?",
                        (name,)).fetchone() is not None


def _sentence_ok(text: str | None) -> bool:
    return bool(text) and SENTENCE_LEN[0] <= len(text.strip()) <= SENTENCE_LEN[1]


def _best_quote(conn: sqlite3.Connection, entity_id: str, place_name: str | None = None,
                need_cue: bool = False, min_rating: float = 4.0) -> dict | None:
    """A real sentence about `entity_id` (at `place_name`, if given) worth showing a traveller."""
    sql = ("SELECT m.sentence, m.review_id, m.language, r.review_rating, r.review_year "
           "FROM mentions m JOIN reviews r ON r.review_id = m.review_id "
           "JOIN places p ON p.place_id = r.place_id WHERE m.entity_id = ?")
    params: list = [entity_id]
    if place_name:
        sql += " AND p.place_name = ?"
        params.append(place_name)
    best, best_score = None, -1.0
    copied = copied_review_ids(conn)
    for row in _rows(conn, sql, params):
        text = (row["sentence"] or "").strip()
        if not _sentence_ok(text) or row["review_id"] in copied:
            continue
        rating = row["review_rating"] or 0
        if rating and rating < min_rating:
            continue
        has_cue = bool(USEFUL_CUES.search(text))
        if need_cue and not has_cue:
            continue
        score = (2 if has_cue else 0) + (rating or 3) / 5 + (row["review_year"] or 2015) / 10000
        if score > best_score:
            best, best_score = row, score
    if best is None:
        return None
    return {"text": best["sentence"].strip(), "review_id": best["review_id"], "language": best["language"],
            "year": best["review_year"]}


def _near_quote(conn: sqlite3.Connection, entity_id: str, place_names: list[str]) -> dict | None:
    """A quote about `entity_id` from a review of one of these places, so a food
    shown at Sajek is never illustrated by a sentence written about a beach."""
    for name in [n for n in place_names if n]:
        quote = _best_quote(conn, entity_id, name, min_rating=0)
        if quote:
            return quote
    return None


def _place_quote(conn: sqlite3.Connection, place_name: str) -> dict | None:
    """A well-rated sentence from a review of this place, for places with no gem entity."""
    for row in _rows(conn,
                     "SELECT COALESCE(r.review_text_original, r.review_text_clean) AS text, r.review_id, "
                     "r.review_year FROM reviews r JOIN places p ON p.place_id = r.place_id "
                     "WHERE p.place_name = ? AND r.review_rating >= 4 ORDER BY r.review_year DESC LIMIT 40",
                     [place_name]):
        for sentence in re.split(r"(?<=[.!?।])\s+", str(row["text"] or "")):
            if _sentence_ok(sentence) and len(sentence.split()) >= 6:
                return {"text": sentence.strip(), "review_id": row["review_id"], "year": row["review_year"]}
    return None


def _attributes(conn: sqlite3.Connection, place_name: str, entity_type: str, limit: int) -> list[dict]:
    """Getting-there or tip entries for a reviewed place, each with a useful quote if one exists."""
    out = []
    for attr in _rows(conn,
                      "SELECT name, entity_id, n_reviews FROM place_attributes "
                      "WHERE place_name = ? AND entity_type = ? ORDER BY n_reviews DESC, name LIMIT ?",
                      [place_name, entity_type, limit]):
        quote = _best_quote(conn, attr["entity_id"], place_name, need_cue=True, min_rating=0)
        out.append({"what": attr["name"], "reviews": attr["n_reviews"], "quote": quote})
    return out


def _locate(conn: sqlite3.Connection, lat: float | None, lng: float | None, place: str | None) -> tuple[float, float, str | None]:
    if lat is not None and lng is not None:
        if not (20.0 <= lat <= 27.0 and 87.5 <= lng <= 93.0):
            raise HTTPException(status_code=422, detail="That location is outside Bangladesh.")
        return lat, lng, None
    if place:
        hit = conn.execute("SELECT place_name, lat, lng FROM places WHERE LOWER(place_name) = LOWER(?) "
                           "AND lat IS NOT NULL", (place.strip(),)).fetchone()
        if hit is None:
            hit = conn.execute("SELECT canonical_name, lat, lng FROM gems WHERE LOWER(canonical_name) = LOWER(?) "
                               "AND lat IS NOT NULL", (place.strip(),)).fetchone()
        if hit is None:
            raise HTTPException(status_code=404, detail=f"We don't have a location for {place!r} yet.")
        return float(hit[1]), float(hit[2]), hit[0]
    raise HTTPException(status_code=422, detail="Send lat and lng, or a place name.")


@router.get("/near/places")
def near_place_choices(conn: sqlite3.Connection = Depends(db.get_conn)) -> dict:
    """Places a traveller can pick instead of sharing their location."""
    rows = _rows(conn, "SELECT place_name AS name, district, division FROM places "
                       "WHERE lat IS NOT NULL ORDER BY division, district, place_name")
    return {"items": rows}


@router.get("/near")
def near(
    conn: sqlite3.Connection = Depends(db.get_conn),
    lat: float | None = Query(None, description="latitude, e.g. 24.31"),
    lng: float | None = Query(None, description="longitude, e.g. 91.73"),
    place: str | None = Query(None, description="or a place name instead of coordinates"),
    radius_km: float = Query(DEFAULT_RADIUS_KM, gt=0, le=MAX_RADIUS_KM),
    month: int | None = Query(None, ge=1, le=12, description="default: this month"),
    news: bool = Query(True, description="Add last-7-day news warnings (needs internet; skipped quietly if offline)"),
) -> dict:
    lat, lng, picked = _locate(conn, lat, lng, place)
    tiers = tier_index(conn)
    here = (lat, lng)
    month = month or date.today().month

    places = [dict(p, distance_km=round(km(here, (p["lat"], p["lng"])), 1)) for p in _rows(
        conn, "SELECT place_name, district, division, lat, lng, review_count FROM v_place_stats "
              "WHERE lat IS NOT NULL AND lng IS NOT NULL")]
    places.sort(key=lambda p: p["distance_km"])
    nearest = places[0] if places else None

    fragility = {}
    if _table_exists(conn, "fragility_flags"):
        for f in _rows(conn, "SELECT kind, id, name, fragility FROM fragility_flags"):
            fragility[(f["kind"], str(f["id"]))] = f["fragility"]
            fragility[("name", str(f["name"]).lower())] = f["fragility"]
    status = {s["place"].lower(): s for s in _rows(conn, "SELECT * FROM place_status")} \
        if _table_exists(conn, "place_status") else {}
    popularity = {p["place_name"]: p["google_review_count"] for p in _rows(
        conn, "SELECT place_name, google_review_count FROM place_popularity")} \
        if _table_exists(conn, "place_popularity") else {}

    closed_for_good = {str(r["place_name"]).lower() for r in _rows(
        conn, "SELECT place_name FROM place_closures WHERE permanently_closed = 1 AND place_name IS NOT NULL")}         if _table_exists(conn, "place_closures") else set()
    held_back = {"fragile": [], "closed_this_month": [], "officer_limited": [], "closed_permanently": []}
    spots: list[dict] = []

    # 1. places found in reviews: hidden gems first, then lesser-known. The tier rules decide
    # (config/tier_rules.json): a famous place (Sajek, Lalakhal), a district or a river is never
    # suggested here, however often reviews mention it.
    for g in _rows(conn, "SELECT entity_id, canonical_name, gem_score, state, near_place, visibility, lat, lng, "
                         "coord_source FROM gems WHERE lat IS NOT NULL AND lng IS NOT NULL"):
        tier = tiers["by_entity"].get(g["entity_id"])
        if tier is None or tier["tier"] not in SUGGEST_TIERS or tier["kind"] != "mentioned_place":
            continue  # a reviewed place is suggested in step 2, under its own name
        d = km(here, (g["lat"], g["lng"]))
        if d > radius_km:
            continue
        name = g["canonical_name"]
        if (g["state"] or "").lower() in HIDE_STATES:
            held_back["officer_limited"].append(name)
            continue
        if fragility.get(("entity", g["entity_id"])) in FRAGILE or fragility.get(("name", name.lower())) in FRAGILE:
            held_back["fragile"].append(name)
            continue
        restriction = restriction_now(status.get(name.lower()), month)
        if restriction and restriction["closed_this_month"]:
            held_back["closed_this_month"].append(name)
            continue
        verified = (g["state"] or "").lower() == "verified"
        spots.append({
            "name": name, "kind": "gem", "entity_id": g["entity_id"], **tier_fields(tier),
            "status": tier["tier_label"],
            "verified": verified, "distance_km": round(d, 1), "lat": g["lat"], "lng": g["lng"],
            "near": g["near_place"], "why": _best_quote(conn, g["entity_id"]),
            # Pinned at the place whose reviews mention it: the distance is to that place, not the spot.
            "location_approximate": g["coord_source"] == "near_host_place",
            "getting_there": _attributes(conn, g["near_place"], "ACCESS", 3) if g["near_place"] else [],
            "tips": _attributes(conn, g["near_place"], "TIP", 2) if g["near_place"] else [],
            "restriction": restriction,
            "_rank": (SUGGEST_TIERS.index(tier["tier"]), -(g["gem_score"] or 0), d),
        })

    # 2. quieter reviewed places nearby (skipping any a gem above already covers)
    def _key(text: str) -> str:
        return re.sub(r"\s*\(.*?\)\s*|[^a-z0-9ঀ-৿]", "", text.lower())

    gem_keys = {_key(s["name"]) for s in spots}
    for p in places:
        if p["distance_km"] > radius_km:
            break
        name = p["place_name"]
        if picked and name.lower() == picked.lower():
            continue  # where you already are is not a suggestion
        if name.lower() in closed_for_good:
            held_back["closed_permanently"].append(name)
            continue
        if any(k and (_key(name).startswith(k) or k.startswith(_key(name))) for k in gem_keys):
            continue
        google = popularity.get(name)
        tier = tiers["by_name"].get(name.casefold())
        if tier is None:
            continue  # not a place to visit (a hotel)
        # Protection comes before tier: a protected place is never sent visitors, popular or not,
        # and the page says it was left out.
        if fragility.get(("reviewed_place", name)) in FRAGILE or fragility.get(("name", name.lower())) in FRAGILE:
            held_back["fragile"].append(name)
            continue
        if tier["tier"] not in SUGGEST_TIERS:
            continue  # popular: listed under popular_nearby
        restriction = restriction_now(status.get(name.lower()), month)
        if restriction and restriction["closed_this_month"]:
            held_back["closed_this_month"].append(name)
            continue
        spots.append({
            "name": name, "kind": "place", "status": tier["tier_label"], **tier_fields(tier),
            "verified": None, "distance_km": p["distance_km"], "lat": p["lat"], "lng": p["lng"],
            "district": p["district"], "google_reviews": google, "why": _place_quote(conn, name),
            "getting_there": _attributes(conn, name, "ACCESS", 3), "tips": _attributes(conn, name, "TIP", 2),
            "restriction": restriction,
            # Hidden gems first, then lesser-known; within a tier, nearer first.
            "_rank": (SUGGEST_TIERS.index(tier["tier"]), 0, p["distance_km"]),
        })
    spots.sort(key=lambda s: s.pop("_rank"))
    spots = spots[:MAX_ITEMS]

    # 1b. what is happening there now: a news warning from the last 7 days goes on the place's
    # card (the same line that says "closed this month"), and the area's warnings go in `alerts`.
    area_alerts: list[dict] = []
    nearest_district = nearest["district"] if nearest else None
    if news:
        per_place, area_alerts = _news_warnings(
            [s["name"] for s in spots], [picked or (nearest["place_name"] if nearest else None), nearest_district])
        for s in spots:
            if s["name"] in per_place and not s.get("restriction"):
                s["restriction"] = per_place[s["name"]]
    left_out = {n for names in held_back.values() for n in names}
    popular_nearby = [
        {"name": p["place_name"], "distance_km": p["distance_km"], "district": p["district"],
         **tier_fields(tiers["by_name"].get(p["place_name"].casefold()))}
        for p in places if p["distance_km"] <= radius_km and p["place_name"] not in left_out
        and not (picked and p["place_name"].lower() == picked.lower())  # where you already are
        and (tiers["by_name"].get(p["place_name"].casefold()) or {}).get("tier") == "popular"][:MAX_ITEMS]

    # 3. food: the area's specialities, then foods reviewers mention at nearby places
    near_places = [p for p in places if p["distance_km"] <= radius_km]
    districts = {p["district"] for p in near_places}
    food: list[dict] = []
    seen: set[str] = set()
    for s in _rows(conn, "SELECT entity_id, name, district, reviews_in_district, share, places, example_sentence "
                         "FROM local_specialities ORDER BY reviews_in_district DESC"):
        if s["district"] in districts and s["name"] not in seen:
            seen.add(s["name"])
            food.append({"food": s["name"], "kind": "known for it here", "district": s["district"],
                         "reviews": s["reviews_in_district"], "share_here": s["share"],
                         "where": [w for w in str(s["places"] or "").split("|") if w],
                         "quote": _near_quote(conn, s["entity_id"], str(s["places"] or "").split("|"))})
    if near_places:
        names = [p["place_name"] for p in near_places[:12]]
        marks = ",".join("?" * len(names))
        for a in _rows(conn, f"SELECT name, entity_id, SUM(n_reviews) AS reviews, GROUP_CONCAT(place_name, '|') AS at "
                             f"FROM place_attributes WHERE entity_type = 'FOOD' AND place_name IN ({marks}) "
                             f"GROUP BY name, entity_id ORDER BY reviews DESC", names):
            if a["name"] in seen or len(food) >= MAX_ITEMS:
                continue
            seen.add(a["name"])
            food.append({"food": a["name"], "kind": "mentioned nearby", "reviews": a["reviews"],
                         "where": a["at"].split("|"), "quote": _near_quote(conn, a["entity_id"], a["at"].split("|"))})

    # 4. places to eat
    eat: list[dict] = []
    if _table_exists(conn, "eat_listings"):
        for e in _rows(conn, "SELECT name, kind, description, address, hours, price, lat, lng, source, "
                             "source_url, licence FROM eat_listings WHERE lat IS NOT NULL"):
            d = km(here, (e["lat"], e["lng"]))
            if d <= radius_km:
                eat.append(dict(e, distance_km=round(d, 1)))
        eat.sort(key=lambda e: e["distance_km"])
        eat = eat[:MAX_ITEMS]

    # 5. getting around: how people reach the nearest reviewed places
    around: list[dict] = []
    seen_quotes: set[str] = set()
    for p in near_places[:4]:
        for a in _attributes(conn, p["place_name"], "ACCESS", 3):
            text = (a["quote"] or {}).get("text")
            if text and text in seen_quotes:
                continue  # two names for one vehicle, quoting the same sentence
            if text:
                seen_quotes.add(text)
            around.append({"place": p["place_name"], **a})

    return {
        "where": {"lat": lat, "lng": lng, "picked_place": picked,
                  "nearest_place": nearest["place_name"] if nearest else None,
                  "district": nearest["district"] if nearest else None,
                  "division": nearest["division"] if nearest else None,
                  "nearest_km": nearest["distance_km"] if nearest else None},
        "radius_km": radius_km, "month": month,
        "hidden_spots": spots,
        "popular_nearby": popular_nearby,
        "alerts": {"window_days": 7, "district": nearest_district, "news_warnings": area_alerts,
                   "checked": news},
        "local_food": food[:MAX_ITEMS],
        "eat_nearby": eat,
        "getting_around": around[:MAX_ITEMS],
        "held_back": {k: sorted(set(v)) for k, v in held_back.items()},
        "rules": ("Hidden gems first, then lesser-known places, sorted by the tier rules; popular places are listed "
                  "separately. Nothing in a protected area or ECA, nothing closed this month or for good. A news "
                  "warning from the last 7 days is shown on the place. Quotes come from real reviews; places to eat "
                  "name their source and licence."),
    }
