"""
The whole pipeline, in order, as one command: what the admin panel's
"Run the pipeline" button runs (on GitHub Actions), and what a maintainer can
run by hand.

    .venv/bin/python scripts/run_pipeline.py --list              # the steps, in order
    .venv/bin/python scripts/run_pipeline.py --estimate          # what a run would use
    .venv/bin/python scripts/run_pipeline.py                     # every step allowed by the settings
    .venv/bin/python scripts/run_pipeline.py --step find_topics  # one step (the workflow does this)
    .venv/bin/python scripts/run_pipeline.py --summary           # write data/pipeline_runs/latest.json

Every step is named in plain words, says whether it uses the internet or paid
quota, and is switched on or off by `config/pipeline_settings.json` (which the
admin panel edits). Nothing that spends quota runs unless the settings allow
it AND the run was started with `--allow-paid` (the panel asks for a
confirmation before it passes that).

The last steps are a quality gate: the database is rebuilt and the API tests
run against it. The workflow only saves results when they pass, so a broken
run can never reach the live site.

What was collected is the exception: reviews may have been paid for, so a run
that stops after collecting keeps them. On GitHub, the keep_collected step
commits what the collection steps changed before any processing starts; if a
later step fails, the workflow pushes that commit alone (--keep-collected),
throws the half-processed rest away and records where the run stopped. The
website reads only the processed files, so kept reviews change nothing on the
live site until a run processes them.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / "scripts"
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
SETTINGS_PATH = REPO_ROOT / "config" / "pipeline_settings.json"
RUNS_DIR = DATA_DIR / "pipeline_runs"

DEFAULT_SETTINGS = {
    # Free, online but costless map lookups (OpenStreetMap, Wikidata). Off = use the caches.
    "online_lookups": True,
    # Re-find topics (BERTopic) and re-name them with an AI model (Gemini/OpenAI),
    # then refresh the research numbers that depend on them. These only make sense
    # together: new topics with old names would point the names at the wrong
    # topics. One AI call per topic, so a run with this on always asks first.
    "refresh_topics": False,
    "gemini_model": "gemini-3.5-flash",
    # Read new reviews with the AI model (pipeline v2): what travellers report about each place,
    # whether a review is copied. Uses the free daily quota, at most the rules file's
    # max_calls_per_run requests a run; whatever is left is read by the next run.
    "read_reviews": True,
    # Research numbers for "How it works" and the report (only with refresh_topics).
    "refresh_research": True,
    # Re-finds topics four more times at smaller sizes: slow (adds ~10 minutes).
    "sensitivity_analysis": False,
    # Run every Sunday on its own (the workflow checks this before doing anything).
    "weekly_schedule": False,
    # A weekly run cannot ask for a confirmation; this lets it spend Apify credit
    # anyway, always within monthly_cap_usd.
    "weekly_may_spend": False,
    # Phase 5 collectors read these.
    "sources": {"google_maps": True, "youtube": False, "openstreetmap": True,
                "booking": False, "tripadvisor": False, "agoda": False},
    # YouTube: places searched per run (100 quota units each; the free quota is 10,000 a day).
    "youtube_places_per_run": 20,
    # YouTube transcripts are often refused from cloud servers and Bangla auto-captions are rough.
    "youtube_transcripts": False,
    "districts": [],
    "monthly_cap_usd": 4.0,
}


@dataclass
class Step:
    id: str
    label: str                 # what the admin panel shows
    command: list[str]
    uses: str = "local"        # local | internet (free) | paid
    setting: str | tuple | None = None  # settings key(s) that must all be true for the step to run
    heavy: bool = False        # needs the research stack (torch); only on GitHub or Linux
    gate: bool = False         # part of the quality gate: a failure stops the save


def steps() -> list[Step]:
    py = [sys.executable]
    s = lambda name, *args: py + [str(SCRIPTS / name), *args]  # noqa: E731
    return [
        Step("apply_decisions", "Carry out batch decisions made in the admin panel", s("batch_checks.py", "--apply-decisions")),
        Step("verify_text", "Check no collected review has been altered", s("batch_checks.py", "--verify"), gate=True),
        # A paid batch whose import failed last time is read back from Apify's stored copy (free, 7 days).
        Step("retry_imports", "Bring in paid batches that failed to import (free)",
             s("import_apify_dataset.py", "--retry-failed"), uses="internet"),
        # Reviews an owner approved and queued on the live site (data/visitor_queue/).
        Step("add_visitor_reviews", "Add visitor reviews approved in the admin panel",
             s("process_submissions.py", "--from-queue")),
        # Collection: each export goes through add_reviews.py's integrity checks.
        Step("collect_osm", "Update places to eat from OpenStreetMap (monthly)", s("collect_osm.py", "--monthly"),
             uses="internet", setting="sources.openstreetmap"),
        Step("collect_google_maps", "Collect new Google Maps reviews", s("collect_google_maps.py"),
             uses="paid", setting="sources.google_maps"),
        Step("collect_youtube", "Collect YouTube comments", s("collect_youtube.py"),
             uses="internet", setting="sources.youtube"),
        Step("collect_booking", "Collect Booking.com reviews", s("collect_apify_reviews.py", "booking"),
             uses="paid", setting="sources.booking"),
        Step("collect_tripadvisor", "Collect TripAdvisor reviews", s("collect_apify_reviews.py", "tripadvisor"),
             uses="paid", setting="sources.tripadvisor"),
        Step("collect_agoda", "Collect Agoda reviews", s("collect_apify_reviews.py", "agoda"),
             uses="paid", setting="sources.agoda"),
        # Everything above only adds or moves batches; everything below processes them.
        Step("keep_collected", "Keep what was collected, even if a later step fails",
             s("run_pipeline.py", "--mark-collected")),
        Step("clean", "Clean the reviews and detect languages", s("run_phase2_preprocessing.py")),
        Step("label_language", "Label Bangla, Banglish and English", s("run_phase3_language_pipeline.py")),
        # Topics: found, named and validated together, or not at all (see DEFAULT_SETTINGS).
        Step("find_topics", "Find topics in the reviews (BERTopic)", s("run_phase3_huggingface_bertopic.py"),
             uses="paid", setting="refresh_topics", heavy=True),
        Step("name_topics", "Name the topics with AI", s("run_phase4_preference_classification.py"),
             uses="paid", setting="refresh_topics", heavy=True),
        # Without a full refresh, new reviews join the nearest existing topic (no-op after one).
        Step("assign_topics", "Give new reviews the nearest existing topic", s("assign_new_topics.py"), heavy=True),
        # Pipeline v2: the AI reads new reviews (newest first) into visitor reports. Capped per run
        # by config/logic/<version>.json; a stopped run loses nothing and the next one carries on.
        Step("read_reviews", "Read new reviews with AI (what travellers report)",
             s("understand_reviews.py", "--sample", "all", "--run", "--allow-paid", "--pipeline"),
             uses="paid", setting="read_reviews"),
        Step("find_mentions", "Find places, foods and routes in the text", s("extract_mentions.py", "--extractor", "gazetteer")),
        Step("merge_spellings", "Merge spellings of the same place", s("resolve_entities.py", "--evaluate")),
        Step("check_maps", "Check how well known each place is (maps)", s("build_gazetteer.py"), uses="internet",
             setting="online_lookups"),
        Step("score_gems", "Score hidden-gem candidates", s("score_gems.py")),
        Step("locals_visitors", "Compare what locals and visitors mention", s("analyze_audience.py")),
        Step("place_offers", "Work out what each place offers", s("place_attributes.py")),
        Step("place_links", "Find places talked about together", s("place_connections.py")),
        Step("fragility", "Flag protected and fragile places", s("fragility_flags.py"), uses="internet",
             setting="online_lookups"),
        Step("official_list", "Compare with the official tourist lists", s("reconcile_official_list.py")),
        Step("unlisted", "Find place names on no list", s("discover_unlisted_places.py")),
        Step("queue", "Update the verification queue", s("verification_queue.py", "--export-register")),
        Step("coverage", "Find districts with few reviews", s("coverage_gaps.py")),
        Step("validation", "Refresh the validation numbers", s("run_phase5_bidirectional_validation.py"),
             uses="paid", setting=("refresh_topics", "refresh_research")),
        Step("sensitivity", "Re-test topics at smaller sizes", s("run_phase6_sensitivity_analysis.py"),
             uses="paid", setting=("refresh_topics", "sensitivity_analysis"), heavy=True),
        Step("statistics", "Refresh the research statistics", s("run_phase7_statistics_visualization.py"),
             uses="paid", setting=("refresh_topics", "refresh_research")),
        Step("build_database", "Rebuild the website's database", s("build_phase8_database.py"), gate=True),
        Step("test_site", "Test the website against the new data", s("test_phase8_api.py"), gate=True),
        Step("test_near_me", "Test the Near me answers", s("test_nearby.py"), gate=True),
    ]


WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "pipeline.yml"
STEPS_START = "      # --- steps (generated by: python scripts/run_pipeline.py --write-workflow) ---"
STEPS_END = "      # --- end steps ---"


def workflow_steps_block() -> str:
    """One GitHub workflow step per pipeline step, so the panel can show each one."""
    lines = [STEPS_START]
    for step in steps():
        lines += [f'      - name: "{step.label}"',
                  "        if: steps.gate.outputs.go == 'true'",
                  f"        run: python scripts/run_pipeline.py --step {step.id} $PAID_FLAG"]
    lines.append(STEPS_END)
    return "\n".join(lines)


def write_workflow() -> bool:
    """Rewrite the generated part of pipeline.yml. Returns True if it changed."""
    text = WORKFLOW_PATH.read_text(encoding="utf-8")
    start, end = text.index(STEPS_START), text.index(STEPS_END) + len(STEPS_END)
    new = text[:start] + workflow_steps_block() + text[end:]
    if new != text:
        WORKFLOW_PATH.write_text(new, encoding="utf-8", newline="\n")
    return new != text


def load_settings(path: Path = SETTINGS_PATH) -> dict:
    settings = json.loads(json.dumps(DEFAULT_SETTINGS))
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
        for key, value in stored.items():
            if isinstance(value, dict) and isinstance(settings.get(key), dict):
                settings[key].update(value)
            else:
                settings[key] = value
    return settings


def validate_settings(settings: dict) -> list[str]:
    """Plain-language problems with a settings dict (empty list = fine)."""
    problems = []
    for key in ("online_lookups", "refresh_topics", "refresh_research", "sensitivity_analysis", "weekly_schedule",
                "weekly_may_spend", "youtube_transcripts", "read_reviews"):
        if not isinstance(settings.get(key), bool):
            problems.append(f"{key} must be on or off")
    cap = settings.get("monthly_cap_usd")
    if not isinstance(cap, (int, float)) or not 0 <= cap <= 50:
        problems.append("the monthly limit must be between $0 and $50")
    per_run = settings.get("youtube_places_per_run")
    if not isinstance(per_run, int) or not 1 <= per_run <= 90:
        problems.append("YouTube places per run must be between 1 and 90 (the daily quota allows about 95 searches)")
    model = settings.get("gemini_model")
    if not isinstance(model, str) or not 3 <= len(model) <= 80 or any(c.isspace() for c in model):
        problems.append("the AI model name must be one word, e.g. gemini-3.5-flash")
    if not isinstance(settings.get("sources"), dict) or not all(isinstance(v, bool) for v in settings["sources"].values()):
        problems.append("each source must be on or off")
    districts = settings.get("districts")
    if not isinstance(districts, list) or not all(isinstance(d, str) and len(d) <= 40 for d in districts):
        problems.append("districts must be a list of names")
    return problems


def setting_on(settings: dict, key: str) -> bool:
    """A switch, including nested ones written as 'sources.google_maps'."""
    value = settings
    for part in key.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return bool(value)


def plan(settings: dict, allow_paid: bool) -> list[tuple[Step, str | None]]:
    """Every step with the reason it will be skipped, or None if it runs."""
    out = []
    for step in steps():
        reason = None
        needed = (step.setting,) if isinstance(step.setting, str) else (step.setting or ())
        if not all(setting_on(settings, key) for key in needed):
            reason = "switched off in settings" if step.setting != ("refresh_topics", "refresh_research")                 or settings.get("refresh_topics") else "only runs when topics are refreshed"
        elif step.uses == "paid" and not allow_paid:
            reason = "uses AI quota and the run was not confirmed"
        out.append((step, reason))
    return out


def estimate(settings: dict) -> dict:
    """What a run would use, before anything is spent."""
    topics = 0
    summary = DATA_DIR / "topics_summary.csv"
    if summary.exists():
        topics = max(sum(1 for _ in summary.open(encoding="utf-8")) - 1, 0)
    ai_calls = topics if settings.get("refresh_topics") else 0
    reading_calls = reading_estimate() if settings.get("read_reviews") else 0
    apify_usd, collection_notes = collection_estimate(settings)
    minutes = 15 + (15 if settings.get("refresh_topics") else 0)         + (10 if settings.get("refresh_topics") and settings.get("sensitivity_analysis") else 0)
    reading_note = (f"Reading new reviews: at most {reading_calls} AI requests (free daily quota), newest "
                    "reviews first; the rest wait for the next run. ") if reading_calls else ""
    ai_calls += reading_calls
    return {
        "ai_calls": ai_calls,
        "ai_model": settings.get("gemini_model") if ai_calls else None,
        "apify_usd": apify_usd,
        "collection": collection_notes,
        "internet_lookups": bool(settings.get("online_lookups")),
        "minutes": minutes + (15 if apify_usd else 0),
        "needs_confirmation": ai_calls > 0 or apify_usd > 0,
        "plain": (f"About {minutes + (15 if apify_usd else 0)} minutes on GitHub's computers. "
                  + (f"Topics are re-found and re-named: about {ai_calls - reading_calls} AI calls to "
                     f"{settings.get('gemini_model')} (free-tier quota). " if ai_calls - reading_calls
                     else "Topics stay as they are. ")
                  + reading_note
                  + (f"Collection: at most ${apify_usd:.2f} of Apify credit (usually much less, since only new "
                     "reviews are asked for). " if apify_usd else "No Apify credit. ")
                  + " ".join(collection_notes)).strip(),
    }


def reading_estimate() -> int:
    """The most requests the reading step makes in one run (the rules file's cap)."""
    try:
        version = (REPO_ROOT / "config" / "logic" / "current.txt").read_text(encoding="utf-8").strip()
        logic = json.loads((REPO_ROOT / "config" / "logic" / f"{version}.json").read_text(encoding="utf-8"))
        return int(logic["batch"].get("max_calls_per_run") or 0)
    except (OSError, ValueError, KeyError):
        return 0


def collection_estimate(settings: dict) -> tuple[float, list[str]]:
    """The most the collectors would spend this run, and a plain note per source."""
    notes: list[str] = []
    usd = 0.0
    try:
        import collection as col
        import collect_apify_reviews as other
        import collect_google_maps as gm
        import collect_youtube as yt
    except Exception:  # a collector's config is broken: say so instead of guessing
        return 0.0, ["(collection estimate unavailable: check config/collectors.json)"]
    state = col.load_state()
    remaining = col.remaining_budget(settings, state)
    if setting_on(settings, "sources.google_maps"):
        p = gm.plan(settings, state, remaining)
        if p["will_run"]:
            usd += p["estimated_usd"]
            remaining -= p["estimated_usd"]
            notes.append(f"Google Maps: {p['places']} places, up to {p['reviews_per_place']} new reviews each.")
        else:
            notes.append(f"Google Maps skipped: {p['why_not']}.")
    for source in ("booking", "tripadvisor", "agoda"):
        if setting_on(settings, f"sources.{source}"):
            p = other.plan(source, settings, state, remaining)
            if p["will_run"]:
                usd += p["estimated_usd"]
                remaining -= p["estimated_usd"]
            notes.append(f"{source}: {p['pages']} pages." if p["will_run"] else f"{source} skipped: {p['why_not']}.")
    if setting_on(settings, "sources.youtube"):
        e = yt.estimate(settings, state)
        notes.append(f"YouTube: {e['places']} places, about {e['quota_units']} of the free daily quota.")
    return round(usd, 2), notes


def corpus_counts() -> dict:
    """A few numbers to compare before and after a run."""
    def rows(name: str) -> int | None:
        path = DATA_DIR / name
        if not path.exists():
            return None
        with path.open(encoding="utf-8") as handle:
            return max(sum(1 for _ in handle) - 1, 0)
    return {
        "reviews": rows("processed_reviews.csv"),
        "places_mentioned": rows("phase4_entities.csv"),
        "gem_candidates": rows("phase4_gem_scores.csv"),
        "local_specialities": rows("phase4_local_specialities.csv"),
    }


@dataclass
class RunRecord:
    started_at_utc: str
    requested_by: str
    allow_paid: bool
    before: dict
    steps: list = field(default_factory=list)
    after: dict | None = None
    ok: bool | None = None
    finished_at_utc: str | None = None
    warnings: list = field(default_factory=list)


def _take_warnings() -> list[dict]:
    """Problems the collectors reported during this run (collection.warn), for the admin panel."""
    try:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import collection
    except Exception:  # noqa: BLE001 - a broken collector config must not stop the summary
        return []
    return collection.take_warnings()


# --- keeping what was collected when a later step fails ------------------------------
# Files a run keeps for itself are named _*.json in data/pipeline_runs/ and never committed (.gitignore).
COLLECTED_MARK = "_collected.json"
FAILED_STEP = "_failed_step.json"
# If one of these fails, nothing has been collected yet, so there is nothing to keep.
BEFORE_COLLECTION = ("apply_decisions", "verify_text")


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8",
                            errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} failed: {(result.stderr or result.stdout).strip()[-300:]}")
    return result.stdout


def changed_paths(root: Path = REPO_ROOT) -> list[str]:
    """Files under data/ and config/ that differ from the last commit, new ones included (ignored ones are not)."""
    out = _git(root, "status", "--porcelain", "-z", "--untracked-files=all", "--", "data", "config")
    return sorted(entry[3:] for entry in out.split("\0") if len(entry) > 3 and entry[2] == " ")


def mark_collected(root: Path = REPO_ROOT, runs_dir: Path | None = None, on_github: bool | None = None,
                   by: str | None = None) -> dict:
    """The keep_collected step, right after collection and before any processing.

    On GitHub it commits what the run has changed so far: batch decisions carried out, batches collected and
    imported, the collection bookmarks and the spending record. The commit is not pushed here: the workflow pushes
    it with the rest of the results, or on its own (keep_collected below) if a later step fails, so a failure can no
    longer throw away reviews that were paid for. On a computer nothing is committed; the maintainer does that."""
    runs_dir = runs_dir or RUNS_DIR
    on_github = os.environ.get("GITHUB_ACTIONS") == "true" if on_github is None else on_github
    by = (by or os.environ.get("REQUESTED_BY") or "the admin panel")[:100]
    changed = changed_paths(root)
    mark = {"files": changed, "commit": None, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if on_github and changed:
        _git(root, "add", "--", "data", "config")
        _git(root, "commit", "-q", "-m", f"Collected in the pipeline run requested by {by} (kept even if a later step fails)")
        mark["commit"] = _git(root, "rev-parse", "HEAD").strip()
    runs_dir.mkdir(parents=True, exist_ok=True)
    (runs_dir / COLLECTED_MARK).write_text(json.dumps(mark, indent=2) + "\n", encoding="utf-8")
    print(f"{len(changed)} file(s) changed by the steps so far"
          + (f"; committed as {mark['commit'][:7]}, so a later failure cannot lose them" if mark["commit"] else
             "" if changed else "; nothing to keep") + ".")
    return mark


def _discard_unsaved(root: Path) -> None:
    """Throw away half-processed files: back to the last commit (ignored files, e.g. _*.json, stay)."""
    _git(root, "checkout", "--", "data", "config")
    _git(root, "clean", "-fdq", "--", "data", "config")


def keep_collected(root: Path = REPO_ROOT, runs_dir: Path | None = None, by: str = "command line",
                   settings: dict | None = None, take_warnings=None) -> dict:
    """Only after a failed step, on GitHub: keep what was collected, drop the half-processed rest, and save a run
    record saying where the run stopped, so the admin panel shows it. Commits locally; the workflow pushes."""
    runs_dir = runs_dir or RUNS_DIR
    failed_path, mark_path = runs_dir / FAILED_STEP, runs_dir / COLLECTED_MARK
    failed = (json.loads(failed_path.read_text(encoding="utf-8")) if failed_path.exists()
              else {"id": None, "label": "a step outside the pipeline (setup or summary)", "detail": ""})
    mark = json.loads(mark_path.read_text(encoding="utf-8")) if mark_path.exists() else None
    if mark is not None:
        # The collection was committed before processing began; the rest is half-finished.
        _discard_unsaved(root)
        kept = mark["files"] if mark.get("commit") else []
    elif failed.get("id") in BEFORE_COLLECTION:
        _discard_unsaved(root)
        kept = []
    else:
        # It stopped while collecting: everything changed so far was collected or imported, so keep it.
        kept = changed_paths(root)
        if kept:
            _git(root, "add", "--", "data", "config")
            _git(root, "commit", "-q", "-m",
                 f"Collected in the pipeline run requested by {by[:100]} (the run stopped before processing)")
    before_path = runs_dir / "_before.json"
    settings = settings or load_settings()
    record = {"finished_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "requested_by": by,
              "ok": False, "stopped_at": failed.get("label"), "stopped_detail": (failed.get("detail") or "")[-400:],
              "kept_files": len(kept),
              "kept_batches": [Path(p).name for p in kept if Path(p).name.startswith("real_reviews_")],
              "before": json.loads(before_path.read_text(encoding="utf-8")) if before_path.exists() else {},
              "after": corpus_counts(), "warnings": (take_warnings or _take_warnings)(),
              "settings": {k: settings.get(k) for k in ("online_lookups", "refresh_topics", "gemini_model",
                                                        "refresh_research", "sensitivity_analysis")}}
    before_path.unlink(missing_ok=True)
    latest = runs_dir / "latest.json"
    latest.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    _git(root, "add", "--", str(latest.relative_to(root)) if latest.is_relative_to(root) else str(latest))
    _git(root, "commit", "-q", "-m", f"Pipeline run requested by {by[:100]} stopped at: {record['stopped_at'][:80]}"
                                     + ("; what was collected was kept" if kept else ""))
    for path in (failed_path, mark_path):
        path.unlink(missing_ok=True)
    return record


def run_step(step: Step, settings: dict, echo: bool = False) -> tuple[bool, str]:
    """Run one step. `echo` prints everything it said (on GitHub, so the run's log keeps the
    full reason when something goes wrong, not only the last lines)."""
    env = dict(os.environ)
    if settings.get("gemini_model"):
        env["GEMINI_MODEL"] = settings["gemini_model"]
    command = list(step.command)
    if step.id in ("check_maps", "fragility") and not settings.get("online_lookups"):
        command.append("--offline")
    started = time.time()
    result = subprocess.run(command, cwd=REPO_ROOT, env=env, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    output = (result.stdout + "\n" + result.stderr).strip()
    if echo and output:
        print(output, flush=True)
    tail = output.splitlines()[-6:]
    detail = f"{time.time() - started:.0f}s · " + " | ".join(tail)[-500:]
    return result.returncode == 0, detail


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help="print the steps as JSON")
    parser.add_argument("--estimate", action="store_true", help="print what a run would use")
    parser.add_argument("--step", help="run one step by id")
    parser.add_argument("--summary", action="store_true", help="write the run summary after a workflow run")
    parser.add_argument("--allow-paid", action="store_true", help="let steps that use paid quota run")
    parser.add_argument("--requested-by", default="command line")
    parser.add_argument("--skip-heavy", action="store_true", help="skip steps that need torch (e.g. on Windows)")
    parser.add_argument("--write-workflow", action="store_true",
                        help="regenerate the steps in .github/workflows/pipeline.yml after changing steps()")
    parser.add_argument("--mark-collected", action="store_true",
                        help="the keep_collected step: on GitHub, commit what was collected so far (not pushed)")
    parser.add_argument("--keep-collected", action="store_true",
                        help="after a failed step on GitHub: keep what was collected and record where the run stopped")
    args = parser.parse_args()
    if args.write_workflow:
        print("pipeline.yml updated" if write_workflow() else "pipeline.yml already matches")
        return 0
    if args.mark_collected:
        mark_collected()
        return 0
    if args.keep_collected:
        record = keep_collected(by=args.requested_by)
        print(json.dumps(record, indent=2))
        return 0
    settings = load_settings()
    problems = validate_settings(settings)
    if problems:
        print("error: config/pipeline_settings.json: " + "; ".join(problems))
        return 1

    if args.list:
        print(json.dumps([{**{k: v for k, v in asdict(s).items() if k != "command"}, "skip": reason}
                          for s, reason in plan(settings, args.allow_paid)], indent=2))
        return 0
    if args.estimate:
        print(json.dumps(estimate(settings), indent=2))
        return 0

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    if args.step:
        match = [(s, r) for s, r in plan(settings, args.allow_paid) if s.id == args.step]
        if not match:
            print(f"error: no step called {args.step!r}; see --list")
            return 1
        step, reason = match[0]
        if reason:
            print(f"skipped: {step.label} ({reason})")
            return 0
        if step.id == "verify_text":
            (RUNS_DIR / "_before.json").write_text(json.dumps(corpus_counts()), encoding="utf-8")
        ok, detail = run_step(step, settings, echo=True)
        print(("done: " if ok else "FAILED: ") + step.label + "\n" + detail)
        if not ok:   # the workflow's last step reads this to say where the run stopped
            (RUNS_DIR / FAILED_STEP).write_text(json.dumps({"id": step.id, "label": step.label, "detail": detail}),
                                                encoding="utf-8")
        return 0 if ok else 1

    if args.summary:
        before_path = RUNS_DIR / "_before.json"
        before = json.loads(before_path.read_text(encoding="utf-8")) if before_path.exists() else {}
        before_path.unlink(missing_ok=True)
        (RUNS_DIR / COLLECTED_MARK).unlink(missing_ok=True)
        record = {"finished_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "requested_by": args.requested_by, "ok": True, "before": before, "after": corpus_counts(),
                  "warnings": _take_warnings(),
                  "settings": {k: settings[k] for k in ("online_lookups", "refresh_topics", "gemini_model",
                                                        "refresh_research", "sensitivity_analysis")}}
        (RUNS_DIR / "latest.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(record, indent=2))
        return 0

    # Everything, in order, here.
    record = RunRecord(started_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       requested_by=args.requested_by, allow_paid=args.allow_paid, before=corpus_counts())
    ok_all = True
    for step, reason in plan(settings, args.allow_paid):
        if not reason and step.heavy and args.skip_heavy:
            reason = "needs the research stack; run on GitHub"
        if reason:
            print(f"  ·  {step.label}: skipped ({reason})")
            record.steps.append({"id": step.id, "label": step.label, "status": "skipped", "detail": reason})
            continue
        print(f"  …  {step.label}", flush=True)
        ok, detail = run_step(step, settings)
        record.steps.append({"id": step.id, "label": step.label, "status": "ok" if ok else "failed", "detail": detail})
        print(f"  {'✓' if ok else '✗'}  {step.label}  ({detail.split(' · ')[0]})")
        if not ok:
            ok_all = False
            print(f"     {detail}")
            break
    record.after, record.ok = corpus_counts(), ok_all
    record.warnings = _take_warnings()
    for w in record.warnings:
        print(f"  !  {w['source']}: {w['message']}")
    record.finished_at_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (RUNS_DIR / "latest_local.json").write_text(json.dumps(asdict(record), indent=2) + "\n", encoding="utf-8")
    print("\nAll steps finished." if ok_all else "\nStopped at the failed step; nothing after it ran.")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
