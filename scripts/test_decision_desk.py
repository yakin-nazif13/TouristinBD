"""Tests for decision_desk.py: each decision lands where the real readers look.

    .venv/bin/python scripts/test_decision_desk.py
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
from pathlib import Path

import pandas as pd

FAILED: list[str] = []
HERE = Path(__file__).resolve().parent


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def main() -> int:
    print("decision_desk")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        os.environ["TOURISTINBD_DATA_DIR"] = tmp
        sys.path.insert(0, str(HERE))
        vq = importlib.reload(importlib.import_module("verification_queue"))
        desk = importlib.reload(importlib.import_module("decision_desk"))
        rec = importlib.reload(importlib.import_module("reconcile_official_list"))
        unl = importlib.reload(importlib.import_module("discover_unlisted_places"))

        pd.DataFrame({"entity_id": ["E1", "E2"], "canonical_name": ["Gangamati", "চর X"],
                      "entity_type": ["PLACE", "PLACE"], "gem_score": ["0.9", "0.5"], "visibility": ["V0", "V0"],
                      "n_reviews": ["12", "3"], "n_mentions": ["20", "3"], "state": ["candidate"] * 2,
                      "publishable": ["False"] * 2, "decided_by": ["", ""], "decided_at_utc": ["", ""],
                      "reason": ["", ""], "divisions": ["Barishal|Khulna", ""], "n_evidence": ["1", "1"],
                      "example_evidence": ["গঙ্গামতির চর সুন্দর", "x"], "example_found_in": ["Kotka", "y"]}
                     ).to_csv(folder / "phase4_verification_queue.csv", index=False)
        official = pd.DataFrame({"district": ["Chattogram", "Chattogram"],
                                 "official_title": ["পতেঙ্গা সমুদ্র সৈকত", "ফয়েজ লেক"],
                                 "traveller_id": ["Patenga Sea Beach", "Foy's Lake"],
                                 "traveller_name": ["Patenga Sea Beach", "Foy's Lake"],
                                 "traveller_kind": ["reviewed_place"] * 2, "matched_form": ["Patenga", "Foys"],
                                 "score": ["88.0", "71.5"], "decision": ["pending", "pending"], "reason": ["", ""]})
        official.to_csv(folder / "official_matches_review.csv", index=False)
        unlisted = pd.DataFrame({"candidate": ["চর আলেকজান্ডার", "দুপুর", "কুয়াকাটা"],
                                 "phonetic_key": ["chr alkjndr", "dpr", "kykt"],
                                 "spellings": ["চর আলেকজান্ডার", "দুপুর", "কুয়াকাটা"], "pattern": ["char", "pur", "x"],
                                 "n_reviews": ["2", "9", "40"], "n_mentions": ["2", "9", "40"],
                                 "top_district": ["Lakshmipur", "", "Patuakhali"], "district_share": ["1.0", "", "1.0"],
                                 "found_in": ["a", "b", "c"], "status": ["new", "new", "reviewed place"],
                                 "known_as": ["", "", "Kuakata"], "example_review_id": ["r1", "r2", "r3"],
                                 "example_sentence": ["...", "...", "..."], "decision": ["pending", "pending", "known"],
                                 "reason": ["", "", ""]})
        unlisted.to_csv(folder / "unlisted_place_candidates.csv", index=False)

        items = desk.all_items()
        check("all three lists load", [len(items[t]) for t in ("gems", "official", "unlisted")] == [2, 2, 2],
              str({t: len(v) for t, v in items.items()}))
        check("known names are hidden", "kykt" not in {i["key"] for i in items["unlisted"]})
        check("new names are sorted by reviews, most first",
              [i["key"] for i in items["unlisted"]] == ["dpr", "chr alkjndr"])

        # refusals
        for name, args in [("a reason is required", ("gems", "E1", "verified", " ")),
                           ("'candidate' is not a decision", ("gems", "E1", "candidate", "x")),
                           ("an unknown gem is refused", ("gems", "E9", "verified", "x")),
                           ("only accept/reject on the CSV lists", ("unlisted", "dpr", "maybe", "x")),
                           ("a known row cannot be decided", ("unlisted", "kykt", "accept", "x"))]:
            try:
                desk.save(*args, by="yakin")
                check(name, False, "was saved")
            except desk.Refused:
                check(name, True)

        # 9a: through the real log
        desk.save("gems", "E1", "sensitive", "fragile char", by="yakin")
        state = vq.current_states(vq.read_log()).get("E1", {})
        check("9a goes to the verification log with who and why",
              state.get("state") == "sensitive" and state.get("decided_by") == "yakin"
              and state.get("reason") == "fragile char", str(state))
        check("9a shows the saved decision on reload", desk.gem_items()[0]["decision"] == "sensitive")
        check("the queue CSV itself is not edited",
              pd.read_csv(folder / "phase4_verification_queue.csv", dtype=str, keep_default_na=False)
              ["state"].tolist() == ["candidate", "candidate"])

        # 9b: one row changes, and reconcile reads decision and reason
        before = (folder / "official_matches_review.csv").read_text(encoding="utf-8").splitlines()
        desk.save("official", "Chattogram␟পতেঙ্গা সমুদ্র সৈকত␟Patenga Sea Beach",
                  "accept", "same beach, Bangla name", by="yakin")
        after = (folder / "official_matches_review.csv").read_text(encoding="utf-8").splitlines()
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        check("9b changes exactly one row", changed == [1] and len(before) == len(after), str(changed))
        key = ("Chattogram", "পতেঙ্গা সমুদ্র সৈকত", "Patenga Sea Beach")
        check("reconcile reads the 9b decision", rec.load_decisions().get(key) == "accept")
        check("reconcile keeps the 9b reason on a re-run",
              rec.load_reasons().get(key) == "same beach, Bangla name")

        # 9c: one row changes, and a re-run of discovery keeps decision and reason
        before = (folder / "unlisted_place_candidates.csv").read_text(encoding="utf-8").splitlines()
        desk.save("unlisted", "dpr", "reject", "ordinary word (noon)", by="yakin")
        after = (folder / "unlisted_place_candidates.csv").read_text(encoding="utf-8").splitlines()
        changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        check("9c changes exactly one row", changed == [2], str(changed))
        found = unlisted.drop(columns=["decision", "reason"])
        merged = unl.merge_decisions(found).set_index("phonetic_key")
        check("discovery re-run keeps the 9c decision and reason",
              merged.at["dpr", "decision"] == "reject" and merged.at["dpr", "reason"] == "ordinary word (noon)")
        check("undecided names stay pending", merged.at["chr alkjndr", "decision"] == "pending")

    print(f"\n{len(FAILED)} check(s) failed: {', '.join(FAILED)}" if FAILED else "\nall checks passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
