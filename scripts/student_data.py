"""Prepare the small model's training data, and score readers against each other.

    python scripts/student_data.py --compare    Gemini vs the hand-read answer key
    python scripts/student_data.py --prepare    write data/v2/student/ and student_bundle.zip

No torch and no network: this runs on any machine. Training itself
(scripts/train_student.py) runs where a GPU is available (Colab, Kaggle, or a
GitHub runner on CPU).

Readers:
    teacher  the big model's answers on the teach sample (logic version from --teacher-logic)
    gold     answers read by hand ("claude-session" reader) under --gold-logic
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import understand_reviews as u  # noqa: E402
from student_metrics import label_scores, span_scores  # noqa: E402

HAND_READER = "claude-session"
STUDENT_DIR = u.OUT_DIR / "student"
RESULTS_DIR = u.OUT_DIR / "results"


def _reader(version: str, hand: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    p = u.paths(version)
    if not p["understood"].exists():
        raise SystemExit(f"No answers for logic {version} yet ({p['understood']}).")
    understood = pd.read_csv(p["understood"], dtype={"review_id": str})
    understood = understood[understood["status"] == "ok"]
    understood = understood[(understood["model"] == HAND_READER) == hand]
    understood = understood.drop_duplicates("review_id", keep="last")
    reports = pd.read_csv(p["reports"], dtype={"review_id": str}) if p["reports"].exists() else pd.DataFrame()
    if not reports.empty:
        reports = reports[reports["review_id"].isin(understood["review_id"])]
        reports = reports[(reports["model"] == HAND_READER) == hand]
    return understood, reports


def _spans(reports: pd.DataFrame, texts: dict[str, str]) -> tuple[dict[str, list[dict]], int]:
    """Per review, the facts as character spans of the review text. Spans that do not
    line up with the text (should not happen: every quote was checked) are counted and left out."""
    out: dict[str, list[dict]] = {}
    lost = 0
    for r in reports.itertuples(index=False):
        text = texts.get(r.review_id, "")
        start, end = int(r.start), int(r.end)
        if text[start:end] != r.text_as_written:
            found = text.find(str(r.text_as_written))
            if found < 0:
                lost += 1
                continue
            start, end = found, found + len(str(r.text_as_written))
        out.setdefault(r.review_id, []).append({
            "start": start, "end": end, "kind": r.kind, "stance": r.stance, "relation": r.relation,
            "text": text[start:end],
        })
    for spans in out.values():
        spans.sort(key=lambda s: (s["start"], s["end"]))
    return out, lost


def compare(teacher_logic: str, gold_logic: str) -> dict:
    corpus = u.load_corpus()
    texts = dict(zip(corpus["review_id"], corpus["text"]))
    t_und, t_rep = _reader(teacher_logic, hand=False)
    g_und, g_rep = _reader(gold_logic, hand=True)
    both = sorted(set(t_und["review_id"]) & set(g_und["review_id"]))
    if not both:
        raise SystemExit("No review has been read by both the model and by hand yet.")
    t_spans, t_lost = _spans(t_rep[t_rep["review_id"].isin(both)], texts)
    g_spans, g_lost = _spans(g_rep[g_rep["review_id"].isin(both)], texts)
    docs = [(t_spans.get(i, []), g_spans.get(i, [])) for i in both]
    result = span_scores(docs)
    result["span_any_overlap"] = span_scores(docs, ANY_OVERLAP)["span_overlap"]
    coarse = [([{**s, "kind": COARSE.get(s["kind"], "TIP")} for s in p],
               [{**s, "kind": COARSE.get(s["kind"], "TIP")} for s in g]) for p, g in docs]
    result["any_overlap_coarse_kind"] = span_scores(coarse, ANY_OVERLAP)["span_and_kind"]
    t_idx, g_idx = t_und.set_index("review_id"), g_und.set_index("review_id")
    result["first_hand_visit"] = label_scores([str(t_idx.at[i, "first_hand_visit"]) for i in both],
                                              [str(g_idx.at[i, "first_hand_visit"]) for i in both])
    result["looks_copied"] = label_scores([str(t_idx.at[i, "looks_copied"]) for i in both],
                                          [str(g_idx.at[i, "looks_copied"]) for i in both])
    result["teacher"] = {"logic": teacher_logic, "model": sorted(t_und["model"].unique().tolist())}
    result["gold"] = {"logic": gold_logic, "reader": HAND_READER}
    result["spans_not_aligned"] = {"teacher": t_lost, "gold": g_lost}
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"teacher_vs_gold_{teacher_logic}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "per_kind"}, ensure_ascii=False, indent=2))
    print(f"-> {out}")
    return result


# The old word-list extractor (Phase 4) has 5 coarse types; our kinds fold into them.
COARSE = {
    "attraction": "PLACE", "natural_spot": "PLACE", "village_or_area": "PLACE", "town_or_upazila": "PLACE",
    "district_or_region": "PLACE", "water_body": "PLACE", "accommodation": "PLACE",
    "food_spot": "FOOD", "dish": "FOOD", "activity": "ACTIVITY", "transport": "ACCESS",
    "price": "TIP", "problem": "TIP", "season_tip": "TIP", "other_tip": "TIP",
}
ANY_OVERLAP = 1e-9


def baseline(gold_logic: str) -> dict:
    """Score the old word-list extractor against the hand-read answers, on the same reviews.

    The word list marks short phrases ("cng") where a reader marks the whole fact
    ("take cng to kansat 60 tk"), so besides the usual overlap rule (IoU >= 0.5) we also
    report "any overlap", which is the fairest reading for the old method."""
    corpus = u.load_corpus()
    texts = dict(zip(corpus["review_id"], corpus["text"]))
    g_und, g_rep = _reader(gold_logic, hand=True)
    ids = sorted(set(g_und["review_id"]))
    g_spans, _ = _spans(g_rep, texts)
    m = pd.read_csv(u.DATA_DIR / "phase4_mentions.csv", dtype={"review_id": str})
    m = m[m["review_id"].isin(ids)]
    old: dict[str, list[dict]] = {}
    for r in m.itertuples(index=False):
        text, surface = texts.get(r.review_id, ""), str(r.surface)
        at = text.lower().find(surface.lower(), max(0, int(r.start) - 200))
        at = at if at >= 0 else text.lower().find(surface.lower())
        if at < 0:
            continue
        old.setdefault(r.review_id, []).append({"start": at, "end": at + len(surface), "kind": r.entity_type})
    coarse_gold = {i: [{**s, "kind": COARSE.get(s["kind"], "TIP")} for s in g_spans.get(i, [])] for i in ids}
    docs = [(old.get(i, []), coarse_gold[i]) for i in ids]
    result = {"reader": "phase4 word list (gazetteer)", "reviews": len(ids),
              "iou_0.5": span_scores(docs), "any_overlap": span_scores(docs, ANY_OVERLAP)}
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / "baseline_vs_gold.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for rule in ("iou_0.5", "any_overlap"):
        s = result[rule]
        print(rule, "facts old/gold:", s["facts_pred"], s["facts_gold"], "span", s["span_overlap"],
              "span+coarse kind", s["span_and_kind"])
    print(f"-> {out}")
    return result


def _split(review_id: str, test_share: float) -> str:
    h = int(hashlib.sha1(f"student-split:{review_id}".encode()).hexdigest(), 16) % 1000
    return "test" if h < test_share * 1000 else "train"


def prepare(teacher_logic: str, gold_logic: str, test_share: float) -> None:
    corpus = u.load_corpus()
    texts = dict(zip(corpus["review_id"], corpus["text"]))
    logic = u.load_logic(teacher_logic)
    t_und, t_rep = _reader(teacher_logic, hand=False)
    g_und, g_rep = _reader(gold_logic, hand=True)
    t_spans, t_lost = _spans(t_rep, texts)
    g_spans, g_lost = _spans(g_rep, texts)
    gold_ids = set(g_und["review_id"])
    lang = dict(zip(corpus["review_id"], corpus["language"]))

    STUDENT_DIR.mkdir(parents=True, exist_ok=True)
    counts = {"train": 0, "test": 0, "gold": 0}
    with (STUDENT_DIR / "labelled.jsonl").open("w", encoding="utf-8") as f:
        for row in t_und.itertuples(index=False):
            rid = row.review_id
            if rid not in texts:
                continue
            split = "gold" if rid in gold_ids else _split(rid, test_share)
            counts[split] += 1
            f.write(json.dumps({
                "id": rid, "text": texts[rid], "language": lang.get(rid), "split": split,
                "spans": t_spans.get(rid, []),
                "first_hand_visit": str(row.first_hand_visit), "looks_copied": str(row.looks_copied),
            }, ensure_ascii=False) + "\n")
        # Hand-read reviews the teacher has not (yet) read still serve as a test of the student.
        g_idx = g_und.set_index("review_id")
        for rid in sorted(gold_ids):
            if rid not in texts:
                continue
            f.write(json.dumps({
                "id": rid, "text": texts[rid], "language": lang.get(rid), "split": "gold_hand",
                "spans": g_spans.get(rid, []),
                "first_hand_visit": str(g_idx.at[rid, "first_hand_visit"]),
                "looks_copied": str(g_idx.at[rid, "looks_copied"]),
            }, ensure_ascii=False) + "\n")
    with (STUDENT_DIR / "all_reviews.jsonl").open("w", encoding="utf-8") as f:
        for r in corpus.itertuples(index=False):
            f.write(json.dumps({"id": r.review_id, "text": r.text, "language": r.language,
                                "place_name": r.place_name, "district": r.district}, ensure_ascii=False) + "\n")
    meta = {
        "logic_version": teacher_logic, "gold_logic": gold_logic,
        "teacher_model": sorted(t_und["model"].unique().tolist()), "hand_reader": HAND_READER,
        "kinds": logic["kinds"] if isinstance(logic["kinds"], list) else list(logic["kinds"]),
        "stances": logic["stances"] if isinstance(logic["stances"], list) else list(logic["stances"]),
        "relations": logic["relations"] if isinstance(logic["relations"], list) else list(logic["relations"]),
        "counts": counts, "hand_read_reviews": len(gold_ids),
        "spans_not_aligned": {"teacher": t_lost, "gold": g_lost},
    }
    (STUDENT_DIR / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    bundle = u.OUT_DIR / "student_bundle.zip"
    here = Path(__file__).resolve().parent
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("labelled.jsonl", "all_reviews.jsonl", "meta.json"):
            z.write(STUDENT_DIR / name, f"student/{name}")
        z.write(here / "train_student.py", "train_student.py")
        z.write(here / "student_metrics.py", "student_metrics.py")
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    print(f"-> {bundle} ({bundle.stat().st_size / 1e6:.1f} MB): upload this one file to Colab")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--baseline", action="store_true", help="score the old word-list extractor")
    ap.add_argument("--teacher-logic", default=u.logic_version())
    ap.add_argument("--gold-logic", default="v2026.2")
    ap.add_argument("--test-share", type=float, default=0.1)
    args = ap.parse_args()
    if args.compare:
        compare(args.teacher_logic, args.gold_logic)
    if args.prepare:
        prepare(args.teacher_logic, args.gold_logic, args.test_share)
    if args.baseline:
        baseline(args.gold_logic)
    if not (args.compare or args.prepare or args.baseline):
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
