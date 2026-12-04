"""Tests for youtube_relevance.py and its use in Phase 2.

Real comments from the first YouTube batch (2026-12-03), one per rule, plus the
traps the word lists must not fall into. No network, no model.

    .venv/bin/python scripts/test_youtube_relevance.py
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import youtube_relevance as yr  # noqa: E402

FAILED: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


CASES = [
    # (comment, place names, expected label, what it checks)
    ("অনেক সুন্দর চিনামাটির পাহাড়।গতকাল গিয়েছি।", [], "about_place", "a Bangla visit is kept"),
    ("koy din age gesilam. 😅 bandor dowrani dise", [], "about_place", "a Banglish visit is kept"),
    ("I've went there 2 years ago.. Such a beautiful place to explore", [], "about_place", "an English visit is kept"),
    ("Mashallah khub sundor poribesh,,dekhte o onk sundor", [], "about_place", "a Banglish description is kept"),
    ("এখন ২০২৩সালে,৫০টাকা, টিকেট আজকে ১৩, ফেব্রুয়ারি গিয়েছিলাম", [], "about_place", "a ticket price is kept"),
    ("আগে টিকিটের মূল্য ছিল ৩০ টাকা, এখন ২০০ টাকা দিতে হবে", [], "about_place", "a stated fare with a number is kept"),
    ("Amader Gazipurer gorbo vawal Jatiyo uddan..khubi sundor", [], "about_place", "a judged place word is kept"),
    ("আমি এই হাতিরঝিলে ই থাকি,, সত্যিই অনেক সুন্দর", ["হাতিরঝিল"], "about_place",
     "the place's own name with a judgement is kept"),
    ("সত্যি খুবই চমৎকার জায়গাটা। আর আপনাকে অনেক ধন্যবাদ এরকম সুন্দর ভিডিও উপহার দেওয়ার জন্য।", [],
     "about_place", "describing the place wins over thanking for the video"),
    ("আপনি কবে গিয়েছিলেন? আর এখন পানি কেমন আছে নদীতে?", [], "question",
     "'did you go?' is a question, not a visit"),
    ("বাইক নিয়ে যাওয়া যাবে? বাইক রাখার জায়গা আছে?", [], "question", "a logistics question is dropped"),
    ("Online e e-ticket ki kintei hobe ? naki ticket purchase kora jabe", [], "question", "a Banglish question"),
    ("৫০০ টাকার ভিতর যে কোনো ৫ টা রাইট নাকী নিদিষ্ট আছে", [], "question",
     "a question with no question mark ('নাকি') is not a price fact"),
    ("মাশাআল্লাহ অসাধারণ লাগলো ভিডিও টি ❤❤❤❤", [], "about_video", "praise for the video is dropped"),
    ("সুন্দর ভিডিও ভাই ❤ আমার বাসার পাশেই আহসান মঞ্জিল", ["আহসান মঞ্জিল"], "about_video",
     "'nice video' next to the place's name is still about the video"),
    ("ভিডিও দেখে খুব ভালো লাগলো নতুন বন্ধ হয়ে গেলাম ভাইয়া পাশে আছি", [], "about_video",
     "'হয়ে গেলাম' (became) is not a visit, and 'ভালো' under a video praises the video"),
    ("Video ta sundor hoise but voice ta aktu clear nh", [], "about_video",
     "a Banglish remark on the video's sound is dropped"),
    ("shafin bro❤ video kon apps die koro and edit koro kon apps bolba plz", [], "question",
     "a question to the vlogger is dropped"),
    ("কষ্টের মাঝে যখন আপনি ধৈর্য ধরে আল্লাহর উপর ভরসা করবেন, তখনই তিনি আপনাকে সঠিক পথ দেখাবেন।", [],
     "off_topic", "a saying with nothing about the place is dropped"),
    ("2:23 এইটা গৌরিপুর আমার বাড়ি এই খানেই। ভালোবাসা নিয়েন", [], "off_topic",
     "'ভালোবাসা' (love) does not count as 'ভালো' (good)"),
]


def main() -> int:
    print("youtube_relevance — one label per comment")
    for text, names, expected, what in CASES:
        label, reason = yr.classify(text, names)
        check(what, label == expected, f"got {label} ({reason}) for {text[:50]!r}")
    check("every label is one of the four", all(yr.classify(t, n)[0] in yr.LABELS for t, n, _, _ in CASES))
    check("an empty comment is off topic", yr.classify("", [])[0] == "off_topic")
    check("the same comment always gets the same label",
          len({yr.classify(CASES[0][0], [])} | {yr.classify(CASES[0][0], [])}) == 1)

    print("\nPhase 2 drops YouTube comments that are not about the place")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        pd.DataFrame({"place_id": ["p1", "p2"], "canonical_name": ["Foy's Lake", "Tara Masjid (Star Mosque)"],
                      "list_name": ["Foy's Lake", "Tara Masjid (Star Mosque)"],
                      "aliases": ["Foys Lake", ""], "other_place_ids": ["", ""],
                      "lat": [22.37, 23.72], "lng": [91.79, 90.40]}).to_csv(folder / "place_names.csv", index=False)
        pd.DataFrame({"bangla": ["ফয়েজ লেক"], "place": ["Foy's Lake"], "decision": ["accept"]}).to_csv(
            folder / "place_names_bn.csv", index=False)
        names = yr.place_spellings(folder)
        check("place names include the aliases and the reviewed Bangla name",
              {"Foy's Lake", "Foys Lake", "ফয়েজ লেক"} <= set(names["Foy's Lake"]), str(names))
        check("a bracketed name gives both parts",
              {"Tara Masjid", "Star Mosque"} <= set(names["Tara Masjid (Star Mosque)"]), str(names))

        os.environ["TOURISTINBD_DATA_DIR"] = tmp
        phase2 = importlib.reload(importlib.import_module("run_phase2_preprocessing"))
        raw = pd.DataFrame({
            "review_id": ["g1", "y1", "y2", "y3"],
            "place_name": ["Foy's Lake"] * 4,
            "review_text": ["A lovely lake with boats and a clean path.",
                            "ফয়েজ লেক অনেক সুন্দর, গত মাসে গিয়েছিলাম",
                            "ভাই ক্যামেরা কোনটা ব্যবহার করেন? জানাবেন প্লিজ",
                            "Nice video bro, keep it up"],
            "source": ["google_maps", "youtube", "youtube", "youtube"],
        })
        out, stats = phase2.preprocess(raw, [])
        check("comments about the place stay, the others go",
              list(out["review_id"]) == ["g1", "y1"], str(list(out["review_id"])))
        check("other sources are never filtered", "g1" in set(out["review_id"]))
        decisions = stats.get("_youtube_decisions")
        check("every YouTube comment has a recorded decision",
              decisions is not None and list(decisions["review_id"]) == ["y1", "y2", "y3"])
        check("the report counts what was dropped", stats.get("dropped_youtube_not_about_place") == 2, str(stats))
        (folder / "gold").mkdir()
        pd.DataFrame({"review_id": ["y3"]}).to_csv(folder / "gold" / "gold_pool.csv", index=False)
        kept_gold, gold_stats = phase2.preprocess(raw, [])
        check("a gold-set comment is never dropped, even when it is off topic",
              "y3" in set(kept_gold["review_id"]) and "y2" not in set(kept_gold["review_id"]),
              str(list(kept_gold["review_id"])))
        check("the decision says why it was kept",
              gold_stats["_youtube_decisions"].set_index("review_id").at["y3", "reason"].endswith("in the gold set"))
        (folder / "gold" / "gold_pool.csv").unlink()
        no_youtube, plain = phase2.preprocess(raw[raw["source"] != "youtube"], [])
        check("a corpus with no YouTube rows has no YouTube fields (old corpora reproduce)",
              "youtube_labels" not in plain and "dropped_youtube_not_about_place" not in plain)

    print(f"\n{len(FAILED)} check(s) failed: {', '.join(FAILED)}" if FAILED else "\nall checks passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
