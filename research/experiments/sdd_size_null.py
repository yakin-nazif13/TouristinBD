"""Experiment E3 (pre-registered in research/PREREGISTRATION.md): is a high semantic difference just smallness?

Zhang et al.'s SDD is the mean c-TF-IDF dissimilarity of a topic to every other topic. E1 found that every small
topic of the professor-review draft passes it (38 of 38). A small topic has few words, so its c-TF-IDF vector is
sparse, and sparse vectors are far from everything. If that alone explains the 38, random groups of reviews of the
same size should pass just as often. This experiment tests that.

E3a  Spearman's rho between log(topic size) and SDD over the 58 topics, with a 95% bootstrap interval.
E3b  For every scarce topic t (n_t reviews), 200 pseudo-topics of n_t reviews replace t in the c-TF-IDF
     computation and get an SDD the same way:
       N1  reviews drawn at random from all topic-model reviews of t's language group;
       N2  reviews drawn at random from the largest topic of t's language group (not a distinct interest).
     Reported: the share of pseudo-topics above 0.6 by size, each real topic's percentile in its N1 null, and the
     number of scarce topics above the 95th percentile of their N1 null ("distinct beyond size").

Decision rule (fixed beforehand): where at least half of the N1 or N2 pseudo-topics of a size exceed 0.6, the
c-TF-IDF SDD cannot tell a niche interest from a random sample of that size.

Reads only the frozen snapshot (git show paper-ieee-2026-12-04:...). Seed 20261206.

    python research/experiments/sdd_size_null.py
Writes research/results/e3_sdd_size_null.json and .md.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import spearmanr
from sklearn.feature_extraction.text import CountVectorizer

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "research" / "experiments"))
sys.path.insert(0, str(REPO / "research"))
from sdd_definitions import SDD_THRESHOLD, TOKENS, snap  # noqa: E402
from verify_paper_numbers import ref  # noqa: E402

OUT = REPO / "research" / "results"
SEED = 20261206
DRAWS = 200
BOOT = 5000


def load():
    flags = pd.DataFrame(json.loads(snap("data/long_tail_flags.json")))
    topics = pd.read_csv(io.BytesIO(snap("data/topics_summary.csv")))
    group = dict(zip(topics["Topic"].astype(int), topics["language_group"]))
    rwt = pd.read_csv(io.BytesIO(snap("data/reviews_with_topics.csv")),
                      usecols=["review_id", "source", "place_name", "topic_id", "topic_assignment", "review_text_clean"],
                      dtype={"review_text_clean": str}, keep_default_na=False)
    model = rwt[rwt["topic_assignment"].isin(["cluster", "reassigned"])].copy()
    model["topic_id"] = model["topic_id"].astype(int)
    model["group"] = model["topic_id"].map(group)
    return flags, group, model.reset_index(drop=True)


class CTFIDF:
    """Class-based TF-IDF exactly as in E1 (and BERTopic), computed from per-review word counts so that one
    class can be swapped for a pseudo-class cheaply."""

    def __init__(self, review_counts: sparse.csr_matrix, members: list[np.ndarray]):
        self.X = review_counts
        self.base = sparse.vstack([sparse.csr_matrix(self.X[m].sum(axis=0)) for m in members]).tocsr()

    def sims(self, row: int, replacement: sparse.csr_matrix | None = None) -> np.ndarray:
        """Cosine similarity of class `row` (or of the pseudo-class put in its place) to every class."""
        counts = self.base if replacement is None else sparse.vstack(
            [self.base[:row], replacement, self.base[row + 1:]]).tocsr()
        counts = counts.astype(float)
        totals = np.asarray(counts.sum(axis=1)).ravel()
        tf = sparse.diags(1 / np.maximum(totals, 1)) @ counts
        avg_words = counts.sum() / counts.shape[0]
        idf = np.log(1 + avg_words / np.maximum(np.asarray(counts.sum(axis=0)).ravel(), 1))
        w = (tf @ sparse.diags(idf)).tocsr()
        norms = np.sqrt(np.asarray(w.multiply(w).sum(axis=1)).ravel())
        return np.asarray((w @ w[row].T).todense()).ravel() / np.maximum(norms * norms[row], 1e-12)


def sdd_from(sims: np.ndarray, row: int, mask: np.ndarray | None) -> float:
    others = [j for j in range(len(sims)) if j != row and (mask is None or mask[j])]
    return float(np.mean(1 - sims[others])) if others else 1.0


def boot_spearman(x: np.ndarray, y: np.ndarray, rng: np.random.Generator) -> tuple[float, float, float]:
    rho = spearmanr(x, y).statistic
    reps = []
    for _ in range(BOOT):
        i = rng.integers(0, len(x), len(x))
        if len(set(x[i])) > 1 and len(set(y[i])) > 1:
            reps.append(spearmanr(x[i], y[i]).statistic)
    return float(rho), float(np.percentile(reps, 2.5)), float(np.percentile(reps, 97.5))


def main() -> int:
    rng = np.random.default_rng(SEED)
    flags, group, model = load()
    ids = [int(t) for t in flags["topic_id"]]
    sizes = flags["review_count"].to_numpy()
    share = sizes / sizes.sum()
    groups = np.array([group[t] for t in ids])
    cuts = {"paper min(2%, 0.5/|T|)": min(0.02, 0.5 / len(ids)), "Zhang et al. 2%": 0.02}

    X = CountVectorizer(token_pattern=TOKENS, lowercase=True, min_df=1).fit_transform(model["review_text_clean"]).tocsr()
    members = [np.flatnonzero(model["topic_id"].to_numpy() == t) for t in ids]
    ct = CTFIDF(X, members)
    same = {i: groups == groups[i] for i in range(len(ids))}
    masks = {"ctfidf_mean": lambda i: None, "ctfidf_mean_same_group": lambda i: same[i]}
    definitions = list(masks)
    real_sims = [ct.sims(i) for i in range(len(ids))]
    real = {name: np.array([sdd_from(real_sims[i], i, masks[name](i)) for i in range(len(ids))]) for name in definitions}

    # E3a: size dependence, for these and for the draft's and E1's other definitions
    e1 = json.loads((OUT / "e1_sdd_definitions.json").read_text(encoding="utf-8"))
    by_id = {r["topic_id"]: r for r in e1["topics_detail"]}
    others = {"paper_label_embedding": np.array([by_id[t]["sdd_paper"] for t in ids])}
    e1_gap = {name: float(np.max(np.abs(np.round(real[name], 3) - np.array([by_id[t]["sdd_" + name] for t in ids]))))
              for name in definitions}
    print(f"  real SDDs against E1's (largest difference after rounding): {e1_gap}", flush=True)
    log_size = np.log(sizes)
    e3a = {name: dict(zip(("rho", "ci_low", "ci_high"), boot_spearman(log_size, v, rng)))
           for name, v in {**real, **others}.items()}

    # E3b: size-matched nulls for every topic that is scarce under the wider (2%) cut
    group_pool = {g: np.flatnonzero(model["group"].to_numpy() == g) for g in set(groups)}
    largest = {g: max((i for i in range(len(ids)) if groups[i] == g), key=lambda i: sizes[i]) for g in set(groups)}
    scarce_any = np.flatnonzero(share < max(cuts.values()))
    rows = []
    for i in scarce_any:
        n, g = int(sizes[i]), groups[i]
        pools = {"N1": group_pool[g], "N2": members[largest[g]]}
        nulls = {}
        for null_name, pool in pools.items():
            sims = [ct.sims(i, sparse.csr_matrix(X[rng.choice(pool, size=n, replace=False)].sum(axis=0)))
                    for _ in range(DRAWS)]
            for name in definitions:
                nulls[(null_name, name)] = np.array([sdd_from(sm, i, masks[name](i)) for sm in sims])
        row = {"topic_id": ids[i], "label": flags["interpreted_label"].iloc[i], "group": g, "reviews": n,
               "share": round(float(share[i]), 4)}
        for name in definitions:
            n1, n2 = nulls[("N1", name)], nulls[("N2", name)]
            row[name] = {"real": round(float(real[name][i]), 3),
                         "N1_mean": round(float(n1.mean()), 3), "N1_p95": round(float(np.percentile(n1, 95)), 3),
                         "N1_share_above_0.6": round(float((n1 > SDD_THRESHOLD).mean()), 3),
                         "N2_mean": round(float(n2.mean()), 3),
                         "N2_share_above_0.6": round(float((n2 > SDD_THRESHOLD).mean()), 3),
                         "percentile_in_N1": round(float((n1 < real[name][i]).mean() * 100), 1),
                         "distinct_beyond_size": bool(real[name][i] > np.percentile(n1, 95))}
        rows.append(row)
        print(f"  topic {ids[i]:>2} ({g}, {n} reviews): " + "; ".join(
            f"{name} real {row[name]['real']} vs N1 {row[name]['N1_mean']} (>0.6: {row[name]['N1_share_above_0.6']:.0%}), "
            f"N2 >0.6: {row[name]['N2_share_above_0.6']:.0%}" for name in definitions), flush=True)

    summary = []
    for cut_name, cut in cuts.items():
        scarce_ids = {ids[i] for i in np.flatnonzero(share < cut)}
        sel = [r for r in rows if r["topic_id"] in scarce_ids]
        for name in definitions:
            summary.append({
                "scarcity_cut": cut_name, "sdd_definition": name, "scarce_topics": len(sel),
                "long_tail_by_rule": sum(r[name]["real"] > SDD_THRESHOLD for r in sel),
                "median_N1_share_above_0.6": round(float(np.median([r[name]["N1_share_above_0.6"] for r in sel])), 3),
                "median_N2_share_above_0.6": round(float(np.median([r[name]["N2_share_above_0.6"] for r in sel])), 3),
                "sizes_where_half_of_N1_or_N2_pass": sum(max(r[name]["N1_share_above_0.6"], r[name]["N2_share_above_0.6"]) >= 0.5 for r in sel),
                "distinct_beyond_size": sum(r[name]["distinct_beyond_size"] for r in sel),
                "distinct_beyond_size_labels": [r["label"] for r in sel if r[name]["distinct_beyond_size"]],
            })

    result = {"experiment": "E3", "snapshot": ref(), "seed": SEED, "draws_per_topic": DRAWS, "bootstrap": BOOT,
              "threshold": SDD_THRESHOLD, "topics": len(ids), "reviews_in_topic_model": int(len(model)),
              "real_sdd_differs_from_e1_by_at_most": e1_gap,
              "e3a_spearman_log_size_vs_sdd": e3a, "e3b_summary": summary, "e3b_topics": rows,
              "notes": ["c-TF-IDF as in E1: review_text_clean of the topic model's reviews, Bangla-safe token pattern, "
                        "no stop words; a pseudo-topic replaces the real topic, so idf is recomputed every time.",
                        "N2 pseudo-topics are subsets of the largest topic of the same language group: by construction "
                        "they are mainstream, not a distinct interest.",
                        "The draft's own SDD (label embeddings of Gemini topic names) cannot be computed for pseudo-topics "
                        "without naming them, so E3b covers the c-TF-IDF definitions only."]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e3_sdd_size_null.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = ["# E3: is a high semantic difference just smallness? (paper snapshot, pre-registered)", "",
             f"Snapshot `{ref()}`; {len(ids)} topics, {len(model):,} reviews; {DRAWS} pseudo-topics per scarce topic and "
             f"null; seed {SEED}.", "", "## E3a. Spearman's rho between log(size) and SDD (58 topics, 95% bootstrap CI)", "",
             "| SDD definition | rho | 95% CI |", "|---|---:|---|"]
    for name, v in e3a.items():
        lines.append(f"| {name} | {v['rho']:.3f} | {v['ci_low']:.3f} to {v['ci_high']:.3f} |")
    lines += ["", "## E3b. Size-matched nulls", "",
              "| Scarcity cut | SDD | Scarce | Long-tail by rule (SDD > 0.6) | Median share of N1 pseudo-topics > 0.6 | "
              "Median share of N2 > 0.6 | Sizes where half of N1 or N2 pass | Distinct beyond size (> N1 p95) |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for s in summary:
        lines.append(f"| {s['scarcity_cut']} | {s['sdd_definition']} | {s['scarce_topics']} | {s['long_tail_by_rule']} | "
                     f"{s['median_N1_share_above_0.6']:.0%} | {s['median_N2_share_above_0.6']:.0%} | "
                     f"{s['sizes_where_half_of_N1_or_N2_pass']} | {s['distinct_beyond_size']} |")
    lines += ["", "Topics distinct beyond their size:", ""]
    for s in summary:
        lines.append(f"- {s['scarcity_cut']}, {s['sdd_definition']}: "
                     + ("; ".join(s["distinct_beyond_size_labels"]) or "none"))
    lines += ["", "## Per topic (c-TF-IDF, mean to all others)", "",
              "| Topic | Group | Reviews | Real SDD | N1 mean | N1 p95 | N1 > 0.6 | N2 > 0.6 | Percentile in N1 |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in sorted(rows, key=lambda r: r["reviews"]):
        c = r["ctfidf_mean"]
        lines.append(f"| {r['label']} | {r['group']} | {r['reviews']} | {c['real']} | {c['N1_mean']} | {c['N1_p95']} | "
                     f"{c['N1_share_above_0.6']:.0%} | {c['N2_share_above_0.6']:.0%} | {c['percentile_in_N1']} |")
    (OUT / "e3_sdd_size_null.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:30]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
