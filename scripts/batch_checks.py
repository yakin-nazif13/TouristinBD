"""
Integrity checks for every batch of reviews before it joins the corpus.

`add_reviews.py` calls `check_batch` after it has mapped an export's columns and
before it writes `data/real_reviews_<name>.csv`. Nothing a check finds is fixed
silently: rows are flagged, set aside, or the whole batch is stopped, and every
decision is written to `data/batch_reports/<name>.json` so a person can see why.

Row checks (one or more flags per row, joined with ";" in `integrity_flags`):

    encoding        mojibake (UTF-8 read as Latin-1/cp1252), a U+FFFD replacement
                    character inside a word, control characters, or "????"
                    where Bangla was. The row is QUARANTINED: it never enters
                    the corpus, and is written to
                    data/batch_reports/<name>_quarantine.csv instead.
    bangla_broken   Bangla vowel signs or a hasanta at the start of words (3+
                    and 5%+ of its Bangla words), which only happens when the
                    text was cut or re-encoded. Quarantined, like encoding.
    lost_symbol     a U+FFFD standing alone between words: an emoji lost
                    upstream. The words are intact, so the row is kept.
    bangla_minor    one or two damaged Bangla words in a readable review. Kept.
    translation_only the export gave no separate original text, so the
                    reviewer's own words cannot be shown or counted as Bangla
                    evidence. Kept, but flagged.
    no_words        empty, or emoji/punctuation only, and no star rating either.
                    Kept (Phase 2 drops anything under 10 characters anyway),
                    but counted.
    rating_only     a star rating without text (most Google Maps reviews).
                    Normal: kept, counted, never a reason to hold a batch.
    duplicate_text  the same long text appears more than once in this batch.

Batch verdicts:

    reject   more than REJECT_ENCODING_SHARE of rows are quarantined, which
             means the whole export was decoded wrongly. Nothing is written;
             re-export the file as UTF-8.
    hold     something is unusual (see HOLD_RULES); the batch is written only
             if a person passes --accept-warnings (or accepts it in the admin
             panel), and the reason is kept in the report.
    pass     nothing unusual.

Each kept row also gets `text_sha256`: a fingerprint of the text exactly as
collected. `verify_fingerprints()` recomputes it for every batch file, so if any
step (or any AI model) ever rewrites a review, the test suite says which one.

Run directly to check an export without importing it:

    .venv/bin/python scripts/batch_checks.py path/to/export.csv
    .venv/bin/python scripts/batch_checks.py --verify      # fingerprints of every batch
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))

# --- thresholds (shares of the batch, 0-1) ----------------------------------
REJECT_ENCODING_SHARE = 0.05   # >5% unreadable rows: the export itself is broken
HOLD_RULES = {
    # rule name: (share threshold, plain-language reason)
    "translation_only": (0.50, "over half the rows have no separate original text, so they cannot be confirmed as the reviewer's own words (Google may have translated them)"),
    "no_words": (0.30, "over 30% of rows are empty or emoji-only"),
    "duplicate_text": (0.20, "over 20% of rows repeat another row's text"),
    "quarantined": (0.01, "some rows have broken encoding or broken Bangla"),
}
DRIFT_GROUNDING_JUMP = 0.15    # extraction drop rate rising by >15 points is an alarm
SPOTCHECK_SIZE = 20
SPOTCHECK_SEED = 42
DUPLICATE_MIN_CHARS = 40       # "Nice place" twice is normal; a paragraph twice is not

QUARANTINE_FLAGS = {"encoding", "bangla_broken"}

# --- detectors ---------------------------------------------------------------
# Bangla UTF-8 bytes read as Latin-1/cp1252 come out as "à¦"/"à§"; Latin
# accents come out as "Ã©", smart quotes as "â€™".
MOJIBAKE_RE = re.compile(r"à¦|à§|Ã[\u0080-¿]|â€[\u0080-¿™œ˜“”]")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
LOST_SCRIPT_RE = re.compile(r"\?{4,}")
BENGALI_RE = re.compile(r"[ঀ-৿]")
# A Bangla word never starts with a dependent vowel sign (া-ৌ), hasanta (্),
# nukta (়) or the au length mark (ৗ). Two or more of these in one review means
# the text was cut mid-character or re-encoded.
BROKEN_BANGLA_RE = re.compile(r"(?:^|[\s\"'(\[])[়া-ৄেৈো-্ৗ]")
BROKEN_BANGLA_MIN = 3          # at least this many damaged word starts...
BROKEN_BANGLA_SHARE = 0.05     # ...and at least 5% of the review's Bangla words
# U+FFFD between two letters means a character inside a word was destroyed.
# Standing alone between words it is almost always an emoji lost upstream
# ("visited so far �."), and the review itself is intact.
REPLACEMENT_IN_WORD_RE = re.compile(r"[^\W\d_]�+[^\W\d_]")
WORD_RE = re.compile(r"[^\W\d_]", re.UNICODE)


def fingerprint(text: object) -> str:
    """SHA-256 of a review's text exactly as collected (empty string for missing)."""
    value = "" if text is None or (isinstance(text, float) and pd.isna(text)) or text is pd.NA else str(text)
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def fingerprint_source(df: pd.DataFrame) -> pd.Series:
    """The text a fingerprint covers: the reviewer's own words when kept, else the review text."""
    if "review_text_original" in df.columns:
        return df["review_text_original"].where(df["review_text_original"].notna(), df["review_text"])
    return df["review_text"]


def row_flags(text: object, original: object, original_language: object, has_original_column: bool,
              has_rating: bool = False) -> list[str]:
    flags: list[str] = []
    body = "" if pd.isna(text) else str(text)
    own = None if (original is None or pd.isna(original)) else str(original)
    checked = " ".join(t for t in (body, own or "") if t)
    if MOJIBAKE_RE.search(checked) or CONTROL_RE.search(checked) or REPLACEMENT_IN_WORD_RE.search(checked):
        flags.append("encoding")
    lang = "" if original_language is None or pd.isna(original_language) else str(original_language)
    if "encoding" in flags:
        pass
    elif own and lang.lower().startswith("bn") and LOST_SCRIPT_RE.search(own) \
            and not BENGALI_RE.search(own):
        flags.append("encoding")  # a Bangla review whose letters became question marks
    elif "�" in checked:
        flags.append("lost_symbol")  # an emoji or symbol lost upstream; the words are intact
    if own:
        broken = len(BROKEN_BANGLA_RE.findall(own))
        bangla_words = sum(1 for w in own.split() if BENGALI_RE.search(w))
        if broken >= BROKEN_BANGLA_MIN and broken >= BROKEN_BANGLA_SHARE * max(bangla_words, 1):
            flags.append("bangla_broken")
        elif broken:
            flags.append("bangla_minor")  # one or two damaged words in an otherwise readable review
    if not WORD_RE.search(own or body):
        # A star rating with no text (most Google Maps reviews) is a normal rating, not broken text,
        # and there is nothing to translate: it never counts towards a hold.
        flags.append("rating_only" if has_rating else "no_words")
    elif not has_original_column or own is None:
        flags.append("translation_only")
    return flags


@dataclass
class BatchReport:
    batch: str
    checked_at: str
    rows_in: int
    verdict: str = "pass"
    rows_kept: int = 0
    rows_quarantined: int = 0
    flag_counts: dict = field(default_factory=dict)
    shares: dict = field(default_factory=dict)
    reasons: list = field(default_factory=list)
    language_mix: dict = field(default_factory=dict)
    examples: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def check_batch(df: pd.DataFrame, batch: str) -> tuple[pd.DataFrame, pd.DataFrame, BatchReport]:
    """Flag every row, set aside unreadable ones, and decide pass / hold / reject.

    `df` is the batch after add_reviews has mapped its columns (review_text,
    optionally review_text_original and original_language). Returns
    (rows to keep, rows quarantined, report). Kept rows gain `integrity_flags`
    and `text_sha256`. Nothing in the review text is changed.
    """
    report = BatchReport(batch=batch, checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         rows_in=len(df))
    if df.empty:
        return df.copy(), df.copy(), report

    has_original = "review_text_original" in df.columns
    original = df["review_text_original"] if has_original else pd.Series(pd.NA, index=df.index)
    language = df["original_language"] if "original_language" in df.columns else pd.Series(pd.NA, index=df.index)

    rated = (pd.to_numeric(df["review_rating"], errors="coerce").notna() if "review_rating" in df.columns
             else pd.Series(False, index=df.index))
    flags = [row_flags(t, o, lang, has_original, r)
             for t, o, lang, r in zip(df["review_text"], original, language, rated)]

    basis = fingerprint_source(df).fillna("").astype(str).str.strip()
    long_dupes = basis.str.len().ge(DUPLICATE_MIN_CHARS) & basis.duplicated(keep="first")
    for i, dup in enumerate(long_dupes):
        if dup:
            flags[i].append("duplicate_text")

    out = df.copy()
    out["integrity_flags"] = [";".join(f) for f in flags]
    out["text_sha256"] = fingerprint_source(df).map(fingerprint)
    quarantine_mask = pd.Series([bool(QUARANTINE_FLAGS & set(f)) for f in flags], index=df.index)
    kept, quarantined = out[~quarantine_mask], out[quarantine_mask]

    counts: dict[str, int] = {}
    for f in flags:
        for name in f:
            counts[name] = counts.get(name, 0) + 1
    n = len(df)
    report.flag_counts = dict(sorted(counts.items()))
    report.rows_kept, report.rows_quarantined = len(kept), len(quarantined)
    report.shares = {name: round(c / n, 4) for name, c in report.flag_counts.items()}
    report.shares["quarantined"] = round(len(quarantined) / n, 4)

    bangla = basis.map(lambda t: bool(BENGALI_RE.search(t)))
    report.language_mix = {"bangla_script": int(bangla.sum()), "other": int((~bangla).sum())}
    for name in ("encoding", "bangla_broken", "translation_only", "duplicate_text"):
        sample = [str(basis[i])[:120] for i, f in zip(df.index, flags) if name in f][:3]
        if sample:
            report.examples[name] = sample

    if report.shares["quarantined"] > REJECT_ENCODING_SHARE:
        report.verdict = "reject"
        report.reasons.append(
            f"{len(quarantined)} of {n} rows ({report.shares['quarantined']:.0%}) are unreadable: the export "
            "was probably saved or opened in the wrong encoding. Re-export it as UTF-8."
        )
        return kept, quarantined, report

    for name, (threshold, reason) in HOLD_RULES.items():
        share = report.shares.get(name, 0.0)
        if share > threshold:
            report.verdict = "hold"
            report.reasons.append(f"{reason} ({share:.0%})")
    return kept, quarantined, report


def spotcheck_sample(kept: pd.DataFrame, size: int = SPOTCHECK_SIZE) -> pd.DataFrame:
    """A fixed random sample for a person to read: original beside the analysis text."""
    columns = [c for c in ("review_id", "place_name", "review_text_original", "review_text",
                           "original_language", "integrity_flags") if c in kept.columns]
    sample = kept.sample(n=min(size, len(kept)), random_state=SPOTCHECK_SEED)[columns].copy()
    sample["looks_right"] = ""   # filled by a person: yes / no
    sample["note"] = ""
    return sample


# --- files a batch leaves behind ---------------------------------------------
def reports_dir(data_dir: Path | None = None) -> Path:
    return (data_dir or DATA_DIR) / "batch_reports"


def ledger_path(data_dir: Path | None = None) -> Path:
    return (data_dir or DATA_DIR) / "batch_ledger.csv"


LEDGER_COLUMNS = ["batch", "file", "status", "verdict", "rows_kept", "rows_quarantined", "reasons", "at_utc", "by"]


def write_reports(report: BatchReport, kept: pd.DataFrame, quarantined: pd.DataFrame,
                  data_dir: Path | None = None) -> dict[str, Path]:
    folder = reports_dir(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    paths = {"report": folder / f"{report.batch}.json"}
    paths["report"].write_text(json.dumps(report.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    if not quarantined.empty:
        paths["quarantine"] = folder / f"{report.batch}_quarantine.csv"
        quarantined.to_csv(paths["quarantine"], index=False)
    if not kept.empty:
        paths["spotcheck"] = folder / f"{report.batch}_spotcheck.csv"
        spotcheck_sample(kept).to_csv(paths["spotcheck"], index=False)
    return paths


def record(batch: str, status: str, report: BatchReport | None = None, file: str = "",
           by: str = "command line", data_dir: Path | None = None) -> None:
    """Append one line to the batch ledger: added, held, rejected, undone, restored."""
    path = ledger_path(data_dir)
    row = {
        "batch": batch, "file": file, "status": status,
        "verdict": report.verdict if report else "",
        "rows_kept": report.rows_kept if report else "",
        "rows_quarantined": report.rows_quarantined if report else "",
        "reasons": " | ".join(report.reasons) if report else "",
        "at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "by": by,
    }
    frame = pd.DataFrame([row], columns=LEDGER_COLUMNS)
    frame.to_csv(path, mode="a", header=not path.exists(), index=False)


def read_ledger(data_dir: Path | None = None) -> pd.DataFrame:
    path = ledger_path(data_dir)
    if not path.exists():
        return pd.DataFrame(columns=LEDGER_COLUMNS)
    return pd.read_csv(path, dtype=str).fillna("")


# --- held batches, undo and restore -------------------------------------------
# A held batch waits in data/held_batches/ until a person accepts it. An undone
# batch moves to data/batch_trash/. Nothing is ever deleted, so every step can
# be reversed, and the ledger says who did what and when.
def held_dir(data_dir: Path | None = None) -> Path:
    return (data_dir or DATA_DIR) / "held_batches"


def trash_dir(data_dir: Path | None = None) -> Path:
    return (data_dir or DATA_DIR) / "batch_trash"


def batch_file(batch: str) -> str:
    return f"real_reviews_{batch}.csv"


def _move(src: Path, dst_dir: Path) -> Path:
    if not src.exists():
        raise FileNotFoundError(f"{src.name} not found in {src.parent.name}/")
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / src.name
    if dst.exists():
        raise FileExistsError(f"{dst.name} already exists in {dst_dir.name}/")
    src.replace(dst)
    return dst


def hold(kept: pd.DataFrame, report: BatchReport, data_dir: Path | None = None, by: str = "command line") -> Path:
    path = held_dir(data_dir) / batch_file(report.batch)
    path.parent.mkdir(parents=True, exist_ok=True)
    kept.to_csv(path, index=False)
    record(report.batch, "held", report, file=path.name, by=by, data_dir=data_dir)
    return path


def accept_held(batch: str, data_dir: Path | None = None, by: str = "command line") -> Path:
    """Move a held batch into the corpus folder. Phase 2 must be re-run afterwards."""
    root = data_dir or DATA_DIR
    if (root / batch_file(batch)).exists():
        raise FileExistsError(f"{batch_file(batch)} is already in the corpus")
    dst = _move(held_dir(root) / batch_file(batch), root)
    record(batch, "accepted", file=dst.name, by=by, data_dir=root)
    return dst


def undo(batch: str, data_dir: Path | None = None, by: str = "command line") -> Path:
    """Take a batch out of the corpus (kept in data/batch_trash/). Phase 2 must be re-run afterwards."""
    root = data_dir or DATA_DIR
    dst = _move(root / batch_file(batch), trash_dir(root))
    record(batch, "undone", file=dst.name, by=by, data_dir=root)
    return dst


def restore(batch: str, data_dir: Path | None = None, by: str = "command line") -> Path:
    """Put an undone batch back. Phase 2 must be re-run afterwards."""
    root = data_dir or DATA_DIR
    dst = _move(trash_dir(root) / batch_file(batch), root)
    record(batch, "restored", file=dst.name, by=by, data_dir=root)
    return dst


def decisions_path(data_dir: Path | None = None) -> Path:
    return (data_dir or DATA_DIR) / "batch_decisions.json"


def apply_decisions(data_dir: Path | None = None) -> list[str]:
    """Carry out accept / undo / restore decisions made in the admin panel of the
    live site (which cannot move files itself). Each is marked done or failed."""
    path = decisions_path(data_dir)
    if not path.exists():
        return []
    decisions = json.loads(path.read_text(encoding="utf-8"))
    actions = {"accept": accept_held, "undo": undo, "restore": restore}
    done = []
    for d in decisions:
        if d.get("applied"):
            continue
        fn = actions.get(d.get("action"))
        try:
            if fn is None:
                raise ValueError("unknown action")
            fn(d["batch"], data_dir, by=d.get("by", "admin panel"))
            d["applied"] = "done " + datetime.now(timezone.utc).isoformat(timespec="seconds")
        except (FileNotFoundError, FileExistsError, ValueError) as exc:
            d["applied"] = f"failed: {exc}"
        done.append(f"{d.get('action')} {d.get('batch')}: {d['applied']}")
    path.write_text(json.dumps(decisions, indent=2) + "\n", encoding="utf-8")
    return done


def list_batches(data_dir: Path | None = None) -> list[dict]:
    """Every batch the system knows about: in the corpus, held, or undone, with its last report."""
    root = data_dir or DATA_DIR
    found: list[dict] = []
    for state, folder in (("in corpus", root), ("held", held_dir(root)), ("undone", trash_dir(root))):
        for path in sorted(folder.glob("real_reviews_*.csv")):
            name = path.stem[len("real_reviews_"):]
            report_path = reports_dir(root) / f"{name}.json"
            report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else None
            try:
                rows = len(pd.read_csv(path, usecols=["review_id"]))
            except (ValueError, pd.errors.EmptyDataError):
                rows = 0
            found.append({
                "batch": name, "state": state, "rows": int(rows),
                "verdict": report["verdict"] if report else None,
                "reasons": report["reasons"] if report else [],
                "checked": report is not None,
                "spotcheck": (reports_dir(root) / f"{name}_spotcheck.csv").exists(),
                "quarantined": report["rows_quarantined"] if report else None,
            })
    return found


def read_spotcheck(batch: str, data_dir: Path | None = None) -> pd.DataFrame:
    path = reports_dir(data_dir) / f"{batch}_spotcheck.csv"
    if not path.exists():
        raise FileNotFoundError(f"no spot-check sample for {batch}")
    return pd.read_csv(path, dtype=str).fillna("")


# --- fingerprints and drift --------------------------------------------------
def verify_fingerprints(data_dir: Path | None = None) -> list[str]:
    """Recompute every batch's fingerprints. Returns one line per altered review."""
    problems: list[str] = []
    for path in sorted((data_dir or DATA_DIR).glob("real_reviews_*.csv")):
        df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
        if "text_sha256" not in df.columns:
            continue  # batches imported before fingerprints existed
        recomputed = fingerprint_source(df).map(fingerprint)
        for rid, stored, now in zip(df["review_id"], df["text_sha256"], recomputed):
            if stored != now:
                problems.append(f"{path.name}: review {rid} has changed since it was collected")
    return problems


def grounding_drift(previous: dict | None, current: dict) -> str | None:
    """Alarm text if the extractor suddenly throws away many more candidates than last run."""
    if not previous:
        return None
    before = (previous.get("grounding") or {}).get("drop_rate")
    after = (current.get("grounding") or {}).get("drop_rate")
    if before is None or after is None:
        return None
    if after - before > DRIFT_GROUNDING_JUMP:
        return (f"grounding drop rate rose from {before:.0%} to {after:.0%}: the extractor is proposing many "
                "places or foods that are not in the review text. Check the model or prompt before trusting "
                "this run.")
    return None


# --- command line --------------------------------------------------------------
def _print_report(report: BatchReport) -> None:
    print(f"  verdict: {report.verdict.upper()}  ({report.rows_kept} kept, {report.rows_quarantined} set aside, "
          f"of {report.rows_in})")
    for name, count in report.flag_counts.items():
        print(f"    {name}: {count} ({report.shares[name]:.0%})")
    for reason in report.reasons:
        print(f"    ! {reason}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", nargs="?", help="an export already in the corpus's column names")
    parser.add_argument("--verify", action="store_true", help="recompute the fingerprints of every batch file")
    parser.add_argument("--list", action="store_true", help="every batch: in the corpus, held, or undone")
    parser.add_argument("--accept", metavar="BATCH", help="move a held batch into the corpus")
    parser.add_argument("--undo", metavar="BATCH", help="take a batch out of the corpus (kept in data/batch_trash/)")
    parser.add_argument("--restore", metavar="BATCH", help="put an undone batch back")
    parser.add_argument("--apply-decisions", action="store_true",
                        help="carry out accept/undo/restore decisions queued from the live site's admin panel")
    args = parser.parse_args()
    if args.apply_decisions:
        done = apply_decisions()
        print("\n".join(done) if done else "no batch decisions waiting")
        return 0
    for action, fn in (("accept", accept_held), ("undo", undo), ("restore", restore)):
        name = getattr(args, action)
        if name:
            try:
                moved = fn(name)
            except (FileNotFoundError, FileExistsError) as exc:
                print(f"error: {exc}")
                return 1
            print(f"{action}: {name} -> {moved.parent.name}/{moved.name}")
            print("Next: re-run scripts/run_phase2_preprocessing.py (or the pipeline from the admin panel).")
            return 0
    if args.list:
        for b in list_batches():
            print(f"  {b['state']:<10} {b['batch']:<28} {b['rows']:>6} rows  verdict={b['verdict'] or 'not checked'}")
        return 0
    if args.verify:
        problems = verify_fingerprints()
        for line in problems:
            print(f"  ALTERED  {line}")
        print("all fingerprints match" if not problems else f"{len(problems)} review(s) altered")
        return 1 if problems else 0
    if not args.csv:
        parser.error("give an export to check, or --verify")
    df = pd.read_csv(args.csv)
    if "review_text" not in df.columns:
        print("error: the file has no review_text column; run it through add_reviews.py --dry-run instead")
        return 1
    _, _, report = check_batch(df, Path(args.csv).stem)
    _print_report(report)
    return {"pass": 0, "hold": 2, "reject": 1}[report.verdict]


if __name__ == "__main__":
    sys.exit(main())
