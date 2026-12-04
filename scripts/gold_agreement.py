"""Inter-annotator agreement on the gold set's overlapping reviews.

Span annotation has no single "item" to compute kappa over, so two standard
measures are reported side by side:

  * span F1 between annotators, treating one as reference (F1 is symmetric):
    strict (same type, same boundaries) and relaxed (same type, overlapping);
  * token-level Cohen's kappa: every whitespace token in the overlapping
    reviews gets the type of the span covering it, or O, and kappa is computed
    over those labels. The 95% interval is a bootstrap over reviews, since
    tokens of one review are not independent.

Plus agreement on the reviewed-place flag (over strictly matched PLACE spans)
and a list of the reviews where annotators differ, for adjudication. The
original annotation files are never edited; adjudication is recorded separately.

Run:
    python scripts/gold_agreement.py
    python scripts/gold_agreement.py --allow-partial   # while annotation is in progress
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gold_set as gs  # noqa: E402
from compute_human_agreement import cohen_kappa, interpret_kappa  # noqa: E402

OUT_JSON = gs.GOLD_DIR / "gold_agreement_report.json"
OUT_MD = gs.GOLD_DIR / "gold_agreement_report.md"
BOOTSTRAP = 1000
TOKEN_RE = re.compile(r"\S+")


def span_set(record: dict) -> set[tuple[int, int, str]]:
    return {(s["start"], s["end"], s["type"]) for s in record.get("spans", [])}


def match_counts(a: set, b: set, relaxed: bool) -> tuple[int, int, int]:
    """(matched in a, |a|, |b|). Relaxed: same type and any character overlap."""
    if not relaxed:
        return len(a & b), len(a), len(b)
    used: set = set()
    hits = 0
    for sa in sorted(a):
        for sb in sorted(b):
            if sb not in used and sa[2] == sb[2] and sa[0] < sb[1] and sb[0] < sa[1]:
                used.add(sb)
                hits += 1
                break
    return hits, len(a), len(b)


def f1(hits: int, n_a: int, n_b: int) -> float | None:
    if n_a + n_b == 0:
        return None
    return 2 * hits / (n_a + n_b)


def token_labels(text: str, record: dict) -> list[str]:
    labels = []
    for m in TOKEN_RE.finditer(text):
        label = "O"
        for s in record.get("spans", []):
            if m.start() < s["end"] and s["start"] < m.end():
                label = s["type"]
                break
        labels.append(label)
    return labels


def bootstrap_kappa(per_review: list[tuple[list[str], list[str]]], seed: int = gs.SEED) -> tuple[float, float] | None:
    rng = random.Random(seed)
    values = []
    for _ in range(BOOTSTRAP):
        a: list[str] = []
        b: list[str] = []
        for _ in range(len(per_review)):
            x, y = per_review[rng.randrange(len(per_review))]
            a += x
            b += y
        if a:
            k = cohen_kappa(a, b)
            if k is not None:
                values.append(k)
    if len(values) < BOOTSTRAP // 2:
        return None
    values.sort()
    return values[int(0.025 * len(values))], values[int(0.975 * len(values)) - 1]


def compare(pool, records_a: dict, records_b: dict) -> dict:
    overlap = pool[pool["overlap"]]
    shared = [r for r in overlap.itertuples() if r.review_id in records_a and r.review_id in records_b]
    out: dict = {"reviews": len(shared), "by_type": {}, "by_language": {}, "disagreements": []}
    both_done = [r for r in shared if records_a[r.review_id]["status"] == "done"
                 and records_b[r.review_id]["status"] == "done"]
    out["skip_disagreements"] = sum(records_a[r.review_id]["status"] != records_b[r.review_id]["status"]
                                    for r in shared)

    def scores(rows, kind=None):
        totals = {"strict": [0, 0, 0], "relaxed": [0, 0, 0]}
        for r in rows:
            a, b = span_set(records_a[r.review_id]), span_set(records_b[r.review_id])
            if kind:
                a, b = {s for s in a if s[2] == kind}, {s for s in b if s[2] == kind}
            for mode in totals:
                for i, v in enumerate(match_counts(a, b, mode == "relaxed")):
                    totals[mode][i] += v
        return {mode: {"f1": f1(*t), "matched": t[0], "spans_a": t[1], "spans_b": t[2]}
                for mode, t in totals.items()}

    out["overall"] = scores(both_done)
    for kind in gs.SPAN_TYPES:
        out["by_type"][kind] = scores(both_done, kind)
    for label in gs.STRATA:
        out["by_language"][label] = scores([r for r in both_done if r.language_label == label])

    per_review = [(token_labels(r.text, records_a[r.review_id]), token_labels(r.text, records_b[r.review_id]))
                  for r in both_done]
    flat_a = [x for a, _ in per_review for x in a]
    flat_b = [y for _, b in per_review for y in b]
    out["token_kappa"] = cohen_kappa(flat_a, flat_b) if flat_a else None
    out["token_kappa_ci95"] = bootstrap_kappa(per_review) if per_review else None
    out["tokens"] = len(flat_a)

    flags = []
    for r in both_done:
        fa = {(s["start"], s["end"]): s["reviewed_place"] for s in records_a[r.review_id]["spans"] if s["type"] == "PLACE"}
        fb = {(s["start"], s["end"]): s["reviewed_place"] for s in records_b[r.review_id]["spans"] if s["type"] == "PLACE"}
        flags += [(fa[k], fb[k]) for k in fa.keys() & fb.keys()]
    out["reviewed_place_flag"] = {"pairs": len(flags),
                                  "agreement": sum(x == y for x, y in flags) / len(flags) if flags else None}

    for r in shared:
        ra, rb = records_a[r.review_id], records_b[r.review_id]
        if ra["status"] != rb["status"] or span_set(ra) != span_set(rb):
            only_a = sorted(span_set(ra) - span_set(rb))
            only_b = sorted(span_set(rb) - span_set(ra))
            out["disagreements"].append({
                "review_id": r.review_id, "language": r.language_label,
                "status": [ra["status"], rb["status"]],
                "only_a": [f"{r.text[s:e]} [{t}]" for s, e, t in only_a],
                "only_b": [f"{r.text[s:e]} [{t}]" for s, e, t in only_b],
            })
    return out


def fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def write_reports(report: dict) -> None:
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["# Gold set: inter-annotator agreement", "",
             "Generated by `scripts/gold_agreement.py` from `data/gold/annotations/`. "
             "Do not edit by hand.", ""]
    for pair, p in report["pairs"].items():
        lo_hi = p["token_kappa_ci95"]
        ci = f" (95% CI {lo_hi[0]:.3f} to {lo_hi[1]:.3f})" if lo_hi else ""
        lines += [f"## {pair}", "",
                  f"- Overlapping reviews annotated by both: **{p['reviews']}**; "
                  f"skip/done disagreements: {p['skip_disagreements']}",
                  f"- Token-level Cohen's kappa: **{fmt(p['token_kappa'])}**{ci}, "
                  f"{interpret_kappa(p['token_kappa'])}; {p['tokens']} tokens",
                  f"- Reviewed-place flag agreement: {fmt(p['reviewed_place_flag']['agreement'])} "
                  f"over {p['reviewed_place_flag']['pairs']} matched place spans", "",
                  "| slice | strict F1 | relaxed F1 | spans (a / b) |", "|---|---|---|---|"]
        rows = [("all", p["overall"])] + list(p["by_type"].items()) + \
               [(f"lang: {k}", v) for k, v in p["by_language"].items()]
        for name, s in rows:
            lines.append(f"| {name} | {fmt(s['strict']['f1'])} | {fmt(s['relaxed']['f1'])} | "
                         f"{s['strict']['spans_a']} / {s['strict']['spans_b']} |")
        lines += ["", f"### Reviews to adjudicate ({len(p['disagreements'])})", ""]
        for d in p["disagreements"]:
            lines.append(f"- `{d['review_id'][:16]}…` ({d['language']}) "
                         f"only first: {', '.join(d['only_a']) or '-'}; "
                         f"only second: {', '.join(d['only_b']) or '-'}"
                         + (f"; status {d['status'][0]} vs {d['status'][1]}" if d["status"][0] != d["status"][1] else ""))
        lines.append("")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--allow-partial", action="store_true",
                        help="report on whatever overlap is annotated so far")
    args = parser.parse_args()

    pool = gs.load_pool()
    names = sorted(set(pool.get("assigned_to", [])) - {"all"})
    if not names:  # the pool was never split between people: everyone who saved annotations
        names = sorted(p.stem for p in gs.annotations_path("_").parent.glob("*.jsonl"))
    if len(names) < 2:
        print(f"need at least two annotators' files, found {names or 'none'}")
        return 1
    records = {n: gs.read_annotations(gs.annotations_path(n)) for n in names}
    overlap_ids = set(pool.loc[pool["overlap"], "review_id"])
    missing = {n: len(overlap_ids - set(r)) for n, r in records.items()}
    if any(missing.values()) and not args.allow_partial:
        print("overlap not finished: " + ", ".join(f"{n} has {m} left" for n, m in missing.items()))
        print("  (use --allow-partial for a progress check)")
        return 1

    report = {"annotators": names, "partial": any(missing.values()), "pairs": {}}
    for a, b in itertools.combinations(names, 2):
        report["pairs"][f"{a} vs {b}"] = compare(pool, records[a], records[b])
    write_reports(report)
    for pair, p in report["pairs"].items():
        print(f"{pair}: {p['reviews']} reviews, token kappa {fmt(p['token_kappa'])}, "
              f"strict F1 {fmt(p['overall']['strict']['f1'])}, relaxed F1 {fmt(p['overall']['relaxed']['f1'])}")
    print(f"wrote {OUT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
