"""
Import the stored results of an Apify run that already finished, without collecting again.

Apify keeps every run's results for 7 days. When a collected batch fails to import (the run's
warning in the admin panel says so), fix the cause, then bring the reviews in from Apify's copy:
this reads the stored dataset only, so nothing is scraped and nothing new is paid for.

    .venv/bin/python scripts/import_apify_dataset.py --list                       # recent runs, newest first
    .venv/bin/python scripts/import_apify_dataset.py --dataset <id> --lang en      # one Google Maps pass
    .venv/bin/python scripts/import_apify_dataset.py --file saved.json --lang bn   # an export saved by hand
    .venv/bin/python scripts/import_apify_dataset.py --retry-failed               # what the pipeline runs

--retry-failed is the pipeline's "Bring in paid batches that failed to import" step: every batch listed in
data/pipeline_runs/failed_imports.json (the collectors add one when an import fails) is read back from Apify and
imported again, up to 3 times while Apify still keeps it. Nothing is scraped and nothing new is paid for.

Needs APIFY_TOKEN (in .env when run on a computer). Every batch goes through add_reviews.py's
integrity checks, exactly like a collector's. For Google Maps, a successful import also moves the
"newest review" bookmark, so the next run asks only for newer reviews.
"""

from __future__ import annotations

import argparse
import json
import os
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


def import_google_maps(items: list[dict], lang: str, stamp: str) -> str:
    """One Google Maps pass into the dataset; a successful import also moves the "newest review" bookmark."""
    col.COLLECTED_DIR.mkdir(parents=True, exist_ok=True)
    export = col.COLLECTED_DIR / f"google_maps_{stamp}_{lang}.json.csv"
    pd.json_normalize(items, sep="/").to_csv(export, index=False, encoding="utf-8")
    outcome = col.import_batch(export, "google_maps", f"gm_{stamp}_{lang}")
    if outcome in ("added", "nothing new", "held"):
        dates = [i.get("publishedAtDate") for i in items if i.get("publishedAtDate")]
        if dates:
            state = col.load_state()
            gm = col.source_state(state, "google_maps")
            gm["newest_review_date"] = max(d for d in (gm.get("newest_review_date"), *dates) if d)
            col.save_state(state)
            print(f"newest review now {gm['newest_review_date'][:10]}")
    return outcome


def import_entry(entry: dict) -> str:
    """Read a failed batch back from Apify and import it the way its collector would have."""
    if entry["source"] == "google_maps":
        items = apify.dataset_items(entry["parts"][0]["dataset_id"])
        print(f"  {len(items)} reviews in the stored results")
        return import_google_maps(items, entry.get("lang") or "en", entry.get("stamp") or col.now_iso()[:10].replace("-", ""))
    rows = []
    for part in entry["parts"]:  # page-by-page collectors (Booking.com, TripAdvisor, Agoda)
        for item in apify.dataset_items(part["dataset_id"]):
            rows.append({**item, "title": part.get("title"), "url": item.get("url") or part.get("url")})
    print(f"  {len(rows)} reviews in the stored results")
    col.COLLECTED_DIR.mkdir(parents=True, exist_ok=True)
    export = col.COLLECTED_DIR / f"{entry['source']}_{entry.get('stamp') or 'retry'}.csv"
    pd.json_normalize(rows, sep="/").to_csv(export, index=False, encoding="utf-8")
    return col.import_batch(export, entry["source_name"], entry["batch"],
                            rating_scale=float(entry.get("rating_scale", 5.0)))


def retry_failed() -> int:
    """The pipeline step. Never fails the run: what could not be imported is reported as a warning instead."""
    entries = col.failed_imports()
    waiting = [e for e in entries if e.get("status") == "waiting"]
    if not waiting:
        print("No paid batch is waiting to be imported again.")
        return 0
    if not os.environ.get("APIFY_TOKEN"):
        col.warn("Apify", f"{len(waiting)} paid batch(es) wait to be imported again, but no Apify key is set. "
                 "Add it in the admin panel; the next run will try again.")
        return 0
    for entry in waiting:
        name, age = entry.get("source_name", entry["source"]), col.days_since(entry.get("at"))
        if age is not None and age > 6.5:
            entry["status"] = "expired"
            col.warn(name, f"The batch collected on {entry['at'][:10]} ({entry['items']} reviews) could not be imported "
                     "again before Apify deleted its copy after 7 days; it is lost. The next run collects again.")
            continue
        print(f"Importing again: {name}, {entry['items']} reviews collected on {entry['at'][:10]}")
        entry["attempts"] = int(entry.get("attempts", 0)) + 1
        entry["last_try"] = col.now_iso()
        try:
            outcome = import_entry(entry)
        except apify.ApifyError as exc:
            outcome = f"could not be read from Apify ({str(exc)[:200]})"
        entry["last_outcome"] = outcome
        if outcome in ("added", "nothing new", "held"):
            entry["status"] = "imported"
            print(f"  {outcome}")
        elif entry["attempts"] >= col.RETRY_LIMIT:
            entry["status"] = "gave up"
            col.warn(name, f"Importing the batch of {entry['at'][:10]} again {outcome} {entry['attempts']} times, "
                     "so it is no longer tried. A maintainer can look at the step's log; the panel's Try again "
                     "button queues it once more while Apify still keeps it.")
        else:
            col.warn(name, f"Importing the batch of {entry['at'][:10]} again {outcome}; the next run tries again "
                     f"({entry['attempts']} of {col.RETRY_LIMIT}).")
    col.save_failed_imports(entries)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help="show recent Google Maps review runs and their datasets")
    parser.add_argument("--dataset", help="the Apify dataset id of the run to import")
    parser.add_argument("--file", type=Path, help="a JSON export saved from the Apify console instead")
    parser.add_argument("--lang", choices=["en", "bn"], help="which pass it was (names the batch)")
    parser.add_argument("--date", help="the collection date for the batch name, YYYYMMDD (default: today)")
    parser.add_argument("--retry-failed", action="store_true",
                        help="import again every paid batch listed in data/pipeline_runs/failed_imports.json")
    args = parser.parse_args()
    _load_env()
    if args.retry_failed:
        return retry_failed()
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
    outcome = import_google_maps(items, args.lang, args.date or col.now_iso()[:10].replace("-", ""))
    print(f"import: {outcome}")
    return 0 if outcome in ("added", "nothing new", "held") else 1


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
