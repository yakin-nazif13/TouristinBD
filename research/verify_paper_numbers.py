"""Independent check of the numbers in the IEEE-format professor-review draft (4 Dec 2026).

Every input is read from the frozen paper snapshot in git (`git show <commit>:<path>`), never from the
working tree, so later pipeline runs cannot change the answer. The statistics (Cohen's and Fleiss' kappa,
Wilson intervals, B-cubed, majority votes, tier agreement) are computed here with this file's own code;
it does not import the project's scripts. Numbers that cannot be recomputed without a model or an API
(topic modelling, Gemini, the student model) are read from the snapshot's saved outputs and marked
"read", not "recomputed".

The tier counts need the snapshot's database. With --tiers the script checks the snapshot out into a
temporary git worktree, builds the database there with the snapshot's own build script, sorts the places
with the snapshot's tier rules, and removes the worktree.

    python research/verify_paper_numbers.py              # everything except the tier rebuild (~10 s)
    python research/verify_paper_numbers.py --tiers      # also rebuild the snapshot database (~2 min)

Writes research/results/paper_verification.json and prints one line per claim.
Exit code 1 if any recomputed number disagrees with the paper.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
SNAPSHOT = "paper-ieee-2026-12-04"          # tag; falls back to the commit if the tag is missing
SNAPSHOT_COMMIT = "7aa9e6c"
OUT = REPO / "research" / "results" / "paper_verification.json"

results: list[dict] = []


# ----------------------------------------------------------------------------- reading the snapshot

def ref() -> str:
    ok = subprocess.run(["git", "rev-parse", "--verify", "--quiet", SNAPSHOT + "^{commit}"], cwd=REPO,
                        capture_output=True, text=True)
    return SNAPSHOT if ok.returncode == 0 else SNAPSHOT_COMMIT


def snap_bytes(path: str) -> bytes:
    res = subprocess.run(["git", "show", f"{ref()}:{path}"], cwd=REPO, capture_output=True)
    if res.returncode != 0:
        raise FileNotFoundError(f"{path} is not in the snapshot: {res.stderr.decode(errors='replace').strip()}")
    return res.stdout


def csv(path: str, **kw) -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(snap_bytes(path)), encoding="utf-8-sig", **kw)


def js(path: str):
    return json.loads(snap_bytes(path).decode("utf-8"))


# ----------------------------------------------------------------------------- statistics (own code)

def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (centre - half, centre + half)


def cohen_kappa(a: list, b: list) -> float:
    n = len(a)
    labels = sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[l] * cb[l] for l in labels) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def fleiss_kappa(table: list[list[int]]) -> float:
    """table[i][j] = raters who put item i in category j; every row sums to the same rater count."""
    n_items, raters = len(table), sum(table[0])
    p_j = [sum(row[j] for row in table) / (n_items * raters) for j in range(len(table[0]))]
    p_i = [(sum(c * c for c in row) - raters) / (raters * (raters - 1)) for row in table]
    p_bar, pe = sum(p_i) / n_items, sum(p * p for p in p_j)
    return (p_bar - pe) / (1 - pe)


def prf(pred: list[int], truth: list[int]) -> dict:
    tp = sum(p == 1 and t == 1 for p, t in zip(pred, truth))
    fp = sum(p == 1 and t == 0 for p, t in zip(pred, truth))
    fn = sum(p == 0 and t == 1 for p, t in zip(pred, truth))
    tn = sum(p == 0 and t == 0 for p, t in zip(pred, truth))
    precision = tp / (tp + fp) if tp + fp else float("nan")
    recall = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall, "f1": f1}


def bcubed(pred: dict, gold: dict) -> tuple[float, float, float]:
    items = [i for i in pred if i in gold]
    ps, rs = [], []
    for i in items:
        same_p = {o for o in items if pred[o] == pred[i]}
        same_g = {o for o in items if gold[o] == gold[i]}
        ps.append(len(same_p & same_g) / len(same_p))
        rs.append(len(same_p & same_g) / len(same_g))
    p, r = sum(ps) / len(ps), sum(rs) / len(rs)
    return p, r, 2 * p * r / (p + r)


# ----------------------------------------------------------------------------- recording

def check(section: str, claim: str, paper, got, *, tol: float = 0.0, how: str = "recomputed", note: str = "") -> None:
    if isinstance(paper, (int, float)) and isinstance(got, (int, float)):
        ok = abs(float(paper) - float(got)) <= tol + 1e-9
    else:
        ok = paper == got
    status = "MATCH" if ok else "DIFFERS"
    results.append({"section": section, "claim": claim, "paper": paper, "reproduced": got, "status": status,
                    "how": how, "note": note})
    shown = f"{got:.4f}" if isinstance(got, float) else str(got)
    print(f"{status:7} [{how:10}] {section:12} {claim}: paper {paper} | reproduced {shown}" + (f"  ({note})" if note else ""))


def finding(section: str, text: str) -> None:
    results.append({"section": section, "claim": text, "status": "FINDING", "how": "inspection"})
    print(f"FINDING              {section:12} {text}")


# ----------------------------------------------------------------------------- the checks

def corpus() -> None:
    df = csv("data/processed_reviews.csv", dtype=str, keep_default_na=False)
    reg = csv("data/place_names.csv", dtype=str, keep_default_na=False)
    division = dict(zip(reg["canonical_name"], reg["division"]))
    n = len(df)
    check("Table I", "reviews", 15518, n)
    check("Table I", "places", 116, df["place_name"].nunique())
    check("Table I", "divisions", 8, len({division.get(p) for p in df["place_name"].unique()} - {None, ""}))
    src = df["source"].value_counts().to_dict()
    for name, paper in (("google_maps", 14603), ("youtube", 676), ("booking.com", 238), ("visitor", 1)):
        check("Table I", f"source {name}", paper, int(src.get(name, 0)))
    # The paper's language labels are Phase 3's own (detected_language in processed_reviews is the platform-era guess).
    labels = csv("data/phase3_language_labels.csv", dtype=str, keep_default_na=False)
    check("Table I", "language labels cover every review", n, int(labels["review_id"].isin(df["review_id"]).sum()))
    lang = labels["language_label"].value_counts().to_dict()
    for name, paper in (("en", 10481), ("bn", 4521), ("mixed", 281), ("bn-latn", 148), ("other", 84)):
        check("Table I", f"language {name}", paper, int(lang.get(name, 0)))
    share = (lang.get("bn", 0) + lang.get("bn-latn", 0) + lang.get("mixed", 0)) / n
    check("Table I", "Bangla, Banglish or mixed (%)", 31.9, round(100 * share, 1))
    original = (df["review_text_original"].str.strip() != "").sum()
    check("Table I", "labelled from the reviewer's own words (%)", 96.5, round(100 * original / n, 1),
          note=f"{original} reviews keep the original text")
    rating = pd.to_numeric(df["review_rating"], errors="coerce")
    check("Table I", "mean rating", 4.51, round(rating.mean(), 2))
    check("Table I", "five-star share (%)", 66.8, round(100 * (rating == 5).sum() / rating.notna().sum(), 1))
    dates = pd.to_datetime(df["review_date"], errors="coerce", utc=True, format="mixed").dropna()
    check("Table I", "date range", "2011-08 .. 2026-12", f"{dates.min():%Y-%m} .. {dates.max():%Y-%m}")
    words = df["review_text_clean"].str.split().str.len()
    check("Data", "median length (words)", 33, int(words.median()), how="recomputed",
          note="PAPER_RESULTS.md; the paper does not quote it")


def track_a() -> None:
    mapping = pd.DataFrame(js("data/topic_preference_mapping.json"))
    sims = mapping["similarity"].astype(float)
    check("V-A", "topics", 58, len(mapping))
    topics = csv("data/topics_summary.csv")
    groups = topics["language_group"].value_counts().to_dict()
    check("V-A", "non-Bangla / Bangla topics", "39/19", f"{groups.get('other', 0)}/{groups.get('bangla', 0)}")
    check("V-A", "preferences", 20, mapping["preference_id"].nunique() if mapping["preference_id"].nunique() == 20
          else len(js("data/topic_preferences.json")))
    check("V-A", "mean topic-preference similarity", 0.734, round(sims.mean(), 3))
    check("V-A", "similarity range", "0.510-0.924", f"{sims.min():.3f}-{sims.max():.3f}")
    check("V-A", "share of topics above 0.6 (%)", 91.4, round(100 * (sims > 0.6).mean(), 1))
    check("V-A", "topics below 0.4", 0, int((sims < 0.4).sum()))

    flags = pd.DataFrame(js("data/long_tail_flags.json"))
    scarce = flags[flags["scarce"]]
    check("V-B", "scarce topics (below min(2%, 0.5/|T|))", 38, len(scarce))
    check("V-B", "reviews in scarce topics", 2502, int(scarce["review_count"].sum()))
    check("V-B", "share of reviews in scarce topics (%)", 16.9,
          round(100 * scarce["review_count"].sum() / flags["review_count"].sum(), 1),
          note=f"of {int(flags['review_count'].sum())} reviews with a topic")
    check("V-B", "topics below 2%", 51, int((flags["corpus_share"] < 0.02).sum()))
    check("V-B", "highest SDD among scarce topics", 0.479, round(scarce["sdd"].max(), 3))
    check("V-B", "long-tail topics", 0, int(flags["is_long_tail"].sum()))

    p5 = js("data/phase5_validation_report.json")
    d1, d2 = p5["direction1_precision"], p5["direction2_coverage"]
    check("V-A", "Direction 1 pass / close calls", "36/22", f"{d1['pass']}/{d1['ambiguous_flags']}", how="read")
    check("V-A", "Direction 2 adequate / too few / too many", "11/9/0",
          f"{d2['adequate']}/{d2['under_coverage']}/{d2['over_coverage']}", how="read")

    # Table II, reviews per preference (the topic corpus of 14,841), from Phase 7's table, re-added from the
    # topic sizes so the table and the topics agree.
    freq = csv("data/phase7_preference_frequency.csv")
    check("Table II", "reviews in the preference table", 14841, int(freq["review_count"].sum()))
    by_pref = flags.groupby("preference")["review_count"].sum()
    check("Table II", "preference rows equal the sum of their topics' reviews", 0,
          int(sum(by_pref.get(r.preference_label, 0) != r.review_count for r in freq.itertuples())))
    for pref, paper in (("Wildlife and Forest Exploration", 6447), ("Waterfalls and Parks Visits", 3600),
                        ("Cave Exploration and Adventure", 33)):
        check("Table II", f"reviews: {pref}", paper, int(freq.loc[freq.preference_label == pref, "review_count"].iloc[0]))

    # Reviews added after the topic model (the 676 YouTube comments) were given the nearest topic.
    rwt = csv("data/reviews_with_topics.csv", usecols=lambda c: c in {"review_id", "topic_id", "source"})
    pref_of = dict(zip(mapping["topic_id"].astype(int), mapping["preference"]))
    yt = rwt[rwt["review_id"].astype(str).str.startswith("yt:")]
    yt_pref = yt["topic_id"].dropna().astype(int).map(pref_of).value_counts()
    if len(yt):
        top_pref, top_n = yt_pref.index[0], int(yt_pref.iloc[0])
        finding("V-A", f"In the snapshot, {top_n} of the {len(yt)} YouTube comments added after the topic model were "
                       f"assigned to '{top_pref}' by nearest topic. Together with that preference's 43.4% share, this "
                       f"suggests its largest topics act as a catch-all for short generic praise rather than a nature "
                       f"interest; the paper reads the share as 'nature dominates'.")

    # The topic count is set by configuration, not found in the data.
    six = js("data/phase6_sensitivity_report.json")
    ladder = six["design"]["mvp_ladder"]
    runs = [m for m in six["metrics"] if m["sample_size"] in ladder and m["min_topic_size"] != "phase4_reference"]
    n_topics = [m["n_topics"] for m in runs]
    sims = ", ".join(f"{m['avg_similarity']:.3f}" for m in runs)
    finding("V-B", f"The size test retrains one BERTopic model on all reviews (no Bangla/other split, no Gemini topic "
                   f"names) and maps its topics to the fixed preferences; its mean similarity is {sims}, against 0.734 "
                   f"for the main model. It tests the stability of a different configuration from the one in Track A.")
    check("V-B", "topics at each corpus size", "39, 39, 39, 39", ", ".join(map(str, n_topics)), how="read")
    finding("V-B", "Every BERTopic run with more than 2,000 reviews is reduced to nr_topics=40 "
                   "(corpus_scaling.LARGE_CORPUS_MAX_TOPICS), and the Bangla group to 20 (BANGLA_MAX_TOPICS). "
                   "So 58 = 39 + 19 and '39 topics at every size' follow from the caps, not from the data. "
                   "The paper does not state the cap.")


def human_check_phase5() -> None:
    sample = csv("data/phase5_manual_review_sample.csv")
    sample["pair_key"] = "T" + sample["topic_id"].astype(str) + "-" + sample["preference_id"].astype(str)
    labels = {}
    for who in ("farhan", "rifat", "unaiza", "yakin"):
        lab = csv(f"data/human_labels/labels_{who}.csv")
        labels[who] = dict(zip(lab["pair_key"], lab["human_label"].astype(int)))
    keys = list(sample["pair_key"])
    table = [[sum(labels[w][k] == 0 for w in labels), sum(labels[w][k] == 1 for w in labels)] for k in keys]
    check("Table III", "Fleiss' kappa (4 annotators, 50 pairs)", 0.327, round(fleiss_kappa(table), 3))
    names = list(labels)
    pair_k = [cohen_kappa([labels[a][k] for k in keys], [labels[b][k] for k in keys])
              for i, a in enumerate(names) for b in names[i + 1:]]
    check("Table III", "mean pairwise Cohen's kappa", 0.335, round(sum(pair_k) / len(pair_k), 3))
    yes = {k: sum(labels[w][k] for w in labels) for k in keys}
    decided = [k for k in keys if yes[k] != 2]
    truth = [int(yes[k] >= 3) for k in decided]
    expect = dict(zip(sample["pair_key"], sample["expected_relation"].astype(int)))
    s = prf([expect[k] for k in decided], truth)
    check("Table III", "pairs with a majority", 40, len(decided))
    check("Table III", "precision vs majority", 0.875, round(s["precision"], 3))
    check("Table III", "recall vs majority", 0.318, round(s["recall"], 3))
    check("Table III", "F1 vs majority", 0.467, round(s["f1"], 3))
    by_type = {t: [yes[k] >= 3 for k in decided if k in set(sample.loc[sample.pair_type == t, "pair_key"])]
               for t in sample["pair_type"].unique()}
    rate = {t: round(sum(v) / len(v), 2) for t, v in by_type.items()}
    check("Table III", "'yes' share: own / second-best / random", "0.88/0.75/0.09",
          f"{rate['mapped_positive']:.2f}/{rate['second_best_challenger']:.2f}/{rate['random_negative']:.2f}")

    # The pipeline also links the 22 close-call topics to their runner-up. Counting those links as a
    # pipeline "yes" is the reading the paper's own method section implies.
    secondary = csv("data/topic_preference_secondary.csv")
    linked = {f"T{t}-{p}" for t, p in zip(secondary["topic_id"], secondary["preference_id"])}
    in_sample = [k for k in keys if k in linked]
    pred2 = [1 if (expect[k] == 1 or k in linked) else 0 for k in decided]
    s2 = prf(pred2, truth)
    finding("V-A", f"{len(in_sample)} of the 50 sampled pairs are secondary links the pipeline makes for close calls "
                   f"({', '.join(in_sample)}), but the evaluation scores them as a pipeline 'no'. Counting them as "
                   f"'yes': precision {s2['precision']:.3f}, recall {s2['recall']:.3f}, F1 {s2['f1']:.3f} "
                   f"(TP {s2['tp']} FP {s2['fp']} FN {s2['fn']} TN {s2['tn']}) on the same 40 decided pairs.")


def track_b() -> None:
    ext = js("data/phase4_extraction_report.json")
    check("V-C", "grounded mentions", 7630, ext["n_mentions"], how="read")
    mentions = csv("data/phase4_mentions.csv", dtype=str, keep_default_na=False)
    check("V-C", "grounded mentions (rows)", 7630, len(mentions))
    check("V-C", "reviews with a mention", 3656, mentions["review_id"].nunique())
    types = mentions["entity_type"].value_counts().to_dict()
    check("V-C", "PLACE/ACTIVITY/FOOD/ACCESS/TIP", "3731/2045/997/567/290",
          "/".join(str(types.get(t, 0)) for t in ("PLACE", "ACTIVITY", "FOOD", "ACCESS", "TIP")))
    bangla = mentions["surface"].str.contains(r"[ঀ-৿]", regex=True)
    check("V-C", "mentions in Bangla script", 2818, int(bangla.sum()))
    check("V-C", "reviews with a Bangla-script mention", 1175, mentions.loc[bangla, "review_id"].nunique())

    variants = csv("data/phase4_entity_variants.csv", dtype=str, keep_default_na=False)
    check("V-C", "surface forms resolved", 840, len(variants))
    per_entity = variants.groupby("entity_id").size()
    check("V-C", "entities", 539, int(per_entity.size))
    check("V-C", "entities with more than one spelling", 122, int((per_entity > 1).sum()))

    gold = csv("data/entity_resolution_gold.csv", dtype=str, keep_default_na=False)
    gold_map = dict(zip(gold["surface"], gold["group_id"]))
    pred_map = dict(zip(variants["surface"], variants["entity_id"]))
    present = [s for s in gold_map if s in pred_map]
    p, r, f = bcubed({s: pred_map[s] for s in present}, gold_map)
    check("V-C", "B-cubed precision / recall / F1", "0.966/0.966/0.966", f"{p:.3f}/{r:.3f}/{f:.3f}")
    groups_present = Counter(gold_map[s] for s in present)
    multi = sum(1 for c in groups_present.values() if c > 1)
    finding("V-C", f"The resolution gold set has {len(gold_map)} spellings in {gold['group_id'].nunique()} groups; "
                   f"{len(present)} spellings ({len(groups_present)} groups) occur in the corpus, and only {multi} of "
                   f"those groups have more than one spelling. The paper's '29 hand-made groups of spelling variants' "
                   f"is 29 spellings, mostly singletons, written by the developers (basis: BUILD_PLAN and corpus surfaces).")

    gaz = csv("data/phase4_gazetteer.csv", dtype=str, keep_default_na=False)
    vis = gaz["visibility"].value_counts().to_dict()
    check("V-C", "visibility of checked places V0/V1/V2/V3", "2/8/18/42",
          "/".join(str(vis.get(v, 0)) for v in ("V0", "V1", "V2", "V3")),
          note=f"{len(gaz)} rows in the gazetteer")
    gem = csv("data/phase4_gem_scores.csv")
    check("V-C", "gem candidates (of 146 entities)", 54, len(gem))
    top = gem.sort_values("gem_score", ascending=False).head(5)
    got = "; ".join(f"{r.canonical_name} {r.gem_score:.2f} {r.visibility} {int(r.n_reviews)}" for r in top.itertuples())
    check("Table IV", "five highest gem scores", "Gangamati 0.91 V0 12; Sardar Bari 0.80 V1 20; Pashur 0.75 V1 10; "
          "Birisiri 0.75 V1 24; Fatrar Chor 0.69 V0 3", got)

    frag = csv("data/fragility_flags.csv", dtype=str, keep_default_na=False)
    fr = frag["fragility"].value_counts().to_dict()
    check("Ethics", "fragile places: protected / ECA", "13/9", f"{fr.get('protected', 0)}/{fr.get('eca', 0)}")


# Three sheet names are written in Bangla. PAPER_RESULTS.md section 10 records that they were matched to the
# system's English names by hand (the last one "likely, not certain"); no committed script does this.
HAND_MATCHES = {"হিমছড়ি পাহাড়": "Himchari Fountain and Hill", "হাম ঝর্ণা": "Hum Hum Waterfall",
                "শাপলা বিল": "Dibir Haor Shapla Bil"}
TIERS = ("gem", "lesser_known", "popular")


def person_checks(snapshot_tiers: dict | None) -> None:
    tv = js("data/v2/results/tiers_vs_person.json")
    rows = [r for r in tv["rows"] if r["person"] in TIERS and r["system"] in TIERS]
    check("V-D", "places in a tier by both, in the committed comparison file", 23, len(rows), how="recomputed",
          note="the file predates the three hand matches below")
    if snapshot_tiers is None:
        finding("V-D", "Run with --tiers to add the three hand-matched Bangla names; without them the committed "
                       "file gives 23 places, not the paper's 26.")
    else:
        stale = [r["matched_as"] for r in rows if snapshot_tiers.get(r["matched_as"]) != r["system"]]
        check("V-D", "system tiers in the comparison file equal the rebuilt snapshot's tiers", 0, len(stale),
              note=", ".join(stale))
        for r in tv["rows"]:
            if r["place"] in HAND_MATCHES and r["person"] in TIERS:
                tier = snapshot_tiers.get(HAND_MATCHES[r["place"]])
                if tier in TIERS:
                    rows.append({**r, "system": tier, "matched_as": HAND_MATCHES[r["place"]]})
        finding("V-D", "The paper's 26-place tier comparison needs three Bangla sheet names matched by hand "
                       "(PAPER_RESULTS.md s.10); no committed script performs that step. Reproduced here from the "
                       "documented matches: " + "; ".join(f"{k} = {v} ({snapshot_tiers.get(v)})" for k, v in HAND_MATCHES.items()))
    if snapshot_tiers is not None:
        tier_agreement(rows)
    discovery_and_language()


def tier_agreement(rows: list[dict]) -> None:
    person, system = [r["person"] for r in rows], [r["system"] for r in rows]
    agree = sum(a == b for a, b in zip(person, system))
    check("V-D", "places in a tier by both", 26, len(rows))
    check("V-D", "agreement", "18/26", f"{agree}/{len(rows)}")
    check("V-D", "Cohen's kappa (tiers)", 0.479, round(cohen_kappa(person, system), 3))
    lo, hi = wilson(agree, len(rows))
    rng = random.Random(20261204)
    boots = []
    for _ in range(5000):
        idx = [rng.randrange(len(rows)) for _ in rows]
        a, b = [person[i] for i in idx], [system[i] for i in idx]
        if len(set(a) | set(b)) > 1:
            boots.append(cohen_kappa(a, b))
    boots.sort()
    check("V-D", "kappa 95% bootstrap lower bound", 0.15, round(boots[int(0.025 * len(boots))], 2), tol=0.03,
          note="percentile bootstrap, 5,000 resamples; Python's generator differs from the original numpy one, "
               "so bounds within 0.03 count as reproduced")
    check("V-D", "kappa 95% bootstrap upper bound", 0.74, round(boots[int(0.975 * len(boots))], 2), tol=0.03)
    for tier, paper in (("gem", "1.00/0.86"), ("popular", "0.73/0.79"), ("lesser_known", "0.20/0.20")):
        tp = sum(p == tier and s == tier for p, s in zip(person, system))
        prec = tp / max(1, sum(s == tier for s in system))
        rec = tp / max(1, sum(p == tier for p in person))
        check("V-D", f"{tier} precision/recall", paper, f"{prec:.2f}/{rec:.2f}")


def discovery_and_language() -> None:
    sheet = csv("data/gold/discovery_check_unaiza.csv", dtype=str, keep_default_na=False)
    answer = sheet["your_answer"].str.strip()
    real = answer.isin(["Y", "D", "?b"])
    wrong = answer.eq("N")
    known = int(real.sum() + wrong.sum())
    check("V-D", "published places judged real", "27 of 28", f"{int(real.sum())} of {known}")
    lo, hi = wilson(int(real.sum()), known)
    check("V-D", "share real, 95% Wilson", "96.4 (82.3-99.4)", f"{100 * real.sum() / known:.1f} ({100 * lo:.1f}-{100 * hi:.1f})")
    gems = sheet["system_tier"].eq("gem")
    check("V-D", "hidden gems judged real", "6 of 6", f"{int((gems & real).sum())} of {int((gems & (real | wrong)).sum())}")
    unsure = int(answer.eq("?b").sum())
    finding("V-D", f"{unsure} of the {int(real.sum())} 'real' answers are '?b' (real, unsure of the district), and one "
                   f"answer is '?', outside the sheet's codes (counted as unknown). The committed sheet has the system's "
                   f"tier in a column next to the answer; the paper says the annotator had not seen the tiers. Whether the "
                   f"column was visible while labelling cannot be told from the repository.")

    bd = csv("data/gold/banglish_detector_check_unaiza.csv", dtype=str, keep_default_na=False)
    a = bd["your_answer"].str.strip().str.lower()
    k = int(a.isin(["banglish", "mixed"]).sum())
    lo, hi = wilson(k, len(bd))
    check("V-E", "detector-misread texts that are Banglish or mixed", "11/12 (64.6-98.5)",
          f"{k}/{len(bd)} ({100 * lo:.1f}-{100 * hi:.1f})")
    lo, hi = wilson(len(bd), len(bd))
    check("V-E", "detector wrong for all 12, Wilson lower bound (%)", 75.7, round(100 * lo, 2), tol=0.06,
          note="exactly 75.75; the paper rounds it down")

    tl = js("data/translation_loss_report.json")
    pairs = csv("data/translation_loss_pairs.csv", dtype=str, keep_default_na=False)
    orig = pairs[pairs["in_original"] == "True"]
    kept = int((orig["in_translation"] == "True").sum())
    check("V-E", "entities kept by translation", 0.69, round(kept / len(orig), 2),
          note=f"{kept}/{len(orig)} named items in {tl['n_bangla_script_pairs']} paired reviews")
    places = orig[orig["entity_type"] == "PLACE"]
    check("V-E", "places kept by translation", "58 of 84",
          f"{int((places['in_translation'] == 'True').sum())} of {len(places)}")
    check("V-E", "Banglish reviews whose meaning translation kept", "0 of 10",
          f"{tl['banglish_meaning_kept']} of {tl['banglish_judged']}", how="read")


def context_numbers() -> None:
    off = js("data/official_register_report.json")["summary"]
    check("V-F", "official spots / mentioned by travellers", "783 / 29", f"{off['official_spots']} / {off['official_matched']}", how="read")
    check("V-F", "reviewed places on their own district's list", "20 of 100",
          f"{off['reviewed_places_on_official_list']} of {off['reviewed_places']}", how="read")
    cov = js("data/coverage_report.json")
    st = cov["by_status"]
    check("V-F", "districts no data / thin / covered", "32/13/19", f"{st['no data']}/{st['thin']}/{st['covered']}", how="read")
    check("V-F", "share of reviews in the three busiest districts (%)", 33, round(100 * cov["top_3_share"]), how="read")
    aud = js("data/phase4_audience_report.json")
    check("VI", "reviewer origin known (%) / domestic / foreign", "33.4 / 5121 / 62",
          f"{100 * aud['labelled_share']:.1f} / {aud['by_audience']['domestic']} / {aud['by_audience']['foreign']}", how="read")
    tests = subprocess.run(["git", "ls-tree", "--name-only", ref(), "scripts/"], cwd=REPO, capture_output=True, text=True)
    n_tests = sum(1 for line in tests.stdout.splitlines() if Path(line).name.startswith("test_") and line.endswith(".py"))
    check("III-E", "test suites", 38, n_tests, how="counted",
          note="test_*.py files in the snapshot; CI ran fewer of them, see the readiness report")


def snapshot_tiers() -> dict:
    """Rebuild the snapshot's database in a temporary worktree and sort its places with its own rules."""
    tmp = Path(tempfile.mkdtemp(prefix="tbd_paper_"))
    wt = tmp / "wt"
    subprocess.run(["git", "worktree", "add", "--detach", str(wt), ref()], cwd=REPO, check=True, capture_output=True)
    try:
        subprocess.run([sys.executable, "scripts/build_phase8_database.py"], cwd=wt, check=True, capture_output=True)
        code = ("import json; from collections import Counter; from backend import db; from backend.routers import tiers; "
                "ps = tiers.all_places(db.connect()); print(json.dumps({p['name']: p['tier'] for p in ps}))")
        out = subprocess.run([sys.executable, "-c", code], cwd=wt, check=True, capture_output=True, text=True)
        tiers = json.loads(out.stdout.strip().splitlines()[-1])
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO, capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)
    c = Counter(tiers.values())
    check("V-C", "tiers gem / lesser-known / popular", "6/28/81", f"{c['gem']}/{c['lesser_known']}/{c['popular']}",
          how="rebuilt", note="snapshot database rebuilt with the snapshot's own build script and tier rules")
    return tiers


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tiers", action="store_true", help="rebuild the snapshot database to check the tier counts")
    args = parser.parse_args()
    commit = subprocess.run(["git", "rev-parse", ref() + "^{commit}"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    print(f"Paper snapshot: {ref()} = {commit}\n")
    corpus()
    track_a()
    human_check_phase5()
    track_b()
    tiers = snapshot_tiers() if args.tiers else None
    person_checks(tiers)
    context_numbers()
    differs = [r for r in results if r["status"] == "DIFFERS"]
    matched = sum(r["status"] == "MATCH" for r in results)
    print(f"\n{matched} match, {len(differs)} differ, {sum(r['status'] == 'FINDING' for r in results)} findings")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"snapshot": ref(), "commit": commit, "results": results}, indent=1, ensure_ascii=False,
                              default=str) + "\n", encoding="utf-8")
    print(f"Saved {OUT.relative_to(REPO)}")
    return 1 if differs else 0


if __name__ == "__main__":
    sys.exit(main())
