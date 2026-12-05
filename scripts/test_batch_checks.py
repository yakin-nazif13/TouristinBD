"""
Tests for the batch integrity checks (scripts/batch_checks.py) and how
add_reviews.py and the admin panel use them.

The headline test is the one the build plan names: a deliberately corrupted
batch must be caught and rejected, and nothing from it may reach the corpus.
Everything runs in a throwaway data folder, so the real corpus is never touched.

    .venv/bin/python scripts/test_batch_checks.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(REPO_ROOT))

import batch_checks as bc  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        PASSED.append(label)
        print(f"  PASS  {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))


BANGLA = "সাজেক ভ্যালি খুব সুন্দর জায়গা, মেঘের মধ্যে হাঁটার অনুভূতি অসাধারণ। রাতে ঠান্ডা লাগে।"
BANGLA_EN = "Sajek Valley is a very beautiful place, the feeling of walking in the clouds is amazing."


def clean_rows(n: int, start: int = 0) -> list[dict]:
    rows = []
    for i in range(start, start + n):
        bangla = i % 3 == 0
        rows.append({
            "review_id": f"R{i:04d}",
            "place_name": "Sajek Valley",
            "review_text": (BANGLA_EN if bangla else f"Lovely hill view number {i}, the road was rough but worth it."),
            "review_text_original": (f"{BANGLA} ({i})" if bangla else f"Lovely hill view number {i}, the road was rough but worth it."),
            "original_language": "bn" if bangla else "en",
            "source": "google_maps",
        })
    return rows


def mojibake(text: str) -> str:
    """What Bangla looks like after UTF-8 bytes are read as cp1252/Latin-1."""
    return text.encode("utf-8").decode("latin-1")


def test_row_rules() -> None:
    print("Row rules")
    flags = bc.row_flags(BANGLA_EN, BANGLA, "bn", True)
    check("clean Bangla review has no flags", flags == [], str(flags))
    flags = bc.row_flags("x", mojibake(BANGLA), "bn", True)
    check("mojibake Bangla is an encoding problem", "encoding" in flags, str(flags))
    flags = bc.row_flags("Visited so far �. Lovely place.", "Visited so far �. Lovely place.", "en", True)
    check("a lone lost emoji keeps the review", flags == ["lost_symbol"], str(flags))
    flags = bc.row_flags("Love�ly place", "Love�ly place", "en", True)
    check("a replacement character inside a word is an encoding problem", "encoding" in flags, str(flags))
    flags = bc.row_flags("Nice", "????? ???? ?????", "bn", True)
    check("Bangla turned into question marks is an encoding problem", "encoding" in flags, str(flags))
    garbled = "বহািেবহক েকঁ হকি েককরর, োকের েজবজে াাকািেঁে ি ক"
    check("heavily broken Bangla is set aside", "bangla_broken" in bc.row_flags("x", garbled, "bn", True))
    minor = BANGLA + " স্থাপত্যশিল  ়স্থান"
    flags = bc.row_flags("x", minor, "bn", True)
    check("one damaged word in a long review is only noted", "bangla_minor" in flags and "bangla_broken" not in flags,
          str(flags))
    check("no original column means translation_only", "translation_only" in bc.row_flags("Nice view", None, None, False))
    check("emoji-only is no_words", "no_words" in bc.row_flags("😍😍", "😍😍", None, True))
    check("control characters are an encoding problem", "encoding" in bc.row_flags("bad\x00text", "bad\x00text", "en", True))


def test_verdicts() -> None:
    print("\nBatch verdicts")
    df = pd.DataFrame(clean_rows(40))
    kept, quarantined, report = bc.check_batch(df, "clean")
    check("a clean batch passes", report.verdict == "pass", str(report.reasons))
    check("nothing is set aside from a clean batch", quarantined.empty and len(kept) == 40)
    check("review text is never changed", kept["review_text"].tolist() == df["review_text"].tolist()
          and kept["review_text_original"].tolist() == df["review_text_original"].tolist())
    check("every kept row is fingerprinted", kept["text_sha256"].str.len().eq(64).all())
    check("the fingerprint covers the reviewer's own words",
          kept["text_sha256"].iloc[0] == bc.fingerprint(df["review_text_original"].iloc[0]))

    corrupted = df.copy()
    corrupted.loc[:9, "review_text_original"] = corrupted.loc[:9, "review_text_original"].map(mojibake)
    kept, quarantined, report = bc.check_batch(corrupted, "corrupted")
    check("a corrupted batch is REJECTED", report.verdict == "reject", report.verdict)
    check("the rejection says why in plain words", any("encoding" in r for r in report.reasons), str(report.reasons))
    # Mis-decoding leaves plain-ASCII English unchanged, so only the Bangla rows
    # among the first ten (R0000, R0003, R0006, R0009) were actually damaged.
    check("exactly the damaged Bangla rows are set aside",
          sorted(quarantined["review_id"]) == ["R0000", "R0003", "R0006", "R0009"], str(sorted(quarantined["review_id"])))

    one_bad = df.copy()
    one_bad.loc[0, "review_text_original"] = mojibake(one_bad.loc[0, "review_text_original"])
    kept, quarantined, report = bc.check_batch(one_bad, "one_bad")
    check("one broken row in 40 holds the batch rather than rejecting it", report.verdict == "hold", report.verdict)
    check("...and only that row is set aside", len(quarantined) == 1 and len(kept) == 39)

    no_originals = df.drop(columns=["review_text_original", "original_language"])
    _, _, report = bc.check_batch(no_originals, "no_originals")
    check("a batch with no original text is HELD", report.verdict == "hold" and
          any("own words" in r for r in report.reasons), str(report.reasons))

    # Most Google Maps reviews are a star rating with no text: normal, never a reason to hold.
    rated = pd.DataFrame(clean_rows(10) + [dict(r, review_id=f"S{i}", review_text="", review_text_original=None,
                                                review_rating=4) for i, r in enumerate(clean_rows(30))])
    _, _, report = bc.check_batch(rated, "rating_only")
    check("a batch of mostly star-only ratings PASSES", report.verdict == "pass", str(report.reasons))
    check("...and they are counted as rating only, not as missing originals or empty text",
          report.flag_counts.get("rating_only") == 30 and "translation_only" not in report.flag_counts
          and "no_words" not in report.flag_counts, str(report.flag_counts))
    empty = rated.drop(columns=["review_rating"])
    _, _, report = bc.check_batch(empty, "empty")
    check("a batch of mostly empty rows with no rating is still HELD",
          report.verdict == "hold" and report.flag_counts.get("no_words") == 30, str(report.flag_counts))

    dupes = pd.DataFrame(clean_rows(10) + [dict(r, review_id=f"D{i}") for i, r in enumerate(clean_rows(10))])
    _, _, report = bc.check_batch(dupes, "dupes")
    check("a batch that repeats itself is HELD", report.verdict == "hold" and report.flag_counts.get("duplicate_text") == 10,
          str(report.flag_counts))

    sample = bc.spotcheck_sample(pd.DataFrame(clean_rows(40)).assign(integrity_flags=""))
    check("the spot-check sample has 20 rows and a column for the reader",
          len(sample) == 20 and {"looks_right", "note", "review_text_original"} <= set(sample.columns))


def test_fingerprints_and_drift(tmp: Path) -> None:
    print("\nFingerprints and drift")
    kept, _, _ = bc.check_batch(pd.DataFrame(clean_rows(5)), "fp")
    path = tmp / "real_reviews_fp.csv"
    kept.to_csv(path, index=False)
    check("untouched batch verifies", bc.verify_fingerprints(tmp) == [])
    altered = pd.read_csv(path)
    altered.loc[2, "review_text_original"] = "An AI rewrote this review."
    altered.to_csv(path, index=False)
    problems = bc.verify_fingerprints(tmp)
    check("a rewritten review is caught by its fingerprint", len(problems) == 1 and "R0002" in problems[0], str(problems))
    path.unlink()

    calm = bc.grounding_drift({"grounding": {"drop_rate": 0.05}}, {"grounding": {"drop_rate": 0.10}})
    alarm = bc.grounding_drift({"grounding": {"drop_rate": 0.05}}, {"grounding": {"drop_rate": 0.40}})
    check("a small change in grounding drop rate is not an alarm", calm is None)
    check("a jump in grounding drop rate raises the alarm", alarm is not None and "40%" in alarm, str(alarm))
    check("no previous run, no alarm", bc.grounding_drift(None, {"grounding": {"drop_rate": 0.9}}) is None)


def run_add(tmp: Path, csv: Path, name: str, *extra: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "TOURISTINBD_DATA_DIR": str(tmp), "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, str(SCRIPTS / "add_reviews.py"), str(csv), "--name", name,
                           "--source", "google_maps", "--no-preprocess", *extra],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=REPO_ROOT)


def test_add_reviews(tmp: Path) -> None:
    print("\nadd_reviews.py end to end (throwaway data folder)")
    clean_csv = tmp / "export_clean.csv"
    pd.DataFrame(clean_rows(30)).to_csv(clean_csv, index=False)
    r = run_add(tmp, clean_csv, "clean_batch")
    check("a clean export is added", r.returncode == 0 and (tmp / "real_reviews_clean_batch.csv").exists(), r.stdout[-400:])
    written = pd.read_csv(tmp / "real_reviews_clean_batch.csv")
    check("the batch file carries flags and fingerprints", {"integrity_flags", "text_sha256"} <= set(written.columns))
    check("Bangla survives the import byte for byte",
          written["review_text_original"].iloc[0] == pd.DataFrame(clean_rows(1))["review_text_original"].iloc[0])
    check("its report and spot-check are written",
          (tmp / "batch_reports" / "clean_batch.json").exists() and (tmp / "batch_reports" / "clean_batch_spotcheck.csv").exists())


    bad = pd.DataFrame(clean_rows(30, start=100))
    bad.loc[:9, "review_text_original"] = bad.loc[:9, "review_text_original"].map(mojibake)
    bad_csv = tmp / "export_corrupted.csv"
    bad.to_csv(bad_csv, index=False)
    r = run_add(tmp, bad_csv, "corrupted_batch")
    check("a corrupted export is REJECTED by add_reviews", r.returncode == 1 and "REJECTED" in r.stdout, r.stdout[-400:])
    check("nothing from the corrupted export reaches the corpus",
          not (tmp / "real_reviews_corrupted_batch.csv").exists()
          and not (tmp / "held_batches" / "real_reviews_corrupted_batch.csv").exists())
    report = json.loads((tmp / "batch_reports" / "corrupted_batch.json").read_text(encoding="utf-8"))
    check("the rejected rows are kept aside for inspection",
          report["verdict"] == "reject" and (tmp / "batch_reports" / "corrupted_batch_quarantine.csv").exists())

    held_csv = tmp / "export_no_originals.csv"
    pd.DataFrame(clean_rows(20, start=200)).drop(columns=["review_text_original", "original_language"]).to_csv(held_csv, index=False)
    r = run_add(tmp, held_csv, "held_batch")
    check("a suspicious export is HELD, not added", r.returncode == 2 and not (tmp / "real_reviews_held_batch.csv").exists()
          and (tmp / "held_batches" / "real_reviews_held_batch.csv").exists(), r.stdout[-400:])
    r = run_add(tmp, held_csv, "held_batch")
    check("the same batch name cannot be imported twice", r.returncode == 1)

    dry = run_add(tmp, bad_csv, "dry_batch", "--dry-run")
    check("--dry-run reports the verdict and writes nothing", dry.returncode == 0 and "REJECT" in dry.stdout
          and not (tmp / "batch_reports" / "dry_batch.json").exists(), dry.stdout[-300:])

    accept_csv = tmp / "export_accept.csv"
    pd.DataFrame(clean_rows(20, start=300)).drop(columns=["review_text_original", "original_language"]).to_csv(accept_csv, index=False)
    r = run_add(tmp, accept_csv, "accepted_batch", "--accept-warnings")
    check("--accept-warnings adds a held batch", r.returncode == 0 and (tmp / "real_reviews_accepted_batch.csv").exists())


def test_apify_columns() -> None:
    print("\nA real Google Maps export's columns")
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        # The shape Apify's Google Maps reviews actor really returns: the place as `title`, the
        # REVIEWER as `name`, and two ratings and two links. Each field must come from one column.
        apify_csv = tmp / "export_apify.csv"
        pd.DataFrame([{"reviewId": f"AP{i}", "title": "Sajek Valley", "name": f"Reviewer {i}", "stars": 5, "rating": 4.6,
                       "reviewUrl": f"https://maps.example/review/{i}", "url": "https://maps.example/place",
                       "text": f"Clouds below the resort at sunrise, day {i}.", "textTranslated": None,
                       "originalLanguage": "en", "language": "en", "publishedAtDate": "2026-12-01T08:00:00Z"}
                      for i in range(5)]).to_csv(apify_csv, index=False)
        r = run_add(tmp, apify_csv, "apify_shape")
        check("an export with both a place title and a reviewer name imports", r.returncode == 0, (r.stdout + r.stderr)[-600:])
        if r.returncode == 0:
            got = pd.read_csv(tmp / "real_reviews_apify_shape.csv")
            check("the place comes from the title, never the reviewer's name",
                  set(got["place_name"]) == {"Sajek Valley"}, str(set(got["place_name"])))
            check("the review's own stars and link are used", set(got["review_rating"]) == {5}
                  and got["source_url"].str.contains("/review/").all(), str(got[["review_rating", "source_url"]].head(2)))


def test_moves(tmp: Path) -> None:
    print("\nAccept, undo, restore and the ledger")
    bc.accept_held("held_batch", tmp)
    check("accepting moves a held batch into the corpus", (tmp / "real_reviews_held_batch.csv").exists()
          and not (tmp / "held_batches" / "real_reviews_held_batch.csv").exists())
    bc.undo("clean_batch", tmp)
    check("undo takes a batch out of the corpus", not (tmp / "real_reviews_clean_batch.csv").exists())
    check("...without deleting it", (tmp / "batch_trash" / "real_reviews_clean_batch.csv").exists())
    try:
        bc.undo("clean_batch", tmp)
        check("undoing twice is refused", False)
    except FileNotFoundError:
        check("undoing twice is refused", True)
    bc.restore("clean_batch", tmp)
    check("restore puts it back", (tmp / "real_reviews_clean_batch.csv").exists())
    ledger = bc.read_ledger(tmp)
    check("the ledger records every step in order",
          ledger["status"].tolist() == ["added", "rejected", "held", "added", "accepted", "undone", "restored"],
          str(ledger["status"].tolist()))
    states = {b["batch"]: b["state"] for b in bc.list_batches(tmp)}
    check("list_batches knows where each batch is", states.get("clean_batch") == "in corpus"
          and states.get("held_batch") == "in corpus", str(states))


def test_admin_api(tmp: Path) -> None:
    print("\nAdmin panel routes")
    from fastapi.testclient import TestClient
    from backend import admin_auth
    from backend.main import app
    import backend.routers.admin as admin_router

    saved = bc.DATA_DIR
    bc.DATA_DIR = tmp
    admin_router._rerun_phase2 = lambda label: admin_router._batch_job.update(state="done")
    client = TestClient(app)
    try:
        check("batches need a signed-in owner", client.get("/api/admin/batches").status_code == 401)
        token, _ = admin_auth.sessions.create("owner@example.com")
        h = {"Authorization": f"Bearer {token}"}
        body = client.get("/api/admin/batches", headers=h).json()
        check("the batch list shows verdicts", any(b["batch"] == "clean_batch" and b["verdict"] == "pass" for b in body["items"]))
        spot = client.get("/api/admin/batches/clean_batch/spotcheck", headers=h)
        check("the spot-check sample is readable in admin", spot.status_code == 200 and len(spot.json()["items"]) == 20)
        r = client.post("/api/admin/batches/clean_batch/undo", headers=h)
        check("one click undoes a batch", r.status_code == 202 and (tmp / "batch_trash" / "real_reviews_clean_batch.csv").exists())
        check("the ledger names the owner who did it", bc.read_ledger(tmp)["by"].iloc[-1] == "owner@example.com")
        r = client.post("/api/admin/batches/clean_batch/restore", headers=h)
        check("one click restores it", r.status_code == 202 and (tmp / "real_reviews_clean_batch.csv").exists())
        check("an unknown action is refused", client.post("/api/admin/batches/clean_batch/delete", headers=h).status_code == 404)
        check("a path-like batch name is refused",
              client.get("/api/admin/batches/..%2Fsecrets/spotcheck", headers=h).status_code in (404, 422))
        admin_auth.sessions.revoke(token)
    finally:
        bc.DATA_DIR = saved


def main() -> int:
    test_row_rules()
    test_verdicts()
    test_apify_columns()
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        test_fingerprints_and_drift(tmp)
        test_add_reviews(tmp)
        test_moves(tmp)
        test_admin_api(tmp)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for label in FAILED:
            print(f"  - {label}")
        return 1
    print("All batch integrity tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
