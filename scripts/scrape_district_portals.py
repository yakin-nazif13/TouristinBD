"""The government's own list: every district portal's "দর্শনীয় স্থান" page.

Master plan section 4.2. Each of the 64 district administrations publishes a
tourist-spot table on its national-portal site (`<district>.gov.bd/pages/
tourist-spot`): title, location, how to get there, contact, publish date. It is
the official third source beside traveller reviews and OpenStreetMap/Wikidata,
which the blind-spot analysis (section 5, contribution 3) compares, and its
Bangla titles feed Bangla-script place matching.

The pages are public and carry no robots.txt restriction. Requests are spaced
(DELAY_SECONDS) and every page is cached under data/portal_cache/, so a re-run
needs no network unless --refresh is given.

Each portal states its own total ("মোট ৪০ এন্ট্রি"); the parsed row count is
checked against it, and a mismatch is reported rather than hidden.

Outputs:
    data/district_portal_spots.csv     one row per official spot
    data/district_portal_report.md/json  per-district status and counts

Run:
    python scripts/scrape_district_portals.py            # uses the cache where it can
    python scripts/scrape_district_portals.py --refresh  # fetch everything again
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
DISTRICTS = DATA_DIR / "bd_districts.csv"
CACHE_DIR = DATA_DIR / "portal_cache"
OUT_CSV = DATA_DIR / "district_portal_spots.csv"
OUT_MD = DATA_DIR / "district_portal_report.md"
OUT_JSON = DATA_DIR / "district_portal_report.json"

USER_AGENT = "Mozilla/5.0 (compatible; TouristinBD academic research; NSU CSE499)"
DELAY_SECONDS = 1.5
TIMEOUT = 30
MAX_PAGES = 20

# Portal domains are the district name in lower case, except where the portal
# spells it differently from data/bd_districts.csv.
DOMAIN_OVERRIDES = {
    "Jhalokati": "jhalakathi.gov.bd",
    "Khagrachari": "khagrachhari.gov.bd",
}

COLUMNS = ["title", "location", "transportation", "contact", "publish_date"]
BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def domain_for(district: str) -> str:
    return DOMAIN_OVERRIDES.get(district) or re.sub(r"[^a-z]", "", district.lower()) + ".gov.bd"


def clean(fragment: str) -> str:
    text = re.sub(r"<br\s*/?>|</p>", "\n", fragment, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def stated_total(page: str) -> int | None:
    """The total the portal states itself: "দেখছেন ১ থেকে ১০ পর্যন্ত, মোট ৪০ এন্ট্রি"."""
    m = re.search(r"মোট\s*([০-৯0-9]+)\s*এন্ট্রি", page)
    return int(m.group(1).translate(BANGLA_DIGITS)) if m else None


def page_count(page: str) -> int:
    pages = [int(p) for p in re.findall(r'data-page="(\d+)"', page)]
    return max(pages, default=1)


def parse_rows(page: str) -> list[dict]:
    """The tourist-spot table's body rows; header cells (<th>) are ignored."""
    # Split on the portal's own row and cell classes rather than on <tr>/<td>:
    # some descriptions contain whole tables (Chapainawabganj, Lalmonirhat), and
    # a plain tag match would end a row at the first inner </tr>.
    start = page.find('class="table-tr"')
    rows = []
    if start < 0:
        return rows
    for raw in re.split(r'<tr class="table-tr"[^>]*>', page[page.rfind("<", 0, start):])[1:]:
        raw = raw.split("<!-- Pagination -->", 1)[0]
        parts = re.split(r'<td class="table-td[^"]*"', raw)
        cells = {}
        for part in parts[1:]:
            m = re.match(r'[^>]*?data-column="(\w+)"[^>]*>', part)
            if m:
                cells[m.group(1)] = re.sub(r"</td>\s*$", "", part[m.end():].rsplit("</td>", 1)[0])
            elif "tourist-spot/" in part:
                cells["_link"] = part
        if "title" not in cells:
            continue
        row = {c: clean(cells.get(c, "")) for c in COLUMNS}
        if not row["title"]:
            continue
        link = re.search(r'href="(/pages/tourist-spot/[^"]+)"', cells.get("_link", ""))
        row["detail_path"] = html.unescape(link.group(1)) if link else ""
        row["n_images"] = len(re.findall(r"<img\b", cells.get("images", "")))
        rows.append(row)
    return rows


def fetch(url: str) -> str:
    """GET with certificate checks always on.

    Some portals (sylhet.gov.bd) send an incomplete certificate chain, which
    Python's bundle rejects but curl on Windows completes from the system store.
    curl still verifies the certificate, so that fallback is not a relaxation.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        if not isinstance(getattr(exc, "reason", None), ssl.SSLCertVerificationError):
            raise
    result = subprocess.run(
        ["curl", "-sfL", "--max-time", str(TIMEOUT), "-A", USER_AGENT, url],
        capture_output=True, timeout=TIMEOUT + 10,
    )
    if result.returncode != 0:
        raise RuntimeError(f"curl exit {result.returncode} for {url}")
    return result.stdout.decode("utf-8", errors="replace")


class Fetcher:
    def __init__(self, refresh: bool) -> None:
        self.refresh = refresh
        self.last = 0.0
        self.network_calls = 0

    def page(self, district: str, number: int) -> str:
        path = CACHE_DIR / f"{re.sub(r'[^A-Za-z]', '', district)}_p{number}.html"
        if path.exists() and not self.refresh:
            return path.read_text(encoding="utf-8")
        wait = DELAY_SECONDS - (time.monotonic() - self.last)
        if wait > 0:
            time.sleep(wait)
        url = f"https://{domain_for(district)}/pages/tourist-spot" + (f"?page={number}" if number > 1 else "")
        try:
            text = fetch(url)
        finally:
            self.last = time.monotonic()
            self.network_calls += 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return text


def scrape_district(fetcher: Fetcher, district: str) -> tuple[list[dict], dict]:
    status = {"district": district, "domain": domain_for(district)}
    try:
        first = fetcher.page(district, 1)
    except Exception as exc:  # network, DNS, TLS: recorded, never fatal
        return [], {**status, "status": "fetch failed", "error": str(exc)[:200]}
    total = stated_total(first)
    rows = parse_rows(first)
    pages = min(page_count(first), MAX_PAGES)
    for number in range(2, pages + 1):
        try:
            rows += parse_rows(fetcher.page(district, number))
        except Exception as exc:
            status["error"] = f"page {number}: {str(exc)[:160]}"
            break
    seen, unique = set(), []
    for row in rows:
        key = (row["title"], row["detail_path"])
        if key not in seen:
            seen.add(key)
            unique.append(row)
    status.update({"stated_total": total, "parsed": len(unique), "pages": pages})
    if total is None and not unique:
        status["status"] = "no list published"
    elif total is not None and total != len(unique):
        status["status"] = "count mismatch"
    else:
        status["status"] = "ok"
    return unique, status


def write_report(statuses: list[dict], spots: pd.DataFrame) -> None:
    counts = pd.Series([s["status"] for s in statuses]).value_counts().to_dict()
    report = {"generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "districts": len(statuses), "spots": len(spots), "status_counts": counts,
              "per_district": statuses}
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["# Government district portals: official tourist spots", "",
             "Generated by `scripts/scrape_district_portals.py` from each district's "
             "`<district>.gov.bd/pages/tourist-spot` page. Do not edit by hand.", "",
             f"- Districts: **{len(statuses)}**; official spots listed: **{len(spots)}**",
             "- Status: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())), "",
             "| division | district | portal | stated | parsed | status |", "|---|---|---|---|---|---|"]
    for s in sorted(statuses, key=lambda s: (s.get("division", ""), s["district"])):
        lines.append(f"| {s.get('division', '')} | {s['district']} | {s['domain']} | "
                     f"{s.get('stated_total', '') if s.get('stated_total') is not None else '-'} | "
                     f"{s.get('parsed', 0)} | {s['status']}{' (' + s['error'] + ')' if s.get('error') else ''} |")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true", help="ignore the cache and fetch every page")
    parser.add_argument("--district", help="only this district (for checking one portal)")
    args = parser.parse_args()

    districts = pd.read_csv(DISTRICTS)
    if args.district:
        districts = districts[districts["district"].str.lower() == args.district.lower()]
    fetcher = Fetcher(args.refresh)
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    all_rows, statuses = [], []
    for district, division in zip(districts["district"], districts["division"]):
        rows, status = scrape_district(fetcher, district)
        status["division"] = division
        statuses.append(status)
        for k, row in enumerate(rows, 1):
            all_rows.append({"district": district, "division": division, "domain": status["domain"],
                             "serial": k, **row,
                             "detail_url": f"https://{status['domain']}{row['detail_path']}" if row["detail_path"] else "",
                             "fetched_at_utc": fetched_at})
        print(f"  {division:11} {district:16} {status['status']:18} "
              f"{status.get('parsed', 0):3}/{status.get('stated_total', '-')}")

    spots = pd.DataFrame(all_rows, columns=["district", "division", "domain", "serial", *COLUMNS, "n_images",
                                            "detail_url", "fetched_at_utc"])
    if args.district:
        print(spots[["title", "location"]].to_string())
        return 0
    spots.to_csv(OUT_CSV, index=False)
    write_report(statuses, spots)
    print(f"\nwrote {OUT_CSV}: {len(spots)} official spots from {len(statuses)} districts "
          f"({fetcher.network_calls} network request(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
