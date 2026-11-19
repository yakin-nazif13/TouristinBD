"""The government's district lists: the scrape, the matching, and what it changes.

What has to hold for the official-register comparison to be cited:

  1. The scrape is complete: every district's parsed rows equal the total the
     portal states itself, and a table nested inside a description cannot end
     a row early (it did, on two portals).
  2. A match is never made across kinds of place: Bhawal's palace is not
     Bhawal National Park, a bare town is not a park in it. Those wait for a
     person, and a person's decision is kept.
  3. The official list only ever makes a place less hidden, and only V0 -> V1.

Network-free: parsing is tested on fixtures; the real outputs are read from
the committed CSVs.

Run:
    .venv/bin/python scripts/test_official_list.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import pandas as pd  # noqa: E402

import build_gazetteer as bg  # noqa: E402
import reconcile_official_list as ro  # noqa: E402
import scrape_district_portals as sp  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []
DATA = REPO_ROOT / "data"


def check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        PASSED.append(label)
        print(f"  PASS  {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))


def row(n: str, title: str, location: str, link: str) -> str:
    return (f'<tr class="table-tr"> <td class="table-td" data-column="id">{n}</td>'
            f'<td class="table-td" data-column="title"> {title} </td>'
            f'<td class="table-td" data-column="location"><rt-renderer>{location}</rt-renderer></td>'
            f'<td class="table-td" data-column="images"><a href="x.jpg"><img src="x.jpg"></a></td>'
            f'<td class="table-td centered print-none"> <a href="/pages/tourist-spot/{link}">দেখুন</a> </td> </tr>')


PAGE = ('<table><thead><tr><th class="table-th" data-column="title">Title</th></tr></thead><tbody>'
        + row("১", "মাধবপুর লেইক", "<p>কমলগঞ্জ উপজেলা</p>", "madhabpur-1")
        # A description with a whole table inside it: the case that broke two portals.
        + row("২", "ছোট সোনা মসজিদ", "<table><tr><td>শিবগঞ্জ</td></tr></table><p>উপজেলা</p>", "choto-2")
        + row("৩", "লালাখাল", "জৈন্তাপুর", "lalakhal-3")
        + '</tbody></table> <!-- Pagination --> <ul class="pagination"><li><a data-page="1">১</a></li>'
        '<li><a data-page="2">২</a></li></ul><span class="pagination-counts">দেখছেন ১ থেকে ৩ পর্যন্ত, মোট ১৩ এন্ট্রি</span>')


def test_parsing() -> None:
    print("Parsing a portal page")
    rows = sp.parse_rows(PAGE)
    check("every row is parsed", [r["title"] for r in rows] == ["মাধবপুর লেইক", "ছোট সোনা মসজিদ", "লালাখাল"],
          str([r["title"] for r in rows]))
    check("a table inside a description does not end the row early",
          "শিবগঞ্জ" in rows[1]["location"] and rows[1]["detail_path"].endswith("choto-2"), str(rows[1]))
    check("images are counted, not kept", rows[0]["n_images"] == 1)
    check("the stated total is read from Bangla digits", sp.stated_total(PAGE) == 13)
    check("the page count is read", sp.page_count(PAGE) == 2)
    check("a page with no table yields no rows", sp.parse_rows("<p>কোনো তথ্য পাওয়া যায়নি।</p>") == [])
    check("portal domains follow the portal's spelling",
          sp.domain_for("Jhalokati") == "jhalakathi.gov.bd" and sp.domain_for("Cox's Bazar") == "coxsbazar.gov.bd")


def test_scrape_outputs() -> None:
    print("\nThe committed scrape")
    report = json.loads((DATA / "district_portal_report.json").read_text(encoding="utf-8"))
    spots = pd.read_csv(DATA / "district_portal_spots.csv")
    check("all 64 districts were attempted", report["districts"] == 64, str(report["districts"]))
    bad = [s for s in report["per_district"] if s["status"] not in ("ok", "no list published")]
    check("every portal's parsed rows equal its own stated total", not bad,
          str([(s["district"], s.get("parsed"), s.get("stated_total")) for s in bad]))
    stated = sum(s.get("stated_total") or 0 for s in report["per_district"])
    check("the spot table holds exactly the stated totals", len(spots) == stated, f"{len(spots)} vs {stated}")
    check("every spot has a title and a source link",
          spots["title"].notna().all() and spots["detail_url"].str.startswith("https://").all())
    check("no spot is listed twice within its district",
          not spots.duplicated(["district", "title", "detail_url"]).any())


def test_matching() -> None:
    print("\nMatching names")
    check("parenthesised and alternative names are tried",
          set(ro.name_forms("লালদিঘি নয় গম্বুজ মসজিদ বা লালদিঘি মসজিদ (বদরগঞ্জ)"))
          >= {"লালদিঘি নয় গম্বুজ মসজিদ", "লালদিঘি মসজিদ", "বদরগঞ্জ"})
    check("Bangla and English names of one place share a key",
          ro.core_key("লাউয়াছড়া জাতীয় উদ্যান") == ro.core_key("Lawachara National Park")
          or ro.compare(ro.core_key("লাউয়াছড়া জাতীয় উদ্যান"), ro.core_key("Lawachara National Park"))[0])
    check("generic words are removed", ro.core("মাধবকুন্ড জলপ্রপাত") == ro.core("মাধবকুন্ড"))
    check("a palace and a national park are different kinds",
          not ro.compatible(ro.kinds("ভাওয়াল রাজবাড়ী"), ro.kinds("Bhawal National Park")))
    check("a bare town is not a specific site of the same name",
          not ro.compatible(ro.kinds("রাঙ্গামাটি পার্ক"), ro.kinds("Rangamati")))
    check("a bare official name covers a specific site of it",
          ro.compatible(ro.kinds("কুয়াকাটা"), ro.kinds("Kuakata Sea Beach")))
    check("same kind in two scripts is compatible",
          ro.compatible(ro.kinds("তাজহাট জমিদার বাড়ি"), ro.kinds("Tajhat Palace")))
    check("an island and a forest are different kinds",
          not ro.compatible(ro.kinds("ফাতরার বন"), ro.kinds("Fatrar Chor")))
    kind, _ = ro.compare("ab", "xyzw")
    check("unrelated keys do not match", kind is None)
    kind, _ = ro.compare(ro.core_key("Madhabpur Lake"), ro.core_key("মাধবপুর লেইক"))
    check("one place across scripts matches exactly", kind == "exact", str(kind))

    official = pd.DataFrame([
        {"district": "Gazipur", "division": "Dhaka", "title": "ভাওয়াল রাজবাড়ী", "location": "", "detail_url": "u1"},
        {"district": "Gazipur", "division": "Dhaka", "title": "ভাওয়াল জাতীয় উদ্যান", "location": "", "detail_url": "u2"},
        {"district": "Sylhet", "division": "Sylhet", "title": "ভাওয়াল জাতীয় উদ্যান", "location": "", "detail_url": "u3"},
    ])
    names = pd.DataFrame([{"kind": "reviewed_place", "id": "Bhawal National Park", "name": "Bhawal National Park",
                           "form": "Bhawal National Park", "districts": ["Gazipur"]}])
    names["key"] = names["form"].map(ro.core_key)
    register, review, links = ro.reconcile(official, names, {})
    check("the park is matched to the park", register.loc[1, "match"] == "exact")
    check("the palace is not matched automatically", register.loc[0, "match"] == "none")
    check("the palace goes to a person instead",
          ((review["official_title"] == "ভাওয়াল রাজবাড়ী") & (review["decision"] == "pending")).any())
    check("a match never crosses districts", register.loc[2, "match"] == "none")
    decided = {("Gazipur", "ভাওয়াল রাজবাড়ী", "Bhawal National Park"): "accept"}
    register, review, _ = ro.reconcile(official, names, decided)
    check("an accepted decision is applied", register.loc[0, "match"] == "accepted")
    check("and kept when re-run", review.loc[review["official_title"] == "ভাওয়াল রাজবাড়ী", "decision"].iloc[0] == "accept")
    rejected = {("Gazipur", "ভাওয়াল জাতীয় উদ্যান", "Bhawal National Park"): "reject"}
    register, _, _ = ro.reconcile(official, names, rejected)
    check("a rejected exact match is not used", register.loc[1, "match"] == "none")


def test_real_matches() -> None:
    print("\nThe committed reconciliation")
    register = pd.read_csv(DATA / "official_register.csv")
    links = pd.read_csv(DATA / "official_links.csv")
    check("every official spot has a row", len(register) == len(pd.read_csv(DATA / "district_portal_spots.csv")))
    used = links[links["match"].isin(["exact", "strong"])]
    names = {**dict(zip(pd.read_csv(DATA / "place_names.csv")["canonical_name"],
                        pd.read_csv(DATA / "place_names.csv")["canonical_name"]))}
    clash = [(r.official_title, r.traveller_name) for r in used.itertuples()
             if not ro.compatible(ro.kinds(r.official_title), ro.kinds(r.traveller_name))
             and not ro.compatible(ro.kinds(r.official_title), ro.kinds(names.get(r.traveller_name, "")))]
    # A link is made on a form of the traveller name, so the canonical name can
    # carry no kind (the Kaptai entity, matched as "Kaptai lake"); what must
    # never appear is two *different* named kinds.
    hard = [(o, t) for o, t in clash if ro.kinds(o) and ro.kinds(t) and not ro.kinds(o) & ro.kinds(t)]
    check("no automatic link joins two different kinds of place", not hard, str(hard[:3]))
    check("the Bhawal palace is not auto-linked to the national park",
          not ((register["official_title"] == "ভাওয়াল রাজবাড়ী") & (register["match"].isin(["exact", "strong"]))).any())
    review = pd.read_csv(DATA / "official_matches_review.csv")
    check("Fatrar Chor against ফাতরার বন waits for a person",
          ((review["traveller_name"] == "Fatrar Chor") & (review["official_title"] == "ফাতরার বন")).any())


def test_visibility() -> None:
    print("\nWhat the official list changes")
    level, reason = bg.raise_with_official_list("V0", "absent", "চর বিজয় (Patuakhali)")
    check("V0 on an official list becomes V1, saying why", level == "V1" and "চর বিজয়" in reason)
    for start in ("V1", "V2", "V3", bg.UNKNOWN):
        check(f"{start} is left alone", bg.raise_with_official_list(start, "r", "x (y)")[0] == start)
    check("no listing, no change", bg.raise_with_official_list("V0", "r", None) == ("V0", "r"))
    gazetteer = pd.read_csv(DATA / "phase4_gazetteer.csv")
    linked = set(pd.read_csv(DATA / "official_links.csv").query("traveller_kind == 'entity'")["traveller_id"])
    v0_listed = gazetteer[(gazetteer["visibility"] == "V0") & gazetteer["entity_id"].isin(linked)]
    check("no place on an official list is still called V0", v0_listed.empty, str(v0_listed["name"].tolist()))
    chor = gazetteer[gazetteer["name"] == "Chor Bijoy"]
    check("Chor Bijoy, on Patuakhali's list, is V1",
          not chor.empty and chor["visibility"].iloc[0] == "V1", str(chor["visibility"].tolist()))


def main() -> None:
    print("Official district lists tests\n")
    test_parsing()
    test_scrape_outputs()
    test_matching()
    test_real_matches()
    test_visibility()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for f in FAILED:
            print(f"  - {f}")
        sys.exit(1)
    print("All official list tests passed.")


if __name__ == "__main__":
    main()
