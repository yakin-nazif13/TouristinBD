"""Open-set discovery: place names on no list, found by how Bangla names places.

Master plan section 4.3. The gazetteer extractor only finds names already on a
list, which is the opposite of what a gem engine is for. Bangla toponyms are
built from a small set of place words, so names nobody has listed can still be
recognised by their shape:

    two words   "X ঘাট", "X বাজার", "X টিলা", "চর X"  /  "X ghat", "Char X"
    one word    a name ending in a place-name element: গুলিয়াখালী (-খালী),
                লাউয়াছড়া (-ছড়া), বিছনাকান্দি (-কান্দি), Bijoypur (-pur)

A shape alone over-generates: দুপুর ("noon") ends in -পুর and "fish ghat" is
a ghat. Three filters, fixed in advance:

  * a stoplist of ordinary words that sit in front of place words
    ("নৌকা ঘাট", "the bazar", "local hat");
  * the evidence gate the gem score uses: MIN_INDEPENDENT_MENTIONS reviews;
  * concentration: at least MIN_DISTRICT_SHARE of its reviews come from one
    district. A real place is talked about near itself; "দুপুর" is not.

Candidates in both scripts are grouped by the phonetic key, so "গঙ্গামতির চর"
and "Gangamatir char" are one row. Each is marked with what we already know
it as: an extracted entity, a reviewed place, a district's official list, or
nothing (`new`, the interesting ones).

Output: data/unlisted_place_candidates.csv, one row per candidate, with
`decision` = pending | accept | reject and a `reason`. Re-running keeps every
decision. Only `accept` rows are used, by extract_mentions.py, which then
treats them as known names; nothing here reaches the register unreviewed.

Run (after reconcile_official_list.py, before extract_mentions.py):
    python scripts/discover_unlisted_places.py
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_mentions import text_for  # noqa: E402
from gem_schema import BANGLA_SUFFIXES, MIN_INDEPENDENT_MENTIONS, sentence_around  # noqa: E402
from language_id import normalize_bangla, phonetic_key  # noqa: E402
from reconcile_official_list import core_key  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
IN_CORPUS = DATA_DIR / "processed_reviews.csv"
IN_PLACES = DATA_DIR / "place_names.csv"
IN_GEOGRAPHY = DATA_DIR / "place_geography.csv"
IN_VARIANTS = DATA_DIR / "phase4_entity_variants.csv"
IN_ENTITIES = DATA_DIR / "phase4_entities.csv"
IN_OFFICIAL = DATA_DIR / "district_portal_spots.csv"
IN_BANGLA = DATA_DIR / "place_names_bn.csv"
IN_DISTRICTS = DATA_DIR / "bd_districts.csv"
OUT_CSV = DATA_DIR / "unlisted_place_candidates.csv"
OUT_REPORT = DATA_DIR / "unlisted_place_report.md"
OUT_JSON = DATA_DIR / "unlisted_place_report.json"

MIN_DISTRICT_SHARE = 0.6

# Place words that follow a name: "পতেঙ্গা ঘাট", "Fokirhat Bazar".
BN_HEADS = {normalize_bangla(w) for w in
            "ঘাট বাজার হাট টিলা বিল হাওর হাওড় দ্বীপ ঝর্ণা ঝরনা ঝর্না জলপ্রপাত খাল ছড়া "
            "সৈকত বিচ লেক পাহাড় দিঘি দিঘী দীঘি পুকুর পাড়া কুন্ড গড় চর বন".split()}
# Place words that precede a name: "চর বিজয়".
BN_PREFIX_HEADS = {normalize_bangla("চর")}
# Endings of single-word toponyms. Common words with these endings (দুপুর,
# ভরপুর) are what the concentration filter and the stoplist remove.
BN_ELEMENTS = sorted({normalize_bangla(w) for w in
                      "খালী খালি ছড়া ছড়ি কান্দি পুর গঞ্জ নগর হাট ঘাট বাজার টিলা কুন্ড গড় চর".split()},
                     key=len, reverse=True)

LATIN_HEADS = ("ghat|bazar|bazaar|haat|hat|tila|beel|bil|haor|haor|dwip|island|jhorna|jharna|"
               "waterfall|para|khal|chhara|chora|cherra|char|chor|lake|hill|kunda|kund|garh|ban")
LATIN_PREFIX_HEADS = "char|chor"
LATIN_ELEMENTS = "khali|chhara|chora|chari|chhari|kandi|pur|ganj|nagar|hat|ghat|tila|kunda|kund|garh"

# Ordinary words that stand in front of a place word without being a name.
STOP_BN = {normalize_bangla(w) for w in """
    এই সেই ওই ঐ এক একটি একটা সব কোন কোনো আমাদের আমার তাদের তার সুন্দর বড় বড়ো ছোট নতুন
    পুরাতন পুরনো পুরানো নদীর নদী পাশের পাশে কাছের কাছে মাছ মাছের নৌকা নৌকার লঞ্চ ট্রলার বোট বাস
    স্থানীয় লোকাল প্রধান মূল শহরের গ্রামের পাহাড়ি পাহাড়ের ভিতরের পর্যটন ট্যুরিস্ট প্রাকৃতিক
    ঐতিহাসিক বিখ্যাত জনপ্রিয় শুটকি শুঁটকি কাঁচা সবজি সাপ্তাহিক ফিশ সী সমুদ্র ও এবং থেকে হয়ে দিয়ে
    যেতে যাওয়ার জন্য পর্যন্ত কিছু অনেক বেশ খুব ভালো আর যে যা কি কী মত মতো মতন সেখানে এখানে
    ওখানে সাথে সঙ্গে চা চায়ের ফলের ফল সাগর সাগরের লেকের বিলের হাওরের পাহাড়ে বনের বন্য
    মাটির কৃত্রিম পুরো পুরোটা প্রবাল কেওড়া পাথুরে পাথরের ঘেরা পারে পাড়ের সবুজ উঁচু উচু লাল নীল
    ছিলো ছিল বলত বলে হলো হল হয় হবে ছিলাম চরও
    দুপুর ভরপুর রোদ্দুর সমুদ্দুর অসুর সিঁদুর কর্পুর মধুপুর গাড়ির গাড়ি রাস্তা রাস্তার মাঠ মাঠের
    ঘাটের ঘাটে হাটের বাজারের বাজারে টিলার দুই তিন চার পাঁচ প্রথম শেষ উপরে নিচে নীচে বালু বালুর
""".split()}
STOP_LATIN = {w.lower() for w in """
    the this that a an fish boat local main big small old new sea river launch bus every our my
    near nearby daily weekly tourist beautiful nice great best ferry steamer trawler dry fresh kacha
    vegetable night morning evening its their his her one two first last next public private
    central city town village tea fruit sunset sunrise to of in at on from and or by for with
    there here which where what green blue red white black hill hills lake island waterfall
    ghat bazar bazaar hat haat market dhaka ship speed speedboat cng auto jeep
    only deep water coral artificial whole small little huge large clay stone rocky
""".split()}

BN_WORD = re.compile(r"[ঀ-৿]+")
LATIN_TWO = re.compile(rf"\b([A-Z][a-z]{{2,}}(?:\s[A-Z][a-z]{{2,}})?)\s+({LATIN_HEADS})\b", re.I)
LATIN_PREFIX = re.compile(rf"\b({LATIN_PREFIX_HEADS})\s+([A-Z][a-z]{{2,}})\b", re.I)
LATIN_COMPOUND = re.compile(rf"\b([A-Z][a-z]{{2,}}(?:{LATIN_ELEMENTS}))\b")


def strip_ending(word: str) -> str:
    for suffix in BANGLA_SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 2:
            return word[: -len(suffix)]
    return word


def raw_stem_end(raw: str, start: int, stem: str) -> int:
    """Where `stem` (normalised, ending removed) ends in the word as written.

    Normalising can shorten a word (য + nukta -> য়), so the cut is found by
    normalising prefixes of the raw word rather than by subtracting lengths.
    """
    for k in range(len(raw), 0, -1):
        if normalize_bangla(raw[:k]) == stem:
            return start + k
    return start + len(raw)


def bangla_candidates(text: str) -> list[tuple[int, int, str, str]]:
    """(start, end, surface, pattern) for Bangla place-shaped names in a text."""
    words = [(m.start(), m.end(), m.group()) for m in BN_WORD.finditer(text)]
    out = []
    for i, (start, end, raw) in enumerate(words):
        word = strip_ending(normalize_bangla(raw))
        stem_end = raw_stem_end(raw, start, word)
        if word in BN_HEADS and i > 0:
            p_start, p_end, p_raw = words[i - 1]
            prev = strip_ending(normalize_bangla(p_raw))
            if prev not in STOP_BN and p_raw not in STOP_BN and len(prev) >= 2 and text[p_end:start].strip() == "":
                out.append((p_start, stem_end, text[p_start:stem_end], "two-word"))
        if word in BN_PREFIX_HEADS and i + 1 < len(words):
            n_start, n_end, n_raw = words[i + 1]
            nxt = strip_ending(normalize_bangla(n_raw))
            if nxt not in STOP_BN and len(nxt) >= 2 and text[end:n_start].strip() == "":
                n_stem_end = raw_stem_end(n_raw, n_start, nxt)
                out.append((start, n_stem_end, text[start:n_stem_end], "prefix"))
        if word not in BN_HEADS and word not in STOP_BN:
            for element in BN_ELEMENTS:
                if word.endswith(element) and len(word) - len(element) >= 2:
                    out.append((start, stem_end, text[start:stem_end], "compound"))
                    break
    return out


def latin_candidates(text: str) -> list[tuple[int, int, str, str]]:
    out = []
    for m in LATIN_TWO.finditer(text):
        name = m.group(1)
        if name.split()[0].lower() in STOP_LATIN or name.split()[-1].lower() in STOP_LATIN:
            continue
        out.append((m.start(), m.end(), m.group(), "two-word"))
    for m in LATIN_PREFIX.finditer(text):
        if m.group(2).lower() not in STOP_LATIN:
            out.append((m.start(), m.end(), m.group(), "prefix"))
    for m in LATIN_COMPOUND.finditer(text):
        if m.group(1).lower() not in STOP_LATIN:
            out.append((m.start(), m.end(), m.group(), "compound"))
    return out


def surface_key(surface: str) -> str:
    """The grouping key: phonetic key with a case ending removed from each word."""
    words = [strip_ending(w) for w in normalize_bangla(surface).lower().split()]
    return phonetic_key(" ".join(words))


class Known:
    """Names already on some list, looked up from strictest to loosest.

    1. the phonetic key itself;
    2. the key with generic words removed and spaces ignored ("Lala Khal" =
       Lalakhal, "Khoiyachora Waterfall" = খৈয়াছড়া ঝর্ণা);
    3. the start of a longer known name, ending at a word boundary and in the
       same district ("Tajhat" of Tajhat Palace, both in Rangpur). The district
       check keeps Sylhet's Sreepur from being Magura's Sreepur palace.
    """

    def __init__(self) -> None:
        self.exact: dict[str, list[tuple[str, str, str]]] = {}
        self.compact: dict[str, list[tuple[str, str, str]]] = {}  # -> [(label, source, district)]
        self.prefixes: list[tuple[str, str, str, str]] = []  # (core key, district, label, source)

    def add(self, name: object, label: str, source: str, district: str = "") -> None:
        if not (isinstance(name, str) and name.strip()):
            return
        key = surface_key(name)
        if len(key.replace(" ", "")) >= 2:
            self.exact.setdefault(key, []).append((label, source, district))
        spaced = core_key(name)
        if len(spaced.replace(" ", "")) >= 3:
            self.compact.setdefault(spaced.replace(" ", ""), []).append((label, source, district))
            if district:
                self.prefixes.append((spaced, district, label, source))

    def get(self, key: str, surfaces: list[str], district: str = "",
            prefix: bool = True) -> tuple[str | None, str | None]:
        # Every match, even an exact key, is held to the district when both
        # sides have one: the key is lossy enough that "ছিলো চর" (Noakhali)
        # and ছৈলার চর (Jhalokati) share it.
        for label, source, where in self.exact.get(key, []):
            if not where or not district or district in where.split("|"):
                return label, source
        cores = [core_key(s) for s in surfaces]
        for spaced in cores:
            # The key is lossy (গোয়াইনঘাট and a Kishoreganj palace collide), so
            # a name with a district on record matches only in that district.
            for label, source, where in self.compact.get(spaced.replace(" ", ""), []):
                if len(spaced.replace(" ", "")) >= 3 and (not where or not district or district in where.split("|")):
                    return label, source
        if prefix and district:
            for spaced in cores:
                if len(spaced.replace(" ", "")) < 4:
                    continue
                for known, known_district, label, source in self.prefixes:
                    if district in known_district.split("|") and known.startswith(spaced + " "):
                        return label, source
        return None, None


def admin_areas() -> Known:
    """Districts and upazilas: real places, but areas rather than spots to visit.

    Districts come from bd_districts.csv; upazilas from the official lists'
    own location text ("কমলগঞ্জ উপজেলায় অবস্থিত"), so no outside list is needed.
    """
    areas = Known()
    if IN_DISTRICTS.exists():
        for d in pd.read_csv(IN_DISTRICTS).itertuples():
            areas.add(d.district, d.district, "district")
            areas.add(d.division, d.division, "division")
    if IN_OFFICIAL.exists():
        official = pd.read_csv(IN_OFFICIAL)
        for district, location in zip(official["district"], official["location"].fillna("").astype(str)):
            for word in re.findall(r"([ঀ-৿]{2,})\s*উপজ[েো]?লা", location):
                word = strip_ending(normalize_bangla(word))
                if word not in STOP_BN and len(word) >= 3 and word != normalize_bangla("সদর"):
                    areas.add(word, word, "upazila", district)
    return areas


def known_names() -> Known:
    """Every name already on a list, with what it is known as and which list."""
    known = Known()
    add = known.add

    if IN_PLACES.exists():
        for p in pd.read_csv(IN_PLACES).itertuples():
            for n in (p.canonical_name, p.list_name, *str(p.aliases if isinstance(p.aliases, str) else "").split("|")):
                add(n, p.canonical_name, "reviewed place", p.district)
    if IN_GEOGRAPHY.exists():
        geo = pd.read_csv(IN_GEOGRAPHY)
        for n, d in zip(geo["place_name"], geo["district"].fillna("")):
            add(n, n, "reviewed place", d)
    place_district: dict[str, str] = {}
    if IN_PLACES.exists():
        listed = pd.read_csv(IN_PLACES)
        place_district = dict(zip(listed["canonical_name"], listed["district"].fillna("")))
    if IN_ENTITIES.exists():
        # Some accepted Bangla names stand for an extracted place (সর্দার বাড়ি
        # for Sardar Bari) rather than a listed one; its review districts apply.
        ents = pd.read_csv(IN_ENTITIES)
        for name, districts in zip(ents["canonical_name"], ents["districts"].fillna("")):
            place_district.setdefault(name, districts)
    if IN_BANGLA.exists():
        b = pd.read_csv(IN_BANGLA)
        for bn, place in zip(b.loc[b["decision"] == "accept", "bangla"], b.loc[b["decision"] == "accept", "place"]):
            add(bn, place, "reviewed place", place_district.get(place, ""))
    if IN_VARIANTS.exists() and IN_ENTITIES.exists():
        # Places only: a food's spellings (Khichuri, Bhorta) are not names a
        # place candidate can already be known by.
        entities = pd.read_csv(IN_ENTITIES)
        entities = entities[entities["entity_type"].astype(str).str.upper() == "PLACE"]
        names = dict(zip(entities["entity_id"], entities["canonical_name"]))
        # An entity has no district of its own; the districts of the reviews
        # mentioning it stand in, "|"-separated.
        hosts = dict(zip(entities["entity_id"], entities["districts"].fillna("")))
        for v in pd.read_csv(IN_VARIANTS).itertuples():
            if v.entity_id in names:
                add(v.surface, names[v.entity_id], f"extracted entity {v.entity_id}", hosts[v.entity_id])
    if IN_OFFICIAL.exists():
        for o in pd.read_csv(IN_OFFICIAL).itertuples():
            add(o.title, f"{o.title} ({o.district})", "official list", o.district)
            add(re.sub(r"\(.*?\)", " ", str(o.title)), f"{o.title} ({o.district})", "official list", o.district)
    return known


def discover(corpus: pd.DataFrame, district_of: dict[str, str], known: Known,
             areas: Known | None = None) -> pd.DataFrame:
    groups: dict[str, dict] = defaultdict(lambda: {"surfaces": defaultdict(int), "reviews": set(),
                                                   "districts": defaultdict(set), "places": set(),
                                                   "patterns": set(), "example": None})
    for row in corpus.itertuples():
        text = text_for(pd.Series({"review_text_original": row.review_text_original,
                                   "review_text_clean": row.review_text_clean}))
        if not text:
            continue
        own = surface_key(str(row.place_name))
        for start, end, surface, pattern in bangla_candidates(text) + latin_candidates(text):
            key = surface_key(surface)
            if len(key.replace(" ", "")) < 3 or key == own:
                continue
            g = groups[key]
            g["surfaces"][surface.strip()] += 1
            g["reviews"].add(row.review_id)
            g["districts"][district_of.get(row.place_name, "")].add(row.review_id)
            g["places"].add(row.place_name)
            g["patterns"].add(pattern)
            if g["example"] is None:
                g["example"] = (row.review_id, sentence_around(text, start, end))

    rows = []
    for key, g in groups.items():
        n_reviews = len(g["reviews"])
        if n_reviews < MIN_INDEPENDENT_MENTIONS:
            continue
        district, ids = max(g["districts"].items(), key=lambda kv: len(kv[1]))
        share = len(ids) / n_reviews
        if share < MIN_DISTRICT_SHARE:
            continue
        surfaces = sorted(g["surfaces"].items(), key=lambda kv: (-kv[1], kv[0]))
        names = [s for s, _ in surfaces]
        # Exact names first, then districts and upazilas, then the looser
        # prefix match: "রংপুর" is the district, not the sugar mill named after it.
        label, source = known.get(key, names, district=district, prefix=False)
        if label is None and areas is not None:
            label, source = areas.get(key, names, district=district, prefix=False)
            if label is not None:
                source = f"{source} (administrative area)"
        if label is None:
            label, source = known.get(key, names, district=district)
        rows.append({
            "candidate": surfaces[0][0], "phonetic_key": key,
            "spellings": " | ".join(s for s, _ in surfaces[:6]),
            "pattern": "+".join(sorted(g["patterns"])), "n_reviews": n_reviews,
            "n_mentions": sum(g["surfaces"].values()), "top_district": district,
            "district_share": round(share, 2), "found_in": " | ".join(sorted(g["places"]))[:300],
            "status": "new" if label is None else source.split(" E0")[0],
            "known_as": label or "", "example_review_id": g["example"][0],
            "example_sentence": g["example"][1],
        })
    return pd.DataFrame(rows)


def merge_decisions(found: pd.DataFrame) -> pd.DataFrame:
    """Keep every recorded decision; new candidates arrive as pending."""
    found = found.assign(decision="pending", reason="")
    if OUT_CSV.exists() and not found.empty:
        old = pd.read_csv(OUT_CSV, dtype=str, keep_default_na=False)
        decided = old[old["decision"].isin(["accept", "reject"])].set_index("phonetic_key")
        for col in ("decision", "reason"):
            found[col] = [decided.at[k, col] if k in decided.index else v
                          for k, v in zip(found["phonetic_key"], found[col])]
    # Already-known names need no decision: they are on a list already.
    found.loc[(found["status"] != "new") & (found["decision"] == "pending"), "decision"] = "known"
    return found.sort_values(["status", "n_reviews"], ascending=[True, False]).reset_index(drop=True)


def main() -> int:
    if not IN_CORPUS.exists():
        print(f"error: {IN_CORPUS} does not exist")
        return 1
    corpus = pd.read_csv(IN_CORPUS)
    district_of = {}
    if IN_GEOGRAPHY.exists():
        geo = pd.read_csv(IN_GEOGRAPHY)
        district_of = dict(zip(geo["place_name"], geo["district"]))
    found = discover(corpus, district_of, known_names(), admin_areas())
    if found.empty:
        print("no candidates")
        return 0
    out = merge_decisions(found)
    out.to_csv(OUT_CSV, index=False)

    new = out[out["status"] == "new"]
    summary = {"candidates": len(out), "new": len(new),
               "known_by": {k: int(v) for k, v in out["status"].value_counts().items()},
               "decisions": {k: int(v) for k, v in out["decision"].value_counts().items()},
               "gate": {"min_reviews": MIN_INDEPENDENT_MENTIONS, "min_district_share": MIN_DISTRICT_SHARE}}
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    lines = ["# Place names on no list, found by their shape", "",
             "Generated by `scripts/discover_unlisted_places.py`. Decisions are recorded in "
             "`data/unlisted_place_candidates.csv`; only `accept` rows reach the extractor.", "",
             f"- Candidates passing the gate ({MIN_INDEPENDENT_MENTIONS}+ reviews, "
             f"{int(MIN_DISTRICT_SHARE * 100)}%+ from one district): **{len(out)}**",
             "- Already known as: " + ", ".join(f"{k} {v}" for k, v in summary["known_by"].items()),
             f"- **New, on no list we have: {len(new)}**; awaiting a decision: "
             f"{int((new['decision'] == 'pending').sum())}", "",
             "Precision of these candidates (share a person accepts): **[pending human review]**", "",
             "| candidate | spellings | reviews | district | example |", "|---|---|---|---|---|"]
    for r in new.head(80).itertuples():
        lines.append(f"| {r.candidate} | {r.spellings} | {r.n_reviews} | {r.top_district} "
                     f"({int(r.district_share * 100)}%) | {str(r.example_sentence)[:140]} |")
    OUT_REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(out)} candidates; {len(new)} new; known: {summary['known_by']}")
    print(f"wrote {OUT_CSV}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
