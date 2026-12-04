"""Reconcile the government's tourist-spot lists with what travellers write about.

Master plan section 5, contribution 3 ("the official blind spot"). Three sources
of where tourists go:

    official    each district portal's দর্শনীয় স্থান list (scrape_district_portals.py)
    travellers  our reviewed places (place_names.csv) and the places the engine
                extracted from review text (phase4_entities.csv)
    maps        OpenStreetMap / Wikidata (build_gazetteer.py)

This module links the first two, district by district, and writes what neither
side knows about the other:

  * official spots travellers never mention (in this corpus): listed but
    invisible to visitors, or simply not reached by our data yet;
  * places travellers write about that their district does not list: real
    demand the state's register misses.

How names are matched. Official titles are Bangla; most review names are
English. Both are reduced to the project's script-independent phonetic key
(language_id.phonetic_key) after generic words are removed from both sides
("লাউয়াছড়া জাতীয় উদ্যান" and "Lawachara National Park" both become the key of
"Lawachara"). A match must be in the same district, which is what keeps two
different "Shiv Mandir"s apart.

    exact     the cores' keys are identical
    strong    key similarity >= STRONG
    possible  key similarity >= POSSIBLE, or one core contains the other

`exact` and `strong` are used. `possible` is written to
data/official_matches_review.csv for a person to accept or reject, like the
Bangla names and spellings; only an `accept` there is used, and a decision is
kept when this is re-run.

Outputs:
    data/official_register.csv              one row per official spot, with its match
    data/official_traveller_places.csv      our places, with whether their district lists them
    data/official_matches_review.csv        possible matches awaiting a person
    data/official_register_report.md/json   the reconciliation, by district

Run after resolve_entities.py and before build_gazetteer.py, which reads the
links (a V0 place on an official list is not "on no list"):
    python scripts/reconcile_official_list.py
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gem_schema import BANGLA_SUFFIXES, MIN_INDEPENDENT_MENTIONS  # noqa: E402
from language_id import normalize_bangla, phonetic_key  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
IN_OFFICIAL = DATA_DIR / "district_portal_spots.csv"
IN_PLACES = DATA_DIR / "place_names.csv"
IN_BANGLA = DATA_DIR / "place_names_bn.csv"
IN_ENTITIES = DATA_DIR / "phase4_entities.csv"
IN_VARIANTS = DATA_DIR / "phase4_entity_variants.csv"
OUT_REGISTER = DATA_DIR / "official_register.csv"
OUT_TRAVELLER = DATA_DIR / "official_traveller_places.csv"
OUT_LINKS = DATA_DIR / "official_links.csv"
REVIEW = DATA_DIR / "official_matches_review.csv"
OUT_MD = DATA_DIR / "official_register_report.md"
OUT_JSON = DATA_DIR / "official_register_report.json"

STRONG = 92
POSSIBLE = 80
# A core this short ("bil", "pr") matches too much by containment.
MIN_CONTAINED_KEY = 5

# Words that say what kind of place it is, not which one. Removed from both
# sides before keys are compared, in Bangla and English, each in the spellings
# the portals and reviews actually use.
GENERIC = {normalize_bangla(w) for w in """
    জাতীয় উদ্যান পার্ক ইকোপার্ক ইকো জলপ্রপাত ঝর্ণা ঝরনা ঝর্না সমুদ্র সমুদ্রসৈকত সৈকত বিচ
    মসজিদ জামে মন্দির শিবমন্দির জমিদার জমিদারবাড়ি জমিদারবাড়ী জমিদারী বাড়ি বাড়ী রাজবাড়ি রাজবাড়ী
    প্রাসাদ দিঘী দিঘি দীঘি লেক লেইক হ্রদ জাদুঘর যাদুঘর মিউজিয়াম স্মৃতিসৌধ স্মৃতিস্তম্ভ মাজার শরীফ শরিফ
    দরগাহ দরগা বৌদ্ধ বিহার কেন্দ্র পর্যটন স্পট ঐতিহাসিক ঐতিহ্যবাহী প্রাচীন রিসোর্ট পয়েন্ট
    ও এবং বা এর এ শ্রী শ্রীশ্রী হযরত হজরত রহঃ রহ শাহ্ গম্বুজ কমপ্লেক্স ভবন চত্বর
    national park eco waterfall waterfalls falls fall beach sea mosque masjid jame temple mandir
    zamindar zamindar's bari baari palace rajbari lake museum memorial monument shrine mazar mazaar
    sharif dargah buddhist vihara bihar tourist spot point resort historic historical ancient
    the of and hazrat shah complex sea-beach tourism
    বন ফরেস্ট forest reserve চর দ্বীপ char chor dwip island
""".split()}


# What kind of place a generic word says it is. Removing generic words lets
# "লাউয়াছড়া জাতীয় উদ্যান" meet "Lawachara National Park", but it also makes
# Bhawal's palace and Bhawal's national park both "Bhawal"; the kinds are kept
# so two names of different kinds are never matched without a person.
KINDS = {kind: {normalize_bangla(w) for w in words.split()} for kind, words in {
    "park": "জাতীয় উদ্যান পার্ক ইকোপার্ক ইকো national park eco",
    "water": "লেক লেইক হ্রদ দিঘী দিঘি দীঘি lake",
    "waterfall": "জলপ্রপাত ঝর্ণা ঝরনা ঝর্না waterfall waterfalls falls fall",
    "beach": "সমুদ্র সমুদ্রসৈকত সৈকত বিচ beach sea sea-beach",
    "religious": "মসজিদ জামে মন্দির শিবমন্দির মাজার শরীফ শরিফ দরগাহ দরগা বৌদ্ধ বিহার "
                 "mosque masjid jame temple mandir mazar mazaar shrine dargah buddhist vihara bihar",
    "palace": "জমিদার জমিদারবাড়ি জমিদারবাড়ী জমিদারী বাড়ি বাড়ী রাজবাড়ি রাজবাড়ী প্রাসাদ "
              "zamindar zamindar's bari baari palace rajbari",
    "museum": "জাদুঘর যাদুঘর মিউজিয়াম museum",
    "memorial": "স্মৃতিসৌধ স্মৃতিস্তম্ভ memorial monument",
    "forest": "বন ফরেস্ট forest reserve",
    "island": "চর দ্বীপ char chor dwip island",
}.items()}


def kinds(name: str) -> frozenset[str]:
    text = normalize_bangla(str(name or "")).lower()
    words = set(re.sub(r"[(),.:;'’`\"\-–—।/]", " ", text).split())
    words |= {strip_ending(w) for w in words}
    return frozenset(k for k, vocab in KINDS.items() if words & vocab)


def compatible(official: frozenset[str], ours: frozenset[str]) -> bool:
    """Whether a match by core name alone is safe given what kinds each side names.

    A bare official name ("কুয়াকাটা") covers a specific site of it ("Kuakata
    Sea Beach"), but not the other way round: our bare town "Rangamati" is not
    the official "Rangamati Park". Two different kinds never match.
    """
    if not official:
        return True
    return bool(ours) and bool(official & ours)


def name_forms(title: str) -> list[str]:
    """A title and its alternatives: the parenthesised name and the "বা"/"/" variants."""
    title = str(title or "").strip()
    forms = [title]
    inner = re.findall(r"[(（]([^)）]+)[)）]", title)
    outer = re.sub(r"[(（][^)）]*[)）]", " ", title).strip()
    if inner:
        forms += [outer, *inner]
    for form in list(forms):
        forms += [p.strip() for p in re.split(r"\s+(?:বা|or)\s+|/", form) if p.strip()]
    seen, out = set(), []
    for f in forms:
        f = re.sub(r"\s+", " ", f).strip(" ,.-")
        if f and f not in seen:
            seen.add(f)
            out.append(f)
    return out


def strip_ending(word: str) -> str:
    """One Bangla case ending off a word, keeping at least two letters."""
    for suffix in BANGLA_SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 2:
            return word[: -len(suffix)]
    return word


def core(name: str) -> str:
    """The distinctive part of a name: generic words and punctuation removed."""
    text = normalize_bangla(str(name or "")).lower()
    text = re.sub(r"[(),.:;'’`\"\-–—।/]", " ", text)
    words = [w for w in text.split() if w not in GENERIC and strip_ending(w) not in GENERIC]
    return " ".join(words)


def core_key(name: str) -> str:
    return phonetic_key(core(name))


def compare(a: str, b: str) -> tuple[str | None, float]:
    """(kind, score) for two core keys, or (None, score) when they do not match."""
    if not a or not b:
        return None, 0.0
    if a == b:
        return "exact", 100.0
    score = fuzz.ratio(a, b)
    if score >= STRONG:
        return "strong", score
    short, long_ = sorted((a, b), key=len)
    contained = len(short.replace(" ", "")) >= MIN_CONTAINED_KEY and (
        f" {short} " in f" {long_} " or long_.startswith(short))
    if score >= POSSIBLE or contained:
        return "possible", max(score, 80.0 if contained else score)
    return None, score


def traveller_names(places: pd.DataFrame, bangla: pd.DataFrame,
                    entities: pd.DataFrame, variants: pd.DataFrame) -> pd.DataFrame:
    """Every name travellers' data knows a place by, with the district(s) it belongs to.

    A reviewed place has its own district. An extracted entity has none on
    record, so it is tried against the districts of the reviews mentioning it.
    """
    rows = []
    for p in places.itertuples():
        names = [p.canonical_name, p.list_name, *str(p.aliases if isinstance(p.aliases, str) else "").split("|")]
        names += bangla.loc[bangla["place"].isin([p.canonical_name, p.list_name]), "bangla"].tolist()
        for name in {n for n in names if isinstance(n, str) and n.strip()}:
            rows.append({"kind": "reviewed_place", "id": p.canonical_name, "name": p.canonical_name,
                         "form": name, "districts": [p.district]})
    surfaces = variants.groupby("entity_id")["surface"].apply(list).to_dict()
    for e in entities.itertuples():
        if str(e.entity_type).upper() != "PLACE" or not (e.n_mentions or 0):
            continue
        districts = [d for d in str(e.districts or "").split("|") if d]
        for name in {e.canonical_name, *surfaces.get(e.entity_id, [])}:
            rows.append({"kind": "entity", "id": e.entity_id, "name": e.canonical_name,
                         "form": str(name), "districts": districts})
    frame = pd.DataFrame(rows)
    frame["key"] = frame["form"].map(core_key)
    return frame[frame["key"].str.replace(" ", "").str.len() >= 2]


def load_decisions() -> dict[tuple[str, str, str], str]:
    if not REVIEW.exists():
        return {}
    frame = pd.read_csv(REVIEW, dtype=str, keep_default_na=False)
    return {(r.district, r.official_title, r.traveller_id): r.decision for r in frame.itertuples()}


def load_reasons() -> dict[tuple[str, str, str], str]:
    """The reason written next to each decision, so a re-run keeps it with the decision."""
    if not REVIEW.exists():
        return {}
    frame = pd.read_csv(REVIEW, dtype=str, keep_default_na=False)
    if "reason" not in frame.columns:
        return {}
    return {(r.district, r.official_title, r.traveller_id): r.reason for r in frame.itertuples()}


def reconcile(official: pd.DataFrame, names: pd.DataFrame,
              decisions: dict, reasons: dict | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Every official spot with its best match, and the possible matches for review."""
    by_district: dict[str, list] = {}
    for row in names.itertuples():
        for d in row.districts:
            by_district.setdefault(d, []).append(row)
    # A fixed order, so that equally good matches are always resolved the same
    # way on every machine (set order changes from run to run in Python).
    for candidates in by_district.values():
        candidates.sort(key=lambda c: (str(c.kind), str(c.id), str(c.form)))

    matches, proposals, links = [], [], []
    for spot in official.itertuples():
        best: dict | None = None
        for form in name_forms(spot.title):
            key, form_kinds = core_key(form), kinds(form)
            for cand in by_district.get(spot.district, []):
                kind, score = compare(key, cand.key)
                if kind is None:
                    continue
                if kind in ("exact", "strong") and not compatible(form_kinds, kinds(cand.form)):
                    kind = "possible"
                decided = decisions.get((spot.district, spot.title, cand.id))
                if kind == "possible":
                    proposals.append({"district": spot.district, "official_title": spot.title,
                                      "traveller_id": cand.id, "traveller_name": cand.name,
                                      "traveller_kind": cand.kind, "matched_form": cand.form,
                                      "score": round(score, 1), "decision": decided or "pending",
                                      "reason": (reasons or {}).get(
                                          (spot.district, spot.title, cand.id), "") if decided else ""})
                    if decided != "accept":
                        continue
                    kind = "accepted"
                elif decided == "reject":
                    continue
                # Every accepted link counts for the traveller side: the official
                # "কুয়াকাটা" lists both the reviewed Kuakata Sea Beach and the
                # extracted "Kuakata". The register row shows the best one.
                links.append({"district": spot.district, "official_title": spot.title, "traveller_id": cand.id,
                              "traveller_name": cand.name, "traveller_kind": cand.kind, "match": kind})
                rank = ({"exact": 3, "strong": 2, "accepted": 1}[kind], cand.kind == "reviewed_place", score)
                if best is None or rank > best["_rank"]:
                    best = {"_rank": rank, "match": kind, "score": round(score, 1), "traveller_id": cand.id,
                            "traveller_name": cand.name, "traveller_kind": cand.kind, "matched_form": cand.form,
                            "official_form": form}
        row = {"district": spot.district, "division": spot.division, "official_title": spot.title,
               "location": spot.location, "detail_url": spot.detail_url}
        if best:
            row.update({k: v for k, v in best.items() if k != "_rank"})
        else:
            row.update(match="none", score=None, traveller_id=None, traveller_name=None,
                       traveller_kind=None, matched_form=None, official_form=None)
        matches.append(row)

    register = pd.DataFrame(matches)
    review = pd.DataFrame(proposals, columns=["district", "official_title", "traveller_id", "traveller_name",
                                              "traveller_kind", "matched_form", "score", "decision", "reason"])
    review = (review.sort_values(["score", "traveller_id", "matched_form"], ascending=[False, True, True], kind="stable")
              .drop_duplicates(["district", "official_title", "traveller_id"])
              .sort_values(["district", "official_title", "score", "traveller_id"],
                           ascending=[True, True, False, True], kind="stable"))
    links = pd.DataFrame(links, columns=["district", "official_title", "traveller_id", "traveller_name",
                                         "traveller_kind", "match"]).drop_duplicates(
        ["district", "official_title", "traveller_id"])
    return register, review, links


def traveller_side(places: pd.DataFrame, entities: pd.DataFrame, links: pd.DataFrame) -> pd.DataFrame:
    """Our places, each with whether its district's official list includes it."""
    listed = set(links["traveller_id"])
    rows = []
    for p in places.itertuples():
        rows.append({"kind": "reviewed_place", "id": p.canonical_name, "name": p.canonical_name,
                     "district": p.district, "division": p.division,
                     "google_reviews": p.google_review_count, "on_official_list": p.canonical_name in listed})
    # Gem candidates by the same gate score_gems applies, read from the entities
    # rather than from its output, so this can run before the gazetteer and the
    # score (which read this module's links).
    corpus = set(places["canonical_name"])
    for e in entities.itertuples():
        if (str(e.entity_type).upper() != "PLACE" or (e.n_reviews or 0) < MIN_INDEPENDENT_MENTIONS
                or e.canonical_name in corpus):
            continue
        rows.append({"kind": "gem_candidate", "id": e.entity_id, "name": e.canonical_name,
                     "district": e.districts, "division": e.divisions, "google_reviews": None,
                     "on_official_list": e.entity_id in listed})
    return pd.DataFrame(rows)


def write_reports(register: pd.DataFrame, traveller: pd.DataFrame, review: pd.DataFrame,
                  links: pd.DataFrame, official_status: dict) -> dict:
    matched = register[register["match"] != "none"]
    by_district = []
    for (division, district), group in register.groupby(["division", "district"], sort=True):
        ours = traveller[(traveller["kind"] == "reviewed_place") & (traveller["district"] == district)]
        by_district.append({
            "division": division, "district": district, "official_spots": len(group),
            "matched": int((group["match"] != "none").sum()),
            "reviewed_places": len(ours), "reviewed_not_listed": int((~ours["on_official_list"]).sum()),
        })
    places = traveller[traveller["kind"] == "reviewed_place"]
    gems = traveller[traveller["kind"] == "gem_candidate"]
    summary = {
        "official_spots": len(register),
        "official_districts_with_list": int(register["district"].nunique()),
        "official_matched": len(matched),
        "official_matched_by": {k: int(v) for k, v in matched["match"].value_counts().items()},
        "official_never_mentioned": int((register["match"] == "none").sum()),
        "reviewed_places": len(places),
        "reviewed_places_on_official_list": int(places["on_official_list"].sum()),
        "gem_candidates": len(gems),
        "gem_candidates_on_official_list": int(gems["on_official_list"].sum()),
        "possible_matches_pending": int((review["decision"] == "pending").sum()),
        "portal_status": official_status,
    }
    OUT_JSON.write_text(json.dumps({"summary": summary, "by_district": by_district}, indent=2,
                                   ensure_ascii=False), encoding="utf-8")

    def pct(a: int, b: int) -> str:
        return f"{a} of {b} ({100 * a / b:.0f}%)" if b else "0"

    lines = [
        "# The official register and what travellers write about", "",
        "Generated by `scripts/reconcile_official_list.py`. Do not edit by hand.", "",
        "Official lists: each district portal's দর্শনীয় স্থান page "
        "(`data/district_portal_spots.csv`). Traveller side: the reviewed places and the places "
        "the engine extracted from review text. Names are matched by phonetic key within the "
        "same district, after generic words are removed.", "",
        "## Headline", "",
        f"- Official spots on the 64 district portals: **{summary['official_spots']}** "
        f"({summary['official_districts_with_list']} districts publish a list)",
        f"- Official spots that travellers in this corpus mention: "
        f"**{pct(summary['official_matched'], summary['official_spots'])}**",
        f"- Reviewed places that their own district's list includes: "
        f"**{pct(summary['reviewed_places_on_official_list'], summary['reviewed_places'])}**",
        f"- Lesser-known gem candidates on an official list: "
        f"**{pct(summary['gem_candidates_on_official_list'], summary['gem_candidates'])}**",
        f"- Possible matches waiting for a person: {summary['possible_matches_pending']} "
        "(`data/official_matches_review.csv`; not counted above until accepted)", "",
        "These are bounded by the corpus: an official spot nobody in *this* data mentions may be "
        "visited a great deal. The traveller-side gap (places travellers review that the district "
        "does not list) is the sturdier finding.", "",
        "## Gem candidates and the official lists", "",
        "| gem candidate | host district(s) | on an official list? |", "|---|---|---|",
    ]
    for g in gems.sort_values("name").itertuples():
        hit = links[links["traveller_id"] == g.id]
        where = "; ".join(f"{r.official_title} ({r.district}, {r.match})" for r in hit.itertuples()) or "no"
        lines.append(f"| {g.name} | {str(g.district).replace('|', ', ')} | {where} |")
    lines += ["", "## Reviewed places their district does not list", "",
              "| district | place | Google reviews |", "|---|---|---|"]
    for p in places[~places["on_official_list"]].sort_values(["district", "name"]).itertuples():
        reviews = "" if pd.isna(p.google_reviews) else int(p.google_reviews)
        lines.append(f"| {p.district} | {p.name} | {reviews} |")
    lines += ["", "## By district", "",
              "| division | district | official spots | mentioned by travellers | our reviewed places | not on the list |",
              "|---|---|---|---|---|---|"]
    for d in by_district:
        lines.append(f"| {d['division']} | {d['district']} | {d['official_spots']} | {d['matched']} | "
                     f"{d['reviewed_places']} | {d['reviewed_not_listed']} |")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    for path in (IN_OFFICIAL, IN_PLACES, IN_ENTITIES):
        if not path.exists():
            print(f"error: {path} does not exist")
            return 1
    official = pd.read_csv(IN_OFFICIAL)
    places = pd.read_csv(IN_PLACES)
    bangla = pd.read_csv(IN_BANGLA) if IN_BANGLA.exists() else pd.DataFrame(columns=["bangla", "place", "decision"])
    bangla = bangla[bangla["decision"] == "accept"]
    entities = pd.read_csv(IN_ENTITIES)
    variants = pd.read_csv(IN_VARIANTS) if IN_VARIANTS.exists() else pd.DataFrame(columns=["entity_id", "surface"])

    names = traveller_names(places, bangla, entities, variants)
    register, review, links = reconcile(official, names, load_decisions(), load_reasons())
    traveller = traveller_side(places, entities, links)

    register.to_csv(OUT_REGISTER, index=False)
    traveller.to_csv(OUT_TRAVELLER, index=False)
    review.to_csv(REVIEW, index=False)
    links.to_csv(OUT_LINKS, index=False)
    status_path = DATA_DIR / "district_portal_report.json"
    status = json.loads(status_path.read_text(encoding="utf-8"))["status_counts"] if status_path.exists() else {}
    summary = write_reports(register, traveller, review, links, status)
    print(f"official spots {summary['official_spots']}; matched {summary['official_matched']} "
          f"{summary['official_matched_by']}")
    print(f"reviewed places on their district's list: {summary['reviewed_places_on_official_list']}"
          f"/{summary['reviewed_places']}; gem candidates: {summary['gem_candidates_on_official_list']}"
          f"/{summary['gem_candidates']}; possible matches pending: {summary['possible_matches_pending']}")
    print(f"wrote {OUT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
