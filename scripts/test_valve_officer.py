"""The pressure valve, the fragility flags and the district officer's toolkit.

What has to hold:

  Pressure valve
    * never suggests a fragile place (protected area, ECA, `limited`,
      `sensitive`) or one restricted this month;
    * never suggests somewhere busier than the origin;
    * only public places unless an officer asks for the preview;
    * explains every suggestion term by term, with weights that sum to 1.
  Fragility
    * `unknown` when there is no exact coordinate, never `none`;
    * every flag names its source.
  Receipts
    * every receipt's span, cut from the reviewer's own text, is exactly the
      words quoted, in Bangla reviews and translated ones too.
  Officer toolkit
    * every route refuses without a sign-in (the register holds sensitive and
      unverified places);
    * a decision is recorded under the signed-in email, needs a reason, and
      lands in the append-only log.

Run:
    .venv/bin/python scripts/test_valve_officer.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import pandas as pd  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import fragility_flags as ff  # noqa: E402
from backend import admin_auth  # noqa: E402
from backend.main import app  # noqa: E402
from backend.routers import valve  # noqa: E402

client = TestClient(app)
PASSED: list[str] = []
FAILED: list[str] = []
DATA = REPO_ROOT / "data"


def check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        PASSED.append(label)
        print(f"  PASS  {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))


def test_valve_rules() -> None:
    print("Pressure valve: pure rules")
    check("weights sum to 1", abs(sum(valve.VALVE_WEIGHTS.values()) - 1) < 1e-9)
    check("distance is right (Dhaka to Chattogram is about 215 km)",
          200 < valve.km((23.81, 90.41), (22.36, 91.78)) < 230)
    status = {"status": "seasonal", "months_open": "11|12|1", "months_overnight": "12|1", "daily_cap": 2000,
              "permit": "travel pass", "note": "", "as_of": "2026-10", "source": "x"}
    check("closed outside its months", valve.restriction_now(status, 5)["closed_this_month"])
    check("open in its months", not valve.restriction_now(status, 12)["closed_this_month"])
    check("overnight only in its overnight months",
          valve.restriction_now(status, 11)["overnight_allowed"] is False
          and valve.restriction_now(status, 12)["overnight_allowed"] is True)
    check("no restriction, no record", valve.restriction_now(None, 5) is None)


def test_valve_api() -> None:
    print("\nPressure valve: the API")
    start = client.get("/api/pressure-valve/places").json()
    check("restricted places are offered as starting points",
          {r["place"] for r in start["restricted"]} >= {"Saint Martin", "Sajek Valley"}, str(start["restricted"]))
    flags = pd.read_csv(DATA / "fragility_flags.csv")
    fragile = set(flags.loc[flags["fragility"].isin(["protected", "eca"]), "name"])
    status = set(pd.read_csv(DATA / "place_status.csv")["place"])
    popularity = dict(pd.read_csv(DATA / "place_names.csv")[["canonical_name", "google_review_count"]].values)
    origins = ["Sajek Valley", "Saint Martin", "Kuakata Sea Beach", "Jaflong Zero Point", "Lalbagh Fort"]
    for origin in origins:
        r = client.get("/api/pressure-valve", params={"place": origin, "month": 5})
        check(f"{origin}: answers", r.status_code == 200, r.text[:200])
        if r.status_code != 200:
            continue
        body = r.json()
        alts = body["alternatives"]
        check(f"{origin}: at most k suggestions", len(alts) <= 3)
        check(f"{origin}: nothing fragile is suggested", not {a["name"] for a in alts} & fragile,
              str({a["name"] for a in alts} & fragile))
        check(f"{origin}: nothing restricted is suggested", not {a["name"] for a in alts} & status)
        check(f"{origin}: only hidden gems or lesser-known places (by the tier rules)",
              all(a.get("tier") in ("gem", "lesser_known") for a in alts), str([(a["name"], a.get("tier")) for a in alts]))
        o = body["origin"]["google_reviews"]
        check(f"{origin}: every suggestion is quieter",
              all(not o or not a["google_reviews"] or a["google_reviews"] < o for a in alts),
              str([(a["name"], a["google_reviews"], o) for a in alts]))
        check(f"{origin}: every term is between 0 and 1",
              all(0 <= v <= 1 for a in alts for v in a["terms"].values()))
        check(f"{origin}: nothing beyond the distance limit",
              all(a["distance_km"] is None or a["distance_km"] <= valve.MAX_KM for a in alts))
    sm = client.get("/api/pressure-valve", params={"place": "Saint Martin", "month": 5}).json()
    check("Saint Martin in May is closed", sm["origin"]["restriction"]["closed_this_month"])
    check("and is flagged as an ECA", "St. Martin" in str(sm["origin"]["eca"]), str(sm["origin"]))
    preview = client.get("/api/pressure-valve", params={"place": "Kuakata Sea Beach", "include_unverified": "true"}).json()
    check("the officer preview may include unverified gems, labelled",
          all(a["kind"] == "reviewed_place" or a["state"] in ("candidate", "verified") for a in preview["alternatives"]))
    check("an unknown place is a 404", client.get("/api/pressure-valve", params={"place": "Atlantis"}).status_code == 404)


def test_fragility() -> None:
    print("\nFragility flags")
    flags = pd.read_csv(DATA / "fragility_flags.csv")
    approx = flags[~flags["lookup"].isin(["ok"])]
    check("no exact coordinate is never 'none'", not (approx["fragility"] == "none").any())
    flagged = flags[flags["fragility"].isin(["protected", "eca", "managed"])]
    check("every flag names its source", flagged["sources"].fillna("").str.len().gt(0).all())
    check("the Sundarbans is protected or an ECA",
          flags.loc[flags["name"].str.contains("Sundarban", na=False), "fragility"].isin(["protected", "eca"]).all())
    check("fragile places are suggested 'limited'",
          (flags.loc[flags["fragility"].isin(["protected", "eca"]), "suggested_state"] == "limited").all())
    level, _ = ff.classify_area({"name": "shaheed minar", "boundary": "protected_area"})
    check("a monument tagged protected_area is not ecology", level is None)
    level, _ = ff.classify_area({"name:en": "Lawachara National Park", "protection_title": "National Park"})
    check("a national park is protected", level == "protected")
    level, _ = ff.classify_area({"name:en": "Tilagorh Eco-Park", "protection_title": "Eco Park"})
    check("an eco-park is managed, built for visitors", level == "managed")


def test_officer_removed() -> None:
    # Decision 2026-12-04: no officer toolkit (nobody would staff it every year).
    print("\nOfficer toolkit removed")
    for path in ("/api/officer/districts", "/api/officer/district/Sylhet"):
        check(f"{path} is gone", client.get(path).status_code == 404)
    check("/officer no longer leads anywhere", client.get("/officer", follow_redirects=False).status_code == 404)
    check("the old officer page is gone", client.get("/app/officer.html").status_code == 404)


def test_receipts() -> None:
    print("\nReceipts")
    import sqlite3
    conn = sqlite3.connect(REPO_ROOT / "data" / "touristinbd.db")
    rows = conn.execute(
        "SELECT m.review_id, m.surface, m.start_offset, m.end_offset FROM mentions m "
        "JOIN reviews r ON r.review_id = m.review_id "
        "WHERE r.review_text_original IS NOT NULL ORDER BY m.mention_id LIMIT 60").fetchall()
    rows += conn.execute("SELECT review_id, surface, start_offset, end_offset FROM mentions "
                         "WHERE language = 'bn' ORDER BY mention_id LIMIT 60").fetchall()
    check("there are translated and Bangla mentions to test", len(rows) >= 60, str(len(rows)))
    wrong = []
    for review_id, surface, start, end in rows:
        r = client.get(f"/api/receipts/{review_id}", params={"start": start, "end": end})
        if r.status_code != 200 or r.json()["span"] != surface:
            wrong.append((surface, r.status_code, r.json().get("span") if r.status_code == 200 else None))
    check("every receipt cuts out exactly the words quoted", not wrong, str(wrong[:3]))
    stored = conn.execute("SELECT COUNT(*) FROM reviews WHERE review_text_original = review_text_clean").fetchone()[0]
    check("the original is stored only where it differs", stored == 0, str(stored))
    conn.close()
    sample = rows[0]
    check("a span outside the review is refused",
          client.get(f"/api/receipts/{sample[0]}", params={"start": 0, "end": 10 ** 6}).status_code == 400)
    check("an unknown review is a 404",
          client.get("/api/receipts/nope", params={"start": 0, "end": 1}).status_code == 404)

    body = client.post("/api/chat", json={"message": "tell me about Gangamati"}).json()
    check("a gem question is answered from its mentions", body["intent"] == "entity_info" and body["receipts"],
          body["intent"])
    check("its receipts are all about that gem",
          {r["entity_id"] for r in body["receipts"]} == {body["entities"]["entity_id"]})
    body = client.post("/api/chat", json={"message": "what to eat in Bogura"}).json()
    check("a region food question uses the region browser", body["intent"] == "region_eat", body["intent"])
    places = set(pd.read_csv(DATA / "place_names.csv").query("district == 'Bogura'")["canonical_name"])
    check("its receipts come from that district's places", all(r["place"] in places for r in body["receipts"]),
          str([r["place"] for r in body["receipts"]]))
    check("each receipt backs an item in the answer",
          {r["entity_id"] for r in body["receipts"]} <= {i["entity_id"] for i in body["results"]})
    body = client.post("/api/chat", json={"message": "কটকটি কোথায় পাওয়া যায়?"}).json()
    check("a question in Bangla finds the food", body["intent"] == "entity_info" and "Kotkoti" in body["reply"],
          body["reply"][:120])
    body = client.post("/api/chat", json={"message": "Cox's Bazar"}).json()
    check("a city named outright keeps its city answer", body["intent"] in ("city_info", "place_info"), body["intent"])


def main() -> None:
    print("Pressure valve, fragility and officer toolkit tests\n")
    test_valve_rules()
    test_valve_api()
    test_fragility()
    test_officer_removed()
    test_receipts()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for f in FAILED:
            print(f"  - {f}")
        sys.exit(1)
    print("All valve, fragility and officer tests passed.")


if __name__ == "__main__":
    main()
