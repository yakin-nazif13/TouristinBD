"""Phase 8 (part 2) — smoke tests for the backend API.

Runs the whole API in-process with FastAPI's TestClient, so no server needs to
be started and nothing touches the network. Checks that every route answers,
that the row counts line up with the pipeline artifacts, and that the filters
and pagination actually filter and paginate.

Run:
    .venv/bin/python scripts/test_phase8_api.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import pandas as pd  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402

client = TestClient(app)

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSED.append(name)
        print(f"  PASS  {name}")
    else:
        FAILED.append(f"{name}: {detail}")
        print(f"  FAIL  {name} — {detail}")


def get(path: str, **params) -> tuple[int, object]:
    r = client.get(path, params=params or None)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, r.text


def _secondary_mapping() -> pd.DataFrame:
    """Topics that Phase 5 also mapped to their runner-up preference (empty if none)."""
    path = REPO_ROOT / "data" / "topic_preference_secondary.csv"
    if path.exists():
        return pd.read_csv(path)
    return pd.DataFrame(columns=["topic_id", "preference_id"])


def test_gems() -> None:
    """The gem register, the map and place cards (BUILD_PLAN 5.4-5.7)."""
    print("\ngems")
    code, body = get("/api/gems", limit=500)
    check("/api/gems returns 200", code == 200, str(code))
    if code != 200:
        return
    gems = body["gems"]
    check("there are gem candidates", body["total"] > 0 and gems, str(body["total"]))
    # The tier rules decide what is shown (hidden gems, then lesser-known); the score orders within a tier.
    tiers = [g["tier"] for g in gems]
    check("only hidden gems and lesser-known places, gems first",
          set(tiers) <= {"gem", "lesser_known"} and tiers == sorted(tiers, key=("gem", "lesser_known").index), str(tiers))
    check("within a tier, gems are served best first",
          all([g["gem_rank"] for g in gems if g["tier"] == t] == sorted(g["gem_rank"] for g in gems if g["tier"] == t)
              for t in ("gem", "lesser_known")))
    famous = {"Sajek Valley", "Cox's Bazar", "Sundarbans", "Mahasthangarh", "Padma", "Bandarban"}
    check("famous places, districts and rivers are not gems",
          not {g["canonical_name"] for g in gems} & famous, str({g["canonical_name"] for g in gems} & famous))
    check("the recency window is stated", body["recency"]["window_years"] and body["recency"]["recent_since"],
          str(body["recency"]))
    check("every gem says how fresh its evidence is",
          all(g["freshness"] in ("recent", "old") for g in gems))
    check("old means no recent review, and is flagged for confirmation",
          all((g["freshness"] == "old") == (g["n_recent_reviews"] == 0) == bool(g["needs_recent_confirmation"])
              for g in gems))

    # Bangladesh's bounding box, roughly: a point outside it is a wrong match.
    placed = [g for g in gems if g["lat"] is not None]
    check("every map point is inside Bangladesh",
          all(20.5 <= g["lat"] <= 26.7 and 88.0 <= g["lng"] <= 92.7 for g in placed),
          str([g["canonical_name"] for g in placed if not 20.5 <= g["lat"] <= 26.7][:3]))
    check("every map point says where it came from",
          all(g["coord_source"] in ("openstreetmap", "google_maps_place_list", "near_host_place")
              for g in placed))
    near = [g for g in placed if g["coord_source"] == "near_host_place"]
    check("only an undocumented (V0) place is placed near its host place",
          all(g["visibility"] == "V0" and g["near_place"] for g in near),
          str([(g["canonical_name"], g["visibility"]) for g in near]))
    listed_v0 = [g["canonical_name"] for g in gems if g["visibility"] == "V0" and g["maps_place"]]
    check("no gem on our own Google Maps list is called undocumented", not listed_v0, str(listed_v0))

    code, hidden = get("/api/gems", hidden_only="true", limit=500)
    check("hidden_only leaves out well-known places",
          code == 200 and all(not g["already_official"] for g in hidden["gems"])
          and hidden["total"] <= body["total"], str(code))
    code, v0 = get("/api/gems", visibility="V0")
    check("the visibility filter works", code == 200 and all(g["visibility"] == "V0" for g in v0["gems"]))
    code, _ = get("/api/gems", freshness="stale")
    check("an unknown freshness is rejected", code == 422, str(code))

    code, fc = get("/api/gems/map")
    check("/api/gems/map is GeoJSON", code == 200 and fc["type"] == "FeatureCollection", str(code))
    if code == 200:
        layers = {f["properties"]["layer"] for f in fc["features"]}
        check("the map has gem and place layers", layers == {"gem", "place"}, str(layers))
        first = fc["features"][0]["geometry"]["coordinates"]
        check("GeoJSON coordinates are [lng, lat]", 88.0 <= first[0] <= 92.7 and 20.5 <= first[1] <= 26.7,
              str(first))
        mapped = sum(1 for f in fc["features"] if f["properties"]["layer"] == "gem")
        check("every gem is either on the map or listed as unmapped",
              mapped + len(fc["unmapped_gems"]) == body["total"], f"{mapped} + {len(fc['unmapped_gems'])}")

    top = gems[0]
    code, detail = get(f"/api/gems/{top['entity_id']}", evidence_limit=5)
    check("a gem opens to its evidence", code == 200 and detail["evidence"], str(code))
    if code == 200:
        dates = [e["review_date"] for e in detail["evidence"] if e["review_date"]]
        check("evidence is newest first", dates == sorted(dates, reverse=True))
        check("and says which places' reviews it came from", detail["found_in_places"])
    code, _ = get("/api/gems/E-NOPE")
    check("an unknown gem is a 404", code == 404, str(code))

    code, card = get("/api/place-attributes", place="Kuakata Sea Beach")
    check("a place card returns what the place offers", code == 200 and card["attributes"], str(code))
    if code == 200:
        rows = [r for group in card["attributes"].values() for r in group]
        check("every attribute carries a review sentence", all(r["example_sentence"] for r in rows))
        check("only transport and tips with no recent review are stale",
              all(r["stale"] == (r["entity_type"] in ("ACCESS", "TIP") and not r["n_recent_reviews"]) for r in rows))
    code, recent = get("/api/place-attributes", place="Kuakata Sea Beach", recent_only="true")
    check("recent_only drops attributes with no recent review",
          code == 200 and all(r["n_recent_reviews"] > 0 for g in recent["attributes"].values() for r in g))
    code, _ = get("/api/place-attributes", place="Nowhere At All")
    check("an unknown place card is a 404", code == 404, str(code))

    print("\nsearch")
    labels = lambda body: {(h["kind"], h["label"]) for h in body}
    variants = [get("/api/search", q=q, limit_per_kind=50)[1] for q in ("bamboo chicken", "BAMBOO CHICKEN", "Bamboo Chicken")]
    check("search ignores case", labels(variants[0]) == labels(variants[1]) == labels(variants[2]))
    check("search finds a food as a food", ("food", "Bamboo chicken") in labels(variants[0]), str(labels(variants[0]))[:200])
    check("search matches words in any order",
          ("food", "Bamboo chicken") in labels(get("/api/search", q="chicken bamboo")[1]))
    check("a review hit says which place it is about",
          all(h["place"] for h in variants[0] if h["kind"] == "review"))
    check("a review snippet shows the matched words",
          all("bamboo" in h["detail"].lower() for h in variants[0] if h["kind"] == "review"))
    one_char = "\u0995\u09c1\u09df\u09be\u0995\u09be\u099f\u09be"
    two_char = "\u0995\u09c1\u09af\u09bc\u09be\u0995\u09be\u099f\u09be"
    a, b = get("/api/search", q=one_char, limit_per_kind=50)[1], get("/api/search", q=two_char, limit_per_kind=50)[1]
    check("both Unicode spellings of a Bangla letter find the same results", labels(a) == labels(b))
    check("a Bangla place name finds the place", any(h["kind"] == "place" and "Kuakata" in h["label"] for h in a))
    code_a, ra = get("/api/reviews", q=one_char)
    code_b, rb = get("/api/reviews", q=two_char)
    check("the reviews filter treats both spellings alike", ra["total"] == rb["total"] > 0, f"{ra['total']} vs {rb['total']}")
    check("search finds a gem by name", ("gem", "Gangamati") in labels(get("/api/search", q="gangamati")[1]))
    food = next(h for h in variants[0] if h["kind"] == "food")
    code, offers = get(f"/api/offers/{food['id']}")
    check("a food leads to the places that offer it",
          code == 200 and offers["places"] and all(p["example_sentence"] for p in offers["places"]), str(code))
    check("and says when it is a local speciality", offers.get("local_speciality") is not None)
    code, _ = get("/api/offers/E-NOPE")
    check("an unknown food is a 404", code == 404, str(code))

    code, links = get("/api/gems/connections", place="gangamati")
    check("connections are found whatever the case of the place name",
          code == 200 and links["total"] > 0, str(code))
    if code == 200:
        check("every connection touches the asked place",
              all("gangamati" in (l["place_a"] + l["place_b"]).lower() for l in links["connections"]))
    code, lesser = get("/api/gems/connections", lesser_known_only="true")
    check("lesser-known links all have a V0-V2 end",
          code == 200 and all(l["lesser_known_visibility"] in ("V0", "V1", "V2") for l in lesser["connections"]))
    code, _ = get("/api/gems/E0016")
    check("/api/gems/connections does not swallow /api/gems/{id}", code == 200, str(code))

    code, cov = get("/api/coverage")
    check("coverage lists all 64 districts", code == 200 and cov["total"] == 64, str(code))
    if code == 200:
        check("coverage statuses add up to 64", sum(cov["summary"].values()) == 64, str(cov["summary"]))
        check("districts with no data come first", cov["districts"][0]["status"] == "no data")
    code, part = get("/api/coverage", division="SYLHET")
    check("the coverage division filter ignores case", code == 200 and part["total"] == 4, str(code))

    code, spec = get("/api/local-specialities")
    check("local specialities are served with their places",
          code == 200 and spec["total"] > 0 and all(isinstance(s["places"], list) for s in spec["specialities"]),
          str(code))


def test_browse() -> None:
    """Division -> district browsing (the supervisor's Discoveries revision)."""
    print("\nbrowse by region")
    code, regions = get("/api/browse/regions")
    check("/api/browse/regions returns 200", code == 200, str(code))
    if code != 200:
        return
    divisions = regions["divisions"]
    districts = [d for div in divisions for d in div["districts"]]
    check("all 8 divisions are listed", len(divisions) == 8, str(len(divisions)))
    check("all 64 districts are listed, empty ones included", len(districts) == 64, str(len(districts)))
    check("every district sits under its own division",
          all(d["division"] == div["division"] for div in divisions for d in div["districts"]))
    code, country = get("/api/browse", min_reviews=1)
    check("the country view counts every place and review",
          (country["summary"]["places"], country["summary"]["reviews"])
          == (regions["total_places"], regions["total_reviews"]),
          f"{country['summary']} vs {regions['total_places']}/{regions['total_reviews']}")
    check("the country view counts each tier", set(country["summary"]["by_tier"]) == {"gem", "lesser_known", "popular"})

    for k in (1, 2, 3):
        _, body = get("/api/browse", min_reviews=k)
        sections = body["sections"]
        fields = {"go": "review_count", "stay": "review_count", "lesser_known": "n_reviews"}
        ok = all((item[fields.get(key, "n_reviews")] or 0) >= k
                 for key, sec in sections.items() for item in sec["items"])
        check(f"min_reviews={k} holds in every section", ok)
    _, loose = get("/api/browse", min_reviews=1)
    _, strict = get("/api/browse", min_reviews=3)
    check("what the threshold hides is counted, not lost",
          all(strict["sections"][k]["total"] + strict["sections"][k]["below_threshold"]
              == loose["sections"][k]["total"] for k in loose["sections"]))

    covered = next(d for d in districts if d["status"] == "covered")
    _, body = get("/api/browse", district=covered["district"], min_reviews=1)
    check("a district view is scoped to that district",
          body["scope"]["level"] == "district" and body["scope"]["division"] == covered["division"])
    places = {p["place_name"] for p in body["sections"]["go"]["items"] + body["sections"]["stay"]["items"]}
    check("its places are all in that district",
          all(p["district"] == covered["district"]
              for p in body["sections"]["go"]["items"] + body["sections"]["stay"]["items"]))
    attr_places = {pl for key in ("eat", "do", "getting_there", "tips")
                   for i in body["sections"][key]["items"] for pl in i["places"]}
    check("its foods, activities, routes and tips come from that district's places",
          attr_places <= places, str(sorted(attr_places - places)[:3]))
    check("only routes and tips can be marked out of date",
          not any(i["stale"] for key in ("eat", "do") for i in body["sections"][key]["items"]))
    _, division = get("/api/browse", division=covered["division"], min_reviews=1)
    check("a district's foods are a subset of its division's",
          {i["entity_id"] for i in body["sections"]["eat"]["items"]}
          <= {i["entity_id"] for i in division["sections"]["eat"]["items"]})

    _, gems_body = get("/api/gems", limit=500)
    official = {g["entity_id"] for g in gems_body["gems"] if g["already_official"]}
    corpus = {p["place_name"] for p in get("/api/places", limit=500)[1]["items"]}
    lesser = loose["sections"]["lesser_known"]["items"]
    check("lesser-known places exclude already famous ones", not {g["entity_id"] for g in lesser} & official)
    # Since 4 Dec the list holds the region's hidden gems and lesser-known places in one place, both
    # those found in passing and those reviewed in their own right; each says which it is.
    check("a mentioned spot here is not a reviewed place under another name",
          not {g["canonical_name"] for g in lesser if g["kind"] == "mentioned_place"} & corpus)
    check("a reviewed spot here is marked as one",
          all(g["canonical_name"] in corpus for g in lesser if g["kind"] == "reviewed_place"))
    check("only hidden gems and lesser-known places are listed",
          all(g["tier"] in ("gem", "lesser_known") for g in lesser))

    empty = next(d for d in districts if d["status"] == "no data")
    _, body = get("/api/browse", district=empty["district"])
    check("a no-data district answers, with nothing in it",
          body["summary"]["places"] == 0 and not any(s["items"] for s in body["sections"].values()))
    check("an unknown district is a 404", get("/api/browse", district="Atlantis")[0] == 404)
    check("an unknown division is a 404", get("/api/browse", division="Atlantis")[0] == 404)
    check("names ignore case", get("/api/browse", district=covered["district"].upper())[0] == 200)


def main() -> None:
    print("Phase 8 — API smoke tests\n")

    # ---- meta ------------------------------------------------------------
    print("meta")
    code, health = get("/health")
    check("GET /health returns ok", code == 200 and health["status"] == "ok", str(health))

    code, meta = get("/api/meta")
    check("GET /api/meta has row counts", code == 200 and bool(meta["row_counts"]), str(code))
    check(
        "meta lists every pipeline phase",
        set(meta.get("pipeline_phases", {})) == {f"phase{n}" for n in range(1, 13)},
        str(meta.get("pipeline_phases")),
    )

    code, overview = get("/api/overview")
    processed = pd.read_csv(REPO_ROOT / "data" / "processed_reviews.csv")
    check(
        "overview total_reviews matches processed_reviews.csv",
        code == 200 and overview["total_reviews"] == len(processed),
        f"{overview.get('total_reviews')} vs {len(processed)}",
    )
    check(
        "overview clustered + outliers == total",
        overview["clustered_reviews"] + overview["outlier_reviews"] == overview["total_reviews"],
        str(overview),
    )
    check(
        "overview breaks reviews down by source",
        sum(overview["reviews_by_source"].values()) == overview["total_reviews"],
        str(overview["reviews_by_source"]),
    )

    # ---- places ----------------------------------------------------------
    print("\nplaces")
    processed_places = processed["place_name"].nunique()
    code, page = get("/api/places", limit=500)
    check(
        "GET /api/places lists every place",
        code == 200 and page["total"] == processed_places,
        f"{page.get('total')} vs {processed_places} places in processed_reviews.csv",
    )
    check(
        "every place has a division (place_geography.csv covers it)",
        all(p["division"] for p in page["items"]),
        str([p["place_name"] for p in page["items"] if not p["division"]]),
    )
    check(
        "every place has a city (geography enrichment worked)",
        all(p["city"] for p in page["items"]),
        str([p["place_name"] for p in page["items"] if not p["city"]]),
    )
    check(
        "place review counts sum to the corpus",
        sum(p["review_count"] for p in page["items"]) == overview["total_reviews"],
        str(sum(p["review_count"] for p in page["items"])),
    )

    expected_hotels = sum(1 for p in page["items"] if p["place_kind"] == "accommodation")
    code, hotels = get("/api/places", place_kind="accommodation", limit=500)
    check(
        "place_kind filter works",
        code == 200 and hotels["total"] == expected_hotels and expected_hotels > 0,
        f"{hotels.get('total')} vs {expected_hotels}",
    )

    code, dhaka = get("/api/places", city="dhaka")
    _, dhaka_exact = get("/api/places", city="Dhaka")
    check(
        "city filter is case-insensitive",
        code == 200 and dhaka["total"] > 0 and dhaka["total"] == dhaka_exact["total"],
        f"{dhaka.get('total')} vs {dhaka_exact.get('total')}",
    )

    code, page2 = get("/api/places", limit=5, offset=5)
    check("pagination returns a distinct window", code == 200 and page2["returned"] == 5, str(code))
    first_ids = {p["place_id"] for p in page["items"][:5]}
    check(
        "offset actually skips rows",
        not first_ids & {p["place_id"] for p in page2["items"]},
        "windows overlap",
    )

    code, detail = get("/api/places/Lalbagh Fort")
    check(
        "GET /api/places/{name} resolves by name",
        code == 200 and detail["place"]["place_name"] == "Lalbagh Fort",
        str(code),
    )
    check(
        "place detail carries preferences and samples",
        bool(detail["preferences"]) and bool(detail["sample_reviews"]),
        f"prefs={len(detail['preferences'])} samples={len(detail['sample_reviews'])}",
    )
    code, _ = get("/api/places/does-not-exist")
    check("unknown place returns 404", code == 404, str(code))

    code, cities = get("/api/cities")
    # Cities come from the place registry, not from the per-review column (new places carry theirs there).
    expected_cities = int(
        pd.concat(
            [
                pd.read_csv(REPO_ROOT / "data" / "place_names.csv", usecols=["city"]),
                pd.read_csv(REPO_ROOT / "data" / "place_geography.csv", usecols=["city"]),
                pd.read_csv(REPO_ROOT / "data" / "processed_reviews.csv", usecols=["city"]),
            ]
        )["city"].dropna().nunique()
    )
    check(
        "GET /api/cities returns every city in the corpus",
        code == 200 and len(cities) == expected_cities,
        f"{len(cities)} vs {expected_cities}",
    )
    check(
        "city review counts sum to the corpus",
        sum(c["review_count"] for c in cities) == overview["total_reviews"],
        str(sum(c["review_count"] for c in cities)),
    )

    # ---- reviews ---------------------------------------------------------
    print("\nreviews")
    code, rpage = get("/api/reviews", limit=10)
    check("GET /api/reviews paginates", code == 200 and rpage["total"] == len(processed), str(rpage.get("total")))
    check("review rows carry text", all(r["review_text_clean"] for r in rpage["items"]), "empty text")

    code, filtered = get("/api/reviews", min_rating=5, limit=5)
    check(
        "min_rating filter holds",
        code == 200 and all(r["review_rating"] >= 5 for r in filtered["items"]),
        str([r["review_rating"] for r in filtered["items"]]),
    )

    code, textq = get("/api/reviews", q="sunset", limit=5)
    check(
        "text search matches review text",
        code == 200 and textq["total"] > 0
        and all("sunset" in (r["review_text_clean"] or "").lower() for r in textq["items"]),
        str(textq.get("total")),
    )

    code, escaped = get("/api/reviews", q="100%_", limit=5)
    check("LIKE wildcards in q are escaped", code == 200 and escaped["total"] == 0, str(escaped.get("total")))

    code, outliers = get("/api/reviews", topic_id=-1, limit=5)
    check(
        "topic_id=-1 returns the BERTopic outliers",
        code == 200 and outliers["total"] == overview["outlier_reviews"],
        f"{outliers.get('total')} vs {overview['outlier_reviews']}",
    )

    code, bypref = get("/api/reviews", preference_id="P01", limit=5)
    topics_csv = pd.read_csv(REPO_ROOT / "data" / "reviews_with_topics.csv", usecols=["topic_id"])
    mapping_csv = pd.read_csv(REPO_ROOT / "data" / "topic_preference_mapping.csv")
    secondary_csv = _secondary_mapping()
    # A review expresses a preference through its topic, whether that is the best match or the
    # runner-up of a near-tied topic.
    both = pd.concat([mapping_csv[["topic_id", "preference_id"]], secondary_csv[["topic_id", "preference_id"]]])
    p01_topics = set(both.loc[both["preference_id"] == "P01", "topic_id"].astype(int))
    expected_p01 = int(topics_csv["topic_id"].isin(p01_topics).sum())
    check(
        "preference_id filter works",
        code == 200 and bypref["total"] == expected_p01 and expected_p01 > 0,
        f"{bypref.get('total')} vs {expected_p01}",
    )

    code, dated = get("/api/reviews", date_from="2026-01-01", limit=5)
    check(
        "date_from filter holds",
        code == 200 and all(r["review_date"] >= "2026-01-01" for r in dated["items"]),
        str([r["review_date"] for r in dated["items"]]),
    )

    sample_id = rpage["items"][0]["review_id"]
    code, single = get(f"/api/reviews/{sample_id}")
    check("GET /api/reviews/{id} returns lineage", code == 200 and "topic_id" in single, str(code))

    code, langs = get("/api/languages")
    check(
        "GET /api/languages sums to the corpus",
        code == 200 and sum(l["review_count"] for l in langs) == overview["total_reviews"],
        str(code),
    )

    # ---- taxonomy --------------------------------------------------------
    print("\ntaxonomy")
    code, topics = get("/api/topics")
    topic_sizes = pd.read_csv(REPO_ROOT / "data" / "topics_summary.csv")
    real_topics = int((topic_sizes["Topic"] != -1).sum())
    check(
        "GET /api/topics excludes outliers by default",
        code == 200 and len(topics) == real_topics,
        f"{len(topics)} vs {real_topics}",
    )
    check(
        "every topic has a mapped preference",
        all(t["preference_id"] for t in topics),
        str([t["topic_id"] for t in topics if not t["preference_id"]]),
    )
    code, with_out = get("/api/topics", include_outliers=True)
    # Phase 3 now gives every outlier a topic, so there is a -1 bucket only if some review kept it.
    still_outliers = int((pd.read_csv(REPO_ROOT / "data" / "reviews_with_topics.csv", usecols=["topic_id"])["topic_id"] == -1).sum())
    check(
        "include_outliers adds the -1 bucket when reviews still sit in it",
        len(with_out) == real_topics + (1 if still_outliers else 0),
        f"{len(with_out)} with {still_outliers} outlier review(s)",
    )

    code, topic = get("/api/topics/0")
    check(
        "topic detail includes places and validation",
        code == 200 and bool(topic["places"]) and topic["validation"] is not None,
        str(code),
    )

    # The taxonomy is regenerated by an LLM in Phase 4, so its size and ids are
    # not fixed facts — these check the API against the artifacts it was built
    # from, which stays true whichever model produced them.
    taxonomy = pd.read_csv(REPO_ROOT / "data" / "preference_classification.csv")
    mapping = pd.read_csv(REPO_ROOT / "data" / "topic_preference_mapping.csv")
    mapped_ids = set(mapping["preference_id"].astype(str))
    unmapped_ids = set(taxonomy["preference_id"].astype(str)) - mapped_ids

    code, prefs = get("/api/preferences")
    check(
        "GET /api/preferences returns every preference in the taxonomy",
        code == 200 and len(prefs) == len(taxonomy),
        f"{len(prefs)} vs {len(taxonomy)} in preference_classification.csv",
    )
    check(
        "preferences with no mapped topic still appear, with zero evidence",
        all(
            p["review_count"] == 0
            for p in prefs
            if p["preference_id"] in unmapped_ids
        ),
        str([(p["preference_id"], p["review_count"]) for p in prefs]),
    )
    code, mapped_only = get("/api/preferences", include_unmapped=False)
    check(
        "include_unmapped=false drops the unmapped ones",
        len(mapped_only) == len(mapped_ids),
        f"{len(mapped_only)} vs {len(mapped_ids)} mapped",
    )

    # Pick a preference that actually carries topics, rather than assuming one.
    topics_per_pref = (
        pd.concat([mapping[["topic_id", "preference_id"]], _secondary_mapping()[["topic_id", "preference_id"]]])
        .drop_duplicates()["preference_id"].astype(str).value_counts()
    )
    busiest = str(topics_per_pref.index[0])
    code, pref = get(f"/api/preferences/{busiest.lower()}")
    check(
        "preference lookup is case-insensitive and joins topics",
        code == 200
        and pref["preference"]["preference_id"] == busiest
        and len(pref["topics"]) == int(topics_per_pref.iloc[0]),
        f"{code} {busiest}: {len(pref.get('topics', [])) if code == 200 else '-'} topics",
    )
    check(
        "preference detail lists cities and places",
        bool(pref["top_cities"]) and bool(pref["top_places"]),
        str(len(pref["top_cities"])),
    )
    code, _ = get("/api/preferences/P99")
    check("unknown preference returns 404", code == 404, str(code))

    code, tree = get("/api/taxonomy")
    check(
        "GET /api/taxonomy nests category -> subcategory -> preference",
        code == 200 and all("subcategories" in c for c in tree),
        str(code),
    )
    leaf_count = sum(
        len(s["preferences"]) for c in tree for s in c["subcategories"]
    )
    check(
        "taxonomy tree holds every preference",
        leaf_count == len(taxonomy),
        f"{leaf_count} leaves vs {len(taxonomy)} preferences",
    )

    # ---- analytics -------------------------------------------------------
    print("\nanalytics")
    code, ratings = get("/api/analytics/rating-distribution")
    check(
        "rating distribution sums to the corpus",
        code == 200 and sum(r["review_count"] for r in ratings) == overview["total_reviews"],
        str(code),
    )
    code, temporal = get("/api/analytics/temporal")
    check("temporal (month) returns periods", code == 200 and len(temporal) > 0, str(code))
    code, yearly = get("/api/analytics/temporal", granularity="year")
    check("temporal (year) returns periods", code == 200 and len(yearly) > 0, str(code))

    code, freq = get("/api/analytics/preference-frequency")
    check(
        "preference frequency shares sum to ~1",
        code == 200 and abs(sum(f["review_share"] for f in freq) - 1.0) < 0.01,
        str(sum(f["review_share"] for f in freq) if code == 200 else code),
    )

    code, cityprefs = get("/api/analytics/city-preferences")
    check("city-preference rollup non-empty", code == 200 and len(cityprefs) > 0, str(code))
    code, venueprefs = get("/api/analytics/venue-preferences", city="Dhaka")
    check(
        "venue-preference rollup filters by city",
        code == 200 and all(v["city"] == "Dhaka" for v in venueprefs),
        str(code),
    )

    code, lt = get("/api/analytics/long-tail")
    check("long-tail endpoint returns thresholds and split", code == 200 and "split" in lt, str(code))
    code, mix = get("/api/analytics/language-mix")
    check("language-mix non-empty", code == 200 and len(mix) > 0, str(code))

    # ---- research --------------------------------------------------------
    print("\nresearch")
    code, val = get("/api/research/validation")
    precision_csv = pd.read_csv(REPO_ROOT / "data" / "phase5_direction1_precision_checks.csv")
    expected_rate = round(float((precision_csv["precision_status"] == "pass").mean()), 4)
    check(
        "validation reports the same direction-1 pass rate as Phase 5",
        code == 200
        and val["direction1_precision"]["topics_checked"] == len(precision_csv)
        and abs(val["direction1_precision"]["pass_rate"] - expected_rate) < 1e-4,
        f"{val['direction1_precision'].get('pass_rate') if code == 200 else code} vs {expected_rate}",
    )
    coverage_csv = pd.read_csv(REPO_ROOT / "data" / "phase5_direction2_coverage_checks.csv")
    expected_under = int((coverage_csv["coverage_status"] == "under_coverage").sum())
    check(
        "validation reports the same under-coverage count as Phase 5",
        val["direction2_coverage"]["under_coverage"] == expected_under,
        f"{val['direction2_coverage'].get('under_coverage')} vs {expected_under} in the CSV",
    )
    check(
        "manual sample is tracked (50 pairs)",
        val["manual_review_sample"]["total_pairs"] == 50,
        str(val["manual_review_sample"]),
    )

    # Holds before and after the team's human labels are written back.
    code, unlabelled = get("/api/research/validation/sample", labelled=False)
    code2, labelled = get("/api/research/validation/sample", labelled=True)
    check(
        "labelled + unlabelled sample filters partition the 50 pairs",
        code == 200 and code2 == 200 and len(unlabelled) + len(labelled) == 50,
        f"{len(unlabelled)} unlabelled + {len(labelled)} labelled",
    )

    sens_csv = pd.read_csv(REPO_ROOT / "data" / "phase6_sensitivity_metrics.csv")
    ladder = set(sens_csv["sample_size"].dropna().astype(int))
    code, sens = get("/api/research/sensitivity")
    check(
        "sensitivity recommends a minimum corpus size from its own ladder",
        code == 200 and sens["recommended_min_corpus_size"] in ladder,
        f"{sens.get('recommended_min_corpus_size')} not in {sorted(ladder)}",
    )
    code, sensmap = get("/api/research/sensitivity/mappings", sample_size=max(ladder))
    check("sensitivity mappings filter by rung", code == 200 and len(sensmap) > 0, str(code))

    code, tests = get("/api/research/statistical-tests")
    check("statistical tests carried through", code == 200 and tests["available"] is True, str(code))

    # ---- discovery -------------------------------------------------------
    print("\ndiscovery")
    code, hits = get("/api/search", q="beach")
    check("search returns multi-kind hits", code == 200 and len({h["kind"] for h in hits}) > 1, str(code))
    code, _ = get("/api/search", q="a")
    check("search rejects a 1-char query", code == 422, str(code))

    code, recs = get("/api/recommend", preferences="P02", limit=5)
    check(
        "recommend ranks places with evidence for P02",
        code == 200 and len(recs) > 0 and all("P02" in r["matched_preferences"] for r in recs),
        str(code),
    )
    check(
        "recommend scores are sorted descending",
        all(recs[i]["match_score"] >= recs[i + 1]["match_score"] for i in range(len(recs) - 1)),
        str([r["match_score"] for r in recs]),
    )
    code, multi = get("/api/recommend", preferences="P02,P03", limit=10)
    check("multi-preference recommend works", code == 200 and len(multi) > 0, str(code))
    code, norec = get("/api/recommend", limit=3)
    check("recommend without preferences falls back to rating", code == 200 and len(norec) == 3, str(code))
    code, err = get("/api/recommend", preferences="P99")
    check("recommend rejects unknown preference ids", code == 400, str(code))
    code, hotels_only = get("/api/recommend", place_kind="accommodation", limit=5)
    check(
        "recommend respects place_kind",
        code == 200 and all(r["place_kind"] == "accommodation" for r in hotels_only),
        str(code),
    )

    code, cmp = get("/api/compare", places="Lalbagh Fort,Ahsan Manzil Museum")
    check(
        "compare returns both places and shared preferences",
        code == 200 and len(cmp["places"]) == 2 and len(cmp["shared_preferences"]) > 0,
        str(cmp.get("shared_preferences") if code == 200 else code),
    )
    code, _ = get("/api/compare", places="Lalbagh Fort")
    check("compare rejects a single place", code == 400, str(code))

    test_gems()
    test_browse()

    print("\ntranslation loss")
    code, body = get("/api/research/translation-loss")
    check("/api/research/translation-loss returns 200", code == 200, str(code))
    if code == 200 and body.get("available"):
        check("it reports retention with an interval",
              body["overall_retention"] is not None and len(body["overall_retention_95ci"]) == 2)
        check("it reports the significance test whatever it says",
              "fisher_p_two_sided" in body["visibility_contrast"])
        check("every Banglish pair carries its judgement and reason",
              all({"original", "google_translation", "judgement", "reason"} <= set(r) for r in body["banglish_pairs"]))

    # ---- docs ------------------------------------------------------------
    print("\ndocs")
    r = client.get("/openapi.json")
    check("OpenAPI schema builds", r.status_code == 200, str(r.status_code))
    route_count = len(r.json().get("paths", {}))
    check("OpenAPI documents every route", route_count >= 25, f"{route_count} paths")
    r = client.get("/", follow_redirects=False)
    check(
        "/ redirects to the frontend (or /docs without one)",
        r.status_code in (302, 307) and r.headers["location"] in ("/app/", "/docs"),
        f"{r.status_code} {r.headers.get('location')}",
    )
    r = client.get("/app/")
    check(
        "the frontend is served by the API",
        r.status_code == 200 and "TouristinBD" in r.text,
        str(r.status_code),
    )

    # ---- summary ---------------------------------------------------------
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for f in FAILED:
            print(f"  - {f}")
        raise SystemExit(1)
    print("All Phase 8 API smoke tests passed.")


if __name__ == "__main__":
    main()
