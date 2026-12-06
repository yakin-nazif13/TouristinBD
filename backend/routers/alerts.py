"""What is happening there now: news from the last 7 days, and travellers' own problem reports.

    GET  /api/alerts?place=Sajek Valley     news + traveller reports for one place
    GET  /api/alerts/watch                  every popular place and the Hill Tracts, warnings first
    GET  /api/news/latest                   the Latest news page: every story from the last days, country-wide
    POST /api/problem-reports               a traveller reports a road block, closure, danger, scam ...

News comes from Google News RSS: free, no key, nothing for an owner to set up.
A headline is a **warning** when it carries a disruption word (blockade, closed,
landslide, অবরোধ, বন্ধ, ধস ...); otherwise it is just recent news. If a place has
nothing in the window, the newest older item is returned with its date, marked
`older_than_window`, so the page never shows an empty box without saying why.

Traveller reports are published straight away (no person approves them; that was
the decision), cleaned the same way visitor reviews are, and shown only as a
warning with its date. A report older than the window stops showing.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request

from backend import db, supabase_store
from backend.routers.tiers import all_places, find_place, rules
from backend.submissions import RateLimiter, clean_text

router = APIRouter(prefix="/api", tags=["alerts"])

REPORTS_DIR = db.DATA_DIR / "problem_reports"
CACHE_SECONDS = 3600
ERROR_RETRY_SECONDS = 300
TIMEOUT = 8
USER_AGENT = "Mozilla/5.0 (compatible; TouristinBD/1.0)"
FEEDS = {"en": "hl=en-BD&gl=BD&ceid=BD:en", "bn": "hl=bn&gl=BD&ceid=BD:bn"}
BANGLA_NAMES = {"Rangamati": "রাঙ্গামাটি", "Khagrachhari": "খাগড়াছড়ি", "Bandarban": "বান্দরবান",
                "Sajek Valley": "সাজেক", "Cox's Bazar": "কক্সবাজার", "Saint Martin": "সেন্টমার্টিন",
                "Kuakata": "কুয়াকাটা", "Sylhet": "সিলেট", "Sreemangal": "শ্রীমঙ্গল", "Sundarbans": "সুন্দরবন"}
# A headline is a travel warning by these rules (2026-12-04, after a week of real headlines in which
# 82 of 139 were flagged by any alarming word: anti-terror rallies, a stranded whale shark, a mall
# fire, a stampede at a religious gathering, "demand to close a power plant", "ban lifted"):
#   * a STRONG word, about travel itself being disrupted (blockade, landslide, gunfight, closed), or
#   * a WEAK word (killed, missing, attack, fire) that is about tourists or about armed security
#     trouble (army, BGB, KNF, the Hill Tracts),
#   * and never a headline that is about a rally, a demand, prevention, reopening or wildlife.
# Bangla words must start a word: বন্ধ (closed) is also inside মানববন্ধন (human chain) and
# প্রতিবন্ধী (disabled). Endings (বন্ধে, ধসে) are allowed.
_BN = r"(?<![ঀ-৿])"
STRONG = re.compile(
    r"\b(blockade\w*|blocked|closed|closure|shut|suspend\w*|landslides?|floods?|flooding|curfew|section 144|"
    r"hartal|cyclone|signal (?:no\.? ?)?\d+|evacuat\w*|gunfights?|gunfire|kidnap\w*|abduct\w*|insurgen\w*|"
    r"derail\w*|sabotage|(?:tourists?|visitors?) (?:stranded|trapped))\b|"
    rf"{_BN}(?:অবরোধ|বন্ধ|ধস|বন্যা|কারফিউ|১৪৪ ধারা|হরতাল|ধর্মঘট|নিষেধাজ্ঞা|অপহরণ|ঘূর্ণিঝড়|সংকেত|গোলাগুলি|"
    r"গুলিবিনিময়|অস্থির|নাশকতা|লাইনচ্যুত|পর্যটক\S* আটকা)",
    re.IGNORECASE,
)
WEAK = re.compile(
    r"\b(strike|ban(?:ned)?|clash\w*|violence|attack\w*|accident|drown\w*|warning|restrict\w*|stranded|"
    r"unrest|tension|killed|dead|death|body|missing|terror\w*|shoot\w*|gunshots?|fire|blaze)\b|"
    rf"{_BN}(?:সংঘর্ষ|হামলা|দুর্ঘটনা|ডুবে|আটকা|উত্তেজনা|সতর্ক|নিহত|নিখোঁজ|নিখোজ|মরদেহ|লাশ|সন্ত্রাস|গুলি|"
    r"আগুন|অগ্নি)",
    re.IGNORECASE,
)
ABOUT_TRAVELLERS = re.compile(r"\b(tourists?|visitors?|travell?ers?|holidaymakers?)\b|পর্যটক|ভ্রমণ", re.IGNORECASE)
ABOUT_SECURITY = re.compile(
    r"\b(army|soldiers?|bgb|knf|updf|jss|armed|militants?|hill tracts|cht)\b|"
    r"সেনা|বিজিবি|কেএনএফ|ইউপিডিএফ|জেএসএস|সশস্ত্র|সন্ত্রাসী|পাহাড়ে|পার্বত্য",
    re.IGNORECASE,
)
NOT_A_WARNING = re.compile(
    r"\b(rall(?:y|ies)|human chain|seminar|discussion|demands?|condemn\w*|awareness|drill|anti-\w+|"
    r"lift(?:s|ed)?|reopen\w*|resum\w*|prevent\w*|whales?|sharks?|deer|elephants?|dolphins?|turtles?)\b|"
    r"বিরোধী|সমাবেশ|র[‌‍]?্যালি|মানববন্ধন|আলোচনা সভা|সেমিনার|দাবি|নিন্দা|মহড়া|সচেতন|রোধে|প্রতিরোধে|"
    r"তুলে নি|তুলে দে|আবার চালু|খুলে দেওয়া|খুলছে|তিমি|হাঙ|হরিণ|হাতি|ডলফিন|কচ্ছপ|শূকর",
    re.IGNORECASE,
)
# Any word that might signal trouble; kept for callers that only need "is this alarming at all?".
DISRUPTION = re.compile(f"(?:{STRONG.pattern})|(?:{WEAK.pattern})", re.IGNORECASE)


def is_warning(title: str) -> bool:
    """Is this headline a travel warning? See the rules above."""
    if not title or NOT_A_WARNING.search(title):
        return False
    if STRONG.search(title):
        return True
    return bool(WEAK.search(title) and (ABOUT_TRAVELLERS.search(title) or ABOUT_SECURITY.search(title)))
PROBLEM_KINDS = {"road_blocked", "closed", "unsafe", "weather", "scam_or_overcharge", "crowded", "other"}

_cache: dict[str, tuple[float, list[dict]]] = {}
_lock = threading.Lock()


def _fetch(query: str, lang: str) -> list[dict]:
    key = f"{lang}:{query}"
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&{FEEDS[lang]}"
    items: list[dict] = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            root = ET.fromstring(resp.read())
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            try:
                when = parsedate_to_datetime(it.findtext("pubDate") or "")
            except (TypeError, ValueError):
                continue
            source = it.find("source")
            items.append({
                "title": title, "link": it.findtext("link"), "published": when.astimezone(timezone.utc).isoformat(),
                "outlet": source.text if source is not None else None, "language": lang,
                "warning": is_warning(title),
            })
    except Exception as exc:  # noqa: BLE001 - the page must still load when news is unreachable
        failed = [{"error": f"news unavailable right now ({type(exc).__name__})"}]
        with _lock:  # remember the failure briefly, so an offline page does not wait on every request
            _cache[key] = (time.time() - CACHE_SECONDS + ERROR_RETRY_SECONDS, failed)
        return failed
    with _lock:
        _cache[key] = (time.time(), items)
    return items


_STORY_STOP = {"from", "with", "after", "the", "and", "for", "থেকে", "পর", "সঙ্গে", "সাথে"}
SAME_STORY = 0.5  # share of the shorter headline's word stems the two headlines share


def _stems(title: str, drop: set[str]) -> set[str]:
    """First four letters of each word, so Bangla endings (হোটেলে, হোটেলকক্ষ) still match."""
    text = title.rsplit(" - ", 1)[0].lower()
    return {w[:4] for w in re.findall(r"[a-z0-9ঀ-৿]+", text) if len(w) > 2 and w not in _STORY_STOP} - drop


def _one_per_story(items: list[dict], place_words: str) -> list[dict]:
    """Twelve outlets reporting one incident is one warning: keep the newest headline of each story
    and say how many other outlets carried it. The place's own name does not count as shared."""
    drop = {w[:4] for w in re.findall(r"[a-z0-9ঀ-৿]+", place_words.lower())}
    stories: list[tuple[set[str], dict]] = []
    for it in items:
        s = _stems(it["title"], drop)
        for stems, kept in stories:
            if s and stems and kept["warning"] == it["warning"] \
                    and len(s & stems) / min(len(s), len(stems)) >= SAME_STORY:
                kept["also_reported_by"] += 1
                if it.get("outlet") and it["outlet"] not in kept["outlets"]:
                    kept["outlets"].append(it["outlet"])
                break
        else:
            stories.append((s, {**it, "also_reported_by": 0, "outlets": [it["outlet"]] if it.get("outlet") else []}))
    return [kept for _, kept in stories]


def news_for(name: str, district: str | None, days: int, own_name_only: bool = False) -> dict:
    """News for a place. `own_name_only`: search the place's own name, not its town's Bangla name,
    so a crime in a Kuakata hotel is not pinned on "Sunset Point Kuakata"."""
    queries = [(f'"{name}"', "en")]
    bangla = BANGLA_NAMES.get(name) or (None if own_name_only else next(
        (v for k, v in BANGLA_NAMES.items() if k.casefold() in name.casefold()), None))
    if bangla:
        queries.append((bangla, "bn"))
    errors, seen, items = [], set(), []
    for q, lang in queries:
        for it in _fetch(q, lang):
            if "error" in it:
                errors.append(it["error"])
                continue
            if it["title"] in seen:
                continue
            seen.add(it["title"])
            items.append(it)
    items.sort(key=lambda i: i["published"], reverse=True)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    recent = _one_per_story([i for i in items if datetime.fromisoformat(i["published"]) >= since],
                            f"{name} {bangla or ''}")
    latest_older = None if recent or not items else {**items[0], "older_than_window": True}
    recent.sort(key=lambda i: not i["warning"])  # warnings first; newest first within each (stable sort)
    return {"window_days": days, "items": recent[:15], "latest_older": latest_older,
            "warnings": sum(i["warning"] for i in recent), "errors": sorted(set(errors))}


# --------------------------------------------------------------------------- traveller reports

def _when(r: dict) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(r.get("reported_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _file_reports() -> list[dict]:
    out = []
    if REPORTS_DIR.exists():
        for path in sorted(REPORTS_DIR.glob("*.jsonl"), reverse=True):
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return out


_last_upload = {"at": 0.0}


def _move_file_reports_to_supabase() -> None:
    """Reports kept in the file while Supabase was not set up or not reachable go to Supabase as soon as it
    is, at most once a minute, so a restart of the free host cannot erase them."""
    if not supabase_store.configured() or not REPORTS_DIR.exists() or time.time() - _last_upload["at"] < 60:
        return
    _last_upload["at"] = time.time()
    with _lock:
        supabase_store.upload_file_reports(REPORTS_DIR)


def _reports(place: str | None, days: int) -> list[dict]:
    """Traveller reports from the last `days` days: from Supabase when it is set up (permanent), plus
    any kept in this server's own file (before Supabase was set up, or while it could not be reached)."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    _move_file_reports_to_supabase()
    rows = (supabase_store.recent_reports(since.isoformat(), days) or []) + _file_reports()
    out, seen = [], set()
    for r in rows:
        when = _when(r)
        if when is None or when < since or r.get("id") in seen:
            continue
        if place and str(r.get("place", "")).casefold() != place.casefold():
            continue
        seen.add(r.get("id"))
        out.append(r)
    return sorted(out, key=_when, reverse=True)


def _report_limit() -> int:
    try:
        return max(1, int(os.environ.get("TOURISTINBD_REPORT_LIMIT", "10")))
    except ValueError:
        return 10


# Reports are published without a person approving them, so one visitor may send at most this many an hour.
# Same in-memory brake as visitor reviews: the address is never written anywhere.
report_limiter = RateLimiter(limit=_report_limit())


@router.post("/problem-reports")
def report_problem(request: Request, payload: dict = Body(...), conn=Depends(db.get_conn)) -> dict:
    """A traveller tells others what is wrong right now. Shown as a dated warning on the place."""
    if not report_limiter.allow(request.client.host if request.client else "unknown"):
        raise HTTPException(status_code=429, detail="You have sent several warnings already. Please try again later.")
    place = find_place(conn, str(payload.get("place") or ""))
    kind = str(payload.get("kind") or "other")
    if kind not in PROBLEM_KINDS:
        raise HTTPException(status_code=422, detail=f"kind must be one of {sorted(PROBLEM_KINDS)}")
    text = clean_text(payload.get("text"))
    if not 5 <= len(text) <= 500:
        raise HTTPException(status_code=422, detail="describe the problem in 5 to 500 characters")
    if re.search(r"https?://|www\.", text, re.IGNORECASE):
        raise HTTPException(status_code=422, detail="links are not allowed")
    now = datetime.now(timezone.utc)
    report = {"id": uuid.uuid4().hex[:12], "place": place["name"], "tier": place["tier"], "kind": kind,
              "text": text, "reported_at": now.isoformat(), "source": "traveller report"}
    if not supabase_store.save_report(report):   # not set up, or not reachable: keep it here instead
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        with (REPORTS_DIR / f"{now:%Y-%m}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(report, ensure_ascii=False) + "\n")
    return {"saved": True, "report": report}


# --------------------------------------------------------------------------- endpoints

@router.get("/alerts")
def place_alerts(
    place: str = Query(...),
    days: int = Query(7, ge=1, le=30),
    conn=Depends(db.get_conn),
) -> dict:
    p = find_place(conn, place)
    return {"place": p["name"], "tier": p["tier"], "district": p.get("district"),
            "news": news_for(p["name"], p.get("district"), days),
            "traveller_reports": _reports(p["name"], days)}


@router.get("/alerts/watch")
def watch(days: int = Query(7, ge=1, le=30), conn=Depends(db.get_conn)) -> dict:
    """Warnings for every popular place and the always-watched districts (the Hill Tracts)."""
    r = rules()
    targets = [(p["name"], p.get("district")) for p in all_places(conn) if p["tier"] == r["seven_day_news_for"]]
    targets += [(d, d) for d in r.get("always_watch_news_districts", [])]
    out = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        all_news = list(pool.map(lambda t: news_for(t[0], t[1], days), targets))
    for (name, district), news in zip(targets, all_news):
        reports = _reports(name, days)
        if news["warnings"] or reports:
            out.append({"place": name, "district": district, "warnings": news["warnings"],
                        "headlines": [i for i in news["items"] if i["warning"]][:5], "traveller_reports": reports})
    out.sort(key=lambda o: (-(o["warnings"] + len(o["traveller_reports"])), o["place"]))
    return {"window_days": days, "places_watched": len(targets), "places_with_warnings": len(out), "alerts": out}


@router.get("/news/latest")
def latest_news(
    days: int = Query(7, ge=1, le=30),
    max_places: int = Query(200, ge=0, le=500, description="cap on places searched (tests use a small one)"),
    conn=Depends(db.get_conn),
) -> dict:
    """The Latest news page: news about every popular place (searched by its own name, so a story about
    the town is not pinned on one beach) and the always-watched districts, one entry per story across
    places (a story naming three places is listed once, with all three), newest first; plus every
    traveller report in the window."""
    r = rules()
    targets = [(p["name"], p.get("district"), True) for p in all_places(conn) if p["tier"] == r["seven_day_news_for"]]
    targets = targets[:max_places]
    targets += [(d, d, False) for d in r.get("always_watch_news_districts", [])]
    with ThreadPoolExecutor(max_workers=8) as pool:
        all_news = list(pool.map(lambda t: news_for(t[0], t[1], days, own_name_only=t[2]), targets))
    errors, by_title, stories = set(), {}, []
    for (name, _district, _own), news in zip(targets, all_news):
        errors.update(news["errors"])
        for it in news["items"]:
            key = it["title"].rsplit(" - ", 1)[0].casefold()
            if key in by_title:
                if name not in by_title[key]["places"]:
                    by_title[key]["places"].append(name)
                continue
            story = {**it, "places": [name]}
            by_title[key] = story
            stories.append(story)
    merged = _one_per_story(sorted(stories, key=lambda i: i["published"], reverse=True), "")
    # _one_per_story keeps the first (newest) of each story; fold the other headlines' places into it
    for kept in merged:
        kept["places"] = list(dict.fromkeys(kept["places"]))
    for s in stories:
        for kept in merged:
            if s is not kept and s["title"] != kept["title"] and s["warning"] == kept["warning"]:
                a, b = _stems(s["title"], set()), _stems(kept["title"], set())
                if a and b and len(a & b) / min(len(a), len(b)) >= SAME_STORY:
                    kept["places"] = list(dict.fromkeys(kept["places"] + s["places"]))
                    break
    reports = _reports(None, days)
    return {"window_days": days, "places_searched": len(targets), "stories": merged[:60],
            "warnings": sum(1 for s in merged if s["warning"]), "traveller_reports": reports,
            "errors": sorted(errors)}
