"""Experiment E5 (pre-registered in research/PREREGISTRATION.md): an LDA baseline for Track A.

The draft uses BERTopic (multilingual e5 embeddings, two language groups, 58 topics) without comparing it with a
classical topic model. Here LDA is fitted to the same reviews, per language group, with as many topics as the
draft has in that group (39 non-Bangla, 19 Bangla), five seeds each.

  Coherence   NPMI of each topic's top 10 words, from document co-occurrence in the group's reviews (a pair
              that never co-occurs scores -1), averaged over word pairs, then topics.
  Diversity   share of unique words among the top 25 words of every topic.
  Sizes       reviews per topic (each review to its most probable topic); topics no review falls in are listed
              and left out of the counts.
  Long tail   scarce topics under both cut-offs; long-tail topics (scarce and SDD > 0.6) under both c-TF-IDF SDDs,
              computed exactly as E1; the E3 size-adjusted count (above the 95th percentile of 200 random
              same-size samples from the same language group).
  Stability   mean pairwise adjusted Rand index of the five LDA partitions.

Vocabulary for LDA and for coherence: the draft's BERTopic vectorizer settings (its token pattern and its English
plus Bangla stop words, read from the snapshot's scripts/topic_embedding.py), unigrams, words in at least two
reviews. BERTopic's top words are recomputed by c-TF-IDF from the same matrix. No model is called better unless
the difference holds for every seed.

Reads only the frozen snapshot. Seeds 0-4 for LDA, 20261206 for the null samples.

    python research/experiments/lda_baseline.py
Writes research/results/e5_lda_baseline.json and .md.
"""

from __future__ import annotations

import ast
import io
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.decomposition import LatentDirichletAllocation
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer
from sklearn.metrics import adjusted_rand_score

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "research" / "experiments"))
sys.path.insert(0, str(REPO / "research"))
from sdd_definitions import SDD_THRESHOLD, TOKENS, snap  # noqa: E402
from sdd_size_null import CTFIDF, sdd_from  # noqa: E402
from verify_paper_numbers import ref  # noqa: E402

OUT = REPO / "research" / "results"
SEEDS = [0, 1, 2, 3, 4]
NULL_SEED = 20261206
DRAWS = 200
TOP_COH, TOP_DIV = 10, 25


def draft_vocabulary() -> tuple[str, list[str]]:
    """The token pattern and stop words of the draft's BERTopic vectorizer, read from the snapshot's source
    (importing the module would load the embedding model)."""
    tree = ast.parse(snap("scripts/topic_embedding.py").decode("utf-8"))
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name == "TOKEN_PATTERN":
                found[name] = ast.literal_eval(node.value)
            elif name == "BANGLA_STOP_WORDS":
                found[name] = node.value.args[0].func.value.value.split()
    return found["TOKEN_PATTERN"], sorted(set(ENGLISH_STOP_WORDS) | set(found["BANGLA_STOP_WORDS"]))


def npmi(top: list[np.ndarray], B: sparse.csc_matrix) -> list[float]:
    """Mean NPMI over the word pairs of each topic; B is the binary review-word matrix."""
    n = B.shape[0]
    df = np.asarray(B.sum(axis=0)).ravel()
    out = []
    for words in top:
        vals = []
        for a, b in itertools.combinations(words, 2):
            joint = B[:, a].multiply(B[:, b]).sum()
            if joint == 0:
                vals.append(-1.0)
                continue
            p_ab, p_a, p_b = joint / n, df[a] / n, df[b] / n
            vals.append(1.0 if p_ab == 1 else float(np.log(p_ab / (p_a * p_b)) / -np.log(p_ab)))
        out.append(float(np.mean(vals)))
    return out


def ctfidf_top(X: sparse.csr_matrix, labels: np.ndarray, k: int) -> list[np.ndarray]:
    """Top-k words of each class by c-TF-IDF (as BERTopic), classes in sorted label order."""
    classes = sorted(set(labels))
    counts = sparse.vstack([sparse.csr_matrix(X[labels == c].sum(axis=0)) for c in classes]).toarray().astype(float)
    tf = counts / np.maximum(counts.sum(axis=1, keepdims=True), 1)
    idf = np.log(1 + counts.sum() / counts.shape[0] / np.maximum(counts.sum(axis=0), 1))
    w = tf * idf
    return [np.argsort(-row)[:k] for row in w]


def diversity(tops: list[list[str]]) -> float:
    words = [w for t in tops for w in t]
    return len(set(words)) / len(words)


def long_tail(partition: np.ndarray, groups_of: dict, X_sdd: sparse.csr_matrix, rng: np.random.Generator,
              group_col: np.ndarray) -> dict:
    """Scarcity, SDD (E1's two c-TF-IDF definitions) and E3's size-adjusted count for one partition."""
    ids = sorted(set(partition))
    sizes = np.array([(partition == t).sum() for t in ids])
    share = sizes / sizes.sum()
    members = [np.flatnonzero(partition == t) for t in ids]
    ct = CTFIDF(X_sdd, members)
    groups = np.array([groups_of[t] for t in ids])
    masks = {"ctfidf_mean": lambda i: None, "ctfidf_mean_same_group": lambda i: groups == groups[i]}
    sims = [ct.sims(i) for i in range(len(ids))]
    sdd = {name: np.array([sdd_from(sims[i], i, m(i)) for i in range(len(ids))]) for name, m in masks.items()}
    cuts = {"paper min(2%, 0.5/|T|)": min(0.02, 0.5 / len(ids)), "Zhang et al. 2%": 0.02}
    pool = {g: np.flatnonzero(group_col == g) for g in set(groups)}
    beyond = {name: {} for name in masks}
    for i in np.flatnonzero(share < max(cuts.values())):
        draws = [ct.sims(i, sparse.csr_matrix(X_sdd[rng.choice(pool[groups[i]], size=sizes[i], replace=False)].sum(axis=0)))
                 for _ in range(DRAWS)]
        for name, m in masks.items():
            null = np.array([sdd_from(s, i, m(i)) for s in draws])
            beyond[name][i] = bool(sdd[name][i] > np.percentile(null, 95))
    out = {"topics": len(ids), "size_min": int(sizes.min()), "size_median": float(np.median(sizes)),
           "size_max": int(sizes.max()), "by_cut": {}}
    for cut_name, cut in cuts.items():
        scarce = share < cut
        out["by_cut"][cut_name] = {"scarce": int(scarce.sum()), **{
            name: {"long_tail_by_rule": int((scarce & (sdd[name] > SDD_THRESHOLD)).sum()),
                   "distinct_beyond_size": int(sum(beyond[name].get(i, False) for i in np.flatnonzero(scarce)))}
            for name in masks}}
    return out


def main() -> int:
    t0 = time.time()
    token_pattern, stop_words = draft_vocabulary()
    topics = pd.read_csv(io.BytesIO(snap("data/topics_summary.csv")))
    group_of = {int(t): g for t, g in zip(topics["Topic"], topics["language_group"])}
    k_by_group = topics["language_group"].value_counts().to_dict()
    rwt = pd.read_csv(io.BytesIO(snap("data/reviews_with_topics.csv")),
                      usecols=["review_id", "topic_id", "topic_assignment", "review_text_clean"],
                      dtype={"review_text_clean": str}, keep_default_na=False)
    model = rwt[rwt["topic_assignment"].isin(["cluster", "reassigned"])].copy().reset_index(drop=True)
    model["topic_id"] = model["topic_id"].astype(int)
    model["group"] = model["topic_id"].map(group_of)
    X_sdd = CountVectorizer(token_pattern=TOKENS, lowercase=True, min_df=1).fit_transform(model["review_text_clean"]).tocsr()

    per_group = {}
    for g, k in sorted(k_by_group.items()):
        idx = np.flatnonzero(model["group"].to_numpy() == g)
        vec = CountVectorizer(token_pattern=token_pattern, stop_words=stop_words, lowercase=True, min_df=2)
        X = vec.fit_transform(model.loc[idx, "review_text_clean"]).tocsr()
        vocab = np.array(vec.get_feature_names_out())
        B = (X > 0).astype(np.int32).tocsc()
        draft_labels = model.loc[idx, "topic_id"].to_numpy()
        tops = ctfidf_top(X, draft_labels, TOP_DIV)
        per_group[g] = {"reviews": int(len(idx)), "vocabulary": int(len(vocab)), "k": int(k),
                        "bertopic": {"npmi": float(np.mean(npmi([t[:TOP_COH] for t in tops], B))),
                                     "diversity": diversity([list(vocab[t]) for t in tops]),
                                     "top_words": [list(vocab[t[:TOP_COH]]) for t in tops]},
                        "lda": []}
        print(f"  {g}: {len(idx)} reviews, {len(vocab)} words, k={k}; BERTopic NPMI "
              f"{per_group[g]['bertopic']['npmi']:.4f}, diversity {per_group[g]['bertopic']['diversity']:.3f}", flush=True)
        for seed in SEEDS:
            lda = LatentDirichletAllocation(n_components=k, learning_method="online", max_iter=20, random_state=seed)
            theta = lda.fit_transform(X)
            labels = theta.argmax(axis=1)
            word_tops = [np.argsort(-row)[:TOP_DIV] for row in lda.components_]
            per_group[g]["lda"].append({
                "seed": seed, "labels": labels,
                "npmi": float(np.mean(npmi([t[:TOP_COH] for t in word_tops], B))),
                "diversity": diversity([list(vocab[t]) for t in word_tops]),
                "empty_topics": int(k - len(set(labels))),
                "top_words": [list(vocab[t[:TOP_COH]]) for t in word_tops]})
            r = per_group[g]["lda"][-1]
            print(f"    LDA seed {seed}: NPMI {r['npmi']:.4f}, diversity {r['diversity']:.3f}, "
                  f"empty {r['empty_topics']} ({time.time() - t0:.0f}s)", flush=True)

    # Whole-model partitions (both groups) for sizes, the long tail and stability
    rng = np.random.default_rng(NULL_SEED)
    group_col = model["group"].to_numpy()
    draft_partition = model["topic_id"].to_numpy()
    draft_lt = long_tail(draft_partition, group_of, X_sdd, rng, group_col)
    lda_runs = []
    for s_i, seed in enumerate(SEEDS):
        part = np.empty(len(model), dtype=int)
        groups_of = {}
        offset = 0
        for g in sorted(per_group):
            idx = np.flatnonzero(group_col == g)
            labels = per_group[g]["lda"][s_i]["labels"]
            part[idx] = labels + offset
            groups_of.update({int(l) + offset: g for l in set(labels)})
            offset += per_group[g]["k"]
        lt = long_tail(part, groups_of, X_sdd, rng, group_col)
        lda_runs.append({"seed": seed, "partition": part, **lt,
                         "npmi": float(np.average([per_group[g]["lda"][s_i]["npmi"] for g in sorted(per_group)],
                                                  weights=[per_group[g]["k"] for g in sorted(per_group)])),
                         "ari_with_draft": float(adjusted_rand_score(draft_partition, part))})
        print(f"  LDA seed {seed}: {lt['topics']} topics; long tail {lt['by_cut']} ({time.time() - t0:.0f}s)", flush=True)
    ari = [adjusted_rand_score(a["partition"], b["partition"]) for a, b in itertools.combinations(lda_runs, 2)]

    def every_seed(metric: str, g: str) -> str:
        b = per_group[g]["bertopic"][metric]
        l = [r[metric] for r in per_group[g]["lda"]]
        return "BERTopic higher on every seed" if all(b > x for x in l) else \
            "LDA higher on every seed" if all(x > b for x in l) else "mixed across seeds"

    verdicts = {g: {m: every_seed(m, g) for m in ("npmi", "diversity")} for g in per_group}
    result = {"experiment": "E5", "snapshot": ref(), "lda_seeds": SEEDS, "null_seed": NULL_SEED, "draws": DRAWS,
              "vectorizer": {"token_pattern": token_pattern, "stop_words": len(stop_words), "min_df": 2, "ngrams": 1},
              "groups": {g: {**{k: v for k, v in d.items() if k != "lda"},
                             "lda": [{k: v for k, v in r.items() if k != "labels"} for r in d["lda"]]}
                         for g, d in per_group.items()},
              "draft_long_tail": draft_lt,
              "lda_long_tail": [{k: v for k, v in r.items() if k != "partition"} for r in lda_runs],
              "lda_stability_mean_pairwise_ari": round(float(np.mean(ari)), 3),
              "lda_stability_ari_range": [round(float(min(ari)), 3), round(float(max(ari)), 3)],
              "verdicts": verdicts, "seconds": round(time.time() - t0)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e5_lda_baseline.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = ["# E5: LDA baseline against the draft's BERTopic topics (paper snapshot, pre-registered)", "",
             f"Snapshot `{ref()}`; LDA seeds {SEEDS}; vocabulary: the draft's token pattern and stop words, unigrams, "
             f"min_df 2.", "", "## Coherence and diversity (per language group)", "",
             "| Group | Model | NPMI (top 10) | Diversity (top 25) | Empty topics |", "|---|---|---:|---:|---:|"]
    for g, d in per_group.items():
        lines.append(f"| {g} (k={d['k']}, {d['reviews']:,} reviews) | BERTopic (draft) | {d['bertopic']['npmi']:.4f} | "
                     f"{d['bertopic']['diversity']:.3f} | 0 |")
        for r in d["lda"]:
            lines.append(f"| | LDA seed {r['seed']} | {r['npmi']:.4f} | {r['diversity']:.3f} | {r['empty_topics']} |")
        lines.append(f"| | **verdict** | {verdicts[g]['npmi']} | {verdicts[g]['diversity']} | |")
    lines += ["", "## Long tail (both groups together; SDD as E1; size-adjusted as E3)", "",
              "| Partition | Topics | Sizes min / median / max | Cut | Scarce | Long-tail by rule (mean / same group) | "
              "Distinct beyond size (mean / same group) |", "|---|---:|---|---|---:|---|---|"]
    for name, lt in [("BERTopic (draft)", draft_lt)] + [(f"LDA seed {r['seed']}", r) for r in lda_runs]:
        for cut, c in lt["by_cut"].items():
            lines.append(f"| {name} | {lt['topics']} | {lt['size_min']} / {lt['size_median']:.0f} / {lt['size_max']} | {cut} | "
                         f"{c['scarce']} | {c['ctfidf_mean']['long_tail_by_rule']} / {c['ctfidf_mean_same_group']['long_tail_by_rule']} | "
                         f"{c['ctfidf_mean']['distinct_beyond_size']} / {c['ctfidf_mean_same_group']['distinct_beyond_size']} |")
    lines += ["", f"LDA stability: mean pairwise ARI {result['lda_stability_mean_pairwise_ari']} "
              f"(range {result['lda_stability_ari_range'][0]} to {result['lda_stability_ari_range'][1]}); "
              f"ARI with the draft's partition: " + ", ".join(f"{r['ari_with_draft']:.3f}" for r in lda_runs) + "."]
    (OUT / "e5_lda_baseline.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
