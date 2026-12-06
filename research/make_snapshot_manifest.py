"""Write research/paper_snapshot_manifest.json: every input and output of the 4 Dec 2026 draft, with hashes.

For each file in the frozen paper snapshot that the paper's numbers come from, it records the git blob id,
the SHA-256 of the bytes, the size and (for CSV) the row count. Anyone can rerun it and compare: a single
changed byte changes the hash. It also records whether the latest commit still has the same file, so the
manifest shows at a glance which research files later pipeline runs have changed.

    python research/make_snapshot_manifest.py
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "research"))
from verify_paper_numbers import SNAPSHOT_COMMIT, ref  # noqa: E402

# (role, path) for everything the paper's tables and figures are computed from.
FILES = [
    ("raw batch", "data/real_reviews_all_trimmed.csv"),
    ("raw batch", "data/real_reviews_bangla_runs.csv"),
    ("raw batch", "data/real_reviews_batch1.csv"),
    ("raw batch", "data/real_reviews_booking_batch1.csv"),
    ("raw batch", "data/real_reviews_visitor_20261123.csv"),
    ("raw batch", "data/real_reviews_yt_20261203.csv"),
    ("batch ledger", "data/batch_ledger.csv"),
    ("place list", "data/place_names.csv"),
    ("corpus", "data/processed_reviews.csv"),
    ("corpus report", "data/phase2_report.md"),
    ("language labels", "data/phase3_language_labels.csv"),
    ("language report", "data/phase3_language_report.json"),
    ("topics", "data/topics_summary.csv"),
    ("topics", "data/reviews_with_topics.csv"),
    ("topics", "data/topic_centroids.npz"),
    ("topic names (Gemini)", "data/stage1_topic_interpretations.json"),
    ("preferences (Gemini)", "data/topic_preferences.json"),
    ("topic-preference links", "data/topic_preference_mapping.json"),
    ("topic-preference links", "data/topic_preference_secondary.csv"),
    ("long-tail rule", "data/long_tail_flags.json"),
    ("two-way check", "data/phase5_validation_report.json"),
    ("human check sample", "data/phase5_manual_review_sample.csv"),
    ("human labels", "data/human_labels/labels_farhan.csv"),
    ("human labels", "data/human_labels/labels_rifat.csv"),
    ("human labels", "data/human_labels/labels_unaiza.csv"),
    ("human labels", "data/human_labels/labels_yakin.csv"),
    ("human check report", "data/phase5_human_validation_report.json"),
    ("size test", "data/phase6_sensitivity_report.json"),
    ("preference table", "data/phase7_preference_frequency.csv"),
    ("mentions", "data/phase4_mentions.csv"),
    ("extraction report", "data/phase4_extraction_report.json"),
    ("entities", "data/phase4_entities.csv"),
    ("entity spellings", "data/phase4_entity_variants.csv"),
    ("resolution gold", "data/entity_resolution_gold.csv"),
    ("resolution report", "data/phase4_resolution_report.json"),
    ("visibility", "data/phase4_gazetteer.csv"),
    ("gem scores", "data/phase4_gem_scores.csv"),
    ("gem score report", "data/phase4_gem_score_report.json"),
    ("tier rules", "config/tier_rules.json"),
    ("fragility", "data/fragility_flags.csv"),
    ("official lists", "data/official_register_report.json"),
    ("coverage", "data/coverage_report.json"),
    ("audiences", "data/phase4_audience_report.json"),
    ("translation loss", "data/translation_loss_pairs.csv"),
    ("translation loss", "data/translation_loss_report.json"),
    ("tier labels (person)", "data/gold/tier_examples_unaiza.csv"),
    ("tier comparison", "data/v2/results/tiers_vs_person.json"),
    ("discovery check (person)", "data/gold/discovery_check_unaiza.csv"),
    ("discovery check", "data/v2/results/discovery_check.json"),
    ("Banglish check (person)", "data/gold/banglish_detector_check_unaiza.csv"),
    ("confidence intervals", "data/v2/results/confidence_intervals.json"),
    ("gold set annotations", "data/gold/annotations/farhan.jsonl"),
    ("gold set annotations", "data/gold/annotations/rifat.jsonl"),
    ("gold set annotations", "data/gold/annotations/yakin.jsonl"),
    ("gold set agreement", "data/gold/gold_agreement_report.json"),
    ("readers vs gold", "data/v2/results/extractors_vs_human_gold.json"),
    ("readers vs AI reference", "data/v2/results/teacher_vs_gold_v2026.3.json"),
    ("readers vs AI reference", "data/v2/results/baseline_vs_gold.json"),
    ("Gemini reading log", "data/v2/understand_log_v2026.3.json"),
    ("student model results", "data/v2/student_results.zip"),
    ("results summary", "docs/PAPER_RESULTS.md"),
]


def git_bytes(rev: str, path: str) -> bytes | None:
    res = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=REPO, capture_output=True)
    return res.stdout if res.returncode == 0 else None


def main() -> int:
    commit = subprocess.run(["git", "rev-parse", ref() + "^{commit}"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    rows = []
    for role, path in FILES:
        data = git_bytes(ref(), path)
        if data is None:
            rows.append({"role": role, "path": path, "missing": True})
            continue
        blob = subprocess.run(["git", "rev-parse", f"{ref()}:{path}"], cwd=REPO, capture_output=True, text=True).stdout.strip()
        entry = {"role": role, "path": path, "git_blob": blob, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        if path.endswith(".csv"):
            import pandas as pd
            try:
                entry["rows"] = int(len(pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)))
            except Exception as exc:  # noqa: BLE001 - a malformed CSV is worth recording, not crashing on
                entry["rows"] = f"unreadable: {type(exc).__name__}"
        # Compare git's stored copies (a Windows checkout rewrites line endings on disk, so file bytes differ).
        head = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"HEAD:{path}"], cwd=REPO,
                              capture_output=True, text=True).stdout.strip()
        entry["in_HEAD_now"] = "same" if head == blob else "changed since" if head else "deleted since"
        rows.append(entry)
    out = {"snapshot_ref": ref(), "commit": commit, "short": SNAPSHOT_COMMIT,
           "note": "Inputs and outputs of the IEEE-format professor-review draft of 4 Dec 2026. sha256 is of the bytes stored in git "
                   "(LF line endings). 'in_HEAD_now' compares git's copy at the snapshot with the latest commit when this "
                   "manifest was written; later pipeline runs change many outputs.",
           "files": rows}
    path = REPO / "research" / "paper_snapshot_manifest.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    changed = sum(r.get("in_HEAD_now") == "changed since" for r in rows)
    missing = [r["path"] for r in rows if r.get("missing")]
    print(f"{len(rows)} files; {changed} changed since the snapshot; missing in snapshot: {missing or 'none'}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
