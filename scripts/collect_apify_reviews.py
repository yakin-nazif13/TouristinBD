"""
Reviews from Booking.com, TripAdvisor or Agoda, through the Apify actor named in
config/collectors.json, for the pages listed in that source's targets file.

    .venv/bin/python scripts/collect_apify_reviews.py booking --estimate
    .venv/bin/python scripts/collect_apify_reviews.py tripadvisor
    .venv/bin/python scripts/collect_apify_reviews.py agoda

A targets file (e.g. config/targets_booking.csv) has two columns, place_name and
url: the hotel or attraction page, and the place it belongs to on this site. One
Apify run per page, so every review is filed under the right place.

Runs only if the source is switched on in the admin panel and the estimate fits
under what is left of this month's limit. Every export goes through
add_reviews.py (integrity checks; ratings out of 10 are converted to 5).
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

SOURCES = {"booking": "booking_reviews", "tripadvisor": "tripadvisor_reviews", "agoda": "agoda_reviews"}
SOURCE_NAME = {"booking": "booking.com", "tripadvisor": "tripadvisor", "agoda": "agoda"}


def targets(cfg: dict) -> pd.DataFrame:
    path = col.REPO_ROOT / cfg["targets_file"]
    if not path.exists():
        return pd.DataFrame(columns=["place_name", "url"])
    frame = pd.read_csv(path).dropna(subset=["place_name", "url"])
    return frame[frame["url"].astype(str).str.startswith("http")]


def per_page_reviews(cfg: dict) -> int:
    return int(next((v for k, v in cfg["input"].items() if "max" in k.lower() and isinstance(v, int)), 30))


def plan(source: str, settings: dict, state: dict, remaining: float) -> dict:
    cfg = col.collectors()[SOURCES[source]]
    pages = targets(cfg)
    cost = len(pages) * per_page_reviews(cfg) * cfg["usd_per_1000_reviews"] / 1000
    on = bool(settings.get("sources", {}).get(cfg["setting"]))
    why = None
    if not on:
        why = "switched off in the admin panel"
    elif pages.empty:
        why = f"no pages listed in {cfg['targets_file']}"
    elif cost > remaining:
        why = f"would cost about ${cost:.2f} but only ${remaining:.2f} of this month's limit is left"
    return {"source": source, "pages": len(pages), "estimated_usd": round(cost, 2), "remaining_usd": round(remaining, 2),
            "will_run": why is None, "why_not": why}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", choices=sorted(SOURCES))
    parser.add_argument("--estimate", action="store_true")
    args = parser.parse_args()
    settings, state = load_settings(), col.load_state()
    account_used = None
    if not args.estimate and settings.get("sources", {}).get(col.collectors()[SOURCES[args.source]]["setting"]):
        try:
            account_used, _ = apify.month_usage()
        except apify.ApifyError as exc:
            print(f"Skipped: {exc}")
            return 0
    p = plan(args.source, settings, state, col.remaining_budget(settings, state, account_used))
    if args.estimate:
        print(json.dumps(p, indent=2))
        return 0
    if not p["will_run"]:
        print(f"{args.source}: skipped ({p['why_not']}).")
        return 0

    cfg = col.collectors()[SOURCES[args.source]]
    rows: list[dict] = []
    parts: list[dict] = []    # where Apify stored each page's results, in case the import fails
    spent = 0.0
    for page in targets(cfg).itertuples():
        body = {**cfg["input"], cfg["input_list_field"]: [{"url": page.url}]}
        info: dict = {}
        try:
            items, cost = apify.run_actor(cfg["actor"], body, info=info)
        except apify.ApifyError as exc:
            print(f"  {page.place_name}: stopped ({exc})")
            continue
        col.record_spend(state, cost, f"{args.source} {page.place_name}")
        spent += cost
        parts.append({"dataset_id": info.get("dataset_id"), "title": page.place_name, "url": page.url})
        for item in items:
            rows.append({**item, "title": page.place_name, "url": item.get("url") or page.url})
        print(f"  {page.place_name}: {len(items)} reviews, ${cost:.2f}")
        if col.remaining_budget(settings, state, account_used) <= 0:
            print("  stopping: this month's limit is reached")
            break
    col.source_state(state, args.source)["last_run"] = col.now_iso()
    col.save_state(state)
    if not rows:
        return 0
    col.COLLECTED_DIR.mkdir(parents=True, exist_ok=True)
    stamp = col.now_iso()[:10].replace("-", "")
    export = col.COLLECTED_DIR / f"{args.source}_{stamp}.csv"
    pd.json_normalize(rows, sep="/").to_csv(export, index=False, encoding="utf-8")
    outcome = col.import_batch(export, SOURCE_NAME[args.source], f"{args.source}_{stamp}",
                              rating_scale=float(cfg.get("rating_scale", 5)))
    print("  " + outcome)
    if outcome in ("failed", "rejected"):
        entry = col.record_failed_import(args.source, SOURCE_NAME[args.source], f"{args.source}_{stamp}", parts,
                                         len(rows), spent, outcome,
                                         {"rating_scale": float(cfg.get("rating_scale", 5)), "stamp": stamp})
        col.warn(SOURCE_NAME[args.source], f"{len(rows)} reviews were collected but the import {outcome}, so none "
                 "were added. The reason is in this step's log. "
                 + ("The next pipeline run imports them again from Apify's stored copy (free, within 7 days)."
                    if entry["status"] == "waiting" else "They cannot be imported again automatically."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
