"""Experiment E8 (pre-registered in research/PREREGISTRATION.md): are the small topics single places?

Every review in the topic model was collected for one place (`place_name`). If a small topic is mostly the
reviews of one place, it is not a niche *interest* shared across places: it is that place's own vocabulary.
That matters for the draft's framing, which moves from topic-level long-tail detection (Track A) to
place-level discovery (Track B).

For each of the draft's 58 topics: the share of its reviews from its most frequent place (top-1 share), the
number of places, and the normalised entropy of its place distribution.

  H8   scarce topics have a higher top-1 share than abundant ones: one-sided Mann-Whitney U, rank-biserial
       effect size, medians; alpha 0.05.
  single-place: top-1 share >= 0.5; counted among scarce and abundant topics with Wilson intervals.
  size-matched null: 200 random samples of n_t reviews from the topic model's reviews of the topic's language
       group; "place-bound" = single-place AND top-1 share above the null's 95th percentile.
  sensitivity: (a) Google Maps reviews only; (b) only reviews the clustering put in a topic (no reassigned
       outliers). Scarce or abundant is always the draft's own classification of the topic.

Decision rule (fixed beforehand): if H8 holds and more than half of the scarce topics are place-bound, the small
topics are described as mostly place-bound; otherwise that framing is dropped.

Reads only the frozen snapshot. Seed 20261206.

    python research/experiments/place_concentration.py
Writes research/results/e8_place_concentration.json and .md.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "research" / "experiments"))
sys.path.insert(0, str(REPO / "research"))
from sdd_definitions import snap  # noqa: E402
from verify_paper_numbers import ref, wilson  # noqa: E402

OUT = REPO / "research" / "results"
SEED = 20261206
DRAWS = 200
SINGLE = 0.5
ALPHA = 0.05


def top1_share(codes: np.ndarray) -> float:
    return float(np.bincount(codes).max() / len(codes))


def describe(places: pd.Series) -> dict:
    counts = places.value_counts()
    p = (counts / counts.sum()).to_numpy()
    k = len(counts)
    entropy = float(-(p * np.log(p)).sum())
    return {"reviews": int(counts.sum()), "places": k, "top_place": str(counts.index[0]),
            "top1_share": round(float(p[0]), 4), "entropy_norm": round(entropy / np.log(k), 4) if k > 1 else 0.0}


def h8(scarce: np.ndarray, abundant: np.ndarray) -> dict:
    res = mannwhitneyu(scarce, abundant, alternative="greater")
    n1, n2 = len(scarce), len(abundant)
    return {"U": float(res.statistic), "p_one_sided": float(res.pvalue), "holds": bool(res.pvalue < ALPHA),
            "rank_biserial": round(2 * float(res.statistic) / (n1 * n2) - 1, 3),
            "median_top1_scarce": round(float(np.median(scarce)), 3),
            "median_top1_abundant": round(float(np.median(abundant)), 3), "n_scarce": n1, "n_abundant": n2}


def share_ci(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)   # clamped: floating-point error can put a bound a hair outside [0, 1]
    return {"count": k, "of": n, "share": round(k / n, 3) if n else None,
            "wilson_95": [round(max(0.0, lo), 3), round(min(1.0, hi), 3)]}


def analyse(reviews: pd.DataFrame, ids: list[int], scarce: np.ndarray, group: dict, rng: np.random.Generator) -> dict:
    codes = pd.Series(pd.factorize(reviews["place_name"])[0], index=reviews.index)
    pool = {g: codes[reviews["group"] == g].to_numpy() for g in set(group.values())}
    rows = []
    for i, t in enumerate(ids):
        sel = reviews["topic_id"] == t
        if not sel.any():   # possible in a sensitivity subset: the topic is then left out of that run
            continue
        row = {"topic_id": t, "scarce": bool(scarce[i]), "group": group[t], **describe(reviews.loc[sel, "place_name"])}
        n = row["reviews"]
        null = np.array([top1_share(rng.choice(pool[group[t]], size=n, replace=False)) for _ in range(DRAWS)])
        row["null_top1_mean"] = round(float(null.mean()), 4)
        row["null_top1_p95"] = round(float(np.percentile(null, 95)), 4)
        row["single_place"] = row["top1_share"] >= SINGLE
        row["place_bound"] = bool(row["single_place"] and row["top1_share"] > row["null_top1_p95"])
        rows.append(row)
    s = [r for r in rows if r["scarce"]]
    a = [r for r in rows if not r["scarce"]]
    return {
        "reviews": int(len(reviews)),
        "topics_left_out_as_empty": [t for t in ids if t not in {r["topic_id"] for r in rows}],
        "h8": h8(np.array([r["top1_share"] for r in s]), np.array([r["top1_share"] for r in a])),
        "single_place_scarce": share_ci(sum(r["single_place"] for r in s), len(s)),
        "single_place_abundant": share_ci(sum(r["single_place"] for r in a), len(a)),
        "place_bound_scarce": share_ci(sum(r["place_bound"] for r in s), len(s)),
        "place_bound_abundant": share_ci(sum(r["place_bound"] for r in a), len(a)),
        "above_null_p95_scarce": sum(r["top1_share"] > r["null_top1_p95"] for r in s),
        "median_entropy_scarce": round(float(np.median([r["entropy_norm"] for r in s])), 3),
        "median_entropy_abundant": round(float(np.median([r["entropy_norm"] for r in a])), 3),
        "topics": rows,
    }


def main() -> int:
    rng = np.random.default_rng(SEED)
    flags = pd.DataFrame(json.loads(snap("data/long_tail_flags.json")))
    topics = pd.read_csv(io.BytesIO(snap("data/topics_summary.csv")))
    group = {int(t): g for t, g in zip(topics["Topic"], topics["language_group"])}
    rwt = pd.read_csv(io.BytesIO(snap("data/reviews_with_topics.csv")),
                      usecols=["review_id", "source", "place_name", "topic_id", "topic_assignment"],
                      dtype={"place_name": str, "source": str}, keep_default_na=False)
    model = rwt[rwt["topic_assignment"].isin(["cluster", "reassigned"])].copy()
    model["topic_id"] = model["topic_id"].astype(int)
    model["group"] = model["topic_id"].map(group)

    ids = [int(t) for t in flags["topic_id"]]
    share = flags["review_count"].to_numpy() / flags["review_count"].sum()
    cuts = {"paper min(2%, 0.5/|T|)": min(0.02, 0.5 / len(ids)), "Zhang et al. 2%": 0.02}
    variants = {"all topic-model reviews": model,
                "(a) Google Maps only": model[model["source"] == "google_maps"],
                "(b) clustered only (no reassigned outliers)": model[model["topic_assignment"] == "cluster"]}

    result = {"experiment": "E8", "snapshot": ref(), "seed": SEED, "draws": DRAWS, "single_place_at": SINGLE,
              "alpha": ALPHA, "topics": len(ids), "places": int(model["place_name"].nunique()),
              "sources_in_topic_model": model["source"].value_counts().to_dict(), "runs": []}
    for cut_name, cut in cuts.items():
        scarce = share < cut
        for v_name, reviews in variants.items():
            out = analyse(reviews, ids, scarce, group, rng)
            result["runs"].append({"scarcity_cut": cut_name, "primary": cut_name.startswith("paper") and v_name.startswith("all"),
                                   "variant": v_name, **out})
            h = out["h8"]
            print(f"  {cut_name} | {v_name}: H8 p={h['p_one_sided']:.4g} r={h['rank_biserial']} "
                  f"(median top-1 {h['median_top1_scarce']} vs {h['median_top1_abundant']}); single-place scarce "
                  f"{out['single_place_scarce']['count']}/{out['single_place_scarce']['of']}, place-bound scarce "
                  f"{out['place_bound_scarce']['count']}/{out['place_bound_scarce']['of']}", flush=True)
    primary = next(r for r in result["runs"] if r["primary"])
    framing = primary["h8"]["holds"] and primary["place_bound_scarce"]["count"] > primary["place_bound_scarce"]["of"] / 2
    result["decision"] = {"h8_holds": primary["h8"]["holds"],
                          "place_bound_scarce": primary["place_bound_scarce"]["count"],
                          "scarce": primary["place_bound_scarce"]["of"],
                          "describe_small_topics_as_mostly_place_bound": bool(framing)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e8_place_concentration.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = ["# E8: are the small topics single places? (paper snapshot, pre-registered)", "",
             f"Snapshot `{ref()}`; {len(ids)} topics; {result['places']} places; topic-model sources: "
             f"{result['sources_in_topic_model']}; {DRAWS} null samples per topic; seed {SEED}.", "",
             "| Scarcity cut | Reviews | H8 one-sided p | Rank-biserial | Median top-1 share, scarce vs abundant | "
             "Single-place scarce | Single-place abundant | Place-bound scarce (beyond size) | Place-bound abundant |",
             "|---|---|---:|---:|---|---|---|---|---|"]
    for r in result["runs"]:
        h = r["h8"]
        f = lambda c: f"{c['count']}/{c['of']} ({c['wilson_95'][0]:.2f}–{c['wilson_95'][1]:.2f})"
        lines.append(f"| {r['scarcity_cut']}{' **(primary)**' if r['primary'] else ''} | {r['variant']} | "
                     f"{h['p_one_sided']:.4g} | {h['rank_biserial']} | {h['median_top1_scarce']} vs {h['median_top1_abundant']} | "
                     f"{f(r['single_place_scarce'])} | {f(r['single_place_abundant'])} | {f(r['place_bound_scarce'])} | "
                     f"{f(r['place_bound_abundant'])} |")
    d = result["decision"]
    lines += ["", f"**Decision (primary analysis):** H8 {'holds' if d['h8_holds'] else 'does not hold'}; "
              f"{d['place_bound_scarce']} of {d['scarce']} scarce topics are place-bound beyond their size. "
              + ("The small topics are described as mostly place-bound."
                 if d["describe_small_topics_as_mostly_place_bound"] else
                 "The place-bound framing is not supported and is dropped; the counts are reported as they are."),
              "", "## Per topic (primary analysis)", "",
              "| Topic | Scarce | Group | Reviews | Places | Top place | Top-1 share | Null p95 | Entropy (norm.) | Place-bound |",
              "|---:|---|---|---:|---:|---|---:|---:|---:|---|"]
    labels = dict(zip(flags["topic_id"].astype(int), flags["interpreted_label"]))
    for r in sorted(primary["topics"], key=lambda r: r["reviews"]):
        lines.append(f"| {labels[r['topic_id']]} | {'yes' if r['scarce'] else 'no'} | {r['group']} | {r['reviews']} | "
                     f"{r['places']} | {r['top_place']} | {r['top1_share']:.2f} | {r['null_top1_p95']:.2f} | "
                     f"{r['entropy_norm']:.2f} | {'yes' if r['place_bound'] else 'no'} |")
    (OUT / "e8_place_concentration.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:14]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
