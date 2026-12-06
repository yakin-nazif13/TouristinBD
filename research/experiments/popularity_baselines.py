"""Experiment E6 (pre-registered in research/PREREGISTRATION.md): do the tiers beat popularity alone?

The draft compares its tiers (popular / lesser-known / hidden gem) with one person's labels on 26 places:
18/26 agree, kappa 0.479. A tier rule is only worth its complexity if it beats the obvious shortcut, the number
of reviews. On the same 26 places, the same person labels and the same three documented hand matches:

  B1  Google review count alone, with the draft's own cut-offs (popular >= 1,000; gem <= 100).
  B2  Google review count alone, ranked, with the class counts the system produced (as many gems and popular
      places as the system named among the 26), so class balance cannot explain a difference.
  B3  the number of reviews in our own data alone, ranked, with the same class counts.
  A place with no Google count counts as 0 (B1, B2); sensitivity B1': it is lesser-known instead. Ties in a
  ranking are broken by place name.

Measures: Cohen's kappa, accuracy, gem precision and recall; 95% percentile bootstrap intervals (5,000
resamples of places) and the paired bootstrap of the kappa difference, system minus baseline. A difference
whose interval includes 0 is "no detectable difference".

Needs the snapshot's database: rebuilt in a temporary git worktree with the snapshot's own build script and
tier code (about 2 minutes), as research/verify_paper_numbers.py --tiers does. Seed 20261206.

    python research/experiments/popularity_baselines.py
Writes research/results/e6_popularity_baselines.json and .md.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "research"))
from verify_paper_numbers import HAND_MATCHES, TIERS, cohen_kappa, js, ref  # noqa: E402

OUT = REPO / "research" / "results"
SEED = 20261206
BOOT = 5000
POPULAR_AT, GEM_AT = 1000, 100      # the snapshot's config/tier_rules.json (checked below)


def snapshot_places() -> dict[str, dict]:
    """Rebuild the snapshot's database in a temporary worktree; every place with its tier and counts."""
    tmp = Path(tempfile.mkdtemp(prefix="tbd_e6_"))
    wt = tmp / "wt"
    subprocess.run(["git", "worktree", "add", "--detach", str(wt), ref()], cwd=REPO, check=True, capture_output=True)
    try:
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


def the_26(places: dict[str, dict]) -> list[dict]:
    """The draft's 26 places, built exactly as verify_paper_numbers.person_checks does."""
    tv = js("data/v2/results/tiers_vs_person.json")
    rows = [r for r in tv["rows"] if r["person"] in TIERS and r["system"] in TIERS]
    stale = [r["matched_as"] for r in rows if places.get(r["matched_as"], {}).get("tier") != r["system"]]
    if stale:
        raise SystemExit(f"the comparison file's tiers differ from the rebuilt snapshot's: {stale}")
    for r in tv["rows"]:
        if r["place"] in HAND_MATCHES and r["person"] in TIERS:
            tier = places.get(HAND_MATCHES[r["place"]], {}).get("tier")
            if tier in TIERS:
                rows.append({**r, "system": tier, "matched_as": HAND_MATCHES[r["place"]]})
    if len(rows) != 26:
        raise SystemExit(f"expected the draft's 26 places, found {len(rows)}")
    for r in rows:
        p = places[r["matched_as"]]
        r["google_reviews"], r["traveller_reviews"] = p["google_reviews"], int(p["traveller_reviews"] or 0)
    return rows


def by_cutoffs(g: int | None, missing: str) -> str:
    if g is None:
        if missing == "lesser_known":
            return "lesser_known"
        g = 0
    return "popular" if g >= POPULAR_AT else "gem" if g <= GEM_AT else "lesser_known"


def by_rank(values: list[float], names: list[str], k_gem: int, k_pop: int) -> list[str]:
    order = sorted(range(len(values)), key=lambda i: (values[i], names[i]))
    out = ["lesser_known"] * len(values)
    for i in order[:k_gem]:
        out[i] = "gem"
    for i in order[len(order) - k_pop:]:
        out[i] = "popular"
    return out


def measures(person: list[str], pred: list[str]) -> dict:
    tp = sum(p == "gem" and s == "gem" for p, s in zip(person, pred))
    said, real = sum(s == "gem" for s in pred), sum(p == "gem" for p in person)
    return {"kappa": round(cohen_kappa(person, pred), 3),
            "accuracy": round(sum(p == s for p, s in zip(person, pred)) / len(person), 3),
            "agree": f"{sum(p == s for p, s in zip(person, pred))}/{len(person)}",
            "gem_precision": round(tp / said, 3) if said else None, "gem_recall": round(tp / real, 3) if real else None,
            "predicted": {t: sum(s == t for s in pred) for t in TIERS}}


def main() -> int:
    rules = js("config/tier_rules.json")
    if (rules["popular"]["google_reviews_at_least"], rules["gem"]["google_reviews_at_most"]) != (POPULAR_AT, GEM_AT):
        raise SystemExit("the snapshot's cut-offs are not the ones this script assumes")
    print("Rebuilding the snapshot's database (about 2 minutes)...", flush=True)
    rows = the_26(snapshot_places())
    names = [r["matched_as"] for r in rows]
    person, system = [r["person"] for r in rows], [r["system"] for r in rows]
    k_gem, k_pop = system.count("gem"), system.count("popular")
    google = [r["google_reviews"] for r in rows]
    preds = {
        "system (draft's tiers)": system,
        "B1 Google count, draft cut-offs": [by_cutoffs(g, "zero") for g in google],
        "B1' as B1, no Google count = lesser-known": [by_cutoffs(g, "lesser_known") for g in google],
        "B2 Google count, system's class counts": by_rank([g or 0 for g in google], names, k_gem, k_pop),
        "B3 our review count, system's class counts": by_rank([r["traveller_reviews"] for r in rows], names, k_gem, k_pop),
    }
    point = {name: measures(person, p) for name, p in preds.items()}

    rng = np.random.default_rng(SEED)
    n = len(rows)
    boot = {name: [] for name in preds}
    diffs = {name: [] for name in preds if not name.startswith("system")}
    for _ in range(BOOT):
        idx = rng.integers(0, n, n)
        a = [person[i] for i in idx]
        ks = {}
        for name, p in preds.items():
            b = [p[i] for i in idx]
            ks[name] = cohen_kappa(a, b) if len(set(a) | set(b)) > 1 else None
            if ks[name] is not None:
                boot[name].append(ks[name])
        s = ks["system (draft's tiers)"]
        for name in diffs:
            if s is not None and ks[name] is not None:
                diffs[name].append(s - ks[name])
    ci = lambda v: [round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)]
    for name in preds:
        point[name]["kappa_95"] = ci(boot[name])
    paired = {}
    for name, v in diffs.items():
        lo, hi = ci(v)
        paired[name] = {"system_minus_baseline": round(point["system (draft's tiers)"]["kappa"] - point[name]["kappa"], 3),
                        "ci_95": [lo, hi],
                        "verdict": "system better" if lo > 0 else "baseline better" if hi < 0 else "no detectable difference"}

    result = {"experiment": "E6", "snapshot": ref(), "seed": SEED, "bootstrap": BOOT, "places": n,
              "class_counts_used_by_B2_B3": {"gem": k_gem, "popular": k_pop},
              "places_without_google_count": sum(g is None for g in google),
              "measures": point, "paired_kappa_difference": paired,
              "rows": [{k: r.get(k) for k in ("place", "matched_as", "person", "system", "google_reviews", "traveller_reviews")}
                       | {name: p[i] for name, p in preds.items() if not name.startswith("system")}
                       for i, r in enumerate(rows)]}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e6_popularity_baselines.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = ["# E6: do the tiers beat popularity alone? (paper snapshot, pre-registered)", "",
             f"Snapshot `{ref()}`; the draft's 26 places and person labels; {BOOT:,} bootstrap resamples; seed {SEED}. "
             f"B2 and B3 name {k_gem} gems and {k_pop} popular places, as the system does. "
             f"{result['places_without_google_count']} of the 26 have no Google count.", "",
             "| Method | Agree | Cohen's kappa (95% CI) | Gem precision | Gem recall | Predicted gem / lesser-known / popular |",
             "|---|---|---|---:|---:|---|"]
    for name, m in point.items():
        pr = lambda v: "n/a" if v is None else f"{v:.2f}"
        lines.append(f"| {name} | {m['agree']} | {m['kappa']:.3f} ({m['kappa_95'][0]:.2f} to {m['kappa_95'][1]:.2f}) | "
                     f"{pr(m['gem_precision'])} | {pr(m['gem_recall'])} | "
                     f"{m['predicted']['gem']} / {m['predicted']['lesser_known']} / {m['predicted']['popular']} |")
    lines += ["", "Paired bootstrap, system kappa minus baseline kappa:", "",
              "| Baseline | Difference | 95% CI | Verdict |", "|---|---:|---|---|"]
    for name, d in paired.items():
        lines.append(f"| {name} | {d['system_minus_baseline']:+.3f} | {d['ci_95'][0]:+.2f} to {d['ci_95'][1]:+.2f} | {d['verdict']} |")
    (OUT / "e6_popularity_baselines.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
