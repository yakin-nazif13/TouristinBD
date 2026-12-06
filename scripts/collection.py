"""
What every collector shares: the collection state (when each source last ran,
the newest review it saw, what was spent this month), the monthly budget check,
and handing a collected export to add_reviews.py, so every batch goes through
the same integrity checks as a manual import.

data/collection_state.json is committed, so a run on GitHub knows where the
last run stopped and asks only for newer reviews.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
STATE_PATH = DATA_DIR / "collection_state.json"
COLLECTED_DIR = DATA_DIR / "collected"            # raw exports; gitignored, the batches are what count
COLLECTORS_PATH = REPO_ROOT / "config" / "collectors.json"
# Problems a run must not hide; run_pipeline.py --summary moves them into latest.json for the admin panel.
WARNINGS_PATH = DATA_DIR / "pipeline_runs" / "_warnings.jsonl"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def collectors() -> dict:
    return json.loads(COLLECTORS_PATH.read_text(encoding="utf-8"))


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"sources": {}, "spend": {}}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def source_state(state: dict, source: str) -> dict:
    return state.setdefault("sources", {}).setdefault(source, {})


def record_spend(state: dict, usd: float, what: str) -> None:
    month = state.setdefault("spend", {}).setdefault(month_key(), {"apify_usd": 0.0, "runs": []})
    month["apify_usd"] = round(month["apify_usd"] + usd, 4)
    month["runs"].append({"at": now_iso(), "what": what, "usd": round(usd, 4)})


def spent_this_month(state: dict) -> float:
    return float(state.get("spend", {}).get(month_key(), {}).get("apify_usd", 0.0))


def remaining_budget(settings: dict, state: dict, account_usage: float | None = None) -> float:
    """What may still be spent this month: the panel's limit minus the larger of
    what Apify says was used and what our own records say (they can differ if
    someone also used the account by hand, and the larger one is the safe one)."""
    used = max(spent_this_month(state), account_usage or 0.0)
    return max(float(settings.get("monthly_cap_usd", 0.0)) - used, 0.0)


def days_since(iso: str | None) -> float | None:
    if not iso:
        return None
    then = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - then).total_seconds() / 86400


def warn(source: str, message: str) -> None:
    """Something went wrong that must not pass as a green step: shown as a warning on GitHub's
    run page and, after the run, in the admin panel's Pipeline box."""
    print(f"::warning title={source}::{message}", flush=True)
    WARNINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with WARNINGS_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"source": source, "message": message, "at": now_iso()}, ensure_ascii=False) + "\n")


# Paid batches whose import failed. Apify keeps every run's results for 7 days, so the next pipeline
# run reads them back and imports them again (import_apify_dataset.py --retry-failed): free, no new scraping.
# Committed, so it survives between runs; the admin panel lists it.
FAILED_IMPORTS_PATH = DATA_DIR / "pipeline_runs" / "failed_imports.json"
RETRY_LIMIT = 3


def failed_imports() -> list[dict]:
    if not FAILED_IMPORTS_PATH.exists():
        return []
    return json.loads(FAILED_IMPORTS_PATH.read_text(encoding="utf-8"))


def save_failed_imports(entries: list[dict]) -> None:
    FAILED_IMPORTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    FAILED_IMPORTS_PATH.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def record_failed_import(source: str, source_name: str, batch: str, parts: list[dict], items: int, usd: float,
                         outcome: str, extra: dict | None = None) -> dict:
    """Remember a paid batch that did not import. `parts` lists the Apify runs it came from: each has its
    dataset_id, and for page-by-page collectors the title and url that were added to every review."""
    entry = {"source": source, "source_name": source_name, "batch": batch, "parts": parts, "items": items,
             "usd": round(usd, 4), "outcome": outcome, "at": now_iso(), "attempts": 0,
             "status": "waiting" if parts and all(p.get("dataset_id") for p in parts) else "needs a person",
             **(extra or {})}
    entries = failed_imports()
    entries.append(entry)
    save_failed_imports(entries)
    return entry


def take_warnings() -> list[dict]:
    """This run's warnings, removed from the waiting file."""
    if not WARNINGS_PATH.exists():
        return []
    rows = [json.loads(line) for line in WARNINGS_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    WARNINGS_PATH.unlink()
    return rows


def unused_batch_name(name: str) -> str:
    """`name`, or name_2, name_3, ...: batches are named by date, and a second run on the same day
    (GitHub counts days in UTC) must not be refused for clashing with the first one's batch."""
    def taken(candidate: str) -> bool:
        file = f"real_reviews_{candidate}.csv"
        return any((folder / file).exists() for folder in (DATA_DIR, DATA_DIR / "held_batches", DATA_DIR / "batch_trash"))
    candidate, n = name, 1
    while taken(candidate):
        n += 1
        candidate = f"{name}_{n}"
    return candidate


def import_batch(csv_path: Path, source: str, name: str, rating_scale: float = 5.0) -> str:
    """Hand an export to add_reviews.py. Returns added | held | rejected | nothing new | failed."""
    name = unused_batch_name(name)
    command = [sys.executable, str(REPO_ROOT / "scripts" / "add_reviews.py"), str(csv_path),
               "--source", source, "--name", name, "--no-preprocess"]
    if rating_scale != 5.0:
        command += ["--rating-scale", str(rating_scale)]
    result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env={**os.environ, "TOURISTINBD_DATA_DIR": str(DATA_DIR)})
    # A failure prints everything add_reviews.py said, so the reason is in the run's log.
    output = (result.stdout + ("\n" + result.stderr if result.returncode not in (0, 2) else "")).strip()
    print("\n".join("    " + line for line in output.splitlines()[-8 if result.returncode in (0, 2) else -60:]))
    if result.returncode == 0:
        return "nothing new" if "nothing new to add" in result.stdout else "added"
    return {1: "rejected" if "REJECTED" in result.stdout else "failed", 2: "held"}.get(result.returncode, "failed")
