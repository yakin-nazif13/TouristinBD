"""Understand reviews: turn each review into visitor reports (pipeline v2, stage 2).

docs/PIPELINE_V2_DESIGN.md section 3. The old step only spotted names from a
fixed list. This one reads each review in its own language (Bangla, Banglish,
English, mixed) and writes down every useful piece of travel knowledge in it:
what it is, where it is, how it relates to the reviewed place, whether the
writer went themselves, whether they recommend it or warn against it, and any
season, time, price or vehicle they mention.

The rules live in config/logic/<version>.json, not here. Every report records
the logic version and the AI model that produced it.

Nothing the AI says is trusted on its own:
  * `text_as_written` must be found in the review (gem_schema.find_span), or
    the report is dropped;
  * `where_as_written` and every detail must be found in the review too, or
    that field is emptied;
  * kinds, relations and stances must be on the allowed lists;
  * district guesses must be a real district, "unknown" or "outside Bangladesh".
Every drop is counted in the run log, so the drop rate is visible.

Costs: only `--run` calls the AI. It refuses without `--allow-paid`, and prints
the estimate first. Answers are cached per (logic version, model, reviews), so a
review is never paid for twice, and a stopped run carries on where it stopped.

    python scripts/understand_reviews.py --pilot-sample              # choose the pilot reviews (free)
    python scripts/understand_reviews.py --estimate --sample pilot   # calls and tokens (free)
    python scripts/understand_reviews.py --show-prompt --sample pilot  # the exact text sent (free)
    python scripts/understand_reviews.py --run --sample pilot --allow-paid
    python scripts/understand_reviews.py --check-sheet               # the sheet a person checks (free)

Outputs (data/v2/):
    pilot_sample.csv                       the chosen pilot reviews
    visitor_reports_<version>.csv          one row per accepted report
    understood_<version>.csv               one row per review processed (incremental runs skip these)
    llm_raw_<version>.jsonl                every raw answer, for audit and re-validation
    understand_log_<version>.json          counts: calls, reports, drops by reason
    pilot_check_sheet.csv                  for a person: was each report right?
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

SCRIPTS = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

from gem_schema import find_span  # noqa: E402

DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
OUT_DIR = DATA_DIR / "v2"
LOGIC_DIR = REPO_ROOT / "config" / "logic"

DETAIL_KEYS = ["season", "time_of_day", "price", "duration", "vehicle"]
OUTSIDE = "outside Bangladesh"
UNKNOWN = "unknown"
_BENGALI = re.compile(r"[ঀ-৿]")

REPORT_COLUMNS = [
    "report_id", "review_id", "source", "place_name", "place_district", "review_date", "language",
    "text_as_written", "start", "end", "match_kind", "english_gloss", "kind", "named",
    "where_as_written", "district_guess", "relation", "first_hand", "stance",
    *[f"detail_{k}" for k in DETAIL_KEYS], "confidence", "logic_version", "model",
]
UNDERSTOOD_COLUMNS = [
    "review_id", "logic_version", "model", "status", "first_hand_visit", "looks_copied",
    "visit_time_as_written", "n_reports", "n_dropped", "processed_at",
]


# --------------------------------------------------------------------------- logic

def logic_version(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    return (LOGIC_DIR / "current.txt").read_text(encoding="utf-8").strip()


def load_logic(version: str | None = None) -> dict:
    version = logic_version(version)
    logic = json.loads((LOGIC_DIR / f"{version}.json").read_text(encoding="utf-8"))
    if logic.get("logic_version") != version:
        raise ValueError(f"{version}.json says it is {logic.get('logic_version')!r}")
    return logic


def load_districts() -> list[str]:
    with open(DATA_DIR / "bd_districts.csv", encoding="utf-8") as f:
        return [row["district"] for row in csv.DictReader(f)]


# --------------------------------------------------------------------------- corpus

def review_text(row: pd.Series) -> str:
    """The reviewer's own words: the original text when we have it, never a translation."""
    original = row.get("review_text_original")
    if isinstance(original, str) and original.strip():
        return original.strip()
    clean = row.get("review_text_clean")
    return clean.strip() if isinstance(clean, str) else ""


def load_corpus() -> pd.DataFrame:
    reviews = pd.read_csv(DATA_DIR / "processed_reviews.csv", dtype={"review_id": str})
    reviews["text"] = reviews.apply(review_text, axis=1)
    labels = pd.read_csv(DATA_DIR / "phase3_language_labels.csv", dtype={"review_id": str},
                         usecols=["review_id", "language_label"])
    geo = pd.read_csv(DATA_DIR / "place_geography.csv")
    geo = geo.drop_duplicates("place_name")[["place_name", "district", "division", "place_kind"]]
    corpus = reviews.merge(labels, on="review_id", how="left").merge(geo, on="place_name", how="left")
    corpus["language"] = corpus["language_label"].fillna("en")
    corpus = corpus[corpus["text"].str.len() > 0].copy()
    return corpus[[
        "review_id", "source", "place_name", "district", "division", "place_kind",
        "review_date", "language", "text",
    ]].reset_index(drop=True)


def reviews_mentioning_other_places() -> set[str]:
    path = DATA_DIR / "phase4_mentions.csv"
    if not path.exists():
        return set()
    m = pd.read_csv(path, dtype={"review_id": str}, usecols=["review_id", "entity_type"])
    return set(m.loc[m["entity_type"] == "PLACE", "review_id"])


def _stable_order(ids: list[str], seed: int) -> list[str]:
    """Deterministic order that does not depend on file order or Python's hash salt."""
    return sorted(ids, key=lambda i: hashlib.sha1(f"{seed}:{i}".encode()).hexdigest())


def pilot_sample(corpus: pd.DataFrame, logic: dict, mentioning: set[str]) -> pd.DataFrame:
    """A mixed pilot: every language, short and long, hotels and attractions,
    and a good share of reviews that mention other places (where the hard
    'here / nearby / elsewhere' cases are)."""
    cfg = logic["pilot"]
    size, seed = int(cfg["size"]), int(cfg["seed"])
    rng = random.Random(seed)
    chosen: list[str] = []
    taken: set[str] = set()

    def take(pool: pd.DataFrame, k: int) -> None:
        ids = _stable_order([i for i in pool["review_id"] if i not in taken], seed)
        for i in ids[: max(0, k)]:
            chosen.append(i)
            taken.add(i)

    quotas = cfg["language_quota"]
    for language, share in quotas.items():
        k = round(size * share)
        lang = corpus[corpus["language"] == language]
        if lang.empty:
            continue
        before = len(chosen)
        take(lang[lang["place_kind"] == "accommodation"], round(k * cfg["share_accommodation"]))
        take(lang[lang["text"].str.len() < cfg["short_review_chars"]], round(k * cfg["share_short"]))
        take(lang[lang["review_id"].isin(mentioning)], round(k * cfg["share_mentioning_other_places"]))
        take(lang[lang["text"].str.len() >= cfg["short_review_chars"]], k - (len(chosen) - before))
        take(lang, k - (len(chosen) - before))  # small languages: fill from anything left
    take(corpus, size - len(chosen))  # top up if a language ran short
    sample = corpus.set_index("review_id").loc[chosen[:size]].reset_index()
    order = list(range(len(sample)))
    rng.shuffle(order)  # mixed order, so a person checking it does not see all Bangla first
    return sample.iloc[order].reset_index(drop=True)


def teach_sample(corpus: pd.DataFrame, logic: dict, size: int, first: list[str] | None = None) -> pd.DataFrame:
    """The reviews the big model labels once, so the small model can learn from them.

    Chosen by the computer, never by hand, and always the same ones for the same data:
    the hand-checked pilot reviews first (they become the answer key), then every place
    in turn, one review at a time, so a place with 3 reviews counts as much as one with 200.
    Inside a place the languages take turns, and detailed reviews come before short ones.
    """
    seed = int(logic["pilot"]["seed"])
    usable = corpus[~too_short(corpus, logic)]
    chosen = [i for i in (first or []) if i in set(usable["review_id"])][:size]
    taken = set(chosen)

    queues: dict[str, list[str]] = {}
    for place in sorted(usable["place_name"].dropna().unique()):
        rows = usable[(usable["place_name"] == place) & ~usable["review_id"].isin(taken)]
        detailed = rows["text"].str.split().str.len() >= 15
        by_lang: dict[str, list[str]] = {}
        for language in sorted(rows["language"].unique()):
            lang = rows[rows["language"] == language]
            ids = (_stable_order(lang.loc[detailed[lang.index], "review_id"].tolist(), seed)
                   + _stable_order(lang.loc[~detailed[lang.index], "review_id"].tolist(), seed))
            by_lang[language] = ids
        # Languages take turns: bn, en, mixed, bn-latn, bn, en, ...
        queue: list[str] = []
        while any(by_lang.values()):
            for language in sorted(by_lang):
                if by_lang[language]:
                    queue.append(by_lang[language].pop(0))
        queues[place] = queue

    while len(chosen) < size and any(queues.values()):
        for place in sorted(queues):
            if queues[place] and len(chosen) < size:
                chosen.append(queues[place].pop(0))
    return corpus.set_index("review_id").loc[chosen].reset_index()


# --------------------------------------------------------------------------- prompt

def build_prompt(batch: pd.DataFrame, logic: dict, districts: list[str]) -> str:
    max_chars = int(logic["batch"]["max_review_chars"])
    lines = list(logic["instructions"])
    lines += ["", "Allowed kind values:"]
    lines += [f"  {k}: {v}" for k, v in logic["kinds"].items()]
    lines += ["", "Allowed relation values:"]
    lines += [f"  {k}: {v}" for k, v in logic["relations"].items()]
    lines += ["", "Allowed stance values:"]
    lines += [f"  {k}: {v}" for k, v in logic["stances"].items()]
    lines += ["", "Bangladesh districts (for district_guess): " + ", ".join(districts)]
    lines += ["", "Worked examples (one review each):"]
    for ex in logic["worked_examples"]:
        lines.append(f"Review of: {ex['place']}\nText: {ex['text']}\nAnswer: "
                     + json.dumps(ex["answer"], ensure_ascii=False))
    lines += ["", f"Now the {len(batch)} reviews to read. Answer for every id."]
    for _, row in batch.iterrows():
        district = row.get("district") if isinstance(row.get("district"), str) else "unknown"
        division = row.get("division") if isinstance(row.get("division"), str) else "unknown"
        kind = row.get("place_kind") if isinstance(row.get("place_kind"), str) else "place"
        lines.append(json.dumps({
            "id": row["review_id"],
            "reviewed_place": row["place_name"],
            "reviewed_place_is": kind,
            "reviewed_place_district": district,
            "reviewed_place_division": division,
            "source": row["source"],
            "written": str(row.get("review_date") or "")[:10] or "unknown",
            "text": row["text"][:max_chars],
        }, ensure_ascii=False))
    return "\n".join(lines)


def estimate_tokens(text: str) -> int:
    """Rough: Bangla script costs about twice as many tokens per character as English."""
    bengali = len(_BENGALI.findall(text))
    return math.ceil(bengali / 2 + (len(text) - bengali) / 4)


def too_short(df: pd.DataFrame, logic: dict) -> pd.Series:
    """Reviews under the rules' word limit ("Nice clock", "Awesome Place"): nothing to read."""
    limit = int(logic["batch"].get("skip_reviews_under_words") or 0)
    return df["text"].str.split().str.len() < limit


def batches(df: pd.DataFrame, size: int) -> list[pd.DataFrame]:
    return [df.iloc[i: i + size] for i in range(0, len(df), size)]


def estimate(sample: pd.DataFrame, logic: dict, districts: list[str]) -> dict:
    per_call = int(logic["batch"]["reviews_per_call"])
    skipped = int(too_short(sample, logic).sum())
    sample = sample[~too_short(sample, logic)]
    groups = batches(sample, per_call)
    tokens_in = sum(estimate_tokens(build_prompt(b, logic, districts)) for b in groups)
    tokens_out = 450 * len(sample)  # about three reports per review
    return {
        "reviews": len(sample),
        "skipped_as_empty": skipped,
        "calls": len(groups),
        "reviews_per_call": per_call,
        "input_tokens_estimate": tokens_in,
        "output_tokens_estimate": tokens_out,
        "minutes_at_free_tier_pace": round(len(groups) * float(logic["batch"]["seconds_between_calls"]) / 60, 1),
        "by_language": sample["language"].value_counts().to_dict(),
    }


# --------------------------------------------------------------------------- validation

def _pick(value, allowed, default):
    value = (value or "").strip() if isinstance(value, str) else value
    return value if value in allowed else default


def _ground_optional(text: str, value) -> tuple[str | None, bool]:
    """Keep an optional quoted field only if it is really in the text."""
    if not isinstance(value, str) or not value.strip():
        return None, True
    span = find_span(text, value.strip())
    if span is None:
        return None, False
    return text[span[0]: span[1]], True


def validate_review(row: pd.Series, answer: dict, logic: dict, districts: set[str],
                    model: str) -> tuple[dict, list[dict], Counter]:
    """Check one review's answer against the rules. Returns (review facts, reports, drop counts)."""
    text = row["text"]
    drops: Counter = Counter()
    kinds, relations, stances = set(logic["kinds"]), set(logic["relations"]), set(logic["stances"])
    hand = set(logic["first_hand_values"])
    visit_time, ok = _ground_optional(text, answer.get("visit_time_as_written"))
    if not ok:
        drops["visit_time_not_in_text"] += 1
    facts = {
        "first_hand_visit": _pick(answer.get("first_hand_visit"), hand, "unclear"),
        "looks_copied": bool(answer.get("looks_copied")) if isinstance(answer.get("looks_copied"), bool) else False,
        "visit_time_as_written": visit_time,
    }

    reports: list[dict] = []
    seen: set[tuple] = set()
    for item in answer.get("reports") or []:
        if not isinstance(item, dict):
            drops["not_an_object"] += 1
            continue
        surface = item.get("text_as_written")
        if not isinstance(surface, str) or not surface.strip():
            drops["empty_text"] += 1
            continue
        span = find_span(text, surface.strip())
        if span is None:
            drops["text_not_in_review"] += 1
            continue
        start, end, match_kind = span
        kind = item.get("kind")
        if kind not in kinds:
            drops["unknown_kind"] += 1
            continue
        key = (start, end, kind)
        if key in seen:
            drops["duplicate"] += 1
            continue
        seen.add(key)

        where, ok = _ground_optional(text, item.get("where_as_written"))
        if not ok:
            drops["where_not_in_text"] += 1
        guess = item.get("district_guess")
        if guess not in districts and guess not in (UNKNOWN, OUTSIDE):
            if guess not in (None, ""):
                drops["district_guess_not_a_district"] += 1
            guess = UNKNOWN
        details_in = item.get("details") if isinstance(item.get("details"), dict) else {}
        details = {}
        for k in DETAIL_KEYS:
            value, ok = _ground_optional(text, details_in.get(k))
            if not ok:
                drops["detail_not_in_text"] += 1
            details[f"detail_{k}"] = value
        try:
            confidence = max(0.0, min(1.0, float(item.get("confidence"))))
        except (TypeError, ValueError):
            confidence = None
        gloss = item.get("english_gloss")
        reports.append({
            "review_id": row["review_id"],
            "source": row["source"],
            "place_name": row["place_name"],
            "place_district": row.get("district") if isinstance(row.get("district"), str) else None,
            "review_date": str(row.get("review_date") or "")[:10] or None,
            "language": row["language"],
            "text_as_written": text[start:end],
            "start": start,
            "end": end,
            "match_kind": match_kind,
            "english_gloss": gloss.strip() if isinstance(gloss, str) and gloss.strip() else None,
            "kind": kind,
            "named": bool(item.get("named")) if isinstance(item.get("named"), bool) else None,
            "where_as_written": where,
            "district_guess": guess,
            "relation": _pick(item.get("relation"), relations, "unclear"),
            "first_hand": _pick(item.get("first_hand"), hand, "unclear"),
            "stance": _pick(item.get("stance"), stances, "neutral"),
            **details,
            "confidence": confidence,
            "logic_version": logic["logic_version"],
            "model": model,
        })
    for i, r in enumerate(reports):
        r["report_id"] = f"{r['review_id']}#{logic['logic_version']}#{i:02d}"
    return facts, reports, drops


# --------------------------------------------------------------------------- storage

def paths(version: str) -> dict[str, Path]:
    return {
        "reports": OUT_DIR / f"visitor_reports_{version}.csv",
        "understood": OUT_DIR / f"understood_{version}.csv",
        "raw": OUT_DIR / f"llm_raw_{version}.jsonl",
        "log": OUT_DIR / f"understand_log_{version}.json",
    }


def already_understood(version: str) -> set[str]:
    path = paths(version)["understood"]
    if not path.exists():
        return set()
    done = pd.read_csv(path, dtype={"review_id": str})
    return set(done.loc[done["status"].isin(["ok", "skipped_empty"]), "review_id"])


def _append_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        if new:
            writer.writeheader()
        writer.writerows(rows)


def cache_key(version: str, model: str, ids: list[str]) -> str:
    return hashlib.sha1(f"{version}|{model}|{','.join(ids)}".encode()).hexdigest()


def load_raw_cache(version: str) -> dict[str, str]:
    path = paths(version)["raw"]
    cache: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                entry = json.loads(line)
                cache[entry["key"]] = entry["raw"]
    return cache


# --------------------------------------------------------------------------- run

def understand(sample: pd.DataFrame, logic: dict, districts: list[str], llm, *,
               ask=None, now=None) -> dict:
    """Process every review in `sample` not yet understood under this logic version.

    `llm` is an llm_client.LLM; `ask(llm, prompt, max_tokens)` returns (answer, raw)
    and is replaceable in tests. Results are appended as each call finishes, so
    an interrupted run loses nothing that was paid for.
    """
    import llm_client

    cfg = logic["batch"]
    retries = int(cfg.get("retries_per_call", 4))
    effort = cfg.get("reasoning_effort") or None
    ask = ask or (lambda client, prompt, max_tokens: llm_client.call_json(
        client, prompt, max_tokens, retries, salvage=True, reasoning_effort=effort))
    now = now or (lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    version = logic["logic_version"]
    p = paths(version)
    done = already_understood(version)
    todo = sample[~sample["review_id"].isin(done)]
    cache = load_raw_cache(version)
    district_set = set(districts)
    log = {"logic_version": version, "model": llm.model, "reviews_in_sample": len(sample),
           "already_done": len(sample) - len(todo), "calls": 0, "cached_calls": 0,
           "reviews_ok": 0, "reviews_failed": 0, "reports": 0, "drops": Counter(),
           "reports_by_kind": Counter(), "reports_by_language": Counter()}
    pause = float(logic["batch"]["seconds_between_calls"])
    max_tokens = int(logic["batch"]["max_output_tokens"])

    short = todo[too_short(todo, logic)]
    if not short.empty:
        _append_csv(p["understood"], [
            {"review_id": i, "logic_version": version, "model": llm.model, "status": "skipped_empty",
             "n_reports": 0, "processed_at": now()} for i in short["review_id"]], UNDERSTOOD_COLUMNS)
    log["skipped_as_empty"] = len(short)
    todo = todo[~too_short(todo, logic)]

    # A queue, not fixed batches: a review the answer left out (for example because the
    # answer was cut off at its length limit) goes to the front and rides along in the next
    # request, instead of being marked failed. After `max_misses` it is recorded as failed.
    per_call = int(cfg["reviews_per_call"])
    max_misses = int(cfg.get("max_misses_per_review", 2))
    max_calls = cfg.get("max_calls_per_run")
    max_calls = int(max_calls) if max_calls else None
    stop_after_failures = int(cfg.get("stop_after_failed_calls_in_a_row", 3))
    rows_by_id = {r["review_id"]: r for _, r in todo.iterrows()}
    queue = list(todo["review_id"])
    misses: Counter = Counter()
    failed_in_a_row = 0

    while queue:
        if max_calls is not None and log["calls"] + log.get("calls_failed", 0) >= max_calls:
            log["stopped_early"] = (f"reached {max_calls} requests, this run's limit; "
                                    f"{len(queue)} reviews wait for the next run")
            print(f"  stopped: {log['stopped_early']}")
            break
        ids, queue = queue[:per_call], queue[per_call:]
        batch = pd.DataFrame([rows_by_id[i] for i in ids])
        key = cache_key(version, llm.model, ids)
        answer = None
        truncated = False
        if key in cache:
            try:
                answer = llm_client.parse_json_object(cache[key])
            except ValueError:
                answer = None
            answered = {str(r.get("id")) for r in (answer or {}).get("reviews") or [] if isinstance(r, dict)}
            if answer is not None and set(ids) <= answered:
                log["cached_calls"] += 1
            else:
                answer = None  # an incomplete saved answer is asked again, not reused
        if answer is None:
            prompt = build_prompt(batch, logic, districts)
            try:
                answer, raw = ask(llm, prompt, max_tokens)
            except llm_client.QuotaExhausted as exc:
                # Nothing is marked failed: these reviews stay on the to-do list.
                print(f"  stopped: {exc}")
                log["stopped_early"] = str(exc)
                break
            except Exception as exc:  # noqa: BLE001 - the service failed even after waiting
                failed_in_a_row += 1
                log["calls_failed"] = log.get("calls_failed", 0) + 1
                print(f"  request failed ({failed_in_a_row} in a row): {str(exc)[:160]}")
                if failed_in_a_row >= stop_after_failures:
                    # The service is down or refusing; trying more only spends the allowance.
                    log["stopped_early"] = (f"{failed_in_a_row} requests in a row failed: {str(exc)[:160]}. "
                                            "Nothing was lost; run again later and it carries on.")
                    print(f"  stopped: {log['stopped_early']}")
                    break
                queue = ids + queue  # nothing recorded as failed; asked again next
                continue
            failed_in_a_row = 0
            log["calls"] += 1
            truncated = bool(answer.pop("_truncated", False))
            if truncated:
                log["answers_cut_off"] = log.get("answers_cut_off", 0) + 1
            with open(p["raw"], "a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "ids": ids, "model": llm.model, "at": now(),
                                    "truncated": truncated, "raw": raw}, ensure_ascii=False) + "\n")
            if pause and queue:
                time.sleep(pause)

        by_id = {str(r.get("id")): r for r in (answer.get("reviews") or []) if isinstance(r, dict)}
        rows, facts_rows, again = [], [], []
        for _, row in batch.iterrows():
            item = by_id.get(row["review_id"])
            if item is None:
                misses[row["review_id"]] += 1
                if misses[row["review_id"]] < max_misses:
                    again.append(row["review_id"])
                    continue
                facts_rows.append({"review_id": row["review_id"], "logic_version": version,
                                   "model": llm.model, "status": "missing_in_answer", "processed_at": now()})
                log["reviews_failed"] += 1
                continue
            facts, reports, drops = validate_review(row, item, logic, district_set, llm.model)
            rows.extend(reports)
            log["drops"].update(drops)
            log["reports_by_kind"].update(r["kind"] for r in reports)
            log["reports_by_language"][row["language"]] += len(reports)
            facts_rows.append({"review_id": row["review_id"], "logic_version": version, "model": llm.model,
                               "status": "ok", **facts, "n_reports": len(reports),
                               "n_dropped": sum(drops.values()), "processed_at": now()})
            log["reviews_ok"] += 1
        _append_csv(p["reports"], rows, REPORT_COLUMNS)
        _append_csv(p["understood"], facts_rows, UNDERSTOOD_COLUMNS)
        log["reports"] += len(rows)
        queue = again + queue
        if again and len(again) == len(ids):
            # Nothing came back at all: a smaller request has a better chance.
            per_call = max(5, per_call // 2)
        note = (" (answer cut off or broken; the rest go into the next request)" if truncated
                else " (some left out of the answer; they go into the next request)") if again else ""
        print(f"  request {log['calls']}: {len(ids) - len(again)}/{len(ids)} answered{note}; "
              f"{log['reviews_ok']}/{len(todo)} read in total, {log['reports']} reports", flush=True)

    log = {k: (dict(v) if isinstance(v, Counter) else v) for k, v in log.items()}
    log["finished_at"] = now()
    p["log"].write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return log


def import_answers(sample: pd.DataFrame, logic: dict, districts: list[str], answers: dict, reader: str,
                   now=None) -> dict:
    """Load answers written outside the API (for example by a person or an assistant reading the
    reviews directly), in the same {"reviews": [...]} shape the model returns.

    They go through exactly the same checks as a model's answer (validate_review): anything not
    word for word in the review is dropped. `reader` is recorded as the model on every report, so
    it is always visible who read what.
    """
    import copy

    by_id = {str(r.get("id")): r for r in answers.get("reviews") or [] if isinstance(r, dict)}
    subset = sample[sample["review_id"].isin(by_id)]
    quiet = copy.deepcopy(logic)
    quiet["batch"]["seconds_between_calls"] = 0
    id_pattern = re.compile(r'"id": "([^"]+)"')

    def ask(_llm, prompt, _max_tokens):
        ids = id_pattern.findall(prompt)
        answer = {"reviews": [by_id[i] for i in ids if i in by_id]}
        return answer, json.dumps(answer, ensure_ascii=False)

    class Reader:
        model = reader

    return understand(subset, quiet, districts, Reader(), ask=ask, now=now)


# --------------------------------------------------------------------------- check sheet

def write_check_sheet(sample: pd.DataFrame, version: str, out: Path) -> int:
    """One block per review: the review, then each report, with columns for a person to fill."""
    p = paths(version)
    reports = (pd.read_csv(p["reports"], dtype={"review_id": str}) if p["reports"].exists()
               else pd.DataFrame(columns=REPORT_COLUMNS))
    facts = (pd.read_csv(p["understood"], dtype={"review_id": str}).drop_duplicates("review_id", keep="last")
             .set_index("review_id") if p["understood"].exists() else pd.DataFrame())
    columns = ["review_id", "place", "language", "review (as written)", "went themselves?", "looks copied?",
               "found (as written)", "meaning", "kind", "relation", "where", "district guess",
               "recommends/warns", "details", "RIGHT? (yes/no/partly)", "WHAT IS WRONG", "WHAT IT MISSED"]
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        for _, row in sample.iterrows():
            rid = row["review_id"]
            fr = facts.loc[rid] if rid in facts.index else None
            status = fr["status"] if fr is not None else "not processed yet"
            writer.writerow([rid, row["place_name"], row["language"], row["text"],
                             fr["first_hand_visit"] if fr is not None and status == "ok" else status,
                             fr["looks_copied"] if fr is not None and status == "ok" else "",
                             "", "", "", "", "", "", "", "", "", "", ""])
            mine = reports[reports["review_id"] == rid]
            if mine.empty and status == "ok":
                writer.writerow(["", "", "", "", "", "", "(nothing found)", "", "", "", "", "", "", "", "", "", ""])
            for _, r in mine.iterrows():
                details = "; ".join(f"{k}: {r[f'detail_{k}']}" for k in DETAIL_KEYS
                                    if isinstance(r.get(f"detail_{k}"), str))
                writer.writerow(["", "", "", "", "", "", r["text_as_written"], r.get("english_gloss") or "",
                                 r["kind"], r["relation"], r.get("where_as_written") or "",
                                 r["district_guess"], r["stance"], details, "", "", ""])
                n += 1
    return n


# --------------------------------------------------------------------------- CLI

def _sample(name: str, corpus: pd.DataFrame) -> pd.DataFrame:
    if name == "all":
        return corpus
    path = OUT_DIR / f"{name}_sample.csv"
    if not path.exists():
        raise SystemExit(f"No {name} sample yet. Run with --{name}-sample first.")
    ids = pd.read_csv(path, dtype={"review_id": str})["review_id"].tolist()
    return corpus.set_index("review_id").loc[ids].reset_index()


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", line_buffering=True)  # progress shows as it happens
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--logic", help="logic version (default: config/logic/current.txt)")
    ap.add_argument("--sample", choices=["pilot", "teach", "all"], default="pilot")
    ap.add_argument("--pilot-sample", action="store_true", help="choose the pilot reviews (free)")
    ap.add_argument("--teach-sample", type=int, metavar="N",
                    help="choose N reviews for the big model to label once, to train the small model (free)")
    ap.add_argument("--estimate", action="store_true", help="calls and tokens a run would use (free)")
    ap.add_argument("--show-prompt", action="store_true", help="print the first call's exact text (free)")
    ap.add_argument("--run", action="store_true", help="call the AI model (uses quota)")
    ap.add_argument("--allow-paid", action="store_true", help="confirm that --run may use quota")
    ap.add_argument("--preflight", action="store_true",
                    help="check the key and the model without generating anything (free)")
    ap.add_argument("--max-calls", type=int, help="stop after this many requests (default: the rules file's)")
    ap.add_argument("--pipeline", action="store_true",
                    help="as a weekly pipeline step: newest reviews first, and no key or a failing service "
                         "ends the step cleanly (nothing is lost; the next run carries on)")
    ap.add_argument("--check-sheet", action="store_true", help="write data/v2/pilot_check_sheet.csv (free)")
    ap.add_argument("--import-answers", metavar="JSON", help="load answers read outside the API (free)")
    ap.add_argument("--reader", default="claude-session", help="who read them, recorded on every report")
    ap.add_argument("--show-batch", type=int, metavar="N", help="print the Nth batch of reviews still to read (free)")
    args = ap.parse_args(argv)

    logic = load_logic(args.logic)
    districts = load_districts()
    corpus = load_corpus()

    if args.pilot_sample:
        sample = pilot_sample(corpus, logic, reviews_mentioning_other_places())
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        sample.to_csv(OUT_DIR / "pilot_sample.csv", index=False, encoding="utf-8")
        print(f"pilot sample: {len(sample)} reviews -> {OUT_DIR / 'pilot_sample.csv'}")
        print("  by language:", sample["language"].value_counts().to_dict())
        print("  hotels:", int((sample["place_kind"] == "accommodation").sum()),
              " short:", int((sample["text"].str.len() < logic["pilot"]["short_review_chars"]).sum()),
              " mention other places:", int(sample["review_id"].isin(reviews_mentioning_other_places()).sum()))
        return 0

    if args.teach_sample:
        pilot_path = OUT_DIR / "pilot_sample.csv"
        first = pd.read_csv(pilot_path, dtype={"review_id": str})["review_id"].tolist() if pilot_path.exists() else []
        sample = teach_sample(corpus, logic, args.teach_sample, first)
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        sample.to_csv(OUT_DIR / "teach_sample.csv", index=False, encoding="utf-8")
        print(f"teach sample: {len(sample)} reviews from {sample['place_name'].nunique()} places "
              f"-> {OUT_DIR / 'teach_sample.csv'}")
        print("  by language:", sample["language"].value_counts().to_dict())
        print("  reviews per place: min", int(sample.groupby("place_name").size().min()),
              "max", int(sample.groupby("place_name").size().max()))
        return 0

    if args.max_calls:
        logic["batch"]["max_calls_per_run"] = args.max_calls
    if args.preflight:
        import llm_client
        print(llm_client.preflight(llm_client.connect()))
        return 0
    sample = _sample(args.sample, corpus)
    if args.pipeline and "review_date" in sample.columns:
        # What travellers wrote most recently is read first; older reviews follow in later runs.
        sample = sample.sort_values("review_date", ascending=False, na_position="last", kind="stable")
    if args.show_prompt:
        print(build_prompt(sample.head(int(logic["batch"]["reviews_per_call"])), logic, districts))
        return 0
    if args.import_answers:
        answers = json.loads(Path(args.import_answers).read_text(encoding="utf-8"))
        log = import_answers(sample, logic, districts, answers, args.reader)
        print(json.dumps(log, ensure_ascii=False, indent=2))
        return 0
    if args.show_batch is not None:
        todo = sample[~sample["review_id"].isin(already_understood(logic["logic_version"]))]
        todo = todo[~too_short(todo, logic)]
        size = int(logic["batch"]["reviews_per_call"])
        part = todo.iloc[args.show_batch * size: (args.show_batch + 1) * size]
        for _, r in part.iterrows():
            print(json.dumps({"id": r["review_id"], "place": r["place_name"], "district": r.get("district"),
                              "kind": r.get("place_kind"), "lang": r["language"],
                              "text": r["text"][: int(logic["batch"]["max_review_chars"])]}, ensure_ascii=False))
        print(f"-- batch {args.show_batch}: {len(part)} of {len(todo)} still to read")
        return 0
    if args.check_sheet:
        out = OUT_DIR / "pilot_check_sheet.csv"
        n = write_check_sheet(sample, logic["logic_version"], out)
        print(f"check sheet: {len(sample)} reviews, {n} reports -> {out}")
        return 0

    todo = sample[~sample["review_id"].isin(already_understood(logic["logic_version"]))]
    est = estimate(todo, logic, districts)
    import llm_client

    provider, model = llm_client.which_provider()
    est["provider"], est["model"] = provider or "none (no key set)", model
    est["logic_version"] = logic["logic_version"]
    print(json.dumps(est, ensure_ascii=False, indent=2))
    if not args.run:
        return 0
    if not args.allow_paid:
        print("\nNot started: this uses AI quota. Re-run with --allow-paid once it has been approved.")
        return 2
    if todo.empty:
        print("Nothing to do: every review in this sample is already understood under this logic version.")
        return 0
    try:
        llm = llm_client.connect()
    except llm_client.NoKey as exc:
        if args.pipeline:
            print(f"skipped: {exc}")
            return 0
        raise
    log = understand(sample, logic, districts, llm)
    print(json.dumps(log, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
