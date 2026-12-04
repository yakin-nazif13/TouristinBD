"""
Tests for "I'm here. What would a local tell me?" (backend/routers/nearby.py),
the food list's reviewed additions, and the local-knowledge submission kinds.

Phase 2 is done when the API answers, for a real location: what is near me,
what should I eat, and how do I get there, using only what reviewers wrote and
never suggesting a famous, fragile or closed place as "hidden".

    .venv/bin/python scripts/test_nearby.py
"""

from __future__ import annotations

import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from fastapi.testclient import TestClient  # noqa: E402

from backend import db, submissions as subs  # noqa: E402
from backend.main import app  # noqa: E402
import backend.routers.nearby as nearby  # noqa: E402

client = TestClient(app)
PASSED: list[str] = []
FAILED: list[str] = []

SRIMANGAL = {"lat": 24.306, "lng": 91.729}
DB = REPO_ROOT / "data" / "touristinbd.db"


def check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        PASSED.append(label)
        print(f"  PASS  {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))


def facts() -> tuple[set, set, dict]:
    with sqlite3.connect(DB) as conn:
        famous = {r[0] for r in conn.execute(
            "SELECT canonical_name FROM gems WHERE visibility = 'V3' OR COALESCE(already_official, 0) = 1")}
        fragile = {r[0] for r in conn.execute(
            "SELECT name FROM fragility_flags WHERE fragility IN ('protected', 'eca')")}
        gem_state = dict(conn.execute("SELECT canonical_name, state FROM gems").fetchall())
    return famous, fragile, gem_state


def test_answers() -> None:
    print("The three questions, for real places")
    famous, fragile, _ = facts()
    r = client.get("/api/near", params=SRIMANGAL)
    check("Srimangal coordinates get an answer", r.status_code == 200, r.text[:200])
    body = r.json()
    check("it knows where you are", body["where"]["district"] == "Moulvibazar", str(body["where"]))
    check("what's near me: hidden spots are returned", len(body["hidden_spots"]) > 0)
    foods = {f["food"] for f in body["local_food"]}
    check("what should I eat: Srimangal's seven-layer tea", "Seven-layer tea" in foods, str(foods))
    check("how do I get there: directions are returned", len(body["getting_around"]) > 0)
    check("Lawachara (a national park) is not suggested",
          all(s["name"] != "Lawachara National Park" for s in body["hidden_spots"]))
    kuakata = client.get("/api/near", params={"place": "Kuakata Sea Beach"}).json()
    check("a quiet but protected place (Kuakata's mangrove forest) is held back, and the omission shown",
          "Mangrove Forest Kuakata" in kuakata["held_back"]["fragile"]
          and all(s["name"] != "Mangrove Forest Kuakata" for s in kuakata["hidden_spots"]), str(kuakata["held_back"]))

    sajek = client.get("/api/near", params={"place": "Sajek Valley"}).json()
    check("a place name works instead of coordinates", sajek["where"]["picked_place"] == "Sajek Valley")
    check("Sajek's bamboo chicken is its local food", any(f["food"] == "Bamboo chicken" for f in sajek["local_food"]))
    check("Sajek Valley itself is never called hidden", all(s["name"] != "Sajek Valley" for s in sajek["hidden_spots"]))

    for label, params in [("Srimangal", SRIMANGAL), ("Sajek", {"place": "Sajek Valley"}),
                          ("Kuakata", {"place": "Kuakata Sea Beach"}), ("Chattogram", {"lat": 22.335, "lng": 91.832}),
                          ("Netrokona", {"lat": 25.18, "lng": 90.64})]:
        b = client.get("/api/near", params=params).json()
        gems = [s for s in b["hidden_spots"] if s["kind"] == "gem"]
        check(f"{label}: no famous (V3 or official) gem is called hidden",
              not {s["name"] for s in gems} & famous, str({s["name"] for s in gems} & famous))
        check(f"{label}: nothing fragile is suggested", not {s["name"] for s in b["hidden_spots"]} & fragile,
              str({s["name"] for s in b["hidden_spots"]} & fragile))
        check(f"{label}: every spot is inside the radius", all(s["distance_km"] <= b["radius_km"] for s in b["hidden_spots"]))
        # No person verifies gems any more (decided 2026-12-04): every spot says its tier instead.
        check(f"{label}: every spot is a hidden gem or lesser-known, and says which",
              all(s["tier"] in ("gem", "lesser_known") and s["status"] == s["tier_label"] for s in b["hidden_spots"]),
              str([(s["name"], s.get("tier")) for s in b["hidden_spots"]]))
        ranks = [("gem", "lesser_known").index(s["tier"]) for s in b["hidden_spots"]]
        check(f"{label}: hidden gems come before lesser-known places", ranks == sorted(ranks), str(ranks))
        quotes = [a["quote"]["text"] for a in b["getting_around"] if a["quote"]]
        check(f"{label}: every directions quote carries a fare, distance, time, route or advice",
              all(nearby.USEFUL_CUES.search(q) for q in quotes), str([q for q in quotes if not nearby.USEFUL_CUES.search(q)]))
        check(f"{label}: no place appears twice", len({s["name"] for s in b["hidden_spots"]}) == len(b["hidden_spots"]))
        check(f"{label}: every place to eat names its source and licence",
              all(e["source"] and e["licence"] for e in b["eat_nearby"]))

    finlay = client.get("/api/near", params={"place": "Finlay Tea Estate"}).json()
    check("the place you are at is not suggested to you", all(s["name"] != "Finlay Tea Estate" for s in finlay["hidden_spots"]))
    with sqlite3.connect(DB) as conn:
        for label, body in (("Sajek", sajek), ("Srimangal", body)):
            for f in body["local_food"]:
                q = f.get("quote")
                if not q:
                    continue
                place = conn.execute("SELECT p.place_name FROM reviews r JOIN places p ON p.place_id = r.place_id "
                                     "WHERE r.review_id = ?", (q["review_id"],)).fetchone()[0]
                check(f"{label}: the quote for {f['food']} comes from a review of a place it lists",
                      place in f["where"], f"{place} not in {f['where']}")
    for label, b in (("Sajek", sajek), ("Srimangal", body)):
        quotes = [a["quote"]["text"] for a in b["getting_around"] if a["quote"]]
        check(f"{label}: no directions sentence is shown twice", len(quotes) == len(set(quotes)))

    ctg = client.get("/api/near", params={"lat": 22.335, "lng": 91.832}).json()
    check("Chattogram has places to eat nearby", len(ctg["eat_nearby"]) > 0)
    check("places to eat are nearest first",
          [e["distance_km"] for e in ctg["eat_nearby"]] == sorted(e["distance_km"] for e in ctg["eat_nearby"]))


def test_refusals() -> None:
    print("\nRefusals")
    check("a location outside Bangladesh is refused", client.get("/api/near", params={"lat": 51.5, "lng": -0.1}).status_code == 422)
    check("an unknown place is a 404", client.get("/api/near", params={"place": "Atlantis"}).status_code == 404)
    check("no location at all is refused", client.get("/api/near").status_code == 422)
    check("an over-large radius is refused", client.get("/api/near", params={**SRIMANGAL, "radius_km": 999}).status_code == 422)
    choices = client.get("/api/near/places").json()["items"]
    check("the place picker lists places with coordinates", len(choices) > 50 and {"name", "district"} <= set(choices[0]))


def test_officer_limits() -> None:
    print("\nAn officer's decision is respected")
    folder = Path(tempfile.mkdtemp())
    copy = folder / "touristinbd.db"
    shutil.copy(DB, copy)
    with sqlite3.connect(copy) as conn:
        conn.execute("UPDATE gems SET state = 'limited' WHERE canonical_name = 'Gangamati'")
        conn.execute("UPDATE gems SET state = 'verified' WHERE canonical_name = 'Fatrar Chor'")
    saved = db.DB_PATH
    db.DB_PATH = copy
    try:
        b = client.get("/api/near", params={"place": "Kuakata Sea Beach"}).json()
        names = [s["name"] for s in b["hidden_spots"]]
        check("a gem an officer limited is not suggested", "Gangamati" not in names, str(names))
        check("...and the omission is visible", "Gangamati" in b["held_back"]["officer_limited"])
        check("a hidden gem comes first and says so",
              b["hidden_spots"][0]["name"] == "Fatrar Chor" and b["hidden_spots"][0]["status"] == "Hidden gem",
              str(b["hidden_spots"][:1]))
    finally:
        db.DB_PATH = saved
        shutil.rmtree(folder, ignore_errors=True)


def test_quote_rules() -> None:
    print("\nQuote rules")
    check("a vehicle name alone is not 'useful'", not nearby.USEFUL_CUES.search("আমরা একটা সিএনজি নিয়ে রওনা দিয়েছিলাম।"))
    check("'already' (আগে থেকেই) is not mistaken for 'from'", not nearby.USEFUL_CUES.search("মাঝি আগে থেকেই দাঁড়িয়ে ছিল।"))
    check("a fare in Bangla digits is useful", bool(nearby.USEFUL_CUES.search("ভাড়া ১৮০-২২০ টাকা")))
    check("a route is useful", bool(nearby.USEFUL_CUES.search("ঢাকা থেকে বরিশাল হয়ে লঞ্চে যাওয়া যায়।")))


def test_food_list() -> None:
    print("\nFood list additions")
    lex = pd.read_csv(REPO_ROOT / "data" / "food_activity_lexicon.csv")
    check("every lexicon row is accept or reject", set(lex["decision"]) <= {"accept", "reject"})
    check("every rejection says why", lex.loc[lex["decision"] == "reject", "reason"].fillna("").str.len().gt(0).all())
    accepted = set(lex.loc[lex["decision"] == "accept", "surface"])
    for word, meaning in [("মিষ্টি", "pleasant"), ("ডাল", "branch"), ("amra", "we"), ("কোরাল", "coral reef")]:
        check(f"'{word}' is not accepted as food (it usually means '{meaning}')", word not in accepted)
    with sqlite3.connect(DB) as conn:
        names = {r[0]: r[1] for r in conn.execute("SELECT canonical_name, entity_id FROM entities WHERE entity_type='FOOD'")}
    check("badam tea and peanuts stay two different foods",
          "Badam cha" in names and "Peanuts (badam)" in names and names["Badam cha"] != names["Peanuts (badam)"], str(
              {k: v for k, v in names.items() if "adam" in k}))


def test_submission_kinds() -> None:
    print("\nLocal knowledge from visitors")
    known = {"lalbagh fort": "Lalbagh Fort"}
    text = "Try the bakarkhani at the small shop by the north gate, ask for the fresh batch around 4 pm."
    tip = subs.validate("Lalbagh Fort", False, None, None, text, known, "local_food")
    check("a food tip needs no star rating", tip["rating"] is None and tip["kind"] == "local_food")
    try:
        subs.validate("Lalbagh Fort", False, None, None, text, known, "review")
        check("a review still needs a rating", False)
    except subs.SubmissionError:
        check("a review still needs a rating", True)
    try:
        subs.validate("Lalbagh Fort", False, None, 4, text, known, "advert")
        check("an unknown kind is refused", False)
    except subs.SubmissionError:
        check("an unknown kind is refused", True)
    options = client.get("/api/submissions/options").json()
    check("the form offers the four kinds",
          [k["value"] for k in options["kinds"]] == ["review", "hidden_spot", "local_food", "getting_there"])


def main() -> int:
    test_answers()
    test_refusals()
    test_officer_limits()
    test_quote_rules()
    test_food_list()
    test_submission_kinds()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for label in FAILED:
            print(f"  - {label}")
        return 1
    print("All nearby tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
