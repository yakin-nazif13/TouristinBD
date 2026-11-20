"""
Find foods that reviewers really mention, so they can be added to the reviewed list.

The food list (`data/food_activity_lexicon.csv`) is what turns review text into
"local speciality here" answers. Every spelling in it must be seen in real
review text and checked by a person before it is accepted, because a word can
mean something else ("crab" is mostly the red crabs on the beach, "পান" mostly
means "drink").

This script does the finding, not the deciding. It counts each candidate
spelling with the same whole-word matcher the extractor uses, and writes
`data/food_candidates_review.csv` with the review count, the districts it is
mentioned in and three real sentences. A person then copies the good ones into
the lexicon with decision `accept` (or `reject` and a reason).

Candidates come from `CANDIDATES` below: Bangladeshi foods and drinks, each with
English, Banglish and Bangla spellings. Add a line there to look for a new food.

    .venv/bin/python scripts/mine_food_candidates.py
    .venv/bin/python scripts/mine_food_candidates.py --min-reviews 2
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gem_schema import has_bengali, term_pattern  # noqa: E402
from language_id import normalize_bangla  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
DB = DATA_DIR / "touristinbd.db"
LEXICON = DATA_DIR / "food_activity_lexicon.csv"
OUT = DATA_DIR / "food_candidates_review.csv"

# concept -> spellings. English, Banglish and Bangla. Nothing here is trusted
# until it has been counted in real reviews and read in context.
CANDIDATES: dict[str, list[str]] = {
    "Kacchi biryani": ["kacchi", "kachchi", "কাচ্চি"],
    "Tehari": ["tehari", "তেহারি"],
    "Bakarkhani": ["bakarkhani", "bakorkhani", "বাকরখানি"],
    "Haleem": ["haleem", "halim", "হালিম"],
    "Borhani": ["borhani", "বোরহানি"],
    "Morog polao": ["morog polao", "মোরগ পোলাও"],
    "Beef kala bhuna": ["kala bhuna", "kalabhuna", "কালা ভুনা"],
    "Mezban beef": ["mezban", "মেজবান"],
    "Akhni": ["akhni", "আখনি"],
    "Shatkora beef": ["shatkora", "satkora", "সাতকরা"],
    "Chui jhal": ["chui jhal", "chuijhal", "চুই ঝাল", "চুইঝাল"],
    "Mishti (sweets)": ["mishti", "misti", "মিষ্টি"],
    "Roshogolla": ["roshogolla", "rasgulla", "rosogolla", "রসগোল্লা"],
    "Chomchom": ["chomchom", "cham cham", "চমচম"],
    "Monda (Muktagacha)": ["monda", "মন্ডা", "মণ্ডা"],
    "Balish mishti": ["balish mishti", "বালিশ মিষ্টি"],
    "Shondesh": ["shondesh", "sandesh", "সন্দেশ"],
    "Kalojam": ["kalojam", "কালোজাম"],
    "Jilapi": ["jilapi", "jalebi", "জিলাপি"],
    "Khirsa": ["khirsa", "ক্ষীরসা"],
    "Malai (dudh malai)": ["malai", "মালাই"],
    "Lassi": ["lassi", "লাচ্ছি", "লাস্সি"],
    "Faluda": ["faluda", "ফালুদা"],
    "Chitoi pitha": ["chitoi", "চিতই"],
    "Bhapa pitha": ["bhapa pitha", "ভাপা"],
    "Khejur gur (date molasses)": ["khejur gur", "খেজুর গুড়", "খেজুরের গুড়"],
    "Litchi": ["litchi", "lichu", "lychee", "লিচু"],
    "Coconut water": ["coconut water"],
    "Watermelon": ["watermelon", "তরমুজ"],
    "Hill banana": ["bangla kola", "পাহাড়ি কলা"],
    "Pahari chicken": ["pahari murgi", "hill chicken", "পাহাড়ি মুরগি"],
    "Bamboo shoot": ["bamboo shoot", "বাঁশ কোড়ল", "বাশ কোড়ল"],
    "Bamboo rice": ["bamboo rice", "বাঁশের ভাত"],
    "Tribal food": ["tribal food", "indigenous food", "আদিবাসী খাবার", "পাহাড়ি খাবার"],
    "Chingri (prawn)": ["chingri", "prawn", "চিংড়ি"],
    "Koral fish": ["koral", "কোরাল"],
    "Crab (kakra) curry": ["crab curry", "kakra", "কাঁকড়া ভুনা"],
    "Oyster": ["oyster", "ঝিনুক"],
    "Squid": ["squid", "calamari", "স্কুইড"],
    "Sea fish fry": ["fish fry", "মাছ ভাজা"],
    "Chotpoti and fuchka stalls": ["fuchka stall"],
    "Velpuri": ["velpuri", "ভেলপুরি"],
    "Chanachur": ["chanachur", "চানাচুর"],
    "Peanuts (badam)": ["peanut", "badam", "বাদাম"],
    "Ice cream": ["ice cream", "আইসক্রিম"],
    "Milk tea (dudh cha)": ["milk tea", "dudh cha", "দুধ চা"],
    "Lemon tea": ["lemon tea", "লেবু চা"],
    "Masala tea": ["masala tea", "masala cha", "মালাই চা", "মসলা চা"],
    "Paratha": ["paratha", "porota", "পরোটা"],
    "Luchi": ["luchi", "লুচি"],
    "Beef": ["beef", "গরুর মাংস"],
    "Mutton": ["mutton", "খাসির মাংস"],
    "Rice and fish (bhaat maach)": ["ভাত মাছ", "rice and fish"],
    "Dal": ["dal", "ডাল"],
    "Puri": ["puri", "পুরি"],
    "Singara": ["singara", "সিঙ্গারা"],
    "Samosa": ["samosa", "samucha", "সমুচা"],
    "Pizza and fast food": ["pizza", "burger", "fast food"],
    "Grilled chicken": ["grilled chicken", "grill"],
    "Sea food restaurant": ["seafood restaurant"],
    "Tal (palm) fruit": ["তালের", "palm fruit"],
    "Amra": ["amra", "আমড়া"],
    "Boroi (jujube)": ["boroi", "বরই"],
    "Jamrul": ["jamrul", "জামরুল"],
    "Kathal (jackfruit) chips": ["jackfruit chips"],
    "Honey (modhu)": ["modhu"],
    "Ghee": ["ghee", "ঘি"],
    "Doi (Bogura)": ["bogurar doi", "বগুড়ার দই"],
    "Rosh malai (Cumilla)": ["কুমিল্লার রসমালাই"],
    "Natore kachagolla": ["নাটোরের কাঁচাগোল্লা"],
    "Porabari chomchom": ["porabari", "পোড়াবাড়ি"],
}


def load_reviews() -> pd.DataFrame:
    with sqlite3.connect(DB) as conn:
        return pd.read_sql_query(
            "SELECT r.review_id, COALESCE(r.review_text_original, r.review_text_clean) AS text, "
            "p.place_name, p.district FROM reviews r JOIN places p ON p.place_id = r.place_id", conn)


def mine(reviews: pd.DataFrame, existing: set[str], min_reviews: int) -> pd.DataFrame:
    texts = reviews["text"].fillna("").astype(str)
    normalised = texts.map(normalize_bangla)
    rows = []
    for concept, spellings in CANDIDATES.items():
        for spelling in spellings:
            if spelling.lower() in existing or normalize_bangla(spelling) in existing:
                continue
            pattern = term_pattern(spelling)
            haystack = normalised if has_bengali(spelling) else texts
            hits = haystack.map(lambda t: bool(pattern.search(t)))
            n = int(hits.sum())
            if n < min_reviews:
                continue
            found = reviews[hits.values]
            examples = []
            for text in normalised[hits.values].head(3) if has_bengali(spelling) else texts[hits.values].head(3):
                m = pattern.search(text)
                start = max(0, m.start() - 70)
                examples.append(text[start:m.end() + 70].replace("\n", " ").strip())
            districts = found["district"].value_counts()
            rows.append({
                "concept": concept, "entity_type": "FOOD", "surface": spelling,
                "n_reviews": n, "top_district": districts.index[0] if len(districts) else "",
                "top_district_share": round(districts.iloc[0] / n, 2) if len(districts) else 0,
                "districts": len(districts),
                "example_1": examples[0] if examples else "",
                "example_2": examples[1] if len(examples) > 1 else "",
                "example_3": examples[2] if len(examples) > 2 else "",
                "decision": "", "reason": "",
            })
    return pd.DataFrame(rows).sort_values(["concept", "n_reviews"], ascending=[True, False])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--min-reviews", type=int, default=2)
    args = parser.parse_args()
    lexicon = pd.read_csv(LEXICON)
    existing = {str(s).lower() for s in lexicon["surface"]} | {normalize_bangla(str(s)) for s in lexicon["surface"]}
    out = mine(load_reviews(), existing, args.min_reviews)
    out.to_csv(OUT, index=False, encoding="utf-8")
    print(f"{len(out)} candidate spelling(s) seen in at least {args.min_reviews} reviews -> {OUT.name}")
    print("Read each row's examples, then copy accepted rows into food_activity_lexicon.csv.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
