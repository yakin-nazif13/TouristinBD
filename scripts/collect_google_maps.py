"""
New Google Maps reviews of the listed places, through Apify, and a monthly
check of which places Google now marks closed.

    .venv/bin/python scripts/collect_google_maps.py --estimate   # what it would cost, nothing started
    .venv/bin/python scripts/collect_google_maps.py --dry-run    # the exact Apify inputs, nothing started
    .venv/bin/python scripts/collect_google_maps.py              # collect (needs APIFY_TOKEN)

Only reviews newer than the last collection are asked for (the date is kept in
data/collection_state.json), so a run in 2030 picks up 2026-2030 and nothing it
already has. Two passes per run: English, and Bangla ("bn"), which is the one
that returns Bangla and Banglish exactly as written.

Money: before starting, this month's real Apify spend is read from the account
and compared with the limit set in the admin panel. If the estimate does not
fit, fewer reviews per place are asked for; if almost nothing is left, the run
is skipped and says so. Every run's real cost is read back and recorded.

Each export goes through add_reviews.py, so it is integrity-checked, can be
held for a person, and can be undone like any other batch.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apify  # noqa: E402
import collection as col  # noqa: E402
from run_pipeline import load_settings  # noqa: E402

PLACES = col.DATA_DIR / "place_names.csv"
CLOSURES = col.DATA_DIR / "place_closures.csv"
MIN_WORTH_USD = 0.10          # below this, a run is not worth starting


def targets(settings: dict) -> pd.DataFrame:
    places = pd.read_csv(PLACES)
    places = places[places["place_id"].notna()]
    districts = {d.strip().lower() for d in settings.get("districts") or [] if d.strip()}
    if districts:
        places = places[places["district"].str.lower().isin(districts)]
    return places


def newest_in_corpus() -> str | None:
    """Before the first automated run: start after the newest Google Maps review already collected."""
    path = col.DATA_DIR / "processed_reviews.csv"
    if not path.exists():
        return None
    frame = pd.read_csv(path, usecols=["source", "review_date"])
    dates = frame.loc[frame["source"] == "google_maps", "review_date"].dropna()
    return str(dates.max()) if len(dates) else None


def plan(settings: dict, state: dict, remaining: float) -> dict:
    """What a run would ask for and roughly cost, fitted under the remaining budget."""
    cfg = col.collectors()
    rev, plc = cfg["google_maps_reviews"], cfg["google_maps_places"]
    places = targets(settings)
    n = len(places)
    since = col.source_state(state, "google_maps").get("newest_review_date") or newest_in_corpus()
    per_place = int(rev["max_reviews_per_place"])
    passes = len(rev["languages"])
    places_due = (col.days_since(col.source_state(state, "google_maps_places").get("last_run")) or 10**6) >= plc["every_days"]
    places_cost = n * plc["usd_per_1000_places"] / 1000 if places_due else 0.0

    def reviews_cost(k: int) -> float:
        return n * passes * k * rev["usd_per_1000_reviews"] / 1000

    budget_for_reviews = max(remaining - places_cost, 0.0)
    while per_place > 5 and reviews_cost(per_place) > budget_for_reviews:
        per_place = int(per_place * 0.7)
    cost = reviews_cost(per_place) + places_cost
    fits = cost <= remaining and remaining >= MIN_WORTH_USD and n > 0
    return {"places": n, "since": since, "reviews_per_place": per_place, "passes": rev["languages"],
            "check_closures": places_due, "estimated_usd": round(cost, 2), "remaining_usd": round(remaining, 2),
            "will_run": fits,
            "why_not": None if fits else ("no places to collect" if n == 0 else
                                          f"only ${remaining:.2f} of this month's limit is left")}


def review_inputs(settings: dict, p: dict) -> list[dict]:
    rev = col.collectors()["google_maps_reviews"]
    ids = list(targets(settings)["place_id"])
    inputs = []
    for lang in rev["languages"]:
        body = {**rev["input"], "placeIds": ids, "maxReviews": p["reviews_per_place"], "language": lang}
        if p["since"]:
            body[rev["since_field"]] = p["since"][:10]
        inputs.append(body)
    return inputs


def places_input(settings: dict) -> dict:
    plc = col.collectors()["google_maps_places"]
    urls = list(targets(settings)["google_maps_url"].dropna())
    return {**plc["input"], "startUrls": [{"url": u} for u in urls]}


def write_closures(items: list[dict]) -> int:
    rows = [{"place_id": i.get("placeId"), "google_title": i.get("title"),
             "permanently_closed": bool(i.get("permanentlyClosed")), "temporarily_closed": bool(i.get("temporarilyClosed")),
             "google_rating": i.get("totalScore"), "google_review_count": i.get("reviewsCount"),
             "checked_at": col.now_iso()} for i in items if i.get("placeId")]
    if not rows:
        return 0
    frame = pd.DataFrame(rows)
    names = pd.read_csv(PLACES)[["place_id", "canonical_name"]].rename(columns={"canonical_name": "place_name"})
    frame = frame.merge(names, on="place_id", how="left")
    frame.to_csv(CLOSURES, index=False, encoding="utf-8")
    return int(frame["permanently_closed"].sum())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--estimate", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    settings, state = load_settings(), col.load_state()
    if not settings.get("sources", {}).get("google_maps"):
        print("Google Maps collection is switched off in the admin panel.")
        return 0

    account_used = None
    if not (args.estimate or args.dry_run):
        try:
            account_used, _ = apify.month_usage()
        except apify.ApifyError as exc:
            print(f"Skipped: {exc}")
            return 0
    p = plan(settings, state, col.remaining_budget(settings, state, account_used))
    if args.estimate:
        print(json.dumps(p, indent=2))
        return 0
    if args.dry_run:
        print(json.dumps({"plan": p, "review_inputs": review_inputs(settings, p),
                          "closure_check_input": places_input(settings) if p["check_closures"] else None}, indent=2)[:4000])
        return 0
    if not p["will_run"]:
        print(f"Skipped: {p['why_not']}.")
        return 0

    cfg = col.collectors()
    col.COLLECTED_DIR.mkdir(parents=True, exist_ok=True)
    stamp = col.now_iso()[:10].replace("-", "")
    newest = p["since"]
    outcomes = []
    for body in review_inputs(settings, p):
        lang = body["language"]
        print(f"Collecting Google Maps reviews ({lang}) for {p['places']} places, up to {p['reviews_per_place']} each"
              + (f", newer than {p['since'][:10]}" if p["since"] else ""))
        info: dict = {}
        try:
            items, cost = apify.run_actor(cfg["google_maps_reviews"]["actor"], body, info=info)
        except apify.ApifyError as exc:
            print(f"  stopped: {exc}")
            outcomes.append(f"{lang}: stopped")
            continue
        col.record_spend(state, cost, f"google_maps_reviews {lang}")
        print(f"  {len(items)} reviews, cost ${cost:.2f}")
        if not items:
            outcomes.append(f"{lang}: nothing new")
            continue
        export = col.COLLECTED_DIR / f"google_maps_{stamp}_{lang}.json.csv"
        pd.json_normalize(items, sep="/").to_csv(export, index=False, encoding="utf-8")
        outcome = col.import_batch(export, "google_maps", f"gm_{stamp}_{lang}")
        outcomes.append(f"{lang}: {outcome}")
        if outcome in ("added", "nothing new", "held"):
            # Only reviews that reached the dataset (or wait in the panel) move the bookmark;
            # otherwise the next run would never ask for them again.
            dates = [i.get("publishedAtDate") for i in items if i.get("publishedAtDate")]
            if dates:
                newest = max([d for d in (newest, *dates) if d])
        else:
            entry = col.record_failed_import("google_maps", "Google Maps", f"gm_{stamp}_{lang}",
                                             [{"dataset_id": info.get("dataset_id")}], len(items), cost, outcome,
                                             {"lang": lang, "stamp": stamp})
            col.warn("Google Maps", f"{len(items)} {lang} reviews were collected (${cost:.2f}) but the import "
                     f"{outcome}, so none were added. The bookmark was not moved. "
                     + ("The next pipeline run imports them again from Apify's stored copy (free; Apify keeps "
                        f"them for 7 days, dataset {info.get('dataset_id')})." if entry["status"] == "waiting" else
                        "Apify did not say where it stored them, so they cannot be imported again automatically."))

    if p["check_closures"]:
        print(f"Checking which of the {p['places']} places Google marks closed")
        try:
            items, cost = apify.run_actor(cfg["google_maps_places"]["actor"], places_input(settings))
            col.record_spend(state, cost, "google_maps_places")
            closed = write_closures(items)
            col.source_state(state, "google_maps_places")["last_run"] = col.now_iso()
            print(f"  {closed} permanently closed, cost ${cost:.2f}")
        except apify.ApifyError as exc:
            print(f"  closure check stopped: {exc}")

    gm = col.source_state(state, "google_maps")
    gm["last_run"] = col.now_iso()
    if newest:
        gm["newest_review_date"] = newest
    col.save_state(state)
    print("Google Maps: " + "; ".join(outcomes) + f". Spent this month: ${col.spent_this_month(state):.2f}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
