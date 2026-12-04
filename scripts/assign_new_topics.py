"""Give newly added reviews a topic without re-finding the topics.

Re-running BERTopic (Phase 3) re-draws every topic, so the AI-written topic names
and the preference mapping would have to be redone too (paid, and slow). A
review added between full refreshes, e.g. an approved visitor review, would
otherwise have no topic at all: it counts as an outlier on the overview but
matches no topic, and it takes no part in recommendations.

This step does what Phase 3 already does for its own outliers
(`reassign_outliers`): each new review joins the topic whose centre it is
closest to, by cosine similarity, using the same encoder (multilingual-e5 with
its "passage: " prefix) and the same language split (Bangla reviews only join
Bangla topics). A topic's centre is the mean embedding of the reviews BERTopic
actually clustered into it, not the ones moved there afterwards.

Nothing Phase 3 assigned is changed; a row this step added is removed again if
its review leaves the corpus (an undone batch, a filtered comment). New rows are marked
topic_assignment = "incremental" with their similarity, so they can be told
apart from Phase 3's own assignments and filtered by confidence. Topic keywords
and names are untouched; the next full refresh (refresh_topics) re-draws
everything and replaces these rows.

The centres are saved in data/topic_centroids.npz together with a fingerprint
of the assignments they came from. They are recomputed only when that
fingerprint changes (after a full refresh), which embeds the clustered reviews
once (several minutes on a CPU). Adding a handful of reviews afterwards takes
seconds.

    .venv/bin/python scripts/assign_new_topics.py            # assign any new reviews
    .venv/bin/python scripts/assign_new_topics.py --dry-run  # say what would happen
"""

from __future__ import annotations

import argparse
import importlib.util
import hashlib
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
PROCESSED = DATA_DIR / "processed_reviews.csv"
WITH_TOPICS = DATA_DIR / "reviews_with_topics.csv"
TOPICS = DATA_DIR / "topics_summary.csv"
CENTROIDS = DATA_DIR / "topic_centroids.npz"
BANGLA_LABELS = ("bn", "bn-en-mixed")  # same as run_phase3_huggingface_bertopic.py


def group_of(languages: pd.Series) -> np.ndarray:
    return np.where(languages.isin(BANGLA_LABELS), "bangla", "other")


def fingerprint(with_topics: pd.DataFrame) -> str:
    members = with_topics.loc[with_topics["topic_assignment"].eq("cluster"), ["review_id", "topic_id"]]
    members = members.astype(str).sort_values(["review_id"])
    blob = "\n".join(members["review_id"] + "," + members["topic_id"]).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def unit(x: np.ndarray) -> np.ndarray:
    return x / np.clip(np.linalg.norm(x, axis=1, keepdims=True), 1e-12, None)


def load_or_build_centroids(with_topics: pd.DataFrame, encoder_factory) -> tuple[np.ndarray, np.ndarray]:
    """(topic ids, unit centroid matrix), from the cache when it matches the current assignments."""
    fp = fingerprint(with_topics)
    if CENTROIDS.exists():
        with np.load(CENTROIDS, allow_pickle=False) as cached:  # closed after reading, so it can be rewritten on Windows
            if str(cached["fingerprint"]) == fp:
                return cached["topic_ids"], cached["centroids"]
        print("Topic assignments changed since the centres were saved; recomputing them.")
    members = with_topics[with_topics["topic_assignment"].eq("cluster") & (with_topics["topic_id"] >= 0)]
    texts = members["review_text_clean"].fillna("").astype(str).str.strip().tolist()
    print(f"Embedding the {len(texts)} clustered reviews once to find each topic's centre...")
    vectors = unit(np.asarray(encoder_factory().encode(texts, batch_size=64, show_progress_bar=False)))
    topic_ids = np.array(sorted(members["topic_id"].astype(int).unique()))
    labels = members["topic_id"].astype(int).to_numpy()
    centroids = unit(np.vstack([vectors[labels == t].mean(axis=0) for t in topic_ids]))
    np.savez(CENTROIDS, topic_ids=topic_ids, centroids=centroids.astype(np.float32), fingerprint=np.array(fp))
    print(f"Saved {len(topic_ids)} topic centres to {CENTROIDS.name}")
    return topic_ids, centroids


def _stack_encoder():
    """The Phase 3 encoder; torch is only imported when there is work to do."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import topic_embedding
    return topic_embedding.load_cluster_encoder()


make_encoder = _stack_encoder  # tests replace this with a fake


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if not WITH_TOPICS.exists() or not TOPICS.exists():
        print("No topic model output yet (reviews_with_topics.csv / topics_summary.csv); run Phase 3 first.")
        return 0
    processed = pd.read_csv(PROCESSED, low_memory=False)
    with_topics = pd.read_csv(WITH_TOPICS, low_memory=False)
    # A review this step added can later leave the corpus (a batch undone in the admin
    # panel, a comment the YouTube filter now drops). Its row goes too. Phase 3's own
    # rows are left alone: they define the topics and are replaced by the next refresh.
    gone = with_topics["topic_assignment"].eq("incremental") & ~with_topics["review_id"].astype(str).isin(
        set(processed["review_id"].astype(str)))
    if gone.any():
        print(f"{int(gone.sum())} review(s) given a topic earlier are no longer in the corpus; removing them.")
        if not args.dry_run:
            with_topics = with_topics[~gone].reset_index(drop=True)
            with_topics.to_csv(WITH_TOPICS, index=False)
    new = processed[~processed["review_id"].astype(str).isin(set(with_topics["review_id"].astype(str)))].copy()
    if new.empty:
        print("Every review already has a topic; nothing to do.")
        return 0
    print(f"{len(new)} review(s) have no topic yet.")
    if args.dry_run:
        return 0
    if make_encoder is _stack_encoder and importlib.util.find_spec("sentence_transformers") is None:
        # The slim website image and the test workflow have no torch. Skipping is safe: the
        # reviews load with no topic and the next pipeline run (which has torch) assigns them.
        print("Skipped: the topic encoder (sentence-transformers) is not installed here. "
              "These reviews get a topic at the next pipeline run.")
        return 0

    topics = pd.read_csv(TOPICS)
    group_by_topic = dict(zip(topics["Topic"].astype(int), topics.get("language_group", pd.Series("other", index=topics.index))))
    name_by_topic = dict(zip(topics["Topic"].astype(int), topics["topic_name"]))

    loaded = []

    def encoder():
        if not loaded:
            loaded.append(make_encoder())
        return loaded[0]

    topic_ids, centroids = load_or_build_centroids(with_topics, encoder)
    texts = new["review_text_clean"].fillna("").astype(str).str.strip().tolist()
    vectors = unit(np.asarray(encoder().encode(texts, show_progress_bar=False)))
    scores = vectors @ centroids.T

    groups = group_of(new["detected_language"] if "detected_language" in new else pd.Series("", index=new.index))
    allowed = np.array([[group_by_topic.get(int(t), "other") == g for t in topic_ids] for g in groups])
    # A group with no topics of its own (e.g. too few Bangla reviews at the last refresh) may use any topic.
    allowed[~allowed.any(axis=1)] = True
    scores = np.where(allowed, scores, -np.inf)
    best = scores.argmax(axis=1)

    new["topic_id"] = topic_ids[best]
    new["topic_name"] = [name_by_topic.get(int(t), "") for t in new["topic_id"]]
    new["topic_id_raw"] = -1
    new["topic_assignment"] = "incremental"
    new["topic_similarity"] = np.round(scores[np.arange(len(new)), best].astype(float), 4)
    for col in with_topics.columns:
        if col not in new.columns:
            new[col] = pd.NA
    out = pd.concat([with_topics, new[with_topics.columns]], ignore_index=True)
    out.to_csv(WITH_TOPICS, index=False)
    for _, r in new.iterrows():
        print(f"  {r['review_id']}: topic {r['topic_id']} ({r['topic_name']}), similarity {r['topic_similarity']}")
    print(f"Added {len(new)} review(s) to {WITH_TOPICS.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
