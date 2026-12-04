"""Tests for assign_new_topics.py: new reviews join the nearest existing topic.

Runs on a throwaway data folder with a fake encoder (no torch, no download):
each text is embedded as a fixed vector by keyword, so the expected topic is known.

    .venv/bin/python scripts/test_assign_new_topics.py
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

FAILED: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


class FakeEncoder:
    calls = 0
    AXES = {"beach": 0, "hill": 1, "সমুদ্র": 2, "পাহাড়": 3}

    def encode(self, texts, **_):
        FakeEncoder.calls += 1
        out = np.full((len(texts), 4), 0.01)
        for i, t in enumerate(texts):
            for word, axis in self.AXES.items():
                if word in t:
                    out[i, axis] = 1.0
        return out


def write(folder: Path, processed_rows, topic_rows) -> None:
    cols = ["review_id", "review_text_clean", "detected_language"]
    pd.DataFrame(processed_rows, columns=cols).to_csv(folder / "processed_reviews.csv", index=False)
    known = [r for r in processed_rows if r[0] in {t[0] for t in topic_rows}]
    wt = pd.DataFrame(known, columns=cols)
    by_id = {t[0]: t for t in topic_rows}
    wt["topic_id"] = [by_id[i][1] for i in wt["review_id"]]
    wt["topic_name"] = ""
    wt["topic_id_raw"] = wt["topic_id"]
    wt["topic_assignment"] = [by_id[i][2] for i in wt["review_id"]]
    wt["topic_similarity"] = 0.9
    wt.to_csv(folder / "reviews_with_topics.csv", index=False)
    pd.DataFrame({"Topic": [0, 1, 2, 3], "Count": [2, 2, 2, 2], "top_keywords": "",
                  "topic_name": ["0_beach", "1_hill", "2_bn_sea", "3_bn_hill"],
                  "language_group": ["other", "other", "bangla", "bangla"]}).to_csv(folder / "topics_summary.csv", index=False)


def main() -> int:
    print("assign_new_topics")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        os.environ["TOURISTINBD_DATA_DIR"] = tmp
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        mod = importlib.reload(importlib.import_module("assign_new_topics"))
        mod.make_encoder = FakeEncoder

        existing = [("a1", "lovely beach", "en"), ("a2", "beach walk", "en"),
                    ("b1", "green hill", "en"), ("b2", "hill trek", "en"),
                    ("c1", "সমুদ্র সুন্দর", "bn"), ("c2", "সমুদ্র ভালো", "bn"),
                    ("d1", "পাহাড় সুন্দর", "bn"), ("d2", "পাহাড় ভালো", "bn"),
                    ("x1", "beach but moved here", "en")]
        topics = [("a1", 0, "cluster"), ("a2", 0, "cluster"), ("b1", 1, "cluster"), ("b2", 1, "cluster"),
                  ("c1", 2, "cluster"), ("c2", 2, "cluster"), ("d1", 3, "cluster"), ("d2", 3, "cluster"),
                  ("x1", 1, "reassigned")]
        new = [("n1", "a quiet beach day", "en"), ("n2", "পাহাড় দেখতে গেলাম", "bn"),
               ("n3", "beach সমুদ্র", "bn")]
        write(folder, existing + new, topics)
        sys.argv = ["assign_new_topics.py"]
        check("runs cleanly", mod.main() == 0)

        out = pd.read_csv(folder / "reviews_with_topics.csv")
        got = dict(zip(out["review_id"], out["topic_id"]))
        check("every review now has a topic", set(got) == {r[0] for r in existing + new})
        check("an English beach review joins the beach topic", got.get("n1") == 0, str(got.get("n1")))
        check("a Bangla hill review joins the Bangla hill topic", got.get("n2") == 3, str(got.get("n2")))
        check("a Bangla review never joins an English topic", got.get("n3") == 2, str(got.get("n3")))
        check("existing assignments are untouched",
              all(got[i] == t for i, t, _ in topics), "")
        added = out[out["review_id"].isin(["n1", "n2", "n3"])]
        check("new rows are marked incremental", set(added["topic_assignment"]) == {"incremental"})
        check("new rows keep raw topic -1", set(added["topic_id_raw"]) == {-1})
        check("similarity is kept and rounded",
              added["topic_similarity"].between(0, 1).all()
              and all(round(s, 4) == s for s in added["topic_similarity"]))
        check("topic names are filled", added["topic_name"].astype(str).str.len().gt(0).all())
        check("centres are saved", (folder / "topic_centroids.npz").exists())
        with np.load(folder / "topic_centroids.npz") as cached:
            check("centres use only clustered reviews (4 topics)", list(cached["topic_ids"]) == [0, 1, 2, 3])

        FakeEncoder.calls = 0
        check("a second run with nothing new does nothing", mod.main() == 0 and FakeEncoder.calls == 0)

        rows = pd.read_csv(folder / "processed_reviews.csv")
        pd.concat([rows, pd.DataFrame([["n4", "hill again", "en"]], columns=rows.columns)]).to_csv(
            folder / "processed_reviews.csv", index=False)
        FakeEncoder.calls = 0
        mod.main()
        check("later runs reuse the saved centres (one encode call)", FakeEncoder.calls == 1, str(FakeEncoder.calls))
        out = pd.read_csv(folder / "reviews_with_topics.csv")
        check("the later review joins the hill topic",
              int(out.loc[out["review_id"] == "n4", "topic_id"].iat[0]) == 1)

        # A review that leaves the corpus (undone batch, filtered comment) loses its added row.
        rows = pd.read_csv(folder / "processed_reviews.csv")
        rows[~rows["review_id"].isin(["n1", "x1"])].to_csv(folder / "processed_reviews.csv", index=False)
        FakeEncoder.calls = 0
        mod.main()
        out = pd.read_csv(folder / "reviews_with_topics.csv")
        check("an added review that left the corpus is removed", "n1" not in set(out["review_id"]))
        check("Phase 3's own rows stay even if their review left", "x1" in set(out["review_id"]))
        check("removing needs no encoder", FakeEncoder.calls == 0, str(FakeEncoder.calls))

        # Without torch (slim website image, test workflow) the step skips cleanly.
        rows = pd.read_csv(folder / "processed_reviews.csv")
        pd.concat([rows, pd.DataFrame([["n5", "beach once more", "en"]], columns=rows.columns)]).to_csv(
            folder / "processed_reviews.csv", index=False)
        mod.make_encoder = mod._stack_encoder
        real_find = mod.importlib.util.find_spec
        mod.importlib.util.find_spec = lambda name, *a, **k: None if name == "sentence_transformers" else real_find(name, *a, **k)
        try:
            code = mod.main()
        finally:
            mod.importlib.util.find_spec = real_find
        out = pd.read_csv(folder / "reviews_with_topics.csv")
        check("without the encoder installed the step skips without failing",
              code == 0 and "n5" not in set(out["review_id"]))

    print(f"\n{len(FAILED)} check(s) failed: {', '.join(FAILED)}" if FAILED else "\nall checks passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
