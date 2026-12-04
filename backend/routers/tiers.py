"""Three kinds of place, and a profile for each: what a local would tell you.

    GET /api/tiers                      every place, sorted into popular / lesser_known / gem
    GET /api/tiers?tier=gem&lat=&lng=   only gems, nearest first
    GET /api/tiers/place?name=Gangamati one place's tier and the reason in plain words
    GET /api/profile?name=Gangamati     what to do, eat, when to go, how to get there, know before you go

The rules are numbers in config/tier_rules.json, not code: a future owner can
change "5,000 Google reviews makes a place popular" without a programmer.
Every tier carries `why`, the sentence that explains it, so the website never
shows a label it cannot justify.

A profile is built from what travellers wrote. When a section is empty for a
place, it is filled from the nearest places that have it, and says so
(`from_nearby`): a gem with three reviews still gets a "how to get there".
"""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import zipfile
from datetime import datetime
from collections import Counter
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query

from backend import db
from backend.routers.valve import km as _km

router = APIRouter(prefix="/api", tags=["tiers"])


def km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    return _km((lat1, lng1), (lat2, lng2))

RULES_PATH = db.REPO_ROOT / "config" / "tier_rules.json"
V2_DIR = db.DATA_DIR / "v2"
# The small reader trained on Colab (notebooks/train_student.ipynb) reads every review; its
# results arrive as this one file. Its reports fill in reviews the AI model has not read yet,
# and only the ones it is sure of count. The AI model's own reading always wins.
STUDENT_ZIP = V2_DIR / "student_results.zip"
STUDENT_MIN_CONFIDENCE = 0.6
STUDENT_COPIED_MIN_CONFIDENCE = 0.8
TIERS = ("popular", "lesser_known", "gem")
TIER_LABEL = {"popular": "Popular", "lesser_known": "Lesser-known", "gem": "Hidden gem"}
NEARBY_KM = 40.0
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]

# Profile sections: the old extractor's types and the visitor-report kinds that feed each.
SECTIONS = {
    "what_to_do": {"types": {"ACTIVITY"}, "kinds": {"activity", "attraction", "natural_spot", "water_body"}},
    "what_to_eat": {"types": {"FOOD"}, "kinds": {"dish", "food_spot"}},
    "when_to_go": {"types": set(), "kinds": {"season_tip"}},
    "how_to_get_there": {"types": {"ACCESS"}, "kinds": {"transport"}},
    "know_before_you_go": {"types": {"TIP"}, "kinds": {"problem", "price", "other_tip", "accommodation"}},
}
# Only cues that say *when*: seasons, months, holidays, best time. Plain "night" or
# "morning" mostly describe what happened, not when to come, so they are left out.
SEASON_CUES = re.compile(
    r"\b(winter|summer|monsoon|rainy season|season|december|january|february|march|april|june|july|"
    r"august|september|october|november|eid|weekends?|holidays?|best time|sunset|sunrise|off[- ]?peak)\b|"
    r"শীতকাল|শীতে|বর্ষা|বর্ষায়|গ্রীষ্ম|ঈদ|সূর্যাস্ত|সূর্যোদয়|ছুটির দিন|শুক্রবার|ভরা মৌসুম|মৌসুম|"
    r"\b(shitkal|shite|borshay?|borshakal|eid|chutir din)\b",
    re.IGNORECASE,
)
_EAT_CUES = re.compile(
    r"\b(food|eat|ate|seafood|fish|crab|barbecue|bbq|restaurant|hotel food|tea|dish|lunch|dinner|breakfast|"
    r"khabar|khaowa|mach|maach)\b|খাবার|খেতে|খেয়ে|খাওয়া|মাছ|কাঁকড়া|রেস্টুরেন্ট|ভর্তা|শুঁটকি", re.IGNORECASE)
_GO_CUES = re.compile(
    r"\b(boat|trawler|launch|bus|cng|auto|rickshaw|bike|motorbike|van|road|km|kilometers?|minutes?|hours?|"
    r"by foot|walk(ing)?|route|from \w+ to)\b|ট্রলার|নৌকা|লঞ্চ|বাস|সিএনজি|অটো|রিকশা|বাইক|মোটরসাইকেল|"
    r"ভ্যান|রাস্তা|কিমি|কিলোমিটার|মিনিট|ঘণ্টা|ঘন্টা|যেতে|যাওয়া যায়|পৌঁছা", re.IGNORECASE)
_KNOW_CUES = re.compile(
    r"\b(careful|caution|danger|unsafe|safe|beware|avoid|price|cost|taka|tk|ticket|fee|expensive|cheap|"
    r"bargain|dirty|crowded|closed)\b|সাবধান|সতর্ক|বিপদ|নিরাপদ|টাকা|ভাড়া|দাম|টিকিট|ফি|নোংরা|ভিড়|বন্ধ",
    re.IGNORECASE)
_NORM = re.compile(r"\(.*?\)|[^\w\s]", re.UNICODE)


def _section_of(sentence: str) -> str:
    """Which profile section a traveller's sentence about a place belongs to, by its words."""
    s = sentence or ""
    if _KNOW_CUES.search(s):
        return "know_before_you_go"
    if _GO_CUES.search(s):
        return "how_to_get_there"
    if _EAT_CUES.search(s):
        return "what_to_eat"
    if SEASON_CUES.search(s):
        return "when_to_go"
    return "what_to_do"


def norm(name: str) -> str:
    """'The Sundarbans' -> 'sundarbans'; "Saint Martin's Island" -> 'saint martins island'."""
    n = _NORM.sub("", name.casefold()).strip()
    n = re.sub(r"^the\s+", "", n)
    return re.sub(r"\s+", " ", n)


def _areas_not_places(conn: sqlite3.Connection, r: dict) -> set[str]:
    """Districts, divisions, upazilas, rivers: places people go *to*, not things to visit."""
    names = {norm(x) for x in r.get("not_a_place", [])}
    path = db.DATA_DIR / "bd_districts.csv"
    if path.exists():
        with path.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                for v in row.values():
                    if v and v.strip() and not v.strip().isdigit():
                        names.add(norm(v))
    for row in db.rows(conn, "SELECT candidate, known_as FROM unlisted_candidates WHERE status LIKE '%administrative area%'"):
        names |= {norm(row["candidate"])} | ({norm(row["known_as"])} if row["known_as"] else set())
    return names


def rules() -> dict:
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- tiers

def _official_names(conn: sqlite3.Connection) -> set[str]:
    names = {r["traveller_name"].casefold() for r in db.rows(
        conn, "SELECT traveller_name FROM official_spots WHERE match != 'none' AND traveller_name IS NOT NULL")}
    names |= {r["traveller_name"].casefold() for r in db.rows(
        conn, "SELECT traveller_name FROM official_links WHERE traveller_name IS NOT NULL")}
    return names


def decide_tier(item: dict, r: dict) -> tuple[str, str]:
    """(tier, why). `item` carries google_reviews, visibility, on_official_list, traveller_reviews."""
    pop, gem = r["popular"], r["gem"]
    g = item.get("google_reviews")
    vis = item.get("visibility")
    official = bool(item.get("on_official_list"))
    n = int(item.get("traveller_reviews") or 0)
    if g is not None and g >= pop["google_reviews_at_least"]:
        return "popular", f"{g:,} Google reviews"
    if vis in pop["well_known_visibility"]:
        return "popular", "well documented on maps and in encyclopaedias"
    if official and n >= pop["official_list_and_traveller_reviews_at_least"]:
        return "popular", f"on the government tourist list and written about in {n} traveller reviews"
    if (vis in gem["visibility"] and not (official and gem["must_not_be_on_official_list"])
            and (g is None or g <= gem["google_reviews_at_most"]) and n >= gem["traveller_reviews_at_least"]):
        where = "not on any map" if vis == "V0" else "barely on maps"
        return "gem", f"{n} travellers wrote about it, it is not on the government list and is {where}"
    reasons = []
    if g is not None:
        reasons.append(f"{g:,} Google reviews")
    if official:
        reasons.append("on the government tourist list")
    if vis == "V2":
        reasons.append("moderately documented")
    if vis in gem["visibility"] and n < gem["traveller_reviews_at_least"]:
        reasons.append(f"only {n} traveller review(s) so far, too few to call it a gem")
    return "lesser_known", ", ".join(reasons) or "known, but far from famous"


def _name_words(name: str, generic: set[str]) -> set[str]:
    return {w for w in norm(name).split() if len(w) >= 5 and w not in generic}


def _part_of_popular_destination(items: list[dict], r: dict) -> None:
    """A spot inside a famous destination is popular too: "Sunset Point Kuakata" is part of
    Kuakata, "Mahasthan Archaeological Museum" part of Mahasthangarh. It shares a distinctive
    word of a popular place's name (one may be the start of the other) and lies close to it.
    Hidden gems are never changed: a gem near Kuakata is still a gem."""
    rule = r.get("part_of_popular_destination") or {}
    if not rule:
        return
    generic = {w.casefold() for w in rule.get("generic_words", [])}
    within = float(rule.get("within_km", 25))
    popular = [(p, _name_words(p["name"], generic)) for p in items
               if p["tier"] == "popular" and p.get("lat") is not None]
    for item in items:
        if item["tier"] != "lesser_known" or item.get("lat") is None:
            continue
        mine = _name_words(item["name"], generic)
        for p, words in popular:
            if not any(a.startswith(b) or b.startswith(a) for a in mine for b in words):
                continue
            if km(item["lat"], item["lng"], p["lat"], p["lng"]) <= within:
                item["tier"], item["why"] = "popular", f"part of {p['name']}, a popular destination"
                break


def all_places(conn: sqlite3.Connection) -> list[dict]:
    r = rules()
    official = _official_names(conn)
    popularity = {row["place_name"].casefold(): row["google_review_count"]
                  for row in db.rows(conn, "SELECT place_name, google_review_count FROM place_popularity")}
    items: dict[str, dict] = {}
    for p in db.rows(conn, "SELECT place_id, place_name, district, division, place_kind, lat, lng, review_count "
                           "FROM v_place_stats"):
        if p["place_kind"] in r["leave_out_place_kinds"]:
            continue
        key = p["place_name"].casefold()
        items[key] = {
            "name": p["place_name"], "kind": "reviewed_place", "id": p["place_id"],
            "district": p["district"], "division": p["division"], "lat": p["lat"], "lng": p["lng"],
            "google_reviews": popularity.get(key), "visibility": None,
            "on_official_list": key in official, "traveller_reviews": int(p["review_count"] or 0),
        }
    areas = _areas_not_places(conn, r)
    by_norm = {norm(i["name"]): k for k, i in items.items()}
    for g in db.rows(conn, "SELECT entity_id, canonical_name, visibility, maps_review_count, on_official_list, "
                           "n_reviews, lat, lng, near_place, divisions, state FROM gems"):
        if g["state"] in r["leave_out_states"]:
            continue
        key = g["canonical_name"].casefold()
        n = norm(g["canonical_name"])
        # The same place under a longer name: "Kuakata" -> "Kuakata Sea Beach". Every reviewed place
        # that starts with the name learns how well known it is; the shortest one absorbs the mention.
        same = [items[by_norm[n]]] if n in by_norm else sorted(
            (i for k2, i in items.items() if i["kind"] == "reviewed_place" and len(n) >= 5
             and (norm(i["name"]) + " ").startswith((n + " ", n + "s "))), key=lambda i: len(i["name"]))
        if n in areas:
            # A district or river ("Cox's Bazar", "Padma") is not itself a spot, and its reviews are
            # not the spot's reviews. It only tells a spot with no Google count how famous its area is.
            for i in same:
                if i["google_reviews"] is None and not i["visibility"]:
                    i["visibility"] = g["visibility"]
            continue
        if same:
            for i in same:
                if i["google_reviews"] is None or i is same[0]:
                    i["visibility"] = i["visibility"] or g["visibility"]
                i["on_official_list"] |= bool(g["on_official_list"]) and i is same[0]
            same[0]["traveller_reviews"] += int(g["n_reviews"] or 0)
            same[0]["entity_id"] = g["entity_id"]
            same[0]["also_called"] = g["canonical_name"]
            continue
        district = db.scalar(conn, "SELECT district FROM places WHERE place_name = ?", [g["near_place"]]) \
            if g["near_place"] else None
        items[key] = {
            "name": g["canonical_name"], "kind": "mentioned_place", "id": g["entity_id"], "entity_id": g["entity_id"],
            "district": district, "division": (g["divisions"] or "").split("|")[0] or None,
            "lat": g["lat"], "lng": g["lng"], "near_place": g["near_place"],
            "google_reviews": g["maps_review_count"] if g["maps_review_count"] is not None else popularity.get(key),
            "visibility": g["visibility"], "on_official_list": bool(g["on_official_list"]) or key in official,
            "traveller_reviews": int(g["n_reviews"] or 0),
        }
    # A mapped place with no district takes the district of the nearest reviewed place, if close.
    located = [i for i in items.values() if i["kind"] == "reviewed_place" and i.get("lat") is not None]
    for item in items.values():
        if item.get("district") or item.get("lat") is None or not located:
            continue
        near = min(located, key=lambda i: km(item["lat"], item["lng"], i["lat"], i["lng"]))
        if km(item["lat"], item["lng"], near["lat"], near["lng"]) <= 20:
            item["district"], item["division"] = near["district"], item.get("division") or near["division"]
    for item in items.values():
        item["tier"], item["why"] = decide_tier(item, r)
    _part_of_popular_destination(list(items.values()), r)
    for item in items.values():
        item["tier_label"] = TIER_LABEL[item["tier"]]
    return sorted(items.values(), key=lambda i: (TIERS.index(i["tier"]), -i["traveller_reviews"], i["name"]))


_INDEX: dict[str, tuple] = {}


def tier_index(conn: sqlite3.Connection) -> dict:
    """One shared answer to "which tier is this?", for every route the website already calls.

    `by_entity` maps a mentioned-place entity id, `by_name` a place name (case-folded), to its tier
    item. Districts, rivers, hotels and rejected entities are in neither, so a caller that finds
    nothing must not show the thing as a place to visit. Rebuilt when the database or rules change.
    Callers must copy fields, never change the items.
    """
    stamp = (db.DB_PATH.stat().st_mtime if db.DB_PATH.exists() else 0.0, RULES_PATH.stat().st_mtime)
    hit = _INDEX.get("index")
    if hit and hit[0] == stamp:
        return hit[1]
    items = all_places(conn)
    by_name: dict[str, dict] = {i["name"].casefold(): i for i in items}
    for i in items:
        if i.get("also_called"):
            by_name.setdefault(i["also_called"].casefold(), i)
    index = {"items": items, "by_entity": {i["entity_id"]: i for i in items if i.get("entity_id")},
             "by_name": by_name}
    _INDEX["index"] = (stamp, index)
    return index


def tier_fields(item: dict | None) -> dict:
    """The three fields every place carries on the website: tier, its label, and why."""
    if not item:
        return {"tier": None, "tier_label": None, "tier_why": None}
    return {"tier": item["tier"], "tier_label": item["tier_label"], "tier_why": item["why"]}


@router.get("/tiers")
def list_tiers(
    conn: sqlite3.Connection = Depends(db.get_conn),
    tier: str | None = Query(None, pattern="^(popular|lesser_known|gem)$"),
    division: str | None = None,
    lat: float | None = Query(None, ge=-90, le=90),
    lng: float | None = Query(None, ge=-180, le=180),
    limit: int = Query(200, ge=1, le=1000),
) -> dict:
    """Places sorted into the three tiers. With lat/lng: nearest first, with distance."""
    items = all_places(conn)
    counts = Counter(i["tier"] for i in items)
    if tier:
        items = [i for i in items if i["tier"] == tier]
    if division:
        items = [i for i in items if (i.get("division") or "").casefold() == division.casefold()]
    if lat is not None and lng is not None:
        for i in items:
            i["distance_km"] = round(km(lat, lng, i["lat"], i["lng"]), 1) if i["lat"] is not None else None
        items.sort(key=lambda i: (i["distance_km"] is None, i["distance_km"] or 0))
    return {"counts": {t: counts.get(t, 0) for t in TIERS}, "labels": TIER_LABEL,
            "rules_version": rules()["version"], "total": len(items), "places": items[:limit]}


def find_place(conn: sqlite3.Connection, name: str) -> dict:
    key = name.casefold().strip()
    items = all_places(conn)
    hit = next((i for i in items if i["name"].casefold() == key or str(i.get("id")).casefold() == key), None)
    if hit is None:
        hit = next((i for i in items if key in i["name"].casefold()), None)
    if hit is None:
        raise HTTPException(status_code=404, detail=f"no place {name!r}")
    return hit


@router.get("/tiers/place")
def place_tier(name: str = Query(...), conn: sqlite3.Connection = Depends(db.get_conn)) -> dict:
    return find_place(conn, name)


# --------------------------------------------------------------------------- profile

def _student_rows(member: str) -> list[dict]:
    """One CSV from student_results.zip, or nothing if the file is missing or broken."""
    if not STUDENT_ZIP.exists():
        return []
    try:
        with zipfile.ZipFile(STUDENT_ZIP) as z:
            name = next((n for n in z.namelist() if n.rsplit("/", 1)[-1] == member), None)
            if name is None:
                return []
            with z.open(name) as f:
                return list(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8")))
    except (zipfile.BadZipFile, OSError, UnicodeDecodeError, csv.Error):
        return []


def _confidence(row: dict, field: str = "confidence") -> float:
    try:
        return float(row.get(field) or 0)
    except ValueError:
        return 0.0


@lru_cache(maxsize=4)
def _visitor_reports(stamp: tuple) -> list[dict]:
    """Facts read from reviews (data/v2/visitor_reports_<version>.csv), newest logic first per review;
    then the student's reports for reviews the AI model has not read, when it is sure of them."""
    seen, out = set(), []
    for path in sorted(V2_DIR.glob("visitor_reports_v*.csv"), reverse=True):
        if "test" in path.stem:
            continue
        with path.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        ids = {r["review_id"] for r in rows}
        for r in rows:
            if r["review_id"] not in seen:
                out.append(r)
        seen |= ids
    seen |= _ai_read_review_ids()
    for r in _student_rows("visitor_reports_student.csv"):
        if r["review_id"] not in seen and r.get("kind") and _confidence(r) >= STUDENT_MIN_CONFIDENCE:
            out.append(r)
    return out


def _ai_read_review_ids() -> set[str]:
    """Every review the AI model read, including ones it found nothing in."""
    ids: set[str] = set()
    for path in V2_DIR.glob("understood_v*.csv"):
        if "test" not in path.stem:
            with path.open(encoding="utf-8") as f:
                ids |= {r["review_id"] for r in csv.DictReader(f) if r.get("status") == "ok"}
    return ids


def _v2_stamp() -> tuple:
    if not V2_DIR.exists():
        return ()
    return tuple((p.name, p.stat().st_mtime) for p in sorted(
        [*V2_DIR.glob("visitor_reports_v*.csv"), *V2_DIR.glob("understood_v*.csv"), STUDENT_ZIP]) if p.exists())


def visitor_reports() -> list[dict]:
    return _visitor_reports(_v2_stamp())


_COPY_MARKS = re.compile(r"\[citation needed\]|\[\d{1,3}\]|wikipedia|উইকিপিডিয়া|practical information\W+best time",
                         re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?।])\s+")
_COPIED: dict[str, tuple] = {}


def copied_review_ids(conn: sqlite3.Connection) -> set[str]:
    """Reviews whose text is copied from somewhere, so they never count as a traveller's experience:
    the reading step marked them copied (looks_copied), they carry encyclopaedia marks, or a long
    sentence in them appears word for word in another review. Rebuilt when the data changes."""
    files = sorted(V2_DIR.glob("understood_v*.csv")) if V2_DIR.exists() else []
    stamp = (db.DB_PATH.stat().st_mtime if db.DB_PATH.exists() else 0.0, _v2_stamp())
    hit = _COPIED.get("ids")
    if hit and hit[0] == stamp:
        return hit[1]
    ids: set[str] = set()
    for path in files:
        if "test" in path.stem:
            continue
        with path.open(encoding="utf-8") as f:
            ids |= {r["review_id"] for r in csv.DictReader(f) if str(r.get("looks_copied")).lower() == "true"}
    ai_read = _ai_read_review_ids()
    ids |= {r["review_id"] for r in _student_rows("reviews_student.csv")
            if r["review_id"] not in ai_read and str(r.get("looks_copied")).lower() == "true"
            and _confidence(r, "copied_confidence") >= STUDENT_COPIED_MIN_CONFIDENCE}
    owners: dict[str, set[str]] = {}
    for r in db.rows(conn, "SELECT review_id, COALESCE(review_text_original, review_text_clean) AS t FROM reviews"):
        text = r["t"] or ""
        if _COPY_MARKS.search(text):
            ids.add(r["review_id"])
        for s in _SENTENCE.split(text):
            s = " ".join(s.split()).casefold()
            if len(s) >= 80:
                owners.setdefault(s, set()).add(r["review_id"])
    for who in owners.values():
        if len(who) >= 2:
            ids |= who
    _COPIED["ids"] = (stamp, ids)
    return ids


# Practical facts go out of date; a scenic view does not. These kinds are marked "may be out of
# date" when the newest review saying them is older than the recency window.
PERISHABLE_KINDS = {"price", "transport", "problem", "accommodation", "food_spot", "other_tip"}
_REVIEW_DATES: dict[str, tuple] = {}


def _review_dates() -> dict[str, str]:
    """review_id -> review date, so facts from any reader (the student has none) carry a date."""
    stamp = db.DB_PATH.stat().st_mtime if db.DB_PATH.exists() else 0.0
    hit = _REVIEW_DATES.get("dates")
    if hit and hit[0] == stamp:
        return hit[1]
    conn = db.connect()
    try:
        dates = {r["review_id"]: r["review_date"] for r in db.rows(conn, "SELECT review_id, review_date FROM reviews")
                 if r["review_date"]}
        window = int(db.meta_value(conn, "recency_window_years") or 3)
    finally:
        conn.close()
    dates["__window_years__"] = str(window)
    _REVIEW_DATES["dates"] = (stamp, dates)
    return dates


def _is_stale(date: str | None, kind: str | None) -> bool:
    if kind not in PERISHABLE_KINDS or not date:
        return False
    window = int(_review_dates().get("__window_years__", 3))
    return int(str(date)[:4]) < datetime.now().year - window


def _report_entry(r: dict) -> dict:
    date = r.get("review_date") or _review_dates().get(r["review_id"])
    return {"text": r["text_as_written"], "meaning": r.get("english_gloss") or None, "kind": r["kind"],
            "stance": r["stance"], "first_hand": r.get("first_hand"), "review_id": r["review_id"],
            "date": date or None, "stale": _is_stale(date, r["kind"]), "source": "traveller review"}


_WORDS = re.compile(r"[^\wঀ-৿]+")


def merge_repeats(items: list[dict]) -> list[dict]:
    """The same thing said in several reviews becomes one line that says how many travellers said it,
    and how many of them recommended it or warned against it. Lines more travellers agree on come
    first; official notices keep their place at the top."""
    out: list[dict] = []
    by_key: dict[str, dict] = {}
    for it in items:
        key = _WORDS.sub(" ", str(it.get("text") or "").casefold()).strip()
        if not key or it.get("kind") in ("official notice", "protected area"):
            out.append(it)
            continue
        if key in by_key:
            kept = by_key[key]
            kept["_ids"].add(it.get("review_id"))
            kept["_base"] = max(kept["_base"], int(it.get("travellers") or it.get("reviews") or 0))
            if it.get("stance"):
                kept["_stances"][it["stance"]] = kept["_stances"].get(it["stance"], 0) + 1
            if (it.get("date") or "") > (kept.get("date") or ""):
                kept["date"], kept["stale"] = it.get("date"), it.get("stale", False)
            continue
        kept = {**it, "_ids": {it.get("review_id")}, "_base": int(it.get("travellers") or it.get("reviews") or 0),
                "_stances": dict(it.get("stances") or ({it["stance"]: 1} if it.get("stance") else {}))}
        by_key[key] = kept
        out.append(kept)
    for it in out:
        ids, stances, base = it.pop("_ids", None), it.pop("_stances", None), it.pop("_base", 0)
        if ids is not None:
            it["travellers"] = max(base, len({i for i in ids if i}), 1)
        if stances:
            it["stances"] = stances
    official = [i for i in out if i.get("kind") in ("official notice", "protected area")]
    rest = [i for i in out if i not in official]
    rest.sort(key=lambda i: (-(i.get("travellers") or 1), -int(str(i.get("date") or i.get("last_year") or 0)[:4] or 0)))
    return official + rest


def _sections_for_place(conn: sqlite3.Connection, place_name: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {s: [] for s in SECTIONS}
    copied = copied_review_ids(conn)
    for row in db.rows(conn, "SELECT entity_type, name, n_reviews, last_year, n_recent_reviews, example_sentence, "
                             "example_review_id FROM place_attributes WHERE LOWER(place_name) = LOWER(?) "
                             "ORDER BY n_reviews DESC", [place_name]):
        if row["example_review_id"] in copied:
            continue
        for section, feed in SECTIONS.items():
            if row["entity_type"] in feed["types"]:
                out[section].append({"text": row["example_sentence"], "about": row["name"],
                                     "reviews": row["n_reviews"], "last_year": row["last_year"],
                                     "date": _review_dates().get(row["example_review_id"]),
                                     "stale": row["entity_type"] in {"ACCESS", "TIP"} and not row["n_recent_reviews"],
                                     "review_id": row["example_review_id"], "source": "traveller review"})
    for r in visitor_reports():
        if r["place_name"].casefold() != place_name.casefold() or r["relation"] not in ("here", "unclear") \
                or r["review_id"] in copied:
            continue
        for section, feed in SECTIONS.items():
            if r["kind"] in feed["kinds"] and _says_something(r["text_as_written"]):
                out[section].append(_report_entry(r))
    return {k: merge_repeats(v) for k, v in out.items()}


def _says_something(text: str | None) -> bool:
    """A one-word fragment ("CNG", "fare") tells a traveller nothing on its own."""
    return len(str(text or "").split()) >= 2 and len(str(text or "").strip()) >= 8


def _when_to_go(conn: sqlite3.Connection, place_id: str | None) -> dict:
    if not place_id:
        return {"busiest_months": [], "quotes": []}
    copied = copied_review_ids(conn)
    months = db.rows(conn, "SELECT CAST(substr(review_month, 6, 2) AS INTEGER) AS m, COUNT(*) AS n FROM reviews "
                           "WHERE place_id = ? AND review_month IS NOT NULL GROUP BY m ORDER BY n DESC", [place_id])
    total = sum(m["n"] for m in months) or 1
    busiest = [{"month": MONTHS[m["m"] - 1], "share": round(m["n"] / total, 3)} for m in months[:3] if m["m"]]
    quotes = []
    for r in db.rows(conn, "SELECT review_id, review_date, COALESCE(review_text_original, review_text_clean) AS t "
                           "FROM reviews WHERE place_id = ? AND review_rating >= 4 ORDER BY review_date DESC", [place_id]):
        if r["review_id"] in copied:
            continue
        for sentence in re.split(r"(?<=[.!?।])\s+", r["t"] or ""):
            if 25 <= len(sentence) <= 220 and SEASON_CUES.search(sentence):
                quotes.append({"text": sentence.strip(), "review_id": r["review_id"], "date": r["review_date"],
                               "source": "traveller review"})
                break
        if len(quotes) >= 4:
            break
    return {"busiest_months": busiest, "quotes": quotes}


def _know_before(conn: sqlite3.Connection, name: str) -> list[dict]:
    notes = []
    for s in db.rows(conn, "SELECT status, note, as_of, source FROM place_status WHERE LOWER(place) = LOWER(?) "
                           "OR LOWER(?) LIKE '%' || LOWER(place) || '%'", [name, name]):
        notes.append({"text": s["note"], "status": s["status"], "as_of": s["as_of"], "source": s["source"],
                      "kind": "official notice"})
    for f in db.rows(conn, "SELECT fragility, restriction, protected_areas FROM fragility_flags "
                           "WHERE LOWER(name) = LOWER(?)", [name]):
        if (f["restriction"] and str(f["restriction"]).strip().lower() not in ("none", "unknown", "")) \
                or f["fragility"] in ("protected", "eca"):
            notes.append({"text": f["restriction"] or f"fragile area ({f['fragility']})",
                          "kind": "protected area", "source": "protected-area register"})
    return notes


def _official_access(conn: sqlite3.Connection, name: str) -> list[dict]:
    return [{"text": r["transportation"], "source": f"official list ({r['district']})", "official_title": r["title"]}
            for r in db.rows(conn, "SELECT title, district, transportation FROM official_spots "
                                   "WHERE LOWER(traveller_name) = LOWER(?) AND transportation IS NOT NULL "
                                   "AND TRIM(transportation) != ''", [name])]


@router.get("/profile")
def place_profile(
    name: str = Query(..., description="Place name, as in /api/tiers"),
    conn: sqlite3.Connection = Depends(db.get_conn),
    per_section: int = Query(5, ge=1, le=20),
) -> dict:
    """Everything a local would tell you about one place, each line traceable to its source."""
    place = find_place(conn, name)
    host = place["name"] if place["kind"] == "reviewed_place" else None
    sections = _sections_for_place(conn, host) if host else {s: [] for s in SECTIONS}

    copied = copied_review_ids(conn)
    approx = False
    if place["kind"] == "mentioned_place" and place.get("entity_id"):
        evidence = [e for e in db.rows(conn, "SELECT sentence, review_id, review_date, found_in_place, language "
                                             "FROM v_mention_evidence WHERE entity_id = ? ORDER BY review_date DESC "
                                             "LIMIT 40", [place["entity_id"]])
                    if e["review_id"] not in copied][:20]
        place["what_travellers_said"] = [{"text": e["sentence"], "review_id": e["review_id"], "date": e["review_date"],
                                          "written_about": e["found_in_place"], "language": e["language"],
                                          "source": "traveller review"} for e in evidence]
        # Its own words first: each sentence about the place goes to the section its words point to.
        seen_text: set[str] = set()
        for e in evidence:
            key = " ".join((e["sentence"] or "").split()).casefold()
            if not key or key in seen_text:
                continue
            seen_text.add(key)
            sections[_section_of(e["sentence"])].append({
                "text": e["sentence"], "about": place["name"], "review_id": e["review_id"], "date": e["review_date"],
                "written_about": e["found_in_place"], "source": "traveller review", "own": True})
        for r in visitor_reports():
            where = (r.get("where_as_written") or "") + " " + r["text_as_written"]
            if place["name"].casefold() in where.casefold() and r["review_id"] not in copied:
                for section, feed in SECTIONS.items():
                    if r["kind"] in feed["kinds"] and _says_something(r["text_as_written"]):
                        sections[section].append(_report_entry(r))
        approx = db.scalar(conn, "SELECT coord_source FROM gems WHERE entity_id = ?",
                           [place["entity_id"]]) == "near_host_place"
    place["location_approximate"] = bool(approx)
    if approx:
        place["location_note"] = f"Exact spot not mapped yet; shown at {place.get('near_place')}, the place whose reviews mention it."

    sections["how_to_get_there"] = _official_access(conn, place["name"]) + sections["how_to_get_there"]
    sections["know_before_you_go"] = _know_before(conn, place["name"]) + sections["know_before_you_go"]
    when = _when_to_go(conn, place["id"] if place["kind"] == "reviewed_place" else None)
    sections["when_to_go"] += when["quotes"]
    busiest, busiest_from = when["busiest_months"], None

    # A section with too little -> topped up from the nearest places that have it, labelled as such.
    # A reviewed place is topped up only when the section is empty; a mentioned place (a gem, found
    # in passing) always gets its nearby context after its own lines.
    filled_from: dict[str, list[str]] = {}
    if place.get("lat") is not None:
        neighbours = sorted(
            (p for p in db.rows(conn, "SELECT place_id, place_name, place_kind, lat, lng FROM places "
                                      "WHERE lat IS NOT NULL")
             if p["place_name"].casefold() != place["name"].casefold() and p["place_kind"] != "accommodation"),
            key=lambda p: km(place["lat"], place["lng"], p["lat"], p["lng"]))
        neighbours = [p for p in neighbours if km(place["lat"], place["lng"], p["lat"], p["lng"]) <= NEARBY_KM][:5]
        cache: dict[str, dict] = {}
        top_up = place["kind"] == "mentioned_place"
        for section in SECTIONS:
            if sections[section] and not (top_up and len(sections[section]) < per_section):
                continue
            for p in neighbours:
                if section == "when_to_go":
                    w = _when_to_go(conn, p["place_id"])
                    got = w["quotes"]
                    if busiest == [] and w["busiest_months"]:
                        busiest, busiest_from = w["busiest_months"], p["place_name"]
                else:
                    got = cache.setdefault(p["place_name"], _sections_for_place(conn, p["place_name"]))[section]
                if got:
                    # A gem pinned at its host place has no real distance to it.
                    dist = None if approx else round(km(place["lat"], place["lng"], p["lat"], p["lng"]), 1)
                    room = per_section - len(sections[section])
                    sections[section] += [{**e, "from_nearby": p["place_name"], "distance_km": dist}
                                          for e in got[:room]]
                    filled_from.setdefault(section, []).append(p["place_name"])
                    break

    return {
        "place": place,
        "busiest_months": busiest,
        "busiest_months_from_nearby": busiest_from,
        "sections": {s: merge_repeats(v)[:per_section] for s, v in sections.items()},
        "filled_from_nearby": filled_from,
        "empty_sections": [s for s, v in sections.items() if not v],
    }
