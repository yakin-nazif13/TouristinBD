"""The gold set: human span annotations of places, foods and activities.

Master plan, section 5 (methods): 400-500 reviews stratified by language, two
annotators marking every place, food and activity span, about 100 reviews
overlapping so agreement can be measured. Every comparison table in the paper
(the baselines, original vs translated, hallucination counts) is scored against
this set, so it is built to be independent of the engine it will judge:

  * the sample is drawn at random within strata, never from the engine's own
    mentions, so reviews the engine finds nothing in are represented;
  * the annotator never sees the engine's spans, the language label or any score;
  * offsets index the exact text the extractor reads (`review_text_original`,
    falling back to `review_text_clean`, as in `extract_mentions.text_for`), so a
    gold span and an engine span can be compared character for character.

Three steps:

    python scripts/gold_set.py --build-pool                 # once; commit data/gold/gold_pool.csv
    python scripts/gold_set.py --assign unaiza,yakin        # once; who annotates what
    python scripts/gold_set.py --annotate --annotator unaiza

`--annotate` starts a small local web page (Bangla renders properly in a browser,
not in a Windows terminal) and saves after every review to
data/gold/annotations/<annotator>.jsonl. Guidelines: docs/ANNOTATION_GUIDELINES.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
CORPUS = DATA_DIR / "processed_reviews.csv"
LANGUAGE = DATA_DIR / "phase3_language_labels.csv"
GOLD_DIR = DATA_DIR / "gold"
POOL = GOLD_DIR / "gold_pool.csv"
ANNOTATIONS_DIR = GOLD_DIR / "annotations"
ANNOTATOR_PAGE = Path(__file__).resolve().parent / "gold_annotator.html"

SEED = 42

# Banglish and code-mixed text is where translation does its damage, so those
# strata are deliberately over-represented relative to the corpus (0.6% and 1.8%
# of it). Banglish is capped by what exists: 92 texts in the whole corpus.
STRATA = {"bn": 150, "en": 150, "mixed": 75, "bn-latn": 75}
OVERLAP = {"bn": 25, "en": 25, "mixed": 25, "bn-latn": 25}

# Under 20 characters there is rarely a span to mark ("Nice", "সুন্দর"). Over
# 1,500 a single review takes several minutes to annotate; about 5% of the corpus
# is excluded this way, and the build report states the exact count per stratum.
MIN_CHARS = 20
MAX_CHARS = 1500

SPAN_TYPES = ["PLACE", "FOOD", "ACTIVITY"]
STATUSES = ["done", "skip"]


def text_for(original: object, clean: object) -> str:
    """The text the extractor reads; must stay identical to extract_mentions.text_for."""
    if isinstance(original, str) and original.strip():
        return original
    return str(clean) if isinstance(clean, str) else ""


def annotator_seed(annotator: str) -> int:
    # crc32, not hash(): str hashes are salted per process, so hash() would give
    # a different order every run.
    return zlib.crc32(annotator.encode("utf-8"))


# ---------------------------------------------------------------------------
# Pool


def eligible_reviews(corpus: pd.DataFrame, languages: pd.DataFrame) -> pd.DataFrame:
    frame = corpus.merge(languages[["review_id", "language_label"]], on="review_id", how="inner")
    frame = frame.assign(text=[text_for(o, c) for o, c in
                               zip(frame["review_text_original"], frame["review_text_clean"])])
    frame = frame[frame["language_label"].isin(list(STRATA))]
    frame = frame.assign(n_chars=frame["text"].str.len())
    return frame


def round_robin(group: pd.DataFrame, n: int) -> pd.DataFrame:
    """n rows spread over places: one per place in turn, so no venue dominates."""
    per_place = [g.sample(frac=1.0, random_state=SEED)
                 for _, g in group.groupby("place_name", sort=True)]
    picked: list[pd.Series] = []
    depth = 0
    while len(picked) < n:
        progressed = False
        for g in per_place:
            if depth < len(g) and len(picked) < n:
                picked.append(g.iloc[depth])
                progressed = True
        if not progressed:
            break
        depth += 1
    return pd.DataFrame(picked)


def build_pool(corpus: pd.DataFrame, languages: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    frame = eligible_reviews(corpus, languages)
    frame = frame.drop_duplicates(subset="text")
    report: dict = {"strata": {}}
    parts = []
    for label, target in STRATA.items():
        stratum = frame[frame["language_label"] == label]
        in_range = stratum[(stratum["n_chars"] >= MIN_CHARS) & (stratum["n_chars"] <= MAX_CHARS)]
        picked = round_robin(in_range, target)
        overlap_ids = set(round_robin(picked, OVERLAP[label])["review_id"])
        picked = picked.assign(overlap=picked["review_id"].isin(overlap_ids))
        parts.append(picked)
        report["strata"][label] = {
            "target": target, "picked": len(picked), "overlap": len(overlap_ids),
            "available": len(stratum), "too_short": int((stratum["n_chars"] < MIN_CHARS).sum()),
            "too_long": int((stratum["n_chars"] > MAX_CHARS).sum()),
            "places": int(picked["place_name"].nunique()),
        }
    pool = pd.concat(parts, ignore_index=True)
    pool = pool[["review_id", "language_label", "place_name", "city", "source", "overlap", "text"]]
    pool.insert(0, "pool_order", range(1, len(pool) + 1))
    report["total"] = len(pool)
    report["overlap_total"] = int(pool["overlap"].sum())
    report["corpus_fingerprint"] = corpus_fingerprint(corpus)
    return pool, report


def corpus_fingerprint(corpus: pd.DataFrame) -> str:
    """Which reviews the pool was drawn from. The pool is frozen once built (annotation
    depends on it), so a later, larger corpus would draw a different sample; this is how
    the test tells "the corpus grew" from "the sampling changed"."""
    ids = "\n".join(sorted(corpus["review_id"].astype(str)))
    return hashlib.sha256(ids.encode("utf-8")).hexdigest()


def assign(pool: pd.DataFrame, annotators: list[str]) -> pd.DataFrame:
    """Overlap reviews go to everyone; the rest are dealt out within each stratum."""
    if len(annotators) < 2 or len(set(annotators)) != len(annotators):
        raise ValueError("need at least two distinct annotators for agreement")
    assigned = pool["overlap"].map(lambda o: "all" if o else "").astype(object)
    for _, group in pool[~pool["overlap"]].groupby("language_label", sort=True):
        for k, idx in enumerate(group.sort_values("pool_order").index):
            assigned[idx] = annotators[k % len(annotators)]
    return pool.assign(assigned_to=assigned)


def items_for(pool: pd.DataFrame, annotator: str) -> pd.DataFrame:
    """This annotator's reviews, in their own reproducible order.

    The overlap comes first, so agreement can be measured before anyone has
    finished. Before --assign has run, only the overlap is available: it goes to
    every annotator whatever their number, so work on it can start early and is
    never moved by the assignment.
    """
    if "assigned_to" in pool.columns:
        names = sorted(set(pool["assigned_to"]) - {"all"})
        if annotator not in names:
            # Checked by name: the overlap is "all", so a typo would otherwise
            # silently open a new annotator's file on the shared reviews.
            raise ValueError(f"nothing is assigned to '{annotator}' (assigned: {names})")
        own = pool[pool["assigned_to"] == annotator]
    else:
        own = pool.iloc[0:0]
    seed = annotator_seed(annotator)
    shared = pool[pool["overlap"]].sample(frac=1.0, random_state=seed)
    return pd.concat([shared, own.sample(frac=1.0, random_state=seed)]).reset_index(drop=True)


def started_outside_overlap(pool: pd.DataFrame) -> list[str]:
    """Annotators with saved work on a non-shared review (which --assign would move)."""
    shared = set(pool.loc[pool["overlap"], "review_id"])
    if not ANNOTATIONS_DIR.exists():
        return []
    return sorted(p.stem for p in ANNOTATIONS_DIR.glob("*.jsonl")
                  if set(read_annotations(p)) - shared)


def load_pool() -> pd.DataFrame:
    if not POOL.exists():
        raise FileNotFoundError(f"{POOL} does not exist; run --build-pool first")
    pool = pd.read_csv(POOL, dtype={"review_id": str}, keep_default_na=False)
    pool["overlap"] = pool["overlap"].astype(str).str.lower() == "true"
    return pool


# ---------------------------------------------------------------------------
# Annotation records


def annotations_path(annotator: str) -> Path:
    return ANNOTATIONS_DIR / f"{annotator}.jsonl"


def validate_record(record: dict, text: str) -> dict:
    """A clean copy of one review's annotation, or ValueError saying what is wrong.

    The grounding rule applies to people too: a span's surface must be exactly
    the text at its offsets, so a gold span can never point at something the
    review does not say.
    """
    status = record.get("status")
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}, got {status!r}")
    spans = []
    for raw in record.get("spans") or []:
        start, end, kind = int(raw["start"]), int(raw["end"]), str(raw["type"])
        if kind not in SPAN_TYPES:
            raise ValueError(f"span type must be one of {SPAN_TYPES}, got {kind!r}")
        if not 0 <= start < end <= len(text):
            raise ValueError(f"span {start}-{end} is outside the review ({len(text)} chars)")
        surface = text[start:end]
        if raw.get("surface") is not None and raw["surface"] != surface:
            raise ValueError(f"span {start}-{end} reads {surface!r}, not {raw['surface']!r}")
        if surface != surface.strip():
            raise ValueError(f"span {start}-{end} starts or ends with a space")
        spans.append({"start": start, "end": end, "type": kind, "surface": surface,
                      "reviewed_place": bool(raw.get("reviewed_place")) and kind == "PLACE"})
    spans.sort(key=lambda s: (s["start"], s["end"]))
    for a, b in zip(spans, spans[1:]):
        if b["start"] < a["end"]:
            raise ValueError(f"spans overlap: {a['surface']!r} and {b['surface']!r}")
    if status == "skip" and spans:
        raise ValueError("a skipped review cannot have spans")
    note = str(record.get("note") or "").strip()
    if status == "skip" and not note:
        raise ValueError("say why a review is skipped")
    return {"review_id": str(record["review_id"]), "status": status, "spans": spans, "note": note,
            "updated_at": record.get("updated_at")
            or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def read_annotations(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    records = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            records[str(record["review_id"])] = record
    return records


def write_annotations(path: Path, records: dict[str, dict], order: list[str]) -> None:
    """One line per review, in the annotator's order, so git diffs stay readable."""
    rank = {rid: i for i, rid in enumerate(order)}
    lines = [json.dumps(records[rid], ensure_ascii=False, sort_keys=True)
             for rid in sorted(records, key=lambda r: rank.get(r, len(rank)))]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------
# The annotation page


def serve(annotator: str, port: int, open_browser: bool) -> int:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    items = items_for(load_pool(), annotator)
    order = items["review_id"].tolist()
    texts = dict(zip(items["review_id"], items["text"]))
    path = annotations_path(annotator)
    records = read_annotations(path)

    payload_items = [{"review_id": r.review_id, "place_name": r.place_name, "city": r.city,
                      "text": r.text} for r in items.itertuples()]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:  # keep the terminal quiet
            pass

        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: object) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                self._send(200, ANNOTATOR_PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/items":
                self._json(200, {"annotator": annotator, "items": payload_items,
                                 "records": records})
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:
            if self.path != "/api/save":
                self._send(404, b"not found", "text/plain")
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                rid = str(body.get("review_id"))
                if rid not in texts:
                    raise ValueError("that review is not assigned to you")
                body.pop("updated_at", None)
                record = validate_record(body, texts[rid])
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                self._json(400, {"error": str(exc)})
                return
            records[rid] = record
            write_annotations(path, records, order)
            self._json(200, {"saved": record, "done": len(records)})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Annotating as '{annotator}': {len(items)} reviews, {len(records)} already saved")
    print(f"  saving to {path}")
    print(f"  open {url}   (Ctrl+C here to stop; everything is already saved)")
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


# ---------------------------------------------------------------------------
# CLI


def status() -> int:
    pool = load_pool()
    if "assigned_to" in pool.columns:
        names = sorted(set(pool["assigned_to"]) - {"all"})
    else:
        print(f"pool: {len(pool)} reviews, not yet assigned (only the shared reviews are open)")
        names = sorted(p.stem for p in ANNOTATIONS_DIR.glob("*.jsonl")) if ANNOTATIONS_DIR.exists() else []
    for name in names:
        mine = items_for(pool, name)
        records = read_annotations(annotations_path(name))
        done = [r for r in records.values() if r["status"] == "done"]
        spans = sum(len(r["spans"]) for r in done)
        overlap_ids = set(mine.loc[mine["overlap"], "review_id"])
        overlap_done = len(overlap_ids & set(records))
        print(f"{name}: {len(records)}/{len(mine)} reviewed "
              f"(overlap {overlap_done}/{len(overlap_ids)}), {spans} spans, "
              f"{len(records) - len(done)} skipped")
    return 0


def write_pool(pool: pd.DataFrame) -> None:
    POOL.parent.mkdir(parents=True, exist_ok=True)
    pool.to_csv(POOL, index=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--build-pool", action="store_true", help="sample the gold pool and exit")
    parser.add_argument("--assign", metavar="NAMES", help="comma-separated annotators, e.g. unaiza,yakin")
    parser.add_argument("--annotate", action="store_true", help="open the annotation page")
    parser.add_argument("--annotator", help="your first name, lower case")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--status", action="store_true", help="progress per annotator")
    args = parser.parse_args()

    if args.build_pool:
        if POOL.exists():
            print(f"error: {POOL} already exists. Rebuilding it would orphan every saved "
                  "annotation; delete it deliberately if that is really intended.")
            return 1
        corpus = pd.read_csv(CORPUS, dtype={"review_id": str})
        languages = pd.read_csv(LANGUAGE, dtype={"review_id": str})
        pool, report = build_pool(corpus, languages)
        write_pool(pool)
        (GOLD_DIR / "gold_pool_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"wrote {POOL}: {report['total']} reviews, {report['overlap_total']} overlapping")
        for label, s in report["strata"].items():
            print(f"  {label:8} {s['picked']:4}/{s['target']} from {s['places']} places "
                  f"(overlap {s['overlap']}; excluded {s['too_short']} short, {s['too_long']} long)")
        return 0
    if args.assign:
        pool = load_pool()
        started = started_outside_overlap(pool)
        if started:
            print(f"error: {', '.join(started)} already annotated non-shared reviews; "
                  "reassigning would move saved work")
            return 1
        names = [n.strip().lower() for n in args.assign.split(",") if n.strip()]
        pool = assign(pool.drop(columns=["assigned_to"], errors="ignore"), names)
        write_pool(pool)
        for name in names:
            print(f"  {name}: {len(items_for(pool, name))} reviews")
        return 0
    if args.status:
        return status()
    if args.annotate:
        if not args.annotator:
            parser.error("--annotate needs --annotator")
        return serve(args.annotator.strip().lower(), args.port, not args.no_browser)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
