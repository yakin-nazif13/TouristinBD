"""
Traveller comments (and optionally transcripts) from YouTube videos about the
listed places, through the official YouTube Data API.

    .venv/bin/python scripts/collect_youtube.py --estimate   # quota a run would use
    .venv/bin/python scripts/collect_youtube.py              # collect (needs YOUTUBE_API_KEY)

The API is free within a daily quota (10,000 units). A search costs 100 units and
a page of comments 1, so each run searches a rotating set of places
(`youtube_places_per_run`, default 20 = about 2,100 units) and the next run
continues where this one stopped. After the first search of a place, only
videos published since then are asked for.

Comments: kept as written (Bangla and Banglish stay Bangla and Banglish), at
least 40 characters, no links, and never the channel owner's own comments.

Transcripts (off unless `youtube_transcripts` is on): YouTube often refuses
transcript requests from cloud servers, and Bangla auto-captions are rough, so
they are optional. A transcript is cut into the passages that name a listed
place (from the reviewed English and Bangla name lists, no AI), and only those
passages are kept, each filed under the place it names.

Every export goes through add_reviews.py: integrity-checked, can be held, can be undone.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collection as col  # noqa: E402
from run_pipeline import load_settings  # noqa: E402

API = "https://www.googleapis.com/youtube/v3"
SEARCH_UNITS, PAGE_UNITS = 100, 1
VIDEOS_PER_PLACE = 5
MIN_COMMENT_CHARS = 40
LINK = re.compile(r"https?://|www\.", re.IGNORECASE)


class YouTubeError(RuntimeError):
    pass


def _get(path: str, params: dict) -> dict:
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise YouTubeError("No YouTube key: paste one in the admin panel under API keys.")
    request = urllib.request.Request(f"{API}/{path}?{urllib.parse.urlencode(params)}",
                                     headers={"X-goog-api-key": key, "User-Agent": "touristinbd-collector"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            raise YouTubeError("YouTube refused: the daily quota is used up or comments are off for a video.") from None
        raise YouTubeError(f"YouTube said no (error {exc.code}).") from None
    except urllib.error.URLError:
        raise YouTubeError("Cannot reach YouTube right now.") from None


def places_for_run(settings: dict, state: dict) -> list[dict]:
    places = pd.read_csv(col.DATA_DIR / "place_names.csv")
    districts = {d.strip().lower() for d in settings.get("districts") or [] if d.strip()}
    if districts:
        places = places[places["district"].str.lower().isin(districts)]
    places = places.to_dict("records")
    if not places:
        return []
    n = min(int(settings.get("youtube_places_per_run", 20)), len(places))
    start = int(col.source_state(state, "youtube").get("next_index", 0)) % len(places)
    return [places[(start + i) % len(places)] for i in range(n)]


def estimate(settings: dict, state: dict) -> dict:
    n = len(places_for_run(settings, state))
    units = n * (SEARCH_UNITS + VIDEOS_PER_PLACE * PAGE_UNITS)
    return {"places": n, "quota_units": units, "daily_quota": 10000, "usd": 0.0,
            "transcripts": bool(settings.get("youtube_transcripts"))}


def search_videos(place: dict, since: str | None) -> list[dict]:
    params = {"part": "snippet", "q": f"{place['canonical_name']} ভ্রমণ", "type": "video",
              "maxResults": VIDEOS_PER_PLACE, "regionCode": "BD", "relevanceLanguage": "bn", "order": "relevance"}
    if since:
        params["publishedAfter"] = since
    body = _get("search", params)
    return [{"video_id": i["id"]["videoId"], "channel_id": i["snippet"].get("channelId"),
             "title": i["snippet"].get("title")} for i in body.get("items", []) if i.get("id", {}).get("videoId")]


def comment_rows(video: dict, place_name: str) -> list[dict]:
    try:
        body = _get("commentThreads", {"part": "snippet", "videoId": video["video_id"], "maxResults": 100,
                                       "textFormat": "plainText", "order": "relevance"})
    except YouTubeError:
        return []  # comments turned off for this video
    rows = []
    for thread in body.get("items", []):
        top = thread["snippet"]["topLevelComment"]
        s = top["snippet"]
        text = (s.get("textOriginal") or s.get("textDisplay") or "").strip()
        if len(text) < MIN_COMMENT_CHARS or LINK.search(text):
            continue
        if (s.get("authorChannelId") or {}).get("value") == video["channel_id"]:
            continue  # the vlogger answering, not a traveller
        rows.append({"reviewId": f"yt:{top['id']}", "title": place_name, "text": text, "textTranslated": "",
                     "publishedAtDate": s.get("publishedAt"), "likesCount": s.get("likeCount"),
                     "url": f"https://www.youtube.com/watch?v={video['video_id']}&lc={top['id']}",
                     "source_type": "youtube"})
    return rows


def name_patterns() -> list[tuple[str, re.Pattern]]:
    """Every reviewed spelling of every listed place, English and Bangla, longest first."""
    from gem_schema import term_pattern

    names: dict[str, str] = {}
    for row in pd.read_csv(col.DATA_DIR / "place_names.csv").itertuples():
        names[str(row.canonical_name)] = row.canonical_name
        for alias in str(row.aliases or "").split("|"):
            if alias.strip() and alias != "nan":
                names[alias.strip()] = row.canonical_name
    bn = col.DATA_DIR / "place_names_bn.csv"
    if bn.exists():
        frame = pd.read_csv(bn)
        canonical = {n.lower(): n for n in names.values()}
        for row in frame[frame["decision"] == "accept"].itertuples():
            target = canonical.get(str(row.place).lower())
            if target:
                names[str(row.bangla)] = target
    return [(target, term_pattern(spelling)) for spelling, target in sorted(names.items(), key=lambda kv: -len(kv[0]))]


def transcript_rows(video: dict, patterns) -> list[dict]:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return []
    try:
        api = YouTubeTranscriptApi()
        fetched = api.fetch(video["video_id"], languages=["bn", "en"]) if hasattr(api, "fetch") else \
            YouTubeTranscriptApi.get_transcript(video["video_id"], languages=["bn", "en"])
        lines = [getattr(s, "text", None) or s.get("text", "") for s in fetched]
    except Exception:
        return []  # refused from this server, or no captions: skip quietly
    rows, used = [], set()
    for i, line in enumerate(lines):
        for target, pattern in patterns:
            if pattern.search(line) and i not in used:
                window = range(max(0, i - 2), min(len(lines), i + 3))
                used.update(window)
                passage = " ".join(lines[j].strip() for j in window).strip()
                if len(passage) >= MIN_COMMENT_CHARS:
                    rows.append({"reviewId": f"ytt:{video['video_id']}:{i}", "title": target, "text": passage,
                                 "textTranslated": "", "url": f"https://www.youtube.com/watch?v={video['video_id']}",
                                 "source_type": "youtube"})
                break
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--estimate", action="store_true")
    args = parser.parse_args()
    settings, state = load_settings(), col.load_state()
    if not settings.get("sources", {}).get("youtube"):
        print("YouTube collection is switched off in the admin panel.")
        return 0
    if args.estimate:
        print(json.dumps(estimate(settings, state), indent=2))
        return 0

    yt = col.source_state(state, "youtube")
    before = json.loads(json.dumps(yt))   # to put the rotation back if the import fails
    searched = yt.setdefault("searched", {})
    patterns = name_patterns() if settings.get("youtube_transcripts") else None
    rows: list[dict] = []
    places = places_for_run(settings, state)
    try:
        for place in places:
            name = place["canonical_name"]
            videos = search_videos(place, searched.get(name))
            searched[name] = col.now_iso()
            for video in videos:
                rows += comment_rows(video, name)
                if patterns:
                    rows += transcript_rows(video, patterns)
            yt["next_index"] = int(yt.get("next_index", 0)) + 1
    except YouTubeError as exc:
        print(f"Stopped early: {exc}")
    yt["last_run"] = col.now_iso()
    col.save_state(state)
    print(f"YouTube: {len(rows)} comments and passages from {len(places)} places")
    if not rows:
        return 0
    col.COLLECTED_DIR.mkdir(parents=True, exist_ok=True)
    stamp = col.now_iso()[:10].replace("-", "")
    export = col.COLLECTED_DIR / f"youtube_{stamp}.csv"
    pd.DataFrame(rows).drop_duplicates("reviewId").to_csv(export, index=False, encoding="utf-8")
    outcome = col.import_batch(export, "youtube", f"yt_{stamp}")
    print("  " + outcome)
    if outcome in ("failed", "rejected"):
        # Put the place rotation back, so these places are searched again next run, not weeks later.
        yt.clear()
        yt.update(before, last_run=col.now_iso())
        col.save_state(state)
        col.warn("YouTube", f"{len(rows)} comments were collected but the import {outcome}, so none were added; "
                 "these places will be searched again next run. The reason is in this step's log.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
