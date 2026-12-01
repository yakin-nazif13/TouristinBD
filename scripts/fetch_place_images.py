"""
Find a free, credited photo for each place, for the home page's board.

For every place in data/place_names.csv this looks the name up on Wikidata,
keeps a match only when it is in Bangladesh (P17 = Q902) and its coordinates
sit within MAX_KM of ours, takes its image (P18), and asks Wikimedia Commons
for a small thumbnail and the file's author and licence. A photo is kept only
when the licence is free (CC0, public domain, CC BY, CC BY-SA) and the
thumbnail URL answers. Nothing is guessed: a place with no confident match
simply gets no photo.

It also collects a small gallery per place for the page's carousels: other free
photos in the place's Commons category (Wikidata P373) and, for places Wikidata
has no image for, Commons photos geotagged within GEO_RADIUS_M of the place whose
title names it. Foods get one photo from a Wikidata item described as a food or dish.

Writes frontend/place-images.json, which the page loads as static data:

    {"generated_at": ..., "images": {"Sajek Valley": {"thumb": ..., "page": ...,
     "author": ..., "licence": ..., "licence_url": ..., "qid": ..., "file": ...,
     "gallery": [{same fields}, ...]}}, "foods": {"Fuchka": {...}}}

    SSL_CERT_FILE=$(.venv/bin/python -c "import certifi;print(certifi.where())") \\
        .venv/bin/python scripts/fetch_place_images.py
"""

from __future__ import annotations

import html
import json
import math
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
PLACES = REPO_ROOT / "data" / "place_names.csv"
OUT = REPO_ROOT / "frontend" / "place-images.json"

USER_AGENT = "TouristinBD/1.0 (university research project; place photos with credits)"
THUMB_WIDTH = 480          # served at ~240-320 CSS px, sharp on 2x phone screens
MAX_KM = 25                # a Wikidata item further than this from our place is a different place
GALLERY = 6                # photos per place for the carousel
GEO_RADIUS_M = 3000        # geotagged-photo fallback: this close, and the title must name the place
ENTITIES = REPO_ROOT / "data" / "phase4_entities.csv"
FOOD_WORDS = re.compile(r"\b(dish|food|fruit|drink|beverage|tea|snack|sweet|dessert|curry|bread|rice|fish|seafood|cuisine|street food|coconut|nut)\b", re.I)
FREE = re.compile(r"^(cc0|public domain|pd|cc[ -]by(-sa)?([ -][\d.]+)?)", re.I)


def _open(req: urllib.request.Request, tries: int = 5):
    """urlopen that waits out Wikimedia's rate limit (HTTP 429) instead of failing."""
    wait = 5.0
    for attempt in range(tries):
        try:
            return urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == tries - 1:
                raise
            delay = float(exc.headers.get("Retry-After") or wait)
            print(f"    rate limited; waiting {delay:.0f}s")
            time.sleep(delay)
            wait *= 2


def get_json(url: str, params: dict) -> dict:
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": USER_AGENT})
    with _open(req) as r:
        return json.load(r)


def resolves(url: str) -> bool:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with _open(req) as r:
            return r.status == 200 and r.headers.get("Content-Type", "").startswith("image/")
    except Exception:
        return False


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def clean(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def search_terms(name: str) -> list[str]:
    """The name as listed, then without a bracketed gloss: 'Tara Masjid (Star Mosque)' -> 'Tara Masjid'."""
    base = re.sub(r"\s*\(.*?\)\s*", " ", name).strip()
    return list(dict.fromkeys([name, base]))


def find_item(name: str, where: tuple[float, float]) -> tuple[str, str] | None:
    """(QID, Commons file name) for a Bangladeshi item near `where` that has an image."""
    for term in search_terms(name):
        hits = get_json("https://www.wikidata.org/w/api.php", {
            "action": "wbsearchentities", "search": term, "language": "en", "type": "item",
            "limit": 7, "format": "json"}).get("search", [])
        ids = [h["id"] for h in hits]
        if not ids:
            continue
        ents = get_json("https://www.wikidata.org/w/api.php", {
            "action": "wbgetentities", "ids": "|".join(ids), "props": "claims", "format": "json"})["entities"]
        for qid in ids:  # search order = Wikidata's relevance order
            claims = ents.get(qid, {}).get("claims", {})
            countries = {c["mainsnak"].get("datavalue", {}).get("value", {}).get("id") for c in claims.get("P17", [])}
            if "Q902" not in countries:
                continue
            coord = next((c["mainsnak"].get("datavalue", {}).get("value") for c in claims.get("P625", [])), None)
            if not coord or km(where, (coord["latitude"], coord["longitude"])) > MAX_KM:
                continue
            image = next((c["mainsnak"].get("datavalue", {}).get("value") for c in claims.get("P18", [])), None)
            category = next((c["mainsnak"].get("datavalue", {}).get("value") for c in claims.get("P373", [])), None)
            if image or category:
                return qid, image, category
    return None


def category_files(category: str, limit: int = 15) -> list[str]:
    data = get_json("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "list": "categorymembers", "cmtitle": "Category:" + category,
        "cmtype": "file", "cmlimit": limit, "format": "json"})
    return [m["title"].removeprefix("File:") for m in data.get("query", {}).get("categorymembers", [])
            if re.search(r"\.(jpe?g|png|webp)$", m["title"], re.I)]


def geotagged_files(name: str, where: tuple[float, float]) -> list[str]:
    """Commons photos taken within GEO_RADIUS_M whose file name contains a word of the place's name."""
    data = get_json("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "list": "geosearch", "gscoord": f"{where[0]}|{where[1]}",
        "gsradius": GEO_RADIUS_M, "gsnamespace": 6, "gslimit": 50, "format": "json"})
    words = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", re.sub(r"\(.*?\)", "", name))
             if w.lower() not in {"park", "beach", "point", "lake", "museum", "temple", "mosque", "garden", "tourist", "spot", "center", "centre", "national", "river", "hill"}]
    hits = []
    for g in data.get("query", {}).get("geosearch", []):
        title = g["title"].removeprefix("File:")
        if words and any(w in title.lower() for w in words) and re.search(r"\.(jpe?g|png|webp)$", title, re.I):
            hits.append(title)
    return hits


def verified(file_name: str) -> dict | None:
    info = commons_info(file_name)
    # Panoramas and tall portraits crop into strips on 4:3 cards; leave them out.
    if info and info.get("width") and info.get("height") and not 0.75 <= info["width"] / info["height"] <= 2.0:
        return None
    if info and info["thumb"] and resolves(info["thumb"]):
        return {**info, "file": file_name}
    return None


def food_item(name: str) -> str | None:
    """A Commons image for a food name, from a Wikidata item described as a food or dish."""
    term = re.sub(r"\s*\(.*?\)", "", name).strip()
    hits = get_json("https://www.wikidata.org/w/api.php", {
        "action": "wbsearchentities", "search": term, "language": "en", "type": "item",
        "limit": 5, "format": "json"}).get("search", [])
    ids = [h["id"] for h in hits if FOOD_WORDS.search(h.get("description", ""))]
    if not ids:
        return None
    ents = get_json("https://www.wikidata.org/w/api.php", {
        "action": "wbgetentities", "ids": "|".join(ids), "props": "claims", "format": "json"})["entities"]
    for qid in ids:
        image = next((c["mainsnak"].get("datavalue", {}).get("value") for c in ents[qid].get("claims", {}).get("P18", [])), None)
        if image:
            return image
    return None


def commons_info(file_name: str) -> dict | None:
    pages = get_json("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "titles": "File:" + file_name, "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": THUMB_WIDTH, "format": "json"})["query"]["pages"]
    info = next(iter(pages.values())).get("imageinfo", [None])[0]
    if not info:
        return None
    meta = info.get("extmetadata", {})
    licence = clean(meta.get("LicenseShortName", {}).get("value", ""))
    if not FREE.match(licence):
        return None
    return {
        "thumb": info.get("thumburl"),
        "width": info.get("thumbwidth"),
        "height": info.get("thumbheight"),
        "page": info.get("descriptionurl"),
        "author": clean(meta.get("Artist", {}).get("value", "")) or "Unknown author",
        "licence": licence,
        "licence_url": clean(meta.get("LicenseUrl", {}).get("value", "")) or None,
    }


def save(images: dict, foods: dict) -> None:
    OUT.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": ("Wikimedia Commons: Wikidata P18 images, the place's Commons category, or photos geotagged "
                   f"within {GEO_RADIUS_M} m whose title names the place; free licences only; thumbnails verified to load"),
        "images": images,
        "foods": foods,
    }, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    places = pd.read_csv(PLACES).dropna(subset=["lat", "lng"])
    # Keep what an earlier run already verified, so a rate-limited run resumes.
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    images: dict[str, dict] = old.get("images", {})
    foods: dict[str, dict] = old.get("foods", {})
    for n, row in enumerate(places.itertuples(index=False), 1):
        name = str(row.canonical_name)
        where = (float(row.lat), float(row.lng))
        rec = images.get(name)
        if rec and "gallery" in rec:
            continue
        try:
            item = find_item(name, where)
            gallery: list[dict] = []
            if rec:                                  # the lead photo found by an earlier run
                gallery.append({k: rec[k] for k in ("thumb", "width", "height", "page", "author", "licence", "licence_url", "file")})
            elif item and item[1]:
                lead = verified(item[1])
                if lead:
                    gallery.append(lead)
            candidates = category_files(item[2]) if item and item[2] else []
            if not candidates and not gallery:
                candidates = geotagged_files(name, where)
            for f in candidates:
                if len(gallery) >= GALLERY:
                    break
                if any(g["file"] == f for g in gallery):
                    continue
                g = verified(f)
                if g:
                    gallery.append(g)
                time.sleep(0.4)
            if gallery:
                images[name] = {**gallery[0], "qid": item[0] if item else None, "gallery": gallery}
                print(f"  + {name}: {len(gallery)} photo(s)")
            elif rec:
                images[name] = {**rec, "gallery": [rec]}
        except Exception as exc:  # one flaky lookup must not sink the run
            print(f"  ! {name}: {exc}")
        if n % 10 == 0:
            save(images, foods)
        time.sleep(1.0)  # be polite to the Wikimedia APIs

    entities = pd.read_csv(ENTITIES)
    food_names = entities[entities["entity_type"] == "FOOD"].sort_values("n_reviews", ascending=False)["canonical_name"]
    for name in food_names:
        name = str(name)
        if name in foods:
            continue
        try:
            image = food_item(name)
            g = verified(image) if image else None
            if g:
                foods[name] = g
                print(f"  + food {name}: {image}")
        except Exception as exc:
            print(f"  ! food {name}: {exc}")
        time.sleep(1.0)
    save(images, foods)
    print(f"\n{len(images)} of {len(places)} places have photos "
          f"({sum(len(v.get('gallery', [])) for v in images.values())} in galleries); {len(foods)} foods have a photo.")
    print(f"wrote {OUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
