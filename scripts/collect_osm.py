"""
Places to eat and drink across Bangladesh from OpenStreetMap, for "eat nearby".

One country-wide Overpass query (about 6,400 restaurants, cafés, fast-food
places and food courts) instead of one query per place: the public Overpass
servers ask automated users not to hammer them, so this asks once, retries
politely across servers with growing waits, and is meant to run monthly.

If every server is busy, the last good copy in data/eat_listings.csv is kept and
the script still exits 0, so a pipeline run is never broken by a busy map server.

Only named places are kept (an unnamed "restaurant" cannot be found by a
traveller). Every row carries its OpenStreetMap link and licence (ODbL 1.0),
which the website shows beside it.

    .venv/bin/python scripts/collect_osm.py
    .venv/bin/python scripts/collect_osm.py --from-file saved_overpass.json   # no network
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_eat_listings import BD_LAT, BD_LNG, COLUMNS  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
OUT = DATA_DIR / "eat_listings.csv"
SERVERS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]
# A generic client name, as the Overpass usage policy asks; no personal details.
USER_AGENT = "TouristinBD-research/1.0 (university tourism project; monthly batch)"
QUERY = ('[out:json][timeout:180];area["ISO3166-1"="BD"][admin_level=2]->.bd;'
         'nwr["amenity"~"^(restaurant|cafe|fast_food|food_court)$"]["name"](area.bd);out center tags;')
KIND = {"restaurant": "eat", "fast_food": "eat", "food_court": "eat", "cafe": "drink"}
WAITS = [10, 20, 40, 80, 120]


def fetch(query: str = QUERY) -> dict | None:
    body = urllib.parse.urlencode({"data": query}).encode("utf-8")
    for attempt, wait in enumerate([0] + WAITS):
        if wait:
            print(f"  map servers busy; waiting {wait}s before trying again")
            time.sleep(wait)
        url = SERVERS[attempt % len(SERVERS)]
        try:
            request = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=240) as response:
                text = response.read().decode("utf-8")
            if text.lstrip().startswith("{"):
                return json.loads(text)
        except Exception as exc:  # overload, timeout, DNS: try the next server
            print(f"  {url.split('/')[2]}: {type(exc).__name__}")
    return None


def address(tags: dict) -> str | None:
    parts = [tags.get(k) for k in ("addr:housenumber", "addr:street", "addr:suburb", "addr:city")]
    joined = ", ".join(p for p in parts if p)
    return joined or tags.get("addr:full")


def rows_from(payload: dict) -> pd.DataFrame:
    rows = []
    for el in payload.get("elements", []):
        tags = el.get("tags") or {}
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lng = el.get("lon", (el.get("center") or {}).get("lon"))
        name = tags.get("name:en") or tags.get("name")
        if not name or lat is None or lng is None:
            continue
        if not (BD_LAT[0] <= lat <= BD_LAT[1] and BD_LNG[0] <= lng <= BD_LNG[1]):
            continue
        cuisine = tags.get("cuisine", "").replace(";", ", ").replace("_", " ")
        bangla = tags.get("name:bn") if tags.get("name:bn") and tags.get("name:bn") != name else None
        description = "; ".join(x for x in (f"Bangla name: {bangla}" if bangla else "",
                                             f"Cuisine: {cuisine}" if cuisine else "") if x) or None
        rows.append({
            "listing_id": f"OSM:{el['type'][0]}{el['id']}",
            "name": name.strip(),
            "kind": KIND.get(tags.get("amenity"), "eat"),
            "description": description,
            "address": address(tags),
            "directions": None,
            "hours": tags.get("opening_hours"),
            "price": None,
            "lat": round(float(lat), 6),
            "lng": round(float(lng), 6),
            "district": None,
            "division": None,
            "source": "OpenStreetMap",
            "source_url": f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
            "licence": "ODbL 1.0",
            "last_edit": None,
        })
    return pd.DataFrame(rows, columns=COLUMNS).drop_duplicates("listing_id")


def merge(new: pd.DataFrame) -> pd.DataFrame:
    """Replace the OpenStreetMap rows, keep every other source's."""
    if OUT.exists():
        others = pd.read_csv(OUT)
        others = others[others["source"] != "OpenStreetMap"]
        return pd.concat([others, new], ignore_index=True)[COLUMNS]
    return new


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from-file", type=Path, help="read a saved Overpass answer instead of the network")
    parser.add_argument("--monthly", action="store_true", help="do nothing if the last update is under 25 days old")
    args = parser.parse_args()
    import collection as col
    state = col.load_state()
    osm = col.source_state(state, "openstreetmap")
    if args.monthly and (col.days_since(osm.get("last_run")) or 10**6) < 25:
        print(f"Places to eat were updated {col.days_since(osm['last_run']):.0f} days ago; next update after 25 days.")
        return 0
    payload = json.loads(args.from_file.read_text(encoding="utf-8")) if args.from_file else fetch()
    if payload is None:
        kept = (pd.read_csv(OUT)["source"] == "OpenStreetMap").sum() if OUT.exists() else 0
        print(f"OpenStreetMap could not be reached; kept the last copy ({kept} places). Try again later.")
        return 0
    new = rows_from(payload)
    if len(new) < 100:
        print(f"OpenStreetMap returned only {len(new)} named places; that looks wrong, so the last copy is kept.")
        return 0
    merged = merge(new)
    merged.to_csv(OUT, index=False, encoding="utf-8")
    osm["last_run"] = col.now_iso()
    col.save_state(state)
    print(f"{len(new)} named places to eat or drink from OpenStreetMap; {len(merged)} in total -> {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
