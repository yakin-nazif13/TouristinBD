"""Experiment E9 (pre-registered; details fixed in the plan's change log before it was written): the topic cap.

The draft's code caps the topics at 40 (non-Bangla) and 20 (Bangla), which the draft does not state. Here
BERTopic is refitted with the draft's own code and settings on the snapshot's 14,841 topic-model reviews, with
the cap changed: non-Bangla c and Bangla c/2 for c = 20, 40, 60 and none (no reduction), UMAP seeds 42, 43 and
44. For every run: topics, outlier share, adjusted Rand index (ARI) against the draft's partition and between
seeds, long-tail counts under the c-TF-IDF SDDs (E1) and the review-centroid SDDs, the E3 size-adjusted count,
and (exploratory, not pre-registered) E8's single-place count.

The corrected size test repeats the draft's four sample sizes, its stratified sampling and its preference
mapping (MiniLM against the fixed taxonomy, no LLM), with Track A's configuration (two language groups, caps
40 and 20), for the same three seeds.

Needs torch and BERTopic, so it runs on GitHub Actions (.github/workflows/research-e9.yml):

    python research/experiments/topic_cap.py embed --out e9_embeddings.npy
    python research/experiments/topic_cap.py cap --cap 40 --embeddings e9_embeddings.npy   (--cap 0: none)
    python research/experiments/topic_cap.py size --embeddings e9_embeddings.npy
    python research/experiments/topic_cap.py summarise
Parts go to research/results/e9_parts/; `summarise` writes research/results/e9_topic_cap.json and .md.
`--fake` replaces BERTopic by a perturbed copy of the draft's partition, to test the plumbing without torch.
"""

from __future__ import annotations

import __future__
import argparse
import ast
import importlib
import io
import itertools
import json
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics import adjusted_rand_score
from sklearn.metrics.pairwise import cosine_similarity

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "research" / "experiments"))
sys.path.insert(0, str(REPO / "research"))
from sdd_definitions import SDD_THRESHOLD, TOKENS, snap  # noqa: E402
from sdd_size_null import CTFIDF, sdd_from  # noqa: E402
from verify_paper_numbers import ref  # noqa: E402

OUT = REPO / "research" / "results"
PARTS = OUT / "e9_parts"
SUMMARY = OUT                      # a --fake run writes both to a temporary folder instead
SEEDS = [42, 43, 44]
CAPS = [20, 40, 60, 0]            # 0 = no reduction; the Bangla group gets half
NULL_SEED = 20261206
DRAWS = 200
SNAPSHOT_SCRIPTS = ["topic_embedding.py", "corpus_scaling.py", "run_phase3_huggingface_bertopic.py",
                    "run_phase6_sensitivity_analysis.py"]
VERSIONED = ["bertopic", "umap-learn", "hdbscan", "sentence-transformers", "torch", "scikit-learn", "numpy",
             "scipy", "pandas"]


# ----------------------------------------------------------------------------- the draft's code and data

def draft_module(name: str):
    """Import one of the snapshot's scripts (not the working tree's)."""
    folder = Path(tempfile.gettempdir()) / f"tbd_e9_snapshot_{ref()}"
    folder.mkdir(exist_ok=True)
    for script in SNAPSHOT_SCRIPTS:
        target = folder / script
        if not target.exists():
            target.write_bytes(snap(f"scripts/{script}"))
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
    return importlib.import_module(name)


def draft_functions(script: str, names: list[str], env: dict) -> dict:
    """Selected top-level functions and constants of a snapshot script, without running its imports (which
    would load BERTopic and torch). Annotations are not evaluated, as in the original file."""
    tree = ast.parse(snap(f"scripts/{script}").decode("utf-8"))
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in names) or
            (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
    found = {n.name if isinstance(n, ast.FunctionDef) else n.targets[0].id for n in keep}
    if found != set(names):
        raise SystemExit(f"{script} in the snapshot lacks {set(names) - found}")
    ns = dict(env)
    code = compile(ast.Module(body=keep, type_ignores=[]), f"<snapshot {script}>", "exec",
                   flags=__future__.annotations.compiler_flag, dont_inherit=True)
    exec(code, ns)
    return ns


def reassign_outliers(emb: np.ndarray, raw: np.ndarray):
    return draft_functions("run_phase3_huggingface_bertopic.py", ["reassign_outliers"], {"np": np})["reassign_outliers"](emb, raw)


def phase6() -> dict:
    return draft_functions("run_phase6_sensitivity_analysis.py",
                           ["stratified_sample", "stable_offset", "jaccard", "map_topics_to_preferences",
                            "SAMPLE_FRACTIONS", "STABILITY_DELTA", "EMBEDDING_MODEL_NAME", "TAU_SIM"],
                           {"np": np, "pd": pd, "zlib": zlib, "cosine_similarity": cosine_similarity})


def load_reviews() -> pd.DataFrame:
    rwt = pd.read_csv(io.BytesIO(snap("data/reviews_with_topics.csv")),
                      usecols=["review_id", "source", "place_name", "detected_language", "topic_id",
                               "topic_assignment", "review_text_clean"],
                      dtype={"review_text_clean": str, "detected_language": str, "place_name": str},
                      keep_default_na=False)
    model = rwt[rwt["topic_assignment"].isin(["cluster", "reassigned"])].copy().reset_index(drop=True)
    model["topic_id"] = model["topic_id"].astype(int)
    topics = pd.read_csv(io.BytesIO(snap("data/topics_summary.csv")))
    group_of = {int(t): g for t, g in zip(topics["Topic"], topics["language_group"])}
    model["draft_group"] = model["topic_id"].map(group_of)
    model["group"] = np.where(model["detected_language"].isin(["bn", "bn-en-mixed"]), "bangla", "other")
    agree = float((model["group"] == model["draft_group"]).mean())
    if agree < 1.0:
        raise SystemExit(f"the language split does not reproduce the draft's groups ({agree:.4f})")
    return model


def versions() -> dict:
    from importlib.metadata import PackageNotFoundError, version
    out = {}
    for pkg in VERSIONED:
        try:
            out[pkg] = version(pkg)
        except PackageNotFoundError:
            out[pkg] = None
    out["python"] = sys.version.split()[0]
    return out


# ----------------------------------------------------------------------------- fitting

def fit_group(texts: list[str], emb: np.ndarray, cap: int | None, seed: int, fake: bool,
              fake_labels: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, list[dict]]:
    """One language group, exactly as the draft's run_phase3 script: returns (raw topics with -1 outliers,
    final topics after the draft's outlier reassignment, topic rows for the preference mapping)."""
    if fake:
        rng = np.random.default_rng(seed)
        raw = fake_labels.copy()
        raw[rng.random(len(raw)) < 0.3] = -1
        rows = [{"topic_id": int(t), "topic_name": f"{t}_fake", "top_keywords": "fake", "review_count": int((raw == t).sum())}
                for t in sorted(set(raw) - {-1})]
    else:
        from bertopic import BERTopic
        from umap import UMAP
        te = draft_module("topic_embedding")
        scaling = draft_module("corpus_scaling")
        model = BERTopic(
            embedding_model=None,
            umap_model=UMAP(n_neighbors=15, n_components=5, min_dist=0.0, metric="cosine", random_state=seed),
            min_topic_size=scaling.choose_min_topic_size(len(texts)),
            nr_topics=cap,
            vectorizer_model=CountVectorizer(ngram_range=(1, 2), stop_words=te.STOP_WORDS, token_pattern=te.TOKEN_PATTERN),
            top_n_words=10,
            verbose=False,
        )
        model.fit_transform(texts, emb)
        raw = model.get_document_info(docs=texts)["Topic"].to_numpy()
        rows = []
        for _, r in model.get_topic_info().iterrows():
            tid = int(r["Topic"])
            if tid == -1:
                continue
            words = model.get_topic(tid) or []
            kw = ", ".join(w for w, _ in words[:10]) if words and isinstance(words[0], tuple) else ""
            rows.append({"topic_id": tid, "topic_name": str(r["Name"]), "top_keywords": kw, "review_count": int(r["Count"])})
    final, _, _ = reassign_outliers(emb, raw)
    return np.asarray(raw), np.asarray(final), rows


def fit_all(model: pd.DataFrame, emb: np.ndarray, caps: dict, seed: int, fake: bool) -> dict:
    texts = [str(t or "").strip() for t in model["review_text_clean"]]
    raw_all = np.full(len(model), -1)
    final_all = np.full(len(model), -1)
    rows_all, group_of, outliers, offset = [], {}, {}, 0
    for g in ("other", "bangla"):
        idx = np.flatnonzero(model["group"].to_numpy() == g)
        raw, final, rows = fit_group([texts[i] for i in idx], emb[idx], caps[g], seed, fake,
                                     model["topic_id"].to_numpy()[idx] if fake else None)
        ids = sorted(set(final) - {-1})
        remap = {t: offset + k for k, t in enumerate(ids)}
        final_all[idx] = [remap.get(int(t), -1) for t in final]
        raw_all[idx] = [remap.get(int(t), -1) if t != -1 else -1 for t in raw]
        group_of.update({v: g for v in remap.values()})
        outliers[g] = float((raw == -1).mean())
        rows_all += [{**r, "group": g} for r in rows]
        offset += len(ids)
    return {"final": final_all, "raw": raw_all, "group_of": group_of, "outlier_share": outliers, "rows": rows_all}


# ----------------------------------------------------------------------------- measures

def long_tail(partition: np.ndarray, group_of: dict, X: sparse.csr_matrix, emb_unit: np.ndarray, places: np.ndarray,
              group_col: np.ndarray, rng: np.random.Generator) -> dict:
    ids = sorted(set(partition))
    sizes = np.array([(partition == t).sum() for t in ids])
    share = sizes / sizes.sum()
    members = [np.flatnonzero(partition == t) for t in ids]
    groups = np.array([group_of[t] for t in ids])
    ct = CTFIDF(X, members)
    sims = [ct.sims(i) for i in range(len(ids))]
    cent = np.vstack([emb_unit[m].mean(axis=0) for m in members])
    cent /= np.maximum(np.linalg.norm(cent, axis=1, keepdims=True), 1e-12)
    csim = cent @ cent.T
    cuts = {"paper min(2%, 0.5/|T|)": min(0.02, 0.5 / len(ids)), "Zhang et al. 2%": 0.02}
    ct_masks = {"ctfidf_mean": lambda i: None, "ctfidf_mean_same_group": lambda i: groups == groups[i]}
    sdd = {name: np.array([sdd_from(sims[i], i, m(i)) for i in range(len(ids))]) for name, m in ct_masks.items()}
    sdd["centroid_mean"] = np.array([float(np.mean(1 - np.delete(csim[i], i))) for i in range(len(ids))])
    pool = {g: np.flatnonzero(group_col == g) for g in set(groups)}
    beyond = {name: {} for name in ct_masks}
    for i in np.flatnonzero(share < max(cuts.values())):
        draws = [ct.sims(i, sparse.csr_matrix(X[rng.choice(pool[groups[i]], size=sizes[i], replace=False)].sum(axis=0)))
                 for _ in range(DRAWS)]
        for name, m in ct_masks.items():
            beyond[name][i] = bool(sdd[name][i] > np.percentile([sdd_from(s, i, m(i)) for s in draws], 95))
    top1 = np.array([pd.Series(places[m]).value_counts(normalize=True).iloc[0] for m in members])
    out = {"topics": len(ids), "size_min": int(sizes.min()), "size_median": float(np.median(sizes)),
           "size_max": int(sizes.max()), "by_cut": {}}
    for cut_name, cut in cuts.items():
        scarce = share < cut
        abundant = ~scarce
        ab = np.flatnonzero(abundant)
        cmax = np.array([1 - max(csim[i, j] for j in ab if j != i) if any(j != i for j in ab) else 1.0
                         for i in range(len(ids))])
        counts = {name: int((scarce & (v > SDD_THRESHOLD)).sum()) for name, v in {**sdd, "centroid_max_to_abundant": cmax}.items()}
        out["by_cut"][cut_name] = {
            "scarce": int(scarce.sum()), "long_tail_by_rule": counts,
            "distinct_beyond_size": {name: int(sum(beyond[name].get(i, False) for i in np.flatnonzero(scarce))) for name in ct_masks},
            "single_place_scarce_exploratory": int((scarce & (top1 >= 0.5)).sum()),
        }
    return out


def run_cap(args) -> None:
    model = load_reviews()
    emb = np.load(args.embeddings)
    if emb.shape[0] != len(model):
        raise SystemExit(f"{emb.shape[0]} embeddings for {len(model)} reviews")
    caps = {"other": args.cap or None, "bangla": (args.cap // 2) or None}
    X = CountVectorizer(token_pattern=TOKENS, lowercase=True, min_df=1).fit_transform(model["review_text_clean"]).tocsr()
    unit = emb / np.maximum(np.linalg.norm(emb, axis=1, keepdims=True), 1e-12)
    draft = model["topic_id"].to_numpy()
    rng = np.random.default_rng(NULL_SEED)
    runs, partitions = [], []
    for seed in SEEDS:
        t0 = time.time()
        fit = fit_all(model, emb, caps, seed, args.fake)
        lt = long_tail(fit["final"], fit["group_of"], X, unit, model["place_name"].to_numpy(), model["group"].to_numpy(), rng)
        partitions.append(fit["final"])
        runs.append({"seed": seed, "topics_by_group": {g: sum(1 for v in fit["group_of"].values() if v == g) for g in ("other", "bangla")},
                     "outlier_share": fit["outlier_share"], "ari_with_draft": round(float(adjusted_rand_score(draft, fit["final"])), 4),
                     **lt, "seconds": round(time.time() - t0)})
        print(f"  cap {caps}: seed {seed}: {runs[-1]['topics_by_group']} topics, ARI with draft {runs[-1]['ari_with_draft']}, "
              f"{runs[-1]['seconds']}s", flush=True)
    between = [adjusted_rand_score(a, b) for a, b in itertools.combinations(partitions, 2)]
    part = {"part": f"cap{args.cap}", "caps": {g: (c or "none") for g, c in caps.items()}, "fake": args.fake,
            "versions": versions(), "runs": runs, "ari_between_seeds": [round(float(x), 4) for x in between]}
    PARTS.mkdir(parents=True, exist_ok=True)
    (PARTS / f"cap{args.cap}.json").write_text(json.dumps(part, indent=1) + "\n", encoding="utf-8")


def run_size(args) -> None:
    """The draft's size test (its sizes, stratified sampling and MiniLM preference mapping), with Track A's
    configuration (two language groups, caps 40 and 20)."""
    p6 = phase6()
    model = load_reviews()
    emb = np.load(args.embeddings)
    prefs = pd.read_csv(io.BytesIO(snap("data/preference_classification.csv")))
    pref_ids = prefs["preference_id"].astype(str).tolist()
    pref_texts = [f"{r.category} > {r.subcategory} > {r.preference}. {r.description}" for r in prefs.itertuples(index=False)]
    if args.fake:
        mapper = None
    else:
        from sentence_transformers import SentenceTransformer
        mapper = SentenceTransformer(p6["EMBEDDING_MODEL_NAME"], device="cpu")
    sizes = sorted({min(len(model), max(50, int(round(len(model) * f)))) for f in p6["SAMPLE_FRACTIONS"]})
    out = {"part": "size", "fake": args.fake, "versions": versions(), "sizes": sizes, "caps": {"other": 40, "bangla": 20},
           "stable_at_jaccard": 1 - p6["STABILITY_DELTA"], "seeds": {}}
    for seed in SEEDS:
        prev, rows = None, []
        for size in sizes:
            sample = p6["stratified_sample"](model.assign(_row=np.arange(len(model))), size, seed=seed + size)
            sub = model.iloc[sample["_row"].to_numpy()].reset_index(drop=True)
            fit = fit_all(sub, emb[sample["_row"].to_numpy()], {"other": 40, "bangla": 20}, seed, args.fake)
            topics = pd.DataFrame(fit["rows"])
            topics["topic_text"] = [f"{r.topic_name}. Keywords: {r.top_keywords}. Reviews: {r.review_count}"
                                    for r in topics.itertuples(index=False)]
            if mapper is None:
                mapped = {pref_ids[hash(t) % len(pref_ids)] for t in topics["topic_text"]}
            else:
                topics = topics.reset_index(drop=True)
                m = p6["map_topics_to_preferences"](topics, pref_texts, pref_ids, prefs, mapper)
                mapped = set(m["preference_id"].astype(str))
            j = 1.0 if prev is None else round(p6["jaccard"](prev, mapped), 4)
            rows.append({"size": size, "topics_by_group": {g: int((topics["group"] == g).sum()) for g in ("other", "bangla")},
                         "preferences_covered": len(mapped), "jaccard_vs_previous": j, "mapped": sorted(mapped)})
            prev = mapped
            print(f"  size test seed {seed}, n={size}: {rows[-1]['topics_by_group']} topics, "
                  f"{len(mapped)} preferences, Jaccard {j}", flush=True)
        stable = next((r["size"] for r in rows[1:] if r["jaccard_vs_previous"] >= 1 - p6["STABILITY_DELTA"]), None)
        out["seeds"][str(seed)] = {"rows": rows, "stable_from": stable}
    PARTS.mkdir(parents=True, exist_ok=True)
    (PARTS / "size.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")


def run_embed(args) -> None:
    model = load_reviews()
    texts = [str(t or "").strip() for t in model["review_text_clean"]]
    if args.fake:
        rng = np.random.default_rng(0)
        emb = rng.normal(size=(len(texts), 16)).astype(np.float32)
    else:
        te = draft_module("topic_embedding")
        emb = np.asarray(te.load_cluster_encoder().encode(texts, show_progress_bar=False))
    np.save(args.out, emb)
    print(f"  {emb.shape} embeddings written to {args.out}", flush=True)


# ----------------------------------------------------------------------------- summary

def summarise(args) -> None:
    parts = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(PARTS.glob("*.json"))}
    missing = [f"cap{c}" for c in CAPS if f"cap{c}" not in parts] + ([] if "size" in parts else ["size"])
    fake = any(p.get("fake") for p in parts.values())
    result = {"experiment": "E9", "snapshot": ref(), "seeds": SEEDS, "null_seed": NULL_SEED, "draws": DRAWS,
              "fake_run": fake, "missing_parts": missing, "parts": parts}
    (SUMMARY / "e9_topic_cap.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    lines = ["# E9: the topic cap and the corrected size test (paper snapshot, pre-registered)", ""]
    if fake:
        lines += ["**FAKE RUN (plumbing test, BERTopic replaced): these numbers mean nothing.**", ""]
    if missing:
        lines += [f"Missing parts: {', '.join(missing)}.", ""]
    any_part = next(iter(parts.values()), {})
    lines += [f"Snapshot `{ref()}`; UMAP seeds {SEEDS}; libraries: {any_part.get('versions')}.", "",
              "## Caps (non-Bangla / Bangla)", "",
              "| Caps | Seed | Topics (non-Bangla + Bangla) | Outlier share (non-Bangla / Bangla) | ARI with the draft | Cut | Scarce | "
              "Long-tail by rule: c-TF-IDF mean / same group / centroid mean / centroid max-to-abundant | Distinct beyond size (c-TF-IDF mean / same group) | Single-place scarce (exploratory) |",
              "|---|---:|---|---|---:|---|---:|---|---|---:|"]
    for c in CAPS:
        p = parts.get(f"cap{c}")
        if not p:
            continue
        caps = f"{p['caps']['other']} / {p['caps']['bangla']}"
        for r in p["runs"]:
            for cut, v in r["by_cut"].items():
                lt, db = v["long_tail_by_rule"], v["distinct_beyond_size"]
                lines.append(f"| {caps} | {r['seed']} | {r['topics_by_group']['other']} + {r['topics_by_group']['bangla']} | "
                             f"{r['outlier_share']['other']:.2f} / {r['outlier_share']['bangla']:.2f} | {r['ari_with_draft']:.3f} | {cut} | "
                             f"{v['scarce']} | {lt['ctfidf_mean']} / {lt['ctfidf_mean_same_group']} / {lt['centroid_mean']} / "
                             f"{lt['centroid_max_to_abundant']} | {db['ctfidf_mean']} / {db['ctfidf_mean_same_group']} | "
                             f"{v['single_place_scarce_exploratory']} |")
        lines.append(f"| {caps} | between seeds | ARI {', '.join(f'{x:.3f}' for x in p['ari_between_seeds'])} | | | | | | | |")
    s = parts.get("size")
    if s:
        lines += ["", "## Corrected size test (Track A's configuration: two groups, caps 40 / 20)", "",
                  f"Stable when the Jaccard similarity of linked preferences between consecutive sizes reaches {s['stable_at_jaccard']}.", "",
                  "| Seed | " + " | ".join(f"n = {n:,}" for n in s["sizes"]) + " | Stable from |",
                  "|---|" + "---|" * len(s["sizes"]) + "---|"]
        for seed, v in s["seeds"].items():
            cells = [f"{r['topics_by_group']['other']}+{r['topics_by_group']['bangla']} topics, {r['preferences_covered']} prefs, J {r['jaccard_vs_previous']}"
                     for r in v["rows"]]
            lines.append(f"| {seed} | " + " | ".join(cells) + f" | {v['stable_from'] or 'never'} |")
    (SUMMARY / "e9_topic_cap.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("embed")
    e.add_argument("--out", required=True)
    c = sub.add_parser("cap")
    c.add_argument("--cap", type=int, required=True, help="non-Bangla cap; the Bangla group gets half; 0 = no reduction")
    c.add_argument("--embeddings", required=True)
    s = sub.add_parser("size")
    s.add_argument("--embeddings", required=True)
    m = sub.add_parser("summarise")
    for p in (e, c, s, m):
        p.add_argument("--fake", action="store_true", help="replace BERTopic and the encoders (plumbing test only); "
                       "writes to a temporary folder, never to research/results")
    args = parser.parse_args()
    if args.fake:
        global PARTS, SUMMARY, DRAWS
        PARTS = SUMMARY = Path(tempfile.gettempdir()) / "tbd_e9_fake"
        DRAWS = 20
    {"embed": run_embed, "cap": run_cap, "size": run_size, "summarise": summarise}[args.cmd](args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
