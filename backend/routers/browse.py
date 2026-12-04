"""Browse by region: division -> district -> where to go, what to eat, what to do.

The Discoveries tab used to be one table of everything the engine found, with a
threshold on independent reviews. The supervisor's revision: let a visitor pick
a division, then a district, and see what that region offers, grouped the way
a traveller asks: where to go, where to stay, what to eat, what to do, how to
get there, and tips. The threshold stays, applied to every group.

A region's foods, activities, routes and tips are the ones mentioned in reviews
of places *in that region* (`place_attributes`), so "what to eat in Bogura"
means "what reviewers of Bogura's places say they ate". Lesser-known places are
attributed the same way: by the district of the reviews that mention them,
since an undocumented place has no district of its own on record. The response
says so (`attribution`), and the page repeats it.

Nothing here is verified yet unless its `state` says so; candidates are shown
with their state, never presented as confirmed.
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from backend import db
from backend.routers.tiers import tier_fields, tier_index

router = APIRouter(prefix="/api/browse", tags=["browse"])

SECTIONS = [
    ("FOOD", "eat"),
    ("ACTIVITY", "do"),
    ("ACCESS", "getting_there"),
    ("TIP", "tips"),
]
# Transport and advice go out of date; a dish or an activity rarely does.
PERISHABLE = {"ACCESS", "TIP"}
MAX_ITEMS = 60


@router.get("/regions")
def regions(conn: sqlite3.Connection = Depends(db.get_conn)) -> dict:
    """All 8 divisions and 64 districts, with how much data each has."""
    districts = db.rows(
        conn,
        "SELECT district, division, places, reviews, gem_candidates, status "
        "FROM district_coverage ORDER BY division, district",
    )
    divisions: dict[str, dict] = {}
    for d in districts:
        div = divisions.setdefault(d["division"], {
            "division": d["division"], "places": 0, "reviews": 0, "districts": [],
            "districts_with_data": 0,
        })
        div["places"] += d["places"] or 0
        div["reviews"] += d["reviews"] or 0
        div["districts_with_data"] += int((d["places"] or 0) > 0)
        div["districts"].append(d)
    for div in divisions.values():
        # Districts with data first, most reviewed first; empty ones stay listed
        # so the gap is visible rather than hidden.
        div["districts"].sort(key=lambda d: (-(d["reviews"] or 0), d["district"]))
    ordered = sorted(divisions.values(), key=lambda d: (-d["reviews"], d["division"]))
    return {
        "total_places": sum(d["places"] for d in ordered),
        "total_reviews": sum(d["reviews"] for d in ordered),
        "divisions": ordered,
    }


def _scope(conn: sqlite3.Connection, division: str | None, district: str | None) -> tuple[str | None, str | None, dict]:
    """Which level is selected ("district", "division" or None for the country), its value, and a description."""
    if district:
        row = db.one(conn, "SELECT district, division, status FROM district_coverage "
                           "WHERE LOWER(district) = LOWER(?)", [district])
        if row is None:
            raise HTTPException(status_code=404, detail=f"no district {district!r}")
        return "district", row["district"], {
            "level": "district", "name": row["district"], "division": row["division"],
            "coverage": row["status"]}
    if division:
        row = db.one(conn, "SELECT division FROM district_coverage WHERE LOWER(division) = LOWER(?) LIMIT 1",
                     [division])
        if row is None:
            raise HTTPException(status_code=404, detail=f"no division {division!r}")
        return "division", row["division"], {
            "level": "division", "name": row["division"], "division": row["division"]}
    return None, None, {"level": "country", "name": "Bangladesh"}


def _where(level: str | None, value: str | None, district_col: str, division_col: str) -> tuple[str, list]:
    if level is None:
        return "1 = 1", []
    column = district_col if level == "district" else division_col
    return f"LOWER({column}) = LOWER(?)", [value]


@router.get("")
def browse(
    conn: sqlite3.Connection = Depends(db.get_conn),
    division: str | None = Query(None, description="e.g. Sylhet"),
    district: str | None = Query(None, description="e.g. Moulvibazar; wins over division"),
    min_reviews: int = Query(
        2, ge=1,
        description="Minimum independent reviews for anything listed. Section 5.5 wants "
                    "2-3 before anything is a candidate.",
    ),
) -> dict:
    """What a region offers, grouped: where to go and stay, what to eat and do, access, tips."""
    level, value, scope = _scope(conn, division, district)
    cond, params = _where(level, value, "district", "division")
    place_cond, _ = _where(level, value, "p.district", "p.division")
    mention_cond, _ = _where(level, value, "m.found_in_district", "m.found_in_division")

    places = db.rows(
        conn,
        "SELECT p.place_name, p.district, p.division, p.place_kind, p.category, "
        "       s.review_count, s.avg_review_rating, "
        "       g.entity_id AS gem_id, g.visibility, g.already_official "
        "FROM places p JOIN v_place_stats s ON s.place_id = p.place_id "
        "LEFT JOIN gems g ON g.maps_place = p.place_name "
        f"WHERE {place_cond} "
        "ORDER BY s.review_count DESC, p.place_name",
        params,
    )
    by_name = tier_index(conn)["by_name"]
    for p in places:
        p.update(tier_fields(by_name.get(p["place_name"].casefold())))
    go = [p for p in places if p["place_kind"] != "accommodation"]
    stay = [p for p in places if p["place_kind"] == "accommodation"]

    # Lesser-known places: gems that are not themselves a reviewed place and
    # not already well known (Cox's Bazar is a gem candidate by score, but
    # listing it as lesser-known under Patuakhali because Kuakata reviews
    # mention it would be wrong twice). Counted by this region's reviews.
    lesser = db.rows(
        conn,
        "SELECT g.entity_id, g.canonical_name, g.visibility, g.visibility_reason, g.gem_score, g.state, "
        "       COUNT(DISTINCT m.review_id) AS n_reviews, "
        "       GROUP_CONCAT(DISTINCT m.found_in_place) AS found_in "
        "FROM v_mention_evidence m JOIN gems g ON g.entity_id = m.entity_id "
        "WHERE (g.maps_place IS NULL OR g.maps_place NOT IN (SELECT place_name FROM places)) "
        "  AND COALESCE(g.already_official, 0) = 0 "
        f"  AND {mention_cond} "
        "GROUP BY g.entity_id ORDER BY n_reviews DESC, g.gem_score DESC",
        params,
    )
    # Only hidden gems and lesser-known places (the tier rules), and only where they are: a place
    # known to be in another district is not "a spot here" just because reviews here mention it
    # (the Sundarbans used to appear under 12 districts).
    by_entity = tier_index(conn)["by_entity"]
    kept = []
    for row in lesser:
        item = by_entity.get(row["entity_id"])
        if item is None or item["tier"] not in ("gem", "lesser_known"):
            continue
        # A place whose district is unknown is not shown under a district at all: being mentioned
        # in this district's reviews does not put it here.
        if level == "district" and (not item.get("district") or item["district"].casefold() != value.casefold()):
            continue
        if level == "division" and item.get("division") and item["division"].casefold() != value.casefold():
            continue
        row.update(tier_fields(item))
        row["found_in"] = sorted(set(str(row["found_in"] or "").split(",")) - {""})
        row["kind"] = "mentioned_place"
        kept.append(row)
    # Reviewed places of this region that are hidden gems or lesser-known belong here too
    # (Nafakhum in Bandarban, Lala Khal in Sylhet): the page shows the three tiers apart.
    listed = {r["canonical_name"].casefold() for r in kept}
    for p in go:
        if p.get("tier") in ("gem", "lesser_known") and p["place_name"].casefold() not in listed:
            item = by_name.get(p["place_name"].casefold()) or {}
            kept.append({"entity_id": item.get("entity_id"), "canonical_name": p["place_name"],
                         "visibility": p.get("visibility"), "n_reviews": p["review_count"] or 0,
                         "found_in": [p["place_name"]], "kind": "reviewed_place", "state": None,
                         "district": p["district"], **tier_fields(item)})
    lesser = sorted(kept, key=lambda r: (r["tier"] != "gem", -r["n_reviews"]))
    tier_order = {"gem": 0, "lesser_known": 1, "popular": 2}
    go.sort(key=lambda p: (tier_order.get(p.get("tier"), 3), -(p["review_count"] or 0)))

    attributes = db.rows(
        conn,
        "SELECT entity_type, entity_id, name, place_name, n_reviews, last_year, n_recent_reviews, "
        "       example_sentence, example_year "
        f"FROM place_attributes WHERE {cond} ORDER BY n_reviews DESC, example_year DESC",
        params,
    )
    grouped: dict[str, dict[str, dict]] = {t: {} for t, _ in SECTIONS}
    for a in attributes:
        bucket = grouped.get(a["entity_type"])
        if bucket is None:
            continue
        item = bucket.get(a["entity_id"])
        if item is None:
            # Rows arrive most-reviewed first, so the first row's sentence is
            # the one from the place that talks about it most.
            item = bucket[a["entity_id"]] = {
                "entity_id": a["entity_id"], "name": a["name"], "n_reviews": 0,
                "n_recent_reviews": 0, "last_year": None, "places": [],
                "example_sentence": a["example_sentence"], "example_year": a["example_year"],
                "example_place": a["place_name"],
            }
        item["n_reviews"] += a["n_reviews"] or 0
        item["n_recent_reviews"] += a["n_recent_reviews"] or 0
        item["last_year"] = max(filter(None, [item["last_year"], a["last_year"]]), default=None)
        item["places"].append(a["place_name"])

    sections: dict[str, dict] = {}
    for kind, key in SECTIONS:
        items = sorted(grouped[kind].values(), key=lambda i: (-i["n_reviews"], str(i["name"]).lower()))
        for item in items:
            item["stale"] = kind in PERISHABLE and item["n_recent_reviews"] == 0
        kept = [i for i in items if i["n_reviews"] >= min_reviews]
        sections[key] = {"type": kind, "items": kept[:MAX_ITEMS], "total": len(kept),
                         "below_threshold": len(items) - len(kept)}
    sections["go"] = _threshold(go, min_reviews, "review_count")
    sections["stay"] = _threshold(stay, min_reviews, "review_count")
    sections["lesser_known"] = _threshold(lesser, min_reviews, "n_reviews")

    specialities = db.rows(
        conn,
        "SELECT entity_id, name, district, division, reviews_in_district, share, places "
        f"FROM local_specialities WHERE {cond} ORDER BY reviews_in_district DESC",
        params,
    )
    for row in specialities:
        row["places"] = [p for p in str(row["places"] or "").split("|") if p]

    return {
        "scope": scope,
        "min_reviews": min_reviews,
        "summary": {"places": len(places), "reviews": sum(p["review_count"] or 0 for p in places),
                    "by_tier": {t: sum(1 for r in lesser if r.get("tier") == t) for t in ("gem", "lesser_known")}
                    | {"popular": sum(1 for p in go if p.get("tier") == "popular")}},
        "sections": sections,
        "local_specialities": specialities,
        "attribution": "Foods, activities, routes, tips and lesser-known places are listed under "
                       "the region of the reviews that mention them.",
    }


def _threshold(rows: list[dict], min_reviews: int, field: str) -> dict:
    kept = [r for r in rows if (r[field] or 0) >= min_reviews]
    return {"items": kept[:MAX_ITEMS], "total": len(kept), "below_threshold": len(rows) - len(kept)}
