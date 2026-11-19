"""Fragility flags: which places are protected, ecologically critical or restricted.

Master plan section 3 ("Fragility flag", CORE, simple version): overlay
protected-area and ecologically-critical-area data, so the verification queue
can choose promote / promote with limits (`limited`) / don't publicise
(`sensitive`), and so the pressure valve never sends a crowd somewhere fragile.

Three sources, each recorded on every row so a flag can be checked:

  protected   OpenStreetMap areas that contain the place's coordinate, asked
              point by point (Overpass `is_in`). Bangladesh's protected areas
              are in OSM from the World Database on Protected Areas, with
              their protection title. National parks, wildlife sanctuaries,
              reserved forests, marine and dolphin sanctuaries, Ramsar and
              World Heritage sites are `protected`; eco-parks, safari parks and
              botanical gardens are `managed` (built for visitors).
  eca         data/ecologically_critical_areas.csv: the Department of
              Environment's ECAs as listed (with citations) on Wikipedia, and
              which of our places each covers. ECAs have no polygons in OSM,
              so this mapping is by name and is a reviewable file.
  restricted  data/place_status.csv: seasons, permits and capacity limits,
              each with its news source and an as-of month.

A place whose coordinate is only an approximation (an undocumented place drawn
at the place whose reviews mention it) is `unknown`, never `none`: we cannot
say it is not in a protected area. Same rule as the gazetteer's V0.

Overpass answers are cached in data/fragility_cache.json; --offline uses only
the cache.

Output: data/fragility_flags.csv and data/fragility_report.md

Run:
    python scripts/fragility_flags.py            # fetches what is not cached
    python scripts/fragility_flags.py --offline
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
from language_id import phonetic_key  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
IN_PLACES = DATA_DIR / "place_names.csv"
IN_GAZETTEER = DATA_DIR / "phase4_gazetteer.csv"
IN_ECA = DATA_DIR / "ecologically_critical_areas.csv"
IN_STATUS = DATA_DIR / "place_status.csv"
CACHE = DATA_DIR / "fragility_cache.json"
OUT_CSV = DATA_DIR / "fragility_flags.csv"
OUT_MD = DATA_DIR / "fragility_report.md"

# The main instance first, then public mirrors; Overpass is often overloaded.
OVERPASS = ["https://overpass-api.de/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
RETRY_WAITS = (10, 30, 60)
# Stop after this many places in a row fail: the service is down, and waiting
# out every remaining place would take hours. What was fetched is kept, the
# rest stays `unknown`, and the next run resumes from the cache.
MAX_CONSECUTIVE_FAILURES = 5
USER_AGENT = "TouristinBD academic research (NSU CSE499)"
DELAY_SECONDS = 2.0

PROTECTED_TITLES = ("national park", "wildlife sanctuary", "reserved forest", "marine", "dolphin", "dolphine",
                    "world heritage", "wetland of international importance", "ramsar", "special biodiversity",
                    "game reserve", "fish sanctuary", "protected forest")
MANAGED_TITLES = ("eco park", "eco-park", "safari park", "botanic", "botanical")
STRICT_CLASSES = {"ia", "ib", "1", "2", "3", "4", "ii", "iii", "iv", "v", "vi"}


def point_key(lat: float, lng: float) -> str:
    return f"{lat:.5f},{lng:.5f}"


def query_containing(lat: float, lng: float) -> list[dict]:
    """Tags of every protected or nature-reserve area containing the point.

    Tries each instance, and on overload (429/502/503/504, timeouts) waits and
    tries again; raises only when every attempt failed.
    """
    q = (f"[out:json][timeout:60];is_in({lat},{lng})->.a;"
         "(area.a[boundary=protected_area];area.a[leisure=nature_reserve];area.a[boundary=national_park];);"
         "out tags;")
    body = urllib.parse.urlencode({"data": q}).encode()
    last_error: Exception | None = None
    for wait in (0, *RETRY_WAITS):
        if wait:
            time.sleep(wait)
        for url in OVERPASS:
            request = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(request, timeout=90) as response:
                    return [e.get("tags", {}) for e in json.load(response).get("elements", [])]
            except Exception as exc:  # overload, timeout, DNS: try the next instance
                last_error = exc
    raise RuntimeError(f"every Overpass instance failed: {last_error}")


def classify_area(tags: dict) -> tuple[str | None, str]:
    """('protected' | 'managed' | None, a readable label) for one OSM area."""
    name = tags.get("name:en") or tags.get("name") or ""
    title = (tags.get("protection_title") or "").strip()
    text = f"{name} {title}".lower()
    if not name:
        return None, ""
    label = f"{name} ({title})" if title else name
    if any(t in text for t in MANAGED_TITLES):
        return "managed", label
    if any(t in text for t in PROTECTED_TITLES) or tags.get("boundary") == "national_park":
        return "protected", label
    if str(tags.get("protect_class", "")).strip().lower() in STRICT_CLASSES and tags.get("ref:WDPA"):
        return "protected", label
    # A boundary=protected_area on a shaheed minar or an eidgah (heritage, not
    # ecology) and an unnamed "field" tagged nature_reserve are left out.
    return None, label


def subjects() -> pd.DataFrame:
    """Every place a flag is wanted for, with the coordinate to test, if any."""
    rows = []
    if IN_PLACES.exists():
        for p in pd.read_csv(IN_PLACES).itertuples():
            rows.append({"kind": "reviewed_place", "id": p.canonical_name, "name": p.canonical_name,
                         "district": p.district, "lat": p.lat, "lng": p.lng, "coord_source": "google_maps_place_list"})
    if IN_GAZETTEER.exists():
        listed = {r["name"] for r in rows}
        for g in pd.read_csv(IN_GAZETTEER).itertuples():
            if g.maps_place in listed:
                continue  # judged as the reviewed place it is
            rows.append({"kind": "entity", "id": g.entity_id, "name": g.name, "district": "",
                         "lat": g.lat, "lng": g.lng, "coord_source": g.coord_source})
    return pd.DataFrame(rows)


def eca_lookup() -> dict[str, list[tuple[str, str]]]:
    """phonetic key of a covered place name -> [(ECA, source)]."""
    out: dict[str, list[tuple[str, str]]] = {}
    if not IN_ECA.exists():
        return out
    for e in pd.read_csv(IN_ECA).fillna("").itertuples():
        for name in [n for n in str(e.applies_to).split("|") if n.strip()]:
            out.setdefault(phonetic_key(name), []).append((e.eca, e.source))
    return out


def status_lookup() -> dict[str, dict]:
    if not IN_STATUS.exists():
        return {}
    frame = pd.read_csv(IN_STATUS).fillna("")
    return {phonetic_key(r["place"]): r for r in frame.to_dict("records")}


def build(offline: bool) -> pd.DataFrame:
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    ecas, statuses = eca_lookup(), status_lookup()
    rows, last, fetched, failures = [], 0.0, 0, 0
    todo = subjects()
    for n, s in enumerate(todo.itertuples(), 1):
        exact = pd.notna(s.lat) and s.coord_source in ("openstreetmap", "google_maps_place_list")
        protected, managed, lookup = [], [], "not looked up"
        if exact:
            key = point_key(float(s.lat), float(s.lng))
            if key not in cache and not offline and failures < MAX_CONSECUTIVE_FAILURES:
                wait = DELAY_SECONDS - (time.monotonic() - last)
                if wait > 0:
                    time.sleep(wait)
                try:
                    cache[key] = query_containing(float(s.lat), float(s.lng))
                    fetched += 1
                    failures = 0
                    print(f"  [{n}/{len(todo)}] {s.name}: {len(cache[key])} area(s)", flush=True)
                    # Saved as it goes: a run interrupted halfway keeps its answers.
                    if fetched % 10 == 0:
                        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
                except Exception as exc:  # recorded as unknown, never as "none"
                    failures += 1
                    print(f"  [{n}/{len(todo)}] lookup failed for {s.name}: {exc}", flush=True)
                    if failures == MAX_CONSECUTIVE_FAILURES:
                        print(f"  {failures} failures in a row: Overpass looks down; stopping lookups. "
                              "Re-run later to fill in the rest.", flush=True)
                last = time.monotonic()
            if key in cache:
                lookup = "ok"
                for tags in cache[key]:
                    level, label = classify_area(tags)
                    (protected if level == "protected" else managed if level == "managed" else []).append(label)
        eca = ecas.get(phonetic_key(s.name), [])
        status = statuses.get(phonetic_key(s.name))
        if protected or eca:
            fragility = "protected" if protected else "eca"
        elif managed:
            fragility = "managed"
        elif lookup == "ok":
            fragility = "none"
        else:
            fragility = "unknown"
        rows.append({
            "kind": s.kind, "id": s.id, "name": s.name, "district": s.district,
            "fragility": fragility,
            "protected_areas": "; ".join(sorted(set(protected))),
            "managed_areas": "; ".join(sorted(set(managed))),
            "eca": "; ".join(sorted({e for e, _ in eca})),
            "restriction": status["status"] if status else "",
            "restriction_note": status["note"] if status else "",
            "restriction_as_of": status["as_of"] if status else "",
            # The suggestion an officer sees; the decision is still theirs.
            "suggested_state": "limited" if fragility in ("protected", "eca") or status else "",
            "lookup": lookup if exact else f"no exact coordinate ({s.coord_source})",
            "sources": "; ".join(filter(None, [
                "OpenStreetMap/WDPA via Overpass" if protected or managed else "",
                "; ".join(sorted({src for _, src in eca})),
                status["source"] if status else "",
            ])),
        })
    if fetched:
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"  {fetched} Overpass lookup(s) made; {len(cache)} cached")
    return pd.DataFrame(rows)


def write_report(frame: pd.DataFrame) -> None:
    counts = frame["fragility"].value_counts().to_dict()
    lines = ["# Fragility flags", "",
             "Generated by `scripts/fragility_flags.py`. Do not edit by hand.", "",
             "- " + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())),
             f"- Suggested `limited` (promote with limits): {int((frame['suggested_state'] == 'limited').sum())}", "",
             "`unknown` means no exact coordinate (or a failed lookup), never \"not protected\".", "",
             "| place | district | fragility | protected area / ECA | restriction |", "|---|---|---|---|---|"]
    flagged = frame[frame["fragility"].isin(["protected", "eca", "managed"]) | (frame["restriction"] != "")]
    for r in flagged.sort_values(["fragility", "name"]).itertuples():
        where = "; ".join(filter(None, [r.protected_areas, r.eca and f"ECA: {r.eca}", r.managed_areas]))
        lines.append(f"| {r.name} | {r.district} | {r.fragility} | {where} | {r.restriction} |")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--offline", action="store_true", help="use only the cache")
    args = parser.parse_args()
    frame = build(args.offline)
    frame.to_csv(OUT_CSV, index=False)
    write_report(frame)
    print(f"wrote {OUT_CSV}: " + ", ".join(f"{k} {v}" for k, v in frame["fragility"].value_counts().items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
