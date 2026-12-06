"""Build the blind annotation kits for H1, H2, H3 and H5 (research/PREREGISTRATION.md) from the frozen snapshot.

    python research/annotation/make_kits.py --annotators A1,A2,A3

Use codes, not names: the list of who is A1, A2, ... stays with the maintainer, outside the repository.

Writes, per annotator, research/annotation/kits/<code>/ (kept out of git):
    h1_tiers.csv      the draft's 44 tier places: place and district only
    h2_places.csv     the draft's 34 published places: the name only
    h3_spellings.csv  150-200 pairs of spellings, each with one sentence it was used in
    h5_topics.html    53 topic cards (38 scarce topics, 15 abundant controls): top words and 6 reviews
    h5_topics.csv     the answer sheet for the cards
Every annotator gets the same items in a different order. A kit never contains the system's answer, the draft's
labels, a topic's name or its size. Item ids are assigned in a seeded random order, so they leak nothing either.
The key (which item is which place, topic or system decision) is never written: score_annotations.py rebuilds
it from the snapshot with the same code.
"""

from __future__ import annotations

import argparse
import html
import io
import json
import subprocess
import sys
import tempfile
import shutil
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "research" / "experiments"))
sys.path.insert(0, str(REPO / "research"))
from sdd_definitions import snap  # noqa: E402
from verify_paper_numbers import ref  # noqa: E402

HERE = Path(__file__).resolve().parent
KITS = HERE / "kits"
SEED = 20261206
H5_CONTROLS = 15
H5_REVIEWS = 6
H3_NEAR_MISS, H3_NEAR_MERGE = 45, 25
UTF8_BOM = "utf-8-sig"      # so Excel shows Bangla correctly


def rng_for(*parts: str) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32(":".join(parts).encode("utf-8")) + SEED)


def with_ids(rows: list[dict], prefix: str, width: int) -> list[dict]:
    """Ids in a seeded random order, so an id says nothing about size or position in the source file."""
    order = rng_for("ids", prefix).permutation(len(rows))
    return [{"id": f"{prefix}{k + 1:0{width}d}", **rows[i]} for k, i in enumerate(order)]


# ----------------------------------------------------------------------------- items (with their hidden keys)

def h1_items() -> list[dict]:
    sheet = pd.read_csv(io.BytesIO(snap("data/gold/tier_examples_unaiza.csv")), encoding=UTF8_BOM, dtype=str,
                        keep_default_na=False)
    return with_ids([{"place": r["place"], "district": r["district"], "_draft_person": r["your_tier"]}
                     for _, r in sheet.iterrows()], "P", 2)


def h2_items() -> list[dict]:
    sheet = pd.read_csv(io.BytesIO(snap("data/gold/discovery_check_unaiza.csv")), encoding=UTF8_BOM, dtype=str,
                        keep_default_na=False)
    return with_ids([{"place": r["place"], "_district": r["district"], "_system_tier": r["system_tier"],
                      "_draft_answer": r["your_answer"]} for _, r in sheet.iterrows()], "R", 2)


H3_CODE = r'''
import json, sys
sys.path.insert(0, "scripts")
import pandas as pd
import resolve_entities as R
mentions = pd.read_csv(R.IN_MENTIONS)
corpus = pd.read_csv(R.IN_CORPUS) if R.IN_CORPUS.exists() else None
geography = pd.read_csv(R.IN_GEOGRAPHY) if R.IN_GEOGRAPHY.exists() else None
groups = R.build_surface_groups(mentions, geography, corpus, R.load_equivalents())
clusters, _ = R.resolve(groups, embeddings=None, threshold=R.MERGE_THRESHOLD)
members = [list(m) for m in (clusters.values() if isinstance(clusters, dict) else clusters)]
cluster_of = {s: i for i, m in enumerate(members) for s in m}
surfaces = list(groups)
pairs = []
for i, a in enumerate(surfaces):
    for b in surfaces[i + 1:]:
        A, B = groups[a], groups[b]
        if A["entity_type"] != B["entity_type"]:
            continue
        ta, tb = A.get("target"), B.get("target")
        if ta and tb and ta.lower() != tb.lower():
            continue
        same = cluster_of[a] == cluster_of[b]
        score, _ = R.pair_score(A, B, None)
        if same or score >= 0.55:
            pairs.append([a, b, A["entity_type"], round(float(score), 4), bool(same), cluster_of[a]])
sent = mentions.drop_duplicates("surface").set_index("surface")["sentence"].to_dict()
print(json.dumps({"surfaces": len(groups), "entities": len(members),
                  "multi": sum(len(m) > 1 for m in members), "threshold": R.MERGE_THRESHOLD, "pairs": pairs,
                  "sentence": {s: str(sent.get(s, "") or "") for p in pairs for s in p[:2]}}))
'''


def h3_candidates() -> dict:
    """Every scored spelling pair from the snapshot's own resolver, run in a temporary worktree."""
    tmp = Path(tempfile.mkdtemp(prefix="tbd_h3_"))
    wt = tmp / "wt"
    subprocess.run(["git", "worktree", "add", "--detach", str(wt), ref()], cwd=REPO, check=True, capture_output=True)
    try:
        out = subprocess.run([sys.executable, "-c", H3_CODE], cwd=wt, check=True, capture_output=True, text=True,
                             encoding="utf-8")
        return json.loads(out.stdout.strip().splitlines()[-1])
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO, capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def h3_items(cand: dict | None = None) -> tuple[list[dict], dict]:
    cand = cand or h3_candidates()
    pairs = pd.DataFrame(cand["pairs"], columns=["a", "b", "type", "score", "same", "cluster"])
    rng = rng_for("h3-select")
    # A: every system entity with more than one spelling: its least similar pair (the most doubtful merge)
    a = pairs[pairs["same"]].sort_values(["cluster", "score", "a", "b"]).groupby("cluster").head(1)
    # B: near misses (not merged, score just under the cut-off); C: near merges (merged, just over it)
    t = cand["threshold"]
    b_pool = pairs[~pairs["same"] & pairs["score"].between(t - 0.12, t, inclusive="left")]
    c_pool = pairs[pairs["same"] & pairs["score"].between(t, t + 0.10) & ~pairs.index.isin(a.index)]
    b = b_pool.iloc[np.sort(rng.choice(len(b_pool), size=min(H3_NEAR_MISS, len(b_pool)), replace=False))]
    c = c_pool.iloc[np.sort(rng.choice(len(c_pool), size=min(H3_NEAR_MERGE, len(c_pool)), replace=False))]
    chosen = pd.concat([a.assign(_stratum="A one pair per multi-spelling entity"),
                        b.assign(_stratum="B near miss"), c.assign(_stratum="C near merge")])
    sentence = cand["sentence"]
    rows = []
    for _, r in chosen.iterrows():
        x, y = (r["a"], r["b"]) if rng.random() < 0.5 else (r["b"], r["a"])      # no fixed left/right
        rows.append({"spelling_1": x, "used_in_1": sentence.get(x, "")[:240] or "(from the place list)",
                     "spelling_2": y, "used_in_2": sentence.get(y, "")[:240] or "(from the place list)",
                     "kind": r["type"].lower(), "_system_same": bool(r["same"]), "_score": float(r["score"]),
                     "_stratum": r["_stratum"]})
    meta = {k: cand[k] for k in ("surfaces", "entities", "multi", "threshold")}
    return with_ids(rows, "S", 3), meta


def h5_items() -> list[dict]:
    e1 = json.loads((REPO / "research" / "results" / "e1_sdd_definitions.json").read_text(encoding="utf-8"))
    detail = {r["topic_id"]: r for r in e1["topics_detail"]}
    flags = pd.DataFrame(json.loads(snap("data/long_tail_flags.json")))
    ids = [int(t) for t in flags["topic_id"]]
    share = flags["review_count"].to_numpy() / flags["review_count"].sum()
    scarce = {t for t, s in zip(ids, share) if s < min(0.02, 0.5 / len(ids))}
    abundant = sorted(set(ids) - scarce)
    controls = set(np.array(abundant)[rng_for("h5-controls").choice(len(abundant), size=H5_CONTROLS, replace=False)])
    rwt = pd.read_csv(io.BytesIO(snap("data/reviews_with_topics.csv")),
                      usecols=["review_id", "topic_id", "topic_assignment", "review_text_clean"],
                      dtype={"review_text_clean": str}, keep_default_na=False)
    model = rwt[rwt["topic_assignment"].isin(["cluster", "reassigned"])].copy()
    model["topic_id"] = model["topic_id"].astype(int)
    # Top words: c-TF-IDF with the draft's own vectorizer settings (as in E5), unigrams, for readability
    sys.path.insert(0, str(REPO / "research" / "experiments"))
    from lda_baseline import draft_vocabulary
    token_pattern, stop_words = draft_vocabulary()
    vec = CountVectorizer(token_pattern=token_pattern, stop_words=stop_words, lowercase=True, min_df=2)
    X = vec.fit_transform(model["review_text_clean"]).tocsr()
    vocab = np.array(vec.get_feature_names_out())
    labels = model["topic_id"].to_numpy()
    counts = sparse.vstack([sparse.csr_matrix(X[labels == t].sum(axis=0)) for t in ids]).toarray().astype(float)
    tf = counts / np.maximum(counts.sum(axis=1, keepdims=True), 1)
    w = tf * np.log(1 + counts.sum() / counts.shape[0] / np.maximum(counts.sum(axis=0), 1))
    rows = []
    for k, t in enumerate(ids):
        if t not in scarce and t not in controls:
            continue
        pool = model[(model["topic_id"] == t) & (model["topic_assignment"] == "cluster")]
        pool = pool if len(pool) >= H5_REVIEWS else model[model["topic_id"] == t]
        pick = rng_for("h5-reviews", str(t)).choice(len(pool), size=min(H5_REVIEWS, len(pool)), replace=False)
        reviews = [str(x)[:400] + ("…" if len(str(x)) > 400 else "") for x in pool["review_text_clean"].iloc[np.sort(pick)]]
        rows.append({"top_words": ", ".join(vocab[np.argsort(-w[k])[:10]]), "reviews": reviews,
                     "_topic_id": t, "_scarce": t in scarce, "_sdd_paper": detail[t]["sdd_paper"],
                     "_sdd_ctfidf_mean": detail[t]["sdd_ctfidf_mean"],
                     "_sdd_ctfidf_mean_same_group": detail[t]["sdd_ctfidf_mean_same_group"]})
    return with_ids(rows, "T", 2)


# ----------------------------------------------------------------------------- kits

def public(rows: list[dict]) -> list[dict]:
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]


def shuffled(rows: list[dict], task: str, code: str) -> list[dict]:
    return [rows[i] for i in rng_for(task, code).permutation(len(rows))]


def write_csv(path: Path, rows: list[dict], answer_cols: list[str]) -> None:
    pd.DataFrame([{**r, **{c: "" for c in answer_cols}} for r in rows]).to_csv(path, index=False, encoding=UTF8_BOM)


def write_h5_html(path: Path, cards: list[dict], code: str) -> None:
    parts = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>H5 topic cards ({html.escape(code)})</title>",
             "<style>body{font:15px/1.5 system-ui,sans-serif;max-width:860px;margin:2em auto;padding:0 1em}"
             ".card{border:1px solid #bbb;border-radius:8px;padding:1em 1.2em;margin:1.2em 0}"
             ".id{font-weight:700;font-size:1.1em}.words{background:#f3f3f3;padding:.4em .6em;border-radius:4px}"
             "li{margin:.35em 0}</style></head><body>",
             f"<h1>H5: what is each group of reviews about? (annotator {html.escape(code)})</h1>",
             "<p>Each card is a group of reviews that a computer put together. For each card, write your answer in "
             "<code>h5_topics.csv</code> next to its id. The answers are explained in the guidelines. Do not use AI tools.</p>"]
    for c in cards:
        parts.append(f"<div class='card'><div class='id'>{html.escape(c['id'])}</div>"
                     f"<p class='words'><b>Most typical words:</b> {html.escape(c['top_words'])}</p><ol>"
                     + "".join(f"<li>{html.escape(r)}</li>" for r in c["reviews"]) + "</ol></div>")
    parts.append("</body></html>")
    path.write_text("".join(parts), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--annotators", required=True, help="comma-separated codes, e.g. A1,A2,A3 (not names)")
    args = parser.parse_args()
    codes = [c.strip() for c in args.annotators.split(",") if c.strip()]
    if any(not c.replace("-", "").isalnum() for c in codes):
        raise SystemExit("use short codes such as A1, A2 (letters, digits and '-')")
    print("Building items from the snapshot (H3 reruns the draft's resolver, about a minute)...", flush=True)
    h1, h2, h5 = h1_items(), h2_items(), h5_items()
    h3, meta = h3_items()
    print(f"  H1 {len(h1)} places, H2 {len(h2)} places, H3 {len(h3)} pairs ({meta}), H5 {len(h5)} cards", flush=True)
    for code in codes:
        out = KITS / code
        out.mkdir(parents=True, exist_ok=True)
        write_csv(out / "h1_tiers.csv", shuffled(public(h1), "h1", code), ["tier", "sure", "note"])
        write_csv(out / "h2_places.csv", shuffled(public(h2), "h2", code), ["real", "district", "note"])
        write_csv(out / "h3_spellings.csv", shuffled(public(h3), "h3", code), ["same_place", "note"])
        cards = shuffled(public(h5), "h5", code)
        write_h5_html(out / "h5_topics.html", cards, code)
        write_csv(out / "h5_topics.csv", [{"id": c["id"]} for c in cards], ["answer", "place_if_single", "note"])
        shutil.copy(HERE / "GUIDELINES.md", out / "GUIDELINES.md")
        print(f"  kit for {code}: {out}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
