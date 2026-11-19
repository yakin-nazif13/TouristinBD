"""Open-set discovery: place names on no list, found by their shape.

What has to hold:

  1. The shapes are found in both scripts, with offsets that index the review
     as written (including a letter typed in its decomposed form), and ordinary
     words in front of a place word are not names.
  2. The gates do their job: 2+ independent reviews, most from one district.
  3. "Already known" is never claimed across districts on a lossy key, and a
     district or upazila is labelled as an area, not a discovery.
  4. A person's decision is kept, and only `accept` reaches the extractor.

Run:
    .venv/bin/python scripts/test_open_set.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import pandas as pd  # noqa: E402

import discover_unlisted_places as du  # noqa: E402
import extract_mentions as em  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        PASSED.append(label)
        print(f"  PASS  {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))


def surfaces(found) -> list[str]:
    return [s for _, _, s, _ in found]


def test_shapes() -> None:
    print("Shapes")
    text = "কুয়াকাটা থেকে গঙ্গামতির চর আর চর বিজয়ে গেলাম, পরে গুলিয়াখালীতে। নৌকা ঘাট থেকে দুপুরে ফিরলাম।"
    found = du.bangla_candidates(text)
    got = surfaces(found)
    check("'X চর' is found", "গঙ্গামতির চর" in got, str(got))
    check("'চর X' is found, without its case ending", "চর বিজয়" in got, str(got))
    check("a -খালী compound is found, without its case ending", "গুলিয়াখালী" in got, str(got))
    check("'নৌকা ঘাট' (boat ghat) is not a name", not any("নৌকা" in s for s in got), str(got))
    check("দুপুর (noon) is not a place", not any("দুপুর" in s for s in got), str(got))
    check("every offset indexes the review as written",
          all(text[a:b] == s for a, b, s, _ in found))
    decomposed = "আমরা রোয়াংছড়িতে ছিলাম"  # য + nukta, typed as two code points
    found = du.bangla_candidates(decomposed)
    check("a decomposed letter does not shift the offsets",
          bool(found) and all(decomposed[a:b] == s for a, b, s, _ in found), str(found))
    check("and the case ending is still cut", any(s.endswith("ছড়ি") for s in surfaces(found)), str(surfaces(found)))

    latin = "We took a boat to Baluar Char, then Char Osman, and Bijoypur. The ghat and the Fish bazar were busy."
    got = surfaces(du.latin_candidates(latin))
    check("Latin 'X Char' is found", "Baluar Char" in got, str(got))
    check("Latin 'Char X' is found", "Char Osman" in got, str(got))
    check("a Latin -pur compound is found", "Bijoypur" in got, str(got))
    check("'The ghat' and 'Fish bazar' are not names", not any(s.lower().startswith(("the ", "fish")) for s in got), str(got))
    check("one place in two scripts shares a key",
          du.surface_key("গঙ্গামতির চর") == du.surface_key("Gangamatir char")
          or du.surface_key("গঙ্গামতি চর") == du.surface_key("Gangamati char"))


def corpus(rows: list[tuple[str, str, str]]) -> pd.DataFrame:
    return pd.DataFrame([{"review_id": f"r{i}", "place_name": place, "review_text_original": text,
                          "review_text_clean": text} for i, (place, text, _) in enumerate(rows)])


def test_gates() -> None:
    print("\nGates")
    rows = [("Kuakata", "We walked to Baluar Char at dawn.", "Patuakhali"),
            ("Kuakata", "Baluar Char was empty.", "Patuakhali"),
            ("Kuakata", "Sunset at Lonely Char once.", "Patuakhali"),
            ("Kuakata", "Rampur is my home.", "Patuakhali"),
            ("Sajek", "Rampur again.", "Rangamati"),
            ("Jaflong", "Rampur, of course.", "Sylhet")]
    district_of = {"Kuakata": "Patuakhali", "Sajek": "Rangamati", "Jaflong": "Sylhet"}
    found = du.discover(corpus(rows), district_of, du.Known())
    names = set(found["candidate"]) if not found.empty else set()
    check("2+ reviews from one district passes", "Baluar Char" in names, str(names))
    check("a single review does not", "Lonely Char" not in names, str(names))
    check("a name spread evenly over districts does not", "Rampur" not in names, str(names))
    row = found[found["candidate"] == "Baluar Char"].iloc[0]
    check("its district and share are recorded", row["top_district"] == "Patuakhali" and row["district_share"] == 1.0)
    check("an unknown name is 'new'", row["status"] == "new")


def test_known() -> None:
    print("\nAlready known")
    known = du.Known()
    known.add("ছৈলার চর", "ছৈলার চর (Jhalokati)", "official list", "Jhalokati")
    known.add("Tajhat Palace", "Tajhat Palace", "reviewed place", "Rangpur")
    known.add("Lalakhal", "Lalakhal", "extracted entity E1")
    key = du.surface_key("ছিলো চর")
    check("a lossy key does not claim a place in another district",
          known.get(key, ["ছিলো চর"], district="Noakhali") == (None, None))
    check("a name is known by its first word, in the same district",
          known.get(du.surface_key("Tajhat"), ["Tajhat"], district="Rangpur")[0] == "Tajhat Palace")
    check("but not in another district",
          known.get(du.surface_key("Tajhat"), ["Tajhat"], district="Dhaka") == (None, None))
    check("spacing does not hide a known name",
          known.get(du.surface_key("Lala Khal"), ["Lala Khal"], district="Sylhet")[0] == "Lalakhal")
    real = pd.read_csv(REPO_ROOT / "data" / "unlisted_place_candidates.csv")
    areas = real[real["status"].str.contains("administrative area", na=False)]
    check("districts are labelled as areas, not discoveries",
          {"Dinajpur", "Narayanganj"} <= set(areas["candidate"]), str(sorted(areas["candidate"])[:6]))
    check("nothing known needs a decision", (real.loc[real["status"] != "new", "decision"] != "pending").all())


def test_decisions() -> None:
    print("\nDecisions")
    saved = du.OUT_CSV
    with tempfile.TemporaryDirectory() as tmp:
        du.OUT_CSV = Path(tmp) / "c.csv"
        first = pd.DataFrame([{"candidate": "Baluar Char", "phonetic_key": "bllr cr", "status": "new", "n_reviews": 3},
                              {"candidate": "Lonely Char", "phonetic_key": "lnl cr", "status": "new", "n_reviews": 2}])
        merged = du.merge_decisions(first)
        check("new candidates arrive pending", set(merged["decision"]) == {"pending"})
        merged.loc[merged["candidate"] == "Baluar Char", ["decision", "reason"]] = ["accept", "a real char"]
        merged.to_csv(du.OUT_CSV, index=False)
        again = du.merge_decisions(first)
        row = again[again["candidate"] == "Baluar Char"].iloc[0]
        check("an accept is kept with its reason on re-run", row["decision"] == "accept" and row["reason"] == "a real char")

        em_saved = em.IN_DISCOVERED
        em.IN_DISCOVERED = du.OUT_CSV
        try:
            frame = again.assign(spellings=["Baluar Char | Balur char | বালুয়ার চর", "Lonely Char"])
            frame.to_csv(du.OUT_CSV, index=False)
            latin, bangla = em.load_discovered()
            check("only accepted candidates reach the extractor", "Lonely Char" not in latin, str(latin))
            check("every accepted spelling is used", {"Baluar Char", "Balur char"} <= set(latin), str(latin))
            check("Bangla spellings stand for the candidate's name", bangla.get("বালুয়ার চর") == "Baluar Char", str(bangla))
            found = em.extract_gazetteer("We reached Balur char by boat.", "Kuakata", latin, bangla, [])
            check("the extractor then finds it, grounded", [c["surface"] for c in found] == ["Balur char"], str(found))
        finally:
            em.IN_DISCOVERED = em_saved
    du.OUT_CSV = saved


def main() -> None:
    print("Open-set discovery tests\n")
    test_shapes()
    test_gates()
    test_known()
    test_decisions()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for f in FAILED:
            print(f"  - {f}")
        sys.exit(1)
    print("All open-set discovery tests passed.")


if __name__ == "__main__":
    main()
