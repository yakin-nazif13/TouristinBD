"""Phase 10 — itinerary builder on real review evidence.

The plan is assembled from the same tables everything else in the API reads, so
a rebuild with more reviews changes the itineraries with no code change:

1. **Candidates** — places are ranked by the Phase 8 `/api/recommend` scorer
   (`_recommend_impl`), i.e. the share of a place's reviews that map to the
   requested preferences, how many of those preferences it covers, and its
   average rating. Nothing is hardcoded per place.
2. **Regions** — the corpus has no coordinates, so proximity is taken from the
   geography hierarchy the pipeline already resolves (city → district →
   division, see `data/place_geography.csv`). A *region* is a division; a day
   is kept inside one district where possible; changing region costs a
   transfer, which the plan reports rather than pretending travel is free.
3. **Days** — regions are visited best-first (or starting from the requested
   city), each holding enough consecutive days for its candidates at the chosen
   pace, so a trip does not bounce between divisions.
4. **Evidence** — every activity carries the preferences it matched, how many
   reviews back each one, and a real review snippet, so a plan can be defended
   from the data instead of asserted.
5. **Season** — the trip has a month (default: this month). A place an official
   notice closes that month (`place_status`) or that has closed for good is left
   out and named under `summary.left_out`; a place few reviewers write about in
   that month is moved behind the others and marked "quiet".
6. **Distance** — places now carry coordinates, so a day's stops are kept within
   `DAY_SPREAD_KM` of its first stop, visited nearest-first, and each stop says
   how far it is from the one before. Days of one region follow each other by
   distance too.
7. **Tiers** — every stop carries its tier (hidden gem / lesser-known /
   popular, `config/tier_rules.json`). Each day mixes in one hidden gem or
   lesser-known place near its stops, chosen by the same rules as Near me (never
   a protected area, never closed that month). A hidden or lesser-known place in
   a protected area is never planned; a popular one stays, with a note.
"""

from __future__ import annotations

import math
import re
import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field

from backend import db
from backend.models import (
    ItineraryActivity,
    ItineraryDay,
    ItineraryPlan,
    ItineraryStay,
    ItinerarySummary,
    PreferenceEvidence,
)
from backend.queries import PREFERENCE_TOPIC_FILTER, review_summary_sql
from backend.routers.discovery import _recommend_impl
from backend.routers.nearby import FRAGILE, near as _near_impl
from backend.routers.tiers import MONTHS, tier_fields, tier_index
from backend.routers.valve import _fragility, _status, _table_exists, km, restriction_now

router = APIRouter(prefix="/api", tags=["itinerary"])

# Attractions per day. "relaxed" suits long-haul spots (Sundarbans, Saint
# Martin's) where one visit fills a day; "packed" suits city clusters.
PACE_ACTIVITIES = {"relaxed": 1, "standard": 2, "packed": 3}

TRAVEL_NOTES = {
    "start": "Start in {to_city}.",
    "same_city": "Stay in {to_city} — no transfer needed.",
    "same_district": "Short hop within {to_district} district from {from_city} to {to_city}.",
    "same_division": (
        "Move from {from_city} to {to_city} inside {to_division} division — "
        "budget a few hours on the road."
    ),
    "cross_division": (
        "Transfer from {from_city} ({from_division}) to {to_city} ({to_division}) — "
        "a cross-division move, so allow up to half a day of travel."
    ),
}

# How many candidates to pull before planning; the ranking, not this cap,
# decides what actually lands in the plan.
CANDIDATE_LIMIT = 200

# A day's stops stay within this straight-line distance of the day's first stop.
DAY_SPREAD_KM = 40.0
# How far from a day's stops a hidden gem / lesser-known place may be to be mixed in.
HIDDEN_RADIUS_KM = 30.0
HIDDEN_PER_DAY = 1
# Season is read from review dates only when a place has this many dated reviews.
SEASON_MIN_DATED = 20
SEASON_BUSY, SEASON_QUIET = 1.5, 0.4  # month's share of reviews vs an even 1/12


class ItineraryRequest(BaseModel):
    """JSON body accepted by `POST /api/itinerary` (mirrors the GET params)."""

    days: int = Field(3, ge=1, le=14)
    preferences: str | None = Field(
        None, description="Comma-separated preference_ids, e.g. P02,P03"
    )
    city: str | None = Field(None, description="City to start from, if any")
    division: str | None = Field(None, description="Restrict the trip to one division")
    exclude_city: str | None = Field(None, description="Comma-separated cities to skip")
    pace: str = Field("standard", pattern="^(relaxed|standard|packed)$")
    include_stays: bool = Field(True, description="Suggest a hotel for each base city")
    min_reviews: int = Field(1, ge=0)
    max_regions: int | None = Field(
        None, ge=1, le=8, description="Cap on divisions visited (default: days // 2 + 1)"
    )
    month: int | None = Field(None, ge=1, le=12, description="Month of the trip (default: this month)")
    mix_hidden: bool = Field(True, description="Mix one nearby hidden gem / lesser-known place into each day")


def _region_key(place: Any) -> str:
    return place.division or place.district or place.city or "Unknown region"


def _travel_level(prev: dict | None, cur: dict) -> str:
    if prev is None:
        return "start"
    if prev.get("city") and prev["city"] == cur.get("city"):
        return "same_city"
    if prev.get("district") and prev["district"] == cur.get("district"):
        return "same_district"
    if prev.get("division") and prev["division"] == cur.get("division"):
        return "same_division"
    return "cross_division"


def _preference_evidence(
    conn: sqlite3.Connection, place_id: int, wanted: list[str]
) -> list[PreferenceEvidence]:
    sql = (
        "SELECT preference_id, preference_label, preference_type, review_count, avg_rating "
        "FROM v_venue_preference_rollup WHERE place_id = ?"
    )
    params: list = [place_id]
    if wanted:
        sql += f" AND UPPER(preference_id) IN ({','.join('?' for _ in wanted)})"
        params.extend(wanted)
    sql += " ORDER BY review_count DESC"
    return [PreferenceEvidence(**r) for r in db.rows(conn, sql, params)]


def _snippet(
    conn: sqlite3.Connection, place_id: int, preference_id: str | None, max_len: int = 220
) -> tuple[str | None, str | None, str | None]:
    """A real review backing this stop, preferring one tied to the preference.

    Returns (snippet, review_id, year) so the page can link the quote to its review.
    """
    where = (
        "WHERE v.place_id = ? AND r.review_text_clean IS NOT NULL "
        "AND LENGTH(r.review_text_clean) > 40"
    )
    params: list = [place_id]
    if preference_id:
        where += f" AND {PREFERENCE_TOPIC_FILTER}"
        params.append(preference_id)
    row = db.one(
        conn,
        review_summary_sql(where, "ORDER BY v.review_rating DESC, v.text_length DESC") + " LIMIT 1",
        params,
    )
    if row is None and preference_id:
        return _snippet(conn, place_id, None, max_len)
    if row is None:
        return None, None, None
    text = (row["review_text_clean"] or "").strip()
    year = str(row["review_date"])[:4] if row["review_date"] else None
    return text[:max_len] + ("…" if len(text) > max_len else ""), row["review_id"], year


def _why(place: Any, evidence: list[PreferenceEvidence]) -> str:
    """One sentence a traveller can check against the data themselves."""
    if place.avg_rating:
        rated = f"rated {place.avg_rating}/5 across {place.review_count} reviews"
    else:
        rated = f"{place.review_count} reviews collected"
    if not evidence:
        return f"No preference evidence yet, but it is {rated}."

    backed = sum(e.review_count for e in evidence)
    labels = ", ".join(e.preference_label or e.preference_id for e in evidence[:2])
    strongest = ""
    if len(evidence) > 1:
        top = evidence[0]
        strongest = f" (strongest: {top.preference_label or top.preference_id})"
    return f"{backed} of its reviews discuss {labels}{strongest}; {rated}."


def _pick_stay(
    conn: sqlite3.Connection, city: str | None, division: str | None, min_reviews: int
) -> ItineraryStay | None:
    """Best-rated accommodation in the day's base city, else in its division."""
    for scope_city, scope_division, note in (
        (city, None, None),
        (None, division, "No reviewed hotel in {city} yet — nearest option in {division}."),
    ):
        if not (scope_city or scope_division):
            continue
        hotels = _recommend_impl(
            conn,
            city=scope_city,
            division=scope_division,
            place_kind="accommodation",
            min_reviews=min_reviews,
            limit=1,
        )
        if hotels:
            h = hotels[0]
            return ItineraryStay(
                place_id=h.place_id,
                place_name=h.place_name,
                city=h.city,
                review_count=h.review_count,
                avg_rating=h.avg_rating,
                note=note.format(city=city or "this city", division=division or "the region")
                if note
                else None,
            )
    return None


def _coords(conn: sqlite3.Connection, ids: list[int]) -> dict[int, tuple[float, float]]:
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    return {r["place_id"]: (r["lat"], r["lng"]) for r in db.rows(
        conn, f"SELECT place_id, lat, lng FROM places WHERE place_id IN ({marks}) "
              "AND lat IS NOT NULL AND lng IS NOT NULL", ids)}


def _seasons(conn: sqlite3.Connection, ids: list[int], month: int) -> dict[int, tuple[str, str]]:
    """(busy | usual | quiet, note) per place, from the months its reviews were written in."""
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    counts: dict[int, dict[int, int]] = {}
    for r in db.rows(conn, "SELECT place_id, CAST(substr(review_month, 6, 2) AS INTEGER) AS m, COUNT(*) AS n "
                           f"FROM reviews WHERE place_id IN ({marks}) AND review_month IS NOT NULL "
                           "GROUP BY place_id, m", ids):
        if r["m"]:
            counts.setdefault(r["place_id"], {})[r["m"]] = r["n"]
    out: dict[int, tuple[str, str]] = {}
    name = MONTHS[month - 1]
    for pid, by_month in counts.items():
        total = sum(by_month.values())
        if total < SEASON_MIN_DATED:
            continue
        share = by_month.get(month, 0) / total
        pct = round(share * 100)
        if share * 12 >= SEASON_BUSY:
            out[pid] = ("busy", f"Busy in {name}: {pct}% of its {total} dated reviews were written then. Expect crowds.")
        elif share * 12 <= SEASON_QUIET:
            out[pid] = ("quiet", f"Quiet in {name}: only {pct}% of its {total} dated reviews were written then, "
                                 "so it may be off-season.")
        else:
            out[pid] = ("usual", f"{pct}% of its {total} dated reviews were written in {name}.")
    return out


def _plain(text: str) -> str:
    return re.sub(r"(?:'s|s)\b", "", text.lower())


def _status_for(statuses: dict[str, dict], name: str) -> dict | None:
    """The official notice for a place: same name, or a notice name inside it ("Saint Martin's Island")."""
    key = name.lower()
    if key in statuses:
        return statuses[key]
    return next((v for k, v in statuses.items() if len(k) >= 5 and _plain(k) in _plain(key)), None)


def _key(text: str) -> str:
    return re.sub(r"\s*\(.*?\)\s*|[^a-z0-9ঀ-৿]", "", text.lower())


def _restriction_note(r: dict | None) -> str | None:
    if not r:
        return None
    bits = [r.get("note")]
    if r.get("overnight_allowed") is False:
        bits.append("No overnight stays this month.")
    if r.get("permit"):
        bits.append(f"Needs a {r['permit']}.")
    if r.get("as_of"):
        bits.append(f"(official notice, as of {r['as_of']})")
    return " ".join(b for b in bits if b) or None


def _hidden_near(
    conn: sqlite3.Connection, stops: list[ItineraryActivity], month: int, taken: set[str],
    wanted: list[str] | None = None,
) -> ItineraryActivity | None:
    """One hidden gem or lesser-known place near the day's stops, picked exactly as Near me picks.

    With preferences, a reviewed place whose reviews back one of them is preferred; otherwise the
    first Near me suggestion (hidden gems before lesser-known) is used.
    """
    points = [(a.lat, a.lng) for a in stops if a.lat is not None and not a.location_approximate]
    if not points:
        return None
    centre = (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))
    body = _near_impl(conn=conn, lat=centre[0], lng=centre[1], place=None, radius_km=HIDDEN_RADIUS_KM,
                      month=month, news=False)
    tiers = tier_index(conn)
    spots = []
    for s in body["hidden_spots"]:
        k = _key(s["name"])
        if not k or any(k.startswith(t) or t.startswith(k) for t in taken if t):
            continue
        item = tiers["by_entity"].get(s.get("entity_id")) if s.get("entity_id") else \
            tiers["by_name"].get(s["name"].casefold())
        place_id = item["id"] if item and item["kind"] == "reviewed_place" else None
        evidence = _preference_evidence(conn, place_id, wanted) if place_id and wanted else []
        spots.append((s, item, place_id, evidence))
    if wanted:
        spots.sort(key=lambda t: not t[3])  # stable: matching places first, Near me order kept
    for s, item, place_id, evidence in spots:
        located = [a for a in stops if a.lat is not None and not a.location_approximate]
        nearest = min(located, key=lambda a: km((a.lat, a.lng), (s["lat"], s["lng"])))
        d = round(km((nearest.lat, nearest.lng), (s["lat"], s["lng"])), 1)
        quote = s.get("why") or {}
        where = f"about {d:g} km from {nearest.place_name}"
        if s.get("location_approximate"):
            where = f"near {s.get('near') or nearest.place_name} (exact spot not mapped)"
        return ItineraryActivity(
            place_id=place_id,
            entity_id=s.get("entity_id"),
            place_name=s["name"],
            district=s.get("district") or nearest.district,
            division=nearest.division,
            review_count=int((item or {}).get("traveller_reviews") or 0),
            matched_preferences=evidence,
            evidence_review_count=sum(e.review_count for e in evidence),
            why=f"{s['tier_label']}, {where}. Why it counts as one: {s['tier_why']}.",
            review_snippet=quote.get("text"),
            review_snippet_id=quote.get("review_id"),
            review_snippet_year=str(quote["year"]) if quote.get("year") else None,
            **tier_fields(item),
            added_as="nearby_hidden",
            lat=s["lat"],
            lng=s["lng"],
            location_approximate=bool(s.get("location_approximate")),
            restriction_note=_restriction_note(s.get("restriction")),
        )
    return None


def _nn_order(items: list, at: Any) -> list:
    """Nearest-neighbour order from the first item; items with no coordinates go last."""
    placed = [items[0]]
    rest = [i for i in items[1:] if at(i)]
    while rest:
        here = at(placed[-1]) or at(placed[0])
        nxt = min(rest, key=lambda i: km(here, at(i))) if here else rest[0]
        rest.remove(nxt)
        placed.append(nxt)
    return placed + [i for i in items[1:] if not at(i)]


def _allocate_days(
    regions: list[tuple[str, list]], days: int, per_day: int, max_regions: int
) -> tuple[list[tuple[str, list, int]], int]:
    """Split the trip into (region, day_count) blocks, best region first.

    A region gets at most as many days as it has candidates to fill at the
    chosen pace, so days are never padded with repeats while another region
    still has unvisited places. Any days left over once every region is spent
    are returned as a count and become free days at the *end* of the trip —
    padding them in the middle would break the plan into disconnected halves.
    """
    blocks: list[tuple[str, list, int]] = []
    remaining = days
    for key, places in regions[:max_regions]:
        if remaining <= 0:
            break
        want = min(remaining, math.ceil(len(places) / per_day))
        if want <= 0:
            continue
        blocks.append((key, places, want))
        remaining -= want
    return blocks, remaining


def _day_buckets(
    places: list, day_count: int, per_day: int, coords: dict[int, tuple[float, float]] | None = None
) -> list[list]:
    """Group a region's ranked places into days, keeping each day local.

    The highest-scoring unused place seeds the day. With coordinates, the day is
    filled with the best-ranked places within DAY_SPREAD_KM of the seed, and a
    day is left short rather than sending the traveller across the division.
    Without them, the same district (then city) is preferred. Stops are then
    visited nearest-first, and the region's days follow each other by distance.
    """
    coords = coords or {}
    at = lambda p: coords.get(p.place_id)  # noqa: E731
    remaining = list(places)
    buckets: list[list] = []
    for _ in range(day_count):
        if not remaining:
            buckets.append([])
            continue
        seed = remaining.pop(0)
        bucket = [seed]
        while len(bucket) < per_day and remaining:
            if at(seed):
                # Only mapped places: "same district" is no promise of closeness (Sajek and Kaptai
                # are both in Rangamati). An unmapped place seeds a day of its own instead.
                idx = next((i for i, p in enumerate(remaining)
                            if at(p) and km(at(seed), at(p)) <= DAY_SPREAD_KM), None)
                if idx is None:
                    break  # nothing close enough: a short day beats a long drive
            else:
                idx = next(
                    (i for i, p in enumerate(remaining) if p.district and p.district == seed.district),
                    None,
                )
                if idx is None:
                    idx = next(
                        (i for i, p in enumerate(remaining) if p.city and p.city == seed.city), 0
                    )
            bucket.append(remaining.pop(idx))
        buckets.append(_nn_order(bucket, at))
    full = [b for b in buckets if b]
    if len(full) > 2 and all(at(b[0]) and at(b[-1]) for b in full):
        # Day 1 stays the best day; each next day is the one starting closest to where the last ended.
        ordered, rest = [full[0]], full[1:]
        while rest:
            nxt = min(rest, key=lambda b: km(at(ordered[-1][-1]), at(b[0])))
            rest.remove(nxt)
            ordered.append(nxt)
        full = ordered
    return full + [b for b in buckets if not b]


def _build_itinerary_impl(conn: sqlite3.Connection, req: ItineraryRequest) -> ItineraryPlan:
    per_day = PACE_ACTIVITIES[req.pace]
    wanted = [p.strip().upper() for p in (req.preferences or "").split(",") if p.strip()]
    warnings: list[str] = []

    # _recommend_impl validates the preference ids (400 on unknown ones) and
    # applies the same scoring the /api/recommend endpoint documents.
    candidates = _recommend_impl(
        conn,
        preferences=req.preferences,
        city=req.city,
        division=req.division,
        place_kind="attraction",
        exclude_city=req.exclude_city,
        min_reviews=req.min_reviews,
        limit=CANDIDATE_LIMIT,
    )
    # Anchoring on one city usually leaves too little to fill a trip, so widen
    # to that city's division and keep the requested city's places in front.
    anchor_city = req.city
    if anchor_city and len(candidates) < req.days * per_day:
        anchor = db.one(
            conn,
            "SELECT division FROM v_place_stats WHERE LOWER(city) = LOWER(?) AND division IS NOT NULL",
            (anchor_city,),
        )
        if anchor and anchor["division"] and not req.division:
            widened = _recommend_impl(
                conn,
                preferences=req.preferences,
                division=anchor["division"],
                place_kind="attraction",
                exclude_city=req.exclude_city,
                min_reviews=req.min_reviews,
                limit=CANDIDATE_LIMIT,
            )
            if len(widened) > len(candidates):
                warnings.append(
                    f"Only {len(candidates)} reviewed attraction(s) in {anchor_city}; "
                    f"widened the search to {anchor['division']} division."
                )
                candidates = widened

    # Season and safety, before anything is planned: what is closed that month or for good is
    # left out and named; a hidden or lesser-known place in a protected area is never sent
    # visitors (the gem rule), while a popular one stays with a note.
    month = req.month or date.today().month
    month_name = MONTHS[month - 1]
    tiers = tier_index(conn)
    statuses = _status(conn)
    fragility = _fragility(conn)
    closed_for_good = {str(r["place_name"]).lower() for r in db.rows(
        conn, "SELECT place_name FROM place_closures WHERE permanently_closed = 1 AND place_name IS NOT NULL")} \
        if _table_exists(conn, "place_closures") else set()
    left_out: dict[str, list[str]] = {"closed_this_month": [], "closed_permanently": [], "protected_area": []}
    restrictions: dict[int, dict] = {}
    protected_notes: dict[int, str] = {}
    kept = []
    for c in candidates:
        tier = tiers["by_name"].get(c.place_name.casefold())
        if c.place_name.lower() in closed_for_good:
            left_out["closed_permanently"].append(c.place_name)
            continue
        restriction = restriction_now(_status_for(statuses, c.place_name), month)
        if restriction and restriction["closed_this_month"]:
            left_out["closed_this_month"].append(c.place_name)
            continue
        frag = fragility.get(c.place_name.lower())
        if frag and frag["fragility"] in FRAGILE:
            if tier and tier["tier"] != "popular":
                left_out["protected_area"].append(c.place_name)
                continue
            protected_notes[c.place_id] = (
                f"Protected area ({'ecologically critical area' if frag['fragility'] == 'eca' else 'protected'}): "
                "keep to paths, take your rubbish back, no loud music.")
        if restriction:
            restrictions[c.place_id] = restriction
        kept.append(c)
    candidates = kept
    for reason, label in (("closed_this_month", f"closed in {month_name} (official notice)"),
                          ("closed_permanently", "closed for good"),
                          ("protected_area", "hidden or lesser-known places in a protected area, kept quiet")):
        if left_out[reason]:
            warnings.append(f"Left out, {label}: {', '.join(sorted(set(left_out[reason])))}.")
    ids = [c.place_id for c in candidates]
    coords = _coords(conn, ids)
    seasons = _seasons(conn, ids, month)
    in_season = lambda p: (seasons.get(p.place_id) or ("usual",))[0] != "quiet"  # noqa: E731

    if not candidates:
        return ItineraryPlan(
            request=req.model_dump(),
            summary=ItinerarySummary(
                days=req.days,
                planned_days=0,
                total_activities=0,
                unique_places=0,
                requested_preferences=wanted,
                uncovered_preferences=wanted,
                preference_coverage=0.0 if wanted else None,
                month=month,
                month_name=month_name,
                left_out={k: sorted(set(v)) for k, v in left_out.items()},
            ),
            days=[],
            warnings=warnings
            + [
                "No reviewed attraction matches those filters yet. "
                "Try fewer preferences, another city, or min_reviews=0."
            ],
        )

    # Group into regions, ranked by the evidence they carry. If the traveller
    # named a city, its region leads regardless of score.
    grouped: dict[str, list] = {}
    for c in candidates:
        grouped.setdefault(_region_key(c), []).append(c)
    for places in grouped.values():
        places.sort(key=lambda p: (in_season(p), p.match_score, p.review_count), reverse=True)

    anchor_region = None
    if anchor_city:
        anchor_region = next(
            (
                _region_key(c)
                for c in candidates
                if c.city and c.city.lower() == anchor_city.lower()
            ),
            None,
        )
        if anchor_region:
            grouped[anchor_region].sort(
                key=lambda p: (
                    bool(p.city and anchor_city and p.city.lower() == anchor_city.lower()),
                    in_season(p),
                    p.match_score,
                ),
                reverse=True,
            )

    regions = sorted(
        grouped.items(),
        key=lambda kv: (
            kv[0] == anchor_region,
            sum(p.match_score for p in kv[1][: req.days * per_day]),
        ),
        reverse=True,
    )

    max_regions = req.max_regions or max(1, min(len(regions), req.days // 2 + 1))
    blocks, spare_days = _allocate_days(regions, req.days, per_day, max_regions)

    day_plans = [b for _region, places, day_count in blocks
                 for b in _day_buckets(places, day_count, per_day, coords)]
    # Names already in the plan, so a hidden place is never a repeat of a ranked stop.
    taken = {_key(p.place_name) for b in day_plans for p in b}

    days: list[ItineraryDay] = []
    prev_base: dict | None = None
    prev_point: tuple[float, float] | None = None
    day_no = 0
    for bucket in day_plans:
        if not bucket:
            continue
        day_no += 1
        notes: list[str] = []
        seed = bucket[0]
        base = {"city": seed.city, "district": seed.district, "division": seed.division}
        level = _travel_level(prev_base, base)
        note = TRAVEL_NOTES[level].format(
            from_city=(prev_base or {}).get("city") or "your start point",
            from_division=(prev_base or {}).get("division") or "—",
            to_city=base["city"] or "the area",
            to_district=base["district"] or "the district",
            to_division=base["division"] or "the region",
        )
        if len({p.district for p in bucket}) > 1:
            notes.append("This day spans two districts — start early.")

        activities: list[ItineraryActivity] = []
        for rec in bucket:
            evidence = _preference_evidence(conn, rec.place_id, wanted)
            snippet, snippet_review, snippet_year = _snippet(
                conn, rec.place_id, evidence[0].preference_id if evidence else None
            )
            activities.append(
                ItineraryActivity(
                    place_id=rec.place_id,
                    place_name=rec.place_name,
                    city=rec.city,
                    district=rec.district,
                    division=rec.division,
                    category=rec.category,
                    review_count=rec.review_count,
                    avg_rating=rec.avg_rating,
                    match_score=rec.match_score,
                    matched_preferences=evidence,
                    evidence_review_count=sum(e.review_count for e in evidence),
                    why=_why(rec, evidence),
                    review_snippet=snippet,
                    review_snippet_id=snippet_review,
                    review_snippet_year=snippet_year,
                    **tier_fields(tiers["by_name"].get(rec.place_name.casefold())),
                    lat=(coords.get(rec.place_id) or (None, None))[0],
                    lng=(coords.get(rec.place_id) or (None, None))[1],
                    season=(seasons.get(rec.place_id) or (None, None))[0],
                    season_note=(seasons.get(rec.place_id) or (None, None))[1],
                    restriction_note=_restriction_note(restrictions.get(rec.place_id))
                    or protected_notes.get(rec.place_id),
                )
            )
        if any(a.season == "quiet" for a in activities):
            notes.append(f"Some stops are quiet in {month_name}; see each stop's season note.")

        if req.mix_hidden:
            hidden = _hidden_near(conn, activities, month, taken, wanted)
            if hidden:
                taken.add(_key(hidden.place_name))
                # Visit it right after the stop it is closest to.
                at = [a for a in activities if a.lat is not None]
                nearest = min(at, key=lambda a: km((a.lat, a.lng), (hidden.lat, hidden.lng))) if at else None
                activities.insert(activities.index(nearest) + 1 if nearest else len(activities), hidden)

        # Straight-line distances, in visiting order. A place pinned at its host place has no
        # distance of its own, so it is skipped rather than shown as "0 km".
        last = None
        for a in activities:
            point = (a.lat, a.lng) if a.lat is not None and not a.location_approximate else None
            a.km_from_previous = round(km(last, point), 1) if last and point else None
            last = point or last
        day_km = round(sum(a.km_from_previous or 0 for a in activities), 1)
        first_point = next(((a.lat, a.lng) for a in activities if a.lat is not None), None)
        from_previous_day = round(km(prev_point, first_point), 1) if prev_point and first_point else None
        prev_point = last or prev_point
        if from_previous_day:
            note += f" About {from_previous_day:g} km in a straight line from yesterday's last stop."

        stay = (
            _pick_stay(conn, base["city"], base["division"], req.min_reviews)
            if req.include_stays
            else None
        )
        if req.include_stays and stay is None:
            notes.append(f"No reviewed accommodation near {base['city'] or 'this stop'} yet.")

        days.append(
            ItineraryDay(
                day=day_no,
                base_city=base["city"],
                district=base["district"],
                division=base["division"],
                travel_level=level,
                travel_note=note,
                activities=activities,
                stay=stay,
                notes=notes,
                day_km=day_km if first_point else None,
                km_from_previous_day=from_previous_day,
            )
        )
        prev_base = base

    # Days the corpus cannot fill are kept — the traveller asked for them — but
    # labelled honestly instead of being padded with repeat stops.
    for _ in range(spare_days):
        day_no += 1
        base = prev_base or {}
        days.append(
            ItineraryDay(
                day=day_no,
                base_city=base.get("city"),
                district=base.get("district"),
                division=base.get("division"),
                travel_level="same_city" if prev_base else "start",
                travel_note="Free day — the corpus has no further reviewed attraction to add.",
                notes=[
                    "Every reviewed attraction matching your filters is already in the plan; "
                    "use this day to rest, explore locally, or extend an earlier stop."
                ],
            )
        )

    planned = [d for d in days if d.activities]
    all_activities = [a for d in days for a in d.activities]
    ratings = [a.avg_rating for a in all_activities if a.avg_rating is not None]
    evidenced = {e.preference_id for a in all_activities for e in a.matched_preferences}
    # With preferences requested, "covered" means those of them the plan can
    # back; without, it is simply everything the plan happens to demonstrate.
    covered = sorted(evidenced & set(wanted)) if wanted else sorted(evidenced)
    uncovered = sorted(set(wanted) - set(covered))

    if uncovered:
        warnings.append(
            "No place in this plan has review evidence for: " + ", ".join(uncovered) + "."
        )
    if len(planned) < req.days:
        warnings.append(
            f"Only {len(planned)} of {req.days} day(s) could be filled from the current corpus."
        )

    summary = ItinerarySummary(
        days=req.days,
        planned_days=len(planned),
        total_activities=len(all_activities),
        unique_places=len({a.place_id for a in all_activities}),
        cities=sorted({a.city for a in all_activities if a.city}),
        divisions=sorted({a.division for a in all_activities if a.division}),
        avg_activity_rating=round(sum(ratings) / len(ratings), 3) if ratings else None,
        evidence_reviews=sum(a.evidence_review_count for a in all_activities),
        requested_preferences=wanted,
        covered_preferences=covered,
        uncovered_preferences=uncovered,
        preference_coverage=round(len(covered) / len(wanted), 4) if wanted else None,
        transfers=sum(1 for d in days if d.travel_level in ("same_division", "cross_division")),
        month=month,
        month_name=month_name,
        by_tier={t: sum(1 for a in all_activities if a.tier == t) for t in ("gem", "lesser_known", "popular")},
        left_out={k: sorted(set(v)) for k, v in left_out.items()},
    )
    return ItineraryPlan(
        request=req.model_dump(), summary=summary, days=days, warnings=warnings
    )


@router.get("/itinerary", response_model=ItineraryPlan)
def get_itinerary(
    conn: sqlite3.Connection = Depends(db.get_conn),
    days: int = Query(3, ge=1, le=14),
    preferences: str | None = Query(None, description="Comma-separated preference_ids"),
    city: str | None = Query(None, description="City to start from"),
    division: str | None = Query(None, description="Restrict the trip to one division"),
    exclude_city: str | None = Query(None, description="Comma-separated cities to skip"),
    pace: str = Query("standard", pattern="^(relaxed|standard|packed)$"),
    include_stays: bool = Query(True),
    min_reviews: int = Query(1, ge=0),
    max_regions: int | None = Query(None, ge=1, le=8),
    month: int | None = Query(None, ge=1, le=12, description="Month of the trip (default: this month)"),
    mix_hidden: bool = Query(True, description="Mix a nearby hidden gem / lesser-known place into each day"),
) -> ItineraryPlan:
    """Build a day-by-day plan from the review corpus.

    Places are ranked with the `/api/recommend` scorer, grouped by the
    geography hierarchy so consecutive days stay near each other, and returned
    with the preference evidence and review snippets that justify each stop.
    """
    return _build_itinerary_impl(
        conn,
        ItineraryRequest(
            days=days,
            preferences=preferences,
            city=city,
            division=division,
            exclude_city=exclude_city,
            pace=pace,
            include_stays=include_stays,
            min_reviews=min_reviews,
            max_regions=max_regions,
            month=month,
            mix_hidden=mix_hidden,
        ),
    )


@router.post("/itinerary", response_model=ItineraryPlan)
def post_itinerary(
    payload: ItineraryRequest = Body(...),
    conn: sqlite3.Connection = Depends(db.get_conn),
) -> ItineraryPlan:
    """Same planner as `GET /api/itinerary`, taking a JSON body."""
    return _build_itinerary_impl(conn, payload)


@router.get("/itinerary/options", response_model=dict)
def itinerary_options(conn: sqlite3.Connection = Depends(db.get_conn)) -> dict:
    """Everything a form needs to build a valid request — read from the DB.

    The frontend renders its controls from this, so new preferences, cities or
    divisions appear after a rebuild without touching the page.
    """
    prefs = db.rows(
        conn,
        "SELECT p.preference_id, p.preference_label, p.category, p.subcategory, "
        "p.preference_type, f.review_count, f.topic_count "
        "FROM preferences p LEFT JOIN v_preference_frequency f "
        "ON f.preference_id = p.preference_id ORDER BY f.review_count DESC, p.preference_id",
    )
    return {
        "preferences": prefs,
        "cities": [
            r["city"]
            for r in db.rows(
                conn,
                "SELECT city FROM v_city_stats WHERE review_count > 0 ORDER BY review_count DESC",
            )
        ],
        "divisions": [
            r["division"]
            for r in db.rows(
                conn,
                "SELECT division, COUNT(*) AS n FROM places WHERE division IS NOT NULL "
                "AND division <> '' GROUP BY division ORDER BY n DESC",
            )
        ],
        "pace": [{"value": k, "activities_per_day": v} for k, v in PACE_ACTIVITIES.items()],
        "max_days": 14,
        "attraction_count": db.scalar(
            conn, "SELECT COUNT(*) FROM places WHERE place_kind = 'attraction'"
        ),
        "accommodation_count": db.scalar(
            conn, "SELECT COUNT(*) FROM places WHERE place_kind = 'accommodation'"
        ),
    }


__all__ = ["router", "ItineraryRequest", "_build_itinerary_impl"]
