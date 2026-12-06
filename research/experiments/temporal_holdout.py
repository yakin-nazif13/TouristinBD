"""Experiment E7 (pre-registered in research/PREREGISTRATION.md): do the tiers hold up on later data?

The draft's tiers come from the data frozen on 4 Dec 2026. Reviews collected afterwards (5-6 Dec) were added
by the pipeline. Here the snapshot's own tier rules are applied to the data as it stands at a later commit:

  * places tiered in both: the share whose tier is unchanged, Cohen's kappa between the two, and the changes;
  * places that newly reach a tier: listed for blind labelling (H1); no accuracy is claimed for them;
  * places that drop out of the tiers: listed.

The tier code and the database build script are identical at the snapshot and later (checked below); only the
rules file differs, so the later database is built with the later commit's code and the snapshot's
config/tier_rules.json. Both databases are rebuilt in temporary git worktrees (about 2 minutes each).

    python research/experiments/temporal_holdout.py [--later <commit>]   (default: HEAD)
Writes research/results/e7_temporal_holdout.json and .md.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "research"))
from verify_paper_numbers import TIERS, cohen_kappa, ref  # noqa: E402

OUT = REPO / "research" / "results"
SAME_CODE = ["backend/routers/tiers.py", "backend/db.py", "scripts/build_phase8_database.py"]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, check=True, capture_output=True, text=True).stdout.strip()


def places_at(commit: str, rules_from: str) -> dict[str, dict]:
    """Every place's tier and counts, from `commit`'s data and code with `rules_from`'s tier rules."""
    tmp = Path(tempfile.mkdtemp(prefix="tbd_e7_"))
    wt = tmp / "wt"
    git("worktree", "add", "--detach", str(wt), commit)
    try:
        rules = subprocess.run(["git", "show", f"{rules_from}:config/tier_rules.json"], cwd=REPO, check=True,
                               capture_output=True).stdout
        (wt / "config" / "tier_rules.json").write_bytes(rules)
        subprocess.run([sys.executable, "scripts/build_phase8_database.py"], cwd=wt, check=True, capture_output=True)
        code = ("import json; from backend import db; from backend.routers import tiers; "
                "ps = tiers.all_places(db.connect()); "
                "print(json.dumps({p['name']: {k: p.get(k) for k in ('tier', 'google_reviews', 'traveller_reviews')} "
                "for p in ps}))")
        out = subprocess.run([sys.executable, "-c", code], cwd=wt, check=True, capture_output=True, text=True)
        return json.loads(out.stdout.strip().splitlines()[-1])
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO, capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--later", default="HEAD", help="the later commit whose data is used (default HEAD)")
    args = parser.parse_args()
    snap_commit = git("rev-parse", ref() + "^{commit}")
    later = git("rev-parse", args.later + "^{commit}")
    differs = [p for p in SAME_CODE if git("rev-parse", f"{snap_commit}:{p}") != git("rev-parse", f"{later}:{p}")]
    if differs:
        raise SystemExit(f"the tier code differs between the snapshot and {later[:7]}: {differs}")
    changed_data = git("diff", "--name-only", snap_commit, later, "--", "data").splitlines()

    print("Rebuilding the snapshot's database...", flush=True)
    before = places_at(snap_commit, snap_commit)
    print(f"Rebuilding {later[:7]}'s database with the snapshot's tier rules...", flush=True)
    after = places_at(later, snap_commit)
    tier = lambda d, n: d.get(n, {}).get("tier") if d.get(n, {}).get("tier") in TIERS else None
    names = sorted(set(before) | set(after))
    both = [n for n in names if tier(before, n) and tier(after, n)]
    new = [n for n in names if tier(after, n) and not tier(before, n)]
    gone = [n for n in names if tier(before, n) and not tier(after, n)]
    a, b = [tier(before, n) for n in both], [tier(after, n) for n in both]
    same = sum(x == y for x, y in zip(a, b))
    changes = [{"place": n, "before": tier(before, n), "after": tier(after, n),
                "traveller_reviews": [before[n].get("traveller_reviews"), after[n].get("traveller_reviews")],
                "google_reviews": [before[n].get("google_reviews"), after[n].get("google_reviews")]}
               for n in both if tier(before, n) != tier(after, n)]
    # Did the later data change what the tier rules read? (Without that, an unchanged tier says little.)
    common = [n for n in names if n in before and n in after]
    moved = lambda k: [n for n in common if before[n].get(k) != after[n].get(k)]
    inputs_changed = {k: {"places": len(moved(k)),
                          "examples": [{"place": n, "before": before[n].get(k), "after": after[n].get(k)} for n in moved(k)[:15]]}
                      for k in ("traveller_reviews", "google_reviews")}
    result = {"experiment": "E7", "snapshot": ref(), "snapshot_commit": snap_commit, "later_commit": later,
              "places_in_both_databases": len(common), "tier_inputs_changed": inputs_changed,
              "tier_rules": f"{ref()}:config/tier_rules.json (both)", "data_files_changed_since_snapshot": len(changed_data),
              "tiers_before": dict(Counter(t for t in (tier(before, n) for n in names) if t)),
              "tiers_after": dict(Counter(t for t in (tier(after, n) for n in names) if t)),
              "in_both": len(both), "unchanged": same, "unchanged_share": round(same / len(both), 3) if both else None,
              "kappa_before_vs_after": round(cohen_kappa(a, b), 3) if both else None,
              "changed": changes,
              "new_in_a_tier": [{"place": n, "tier": tier(after, n), "traveller_reviews": after[n].get("traveller_reviews"),
                                 "google_reviews": after[n].get("google_reviews")} for n in new],
              "no_longer_in_a_tier": [{"place": n, "tier_before": tier(before, n),
                                       "now": after.get(n, {}).get("tier", "not in the database")} for n in gone]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e7_temporal_holdout.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = ["# E7: do the tiers hold up on later data? (pre-registered)", "",
             f"Snapshot `{ref()}` (`{snap_commit[:7]}`) against `{later[:7]}`, both with the snapshot's tier rules; "
             f"{len(changed_data)} data files changed in between.", "",
             f"* Tiers before: {result['tiers_before']}; after: {result['tiers_after']}.",
             f"* Places tiered in both: {len(both)}; tier unchanged: {same} ({100 * same / max(1, len(both)):.1f}%); "
             f"Cohen's kappa between the two: {result['kappa_before_vs_after']}.",
             f"* Newly in a tier: {len(new)} (to be labelled blind in H1; no accuracy is claimed for them).",
             f"* No longer in a tier: {len(gone)}.",
             f"* Places whose inputs changed: our review count {inputs_changed['traveller_reviews']['places']}, "
             f"Google review count {inputs_changed['google_reviews']['places']} (of {len(common)} places in both databases).",
             "", "## Changed tiers", "",
             "| Place | Before | After | Our reviews (before, after) | Google reviews (before, after) |", "|---|---|---|---|---|"]
    lines += [f"| {c['place']} | {c['before']} | {c['after']} | {c['traveller_reviews'][0]}, {c['traveller_reviews'][1]} | "
              f"{c['google_reviews'][0]}, {c['google_reviews'][1]} |" for c in changes] or ["| none | | | | |"]
    lines += ["", "## Newly in a tier", "", "| Place | Tier | Our reviews | Google reviews |", "|---|---|---:|---:|"]
    lines += [f"| {r['place']} | {r['tier']} | {r['traveller_reviews']} | {r['google_reviews']} |"
              for r in result["new_in_a_tier"]] or ["| none | | | |"]
    lines += ["", "## No longer in a tier", "", "| Place | Tier before | Now |", "|---|---|---|"]
    lines += [f"| {r['place']} | {r['tier_before']} | {r['now']} |" for r in result["no_longer_in_a_tier"]] or ["| none | | |"]
    (OUT / "e7_temporal_holdout.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:9]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
