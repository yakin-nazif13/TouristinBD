"""How often the system's tier agrees with a person's, on the places she labelled.

    python scripts/score_tiers.py [--sheet data/gold/tier_examples_unaiza.csv]

The sheet's `your_tier` column holds: gem, lesser-known, popular,
not a tourist place, not in Bangladesh, don't know. Rows left empty or
"don't know" are not scored. Writes data/v2/results/tiers_vs_person.json.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from backend import db  # noqa: E402
from backend.routers.tiers import all_places, norm  # noqa: E402
from student_metrics import label_scores  # noqa: E402

PERSON = {"gem": "gem", "hidden gem": "gem", "lesser-known": "lesser_known", "lesser known": "lesser_known",
          "popular": "popular", "not a tourist place": "not_a_place", "not in bangladesh": "not_a_place"}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default=str(db.REPO_ROOT / "data" / "gold" / "tier_examples_unaiza.csv"))
    args = ap.parse_args()
    with open(args.sheet, encoding="utf-8-sig") as f:
        sheet = [r for r in csv.DictReader(f)]
    labelled = [r for r in sheet if PERSON.get((r.get("your_tier") or "").strip().lower())]
    if not labelled:
        print("No rows labelled yet: fill the your_tier column first.")
        return 1

    conn = db.connect()
    places = all_places(conn)
    index = {norm(p["name"]): p for p in places}
    for p in places:
        if p.get("also_called"):
            index.setdefault(norm(p["also_called"]), p)

    rows, person, system = [], [], []
    for r in labelled:
        n = norm(r["place"])
        hit = index.get(n) or next((p for k, p in index.items() if k.startswith(n + " ") or n.startswith(k + " ")), None)
        sys_tier = hit["tier"] if hit else "not_listed"
        want = PERSON[r["your_tier"].strip().lower()]
        rows.append({"place": r["place"], "person": want, "system": sys_tier,
                     "matched_as": hit["name"] if hit else None, "why": hit["why"] if hit else None})
        person.append(want)
        system.append(sys_tier)

    # The system never calls something "not a place": it leaves it out. Count that as agreement.
    system_cmp = ["not_a_place" if (s == "not_listed" and p == "not_a_place") else s for p, s in zip(person, system)]
    three = [(p, s) for p, s in zip(person, system_cmp) if p in ("gem", "lesser_known", "popular")]
    result = {
        "sheet": Path(args.sheet).name, "labelled": len(labelled), "of_rows": len(sheet),
        "all_labels": label_scores(system_cmp, person),
        "three_tiers_only": label_scores([s for _, s in three], [p for p, _ in three]),
        "confusion": {f"{p} -> {s}": n for (p, s), n in sorted(Counter(zip(person, system_cmp)).items())},
        "gem_precision_recall": {
            "system_gems": sum(s == "gem" for s in system_cmp),
            "person_gems": sum(p == "gem" for p in person),
            "both": sum(p == s == "gem" for p, s in zip(person, system_cmp)),
        },
        "rows": rows,
    }
    out = db.DATA_DIR / "v2" / "results" / "tiers_vs_person.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, ensure_ascii=False, indent=2))
    for r in rows:
        if r["person"] != r["system"]:
            print(f"  differs: {r['place']:30s} person={r['person']:13s} system={r['system']:13s} ({r['why']})")
    print(f"-> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
