"""Tiers, place profiles, 7-day alerts and traveller problem reports. Offline: news is faked.

    .venv/bin/python scripts/test_tiers_alerts.py
"""

from __future__ import annotations

import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

import backend.routers.alerts as alerts  # noqa: E402
from backend.main import app  # noqa: E402
from backend.routers.tiers import decide_tier, norm, rules  # noqa: E402

client = TestClient(app)
PASSED: list[str] = []
FAILED: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    (PASSED if ok else FAILED).append(label if ok else f"{label}: {detail}")
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + ("" if ok else f"  ({detail})"))


def test_rules() -> None:
    print("Tier rules")
    r = rules()
    check("thousands of Google reviews is popular", decide_tier({"google_reviews": 20000}, r)[0] == "popular")
    check("well documented is popular", decide_tier({"visibility": "V3"}, r)[0] == "popular")
    check("official and much talked about is popular",
          decide_tier({"on_official_list": True, "traveller_reviews": 50}, r)[0] == "popular")
    check("unmapped with several traveller reviews is a gem",
          decide_tier({"visibility": "V0", "traveller_reviews": 3}, r)[0] == "gem")
    check("one review is not enough for a gem",
          decide_tier({"visibility": "V0", "traveller_reviews": 1}, r)[0] == "lesser_known")
    check("on the official list is never a gem",
          decide_tier({"visibility": "V0", "on_official_list": True, "traveller_reviews": 5}, r)[0] != "gem")
    check("a few hundred Google reviews is lesser-known",
          decide_tier({"google_reviews": 400, "traveller_reviews": 100}, r)[0] == "lesser_known")
    check("every tier says why", all(decide_tier(x, r)[1] for x in (
        {"google_reviews": 9000}, {"visibility": "V0", "traveller_reviews": 4}, {})))
    check("names are compared loosely", norm("The Sundarbans") == "sundarbans"
          and norm("Saint Martin's Island") == "saint martins island")


def test_tiers_api() -> None:
    print("\nTiers API")
    d = client.get("/api/tiers").json()
    names = {p["name"]: p for p in d["places"]}
    check("all three tiers are present", all(d["counts"][t] > 0 for t in ("popular", "lesser_known", "gem")), str(d["counts"]))
    check("Gangamati is a gem", names.get("Gangamati", {}).get("tier") == "gem")
    check("Sajek Valley is popular", names.get("Sajek Valley", {}).get("tier") == "popular")
    check("hotels are not tiered", not any(p["name"] == "Sea Cox Hotel" for p in d["places"]))
    check("districts are not places", "Bandarban" not in names and "Cox's Bazar" not in names)
    check("a river is not a place", "Padma" not in names)
    check("one place appears once", len(names) == len(d["places"]))
    check("a place's other name merges into it", names.get("Kuakata Sea Beach", {}).get("also_called") == "Kuakata")
    near = client.get("/api/tiers", params={"tier": "gem", "lat": 21.82, "lng": 90.12}).json()["places"]
    check("near me puts the closest gem first", near and near[0]["name"] in ("Gangamati", "Fatrar Chor"),
          str([(p["name"], p.get("distance_km")) for p in near[:2]]))
    check("an unknown place is a 404", client.get("/api/tiers/place", params={"name": "Atlantis"}).status_code == 404)


def test_profile() -> None:
    print("\nProfiles")
    p = client.get("/api/profile", params={"name": "Gangamati"}).json()
    sections = p["sections"]
    check("a profile has the five sections",
          set(sections) == {"what_to_do", "what_to_eat", "when_to_go", "how_to_get_there", "know_before_you_go"})
    check("a thin gem borrows from nearby, and says so",
          any(e.get("from_nearby") for v in sections.values() for e in v) and p["filled_from_nearby"])
    check("it keeps what travellers said about the gem itself", bool(p["place"].get("what_travellers_said")))
    s = client.get("/api/profile", params={"name": "Sajek Valley"}).json()
    check("a popular place shows its official notice",
          any(e.get("kind") == "official notice" for e in s["sections"]["know_before_you_go"]))
    check("busiest months come from review dates", len(s["busiest_months"]) >= 1)
    check("every line names its source", all(e.get("source") for v in s["sections"].values() for e in v))


def test_alerts() -> None:
    print("\nAlerts")
    now = datetime.now(timezone.utc)
    fake = [
        {"title": "সাজেকের সড়ক অবরোধ, আটকা পর্যটক", "link": "x", "published": now.isoformat(), "outlet": "A",
         "language": "bn", "warning": True},
        {"title": "Sajek tourism fair opens", "link": "y", "published": (now - timedelta(days=2)).isoformat(),
         "outlet": "B", "language": "en", "warning": False},
        {"title": "Old landslide", "link": "z", "published": (now - timedelta(days=40)).isoformat(),
         "outlet": "C", "language": "en", "warning": True},
    ]
    saved_fetch, saved_dir = alerts._fetch, alerts.REPORTS_DIR
    alerts._fetch = lambda q, lang: fake if lang == "en" else []
    with tempfile.TemporaryDirectory() as tmp:
        alerts.REPORTS_DIR = Path(tmp)
        try:
            d = client.get("/api/alerts", params={"place": "Sajek Valley"}).json()
            items = d["news"]["items"]
            check("only the last 7 days", [i["link"] for i in items] == ["x", "y"], str([i["link"] for i in items]))
            check("warnings come first", items[0]["warning"])
            alerts._fetch = lambda q, lang: [fake[2]] if lang == "en" else []
            d = client.get("/api/alerts", params={"place": "Sajek Valley"}).json()
            check("nothing recent: the newest older item, marked as old",
                  not d["news"]["items"] and d["news"]["latest_older"]["older_than_window"])
            alerts._fetch = lambda q, lang: [{"error": "news unavailable right now (URLError)"}]
            d = client.get("/api/alerts", params={"place": "Sajek Valley"})
            check("no internet still answers", d.status_code == 200 and d.json()["news"]["errors"])

            r = client.post("/api/problem-reports", json={"place": "Sajek Valley", "kind": "road_blocked",
                                                          "text": "রাস্তা বন্ধ, Baghaihat checkpoint"})
            check("a traveller report is published at once", r.status_code == 200)
            got = client.get("/api/alerts", params={"place": "Sajek Valley"}).json()["traveller_reports"]
            check("and shows on the place, text as typed", got and got[0]["text"] == "রাস্তা বন্ধ, Baghaihat checkpoint")
            check("a bad kind is refused", client.post("/api/problem-reports", json={
                "place": "Sajek Valley", "kind": "spam", "text": "hello there"}).status_code == 422)
            check("links are refused", client.post("/api/problem-reports", json={
                "place": "Sajek Valley", "kind": "other", "text": "visit https://x.example now"}).status_code == 422)
            check("markup is stripped", "<b>" not in client.post("/api/problem-reports", json={
                "place": "Sajek Valley", "kind": "other", "text": "<b>very</b> crowded today"}).json()["report"]["text"])
        finally:
            alerts._fetch, alerts.REPORTS_DIR = saved_fetch, saved_dir

    w = alerts.is_warning
    check("missing border guards in the hills is a warning",
          w("বান্দরবান–রাঙামাটি নিখোঁজ তিন বিজিবি সদস্যের মরদেহ উদ্ধার"))
    check("unrest in the hills is a warning", w("পাহাড়ে অস্থিরতার কারণ কী"))
    check("বন্ধ inside মানববন্ধন is not a warning", not w("রাঙ্গামাটিতে মানববন্ধন"))
    check("সড়ক বন্ধ is a warning", w("সাজেকের সড়ক বন্ধ"))
    check("a landslide is a warning", w("Landslide hits Rangamati road"))
    # Real headlines from the week of 2026-12-04: what must and must not raise a warning.
    for title in ("রাঙামাটি-বান্দরবান সড়ক অবরোধ, তিন ঘণ্টা যান চলাচল বন্ধ",
                  "Bangladesh Army Corporal Killed in Bandarban Gunfight with KNF",
                  "কক্সবাজার সৈকত থেকে নিখোঁজ নারী পর্যটক ৩০ ঘণ্টা পর উদ্ধার",
                  "নতুন শর্তে সুন্দরবন ভ্রমণের অনুমতি, বন্ধ দুই এলাকা",
                  "পটিয়ায় কাভার্ডভ্যানের সঙ্গে সংঘর্ষে কক্সবাজার এক্সপ্রেসের এক বগি লাইনচ্যুত"):
        check(f"warning: {title[:40]}", w(title))
    for title in ("রাঙামাটিতে সন্ত্রাস ও নাশকতাবিরোধী শান্তি সমাবেশ",
                  "Whale shark weighing up to three tonnes stranded alive on Cox's Bazar beach",
                  "Sylhet shopping mall fire: Death toll rises to 2 as another body recovered",
                  "সিলেটে ওয়াজ মাহফিলে পদদলিত হয়ে ২ জন নিহত",
                  "সাতক্ষীরা রেঞ্জে তিন দিনের সুন্দরবন ভ্রমণ নিষেধাজ্ঞা তুলে নিলেন বন বিভাগ",
                  "সুন্দরবন উপকূলে জলবায়ু তহবিল বরাদ্দ ও রামপাল বিদ্যুৎ কেন্দ্র বন্ধের দাবি",
                  "দুর্ঘটনা রোধে প্রশস্ত করা হচ্ছে চট্টগ্রাম-কক্সবাজার মহাসড়ক",
                  "কক্সবাজারে বাস-অটোরিকশা মুখোমুখি সংঘর্ষ, নিহত ৫"):
        check(f"not a warning: {title[:40]}", not w(title))
    same = alerts._one_per_story([
        {"title": "কুয়াকাটার হোটেলকক্ষে নারী পর্যটকের মরদেহ, সঙ্গে আসা যুবক উধাও - A", "outlet": "A", "warning": True},
        {"title": "কুয়াকাটার হোটেলকক্ষ থেকে নারী পর্যটকের লাশ উদ্ধার - B", "outlet": "B", "warning": True},
        {"title": "কুয়াকাটার আবাসিক হোটেল থেকে নারী পর্যটকের মরদেহ উদ্ধার - C", "outlet": "C", "warning": True},
        {"title": "কুয়াকাটায় রাস উৎসব শুরু - D", "outlet": "D", "warning": False}], "Kuakata কুয়াকাটা")
    check("one incident in many outlets is one story", len(same) == 2 and same[0]["also_reported_by"] == 2
          and same[0]["outlets"] == ["A", "B", "C"], str([(x["title"][:20], x["also_reported_by"]) for x in same]))


def test_changes_news_account() -> None:
    print("\nChanges over time, the Latest news page, accounts")
    from backend.routers import changes as ch
    check("taka amounts, Bangla digits too", ch._amount("Boat fare was 800 taka per person") == 800
          and ch._amount("নৌকা ভাড়া ১২০০ টাকা") == 1200 and ch._amount("৳ 1,500 for the room") == 1500)
    check("a sentence with no amount has no price", ch._amount("The boat ride was lovely") is None)
    check("what a price is for, from the words around it",
          ch._price_for("Entry ticket is 50 tk") == "entry ticket" and ch._price_for("নৌকা ভাড়া ১২০০ টাকা") == "boat")
    rows = [{"review_id": f"r{i}", "review_date": d, "review_rating": 5, "text": t} for i, (d, t) in enumerate([
        ("2021-03-01", "The boat cost 500 taka for us."), ("2021-05-01", "Boat was 700 taka."),
        ("2025-02-01", "We paid 900 taka for the boat."), ("2025-06-01", "Boat 1100 taka now."),
        ("2025-07-01", "Room was 50 taka off."),  # implausible for a room: dropped
    ])]
    hist = ch.price_history(rows)
    boat = next((h for h in hist if h["for"] == "boat"), None)
    check("prices are summarised per year", boat and [(y["year"], y["median_taka"]) for y in boat["by_year"]]
          == [(2021, 600), (2025, 1000)], str(boat))
    check("a rise is called a rise", boat and boat["trend"]["direction"] == "rose")
    check("an implausible price is left out", not any(h["for"] == "room for a night" for h in hist))
    recent = ch.recent_changes([
        {"review_id": "a", "review_date": "2026-10-01", "text": "The watch tower is closed now."},
        {"review_id": "b", "review_date": "2026-09-01", "text": "Smoking should be banned in this forest."},
        {"review_id": "c", "review_date": "2019-01-01", "text": "The old bridge was closed for repairs."}], "2025-06-01")
    check("a recent closure is reported, a wish and an old one are not", [r["review_id"] for r in recent] == ["a"],
          str(recent))
    d = client.get("/api/changes", params={"name": "Ratargul"})
    check("the changes route answers for a reviewed place", d.status_code == 200 and d.json()["reviews_read"] > 0)
    g = client.get("/api/changes", params={"name": "Gangamati"}).json()
    check("a mentioned place shows no rating (its reviews are another place's)", g["rating_trend"] is None
          and g["read_from_nearby"])

    now = datetime.now(timezone.utc).isoformat()
    saved_fetch = alerts._fetch
    alerts._fetch = lambda q, lang: [
        {"title": "Bandarban-Rangamati road blockade, tourists stranded - A", "link": "a", "published": now,
         "outlet": "A", "language": "en", "warning": True},
        {"title": "Rangamati tourism fair opens - B", "link": "b", "published": now, "outlet": "B",
         "language": "en", "warning": False}] if lang == "en" else []
    try:
        n = client.get("/api/news/latest", params={"max_places": 2}).json()
    finally:
        alerts._fetch = saved_fetch
    check("latest news lists each story once", len(n["stories"]) == 2, str([s["title"] for s in n["stories"]]))
    check("a story found under several places names them all", len(n["stories"][0]["places"]) > 1)
    check("warnings are counted", n["warnings"] == 1)

    import os
    saved_env = {k: os.environ.pop(k, None) for k in ("SUPABASE_URL", "SUPABASE_ANON_KEY")}
    try:
        off = client.get("/api/account/config").json()
        os.environ.update({"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_ANON_KEY": "anon"})
        on = client.get("/api/account/config").json()
    finally:
        for k, v in saved_env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    check("no Supabase settings: saving stays on the device", off["enabled"] is False and off["supabase_url"] is None)
    check("with them: Google sign-in is offered", on["enabled"] and on["providers"] == ["google"])


def test_student_results() -> None:
    """The Colab reader's results (student_results.zip in data/v2) fill in what the AI model has not read."""
    print("\nThe student's results are used only where the AI model has not read, and only when sure")
    import csv as _csv
    import io
    import zipfile

    import backend.routers.tiers as tiers

    ai_read = next(iter(tiers._ai_read_review_ids()), None)
    reports = io.StringIO()
    w = _csv.writer(reports)
    w.writerow(["review_id", "place_name", "place_district", "language", "text_as_written", "start", "end", "kind",
                "stance", "relation", "confidence", "stance_confidence", "relation_confidence", "logic_version", "model"])
    w.writerow(["student-only-1", "Kuakata Sea Beach", "Patuakhali", "bn", "লাল কাঁকড়ার চর", 0, 15, "natural_spot",
                "recommends", "nearby", "0.91", "0.9", "0.8", "v2026.3", "student-test"])
    w.writerow(["student-only-2", "Kuakata Sea Beach", "Patuakhali", "bn", "unsure thing", 0, 12, "attraction",
                "neutral", "here", "0.31", "0.5", "0.5", "v2026.3", "student-test"])
    if ai_read:
        w.writerow([ai_read, "Kuakata Sea Beach", "Patuakhali", "en", "student says otherwise", 0, 22, "attraction",
                    "neutral", "here", "0.99", "0.9", "0.9", "v2026.3", "student-test"])
    reviews = io.StringIO()
    w = _csv.writer(reviews)
    w.writerow(["review_id", "first_hand_visit", "first_hand_confidence", "looks_copied", "copied_confidence",
                "n_facts", "model"])
    w.writerow(["student-copied", "no", "0.9", "True", "0.95", 0, "student-test"])
    w.writerow(["student-maybe-copied", "no", "0.9", "True", "0.55", 0, "student-test"])
    saved = tiers.STUDENT_ZIP
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "student_results.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("visitor_reports_student.csv", reports.getvalue())
            z.writestr("reviews_student.csv", reviews.getvalue())
        tiers.STUDENT_ZIP = path
        try:
            rows = tiers.visitor_reports()
            ids = [r["review_id"] for r in rows]
            check("a sure student report is used", "student-only-1" in ids)
            check("an unsure student report is not", "student-only-2" not in ids)
            if ai_read:
                check("the AI model's reading wins over the student's",
                      not any(r["review_id"] == ai_read and r.get("model") == "student-test" for r in rows))
            from backend import db
            copied = tiers.copied_review_ids(db.connect())
            check("a review the student is sure was copied counts as copied", "student-copied" in copied)
            check("one it is unsure about does not", "student-maybe-copied" not in copied)
            path.write_bytes(b"not a zip")
            check("a broken results file is ignored, not an error", tiers._student_rows("reviews_student.csv") == [])
        finally:
            tiers.STUDENT_ZIP = saved


def test_old_routes_follow_the_tiers() -> None:
    """The routes Yakin's page already calls must give the same answers as the tier rules."""
    print("\nThe website's existing routes follow the tiers")
    gems = client.get("/api/gems", params={"limit": 500}).json()["gems"]
    names = {g["canonical_name"] for g in gems}
    check("the gem list has Gangamati and Fatrar Chor", {"Gangamati", "Fatrar Chor"} <= names)
    check("the gem list has no famous place, district or river",
          not names & {"Sajek Valley", "Mahasthangarh", "Cox's Bazar", "Sundarbans", "Padma", "Bandarban", "Kuakata"},
          str(names & {"Sajek Valley", "Mahasthangarh", "Cox's Bazar", "Sundarbans", "Padma", "Bandarban", "Kuakata"}))
    feats = client.get("/api/gems/map").json()["features"]
    check("the map shows only gems and lesser-known places",
          all(f["properties"]["tier"] in ("gem", "lesser_known") for f in feats if f["properties"]["layer"] == "gem"))
    pat = client.get("/api/browse", params={"district": "Patuakhali"}).json()["sections"]["lesser_known"]["items"]
    check("Patuakhali's spots are its own gems", {"Gangamati", "Fatrar Chor"} <= {i["canonical_name"] for i in pat})
    for d in ("Sylhet", "Bagerhat", "Khulna", "Chattogram"):
        items = client.get("/api/browse", params={"district": d}).json()["sections"]["lesser_known"]["items"]
        check(f"{d} does not list another district's gem", not {"Gangamati", "Fatrar Chor"} & {i["canonical_name"] for i in items})
    v = client.get("/api/pressure-valve", params={"place": "Kuakata Sea Beach", "news": "false"}).json()
    check("the valve offers a hidden gem when one is near", any(a.get("tier") == "gem" for a in v["alternatives"]),
          str([(a["name"], a.get("tier")) for a in v["alternatives"]]))
    n = client.get("/api/near", params={"place": "Sajek Valley", "news": "false"}).json()
    check("near me lists popular places separately", all(p["tier"] == "popular" for p in n["popular_nearby"]))


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    test_rules()
    test_tiers_api()
    test_profile()
    test_alerts()
    test_changes_news_account()
    test_student_results()
    test_old_routes_follow_the_tiers()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for f in FAILED:
            print(f"  - {f}")
        sys.exit(1)
    print("All tier, profile and alert tests passed.")


if __name__ == "__main__":
    main()
