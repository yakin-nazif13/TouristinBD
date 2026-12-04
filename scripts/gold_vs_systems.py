"""Score the extractors against the people's gold set (majority of three annotators).

The gold set's shared 100 reviews were marked independently by three people
(data/gold/annotations/*.jsonl) with PLACE, FOOD and ACTIVITY spans. This builds
one reference from them by a token-level majority vote (a word gets a type when
at least two of the annotators who finished the review gave it that type; runs of
the same type become reference spans), then scores three readers against it:

  gazetteer  data/phase4_mentions.csv (all 100 reviews)
  gemini     data/v2/visitor_reports_v2026.3.csv (the reviews Gemini read)
  student    data/v2/student_results.zip (the reviews the student read)

Each reader's own labels are mapped onto the guideline types (docs/ANNOTATION_GUIDELINES.md):
named places, towns, rivers, hotels and restaurants are PLACE; dishes are FOOD;
activities are ACTIVITY. Labels with no guideline type (transport, tips, prices,
problems) are left out. The same measures used between people are reported, so a
reader can be set beside human-human agreement: token-level Cohen's kappa with a
bootstrap 95% interval over reviews, and span F1 (exact, and any overlap).

    python scripts/gold_vs_systems.py
"""

from __future__ import annotations

import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gold_set as gs  # noqa: E402
from compute_human_agreement import cohen_kappa  # noqa: E402
from gold_agreement import TOKEN_RE, bootstrap_kappa, f1, match_counts  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "v2" / "results" / "extractors_vs_human_gold.json"
ANNOTATORS = ["farhan", "rifat", "yakin"]

GEMINI_PLACE = {"attraction", "natural_spot", "village_or_area", "town_or_upazila", "water_body",
                "district_or_region", "accommodation", "food_spot"}
GEMINI_MAP = {**{k: "PLACE" for k in GEMINI_PLACE}, "dish": "FOOD", "activity": "ACTIVITY"}
STUDENT_MAP = {"attraction": "PLACE", "activity": "ACTIVITY"}


def tokens(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in TOKEN_RE.finditer(text)]


def token_labels(toks, spans) -> list[str]:
    out = []
    for a, b in toks:
        label = "O"
        for s in spans:
            if a < s["end"] and s["start"] < b:
                label = s["type"]
                break
        out.append(label)
    return out


def labels_to_spans(toks, labels) -> list[dict]:
    spans, cur = [], None
    for (a, b), lab in zip(toks, labels):
        if cur and lab == cur["type"]:
            cur["end"] = b
            continue
        if cur:
            spans.append(cur)
        cur = {"start": a, "end": b, "type": lab} if lab != "O" else None
    if cur:
        spans.append(cur)
    return spans


def locate(text: str, start, end, surface) -> tuple[int, int] | None:
    surface = str(surface)
    try:
        s, e = int(start), int(end)
        if text[s:e] == surface:
            return s, e
    except (TypeError, ValueError):
        pass
    i = text.find(surface)
    return (i, i + len(surface)) if i >= 0 and surface else None


def system_spans(rows: pd.DataFrame, texts: dict, type_of) -> tuple[dict, int]:
    out, lost = {}, 0
    for r in rows.itertuples(index=False):
        t = type_of(r)
        if t is None or r.review_id not in texts:
            continue
        pos = locate(texts[r.review_id], r.start, r.end, r.surface)
        if pos is None:
            lost += 1
            continue
        out.setdefault(r.review_id, []).append({"start": pos[0], "end": pos[1], "type": t})
    return out, lost


def as_set(spans):
    return {(s["start"], s["end"], s["type"]) for s in spans}


def score(review_ids, texts, reference, system) -> dict:
    per_review, totals = [], {"exact": [0, 0, 0], "overlap": [0, 0, 0]}
    by_type = {t: [0, 0, 0] for t in gs.SPAN_TYPES}
    for rid in review_ids:
        toks = tokens(texts[rid])
        ref, sys_ = reference.get(rid, []), system.get(rid, [])
        per_review.append((token_labels(toks, ref), token_labels(toks, sys_)))
        for mode in totals:
            for i, v in enumerate(match_counts(as_set(sys_), as_set(ref), mode == "overlap")):
                totals[mode][i] += v
        for t in gs.SPAN_TYPES:
            a = {s for s in as_set(sys_) if s[2] == t}
            b = {s for s in as_set(ref) if s[2] == t}
            for i, v in enumerate(match_counts(a, b, True)):
                by_type[t][i] += v
    flat_ref = [x for r, _ in per_review for x in r]
    flat_sys = [x for _, s in per_review for x in s]

    def prf(h, n_sys, n_ref):
        return {"precision": h / n_sys if n_sys else None, "recall": h / n_ref if n_ref else None,
                "f1": f1(h, n_sys, n_ref), "matched": h, "system_spans": n_sys, "reference_spans": n_ref}

    ci = bootstrap_kappa([(s, r) for r, s in per_review]) if per_review else None
    return {
        "reviews": len(review_ids),
        "tokens": len(flat_ref),
        "token_kappa": cohen_kappa(flat_sys, flat_ref) if flat_ref else None,
        "token_kappa_ci95": list(ci) if ci else None,
        "spans_exact": prf(*totals["exact"]),
        "spans_overlap": prf(*totals["overlap"]),
        "overlap_by_type": {t: prf(*v) for t, v in by_type.items()},
    }


def main() -> int:
    pool = gs.load_pool()
    shared = pool[pool["overlap"]]
    texts = dict(zip(shared["review_id"], shared["text"]))
    records = {n: gs.read_annotations(gs.annotations_path(n)) for n in ANNOTATORS}

    reference, reference_no_own, used, single_done = {}, {}, [], 0
    for rid, text in texts.items():
        done = [n for n in ANNOTATORS if records[n].get(rid, {}).get("status") == "done"]
        if len(done) < 2:
            single_done += 1
            continue
        used.append(rid)
        toks = tokens(text)
        for target, keep_own in ((reference, True), (reference_no_own, False)):
            votes = [token_labels(toks, [s for s in records[n][rid]["spans"]
                                         if keep_own or not s.get("reviewed_place")]) for n in done]
            majority = []
            for column in zip(*votes):
                label, count = Counter(column).most_common(1)[0]
                majority.append(label if count >= 2 else "O")
            target[rid] = labels_to_spans(toks, majority)

    # Readers.
    mentions = pd.read_csv(REPO / "data" / "phase4_mentions.csv", dtype={"review_id": str})
    mentions = mentions[mentions["review_id"].isin(used)]
    gaz, gaz_lost = system_spans(mentions, texts,
                                 lambda r: r.entity_type if r.entity_type in gs.SPAN_TYPES else None)

    gem = pd.read_csv(REPO / "data" / "v2" / "visitor_reports_v2026.3.csv", dtype={"review_id": str})
    gem = gem[gem["model"] != "claude-session"].rename(columns={"text_as_written": "surface"})
    understood = pd.read_csv(REPO / "data" / "v2" / "understood_v2026.3.csv", dtype={"review_id": str})
    gem_read = set(understood[(understood["status"] == "ok") & (understood["model"] != "claude-session")]["review_id"])

    def gem_type(r):
        t = GEMINI_MAP.get(r.kind)
        if t == "PLACE" and str(r.named).lower() not in ("true", "1"):
            return None  # "the hotel" is not a PLACE under the guidelines
        return t
    gemini, gem_lost = system_spans(gem, texts, gem_type)

    with zipfile.ZipFile(REPO / "data" / "v2" / "student_results.zip") as z:
        stu = pd.read_csv(z.open("visitor_reports_student.csv"), dtype={"review_id": str})
        stu_read = set(pd.read_csv(z.open("reviews_student.csv"), dtype={"review_id": str})["review_id"])
    stu = stu.rename(columns={"text_as_written": "surface"})
    student, stu_lost = system_spans(stu, texts, lambda r: STUDENT_MAP.get(r.kind))

    report = {
        "reference": "token-level majority (2 of the annotators who finished the review) of "
                     + ", ".join(ANNOTATORS),
        "reviews_with_reference": len(used),
        "reviews_left_out_fewer_than_two_done": single_done,
        "reference_spans": sum(len(v) for v in reference.values()),
        "reference_by_type": dict(Counter(s["type"] for v in reference.values() for s in v)),
        "mapping": {"gemini": GEMINI_MAP, "gemini_note": "place kinds only when named", "student": STUDENT_MAP},
        "readers": {},
    }
    for name, spans, read, lost in (("gazetteer", gaz, set(used), gaz_lost),
                                    ("gemini", gemini, gem_read, gem_lost),
                                    ("student", student, stu_read, stu_lost)):
        ids = [r for r in used if r in read]
        report["readers"][name] = {
            "all_reference": score(ids, texts, reference, spans),
            "without_reviewed_place": score(ids, texts, reference_no_own, spans),
            "spans_not_found_in_text": lost,
        }
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"reference: {len(used)} reviews, {report['reference_spans']} spans {report['reference_by_type']}")
    for name, r in report["readers"].items():
        for variant in ("all_reference", "without_reviewed_place"):
            s = r[variant]
            ci = s["token_kappa_ci95"]
            o = s["spans_overlap"]
            print(f"{name:9s} {variant:22s} n={s['reviews']:3d} kappa={s['token_kappa']:.3f} "
                  f"({ci[0]:.3f}-{ci[1]:.3f}) overlap P/R/F1={o['precision'] or 0:.3f}/{o['recall'] or 0:.3f}/"
                  f"{o['f1'] or 0:.3f} exactF1={s['spans_exact']['f1'] or 0:.3f}")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
