"""Experiment E1: does "no long-tail topic" depend on how the semantic difference degree (SDD) is defined?

The submitted paper (Section IV-A) adapts the long-tail rule of Zhang et al. in two ways:
  * SDD(t) = 1 - max cosine similarity of the topic's *label embedding* to any *abundant* topic,
    where Zhang et al. use the *mean* cosine dissimilarity of *c-TF-IDF* vectors to *all other* topics;
  * a topic is scarce below min(2%, 0.5/|T|) instead of a fixed 2%.
The paper reports 0 long-tail topics. This experiment recomputes the rule on the *same* 58 topics of the
frozen paper snapshot under several SDD definitions, without a model or an API, so it runs anywhere:

  paper      saved SDD values from data/long_tail_flags.json (MiniLM on the Gemini topic labels, max to abundant)
  ctfidf_mean   Zhang et al.'s definition: mean (1 - cos) of c-TF-IDF vectors to every other topic
  ctfidf_mean_same_group   the same, but only against topics of the same language group, because Bangla
             and non-Bangla topics share almost no vocabulary and would look "different" for that reason alone
  centroid_max / centroid_mean   the e5 review-embedding centroids saved with the topic model (max to an
             abundant topic, or mean to all others)

Each definition is crossed with both scarcity cut-offs. It also reports how many reviews in each topic are
BERTopic outliers that were moved to their nearest topic, which inflates large topics.

This is a new, separate analysis. It does not change any number in the submitted paper.

    python research/experiments/sdd_definitions.py
Writes research/results/e1_sdd_definitions.json and .md.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "research"))
from verify_paper_numbers import ref  # noqa: E402  (same snapshot resolution as the verifier)

OUT = REPO / "research" / "results"
SDD_THRESHOLD = 0.6
TOKENS = r"(?u)[\wঀ-৿]{2,}"   # keeps Bangla words whole (vowel signs are not \w in Python)


def snap(path: str) -> bytes:
    return subprocess.run(["git", "show", f"{ref()}:{path}"], cwd=REPO, capture_output=True, check=True).stdout


def ctfidf(docs_per_topic: list[str]) -> np.ndarray:
    """BERTopic's class-based TF-IDF: tf(t,c) normalised per class, times log(1 + A / f_t)."""
    counts = CountVectorizer(token_pattern=TOKENS, lowercase=True, min_df=1).fit_transform(docs_per_topic)
    counts = counts.toarray().astype(float)
    tf = counts / np.maximum(counts.sum(axis=1, keepdims=True), 1)
    avg_words = counts.sum() / counts.shape[0]
    idf = np.log(1 + avg_words / np.maximum(counts.sum(axis=0), 1))
    w = tf * idf
    return w / np.maximum(np.linalg.norm(w, axis=1, keepdims=True), 1e-12)


def unit(m: np.ndarray) -> np.ndarray:
    return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-12)


def sdd_mean(sim: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray:
    out = np.zeros(len(sim))
    for i in range(len(sim)):
        others = [j for j in range(len(sim)) if j != i and (mask is None or mask[i, j])]
        out[i] = float(np.mean([1 - sim[i, j] for j in others])) if others else 1.0
    return out


def sdd_max_to_abundant(sim: np.ndarray, abundant: np.ndarray) -> np.ndarray:
    out = np.zeros(len(sim))
    for i in range(len(sim)):
        others = [j for j in np.flatnonzero(abundant) if j != i]
        out[i] = 1 - max(sim[i, j] for j in others) if others else 1.0
    return out


def main() -> int:
    flags = pd.DataFrame(json.loads(snap("data/long_tail_flags.json")))
    topics = pd.read_csv(io.BytesIO(snap("data/topics_summary.csv")))
    group = dict(zip(topics["Topic"], topics["language_group"]))
    rwt = pd.read_csv(io.BytesIO(snap("data/reviews_with_topics.csv")),
                      usecols=["review_id", "source", "topic_id", "topic_assignment", "review_text_clean"],
                      dtype={"review_text_clean": str}, keep_default_na=False)
    model_reviews = rwt[rwt["topic_assignment"].isin(["cluster", "reassigned"])].copy()
    model_reviews["topic_id"] = model_reviews["topic_id"].astype(int)

    ids = [int(t) for t in flags["topic_id"]]
    n_total = int(flags["review_count"].sum())
    share = flags["review_count"].to_numpy() / n_total
    cuts = {"paper min(2%, 0.5/|T|)": min(0.02, 0.5 / len(ids)), "Zhang et al. 2%": 0.02}

    docs = [" ".join(model_reviews.loc[model_reviews.topic_id == t, "review_text_clean"]) for t in ids]
    sim_ct = unit(ctfidf(docs)) @ unit(ctfidf(docs)).T
    same_group = np.array([[group[a] == group[b] for b in ids] for a in ids])

    cz = np.load(io.BytesIO(snap("data/topic_centroids.npz")), allow_pickle=True)
    order = {int(t): i for i, t in enumerate(cz["topic_ids"])}
    cent = unit(cz["centroids"][[order[t] for t in ids]])
    sim_ce = cent @ cent.T

    reassigned = model_reviews.groupby("topic_id")["topic_assignment"].apply(lambda s: (s == "reassigned").mean())

    rows, summary = [], []
    for cut_name, cut in cuts.items():
        scarce = share < cut
        abundant = ~scarce
        defs = {
            "paper (label embedding, max to abundant)": flags["sdd"].to_numpy(),
            "c-TF-IDF, mean to all others (Zhang et al.)": sdd_mean(sim_ct),
            "c-TF-IDF, mean to others in the same language group": sdd_mean(sim_ct, same_group),
            "review centroid, max to abundant": sdd_max_to_abundant(sim_ce, abundant),
            "review centroid, mean to all others": sdd_mean(sim_ce),
        }
        for name, sdd in defs.items():
            lt = scarce & (sdd > SDD_THRESHOLD)
            summary.append({
                "scarcity_cut": cut_name, "scarcity_value": round(cut, 5), "sdd_definition": name,
                "scarce_topics": int(scarce.sum()), "max_sdd_among_scarce": round(float(sdd[scarce].max()), 3),
                "median_sdd_among_scarce": round(float(np.median(sdd[scarce])), 3),
                "long_tail_topics": int(lt.sum()),
                "long_tail_bangla_group": int((lt & np.array([group[t] == "bangla" for t in ids])).sum()),
                "long_tail_labels": [flags["interpreted_label"].iloc[i] for i in np.flatnonzero(lt)],
            })
    for i, t in enumerate(ids):
        rows.append({"topic_id": t, "label": flags["interpreted_label"].iloc[i], "group": group[t],
                     "reviews": int(flags["review_count"].iloc[i]), "share": round(float(share[i]), 4),
                     "reassigned_share": round(float(reassigned.get(t, 0.0)), 3),
                     "preference": flags["preference"].iloc[i],
                     "sdd_paper": round(float(flags["sdd"].iloc[i]), 3),
                     "sdd_ctfidf_mean": round(float(sdd_mean(sim_ct)[i]), 3),
                     "sdd_ctfidf_mean_same_group": round(float(sdd_mean(sim_ct, same_group)[i]), 3)})

    by_pref = (model_reviews.merge(flags[["topic_id", "preference"]], on="topic_id")
               .groupby("preference")["topic_assignment"].agg(reviews="size", reassigned=lambda s: int((s == "reassigned").sum())))
    by_pref["reassigned_share"] = (by_pref["reassigned"] / by_pref["reviews"]).round(3)
    result = {
        "snapshot": ref(), "topics": len(ids), "reviews_in_topic_model": n_total,
        "outliers_reassigned": int((model_reviews["topic_assignment"] == "reassigned").sum()),
        "summary": summary, "topics_detail": rows,
        "preferences": by_pref.sort_values("reviews", ascending=False).reset_index().to_dict("records"),
        "notes": [
            "c-TF-IDF uses review_text_clean of the reviews the topic model saw (cluster + reassigned), "
            "token pattern keeps Bangla words whole, no stop-word list (as BERTopic's default).",
            "Zhang et al. compute SDD on c-TF-IDF of English text; across Bangla and non-Bangla topics the "
            "vocabularies barely overlap, so the cross-group variant mostly measures script, not interest.",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e1_sdd_definitions.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = ["# E1: the long-tail rule under different SDD definitions (paper snapshot)", "",
             f"{len(ids)} topics, {n_total:,} reviews in the topic model, of which "
             f"{result['outliers_reassigned']:,} ({result['outliers_reassigned'] / n_total:.1%}) were outliers moved "
             "to their nearest topic.", "",
             "| Scarcity cut | SDD definition | Scarce | Max SDD (scarce) | Median SDD (scarce) | Long-tail | of which Bangla |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for s in summary:
        lines.append(f"| {s['scarcity_cut']} | {s['sdd_definition']} | {s['scarce_topics']} | {s['max_sdd_among_scarce']} | "
                     f"{s['median_sdd_among_scarce']} | {s['long_tail_topics']} | {s['long_tail_bangla_group']} |")
    lines += ["", "## Reassigned outliers by preference", "", "| Preference | Reviews | Reassigned outliers | Share |",
              "|---|---:|---:|---:|"]
    for p in result["preferences"]:
        lines.append(f"| {p['preference']} | {p['reviews']:,} | {p['reassigned']:,} | {p['reassigned_share']:.1%} |")
    lines += ["", "Long-tail topics found under each definition:", ""]
    for s in summary:
        if s["long_tail_topics"]:
            lines.append(f"- {s['scarcity_cut']}, {s['sdd_definition']}: " + "; ".join(s["long_tail_labels"]))
    (OUT / "e1_sdd_definitions.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
