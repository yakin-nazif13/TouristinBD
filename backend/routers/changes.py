"""What changed at a place over time, read from dated reviews.

    GET /api/changes?name=Lala Khal Zero Point

Three things a traveller cannot get from a static guide:

1. **Prices by year.** Every sentence in a (non-copied) review that names an amount in taka is
   sorted into what it is a price for (entry ticket, boat, getting around, room, food) by the
   words around it, and the amounts are summarised per year (median, how many reports). When two
   or more years have reports, the page says whether reported prices rose or fell.
2. **"It may have changed".** Sentences from the last 18 months that say something closed, stopped,
   is gone or is being rebuilt, plus travellers' own "closed" reports from this site. These sit
   above older advice, so an old recommendation is never shown as if it were current.
3. **Rating by year.** The average review rating per year (years with at least 5 reviews), so a
   place that got worse (or better) shows it.

Everything is a quote with its date and a link to the review. Nothing is predicted: if there are
too few reports, the page says so. The same rules read 2030's reviews the same way.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone
from statistics import median

from fastapi import APIRouter, Depends, Query

from backend import db
from backend.routers.alerts import NOT_A_WARNING, _reports
from backend.routers.tiers import copied_review_ids, find_place

router = APIRouter(prefix="/api", tags=["changes"])

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
AMOUNT = re.compile(
    r"(?:৳|tk\.?|taka|bdt|টাকা)\s*([0-9০-৯][0-9০-৯,]*)|"
    r"([0-9০-৯][0-9০-৯,]*)\s*(?:-\s*[0-9০-৯][0-9০-৯,]*\s*)?(?:৳|/-|tk\b|taka|bdt|টাকা|টাকায়|টাকার)",
    re.IGNORECASE,
)
# What a price is for, judged by the words in its sentence. First match wins, in this order.
# A reported amount outside these bounds is about something else ("50% off", a whole tour package).
PLAUSIBLE = {"entry ticket": (10, 3000), "boat": (20, 30000), "room for a night": (300, 60000),
             "getting around": (10, 20000), "food": (10, 5000)}
MIN_REPORTS_FOR_TREND = 2  # a year counts toward a trend only with at least this many reports
PRICE_FOR = [
    ("entry ticket", re.compile(r"ticket|entry|entrance|\bfee\b|টিকিট|টিকেট|প্রবেশ|ফি\b", re.IGNORECASE)),
    ("boat", re.compile(r"boat|trawler|speed ?boat|নৌকা|ট্রলার|স্পিড ?বোট|বোট", re.IGNORECASE)),
    ("room for a night", re.compile(r"\broom|hotel|resort|cottage|per night|a night|রুম|হোটেল|রিসোর্ট|কটেজ|রাত", re.IGNORECASE)),
    ("getting around", re.compile(r"\bcng\b|auto|rickshaw|\bbus\b|jeep|chander|bike|microbus|fare|"
                                  r"সিএনজি|অটো|রিকশা|বাস|জিপ|চান্দের|চাঁদের|বাইক|ভাড়া|ভাড়া", re.IGNORECASE)),
    ("food", re.compile(r"food|meal|lunch|dinner|breakfast|plate|biryani|tea\b|coffee|coconut|"
                        r"খাবার|প্লেট|বিরিয়ানি|চা\b|ভাত|ডাব|নাস্তা", re.IGNORECASE)),
]
# Something there stopped, closed, is gone or is being rebuilt.
CHANGED = re.compile(
    r"\b(closed|shut down|shut|no longer|not anymore|any ?more|demolish\w*|under construction|renovat\w*|"
    r"stopped|discontinued|not available now|was removed|gone now|banned)\b|"
    r"বন্ধ হয়ে|বন্ধ আছে|বন্ধ রয়েছে|বন্ধ রাখা|এখন আর|আর নেই|এখন নেই|ভেঙে ফেলা|সংস্কার|নিষিদ্ধ|চালু নেই",
    re.IGNORECASE,
)
# "Smoking should be banned" is a wish, not a change.
WISH = re.compile(r"\b(should|must|ought|hope|wish|need to|needs to)\b|উচিত|দরকার|চাই", re.IGNORECASE)
SENTENCE = re.compile(r"(?<=[.!?।])\s+|\n+")
MIN_PRICE, MAX_PRICE = 5, 200_000
RECENT_DAYS = 548          # about 18 months
MIN_REVIEWS_PER_YEAR = 5   # for the rating line


def _amount(sentence: str) -> int | None:
    m = AMOUNT.search(sentence)
    if not m:
        return None
    raw = (m.group(1) or m.group(2) or "").translate(_BN_DIGITS).replace(",", "")
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if MIN_PRICE <= value <= MAX_PRICE else None


def _price_for(sentence: str) -> str | None:
    return next((label for label, rx in PRICE_FOR if rx.search(sentence)), None)


def _sentences(text: str, must_name: str | None = None) -> list[str]:
    """Sentences of a review; with `must_name`, only those that name the place (for a place known
    only from other places' reviews, so it does not inherit its host's prices)."""
    out = [s.strip() for s in SENTENCE.split(text or "") if 12 <= len(s.strip()) <= 300]
    return [s for s in out if must_name.casefold() in s.casefold()] if must_name else out


def price_history(rows: list[dict], must_name: str | None = None) -> list[dict]:
    """Per kind of price: one entry per year (median, count, newest quote), oldest year first."""
    found: dict[str, dict[str, list[dict]]] = {}
    for r in rows:
        year = str(r["review_date"] or "")[:4]
        if not year.isdigit():
            continue
        for sentence in _sentences(r["text"], must_name):
            amount = _amount(sentence)
            label = _price_for(sentence) if amount else None
            if label and PLAUSIBLE[label][0] <= amount <= PLAUSIBLE[label][1]:
                found.setdefault(label, {}).setdefault(year, []).append(
                    {"amount": amount, "text": sentence, "review_id": r["review_id"], "date": r["review_date"]})
                break  # one price per review per place: a long review should not count five times
    out = []
    for label, years in found.items():
        by_year = []
        for year in sorted(years):
            items = sorted(years[year], key=lambda i: i["date"] or "", reverse=True)
            by_year.append({"year": int(year), "median_taka": int(median(i["amount"] for i in items)),
                            "reports": len(items), "example": items[0]})
        entry = {"for": label, "by_year": by_year, "reports": sum(y["reports"] for y in by_year), "trend": None}
        solid = [y for y in by_year if y["reports"] >= MIN_REPORTS_FOR_TREND]
        if len(solid) >= 2:
            first, last = solid[0], solid[-1]
            change = (last["median_taka"] - first["median_taka"]) / first["median_taka"]
            direction = "rose" if change > 0.1 else "fell" if change < -0.1 else "stayed about the same"
            entry["trend"] = {"direction": direction, "from_year": first["year"], "from_taka": first["median_taka"],
                              "to_year": last["year"], "to_taka": last["median_taka"], "change": round(change, 3)}
        out.append(entry)
    out.sort(key=lambda e: -e["reports"])
    return out


def recent_changes(rows: list[dict], since: str, must_name: str | None = None) -> list[dict]:
    """Sentences from recent reviews saying something closed, stopped or is gone, newest first."""
    out, seen = [], set()
    for r in sorted(rows, key=lambda r: r["review_date"] or "", reverse=True):
        if (r["review_date"] or "") < since:
            break
        for sentence in _sentences(r["text"], must_name):
            if CHANGED.search(sentence) and not NOT_A_WARNING.search(sentence) and not WISH.search(sentence):
                key = sentence.casefold()
                if key not in seen:
                    seen.add(key)
                    out.append({"text": sentence, "review_id": r["review_id"], "date": r["review_date"],
                                "source": "traveller review"})
                break
    return out[:6]


@router.get("/changes")
def place_changes(
    name: str = Query(..., description="Place name, as in /api/tiers"),
    conn: sqlite3.Connection = Depends(db.get_conn),
) -> dict:
    place = find_place(conn, name)
    copied = copied_review_ids(conn)
    sql = ("SELECT r.review_id, r.review_date, r.review_rating, p.place_name AS host, "
           "COALESCE(r.review_text_original, r.review_text_clean) AS text FROM reviews r "
           "JOIN places p ON p.place_id = r.place_id WHERE ")
    nearby = place["kind"] != "reviewed_place"
    if nearby:
        # A place known only from other places' reviews: read the sentences, in any review, that name it.
        # Their ratings are the other places' ratings, so no rating line is shown for it.
        rows = db.rows(conn, sql + "(r.review_text_original LIKE ? OR r.review_text_clean LIKE ?)",
                       [f"%{place['name']}%"] * 2)
    else:
        rows = db.rows(conn, sql + "p.place_name = ?", [place["name"]])
    rows = [r for r in rows if r["review_id"] not in copied]
    must_name = place["name"] if nearby else None
    hosts = sorted({r["host"] for r in rows if r["host"] != place["name"]})

    since = (datetime.now(timezone.utc) - timedelta(days=RECENT_DAYS)).date().isoformat()
    changed = recent_changes(rows, since, must_name)
    changed = [{"text": f"{r['kind'].replace('_', ' ')}: {r['text']}", "date": r["reported_at"][:10],
                "review_id": None, "source": "traveller report"}
               for r in _reports(place["name"], RECENT_DAYS) if r["kind"] in ("closed", "road_blocked")] + changed

    ratings: dict[str, list[float]] = {}
    for r in ([] if nearby else rows):
        if r["review_rating"] and str(r["review_date"] or "")[:4].isdigit():
            ratings.setdefault(str(r["review_date"])[:4], []).append(float(r["review_rating"]))
    rating_by_year = [{"year": int(y), "avg_rating": round(sum(v) / len(v), 2), "reviews": len(v)}
                      for y, v in sorted(ratings.items()) if len(v) >= MIN_REVIEWS_PER_YEAR]
    rating_trend = None
    if len(rating_by_year) >= 2:
        a, b = rating_by_year[0], rating_by_year[-1]
        diff = round(b["avg_rating"] - a["avg_rating"], 2)
        rating_trend = {"from_year": a["year"], "from": a["avg_rating"], "to_year": b["year"], "to": b["avg_rating"],
                        "direction": "rose" if diff >= 0.2 else "fell" if diff <= -0.2 else "stayed about the same"}

    return {
        "place": place["name"],
        "read_from": hosts[:5] if nearby else [place["name"]],
        "read_from_nearby": nearby,
        "reviews_read": len(rows),
        "recent_changes": changed,
        "recent_since": since,
        "prices": price_history(rows, must_name),
        "rating_by_year": rating_by_year,
        "rating_trend": rating_trend,
        "note": "Read from dated traveller reviews. Prices are what reviewers wrote; one report may be for a "
                "different ticket or season, so a trend needs several reports to mean much.",
    }
