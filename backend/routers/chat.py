"""Phase 9 — retrieval-based chatbot.

No LLM call and no API key: the message is classified into a small set of
intents by keyword regexes, entities (place / city / preference) are matched
against whatever is currently in the database, and the reply is composed from
the same read-only views `/api/search`, `/api/recommend`, `/api/compare` and
`/api/places` already serve (imported and called in-process, not duplicated).
Because nothing here is hardcoded to specific place or preference ids, new
places, cities or preferences added in a later rebuild are picked up with no
code change — the same forward-compatibility goal as the rest of Phase 8.

Receipts (master plan: "grounded assistant with receipts"). Answers about what
the hidden-gem engine found carry `receipts`: the review, its place and date,
and the exact character span the claim rests on, taken from the mentions
table's stored offsets. `/api/receipts/{review_id}` returns that review split
around the span, so the page can show the reviewer's own words with the cited
part marked. Nothing in a reply is generated: every place, food or activity
named in it is one a real review names, at offsets anyone can check.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from fastapi import HTTPException, Query

from backend import db
from backend.routers.browse import browse as _browse_impl
from backend.routers.discovery import _compare_impl, _recommend_impl, _search_impl
from backend.routers.itinerary import ItineraryRequest, _build_itinerary_impl
from backend.routers.places import _get_place_impl, _list_places_impl
from backend.routers.alerts import BANGLA_NAMES, _reports as _problem_reports, news_for
from backend.routers.nearby import near as _near_impl
from backend.routers.tiers import find_place, tier_index

router = APIRouter(prefix="/api", tags=["chat"])

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "have", "about", "near",
    "some", "good", "nice", "want", "looking", "places", "place", "things",
    "what", "whats", "where", "wheres", "tell", "know", "does", "any",
    "there", "you", "your", "are", "can", "could", "would", "like", "into",
    "from", "who", "how", "much", "many", "than", "then", "also", "very",
}

WORD_RE = re.compile(r"[a-z']+")

GREETING_RE = re.compile(r"\b(hi|hello|hey|salam|assalamualaikum|good morning|good afternoon|good evening)\b")
THANKS_RE = re.compile(r"\b(thanks|thank you|thx|cheers)\b")
COMPARE_RE = re.compile(r"\b(compare|versus)\b|\bvs\.?\b")
REVIEW_RE = re.compile(r"\b(reviews?|say about|feedback|opinions?|worth (it|visiting))\b")
RECOMMEND_RE = re.compile(
    r"\b(recommend|suggest|best|top|where (should|can) i|things to do|"
    r"good places?|looking for|want to (see|visit|go))\b"
)
ACCOMMODATION_RE = re.compile(r"\b(hotel|hotels|resort|stay|accommodation|room)\b")
ATTRACTION_RE = re.compile(r"\b(attraction|sightseeing|beach|tour|monument)\b")
# Phase 10: trip planning. "itinerary"/"plan a trip" on its own is enough; a
# bare duration ("4 days in Sylhet") also reads as a planning request.
ITINERARY_RE = re.compile(
    # An explicit planning word…
    r"\b(itinerary|trip plan|road ?trip)\b"
    # …or "plan" with a trip-shaped object somewhere after it ("plan a trip",
    # "plan a relaxed week around Cox's Bazar", "plan my 4 day tour")…
    r"|\bplan\b[^.?!]{0,40}?\b(trip|tour|holiday|vacation|week|weekend|days?|nights?)\b"
    # …or a bare duration, which reads as a planning request on its own.
    r"|\b\d+\s*[- ]?\s*(day|days|night|nights)\b"
)
DAYS_RE = re.compile(r"(\d+)\s*[- ]?\s*(day|days|night|nights)\b")
WEEK_RE = re.compile(r"\b(a |one )?week\b")
WEEKEND_RE = re.compile(r"\bweekend\b")
RELAXED_RE = re.compile(r"\b(relaxed|slow|chill|easy|lazy)\b")
PACKED_RE = re.compile(r"\b(packed|busy|as much as possible|fast|intense)\b")

MAX_TRIP_DAYS = 14


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
    limit: int = Field(5, ge=1, le=20)


class ChatResponse(BaseModel):
    intent: str
    reply: str
    entities: dict[str, Any] = {}
    results: list[dict[str, Any]] = []
    suggestions: list[str] = []
    # The review spans the reply rests on: review_id, place, date, language,
    # surface, start, end (code-point offsets into the reviewer's own text).
    receipts: list[dict[str, Any]] = []


EAT_RE = re.compile(r"\b(eat|food|foods|dish|dishes|try|cuisine|speciality|specialty)\b|খাবার|খাওয়া")
DO_RE = re.compile(r"\b(things to do|what to do|activities|activity|do in|do at|do around)\b|করার")
ABOUT_RE = re.compile(r"\b(what is|what's|tell me about|about|where is|who knows|heard of)\b|কী|কোথায়")
RECEIPTS_PER_ITEM = 1
RECEIPTS_PER_ENTITY = 3

# The three tiers and the 7-day alerts (the traveller's main questions), in English, Banglish and Bangla.
HIDDEN_RE = re.compile(
    r"\b(hidden|gems?|lesser[- ]known|less[- ]known|little[- ]known|offbeat|off[- ]the[- ]beaten|"
    r"unexplored|secret|undiscovered|quiet(er)? places?|ochena|ojana|lukano)\b|"
    r"অজানা|অচেনা|লুকানো|লুকিয়ে|কম পরিচিত|গোপন|নিরিবিলি")
ALERT_RE = re.compile(
    r"\b(blocked|blockade|closed|open now|is it open|safe|unsafe|danger|news|situation|condition|"
    r"strike|hartal|curfew|landslide|flood|road (block|closed|condition)|warning|alerts?|"
    r"obstha|poristhiti|khobor|bondho)\b|"
    r"অবরোধ|বন্ধ|খোলা|নিরাপদ|বিপদ|পরিস্থিতি|অবস্থা|খবর|হরতাল|ধস|বন্যা|সতর্ক")
NEAR_RADIUS_KM = 50


def _receipts(conn: sqlite3.Connection, entity_id: str, limit: int,
              district: str | None = None, division: str | None = None) -> list[dict]:
    """The most recent mentions of an entity, as checkable spans."""
    where, params = ["m.entity_id = ?"], [entity_id]
    if district:
        where.append("LOWER(p.district) = LOWER(?)")
        params.append(district)
    elif division:
        where.append("LOWER(p.division) = LOWER(?)")
        params.append(division)
    return db.rows(
        conn,
        "SELECT m.review_id, m.entity_id, m.surface, m.start_offset AS start, m.end_offset AS end, "
        "       m.sentence, m.language, p.place_name AS place, r.review_date AS date "
        "FROM mentions m JOIN reviews r ON r.review_id = m.review_id "
        "LEFT JOIN places p ON p.place_id = r.place_id "
        f"WHERE {' AND '.join(where)} ORDER BY r.review_date DESC, m.mention_id LIMIT ?",
        [*params, limit],
    )


def _match_region(conn: sqlite3.Connection, message_lower: str) -> dict | None:
    """A district or division named in the message, longest name first."""
    names = []
    for row in db.rows(conn, "SELECT DISTINCT district, division FROM district_coverage"):
        names.append((row["district"], "district"))
        names.append((row["division"], "division"))
    for name, level in sorted(set(names), key=lambda n: -len(n[0])):
        if name and re.search(rf"(?<![a-z]){re.escape(name.lower())}(?![a-z])", message_lower):
            return {"name": name, "level": level}
    return None


def _match_entity(conn: sqlite3.Connection, message: str) -> dict | None:
    """A place, food or activity the engine found, named in the message.

    Matched on any recorded spelling (Bangla included), longest first, whole
    words only, and only for entities at least two independent reviews back.
    """
    lower = message.lower()
    rows = db.rows(
        conn,
        "SELECT v.surface, e.entity_id, e.canonical_name, e.entity_type FROM entity_variants v "
        "JOIN entities e ON e.entity_id = v.entity_id JOIN v_entity_evidence x ON x.entity_id = e.entity_id "
        "WHERE e.entity_type IN ('PLACE', 'FOOD', 'ACTIVITY') AND x.n_reviews >= 2 AND LENGTH(v.surface) >= 4",
    )
    for row in sorted(rows, key=lambda r: -len(r["surface"])):
        surface = row["surface"].lower()
        if re.search(rf"(?<![\w]){re.escape(surface)}(?![\w])", lower):
            return row
    return None


def _tier_phrase(item: dict) -> str:
    return {"gem": "a hidden gem", "lesser_known": "a lesser-known place", "popular": "a popular place"}[item["tier"]]


def _anchor(conn: sqlite3.Connection, message: str, lower: str, tokens: set[str]) -> dict | None:
    """Where the question is about: a place (any tier, any spelling we know) or a district/division."""
    strong = [p for p in _match_places(conn, lower, tokens) if p["_match_score"] >= STRONG_MATCH_SCORE]
    if strong:
        return {"kind": "place", "name": strong[0]["place_name"]}
    index = tier_index(conn)
    names = sorted(((n, i) for n, i in index["by_name"].items() if len(n) >= 5), key=lambda x: -len(x[0]))
    for n, item in names:
        if re.search(rf"(?<![\w]){re.escape(n)}(?![\w])", lower):
            return {"kind": "place", "name": item["name"]}
    # "Sajek" for "Sajek Valley": a name's distinctive first word, the best-known place having it.
    words = set(re.findall(r"[a-z']+", lower))
    by_first: dict[str, dict] = {}
    for item in index["items"]:
        first = re.sub(r"[^a-z]", "", item["name"].casefold().split()[0]) if item["name"].split() else ""
        if len(first) >= 5 and first not in {"saint", "mini", "museum", "hotel", "naval", "adventure"} and (
                first not in by_first or item["traveller_reviews"] > by_first[first]["traveller_reviews"]):
            by_first[first] = item
    for w in words:
        if w in by_first:
            return {"kind": "place", "name": by_first[w]["name"]}
    for english, bangla in BANGLA_NAMES.items():
        if bangla in message:
            hit = index["by_name"].get(english.casefold())
            if hit:
                return {"kind": "place", "name": hit["name"]}
            return {"kind": "region", "name": english, "level": "district"}
    region = _match_region(conn, lower)
    if region:
        return {"kind": "region", **region}
    entity = _match_entity(conn, message)
    if entity and index["by_entity"].get(entity["entity_id"]):
        return {"kind": "place", "name": index["by_entity"][entity["entity_id"]]["name"]}
    return None


def _spot_phrase(s: dict) -> str:
    where = (f"near {s['near']}, exact spot not mapped" if s.get("location_approximate")
             else f"{s['distance_km']:.0f} km away" if s.get("distance_km") is not None else "")
    return f"{s['name']} ({where})" if where else s["name"]


def _hidden_answer(conn: sqlite3.Connection, anchor: dict | None, limit: int) -> ChatResponse:
    index = tier_index(conn)
    receipts: list[dict] = []
    if anchor is None:
        gems = [i for i in index["items"] if i["tier"] == "gem"]
        reply = ("The hidden gems found in travellers' reviews so far: "
                 + "; ".join(f"{g['name']} ({g.get('district') or 'district unknown'})" for g in gems)
                 + ". Name a place or district to see what is near it.")
        for g in gems[:limit]:
            if g.get("entity_id"):
                receipts += _receipts(conn, g["entity_id"], RECEIPTS_PER_ITEM)
        return ChatResponse(intent="hidden_gems", reply=reply, results=[dict(g) for g in gems], receipts=receipts)

    if anchor["kind"] == "place":
        try:
            body = _near_impl(conn=conn, lat=None, lng=None, place=anchor["name"], radius_km=NEAR_RADIUS_KM,
                              month=None, news=False)
        except HTTPException:
            item = index["by_name"].get(anchor["name"].casefold()) or {}
            anchor = {"kind": "region", "name": item.get("district"), "level": "district"} if item.get("district") else None
            return _hidden_answer(conn, anchor, limit)
        spots = body["hidden_spots"]
        gems = [s for s in spots if s.get("tier") == "gem"]
        lesser = [s for s in spots if s.get("tier") == "lesser_known"]
        parts = []
        if gems:
            parts.append("Hidden gems: " + "; ".join(_spot_phrase(s) for s in gems[:limit]))
        if lesser:
            parts.append("Lesser-known: " + "; ".join(_spot_phrase(s) for s in lesser[:limit]))
        popular = [p["name"] for p in body.get("popular_nearby", [])][:limit]
        reply = (f"Within {NEAR_RADIUS_KM} km of {anchor['name']}: " + ". ".join(parts) + "."
                 if parts else f"No hidden gem or lesser-known place within {NEAR_RADIUS_KM} km of "
                               f"{anchor['name']} is backed by travellers' reviews yet.")
        if popular:
            reply += f" Popular places nearby: {', '.join(popular)}."
        for s in gems[:limit]:
            if s.get("entity_id"):
                receipts += _receipts(conn, s["entity_id"], RECEIPTS_PER_ITEM)
        return ChatResponse(intent="hidden_near", reply=reply, entities={"place": anchor["name"]},
                            results=spots[:limit * 2], receipts=receipts)

    data = _browse_impl(conn=conn, division=anchor["name"] if anchor["level"] == "division" else None,
                        district=anchor["name"] if anchor["level"] == "district" else None, min_reviews=1)
    items = data["sections"]["lesser_known"]["items"]
    gems = [i["canonical_name"] for i in items if i.get("tier") == "gem"]
    lesser = [i["canonical_name"] for i in items if i.get("tier") == "lesser_known"]
    popular = [p["place_name"] for p in data["sections"]["go"]["items"] if p.get("tier") == "popular"]
    where = f"{anchor['name']} {anchor['level']}"
    parts = ([f"Hidden gems: {', '.join(gems[:limit])}"] if gems else []) + \
            ([f"Lesser-known: {', '.join(lesser[:limit])}"] if lesser else [])
    reply = (f"In {where}: " + ". ".join(parts) + "." if parts
             else f"No hidden gem or lesser-known place in {where} is backed by travellers' reviews yet.")
    if popular:
        reply += f" Popular: {', '.join(popular[:limit])}."
    for i in items[:limit]:
        if i.get("tier") == "gem" and i.get("entity_id"):
            receipts += _receipts(conn, i["entity_id"], RECEIPTS_PER_ITEM)
    return ChatResponse(intent="hidden_region", reply=reply, entities={"region": anchor}, results=items[:limit * 2],
                        receipts=receipts)


def _alert_answer(conn: sqlite3.Connection, anchor: dict) -> ChatResponse:
    days = 7
    if anchor["kind"] == "place":
        try:
            p = find_place(conn, anchor["name"])
        except HTTPException:
            p = {"name": anchor["name"], "district": None}
        name, district = p["name"], p.get("district")
    else:
        name, district = anchor["name"], anchor["name"]
    news = news_for(name, district, days)
    area = news_for(district, district, days) if district and district != name else None
    warnings = [i for i in news["items"] if i["warning"]]
    seen = {w["title"] for w in warnings}
    warnings += [i for i in (area or {}).get("items", []) if i["warning"] and i["title"] not in seen]
    reports = _problem_reports(name, days)
    errors = news["errors"] + ((area or {}).get("errors") or [])
    if warnings:
        reply = (f"In the news in the last {days} days about {name}"
                 + (f" and {district}" if area else "") + ": "
                 + "; ".join(f"“{w['title']}” ({w['published'][:10]})" for w in warnings[:4])
                 + ". These are headlines with warning words, not confirmed road reports: check before you go.")
    elif errors and not news["items"]:
        reply = f"I couldn't check the news for {name} right now (no connection to the news feed). Try again later."
    else:
        reply = f"No warnings in the news about {name}" + (f" or {district}" if area else "") + f" in the last {days} days."
        if news.get("latest_older"):
            o = news["latest_older"]
            reply += f" The latest older item: “{o['title']}” ({o['published'][:10]})."
    if reports:
        reply += f" Travellers reported {len(reports)} problem(s): " + "; ".join(
            f"{r['kind'].replace('_', ' ')}: {r['text'][:100]} ({r['reported_at'][:10]})" for r in reports[:3]) + "."
    return ChatResponse(intent="alerts", reply=reply, entities={"place": name, "district": district},
                        results=warnings[:8] + reports[:5])


def _tokenize(text: str) -> set[str]:
    return {w for w in WORD_RE.findall(text.lower()) if len(w) > 2 and w not in STOPWORDS}


def _singular(word: str) -> str:
    """Crude plural stripper so "hotels" matches a preference about "hotel"."""
    if len(word) > 5 and word.endswith(("ches", "shes", "sses")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _name_tokens(*names: str | None) -> set[str]:
    """The words that make up an entity's name."""
    words: set[str] = set()
    for name in names:
        if name:
            words |= {w for w in WORD_RE.findall(name.lower()) if len(w) > 2}
    return words


STRONG_MATCH_SCORE = 100


def _match_places(conn: sqlite3.Connection, message_lower: str, tokens: set[str]) -> list[dict]:
    """Places mentioned in the message, ranked, each tagged with a match score.

    A score of `STRONG_MATCH_SCORE` means the full name (or its part before
    any parenthetical qualifier, e.g. "Sundarbans" out of "Sundarbans
    (Karamjal Wildlife Centre)") appears verbatim in the message — a
    confident match. Anything lower is a fuzzy single-word overlap (e.g.
    "lake" matching both "Kaptai Lake" and "Foy's Lake Resort") and should
    not by itself override a stronger signal elsewhere in the message.
    """
    ranked: list[tuple[int, dict]] = []
    for p in db.rows(conn, "SELECT place_id, place_name, city, review_count FROM v_place_stats"):
        name_lower = p["place_name"].lower()
        primary = name_lower.split(" (")[0].strip()
        if name_lower in message_lower or (primary and primary in message_lower):
            p["_match_score"] = STRONG_MATCH_SCORE
            ranked.append((STRONG_MATCH_SCORE, p))
            continue
        name_tokens = {w for w in WORD_RE.findall(name_lower) if len(w) > 3}
        overlap = name_tokens & tokens
        if overlap:
            p["_match_score"] = len(overlap)
            ranked.append((len(overlap), p))
    ranked.sort(key=lambda x: (x[0], x[1]["review_count"] or 0), reverse=True)
    return [p for _, p in ranked]


def _match_cities(conn: sqlite3.Connection, message_lower: str) -> list[dict]:
    return [
        c
        for c in db.rows(conn, "SELECT city, district, division FROM v_city_stats")
        if c["city"] and c["city"].lower() in message_lower
    ]


def _match_preferences(conn: sqlite3.Connection, tokens: set[str]) -> list[dict]:
    """Preferences whose wording overlaps the *interest* words in the message.

    Matching is on singular forms so "hotels" reaches a preference about
    "hotel". The caller is expected to have removed words that merely name an
    entity already matched — preference descriptions cite example places
    ("...destinations like Cox's Bazar"), so without that a bare place name
    would match a preference and turn a lookup into a recommendation.
    """
    wanted = {_singular(t) for t in tokens}
    ranked: list[tuple[int, dict]] = []
    for p in db.rows(
        conn,
        "SELECT preference_id, preference_label, category, subcategory, "
        "preference_description FROM preferences",
    ):
        text = " ".join(
            filter(None, [p["preference_label"], p["category"], p["subcategory"], p["preference_description"]])
        )
        pref_tokens = {
            _singular(w)
            for w in WORD_RE.findall(text.lower())
            if len(w) > 3 and w not in STOPWORDS
        }
        overlap = pref_tokens & wanted
        if overlap:
            ranked.append((len(overlap), p))
    ranked.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in ranked]


SUGGESTIONS = [
    "what to eat in Bogura",
    "tell me about Gangamati",
    "best beaches in Cox's Bazar",
    "plan a 4 day trip in Sylhet",
    "tell me about Sundarbans",
    "compare Kaptai Lake and Ratargul Swamp Forest",
    "hotels in Sylhet",
]


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, conn: sqlite3.Connection = Depends(db.get_conn)) -> ChatResponse:
    """A single retrieval turn: classify intent, fetch evidence, reply."""
    message = payload.message.strip()
    lower = message.lower()
    tokens = _tokenize(lower)

    if GREETING_RE.search(lower) and len(tokens) <= 3:
        return ChatResponse(
            intent="greeting",
            reply="Hi! Ask me about places, cities, or interests in Bangladesh — "
            "for example: \"" + SUGGESTIONS[0] + "\".",
            suggestions=SUGGESTIONS,
        )
    if THANKS_RE.search(lower) and len(tokens) <= 4:
        return ChatResponse(intent="thanks", reply="You're welcome! Anything else you'd like to explore?")

    # "Is the Sajek road blocked?", "বান্দরবানের পরিস্থিতি কেমন": the last 7 days of news and
    # traveller reports. "Hidden gems near Kuakata", "কুয়াকাটার কাছে অজানা জায়গা": the tiers.
    wants_alert, wants_hidden = bool(ALERT_RE.search(lower)), bool(HIDDEN_RE.search(lower))
    if wants_alert or wants_hidden:
        anchor = _anchor(conn, message, lower, tokens)
        if anchor and wants_alert and not (wants_hidden and not re.search(r"\b(safe|blocked|news)\b", lower)):
            return _alert_answer(conn, anchor)
        if anchor and wants_hidden:
            return _hidden_answer(conn, anchor, payload.limit)
        if wants_hidden and not anchor:
            return _hidden_answer(conn, None, payload.limit)

    # "What to eat in Bogura", "things to do in Sylhet": the region browser's
    # answer, each item with the review span that names it there.
    wants = "eat" if EAT_RE.search(lower) else "do" if DO_RE.search(lower) else None
    region = _match_region(conn, lower) if wants else None
    if wants and region:
        data = _browse_impl(conn=conn, division=region["name"] if region["level"] == "division" else None,
                            district=region["name"] if region["level"] == "district" else None, min_reviews=2)
        items = data["sections"][wants]["items"][: payload.limit]
        where = f"{region['name']} {region['level']}"
        if items:
            noun = "eat" if wants == "eat" else "do"
            reply = (f"What reviewers of places in {where} say they {'ate' if noun == 'eat' else 'did'}: "
                     + "; ".join(f"{i['name']} ({i['n_reviews']} reviews)" for i in items) + ".")
            special = [s["name"] for s in data["local_specialities"]]
            if wants == "eat" and special:
                reply += f" Local speciality: {', '.join(special)}."
        else:
            reply = f"No {'food' if wants == 'eat' else 'activity'} is mentioned in two or more reviews from {where} yet."
        receipts = [r for i in items for r in _receipts(
            conn, i["entity_id"], RECEIPTS_PER_ITEM,
            district=region["name"] if region["level"] == "district" else None,
            division=region["name"] if region["level"] == "division" else None)]
        return ChatResponse(intent=f"region_{wants}", reply=reply, entities={"region": region},
                            results=items, receipts=receipts)

    matched_places = _match_places(conn, lower, tokens)
    matched_cities = _match_cities(conn, lower)
    # Words that spell out a place or city the message already names identify
    # *which* entity is being asked about; they are not statements of interest.
    # Without this, "Cox's Bazar" matches the coastal preference through its
    # description ("...destinations like Cox's Bazar") and a plain lookup turns
    # into a recommendation — and the routing would shift again the next time
    # the taxonomy is regenerated with different example places in its wording.
    identifier_tokens: set[str] = set()
    for city in matched_cities:
        identifier_tokens |= _name_tokens(city["city"], city["district"])
    for place in matched_places:
        if place["_match_score"] >= STRONG_MATCH_SCORE:
            identifier_tokens |= _name_tokens(place["place_name"])
    matched_prefs = _match_preferences(conn, tokens - identifier_tokens)
    # A full place name found verbatim in the message is a confident match;
    # a match from a single overlapping word (e.g. "lake") is not — it should
    # not be enough to drag an unrelated place into a comparison, or to
    # override a place lookup with an unrelated preference recommendation.
    strong_places = [p for p in matched_places if p["_match_score"] >= STRONG_MATCH_SCORE]

    place_kind = None
    if ACCOMMODATION_RE.search(lower):
        place_kind = "accommodation"
    elif ATTRACTION_RE.search(lower):
        place_kind = "attraction"

    # An explicit "compare A and B" still wins even if it mentions a duration.
    explicit_compare = COMPARE_RE.search(lower) and len(strong_places) >= 2
    if ITINERARY_RE.search(lower) and not explicit_compare:
        match = DAYS_RE.search(lower)
        if match:
            days = max(1, min(int(match.group(1)), MAX_TRIP_DAYS))
        elif WEEKEND_RE.search(lower):
            days = 2
        elif WEEK_RE.search(lower):
            days = 7
        else:
            days = 3
        pace = "relaxed" if RELAXED_RE.search(lower) else (
            "packed" if PACKED_RE.search(lower) else "standard"
        )
        pref_ids = [p["preference_id"] for p in matched_prefs[:3]]
        city = matched_cities[0]["city"] if matched_cities else None
        plan = _build_itinerary_impl(
            conn,
            ItineraryRequest(
                days=days,
                preferences=",".join(pref_ids) or None,
                city=city,
                pace=pace,
            ),
        )
        if plan.summary.total_activities:
            outline = "; ".join(
                f"Day {d.day}: " + ", ".join(a.place_name for a in d.activities)
                for d in plan.days
                if d.activities
            )
            where = f" around {city}" if city else ""
            reply = (
                f"Here's a {days}-day plan{where} built from "
                f"{plan.summary.evidence_reviews} matching review(s) — {outline}."
            )
        else:
            reply = (
                "I couldn't build a plan from the reviews for that combination — "
                "try a different city or fewer interests."
            )
        return ChatResponse(
            intent="itinerary",
            reply=reply,
            entities={"days": days, "city": city, "preferences": pref_ids, "pace": pace},
            results=[plan.model_dump()],
        )

    if explicit_compare:
        ids = [str(p["place_id"]) for p in strong_places[:4]]
        result = _compare_impl(conn, ",".join(ids))
        names = [p["place_name"] for p in result["places"]]
        shared = result["shared_preferences"]
        reply = f"Comparing {', '.join(names)}: " + (
            f"they share {len(shared)} preference(s) — {', '.join(shared)}."
            if shared
            else "no shared preference evidence between them yet."
        )
        return ChatResponse(
            intent="compare", reply=reply, entities={"places": names}, results=[result]
        )

    if REVIEW_RE.search(lower) and matched_places:
        top = matched_places[0]
        detail = _get_place_impl(conn, str(top["place_id"]), sample_reviews=payload.limit)
        texts = [r.review_text_clean for r in detail.sample_reviews if r.review_text_clean]
        rating = detail.place.avg_review_rating
        reply = (
            f"{detail.place.place_name} has {detail.place.review_count} review(s), "
            f"averaging {rating if rating is not None else 'n/a'}/5."
        )
        if texts:
            reply += " Sample: " + " | ".join(t[:160] for t in texts[:3])
        return ChatResponse(
            intent="reviews",
            reply=reply,
            entities={"place": detail.place.place_name},
            results=[r.model_dump() for r in detail.sample_reviews],
        )

    if matched_prefs and not (strong_places and not RECOMMEND_RE.search(lower)):
        pref_ids = [p["preference_id"] for p in matched_prefs[:3]]
        city_filter = matched_cities[0]["city"] if matched_cities else None
        recs = _recommend_impl(
            conn,
            preferences=",".join(pref_ids),
            city=city_filter,
            place_kind=place_kind,
            limit=payload.limit,
        )
        if recs:
            listing = ", ".join(f"{r.place_name} ({r.avg_rating}★)" for r in recs)
            basis = ", ".join(p["preference_label"] for p in matched_prefs[:3] if p["preference_label"])
            where = f" in {city_filter}" if city_filter else ""
            reply = f"For {basis}{where}, top matches: {listing}."
        else:
            reply = "I couldn't find review evidence for that combination yet — try a different city."
        return ChatResponse(
            intent="recommend",
            reply=reply,
            entities={"preferences": pref_ids, "city": city_filter, "place_kind": place_kind},
            results=[r.model_dump() for r in recs],
        )

    # A place, food or activity the engine found but that is not itself a
    # reviewed place ("tell me about Gangamati", "কটকটি"): answered from its
    # grounded mentions only.
    # A reviewed place or a city named outright keeps its own, richer answer.
    strong_place = matched_places and matched_places[0]["_match_score"] >= STRONG_MATCH_SCORE
    entity = None if strong_place or matched_cities else _match_entity(conn, message)
    if entity:
        evidence = db.one(conn, "SELECT n_reviews, n_found_in_places FROM v_entity_evidence WHERE entity_id = ?",
                          [entity["entity_id"]])
        places_found = [r["found_in_place"] for r in db.rows(
            conn, "SELECT found_in_place, COUNT(DISTINCT review_id) AS n FROM v_mention_evidence "
                  "WHERE entity_id = ? AND found_in_place IS NOT NULL GROUP BY found_in_place "
                  "ORDER BY n DESC LIMIT 3", [entity["entity_id"]])]
        gem = db.one(conn, "SELECT visibility, state, already_official FROM gems WHERE entity_id = ?",
                     [entity["entity_id"]])
        kind = {"PLACE": "place", "FOOD": "food", "ACTIVITY": "activity"}[entity["entity_type"]]
        reply = (f"{entity['canonical_name']} ({kind}) is named in {evidence['n_reviews']} review(s), "
                 f"found in reviews of {', '.join(places_found)}.")
        tier = tier_index(conn)["by_entity"].get(entity["entity_id"]) if gem else None
        if tier:
            reply += f" It is {_tier_phrase(tier)}: {tier['why']}."
        reply += " Here is what reviewers wrote:"
        return ChatResponse(intent="entity_info", reply=reply,
                            entities={"entity_id": entity["entity_id"], "name": entity["canonical_name"]},
                            receipts=_receipts(conn, entity["entity_id"], RECEIPTS_PER_ENTITY))

    if matched_places:
        top = matched_places[0]
        detail = _get_place_impl(conn, str(top["place_id"]), sample_reviews=3)
        pref_labels = [p.preference_label for p in detail.preferences[:3] if p.preference_label]
        rating = detail.place.avg_review_rating
        reply = (
            f"{detail.place.place_name} in {detail.place.city or 'an unspecified city'} has "
            f"{detail.place.review_count} review(s) averaging {rating if rating is not None else 'n/a'}/5."
        )
        if pref_labels:
            reply += f" Known for: {', '.join(pref_labels)}."
        tier = tier_index(conn)["by_name"].get(detail.place.place_name.casefold())
        if tier:
            reply += f" It is {_tier_phrase(tier)} ({tier['why']})."
        return ChatResponse(
            intent="place_info",
            reply=reply,
            entities={"place": detail.place.place_name},
            results=[detail.model_dump()],
        )

    if matched_cities:
        city = matched_cities[0]["city"]
        page = _list_places_impl(conn, city=city, sort="review_count", order="desc", limit=payload.limit)
        if page.items:
            names = ", ".join(p.place_name for p in page.items)
            reply = f"{city} has {page.total} reviewed place(s), including: {names}."
        else:
            reply = f"I don't have any reviewed places for {city} yet."
        return ChatResponse(
            intent="city_info",
            reply=reply,
            entities={"city": city},
            results=[p.model_dump() for p in page.items],
        )

    if RECOMMEND_RE.search(lower):
        recs = _recommend_impl(conn, place_kind=place_kind, limit=payload.limit)
        listing = ", ".join(f"{r.place_name} ({r.avg_rating}★)" for r in recs)
        reply = f"Overall top-rated picks: {listing}." if recs else "No places in the dataset yet."
        return ChatResponse(
            intent="recommend_general",
            reply=reply,
            entities={"place_kind": place_kind},
            results=[r.model_dump() for r in recs],
        )

    if len(message) >= 2:
        hits = _search_impl(conn, message, kinds="place,city,preference,topic,review", limit_per_kind=3)
        if hits:
            top = hits[: payload.limit]
            reply = "Here's what I found: " + "; ".join(f"{h.label} ({h.kind})" for h in top)
            return ChatResponse(intent="search_fallback", reply=reply, results=[h.model_dump() for h in top])

    return ChatResponse(
        intent="unknown",
        reply="I couldn't match that to anything in the dataset yet. Try asking about a place, "
        "a city, or an interest — for example: \"" + SUGGESTIONS[0] + "\".",
        suggestions=SUGGESTIONS,
    )


@router.get("/receipts/{review_id}")
def receipt(review_id: str, start: int = Query(..., ge=0), end: int = Query(..., ge=1),
            conn: sqlite3.Connection = Depends(db.get_conn)) -> dict:
    """A review split around a cited span, in the reviewer's own words.

    Split here rather than in the browser: the offsets are code points, which a
    JavaScript string (UTF-16) would miscount past an emoji.
    """
    row = db.one(conn, "SELECT r.review_id, COALESCE(r.review_text_original, r.review_text_clean) AS text, "
                       "r.review_text_original IS NOT NULL AS has_translation, r.review_text_clean AS translation, "
                       "r.review_date, r.review_rating, p.place_name FROM reviews r "
                       "LEFT JOIN places p ON p.place_id = r.place_id WHERE r.review_id = ?", [review_id])
    if row is None:
        raise HTTPException(status_code=404, detail=f"no review {review_id!r}")
    text = row.pop("text") or ""
    if end > len(text) or start >= end:
        raise HTTPException(status_code=400, detail="that span is not inside the review")
    if not row["has_translation"]:
        row["translation"] = None
    return {**row, "before": text[:start], "span": text[start:end], "after": text[end:]}
