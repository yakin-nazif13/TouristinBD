"""Experiment E2: how much do the published tiers and the person-agreement figures depend on the cut-offs,
and how much does the gem-score ranking depend on its weights?

Part A (tiers). The paper's tier rules (config/tier_rules.json v2026.2 in the frozen snapshot) are varied one
cut-off at a time and over a full grid. For every setting the snapshot's own tier code sorts the places of the
snapshot's own database, and the result is compared with the single annotator's 26 labels used in the paper
(including the three documented hand matches). This is a sensitivity analysis, NOT a search for better
cut-offs: the annotator's labels were also the paper's test labels, so picking the best setting here would be
tuning on the test set. Report the spread, not the maximum.

Part B (gem score). The gem score only orders candidates (Table IV); it does not decide tiers. Its five terms are
stored per candidate, so the score is recomputed here with each term left out in turn and with 1,000 random
re-weightings (Dirichlet around the declared weights), and the top-5 / top-10 overlap and Kendall tau with the
published order are reported.

    python research/experiments/tier_sensitivity.py
Writes research/results/e2_tier_sensitivity.json and .md (~2 minutes: it rebuilds the snapshot database once).
"""

from __future__ import annotations

import io
import itertools
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "research"))
from verify_paper_numbers import HAND_MATCHES, TIERS, cohen_kappa, js, ref  # noqa: E402

OUT = REPO / "research" / "results"

GRID = {
    ("popular", "google_reviews_at_least"): [500, 1000, 2000, 5000],
    ("popular", "official_list_and_traveller_reviews_at_least"): [10, 20, 50],
    ("gem", "google_reviews_at_most"): [50, 100, 200, 300],
    ("gem", "traveller_reviews_at_least"): [1, 2, 3],
}

# Runs inside the snapshot worktree: sort the places once per setting and print {setting index: {place: tier}}.
INNER = r"""
import copy, json, sys
from backend import db
from backend.routers import tiers
settings = json.loads(sys.stdin.read())
base = tiers.rules()
conn = db.connect()
out = []
for s in settings:
    r = copy.deepcopy(base)
    for (section, key), value in s:
        r[section][key] = value
    tiers.rules = lambda r=r: r
    for name in dir(tiers):            # clear any cached tier computation between settings
        f = getattr(tiers, name)
        if hasattr(f, "cache_clear"):
            f.cache_clear()
    out.append({p["name"]: p["tier"] for p in tiers.all_places(conn)})
print(json.dumps(out))
"""


def person_rows() -> list[dict]:
    rows = []
    for r in js("data/v2/results/tiers_vs_person.json")["rows"]:
        name = r.get("matched_as") or HAND_MATCHES.get(r["place"])
        if r["person"] in TIERS and name:
            rows.append({"person": r["person"], "name": name})
    return rows


def score(tiers_by_place: dict, rows: list[dict]) -> dict:
    pairs = [(r["person"], tiers_by_place.get(r["name"])) for r in rows]
    pairs = [(p, s) for p, s in pairs if s in TIERS]
    person, system = [p for p, _ in pairs], [s for _, s in pairs]
    out = {"n": len(pairs), "agree": sum(p == s for p, s in pairs),
           "kappa": round(cohen_kappa(person, system), 3) if len(set(person) | set(system)) > 1 else None}
    for t in TIERS:
        tp = sum(p == t and s == t for p, s in pairs)
        out[f"{t}_precision"] = round(tp / max(1, system.count(t)), 2)
        out[f"{t}_recall"] = round(tp / max(1, person.count(t)), 2)
    counts = pd.Series(list(tiers_by_place.values())).value_counts().to_dict()
    out["counts"] = {t: int(counts.get(t, 0)) for t in TIERS}
    return out


def part_a() -> dict:
    base = js("config/tier_rules.json")
    baseline = tuple(((sec, key), base[sec][key]) for sec, key in GRID)
    one_at_a_time = []
    for (sec, key), values in GRID.items():
        for v in values:
            if v == base[sec][key]:
                continue
            one_at_a_time.append(tuple(((s, k), v if (s, k) == (sec, key) else base[s][k]) for s, k in GRID))
    full = [tuple(zip(GRID.keys(), combo)) for combo in itertools.product(*GRID.values())]
    settings = [baseline] + one_at_a_time + full

    tmp = Path(tempfile.mkdtemp(prefix="tbd_e2_"))
    wt = tmp / "wt"
    subprocess.run(["git", "worktree", "add", "--detach", str(wt), ref()], cwd=REPO, check=True, capture_output=True)
    try:
        subprocess.run([sys.executable, "scripts/build_phase8_database.py"], cwd=wt, check=True, capture_output=True)
        res = subprocess.run([sys.executable, "-c", INNER], cwd=wt, input=json.dumps([list(map(list, s)) for s in settings]),
                             capture_output=True, text=True, check=True)
        sorted_places = json.loads(res.stdout.strip().splitlines()[-1])
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=REPO, capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)

    rows = person_rows()
    def label(s):
        return {f"{sec}.{key}": v for (sec, key), v in s}
    scored = [{"setting": label(s), **score(t, rows)} for s, t in zip(settings, sorted_places)]
    base_row, oat, grid = scored[0], scored[1:1 + len(one_at_a_time)], scored[1 + len(one_at_a_time):]
    kappas = [g["kappa"] for g in grid if g["kappa"] is not None]
    gems = [g["counts"]["gem"] for g in grid]
    return {"baseline": base_row, "one_at_a_time": oat,
            "grid": {"settings": len(grid), "kappa_min": min(kappas), "kappa_median": float(np.median(kappas)),
                     "kappa_max": max(kappas), "gem_count_min": min(gems), "gem_count_max": max(gems),
                     "gem_precision_min": min(g["gem_precision"] for g in grid),
                     "share_of_settings_with_gem_precision_1": round(np.mean([g["gem_precision"] == 1.0 for g in grid]), 3)},
            "grid_rows": grid}


def kendall_tau(a: list, b: list) -> float:
    pos = {x: i for i, x in enumerate(b)}
    items = [x for x in a if x in pos]
    conc = disc = 0
    for i, j in itertools.combinations(range(len(items)), 2):
        s = np.sign(pos[items[j]] - pos[items[i]])   # i comes before j in `a`: concordant if also in `b`
        conc += s > 0
        disc += s < 0
    return (conc - disc) / max(1, conc + disc)


def part_b() -> dict:
    gem = pd.read_csv(io.BytesIO(subprocess.run(["git", "show", f"{ref()}:data/phase4_gem_scores.csv"], cwd=REPO,
                                                 capture_output=True, check=True).stdout))
    report = js("data/phase4_gem_score_report.json")
    weights = report["weights_declared"]
    terms = list(weights)

    def rescore(w: dict) -> pd.Series:
        def one(r):
            used = [t for t in str(r["terms_used"]).split("|") if t in w and w[t] > 0 and pd.notna(r[f"term_{t}"])]
            tot = sum(w[t] for t in used)
            return sum(w[t] * r[f"term_{t}"] for t in used) / tot if tot else 0.0
        return gem.apply(one, axis=1)

    published = list(gem.sort_values("gem_score", ascending=False)["canonical_name"])
    check = rescore(weights)
    max_err = float((check - gem["gem_score"]).abs().max())

    def compare(scores: pd.Series) -> dict:
        order = list(gem.assign(s=scores).sort_values("s", ascending=False)["canonical_name"])
        return {"top5_overlap": len(set(order[:5]) & set(published[:5])),
                "top10_overlap": len(set(order[:10]) & set(published[:10])),
                "kendall_tau": round(kendall_tau(order, published), 3), "top5": order[:5]}

    ablations = {f"without {t}": compare(rescore({**weights, t: 0.0})) for t in terms}
    rng = np.random.default_rng(20261206)
    base = np.array([weights[t] for t in terms])
    draws = []
    for _ in range(1000):
        w = rng.dirichlet(base * 20)          # concentration 20: weights typically within about +-50% of declared
        draws.append(compare(rescore(dict(zip(terms, w)))))
    return {"declared_weights": weights, "rescoring_max_abs_error": round(max_err, 6),
            "published_top5": published[:5], "leave_one_term_out": ablations,
            "random_reweighting": {
                "draws": 1000, "concentration": 20,
                "top5_overlap_mean": round(np.mean([d["top5_overlap"] for d in draws]), 2),
                "top5_identical_share": round(np.mean([d["top5_overlap"] == 5 for d in draws]), 3),
                "top10_overlap_mean": round(np.mean([d["top10_overlap"] for d in draws]), 2),
                "kendall_tau_median": round(float(np.median([d["kendall_tau"] for d in draws])), 3),
                "kendall_tau_p05": round(float(np.percentile([d["kendall_tau"] for d in draws], 5)), 3),
                "gangamati_first_share": round(np.mean([d["top5"][0] == "Gangamati" for d in draws]), 3)}}


def main() -> int:
    a, b = part_a(), part_b()
    result = {"snapshot": ref(), "tiers": a, "gem_score": b}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "e2_tier_sensitivity.json").write_text(json.dumps(result, indent=1, ensure_ascii=False, default=str) + "\n",
                                                   encoding="utf-8")
    bl = a["baseline"]
    lines = ["# E2: sensitivity of the tiers and the gem score (paper snapshot)", "",
             "Not a search for better cut-offs: the person's labels are the paper's test labels.", "",
             f"Baseline (paper rules): {bl['counts']}, agreement {bl['agree']}/{bl['n']}, kappa {bl['kappa']}, "
             f"gem precision {bl['gem_precision']} recall {bl['gem_recall']}.", "",
             "## One cut-off at a time", "",
             "| Setting changed | Gems / lesser / popular | Scored | Agree | kappa | Gem P / R | Lesser P / R | Popular P / R |",
             "|---|---|---:|---:|---:|---|---|---|"]
    base_setting = bl["setting"]
    for r in a["one_at_a_time"]:
        changed = {k: v for k, v in r["setting"].items() if base_setting[k] != v} or {"(baseline)": ""}
        c = r["counts"]
        lines.append(f"| {', '.join(f'{k} = {v}' for k, v in changed.items())} | {c['gem']} / {c['lesser_known']} / "
                     f"{c['popular']} | {r['n']} | {r['agree']} | {r['kappa']} | {r['gem_precision']} / {r['gem_recall']} | "
                     f"{r['lesser_known_precision']} / {r['lesser_known_recall']} | {r['popular_precision']} / {r['popular_recall']} |")
    g = a["grid"]
    lines += ["", f"## Full grid ({g['settings']} settings)", "",
              f"kappa ranges {g['kappa_min']} to {g['kappa_max']} (median {g['kappa_median']}); the number of gems ranges "
              f"{g['gem_count_min']} to {g['gem_count_max']}; gem precision is 1.0 in {g['share_of_settings_with_gem_precision_1']:.0%} "
              f"of settings (lowest {g['gem_precision_min']}).", "",
              "## Gem score weights", "",
              f"Rescoring from the stored terms reproduces the published scores (max error {b['rescoring_max_abs_error']}).", "",
              "| Left out | Top-5 overlap | Top-10 overlap | Kendall tau | New top 5 |", "|---|---:|---:|---:|---|"]
    for k, v in b["leave_one_term_out"].items():
        lines.append(f"| {k} | {v['top5_overlap']} | {v['top10_overlap']} | {v['kendall_tau']} | {', '.join(v['top5'])} |")
    rr = b["random_reweighting"]
    lines += ["", f"1,000 random re-weightings around the declared weights: top-5 identical in {rr['top5_identical_share']:.0%}, "
              f"mean top-5 overlap {rr['top5_overlap_mean']}, mean top-10 overlap {rr['top10_overlap_mean']}, median Kendall "
              f"tau {rr['kendall_tau_median']} (5th percentile {rr['kendall_tau_p05']}); Gangamati ranks first in "
              f"{rr['gangamati_first_share']:.0%}."]
    (OUT / "e2_tier_sensitivity.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
