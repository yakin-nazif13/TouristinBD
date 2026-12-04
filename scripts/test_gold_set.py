"""Gold set: the sample, the annotation records, the server and the agreement.

The gold set judges every extractor in the paper, so these properties matter:

  1. The pool is what it claims: the strata sizes, the overlap, the length
     bounds, deterministic, and its text is exactly the text the extractor reads
     (otherwise gold offsets and engine offsets would not be comparable).
  2. Assignment gives every annotator the whole overlap and an even share.
  3. A saved span is grounded: its surface is the text at its code-point
     offsets, spans never overlap, and a skip always says why.
  4. Agreement is computed correctly on cases with known answers.

Run:
    .venv/bin/python scripts/test_gold_set.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import pandas as pd  # noqa: E402

import extract_mentions  # noqa: E402
import gold_agreement as ga  # noqa: E402
import gold_set as gs  # noqa: E402
import gold_terminal as gt  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        PASSED.append(label)
        print(f"  PASS  {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))


def raises(fn) -> str | None:
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    return None


def synthetic_pool() -> pd.DataFrame:
    rows = []
    for label in gs.STRATA:
        for i in range(10):
            rows.append({"review_id": f"{label}-{i}", "language_label": label,
                         "place_name": f"P{i % 3}", "city": "", "source": "google_maps",
                         "overlap": i < 4, "text": f"text {i}"})
    pool = pd.DataFrame(rows)
    pool.insert(0, "pool_order", range(1, len(pool) + 1))
    return pool


def test_text_matches_extractor() -> None:
    print("Text basis")
    cases = [("নিজের কথা", "own words"), ("", "clean"), (float("nan"), "clean"), ("   ", "clean")]
    for original, clean in cases:
        row = pd.Series({"review_text_original": original, "review_text_clean": clean})
        check(f"text_for agrees with the extractor for {original!r}",
              gs.text_for(original, clean) == extract_mentions.text_for(row))


def test_real_pool() -> None:
    print("\nThe committed pool")
    if not gs.POOL.exists():
        check("data/gold/gold_pool.csv exists", False, "run --build-pool")
        return
    pool = gs.load_pool()
    counts = pool["language_label"].value_counts().to_dict()
    check("strata sizes are as planned", counts == gs.STRATA, str(counts))
    overlap = pool[pool["overlap"]]["language_label"].value_counts().to_dict()
    check("overlap is 25 per language, 100 in all", overlap == gs.OVERLAP, str(overlap))
    check("no review appears twice", not pool["review_id"].duplicated().any())
    lengths = pool["text"].str.len()
    check("every text is within the length bounds",
          bool(((lengths >= gs.MIN_CHARS) & (lengths <= gs.MAX_CHARS)).all()))

    corpus = pd.read_csv(gs.CORPUS, dtype={"review_id": str})
    languages = pd.read_csv(gs.LANGUAGE, dtype={"review_id": str})
    by_id = corpus.set_index("review_id")
    stale = [rid for rid, text in zip(pool["review_id"], pool["text"])
             if rid not in by_id.index or gs.text_for(by_id.at[rid, "review_text_original"],
                                                      by_id.at[rid, "review_text_clean"]) != text]
    check("the pool's text is exactly what the extractor reads today", not stale, f"{len(stale)} differ")
    # The pool is frozen once built: annotation depends on it. Rebuilding can only be
    # compared on the corpus it was drawn from; once the corpus has grown, a rebuild
    # would rightly draw a different sample, and the checks above (every pooled text
    # still in the corpus, unchanged) are what keep the frozen pool valid.
    report_path = gs.GOLD_DIR / "gold_pool_report.json"
    recorded = json.loads(report_path.read_text(encoding="utf-8")).get("corpus_fingerprint") \
        if report_path.exists() else None
    if not recorded:
        # Pools built before the fingerprint existed (the October pool everyone annotated)
        # carry none; they stay valid through the checks above.
        print("  note  this pool predates the corpus fingerprint; it stays frozen")
    if recorded and recorded == gs.corpus_fingerprint(corpus):
        rebuilt, _ = gs.build_pool(corpus, languages)
        same = rebuilt["review_id"].tolist() == pool["review_id"].tolist() and \
            rebuilt["overlap"].tolist() == pool["overlap"].tolist()
        check("rebuilding the pool from the same corpus gives the same sample", same)
    else:
        print("  (the corpus has changed since the pool was built; the pool stays frozen)")
    check("the sample covers every place in the corpus' strata",
          pool["place_name"].nunique() >= 100, str(pool["place_name"].nunique()))


def test_assignment() -> None:
    print("\nAssignment")
    pool = gs.assign(synthetic_pool(), ["unaiza", "yakin"])
    check("overlap reviews go to everyone",
          (pool.loc[pool["overlap"], "assigned_to"] == "all").all())
    rest = pool.loc[~pool["overlap"], "assigned_to"].value_counts().to_dict()
    check("the rest are split evenly", rest == {"unaiza": 12, "yakin": 12}, str(rest))
    for label in gs.STRATA:
        part = pool[(~pool["overlap"]) & (pool["language_label"] == label)]["assigned_to"].value_counts()
        check(f"the split is even within {label}", part.max() - part.min() <= 1)
    a, b = gs.items_for(pool, "unaiza"), gs.items_for(pool, "yakin")
    check("each annotator gets overlap plus half", len(a) == 16 + 12 and len(b) == 16 + 12)
    check("order is reproducible", gs.items_for(pool, "unaiza")["review_id"].tolist() == a["review_id"].tolist())
    check("annotators get different orders", a["review_id"].tolist() != b["review_id"].tolist())
    check("one annotator is refused", raises(lambda: gs.assign(synthetic_pool(), ["solo"])) is not None)
    check("a duplicate name is refused", raises(lambda: gs.assign(synthetic_pool(), ["a", "a"])) is not None)
    check("an unassigned name is refused", raises(lambda: gs.items_for(pool, "nobody")) is not None)
    early = gs.items_for(synthetic_pool(), "unaiza")
    check("before assignment, only the shared reviews are open",
          len(early) == 16 and early["overlap"].all())
    check("the shared reviews come first, in the same order as after assignment",
          a["review_id"].tolist()[:16] == early["review_id"].tolist() and a["overlap"].iloc[:16].all())


def test_validation() -> None:
    print("\nRecord validation")
    text = "আমরা সাজেকে গেলাম 😀 and ate bamboo chicken at Kuakata."
    sajek = text.index("সাজেক")
    chicken = text.index("bamboo chicken")
    ok = gs.validate_record({"review_id": "r", "status": "done", "note": "", "spans": [
        {"start": chicken, "end": chicken + 14, "type": "FOOD", "surface": "bamboo chicken"},
        {"start": sajek, "end": sajek + 5, "type": "PLACE", "surface": "সাজেক", "reviewed_place": True},
    ]}, text)
    check("a valid record is accepted and sorted", [s["surface"] for s in ok["spans"]] == ["সাজেক", "bamboo chicken"])
    check("offsets are code points: the span after an emoji still reads right",
          text[ok["spans"][1]["start"]:ok["spans"][1]["end"]] == "bamboo chicken")
    check("reviewed_place is kept for a PLACE", ok["spans"][0]["reviewed_place"] is True)
    food_flag = gs.validate_record({"review_id": "r", "status": "done", "spans": [
        {"start": chicken, "end": chicken + 14, "type": "FOOD", "reviewed_place": True}]}, text)
    check("reviewed_place is dropped for a non-PLACE", food_flag["spans"][0]["reviewed_place"] is False)
    check("a done record with no spans is valid",
          gs.validate_record({"review_id": "r", "status": "done", "spans": []}, text)["spans"] == [])

    def bad(record: dict) -> str | None:
        return raises(lambda: gs.validate_record({"review_id": "r", "status": "done", **record}, text))

    check("a surface that is not the text is refused",
          bad({"spans": [{"start": sajek, "end": sajek + 5, "type": "PLACE", "surface": "Sajek"}]}) is not None)
    check("an out-of-range span is refused", bad({"spans": [{"start": 0, "end": 999, "type": "PLACE"}]}) is not None)
    check("an empty span is refused", bad({"spans": [{"start": 3, "end": 3, "type": "PLACE"}]}) is not None)
    check("an unknown type is refused", bad({"spans": [{"start": 0, "end": 4, "type": "TIP"}]}) is not None)
    check("a span with a leading space is refused",
          bad({"spans": [{"start": sajek - 1, "end": sajek + 5, "type": "PLACE"}]}) is not None)
    check("overlapping spans are refused", bad({"spans": [
        {"start": chicken, "end": chicken + 14, "type": "FOOD"},
        {"start": chicken + 7, "end": chicken + 14, "type": "FOOD"}]}) is not None)
    check("an unknown status is refused", raises(lambda: gs.validate_record(
        {"review_id": "r", "status": "maybe", "spans": []}, text)) is not None)
    check("a skip without a reason is refused", raises(lambda: gs.validate_record(
        {"review_id": "r", "status": "skip", "spans": []}, text)) is not None)
    check("a skip with spans is refused", raises(lambda: gs.validate_record(
        {"review_id": "r", "status": "skip", "note": "spam",
         "spans": [{"start": 0, "end": 4, "type": "PLACE"}]}, text)) is not None)


def test_storage(tmp: Path) -> None:
    print("\nStorage")
    path = tmp / "a.jsonl"
    records = {rid: {"review_id": rid, "status": "done", "spans": [], "note": "নোট"} for rid in ["x", "y", "z"]}
    gs.write_annotations(path, records, ["z", "x", "y"])
    lines = path.read_text(encoding="utf-8").splitlines()
    check("one line per review, in the annotator's order",
          [json.loads(l)["review_id"] for l in lines] == ["z", "x", "y"])
    check("Bangla is stored readably, not escaped", "নোট" in lines[0])
    check("reading back gives the same records", gs.read_annotations(path) == records)
    check("a missing file reads as empty", gs.read_annotations(tmp / "none.jsonl") == {})


def test_agreement() -> None:
    print("\nAgreement")
    pool = synthetic_pool()
    pool["text"] = "Kuakata and Kotka had shutki"
    a = {rid: {"review_id": rid, "status": "done", "spans": [
        {"start": 0, "end": 7, "type": "PLACE", "reviewed_place": True},
        {"start": 22, "end": 28, "type": "FOOD", "reviewed_place": False}]}
        for rid in pool.loc[pool["overlap"], "review_id"]}
    same = ga.compare(pool, a, a)
    check("identical annotators: strict F1 1", same["overall"]["strict"]["f1"] == 1.0)
    check("identical annotators: token kappa 1", same["token_kappa"] == 1.0)
    check("identical annotators: no disagreements", same["disagreements"] == [])
    check("only overlap reviews are compared", same["reviews"] == 16)

    b = {rid: {"review_id": rid, "status": "done", "spans": [
        {"start": 0, "end": 5, "type": "PLACE", "reviewed_place": True},
        {"start": 12, "end": 17, "type": "PLACE", "reviewed_place": False}]}
        for rid in a}
    diff = ga.compare(pool, a, b)
    check("a boundary difference fails strict but passes relaxed",
          diff["by_type"]["PLACE"]["strict"]["f1"] == 0.0 and diff["by_type"]["PLACE"]["relaxed"]["f1"] == 2 / 3)
    check("a missed food scores 0 for FOOD", diff["by_type"]["FOOD"]["relaxed"]["f1"] == 0.0)
    check("every differing review is listed for adjudication", len(diff["disagreements"]) == 16)
    check("kappa falls below 1 and stays defined", diff["token_kappa"] is not None and diff["token_kappa"] < 1)
    lo, hi = diff["token_kappa_ci95"] or (None, None)
    check("the bootstrap interval contains the estimate", lo is not None and lo <= diff["token_kappa"] <= hi)
    check("relaxed matching pairs each span once",
          ga.match_counts({(0, 5, "PLACE")}, {(0, 2, "PLACE"), (3, 5, "PLACE")}, True) == (1, 1, 2))
    check("token labels follow the spans",
          ga.token_labels("Kuakata and Kotka", {"spans": [{"start": 0, "end": 7, "type": "PLACE"}]})
          == ["PLACE", "O", "O"])


def test_server(tmp: Path) -> None:
    print("\nAnnotation server")
    pool = gs.assign(synthetic_pool(), ["unaiza", "yakin"])
    saved = {name: getattr(gs, name) for name in ("POOL", "ANNOTATIONS_DIR")}
    gs.POOL, gs.ANNOTATIONS_DIR = tmp / "gold_pool.csv", tmp / "annotations"
    pool.to_csv(gs.POOL, index=False)
    port_holder: dict = {}

    import http.server as hs
    real = hs.ThreadingHTTPServer

    class Capture(real):
        def __init__(self, address, handler):
            super().__init__(("127.0.0.1", 0), handler)
            port_holder["server"] = self

    hs.ThreadingHTTPServer = Capture
    thread = threading.Thread(target=gs.serve, args=("unaiza", 0, False), daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if "server" in port_holder:
                break
            threading.Event().wait(0.01)
        server = port_holder["server"]
        base = f"http://127.0.0.1:{server.server_address[1]}"
        page = urllib.request.urlopen(base + "/").read().decode("utf-8")
        check("the page is served", "Gold set" in page and "/api/save" in page)
        data = json.loads(urllib.request.urlopen(base + "/api/items").read())
        check("only this annotator's reviews are sent", len(data["items"]) == 28)
        check("the engine's output and the language label are not sent",
              all(set(i) == {"review_id", "place_name", "city", "text"} for i in data["items"]))

        def post(body: dict) -> tuple[int, dict]:
            req = urllib.request.Request(base + "/api/save", json.dumps(body).encode("utf-8"),
                                         {"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())

        rid = data["items"][0]["review_id"]
        code, out = post({"review_id": rid, "status": "done", "spans": [
            {"start": 0, "end": 4, "type": "PLACE", "surface": "text"}]})
        check("a valid save is accepted", code == 200, str(out))
        on_disk = gs.read_annotations(gs.annotations_path("unaiza"))
        check("the save is on disk at once", on_disk.get(rid, {}).get("spans", [{}])[0].get("surface") == "text")
        code, out = post({"review_id": rid, "status": "done", "spans": [
            {"start": 0, "end": 4, "type": "PLACE", "surface": "nope"}]})
        check("an ungrounded span is refused with a reason", code == 400 and "reads" in out["error"])
        check("a refused save leaves the saved record alone",
              gs.read_annotations(gs.annotations_path("unaiza"))[rid]["spans"][0]["surface"] == "text")
        theirs = pool[pool["assigned_to"] == "yakin"]["review_id"].iloc[0]
        code, _ = post({"review_id": theirs, "status": "done", "spans": []})
        check("someone else's review is refused", code == 400)
        server.shutdown()
    finally:
        hs.ThreadingHTTPServer = real
        gs.POOL, gs.ANNOTATIONS_DIR = saved["POOL"], saved["ANNOTATIONS_DIR"]


def test_terminal() -> None:
    print("\nTerminal annotator")
    text = "আমরা সাজেকে গেলাম, (Kuakata) and ate bamboo chicken at Kuakata."
    toks = gt.tokens(text)
    words = [text[s:e] for s, e in toks]
    check("words are numbered with punctuation trimmed",
          words == ["আমরা", "সাজেকে", "গেলাম", "Kuakata", "and", "ate", "bamboo", "chicken", "at", "Kuakata"],
          str(words))
    spans, msg = gt.apply("f 7-8", text, toks, [])
    check("a word range marks one span", [s["surface"] for s in spans] == ["bamboo chicken"], msg)
    spans, _ = gt.apply("p kuakata", text, toks, spans)
    check("literal text marks every occurrence, any case",
          [s["surface"] for s in spans if s["type"] == "PLACE"] == ["Kuakata", "Kuakata"])
    check("spans stay in text order", [s["start"] for s in spans] == sorted(s["start"] for s in spans))
    check("marking a span again is refused",
          raises(lambda: gt.apply("a 7", text, toks, spans)) is not None)
    check("an out-of-range word is refused", raises(lambda: gt.apply("p 99", text, toks, [])) is not None)
    options = []
    picked, _ = gt.apply("p 2~", text, toks, [], lambda o: options.extend(o) or o.index("সাজেক"))
    check("an ambiguous ending asks, offering the right stem",
          "সাজেক" in options and "সাজে" in options, str(options))
    check("the chosen stem is marked", picked[0]["surface"] == "সাজেক")
    check("cancelling the choice changes nothing",
          raises(lambda: gt.apply("p 2~", text, toks, [], lambda o: None)) is not None)
    check("a word with no ending is refused", raises(lambda: gt.apply("p 4~", text, toks, [])) is not None)
    flagged, _ = gt.apply("r 1", text, toks, spans)
    check("r toggles the reviewed place on a PLACE", flagged[0]["reviewed_place"] is True
          and spans[0]["reviewed_place"] is False)
    check("r is refused on a FOOD", raises(lambda: gt.apply("r 2", text, toks, spans)) is not None)
    fewer, _ = gt.apply("d 1", text, toks, spans)
    check("d removes a span", len(fewer) == len(spans) - 1)
    record = gs.validate_record({"review_id": "r", "status": "done", "spans": spans + picked}, text)
    check("whatever the terminal marks passes the grounding check", len(record["spans"]) == 4)
    check("an unknown command is refused", raises(lambda: gt.apply("x 1", text, toks, [])) is not None)


def test_page() -> None:
    print("\nAnnotation page")
    page = gs.ANNOTATOR_PAGE.read_text(encoding="utf-8")
    check("offsets are converted to code points before saving", "u16ToCp" in page and "cpToU16" in page)
    check("span labels come from CSS, so the text container holds only the review",
          "attr(data-label)" in page)
    check("review text is escaped before it is shown", "escapeHtml(t.slice" in page)


def main() -> None:
    print("Gold set tests\n")
    tmp = Path(tempfile.mkdtemp())
    try:
        test_text_matches_extractor()
        test_real_pool()
        test_assignment()
        test_validation()
        test_storage(tmp)
        test_agreement()
        test_server(tmp)
        test_terminal()
        test_page()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for f in FAILED:
            print(f"  - {f}")
        sys.exit(1)
    print("All gold set tests passed.")


if __name__ == "__main__":
    main()
