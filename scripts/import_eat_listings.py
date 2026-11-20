"""
Places to eat and drink, with coordinates, for the "eat nearby" answer.

Reads traveller-written Wikivoyage listings (`listing_type` eat or drink) and
writes `data/eat_listings.csv`, one row per restaurant, café or tea stall that
has coordinates. Phase 5 adds OpenStreetMap restaurants to the same file, so
every row says where it came from and under which licence.

Wikivoyage text is CC BY-SA 4.0: the site credits Wikivoyage beside every
listing it shows (`source`, `source_url`, `licence` columns).

    .venv/bin/python scripts/import_eat_listings.py
    .venv/bin/python scripts/import_eat_listings.py --wikivoyage path/to/wikivoyage_listings.csv
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
DEFAULT_WIKIVOYAGE = (DATA_DIR / "incoming" / "2026-11-08_expansion" / "touristinbd_data_expansion"
                      / "part2_wikivoyage" / "wikivoyage_listings.csv")
OUT = DATA_DIR / "eat_listings.csv"

COLUMNS = ["listing_id", "name", "kind", "description", "address", "directions", "hours", "price",
           "lat", "lng", "district", "division", "source", "source_url", "licence", "last_edit"]
# Bangladesh's bounding box: a listing outside it has a wrong coordinate.
BD_LAT, BD_LNG = (20.5, 26.7), (88.0, 92.7)


def from_wikivoyage(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path)
    eat = raw[raw["listing_type"].isin(["eat", "drink"])].copy()
    eat["lat"] = pd.to_numeric(eat["latitude"], errors="coerce")
    eat["lng"] = pd.to_numeric(eat["longitude"], errors="coerce")
    inside = eat["lat"].between(*BD_LAT) & eat["lng"].between(*BD_LNG)
    eat = eat[inside]
    out = pd.DataFrame({
        "name": eat["name"].astype(str).str.strip(),
        "kind": eat["listing_type"],
        "description": eat["description"],
        "address": eat["address"],
        "directions": eat["directions"],
        "hours": eat["hours"],
        "price": eat["price"],
        "lat": eat["lat"].round(6),
        "lng": eat["lng"].round(6),
        "district": eat["district"],
        "division": eat["division"],
        "source": "Wikivoyage",
        "source_url": eat["source_url"],
        "licence": "CC BY-SA 4.0",
        "last_edit": eat["last_edit"],
    })
    out = out.drop_duplicates(subset=["name", "lat", "lng"])
    out.insert(0, "listing_id", [f"WV{i:04d}" for i in range(1, len(out) + 1)])
    return out[COLUMNS]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--wikivoyage", type=Path, default=DEFAULT_WIKIVOYAGE)
    args = parser.parse_args()
    if not args.wikivoyage.exists():
        print(f"error: {args.wikivoyage} not found")
        return 1
    listings = from_wikivoyage(args.wikivoyage)
    if OUT.exists():  # keep rows from other sources (Phase 5: OpenStreetMap)
        others = pd.read_csv(OUT)
        others = others[others["source"] != "Wikivoyage"]
        listings = pd.concat([others, listings], ignore_index=True)[COLUMNS]
    listings.to_csv(OUT, index=False, encoding="utf-8")
    print(f"{len(listings)} place(s) to eat or drink with coordinates -> {OUT.name}")
    print(listings["source"].value_counts().to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
