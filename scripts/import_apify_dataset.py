"""
Import the stored results of an Apify run that already finished, without collecting again.

Apify keeps every run's results for 7 days. When a collected batch fails to import (the run's
warning in the admin panel says so), fix the cause, then bring the reviews in from Apify's copy:
this reads the stored dataset only, so nothing is scraped and nothing new is paid for.

    .venv/bin/python scripts/import_apify_dataset.py --list                       # recent runs, newest first
    .venv/bin/python scripts/import_apify_dataset.py --dataset <id> --lang en      # one Google Maps pass
    .venv/bin/python scripts/import_apify_dataset.py --file saved.json --lang bn   # an export saved by hand

Needs APIFY_TOKEN (in .env when run on a computer). Every batch goes through add_reviews.py's
integrity checks, exactly like a collector's. For Google Maps, a successful import also moves the
"newest review" bookmark, so the next run asks only for newer reviews.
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


def recent_runs(actor: str, limit: int = 10) -> list[dict]:
    data = (apify._call("GET", f"/acts/{actor.replace('/', '~')}/runs?desc=true&limit={limit}") or {}).get("data") or {}
    return [{"started": r.get("startedAt"), "status": r.get("status"), "dataset": r.get("defaultDatasetId"),
             "usd": round(float(r.get("usageTotalUsd") or 0), 3)} for r in data.get("items", [])]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help="show recent Google Maps review runs and their datasets")
    parser.add_argument("--dataset", help="the Apify dataset id of the run to import")
    parser.add_argument("--file", type=Path, help="a JSON export saved from the Apify console instead")
    parser.add_argument("--lang", choices=["en", "bn"], help="which pass it was (names the batch)")
    parser.add_argument("--date", help="the collection date for the batch name, YYYYMMDD (default: today)")
    args = parser.parse_args()
    _load_env()
    actor = col.collectors()["google_maps_reviews"]["actor"]

    if args.list:
        for run in recent_runs(actor):
            print(f"{run['started']}  {run['status']:10}  ${run['usd']:<6}  dataset {run['dataset']}")
        return 0
    if not (args.dataset or args.file) or not args.lang:
        parser.error("give --dataset (or --file) and --lang, or --list")

    items = json.loads(args.file.read_text(encoding="utf-8")) if args.file else apify.dataset_items(args.dataset)
    print(f"{len(items)} reviews in the stored results")
    if not items:
        return 0
    stamp = args.date or col.now_iso()[:10].replace("-", "")
    col.COLLECTED_DIR.mkdir(parents=True, exist_ok=True)
    export = col.COLLECTED_DIR / f"google_maps_{stamp}_{args.lang}.json.csv"
    pd.json_normalize(items, sep="/").to_csv(export, index=False, encoding="utf-8")
    outcome = col.import_batch(export, "google_maps", f"gm_{stamp}_{args.lang}")
    print(f"import: {outcome}")
    if outcome not in ("added", "nothing new", "held"):
        return 1
    dates = [i.get("publishedAtDate") for i in items if i.get("publishedAtDate")]
    if dates:
        state = col.load_state()
        gm = col.source_state(state, "google_maps")
        gm["newest_review_date"] = max(d for d in (gm.get("newest_review_date"), *dates) if d)
        col.save_state(state)
        print(f"newest review now {gm['newest_review_date'][:10]}")
    return 0


def _load_env() -> None:
    """The keys in .env, as the server reads them (this script is run by hand on a computer)."""
    import os
    path = col.REPO_ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and key.strip() and not key.startswith("#") and key.strip() not in os.environ:
            os.environ[key.strip()] = value.strip().strip("\"'")


if __name__ == "__main__":
    sys.exit(main())
