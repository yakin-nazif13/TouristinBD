"""Check and score the returned annotation sheets for H1, H2, H3 and H5 (research/PREREGISTRATION.md).

1. Put each annotator's filled sheets in research/annotation/returned/<code>/ (kept out of git: the H3 sheets
   quote reviews) and check them:

       python research/annotation/score_annotations.py collect

   It lists, per annotator, blank or unrecognised answers and rows that do not belong, so the annotator can be
   asked again (never correct an answer yourself). It writes the answers alone, without review text or notes,
   to research/annotation/labels/h1.csv, h2.csv, h3.csv and h5.csv: these are the human labels, and they are
   committed.

2. Score them:

       python research/annotation/score_annotations.py score

   This writes research/results/h_annotation_scores.json and .md. The key (which item is which place, topic or
   system decision) is rebuilt from the snapshot with make_kits.py's own code; it is never stored.

Agreement is Krippendorff's alpha (nominal; "don't know", "can't tell" and blanks count as missing) with a 95%
bootstrap interval over items, plus the share of answer pairs that agree. The reference answer for an item is
the majority of the annotators who answered it (none on a tie). No AI output is ever used as a label.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations, permutations
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO / "research"), str(REPO / "research" / "experiments")]
import make_kits as mk  # noqa: E402
from verify_paper_numbers import HAND_MATCHES, TIERS, cohen_kappa, js, ref, wilson  # noqa: E402

SEED = 20261206
BOOT = 5000
# task: (sheet file, answer column, other columns kept in the labels, the answers that count)
TASKS = {
    "h1": ("h1_tiers.csv", "tier", ["sure"], {"popular", "lesser_known", "gem", "not_a_place"}),
    "h2": ("h2_places.csv", "real", ["district"], {"y", "n"}),
    "h3": ("h3_spellings.csv", "same_place", [], {"same", "different"}),
    "h5": ("h5_topics.csv", "answer", ["place_if_single"], {"interest", "single", "noise"}),
}
MISSING = {"", "dont_know", "cant_tell", "?", "nan"}
# Spelling variants only (never a change of meaning)
SPELLINGS = {"yes": "y", "no": "n", "hidden_gem": "gem", "lesserknown": "lesser_known", "dontknow": "dont_know",
             "canttell": "cant_tell", "not_place": "not_a_place"}
# Old and new official spellings of district names (Bangladesh renamed several in 2018), and common variants
DISTRICT_ALIASES = {"chittagong": "chattogram", "comilla": "cumilla", "barisal": "barishal", "jessore": "jashore",
                    "bogra": "bogura", "jhalakati": "jhalokati", "jhalokathi": "jhalokati",
                    "khagrachhari": "khagrachari", "maulvibazar": "moulvibazar", "netrakona": "netrokona",
                    "coxsbazaar": "coxsbazar"}


def normalise(answer: object) -> str:
    """Case, spaces, hyphens and apostrophes only: 'Lesser-known' -> lesser_known, "Don't know" -> dont_know."""
    a = str(answer).strip().lower().replace("'", "").replace("’", "")
    a = re.sub(r"[\s\-]+", "_", a).strip("_")
    return SPELLINGS.get(a, a)


def district_key(name: str) -> str:
    k = re.sub(r"[^a-z]", "", str(name).lower().replace("district", "").replace("zila", ""))
    return DISTRICT_ALIASES.get(k, k)


# ----------------------------------------------------------------------------- statistics

def alpha_nominal(table: list[list[str]]) -> float | None:
    """Krippendorff's alpha, nominal; table[item] = the answers it got (missing left out).

    None when it is undefined: fewer than two answers on every item, or every answer the same category."""
    o: Counter = Counter()
    for labels in table:
        m = len(labels)
        if m < 2:
            continue
        for a, b in permutations(range(m), 2):
            o[(labels[a], labels[b])] += 1 / (m - 1)
    n_c: Counter = Counter()
    for (c, _), v in o.items():
        n_c[c] += v
    n = sum(n_c.values())
    if n <= 1:
        return None
    observed = sum(v for (c, k), v in o.items() if c != k)
    expected = sum(n_c[c] * n_c[k] for c in n_c for k in n_c if c != k) / (n - 1)
    return None if expected == 0 else 1 - observed / expected


def agreement(table: list[list[str]], rng: np.random.Generator) -> dict:
    point = alpha_nominal(table)
    reps = [a for a in (alpha_nominal([table[i] for i in rng.integers(0, len(table), len(table))])
                        for _ in range(BOOT)) if a is not None]
    pairs = [(x, y) for t in table for x, y in combinations(t, 2)]
    return {"alpha": None if point is None else round(point, 3),
            "alpha_ci_95": [round(float(np.percentile(reps, q)), 3) for q in (2.5, 97.5)] if reps else None,
            "agreeing_answer_pairs": round(sum(x == y for x, y in pairs) / len(pairs), 3) if pairs else None,
            "items": len(table), "items_with_2_or_more_answers": sum(len(t) >= 2 for t in table),
            "answers": sum(len(t) for t in table)}


def majority(labels: list[str]) -> str | None:
    if not labels:
        return None
    (top, k), *rest = Counter(labels).most_common() + [(None, 0)]
    return top if k > rest[0][1] else None


def auc(pos: list[float], neg: list[float]) -> float | None:
    """Probability that a randomly chosen positive scores above a randomly chosen negative (ties count half)."""
    if not pos or not neg:
        return None
    wins = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
    return round(wins / (len(pos) * len(neg)), 3)


def compare(pairs: list[tuple[str, str]]) -> dict:
    """Reference answer vs another source, on the items where both give a tier."""
    n, k = len(pairs), sum(x == y for x, y in pairs)
    lo, hi = wilson(k, n) if n else (None, None)
    return {"items": n, "agree": k, "agree_wilson_95": None if lo is None else [round(lo, 3), round(hi, 3)],
            "kappa": round(cohen_kappa(*zip(*pairs)), 3) if n > 1 else None}


def components(nodes: set[str], edges: list[tuple[str, str]]) -> dict[str, str]:
    parent = {x: x for x in nodes}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        parent[find(a)] = find(b)
    return {x: find(x) for x in nodes}


def bcubed(judged: list[tuple[dict, bool]]) -> dict:
    """B-cubed on the judged pairs: the spellings are grouped once by the system's merges and once by the human
    majority's "same", using the same judged pairs for both, and the two groupings are compared."""
    nodes = {s for i, _ in judged for s in (i["spelling_1"], i["spelling_2"])}
    if not nodes:
        return {"spellings": 0}
    sys_of = components(nodes, [(i["spelling_1"], i["spelling_2"]) for i, _ in judged if i["_system_same"]])
    hum_of = components(nodes, [(i["spelling_1"], i["spelling_2"]) for i, same in judged if same])
    S, H = defaultdict(set), defaultdict(set)
    for x in nodes:
        S[sys_of[x]].add(x)
        H[hum_of[x]].add(x)
    p = float(np.mean([len(S[sys_of[x]] & H[hum_of[x]]) / len(S[sys_of[x]]) for x in nodes]))
    r = float(np.mean([len(S[sys_of[x]] & H[hum_of[x]]) / len(H[hum_of[x]]) for x in nodes]))
    return {"spellings": len(nodes), "precision": round(p, 3), "recall": round(r, 3),
            "f1": round(2 * p * r / (p + r), 3) if p + r else None}


# ----------------------------------------------------------------------------- the key, rebuilt from the snapshot

_ITEMS: dict = {}


def items(task: str) -> list[dict]:
    if task not in _ITEMS:
        if task == "h3":
            _ITEMS["h3"], _ITEMS["h3_meta"] = mk.h3_items()
        else:
            _ITEMS[task] = {"h1": mk.h1_items, "h2": mk.h2_items, "h5": mk.h5_items}[task]()
    return _ITEMS[task]


# ----------------------------------------------------------------------------- step 1: collect

def read_sheet(path: Path) -> tuple[pd.DataFrame, list[str]]:
    """A returned CSV, whatever a spreadsheet program did to it (encoding, separator, header case)."""
    raw, notes = path.read_bytes(), []
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
        notes.append("not saved as UTF-8: any Bangla in it is unreadable, but ids and answers are unaffected")
    header = text.splitlines()[0] if text else ""
    sep = max([",", ";", "\t"], key=header.count)
    sheet = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False)
    sheet.columns = [str(c).strip().lower() for c in sheet.columns]
    return sheet, notes


def collect(folder: Path, out: Path) -> int:
    codes = sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.exists() else []
    if not codes:
        print(f"No annotator folders in {folder}.")
        return 1
    to_ask = 0
    out.mkdir(parents=True, exist_ok=True)
    for task, (file, col, extra, allowed) in TASKS.items():
        ids = {i["id"] for i in items(task)}
        rows = []
        for code in codes:
            path = folder / code / file
            if not path.exists():
                print(f"{task.upper()} {code}: no {file}")
                continue
            sheet, notes = read_sheet(path)
            if "id" not in sheet.columns or col not in sheet.columns:
                print(f"{task.upper()} {code}: the 'id' or '{col}' column is missing, so the sheet is not used")
                to_ask += 1
                continue
            sheet["id"] = sheet["id"].str.strip().str.upper()
            sheet = sheet[sheet["id"] != ""]                      # spreadsheet programs add empty rows
            twice = set(sheet["id"][sheet["id"].duplicated()])
            keep = sheet["id"].isin(ids) & ~sheet["id"].isin(twice)
            answers = sheet[col].map(normalise)
            problems = notes + [f"{len(set(sheet['id']) - ids)} rows with an id not in this task",
                                f"{len(ids - set(sheet['id']))} items missing",
                                f"{len(twice)} ids twice (left out)",
                                f"{int(answers.isin(MISSING).sum())} blank or don't know"]
            bad = [f"{i}: {a!r}" for i, a, n in zip(sheet["id"], sheet[col], answers) if n not in allowed | MISSING]
            if bad:
                problems.append(f"{len(bad)} unrecognised answers, to ask about: " + "; ".join(bad[:12])
                                + (" ..." if len(bad) > 12 else ""))
                to_ask += 1
            print(f"{task.upper()} {code}: {int((answers.isin(allowed) & keep).sum())} usable answers; "
                  + "; ".join(problems))
            for (_, r), a, k in zip(sheet.iterrows(), answers, keep):
                if k:
                    rows.append({"annotator": code, "id": r["id"], "answer": a,
                                 **{e: str(r.get(e, "")).strip() for e in extra}})
        if rows:
            path = out / f"{task}.csv"
            pd.DataFrame(rows).sort_values(["id", "annotator"]).to_csv(path, index=False, encoding="utf-8")
            print(f"  wrote {path} ({len(rows)} rows)")
    if to_ask:
        print(f"\n{to_ask} sheet(s) need a question to their annotator before scoring.")
    return 0


# ----------------------------------------------------------------------------- step 2: score

def answers_table(task: str, labels: pd.DataFrame) -> list[list[str]]:
    allowed = TASKS[task][3]
    by_id = defaultdict(list)
    for i, a in zip(labels["id"], labels["answer"]):
        if a in allowed:
            by_id[i].append(a)
    return [by_id.get(i["id"], []) for i in items(task)]


def score_h1(labels: pd.DataFrame, rng: np.random.Generator) -> dict:
    its = items("h1")
    table = answers_table("h1", labels)
    ref_answer = [majority(t) for t in table]
    # The system's tier, matched to the sheet's names exactly as the draft did (its comparison file plus the
    # three hand matches recorded in PAPER_RESULTS.md section 10), from the rebuilt snapshot
    from popularity_baselines import snapshot_places
    places = snapshot_places()
    matched = {r["place"]: r["matched_as"] for r in js("data/v2/results/tiers_vs_person.json")["rows"]}
    matched.update(HAND_MATCHES)

    def system_tier(name: str) -> str | None:
        t = places.get(matched.get(name) or name, {}).get("tier")
        return t if t in TIERS else None

    draft = [normalise(i["_draft_person"]) for i in its]
    return {**agreement(table, rng), "reference_answers": dict(Counter(m or "no majority" for m in ref_answer)),
            "system_vs_reference": compare([(m, system_tier(i["place"])) for i, m in zip(its, ref_answer)
                                            if m in TIERS and system_tier(i["place"])]),
            "draft_annotator_vs_reference": compare([(m, d) for m, d in zip(ref_answer, draft)
                                                     if m in TIERS and d in TIERS])}


def score_h2(labels: pd.DataFrame, rng: np.random.Generator) -> dict:
    its = items("h2")
    table = answers_table("h2", labels)
    decided = [m for m in (majority(t) for t in table) if m in ("y", "n")]
    k = sum(m == "y" for m in decided)
    lo, hi = wilson(k, len(decided)) if decided else (None, None)
    ours = {i["id"]: (i["place"], i["_district"]) for i in its}
    same, differ = 0, []
    for _, r in labels.iterrows():
        place, d = ours.get(r["id"], ("", ""))
        given = str(r.get("district", "")).strip()
        if given and d:
            if district_key(given) == district_key(d):
                same += 1
            else:
                differ.append({"id": r["id"], "annotator": r["annotator"], "place": place, "given": given, "ours": d})
    return {**agreement(table, rng),
            "real_by_reference": {"real": k, "decided": len(decided),
                                  "wilson_95": None if lo is None else [round(lo, 3), round(hi, 3)]},
            "district_answers": {"matching_ours": same, "given": same + len(differ),
                                 "not_matching_for_a_person_to_check": differ}}


def score_h3(labels: pd.DataFrame, rng: np.random.Generator) -> dict:
    its = items("h3")
    table = answers_table("h3", labels)
    judged = [(i, m == "same") for i, m in zip(its, (majority(t) for t in table)) if m in ("same", "different")]
    tp = sum(h and i["_system_same"] for i, h in judged)
    fp = sum((not h) and i["_system_same"] for i, h in judged)
    fn = sum(h and not i["_system_same"] for i, h in judged)
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    strata = sorted({i["_stratum"] for i in its})
    return {**agreement(table, rng), "resolver": _ITEMS["h3_meta"],
            "pairs_system_vs_reference": {
                "pairs_decided": len(judged), "true_merges": tp, "wrong_merges": fp, "missed_merges": fn,
                "precision": None if prec is None else round(prec, 3), "recall": None if rec is None else round(rec, 3),
                "f1": round(2 * prec * rec / (prec + rec), 3) if prec and rec else None},
            "bcubed_on_judged_pairs": bcubed(judged),
            "by_stratum": {s: {"pairs_decided": sum(i["_stratum"] == s for i, _ in judged),
                               "reference_same": sum(h for i, h in judged if i["_stratum"] == s),
                               "system_same": sum(i["_system_same"] for i, _ in judged if i["_stratum"] == s),
                               "agree": sum(h == i["_system_same"] for i, h in judged if i["_stratum"] == s)}
                           for s in strata}}


def score_h5(labels: pd.DataFrame, rng: np.random.Generator) -> dict:
    its = items("h5")
    table = answers_table("h5", labels)
    ref_answer = [majority(t) for t in table]
    by_kind = {kind: dict(Counter(m or "no majority" for i, m in zip(its, ref_answer)
                                  if i["_scarce"] == (kind == "scarce")))
               for kind in ("scarce", "abundant control")}
    aucs = {}
    for sdd in ("_sdd_paper", "_sdd_ctfidf_mean", "_sdd_ctfidf_mean_same_group"):
        pos = [i[sdd] for i, m in zip(its, ref_answer) if m == "interest"]
        neg = [i[sdd] for i, m in zip(its, ref_answer) if m in ("single", "noise")]
        aucs[sdd.lstrip("_")] = {"auc": auc(pos, neg), "interest": len(pos), "single_or_noise": len(neg)}
    # Exploratory (not in the plan): E8's automatic "bound to one place" flag against the reference answer
    e8 = json.loads((REPO / "research" / "results" / "e8_place_concentration.json").read_text(encoding="utf-8"))
    bound = {t["topic_id"]: t["place_bound"] for t in next(r for r in e8["runs"] if r.get("primary"))["topics"]}
    e8_pairs = [(m == "single", bound[i["_topic_id"]]) for i, m in zip(its, ref_answer)
                if m in ("interest", "single", "noise") and i["_topic_id"] in bound]
    return {**agreement(table, rng), "reference_by_kind": by_kind, "auc_of_each_sdd_for_a_distinct_interest": aucs,
            "exploratory_e8_place_bound_vs_reference_single": {
                "topics": len(e8_pairs), "both_single": sum(a and b for a, b in e8_pairs),
                "e8_only": sum(b and not a for a, b in e8_pairs), "reference_only": sum(a and not b for a, b in e8_pairs),
                "neither": sum(not a and not b for a, b in e8_pairs)}}


SCORERS = {"h1": score_h1, "h2": score_h2, "h3": score_h3, "h5": score_h5}
TITLES = {"h1": "H1 tiers", "h2": "H2 real places", "h3": "H3 same place or not", "h5": "H5 small topics"}


def markdown(result: dict) -> str:
    lines = ["# Human checks H1, H2, H3, H5: scores", "",
             f"Snapshot `{result['snapshot']}`; labels from `{result['labels_folder']}`; seed {result['seed']}, "
             f"{result['bootstrap']} bootstrap draws. The reference answer is the annotators' majority.", ""]
    if not result["tasks"]:
        lines.append("No labels yet.")
    for task, r in result["tasks"].items():
        ci = r["alpha_ci_95"]
        lines += [f"## {TITLES[task]}", "",
                  f"{r['annotators']} annotators; {r['items_with_2_or_more_answers']} of {r['items']} items with two "
                  f"or more answers. Krippendorff's alpha {r['alpha']}" + (f" [{ci[0]}, {ci[1]}]" if ci else "")
                  + f"; answer pairs agreeing {r['agreeing_answer_pairs']}.", "", "```",
                  json.dumps({k: v for k, v in r.items() if k not in ("alpha", "alpha_ci_95", "agreeing_answer_pairs",
                                                                     "items", "items_with_2_or_more_answers",
                                                                     "annotators", "labels_sha256")},
                             indent=1, ensure_ascii=False), "```", ""]
    return "\n".join(lines) + "\n"


def score(labels_dir: Path, out_dir: Path) -> int:
    rng = np.random.default_rng(SEED)
    result = {"snapshot": ref(), "seed": SEED, "bootstrap": BOOT, "labels_folder": str(labels_dir), "tasks": {}}
    for task, scorer in SCORERS.items():
        path = labels_dir / f"{task}.csv"
        if not path.exists():
            continue
        labels = pd.read_csv(path, dtype=str, keep_default_na=False)
        result["tasks"][task] = {"annotators": labels["annotator"].nunique(),
                                 "labels_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                 **scorer(labels, rng)}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "h_annotation_scores.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n",
                                                      encoding="utf-8")
    md = markdown(result)
    (out_dir / "h_annotation_scores.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["collect", "score"])
    parser.add_argument("--returned", default=str(HERE / "returned"), help="collect: one folder per annotator code")
    parser.add_argument("--labels", default=str(HERE / "labels"))
    parser.add_argument("--out", default=str(REPO / "research" / "results"), help="score: where results go")
    args = parser.parse_args()
    if args.step == "collect":
        return collect(Path(args.returned), Path(args.labels))
    return score(Path(args.labels), Path(args.out))


if __name__ == "__main__":
    sys.exit(main())
