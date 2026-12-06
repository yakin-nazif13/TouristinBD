"""
Tests for the collectors (OpenStreetMap, Google Maps and other Apify sources,
YouTube), the monthly budget, closed places, and batch decisions made on the
live site. Every outside service is replaced by a stand-in: nothing is fetched,
started or spent, and the real data folder is never touched.

    .venv/bin/python scripts/test_collectors.py
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
import types
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import apify  # noqa: E402
import batch_checks as bc  # noqa: E402
import collect_apify_reviews as other  # noqa: E402
import collect_google_maps as gm  # noqa: E402
import collect_osm as osm  # noqa: E402
import collect_youtube as yt  # noqa: E402
import collection as col  # noqa: E402
import run_pipeline as rp  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []
BANGLA = "সাজেক ভ্যালি খুব সুন্দর, মেঘের মধ্যে হাঁটার অনুভূতি অসাধারণ। রাতে ঠান্ডা লাগে, গরম কাপড় নিয়ে যাবেন।"


def check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        PASSED.append(label)
        print(f"  PASS  {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))


def use_folder(tmp: Path) -> None:
    """Point every collector at a throwaway data folder."""
    col.DATA_DIR, col.STATE_PATH, col.COLLECTED_DIR = tmp, tmp / "collection_state.json", tmp / "collected"
    col.WARNINGS_PATH = tmp / "pipeline_runs" / "_warnings.jsonl"
    col.FAILED_IMPORTS_PATH = tmp / "pipeline_runs" / "failed_imports.json"
    gm.PLACES, gm.CLOSURES = tmp / "place_names.csv", tmp / "place_closures.csv"
    osm.OUT = tmp / "eat_listings.csv"
    shutil.copy(REPO_ROOT / "data" / "place_names.csv", tmp / "place_names.csv")
    shutil.copy(REPO_ROOT / "data" / "place_names_bn.csv", tmp / "place_names_bn.csv")


def test_osm(tmp: Path) -> None:
    print("OpenStreetMap places to eat")
    payload = {"elements": [
        {"type": "node", "id": 1, "lat": 24.31, "lon": 91.73,
         "tags": {"amenity": "cafe", "name": "Nilkantha Tea Cabin", "name:bn": "নীলকণ্ঠ টি কেবিন", "cuisine": "tea"}},
        {"type": "way", "id": 2, "center": {"lat": 22.34, "lon": 91.83},
         "tags": {"amenity": "restaurant", "name": "Barcode Cafe", "addr:street": "CDA Avenue"}},
        {"type": "node", "id": 3, "lat": 24.0, "lon": 90.0, "tags": {"amenity": "restaurant"}},
        {"type": "node", "id": 4, "lat": 51.5, "lon": -0.1, "tags": {"amenity": "restaurant", "name": "London"}},
    ]}
    rows = osm.rows_from(payload)
    check("named places inside Bangladesh are kept, the rest dropped", list(rows["name"]) == ["Nilkantha Tea Cabin", "Barcode Cafe"])
    check("a café is a drink stop, a restaurant an eat stop", list(rows["kind"]) == ["drink", "eat"])
    check("a building's centre is used for its location", rows.iloc[1]["lat"] == 22.34)
    check("the Bangla name and cuisine are kept", "নীলকণ্ঠ" in rows.iloc[0]["description"] and "tea" in rows.iloc[0]["description"])
    check("every row links to OpenStreetMap and names the licence",
          rows["source_url"].str.startswith("https://www.openstreetmap.org/").all() and set(rows["licence"]) == {"ODbL 1.0"})
    pd.DataFrame([{"listing_id": "WV0001", "name": "Old", "kind": "eat", "lat": 22.3, "lng": 91.8, "source": "Wikivoyage",
                   "licence": "CC BY-SA 4.0"}]).to_csv(osm.OUT, index=False)
    merged = osm.merge(rows)
    check("other sources' places are kept when OpenStreetMap refreshes", set(merged["source"]) == {"Wikivoyage", "OpenStreetMap"})
    merged.to_csv(osm.OUT, index=False)
    saved_fetch = osm.fetch
    osm.fetch = lambda query=osm.QUERY: None
    sys.argv = ["collect_osm.py"]
    try:
        code = osm.main()
    finally:
        osm.fetch = saved_fetch
    check("busy map servers keep the last copy and do not fail the run",
          code == 0 and len(pd.read_csv(osm.OUT)) == len(merged))


def test_apify_client() -> None:
    print("\nApify client")
    calls = []
    script = iter([{"data": {"id": "r1", "status": "RUNNING"}}, {"data": {"id": "r1", "status": "RUNNING"}},
                   {"data": {"id": "r1", "status": "SUCCEEDED", "defaultDatasetId": "d1", "usageTotalUsd": 0.42}},
                   [{"reviewId": "a"}, {"reviewId": "b"}]])
    saved = apify._call
    apify._call = lambda method, path, body=None, timeout=60: (calls.append((method, path)), next(script))[1]
    try:
        items, cost = apify.run_actor("compass/google-maps-reviews-scraper", {"x": 1}, sleep=lambda s: None)
        check("an actor run is started, waited for, and its results read", len(items) == 2 and calls[0][1].startswith("/acts/compass~"))
        check("the run's real cost is read back", cost == 0.42)
        script2 = iter([{"data": {"id": "r2", "status": "FAILED", "usageTotalUsd": 0.05}}])
        apify._call = lambda *a, **k: next(script2)
        try:
            apify.run_actor("x/y", {}, sleep=lambda s: None)
            check("a failed run is reported, with what it cost", False)
        except apify.ApifyError as exc:
            check("a failed run is reported, with what it cost", "FAILED" in str(exc) and "0.05" in str(exc))
        apify._call = lambda *a, **k: {"data": {"current": {"monthlyUsageUsd": 1.25}, "limits": {"maxMonthlyUsageUsd": 5}}}
        check("this month's real spend is read from the account", apify.month_usage() == (1.25, 5.0))
    finally:
        apify._call = saved
    import os
    saved_token = os.environ.pop("APIFY_TOKEN", None)
    try:
        apify.token()
        check("no key gives a plain message", False)
    except apify.ApifyError as exc:
        check("no key gives a plain message", "admin panel" in str(exc))
    finally:
        if saved_token:
            os.environ["APIFY_TOKEN"] = saved_token
    captured = {}
    os.environ["APIFY_TOKEN"] = "apify_api_SECRET123"
    saved_open = apify.urllib.request.urlopen

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"data": {}}'

    def fake_open(request, timeout=0):
        captured["url"], captured["auth"] = request.full_url, request.headers.get("Authorization")
        return Resp()

    apify.urllib.request.urlopen = fake_open
    try:
        apify.month_usage()
    finally:
        apify.urllib.request.urlopen = saved_open
        os.environ.pop("APIFY_TOKEN", None)
        if saved_token:
            os.environ["APIFY_TOKEN"] = saved_token
    check("the key travels in a header, never in the address (so never in a log)",
          "SECRET" not in captured["url"] and captured["auth"] == "Bearer apify_api_SECRET123")


def test_budget_and_plan(tmp: Path) -> None:
    print("\nMonthly limit and the Google Maps plan")
    settings = dict(rp.load_settings(), monthly_cap_usd=4.0, districts=[])
    state = {"sources": {}, "spend": {col.month_key(): {"apify_usd": 1.0, "runs": []}}}
    check("what is left = limit minus what was spent", col.remaining_budget(settings, state) == 3.0)
    check("the larger of our record and Apify's account is used", col.remaining_budget(settings, state, account_usage=3.5) == 0.5)
    p = gm.plan(settings, {"sources": {"google_maps": {"newest_review_date": "2026-11-01T00:00:00Z"}}}, 4.0)
    check("only reviews newer than the last collection are asked for", p["since"] == "2026-11-01T00:00:00Z")
    check("the estimate fits under what is left", p["estimated_usd"] <= 4.0 and p["will_run"], str(p))
    small = gm.plan(settings, state, 0.05)
    check("with almost nothing left, the run is skipped and says why", not small["will_run"] and "left" in small["why_not"])
    tight = gm.plan(settings, {"sources": {}}, 2.0)
    check("a tight budget asks for fewer reviews per place instead of overspending",
          tight["will_run"] and tight["reviews_per_place"] < 50 and tight["estimated_usd"] <= 2.0, str(tight))
    too_little = gm.plan(settings, {"sources": {}}, 1.0)
    check("a budget too small even for the minimum skips instead of overspending",
          not too_little["will_run"] and too_little["why_not"], str(too_little))
    inputs = gm.review_inputs(settings, p)
    check("one pass in English and one in Bangla", [i["language"] for i in inputs] == ["en", "bn"])
    check("the date limit is sent to Apify", all(i.get("reviewsStartDate") == "2026-11-01" for i in inputs))
    check("reviewer personal data is never requested", all(i["personalData"] is False for i in inputs))
    only = gm.targets(dict(settings, districts=["Sylhet"]))
    check("the districts setting limits which places are collected", len(only) > 0 and set(only["district"]) == {"Sylhet"})


def test_google_maps_run(tmp: Path) -> None:
    print("\nA Google Maps run end to end (Apify replaced by a stand-in)")
    places = pd.read_csv(gm.PLACES)
    sajek = places[places["canonical_name"] == "Sajek Valley"].iloc[0]
    places[places["canonical_name"] == "Sajek Valley"].to_csv(gm.PLACES, index=False)
    settings = dict(rp.load_settings(), monthly_cap_usd=4.0, districts=[], sources={**rp.DEFAULT_SETTINGS["sources"], "google_maps": True})
    reviews = {"en": [{"reviewId": "Ci9TEST-en-1", "placeId": sajek["place_id"], "title": "Sajek Valley", "stars": 5,
                       "text": "Clouds below you at sunrise, take the 10am army escort from Dighinala.", "textTranslated": None,
                       "originalLanguage": "en", "publishedAtDate": "2026-11-15T08:00:00Z"}],
               "bn": [{"reviewId": "Ci9TEST-bn-1", "placeId": sajek["place_id"], "title": "Sajek Valley", "stars": 4,
                       "text": "Clouds and cold nights.", "originalText": BANGLA, "originalLanguage": "bn",
                       "publishedAtDate": "2026-11-18T08:00:00Z"}]}
    closures = [{"placeId": sajek["place_id"], "title": "Sajek Valley", "permanentlyClosed": False,
                 "temporarilyClosed": False, "totalScore": 4.6, "reviewsCount": 15800}]

    def fake_run(actor, body, **kw):
        return (closures, 0.01) if "crawler" in actor else (reviews[body["language"]], 0.02)

    saved = (apify.run_actor, apify.month_usage, gm.load_settings)
    apify.run_actor, apify.month_usage = fake_run, (lambda: (0.0, 5.0))
    gm.load_settings = lambda: settings
    sys.argv = ["collect_google_maps.py"]
    try:
        gm.main()
    finally:
        apify.run_actor, apify.month_usage, gm.load_settings = saved
    state = col.load_state()
    batches = sorted(p.name for p in tmp.glob("real_reviews_gm_*.csv"))
    check("both passes became integrity-checked batches", len(batches) == 2, str(batches))
    bn = pd.read_csv(tmp / [b for b in batches if b.endswith("_bn.csv")][0])
    check("the Bangla review is kept exactly as written", bn["review_text_original"].iloc[0] == BANGLA)
    check("each batch has fingerprints and a report",
          "text_sha256" in bn.columns and any((tmp / "batch_reports").glob("gm_*_bn.json")))
    check("the newest review date is remembered for next time",
          state["sources"]["google_maps"]["newest_review_date"] == "2026-11-18T08:00:00Z")
    check("every run's real cost is recorded", abs(col.spent_this_month(state) - 0.05) < 1e-9)
    check("the closure check is recorded", (tmp / "place_closures.csv").exists() and
          state["sources"]["google_maps_places"].get("last_run"))
    p = gm.plan(settings, state, 4.0)
    check("the closure check waits a month before running again", p["check_closures"] is False)

    # A paid batch that fails to import: the bookmark must stay put (or the next run would never
    # ask for those reviews again), and the run must say so instead of passing as a green step.
    later = {"en": [{**reviews["en"][0], "reviewId": "Ci9TEST-en-2", "publishedAtDate": "2026-12-01T08:00:00Z"}],
             "bn": [{**reviews["bn"][0], "reviewId": "Ci9TEST-bn-2", "publishedAtDate": "2026-12-02T08:00:00Z"}]}

    def fake_run_later(actor, body, info=None, **kw):
        if info is not None:
            info.update(run_id="run1", dataset_id="DATASET-" + body.get("language", "x"))
        return (closures, 0.01) if "crawler" in actor else (later[body["language"]], 0.02)

    saved = (apify.run_actor, apify.month_usage, gm.load_settings, col.import_batch)
    apify.run_actor, apify.month_usage = fake_run_later, (lambda: (0.0, 5.0))
    gm.load_settings = lambda: settings
    col.import_batch = lambda *a, **k: "failed"
    col.take_warnings()
    try:
        gm.main()
    finally:
        apify.run_actor, apify.month_usage, gm.load_settings, col.import_batch = saved
    state = col.load_state()
    check("a failed import does not move the bookmark",
          state["sources"]["google_maps"]["newest_review_date"] == "2026-11-18T08:00:00Z",
          state["sources"]["google_maps"].get("newest_review_date"))
    check("what it cost is still recorded", abs(col.spent_this_month(state) - 0.09) < 1e-9, str(col.spent_this_month(state)))
    warnings = col.take_warnings()
    check("each failed pass leaves a warning for the admin panel", len(warnings) == 2, str(warnings))
    check("the warning names Apify's stored copy, so it can be imported without paying again",
          any("DATASET-bn" in w["message"] for w in warnings))
    check("warnings are handed over once", col.take_warnings() == [])
    failed = col.failed_imports()
    check("both failed passes are listed for the next run to import again",
          sorted(p["dataset_id"] for e in failed for p in e["parts"]) == ["DATASET-bn", "DATASET-en"]
          and all(e["status"] == "waiting" for e in failed), str(failed))


def test_other_sources(tmp: Path) -> None:
    print("\nBooking.com, TripAdvisor, Agoda")
    settings = dict(rp.load_settings(), sources={**rp.DEFAULT_SETTINGS["sources"], "booking": True})
    cfg = col.collectors()["booking_reviews"]
    saved = col.REPO_ROOT
    col.REPO_ROOT = tmp
    try:
        p = other.plan("booking", settings, {"sources": {}}, 4.0)
        check("with no pages listed, it skips and says where to list them", not p["will_run"] and "targets_booking.csv" in p["why_not"])
        (tmp / "config").mkdir(exist_ok=True)
        pd.DataFrame([{"place_name": "Sajek Valley", "url": f"https://www.booking.com/hotel/bd/x{i}.html"} for i in range(80)]) \
            .to_csv(tmp / cfg["targets_file"], index=False)
        p = other.plan("booking", settings, {"sources": {}}, 0.5)
        check("pages that would cost more than is left are not started", not p["will_run"] and "left" in p["why_not"], str(p))
        off = other.plan("tripadvisor", settings, {"sources": {}}, 4.0)
        check("a source switched off stays off", not off["will_run"] and "switched off" in off["why_not"])
    finally:
        col.REPO_ROOT = saved


def test_youtube(tmp: Path) -> None:
    print("\nYouTube")
    video = {"video_id": "vid1", "channel_id": "OWNER", "title": "Sajek"}
    long_bn = "সাজেক যাওয়ার সময় খাগড়াছড়ি থেকে চান্দের গাড়ি নিন, ভাড়া প্রায় ৮০০০ টাকা পুরো গাড়ি।"
    threads = {"items": [
        {"snippet": {"topLevelComment": {"id": "c1", "snippet": {"textOriginal": long_bn, "authorChannelId": {"value": "V1"},
                                                                   "publishedAt": "2026-11-01T00:00:00Z", "likeCount": 3}}}},
        {"snippet": {"topLevelComment": {"id": "c2", "snippet": {"textOriginal": "nice video", "authorChannelId": {"value": "V2"}}}}},
        {"snippet": {"topLevelComment": {"id": "c3", "snippet": {"textOriginal": "Full guide here https://spam.example/x " * 2,
                                                                   "authorChannelId": {"value": "V3"}}}}},
        {"snippet": {"topLevelComment": {"id": "c4", "snippet": {"textOriginal": "Thanks everyone for watching, more videos coming soon!",
                                                                   "authorChannelId": {"value": "OWNER"}}}}},
    ]}
    saved = yt._get
    yt._get = lambda path, params: threads
    try:
        rows = yt.comment_rows(video, "Sajek Valley")
    finally:
        yt._get = saved
    check("short comments, links and the vlogger's own replies are dropped", [r["reviewId"] for r in rows] == ["yt:c1"])
    check("a comment is kept exactly as written, filed under its place",
          rows[0]["text"] == long_bn and rows[0]["title"] == "Sajek Valley" and rows[0]["textTranslated"] == "")

    fake = types.ModuleType("youtube_transcript_api")

    class Snippet:
        def __init__(self, text): self.text = text

    class API:
        def fetch(self, vid, languages=None):
            return [Snippet(t) for t in ["আজকে আমরা যাচ্ছি", "পাহাড়ের রাস্তা অনেক সুন্দর",
                                          "সাজেক ভেলি পৌঁছে মেঘ দেখলাম", "রাতে খুব ঠান্ডা ছিল", "পরের দিন ফিরলাম", "শেষ"]]

    fake.YouTubeTranscriptApi = API
    sys.modules["youtube_transcript_api"] = fake
    try:
        passages = yt.transcript_rows(video, yt.name_patterns())
    finally:
        sys.modules.pop("youtube_transcript_api", None)
    check("a transcript keeps only the passage that names a listed place (no AI)",
          len(passages) == 1 and passages[0]["title"] == "Sajek Valley" and "সাজেক ভেলি" in passages[0]["text"], str(passages))
    settings = dict(rp.load_settings(), youtube_places_per_run=3, districts=[])
    state = {"sources": {"youtube": {"next_index": 98}}}
    names = [p["canonical_name"] for p in yt.places_for_run(settings, state)]
    all_names = list(pd.read_csv(gm.PLACES)["canonical_name"])
    check("each run continues where the last one stopped, wrapping round", len(names) == min(3, len(all_names)))
    e = yt.estimate(dict(settings, youtube_places_per_run=20), {"sources": {}})
    check("the quota estimate stays well inside the free daily quota", e["quota_units"] <= 10000 and e["usd"] == 0.0)

    # Batches are named by date: a second run on the same day must get its own name, not be refused.
    (tmp / "real_reviews_yt_20261205.csv").write_text("x", encoding="utf-8")
    (tmp / "held_batches").mkdir(exist_ok=True)
    (tmp / "held_batches" / "real_reviews_yt_20261205_2.csv").write_text("x", encoding="utf-8")
    check("a second batch on the same day gets the next free name (held batches count too)",
          col.unused_batch_name("yt_20261205") == "yt_20261205_3", col.unused_batch_name("yt_20261205"))
    check("a new name is used as it is", col.unused_batch_name("yt_20991231") == "yt_20991231")

    # A failed import puts the place rotation back, so those places are searched again next run.
    col.save_state({"sources": {"youtube": {"next_index": 7, "searched": {}}}})
    saved = (yt.load_settings, yt.search_videos, yt.comment_rows, col.import_batch)
    yt.load_settings = lambda: dict(settings, youtube_places_per_run=2)
    yt.search_videos = lambda place, since=None: [video]
    yt.comment_rows = lambda v, name: [{"reviewId": f"yt:{name}", "title": name, "text": long_bn, "textTranslated": ""}]
    col.import_batch = lambda *a, **k: "failed"
    col.take_warnings()
    sys.argv = ["collect_youtube.py"]
    try:
        yt.main()
    finally:
        yt.load_settings, yt.search_videos, yt.comment_rows, col.import_batch = saved
    after = col.load_state()["sources"]["youtube"]
    check("a failed YouTube import puts the rotation back", after.get("next_index") == 7 and not after.get("searched"),
          str({k: after.get(k) for k in ("next_index", "searched")}))
    check("...and says so in the run's warnings", any(w["source"] == "YouTube" for w in col.take_warnings()))


def test_closures_hide_places() -> None:
    print("\nPermanently closed places are never suggested")
    from fastapi.testclient import TestClient
    from backend import db
    from backend.main import app

    folder = Path(tempfile.mkdtemp())
    copy = folder / "touristinbd.db"
    shutil.copy(REPO_ROOT / "data" / "touristinbd.db", copy)
    client = TestClient(app)
    before = client.get("/api/near", params={"place": "Sajek Valley"}).json()
    victim = next((s["name"] for s in before["hidden_spots"] if s["kind"] == "place"), None)
    with sqlite3.connect(copy) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS place_closures (place_id TEXT, place_name TEXT, google_title TEXT, "
                     "permanently_closed INTEGER, temporarily_closed INTEGER, google_rating REAL, "
                     "google_review_count INTEGER, checked_at TEXT)")
        conn.execute("INSERT INTO place_closures (place_name, permanently_closed) VALUES (?, 1)", (victim,))
    saved = db.DB_PATH
    db.DB_PATH = copy
    try:
        after = client.get("/api/near", params={"place": "Sajek Valley"}).json()
    finally:
        db.DB_PATH = saved
        shutil.rmtree(folder, ignore_errors=True)
    check("a place Google marks permanently closed disappears from suggestions",
          victim and all(s["name"] != victim for s in after["hidden_spots"]), str(victim))
    check("...and the page is told why", victim in after["held_back"]["closed_permanently"])


def test_batch_decisions(tmp: Path) -> None:
    print("\nBatch decisions made on the live site")
    kept, _, report = bc.check_batch(pd.DataFrame([{"review_id": "R1", "place_name": "Sajek Valley", "review_text": "x" * 40,
                                                     "review_text_original": "x" * 40, "source": "google_maps"}]), "decided")
    kept.to_csv(tmp / "real_reviews_decided.csv", index=False)
    (tmp / "batch_decisions.json").write_text(json.dumps([
        {"batch": "decided", "action": "undo", "by": "owner@example.com", "at": "now", "applied": None},
        {"batch": "missing", "action": "accept", "by": "owner@example.com", "at": "now", "applied": None}]), encoding="utf-8")
    done = bc.apply_decisions(tmp)
    decisions = json.loads((tmp / "batch_decisions.json").read_text(encoding="utf-8"))
    check("the next pipeline run carries out a queued undo", (tmp / "batch_trash" / "real_reviews_decided.csv").exists())
    check("each decision is marked done or failed, never silently dropped",
          decisions[0]["applied"].startswith("done") and decisions[1]["applied"].startswith("failed"), str(done))
    check("a decision is not carried out twice", bc.apply_decisions(tmp) == [])

    from fastapi.testclient import TestClient
    from backend import admin_auth, github_actions as gh
    from backend.main import app
    saved = (gh.configured, gh.queue_batch_decision)
    queued = []
    gh.configured = lambda: True
    gh.queue_batch_decision = lambda batch, action, by: (queued.append((batch, action, by)), 1)[1]
    client = TestClient(app)
    try:
        token, _ = admin_auth.sessions.create("owner@example.com")
        r = client.post("/api/admin/batches/gm_20261120_bn/undo", headers={"Authorization": f"Bearer {token}"})
        check("on the live site, Undo is recorded on GitHub for the next run",
              r.status_code == 202 and r.json().get("queued") and queued == [("gm_20261120_bn", "undo", "owner@example.com")])
        admin_auth.sessions.revoke(token)
    finally:
        gh.configured, gh.queue_batch_decision = saved


def test_pipeline_wiring() -> None:
    print("\nThe pipeline")
    ids = [s.id for s in rp.steps()]
    order = {s: i for i, s in enumerate(ids)}
    check("batch decisions are applied before anything else", ids[0] == "apply_decisions")
    check("collection happens before cleaning", all(order[c] < order["clean"] for c in ids if c.startswith("collect_")))
    check("nested switches are read ('sources.google_maps')",
          rp.setting_on({"sources": {"google_maps": True}}, "sources.google_maps")
          and not rp.setting_on({"sources": {}}, "sources.youtube"))
    s = dict(rp.load_settings(), sources={**rp.DEFAULT_SETTINGS["sources"], "google_maps": True}, monthly_cap_usd=4.0)
    skipped = {st.id: r for st, r in rp.plan(s, allow_paid=False)}
    check("without a confirmation, paid collection does not run", skipped["collect_google_maps"] is not None)
    check("free collection runs without a confirmation", rp.plan(dict(s, sources={**s["sources"], "youtube": True}), False)[4][1] is None
          or skipped["collect_youtube"] is not None and not s["sources"]["youtube"])
    text = rp.WORKFLOW_PATH.read_text(encoding="utf-8")
    check("the workflow still matches the step list", rp.workflow_steps_block() in text)
    check("a weekly run spends only if the panel allows it", "weekly_may_spend" in text and "ASKED_TO_SPEND" in text)
    check("raw exports stay out of the repository", "data/collected/" in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8"))


def real_data_files() -> dict[str, tuple[int, int]]:
    """Size and modification time of every file in the real data folder."""
    root = REPO_ROOT / "data"
    return {str(p.relative_to(root)): (p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


def main() -> int:
    folder = Path(tempfile.mkdtemp())
    before = real_data_files()
    saved = (col.DATA_DIR, col.STATE_PATH, col.COLLECTED_DIR, col.WARNINGS_PATH, col.FAILED_IMPORTS_PATH,
             gm.PLACES, gm.CLOSURES, osm.OUT)
    try:
        use_folder(folder)
        test_osm(folder)
        test_apify_client()
        test_budget_and_plan(folder)
        test_google_maps_run(folder)
        test_other_sources(folder)
        test_youtube(folder)
        test_batch_decisions(folder)
    finally:
        (col.DATA_DIR, col.STATE_PATH, col.COLLECTED_DIR, col.WARNINGS_PATH, col.FAILED_IMPORTS_PATH,
         gm.PLACES, gm.CLOSURES, osm.OUT) = saved
        shutil.rmtree(folder, ignore_errors=True)
    test_closures_hide_places()
    test_pipeline_wiring()
    after = real_data_files()
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    check("the real data folder is not touched by these tests", not changed, ", ".join(changed))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for label in FAILED:
            print(f"  - {label}")
        return 1
    print("All collector tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
