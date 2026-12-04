"""Step 9 in one page: decide the three lists that wait for a person.

    python scripts/decision_desk.py --by yakin

opens http://127.0.0.1:8766/ with three tabs, one item at a time:

  Gem candidates   data/phase4_verification_queue.csv   -> verified | limited | sensitive | rejected
                   saved through verification_queue.record_decision, so every
                   decision is appended to phase4_verification_log.csv (who,
                   when, why) exactly as --decide and the /officer page do.
  Official matches data/official_matches_review.csv     -> accept | reject (+ reason)
                   the row is found by (district, official_title, traveller_id).
  New place names  data/unlisted_place_candidates.csv   -> accept | reject (+ reason)
                   the row is found by phonetic_key; rows marked `known` are hidden.

Nothing else is touched: the website, the pipeline and the reports change only
when the owner re-runs them (reconcile_official_list.py, the pipeline,
build_phase8_database.py). CSVs are rewritten through a temporary file, with
every other cell left exactly as read. Local only (127.0.0.1); the page loads
nothing from the internet.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verification_queue as vq  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("TOURISTINBD_DATA_DIR") or (REPO_ROOT / "data"))
QUEUE = DATA_DIR / "phase4_verification_queue.csv"
OFFICIAL = DATA_DIR / "official_matches_review.csv"
UNLISTED = DATA_DIR / "unlisted_place_candidates.csv"
FRAGILITY = DATA_DIR / "fragility_flags.csv"
PAGE = Path(__file__).resolve().parent / "decision_desk.html"

GEM_STATES = ["verified", "limited", "sensitive", "rejected"]
YES_NO = ["accept", "reject"]


def _read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _text(value: object) -> str:
    return "" if value is None or (isinstance(value, float) and pd.isna(value)) else str(value)


def _write_atomic(frame: pd.DataFrame, path: Path) -> None:
    fd, tmp = tempfile.mkstemp(prefix=path.stem + ".", suffix=".tmp", dir=path.parent)
    os.close(fd)
    try:
        frame.to_csv(tmp, index=False)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# ---------------------------------------------------------------------------
# What each tab shows


def gem_items() -> list[dict]:
    if not QUEUE.exists():
        return []
    queue = _read(QUEUE)
    # The log is the truth; the queue CSV is only as fresh as its last rebuild.
    states = vq.current_states(vq.read_log())
    flags = {}
    if FRAGILITY.exists():
        f = _read(FRAGILITY)
        f = f[f["kind"] == "entity"]
        flags = {r.id: r for r in f.itertuples()}
    out = []
    for r in queue.itertuples():
        now = states.get(r.entity_id, {})
        flag = flags.get(r.entity_id)
        out.append({
            "key": r.entity_id, "title": r.canonical_name, "type": r.entity_type,
            "score": r.gem_score, "visibility": r.visibility, "n_reviews": r.n_reviews,
            "n_mentions": r.n_mentions, "divisions": r.divisions.replace("|", ", "),
            "evidence": r.example_evidence, "found_in": r.example_found_in,
            "fragility": getattr(flag, "fragility", "") if flag else "",
            "fragility_note": " · ".join(x for x in [
                getattr(flag, "protected_areas", ""), getattr(flag, "eca", ""),
                getattr(flag, "restriction_note", ""), getattr(flag, "lookup", "")] if x) if flag else "",
            "suggested": getattr(flag, "suggested_state", "") if flag else "",
            "decision": now.get("state", "") if now.get("state") in GEM_STATES else "",
            "reason": _text(now.get("reason")) if now.get("state") in GEM_STATES else "",
        })
    return out


def official_items() -> list[dict]:
    if not OFFICIAL.exists():
        return []
    out = []
    for r in _read(OFFICIAL).itertuples():
        out.append({
            "key": "␟".join([r.district, r.official_title, r.traveller_id]),
            "title": r.official_title, "district": r.district,
            "traveller_name": r.traveller_name, "traveller_kind": r.traveller_kind,
            "matched_form": r.matched_form, "score": r.score,
            "decision": r.decision if r.decision in YES_NO else "", "reason": r.reason,
        })
    return out


def unlisted_items() -> list[dict]:
    if not UNLISTED.exists():
        return []
    frame = _read(UNLISTED)
    frame = frame[frame["decision"] != "known"].copy()
    frame["_n"] = pd.to_numeric(frame["n_reviews"], errors="coerce").fillna(0)
    frame = frame.sort_values(["_n", "candidate"], ascending=[False, True])
    out = []
    for r in frame.itertuples():
        out.append({
            "key": r.phonetic_key, "title": r.candidate, "spellings": r.spellings.replace("|", ", "),
            "pattern": r.pattern, "n_reviews": r.n_reviews, "n_mentions": r.n_mentions,
            "district": r.top_district, "district_share": r.district_share,
            "found_in": r.found_in.replace("|", ", "), "evidence": r.example_sentence,
            "decision": r.decision if r.decision in YES_NO else "", "reason": r.reason,
        })
    return out


# ---------------------------------------------------------------------------
# Saving


class Refused(ValueError):
    pass


def save(tab: str, key: str, decision: str, reason: str, by: str) -> None:
    decision, reason = (decision or "").strip().lower(), (reason or "").strip()
    if not reason:
        raise Refused("a reason is required, so the next person can check the decision")
    if tab == "gems":
        if decision not in GEM_STATES:
            raise Refused(f"choose one of {GEM_STATES}")
        known = set(_read(QUEUE)["entity_id"]) if QUEUE.exists() else set()
        try:
            vq.record_decision(key, decision, by, reason, known_ids=known)
        except vq.DecisionRefused as err:
            raise Refused(str(err)) from err
        return
    if decision not in YES_NO:
        raise Refused("choose accept or reject")
    if tab == "official":
        frame = _read(OFFICIAL)
        district, title, traveller = key.split("␟")
        hit = ((frame["district"] == district) & (frame["official_title"] == title)
               & (frame["traveller_id"] == traveller))
        path = OFFICIAL
    elif tab == "unlisted":
        frame = _read(UNLISTED)
        hit = (frame["phonetic_key"] == key) & (frame["decision"] != "known")
        path = UNLISTED
    else:
        raise Refused(f"unknown list {tab!r}")
    if int(hit.sum()) != 1:
        raise Refused(f"expected one matching row, found {int(hit.sum())}; was the file rebuilt?")
    frame.loc[hit, "decision"] = decision
    frame.loc[hit, "reason"] = reason
    _write_atomic(frame, path)


def all_items() -> dict:
    return {"gems": gem_items(), "official": official_items(), "unlisted": unlisted_items()}


# ---------------------------------------------------------------------------
# The page


def serve(by: str, port: int, open_browser: bool) -> int:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: object) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/items":
                self._json(200, {"by": by, **all_items()})
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:
            if self.path != "/api/save":
                self._send(404, b"not found", "text/plain")
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                save(body.get("tab", ""), body.get("key", ""), body.get("decision", ""),
                     body.get("reason", ""), by)
                self._json(200, {"ok": True})
            except Refused as err:
                self._json(400, {"ok": False, "error": str(err)})
            except Exception as err:  # keep the page alive; show what went wrong
                self._json(500, {"ok": False, "error": f"{type(err).__name__}: {err}"})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Decision desk for {by}: {url}  (Ctrl+C to stop; every answer is already saved)")
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--by", required=True, help="your first name, lower case (recorded with every decision)")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--status", action="store_true", help="how many are decided in each list")
    args = parser.parse_args()
    if args.status:
        for tab, items in all_items().items():
            done = sum(1 for i in items if i["decision"])
            print(f"{tab:9} {done}/{len(items)} decided")
        return 0
    return serve(args.by.strip().lower(), args.port, not args.no_browser)


if __name__ == "__main__":
    sys.exit(main())
