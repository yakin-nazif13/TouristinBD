"""Phase 11 — tests that the frontend and the API cannot drift apart.

The interface is plain HTML/CSS/JS with no build step, so nothing would
otherwise catch a renamed endpoint or a mistyped element id until the page is
opened. These tests read `frontend/index.html`, pull out every API path and DOM
id it depends on, and check each one against the running app and the document
itself.

Run:
    .venv/bin/python scripts/test_phase11_frontend.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402

client = TestClient(app)
INDEX = REPO_ROOT / "frontend" / "index.html"
HTML = INDEX.read_text(encoding="utf-8")

PASSED: list[str] = []
FAILED: list[str] = []

# Sample query strings so every referenced endpoint is actually exercised, not
# just matched against the schema.
SAMPLE_PARAMS = {
    "/api/places": "?limit=5&sort=name&order=asc",
    "/api/search": "?q=beach&limit_per_kind=3",
    "/api/compare": "?places=Lalbagh Fort,Ahsan Manzil Museum&sample_reviews=2",
    "/api/itinerary": "?days=3&pace=standard&include_stays=true&preferences=P02",
    "/api/place-attributes": "?place=Kuakata Sea Beach",
    "/api/pressure-valve": "?place=Sajek Valley",
    "/api/near": "?place=Sajek Valley",
    "/api/profile": "?name=Gangamati",
    "/api/alerts": "?place=Sajek Valley",
    "/api/changes": "?name=Ratargul",
    "/api/news/latest": "?max_places=2&days=3",
}


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSED.append(name)
        print(f"  PASS  {name}")
    else:
        FAILED.append(f"{name}: {detail}")
        print(f"  FAIL  {name} — {detail}")


def api_paths() -> tuple[set[str], set[str]]:
    """Literal and templated paths the page passes to its `api()` helper."""
    literal = set(re.findall(r"api\(\s*'(/[^']+)'", HTML))
    templated = set()
    for raw in re.findall(r"api\(\s*`(/[^`]+)`", HTML):
        templated.add(raw.split("${")[0].rstrip("/"))
    return literal, templated


def test_served() -> None:
    print("\nfrontend — served by the API")
    r = client.get("/app/")
    check("GET /app/ serves the page", r.status_code == 200, str(r.status_code))
    # Newlines are normalised on both sides: git checks the page out with CRLF
    # on Windows (core.autocrlf), StaticFiles serves those bytes untouched, and
    # read_text() has already collapsed them to LF. The check is that the served
    # page is the same document, not that it has the same line endings.
    served = r.text.replace("\r\n", "\n").strip()
    check("served page is the file on disk", served == HTML.replace("\r\n", "\n").strip(),
          "content differs")
    r = client.get("/", follow_redirects=False)
    check(
        "/ redirects to the interface",
        r.status_code in (302, 307) and r.headers.get("location") == "/app/",
        f"{r.status_code} {r.headers.get('location')}",
    )
    r = client.get("/docs")
    check("API docs still reachable", r.status_code == 200, str(r.status_code))


def test_endpoints_exist() -> None:
    print("\nfrontend — every endpoint it calls exists and answers")
    schema = client.get("/openapi.json").json()["paths"]
    literal, templated = api_paths()
    check("found the API calls in the page", len(literal) >= 8, str(sorted(literal)))

    for path in sorted(literal):
        base = path.split("?")[0]
        check(f"{base} is a documented route", base in schema, "not in the OpenAPI schema")
        if base == "/api/submissions":
            # A POST that would save a file; checking the route is documented is enough
            # here (test_submissions.py exercises it for real on a throwaway folder).
            check("/api/submissions is documented as a POST", "post" in schema[base], str(list(schema[base])))
            continue
        if base == "/api/chat":
            r = client.post(base, json={"message": "hello"})
        else:
            r = client.get(base + SAMPLE_PARAMS.get(base, ""))
        check(f"{base} answers 200", r.status_code == 200, str(r.status_code))

    for prefix in sorted(templated):
        matches = [p for p in schema if p.startswith(prefix + "/")]
        check(f"{prefix}/<id> is a documented route", bool(matches), "no matching path template")

    # The chatbot drives two tabs, so its response contract matters here too.
    body = client.post("/api/chat", json={"message": "plan a 3 day trip in Dhaka"}).json()
    check(
        "chat replies carry the fields the page renders",
        {"intent", "reply", "results", "suggestions"} <= set(body),
        str(sorted(body)),
    )
    check(
        "itinerary replies embed a plan the page can outline",
        body["intent"] == "itinerary" and "days" in body["results"][0],
        body["intent"],
    )


def test_dom_ids() -> None:
    print("\nfrontend — every element the script touches exists")
    ids = set(re.findall(r"getElementById\(\s*'([^']+)'\s*\)", HTML))
    ids |= set(re.findall(r"querySelector(?:All)?\(\s*['\"]#([A-Za-z0-9_-]+)", HTML))
    check("found the element references", len(ids) >= 15, str(len(ids)))
    declared = set(re.findall(r'\bid="([^"]+)"', HTML))
    missing = sorted(ids - declared)
    check("no script reference points at a missing element", not missing, str(missing))

    for required in ("chatWindow", "itineraryOutput", "compareOutput", "exploreOutput", "statGrid"):
        check(f"#{required} is present", required in declared, "missing")

    # Skip the one in a template literal (`[data-tab="${name}"]`), which is a
    # selector built at runtime rather than a button in the markup.
    tabs = {t for t in re.findall(r'data-tab="([^"]+)"', HTML) if "${" not in t}
    panels = {i[4:] for i in declared if i.startswith("tab-")}
    check("every tab button has a panel", tabs == panels, f"{tabs} vs {panels}")
    listed = re.search(r"const TABS = \[([^\]]+)\]", HTML)
    check(
        "the TABS list matches the buttons",
        listed is not None and {t.strip().strip("'\"") for t in listed.group(1).split(",")} == tabs,
        listed.group(1) if listed else "TABS not found",
    )


def test_no_mock_data() -> None:
    print("\nfrontend — no mock data left behind")
    for marker in ("avgCostPerDay", "MOCK", "made up", "mock-data", "reviewSnippet:"):
        check(f"'{marker}' is gone from the page", marker not in HTML, "still present")
    check(
        "the demo banner is replaced by a live-data flag",
        'id="statusFlag"' in HTML and "DEMO MODE" not in HTML,
        "banner not updated",
    )
    check(
        "the page falls back to the local API when opened from disk",
        "http://127.0.0.1:8000" in HTML and "resolveApiBase" in HTML,
        "no fallback logic",
    )
    check(
        "an offline API is reported instead of being papered over",
        "apiBanner" in HTML and "API OFFLINE" in HTML,
        "no offline handling",
    )
    check(
        "user-visible values are HTML-escaped",
        HTML.count("escapeHtml(") > 30,
        f"only {HTML.count('escapeHtml(')} escape calls",
    )


def test_render_contracts() -> None:
    print("\nfrontend — payload fields the renderers read are really returned")
    plan = client.get("/api/itinerary?days=3&preferences=P02").json()
    for field in ("planned_days", "total_activities", "transfers", "avg_activity_rating",
                  "evidence_reviews", "preference_coverage", "cities", "divisions"):
        check(f"plan summary has {field}", field in plan["summary"], str(sorted(plan["summary"])))
    day = next(d for d in plan["days"] if d["activities"])
    for field in ("day", "base_city", "travel_note", "activities", "stay", "notes"):
        check(f"plan day has {field}", field in day, str(sorted(day)))
    activity = day["activities"][0]
    for field in ("place_name", "city", "district", "category", "avg_rating", "review_count",
                  "why", "matched_preferences", "review_snippet"):
        check(f"plan activity has {field}", field in activity, str(sorted(activity)))

    cmp_body = client.get(
        "/api/compare?places=Lalbagh Fort,Ahsan Manzil Museum&sample_reviews=2"
    ).json()
    for field in ("places", "comparison", "shared_preference_labels", "distinct_preferences"):
        check(f"comparison has {field}", field in cmp_body, str(sorted(cmp_body)))
    for field in ("metrics", "summary", "top_preference"):
        check(f"comparison block has {field}", field in cmp_body["comparison"], "missing")
    metric = cmp_body["comparison"]["metrics"][0]
    for field in ("label", "values", "leader", "unit", "higher_is_better"):
        check(f"metric row has {field}", field in metric, str(sorted(metric)))

    options = client.get("/api/itinerary/options").json()
    for field in ("preferences", "cities", "divisions", "max_days"):
        check(f"itinerary options have {field}", field in options, str(sorted(options)))

    overview = client.get("/api/overview").json()
    for field in ("total_reviews", "total_places", "total_cities", "total_topics",
                  "total_preferences", "avg_rating", "reviews_by_source", "reviews_by_language"):
        check(f"overview has {field}", field in overview, str(sorted(overview)))

    long_tail = client.get("/api/analytics/long-tail").json()
    check(
        "long-tail payload carries thresholds and a split",
        "thresholds" in long_tail and "split" in long_tail and "topics" in long_tail,
        str(sorted(long_tail)),
    )


def test_gem_map() -> None:
    print("\nfrontend — the gem map")
    check("there is a map tab", 'data-tab="map"' in HTML and 'id="gemMap"' in HTML)
    for asset in ("leaflet.css", "leaflet.js"):
        tag = re.search(rf'<[^>]+leaflet@([\d.]+)/dist/{asset}"[^>]*>', HTML, re.S)
        check(f"{asset} is pinned to an exact version", tag is not None, "not found")
        check(f"{asset} carries an integrity hash", tag is not None and 'integrity="sha256-' in tag.group(0))
    check("the map works without Leaflet by saying so",
          "typeof L === 'undefined'" in HTML, "no fallback when the library fails to load")
    check("the map draws OpenStreetMap tiles with attribution",
          "tile.openstreetmap.org" in HTML and "openstreetmap.org/copyright" in HTML)
    check("a tab can be opened from the address (#map, #map/<id>)", "showTabFromHash" in HTML)

    body = client.get("/api/gems/map").json()
    gem = next(f["properties"] for f in body["features"] if f["properties"]["layer"] == "gem")
    for field in ("entity_id", "canonical_name", "gem_rank", "gem_score", "visibility", "freshness",
                  "coord_source", "near_place", "n_reviews", "n_recent_reviews", "recent_since",
                  "last_evidence_year"):
        check(f"map gem has {field}", field in gem, str(sorted(gem)))
    place = next(f["properties"] for f in body["features"] if f["properties"]["layer"] == "place")
    for field in ("place_name", "district", "division", "review_count", "avg_review_rating"):
        check(f"map place has {field}", field in place, str(sorted(place)))
    check("map payload lists the gems it cannot place", "unmapped_gems" in body)

    detail = client.get(f"/api/gems/{gem['entity_id']}?evidence_limit=8").json()
    for field in ("gem", "variants", "found_in_places", "evidence"):
        check(f"gem detail has {field}", field in detail, str(sorted(detail)))
    for field in ("term_mentions", "term_hidden", "term_distinct", "term_sentiment", "term_recency",
                  "visibility_reason"):
        check(f"gem detail's gem has {field}", field in detail["gem"], "missing")
    if detail["evidence"]:
        for field in ("sentence", "review_date", "found_in_place", "review_rating", "language"):
            check(f"gem evidence has {field}", field in detail["evidence"][0], "missing")


def test_place_cards() -> None:
    print("\nfrontend — place cards")
    check("Explore has the local specialities strip", 'id="specialityStrip"' in HTML)
    check("the map's place popups open a place card", "openPlace(this.dataset.place, 'mapDetail')" in HTML)
    # A name with an apostrophe ("Cox's Bazar Beach") must not be pasted into
    # an inline onclick string, where the browser decodes &#39; back to a quote.
    check("place names reach onclick through data attributes, never inline strings",
          not re.search(r"openPlace\('\$\{escapeHtml\(", HTML))

    card = client.get("/api/place-attributes?place=Kuakata Sea Beach").json()
    for field in ("attributes", "local_specialities", "recency"):
        check(f"place card has {field}", field in card, str(sorted(card)))
    groups = re.findall(r"\['(FOOD|ACTIVITY|ACCESS|TIP)', '", HTML)
    check("the card shows all four kinds of attribute", set(groups) == {"FOOD", "ACTIVITY", "ACCESS", "TIP"},
          str(groups))
    item = next(iter(card["attributes"].values()))[0]
    for field in ("name", "n_reviews", "first_year", "last_year", "stale", "example_sentence", "example_year"):
        check(f"card item has {field}", field in item, str(sorted(item)))

    specialities = client.get("/api/local-specialities").json()["specialities"]
    check("there are specialities to show", bool(specialities))
    for s in specialities:
        r = client.get("/api/place-attributes", params={"place": s["places"][0]})
        if r.status_code != 200 or not r.json()["local_specialities"]:
            check(f"a speciality chip opens a card that names it ({s['name']})", False, str(r.status_code))
            break
    else:
        check("every speciality chip opens a card that names the speciality", True)


def test_connections_and_coverage() -> None:
    print("\nfrontend — connections and blind spots")
    check("the map can draw links", 'id="mapShowLinks"' in HTML and "LINK_LAYER" in HTML)
    check("the map tab has the blind-spot panel", 'id="coverageBox"' in HTML)
    check("tab links ignore case (#Map works)", "toLowerCase()" in HTML.split("function showTabFromHash")[1][:300])
    check("every searchable kind the API returns is handled by the page",
          all(f"{k}:" in HTML.split("const SEARCH_ACTIONS")[1][:400] for k in ("place", "review", "food", "gem")))
    check("search results reach onclick through data attributes", "openSearchHit(this.dataset)" in HTML)
    check("matched words are highlighted", "function highlight(" in HTML and "<mark>" in HTML)
    hit = next(h for h in client.get("/api/search?q=bamboo chicken").json() if h["kind"] == "review")
    check("a review hit carries the place the page opens", hit.get("place"), str(hit))
    offers = client.get(f"/api/offers/{next(h for h in client.get('/api/search?q=kulfi').json() if h['kind'] == 'food')['id']}").json()
    for field in ("canonical_name", "spellings", "local_speciality", "places"):
        check(f"where-to-find has {field}", field in offers, str(sorted(offers)))
    link = client.get("/api/gems/connections?lesser_known_only=true").json()["connections"][0]
    for field in ("place_a", "place_b", "n_reviews", "example_sentence", "lesser_known_visibility",
                  "a_lat", "a_lng", "b_lat", "b_lng"):
        check(f"map link has {field}", field in link, str(sorted(link)))
    cov = client.get("/api/coverage").json()
    for field in ("summary", "by_division", "districts"):
        check(f"coverage has {field}", field in cov, str(sorted(cov)))
    for field in ("district", "status", "reviews", "places", "place_names"):
        check(f"coverage district has {field}", field in cov["districts"][0], "missing")


def test_browse_page() -> None:
    print("\nfrontend — discover by region")
    for element in ("browseTree", "browseSections", "browseOutput", "browsePlace", "discoveryMinReviews",
                    "discoveryResearch"):
        check(f"#{element} is present", f'id="{element}"' in HTML)
    listed = re.search(r"const BROWSE_SECTIONS = \[(.*?)\];", HTML, re.S)
    keys = re.findall(r"\['(\w+)'", listed.group(1)) if listed else []
    check("the page offers every section the API returns, plus Everything",
          set(keys) == {"all", "go", "stay", "eat", "do", "getting_there", "tips"}, str(keys))
    body = client.get("/api/browse").json()
    check("the API returns every section the page renders",
          {"go", "stay", "eat", "do", "getting_there", "tips", "lesser_known"} <= set(body["sections"]))
    check("regions reach onclick through data attributes", "selectRegion(this.dataset)" in HTML)
    check("the threshold drives the region view", 'id="discoveryMinReviews" onchange="loadBrowse()"' in HTML)
    check("a district can be linked to (#discoveries/Moulvibazar)",
          "name === 'discoveries' && ref" in HTML.split("function showTabFromHash")[1][:500])
    check("the research table is kept, loaded when opened", "discoveryResearch').addEventListener('toggle'" in HTML)


def main() -> None:
    print("Phase 11 — frontend/API contract tests")
    health = client.get("/health").json()
    if health.get("database") != "ready":
        print(f"\nDatabase not ready: {health.get('detail')}")
        sys.exit(1)

    test_served()
    test_endpoints_exist()
    test_dom_ids()
    test_no_mock_data()
    test_render_contracts()
    test_gem_map()
    test_place_cards()
    test_connections_and_coverage()
    test_browse_page()

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for f in FAILED:
            print(f"  - {f}")
        sys.exit(1)
    print("All Phase 11 frontend tests passed.")


if __name__ == "__main__":
    main()
