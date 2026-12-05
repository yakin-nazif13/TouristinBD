"""
Add a new batch of scraped reviews to the corpus.

This is the front door for new data. Point it at a fresh export and it will
normalize the columns, fill in anything the export left out, refuse rows that
are already in the corpus, save the batch as `data/real_reviews_<name>.csv`,
and re-run Phase 2 so `data/processed_reviews.csv` is up to date.

    .venv/bin/python scripts/add_reviews.py ~/Downloads/apify_export.csv \\
        --source google_maps --name batch2

Booking.com exports rate out of 10; convert them on the way in so the corpus
stays on one scale:

    .venv/bin/python scripts/add_reviews.py ~/Downloads/booking.csv \\
        --source booking.com --name booking_batch2 --rating-scale 10

Nothing is overwritten: the batch file is new, the raw export is left alone,
and `--dry-run` shows exactly what would happen first.

**Original-language text is kept.** Google Maps actors return a review twice:
what the reviewer wrote, and Google's translation into the scrape language.
Earlier versions of this script mapped the translation onto `review_text` and
threw the original away, which is why the first corpus reads as 98.5% English.
Now `review_text` stays the (usually English) analysis text and the reviewer's
own words land in `review_text_original`, with `original_language` beside it.
When an export gives no way to tell original from translation, the script says
so instead of guessing.

**Adding reviews is only half the job.** New rows have no topic and therefore no
preference evidence until Phase 3 and Phase 4 are re-run — they will show up in
place listings, ratings and search, but will not influence recommendations or
itineraries. This script prints the remaining commands when it finishes.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus_schema import PROVENANCE_COLUMNS, SOURCE_TYPES, source_type_of, utc_now_iso  # noqa: E402
import batch_checks  # noqa: E402
import place_names  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
PHASE2 = REPO_ROOT / "scripts" / "run_phase2_preprocessing.py"

# The schema Phase 2 reads. Only the first four are required.
REQUIRED = ["review_id", "place_name", "review_text", "source"]
OPTIONAL = [
    "city",
    "category",
    "review_rating",
    "place_avg_rating",
    "review_date",
    "review_language",
    "traveler_type",
    "user_location",
    "nights_stayed",
    "reviewer_num_reviews",
    "reviewer_is_local_guide",
    "review_likes",
    "source_url",
    "address",
    # Multilingual provenance (see resolve_text_columns).
    "review_text_original",
    "original_language",
    # Visitor submissions: review | hidden_spot | local_food | getting_there.
    "submission_kind",
    # Collection provenance (BUILD_PLAN 3.5), stamped below when the export
    # does not carry them.
    *PROVENANCE_COLUMNS,
]

# Review-body fields, by what they are known to contain. Actors disagree on
# naming: some emit `text` (original) + `textTranslated`, others emit `text`
# (translated) + `originalText`. Naming the unambiguous fields explicitly is
# what lets resolve_text_columns tell the two layouts apart.
ORIGINAL_TEXT_FIELDS = ["review_text_original", "originalText", "textOriginal", "text_original"]
TRANSLATED_TEXT_FIELDS = ["textTranslated", "translatedText", "text_translated"]
PLAIN_TEXT_FIELDS = ["review_text", "text", "reviewText", "comment"]
ORIGINAL_LANGUAGE_FIELDS = ["original_language", "originalLanguage", "languageOriginal"]

# Best-effort aliases for the field names Apify's Google Maps and Booking.com
# actors emit. Anything not covered here can be mapped with --map old=new.
ALIASES = {
    # place
    "title": "place_name",
    "name": "place_name",
    "hotelName": "place_name",
    "placeName": "place_name",
    "categoryName": "category",
    "type": "category",
    # review body: handled by resolve_text_columns, not by renaming, so that
    # an original and its translation can never collapse into one column.
    # ratings
    "stars": "review_rating",
    "rating": "review_rating",
    "score": "review_rating",
    "totalScore": "place_avg_rating",
    "averageRating": "place_avg_rating",
    # dates
    "publishedAtDate": "review_date",
    "publishedAt": "review_date",
    "reviewDate": "review_date",
    "date": "review_date",
    # identity / provenance
    "reviewId": "review_id",
    "reviewUrl": "source_url",
    "url": "source_url",
    "placeUrl": "source_url",
    # reviewer
    "reviewerNumberOfReviews": "reviewer_num_reviews",
    "isLocalGuide": "reviewer_is_local_guide",
    "likesCount": "review_likes",
    "originalLanguage": "review_language",
    "language": "review_language",
    # booking extras
    "travelerType": "traveler_type",
    "userLocation": "user_location",
    "numberOfNights": "nights_stayed",
    "checkInDate": "review_date",
    # place coordinates (BUILD_PLAN 3.5). Apify's CSV export flattens nested
    # objects with a slash, so `location/lat` is the usual Google Maps shape.
    "location/lat": "lat",
    "location/lng": "lng",
    "latitude": "lat",
    "longitude": "lng",
    "placeLat": "lat",
    "placeLng": "lng",
}


def make_review_id(row: pd.Series) -> str:
    """Stable id from the review's own content.

    Content-derived rather than random so that re-importing the same export
    produces the same ids and is caught as a duplicate instead of silently
    doubling the corpus.
    """
    seed = "|".join(
        str(row.get(field, "")) for field in ("source", "place_name", "review_text", "review_date")
    )
    return hashlib.md5(seed.encode("utf-8")).hexdigest()[:16]


def _first_present(df: pd.DataFrame, fields: list[str]) -> str | None:
    return next((f for f in fields if f in df.columns), None)


def _blank_to_na(series: pd.Series) -> pd.Series:
    as_text = series.astype("string")
    return as_text.where(as_text.str.strip().fillna("") != "", pd.NA)


def resolve_text_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Split the review body into `review_text` (analysis) and `review_text_original`.

    Three export layouts are recognised:

    1. An explicit original field (`originalText`, ...). The plain `text`
       field is then the translation; analysis text = translation if given,
       else the original.
    2. An explicit translated field (`textTranslated`, ...) and no original
       field. The plain `text` field is then what the reviewer wrote.
    3. Neither. The export cannot say whether `text` was translated, so the
       original is left empty and a note tells the user to enable the actor's
       original-text output. Guessing here would silently label machine
       translations as reviewer language.
    """
    notes: list[str] = []
    orig_col = _first_present(df, ORIGINAL_TEXT_FIELDS)
    trans_col = _first_present(df, TRANSLATED_TEXT_FIELDS)
    plain_col = _first_present(df, PLAIN_TEXT_FIELDS)
    if plain_col is None and orig_col is None and trans_col is None:
        return df, notes  # nothing to resolve; the REQUIRED check reports it

    plain = _blank_to_na(df[plain_col]) if plain_col else pd.Series(pd.NA, index=df.index, dtype="string")
    trans = _blank_to_na(df[trans_col]) if trans_col else pd.Series(pd.NA, index=df.index, dtype="string")

    if orig_col is not None:
        original = _blank_to_na(df[orig_col])
        # Rows already in the scrape language often carry no separate original.
        original = original.fillna(plain) if trans_col is None else original.fillna(plain.where(trans.isna()))
        analysis = trans.fillna(plain).fillna(original)
        layout = f"original from `{orig_col}`"
    elif trans_col is not None:
        original = plain
        analysis = trans.fillna(plain)
        layout = f"original from `{plain_col}`, translation from `{trans_col}`"
    else:
        original = None
        analysis = plain
        layout = None

    consumed = {c for c in (orig_col, trans_col, plain_col) if c}
    df = df.drop(columns=sorted(consumed))
    df["review_text"] = analysis
    if layout is not None:
        df["review_text_original"] = original

    lang_col = _first_present(df, ORIGINAL_LANGUAGE_FIELDS)
    if lang_col is not None:
        df["original_language"] = _blank_to_na(df[lang_col])
        if lang_col != "original_language":
            # Keep the platform tag too, as review_language always was.
            df = df.rename(columns={lang_col: "review_language"}) if "review_language" not in df.columns else df.drop(columns=[lang_col])

    if layout is None:
        notes.append(
            "WARNING: the export has no original-text or translation field, so the reviewer's "
            "own words cannot be separated from a Google translation. review_text_original "
            "is left empty. Re-scrape with the actor's original-text output enabled "
            "(see docs/BUILD_PLAN.txt, Phase 2)."
        )
    else:
        kept = int(original.notna().sum())
        differs = int((original.notna() & analysis.notna() & (original != analysis)).sum())
        notes.append(
            f"kept original-language text for {kept} row(s) ({layout}); "
            f"{differs} differ from the analysis text, i.e. were translated"
        )
    return df, notes


def normalize_columns(df: pd.DataFrame, extra_map: dict[str, str]) -> tuple[pd.DataFrame, list[str]]:
    notes: list[str] = []
    mapping = {**ALIASES, **extra_map}
    # One column per field. Exports often carry several candidates for one field (Google Maps
    # gives the place as `title` and the REVIEWER as `name`; both `stars` and `rating`; both
    # `reviewUrl` and `url`): the first in priority order wins (--map, then ALIASES' order), and
    # the others are left out. Renaming them all gave pandas two columns of one name.
    renames: dict[str, str] = {}
    filled = set(df.columns)
    skipped: list[str] = []
    for column in [*extra_map, *ALIASES]:
        if column not in df.columns or column in renames:
            continue
        if mapping[column] in filled:
            skipped.append(f"{column} (has {mapping[column]})")
            continue
        renames[column] = mapping[column]
        filled.add(mapping[column])
    if renames:
        df = df.rename(columns=renames)
        notes.append(f"renamed {len(renames)} column(s): " + ", ".join(f"{k}->{v}" for k, v in renames.items()))
    if skipped:
        notes.append("not used, the field is already filled: " + ", ".join(skipped))
    keep = [c for c in df.columns if c in REQUIRED + OPTIONAL]
    dropped = [c for c in df.columns if c not in keep]
    if dropped:
        notes.append(f"dropped {len(dropped)} unrecognised column(s): {', '.join(dropped[:8])}")
    return df[keep].copy(), notes


def apply_place_names(df: pd.DataFrame, place_ids: pd.Series | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Give every row its place's final name and, if missing, the place's coordinates."""
    notes: list[str] = []
    reg = place_names.load_registry(DATA_DIR)
    if not reg:
        return df, notes
    final, changed = place_names.canonicalize(df["place_name"], reg, place_ids)
    df["place_name"] = final
    for old, new in sorted(changed.items()):
        notes.append(f"place renamed to its final name: {old!r} -> {new!r}")
    known = set(reg.by_name.values())
    strangers = sorted(set(df["place_name"].dropna()) - known)
    if strangers:
        notes.append(
            f"{len(strangers)} place name(s) are not in data/place_names.csv: {', '.join(map(repr, strangers[:6]))}"
            f"{' …' if len(strangers) > 6 else ''}. If one is a place from your list under another title, add it to "
            "data/place_aliases.csv and re-run import_place_list.py."
        )
    # Coordinates from the place list, for rows the export left blank. Never overwrites an export's own.
    lat = df["lat"] if "lat" in df.columns else pd.Series(pd.NA, index=df.index, dtype="object")
    lng = df["lng"] if "lng" in df.columns else pd.Series(pd.NA, index=df.index, dtype="object")
    lat = pd.to_numeric(lat, errors="coerce")
    lng = pd.to_numeric(lng, errors="coerce")
    filled = 0
    for index, name in df["place_name"].items():
        if name in reg.coords and (pd.isna(lat.at[index]) or pd.isna(lng.at[index])):
            lat.at[index], lng.at[index] = reg.coords[name]
            filled += 1
    if filled:
        df["lat"], df["lng"] = lat, lng
        notes.append(f"filled coordinates from the place list for {filled} row(s)")
    # A listed place's city is the list's. An export labels each review with its own locality
    # (Google gives "Baliati" for Baliati Jamidar Bari, whose town on the list is Manikganj), and
    # the site's city list follows the places, so only a place NOT on the list keeps the export's.
    listed = df["place_name"].map(reg.city)
    if listed.notna().any():
        current = df["city"] if "city" in df.columns else pd.Series(pd.NA, index=df.index, dtype="object")
        changed = int((listed.notna() & (current.astype("string") != listed.astype("string")).fillna(True)).sum())
        df["city"] = listed.where(listed.notna(), current)
        if changed:
            notes.append(f"took the city from the place list for {changed} row(s)")
    return df, notes


def stamp_provenance(df: pd.DataFrame, args: argparse.Namespace) -> tuple[pd.DataFrame, list[str]]:
    """Fill the BUILD_PLAN 3.5 provenance columns for this batch.

    An explicit flag always wins. Otherwise a value already in the export is
    kept, so an actor that reports coordinates or its own collection date is
    not overwritten. `collected_at` falls back to now and `discovery_round` to
    0, but `anchor_place` is left empty when unknown: claiming a review came
    from an anchor page it did not come from would corrupt the snowball record
    that section 3.2 asks to be part of the method.
    """
    notes: list[str] = []

    def fill(column: str, value: object, label: str) -> None:
        if value is None:
            return
        df[column] = value
        notes.append(f"set {column}={label} for every row")

    if args.source_type:
        fill("source_type", args.source_type, args.source_type)
    elif "source_type" not in df.columns or df["source_type"].isna().all():
        derived = df["source"].map(source_type_of) if "source" in df.columns else None
        if derived is not None and derived.notna().any():
            df["source_type"] = derived
            notes.append(f"derived source_type from source: {sorted(set(derived.dropna()))}")

    fill("anchor_place", args.anchor_place, repr(args.anchor_place))

    if args.discovery_round is not None:
        if args.discovery_round < 0:
            raise ValueError("--discovery-round cannot be negative")
        fill("discovery_round", args.discovery_round, str(args.discovery_round))
    elif "discovery_round" not in df.columns:
        df["discovery_round"] = 0
        notes.append("set discovery_round=0 (anchor) for every row")

    if args.collected_at:
        fill("collected_at", args.collected_at, args.collected_at)
    elif "collected_at" not in df.columns or df["collected_at"].isna().all():
        stamp = utc_now_iso()
        df["collected_at"] = stamp
        notes.append(f"set collected_at={stamp} for every row")

    for axis in ("lat", "lng"):
        if axis in df.columns:
            df[axis] = pd.to_numeric(df[axis], errors="coerce")
    if {"lat", "lng"} <= set(df.columns):
        usable = df["lat"].notna() & df["lng"].notna()
        notes.append(f"coordinates present for {int(usable.sum())}/{len(df)} row(s)")

    return df, notes


def existing_review_ids(data_dir: Path, skip: Path | None = None) -> set[str]:
    ids: set[str] = set()
    for path in sorted(data_dir.glob("real_reviews_*.csv")):
        if skip is not None and path.resolve() == skip.resolve():
            continue
        try:
            ids |= set(pd.read_csv(path, usecols=["review_id"])["review_id"].astype(str))
        except (ValueError, pd.errors.EmptyDataError):
            continue
    return ids


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("csv", help="the new export to import")
    parser.add_argument("--source", help="value for the source column, e.g. google_maps")
    parser.add_argument("--name", help="batch name (default: the file's own name)")
    parser.add_argument(
        "--rating-scale",
        type=float,
        default=5.0,
        help="scale the export's ratings are on (use 10 for Booking.com; default 5)",
    )
    parser.add_argument(
        "--map",
        action="append",
        default=[],
        metavar="OLD=NEW",
        help="extra column rename, repeatable",
    )
    parser.add_argument(
        "--source-type",
        choices=SOURCE_TYPES,
        help="collection provenance (BUILD_PLAN 3.5); defaults to whatever --source maps to",
    )
    parser.add_argument(
        "--anchor-place",
        help="the famous place whose page this batch was scraped from "
        "(leave unset for a batch that is itself an anchor)",
    )
    parser.add_argument(
        "--discovery-round",
        type=int,
        help="0 for anchor places, 1.. for snowball rounds (default 0)",
    )
    parser.add_argument(
        "--collected-at",
        help="ISO timestamp of the scrape (default: now, UTC). Pass the actual "
        "scrape date when importing an export that has been sitting around.",
    )
    parser.add_argument("--dry-run", action="store_true", help="report without writing anything")
    parser.add_argument(
        "--accept-warnings",
        action="store_true",
        help="add a batch the integrity checks put on hold (the reasons stay in its report). "
        "A rejected batch cannot be forced: fix the export instead.",
    )
    parser.add_argument(
        "--no-preprocess", action="store_true", help="skip the Phase 2 re-run afterwards"
    )
    args = parser.parse_args()

    source_path = Path(args.csv).expanduser()
    if not source_path.exists():
        print(f"error: {source_path} does not exist")
        return 1

    extra_map = {}
    for pair in args.map:
        if "=" not in pair:
            print(f"error: --map expects OLD=NEW, got {pair!r}")
            return 1
        old, new = pair.split("=", 1)
        extra_map[old] = new

    print(f"Importing {source_path.name}")
    df = pd.read_csv(source_path)
    print(f"  {len(df)} row(s), {len(df.columns)} column(s)")

    # --map renames first, so a user can point an odd field at a known name.
    if extra_map:
        df = df.rename(columns={k: v for k, v in extra_map.items() if k in df.columns})
    df, text_notes = resolve_text_columns(df)
    # The export's Google place_id identifies a place better than its title does, but
    # normalize_columns drops columns it does not know, so take it out first.
    id_col = next((c for c in ("placeId", "place_id") if c in df.columns), None)
    export_place_ids = df[id_col].copy() if id_col else None
    df, notes = normalize_columns(df, extra_map)
    notes = text_notes + notes

    if "source" not in df.columns:
        if not args.source:
            print(
                "error: the export has no `source` column and --source was not given.\n"
                "       Pass e.g. --source google_maps so reviews can be traced to a platform."
            )
            return 1
        df["source"] = args.source
        notes.append(f"set source={args.source} for every row")
    elif args.source:
        df["source"] = args.source
        notes.append(f"overrode source={args.source} for every row")

    # One final name per place (data/place_names.csv, made by import_place_list.py). Done
    # BEFORE ids are generated, so the same review arriving under two titles is one review.
    if "place_name" in df.columns:
        df, name_notes = apply_place_names(df, export_place_ids)
        notes += name_notes

    try:
        df, provenance_notes = stamp_provenance(df, args)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    notes += provenance_notes

    missing = [c for c in REQUIRED if c not in df.columns and c != "review_id"]
    if missing:
        print(f"error: required column(s) missing after mapping: {', '.join(missing)}")
        print(f"       columns present: {', '.join(df.columns)}")
        print("       map them with --map OLD=NEW")
        return 1

    if "review_id" not in df.columns or df["review_id"].isna().any():
        if "review_id" not in df.columns:
            df["review_id"] = pd.NA
        generated = df["review_id"].isna()
        df.loc[generated, "review_id"] = df[generated].apply(make_review_id, axis=1)
        notes.append(f"generated {int(generated.sum())} content-derived review_id(s)")
    df["review_id"] = df["review_id"].astype(str)

    if args.rating_scale != 5.0 and "review_rating" in df.columns:
        factor = 5.0 / args.rating_scale
        for column in ("review_rating", "place_avg_rating"):
            if column in df.columns:
                df[column] = (pd.to_numeric(df[column], errors="coerce") * factor).round(2)
        notes.append(f"converted ratings from a 1-{args.rating_scale:g} scale to 1-5")

    over_five = pd.to_numeric(df.get("review_rating"), errors="coerce").max()
    if over_five is not None and over_five > 5:
        print(
            f"  WARNING: highest review_rating is {over_five} — if this export is out of 10, "
            "re-run with --rating-scale 10"
        )

    before = len(df)
    df = df.drop_duplicates(subset=["review_id"], keep="first")
    if len(df) != before:
        notes.append(f"dropped {before - len(df)} row(s) duplicated inside the export itself")

    known = existing_review_ids(DATA_DIR)
    already = df["review_id"].isin(known)
    if already.any():
        notes.append(f"skipped {int(already.sum())} row(s) already in the corpus")
        df = df[~already]

    if df.empty:
        print("  nothing new to add — every row is already in the corpus")
        for note in notes:
            print(f"    - {note}")
        return 0

    name = args.name or source_path.stem
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)
    target = DATA_DIR / f"real_reviews_{safe}.csv"
    held_target = batch_checks.held_dir(DATA_DIR) / target.name
    if (target.exists() or held_target.exists()) and not args.dry_run:
        print(f"error: a batch called {safe!r} already exists — pass a different --name")
        return 1

    for note in notes:
        print(f"  - {note}")
    print(f"  {len(df)} new review(s) across {df['place_name'].nunique()} place(s)")
    print(f"    places: {', '.join(sorted(df['place_name'].astype(str).unique())[:6])}")

    # Integrity checks: nothing below this line changes a review's text.
    print("\nIntegrity checks")
    kept, quarantined, report = batch_checks.check_batch(df, safe)
    batch_checks._print_report(report)

    if args.dry_run:
        outcome = {"pass": f"would write data/{target.name}, then re-run Phase 2",
                   "hold": "would HOLD the batch (re-run with --accept-warnings to add it anyway)",
                   "reject": "would REJECT the batch; nothing would be written"}[report.verdict]
        print(f"\n  --dry-run: {outcome}")
        return 0

    paths = batch_checks.write_reports(report, kept, quarantined, DATA_DIR)
    print(f"  report: data/{paths['report'].relative_to(DATA_DIR).as_posix()}")
    if "quarantine" in paths:
        print(f"  set aside: data/{paths['quarantine'].relative_to(DATA_DIR).as_posix()}")
    if "spotcheck" in paths:
        print(f"  read these {min(batch_checks.SPOTCHECK_SIZE, len(kept))} to spot-check it: "
              f"data/{paths['spotcheck'].relative_to(DATA_DIR).as_posix()}")

    if report.verdict == "reject":
        batch_checks.record(safe, "rejected", report, data_dir=DATA_DIR)
        print("\n  REJECTED: nothing was added. Fix the export and import it again.")
        return 1
    if report.verdict == "hold" and not args.accept_warnings:
        held = batch_checks.hold(kept, report, DATA_DIR)
        print(f"\n  HELD: saved to data/{held.relative_to(DATA_DIR).as_posix()}, not added to the corpus.")
        print(f"  To add it after reading the reasons: python scripts/batch_checks.py --accept {safe}")
        return 2

    kept.to_csv(target, index=False)
    batch_checks.record(safe, "added", report, file=target.name, data_dir=DATA_DIR)
    print(f"  wrote data/{target.name}" + (" (warnings accepted)" if report.verdict == "hold" else ""))

    if args.no_preprocess:
        print(f"\n  Next: .venv/bin/python {PHASE2.relative_to(REPO_ROOT)}")
        return 0

    print("\nRe-running Phase 2 over every batch")
    result = subprocess.run([sys.executable, str(PHASE2)], cwd=REPO_ROOT)
    if result.returncode != 0:
        print("\n  Phase 2 failed — the batch file was written, fix the error and re-run it")
        return result.returncode

    health = REPO_ROOT / "scripts" / "report_corpus_health.py"
    print("\nCorpus health after this import")
    subprocess.run([sys.executable, str(health)], cwd=REPO_ROOT)

    print(
        "\nStill to do, in order:\n"
        "  1. .venv/bin/python scripts/run_phase3_huggingface_bertopic.py     # cluster the new reviews\n"
        "  2. .venv/bin/python scripts/run_phase4_preference_classification.py # needs a Gemini/OpenAI key\n"
        "  3. .venv/bin/python scripts/run_phase5_bidirectional_validation.py  # optional, refreshes validation\n"
        "  4. .venv/bin/python scripts/run_phase6_sensitivity_analysis.py      # optional\n"
        "  5. .venv/bin/python scripts/run_phase7_statistics_visualization.py  # optional, refreshes charts\n"
        "  6. .venv/bin/python scripts/build_phase8_database.py                # required — rebuilds the app's DB\n"
        "\nSteps 1-2 are what give the new reviews preference evidence. Until then they\n"
        "count in totals and ratings but not in recommendations or itineraries.\n"
        "If any new place had a blank city, add it to data/place_geography.csv too."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
