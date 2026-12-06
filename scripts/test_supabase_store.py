"""Problem reports kept in Supabase (backend/supabase_store.py), with the server's file as the fallback.

No real Supabase project or network is used: a stand-in for Supabase's REST interface records what
the server sends and answers like Supabase would. The real data folder is never touched.

    .venv/bin/python scripts/test_supabase_store.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from backend import supabase_store  # noqa: E402
from backend.main import app  # noqa: E402
from backend.routers import alerts  # noqa: E402

client = TestClient(app)
FAILS: list[str] = []
PASSES = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global PASSES
    if ok:
        PASSES += 1
        print(f"  PASS  {label}")
    else:
        FAILS.append(label)
        print(f"  FAIL  {label}  {detail}")


class FakeSupabase:
    """Records requests; GET answers from what was POSTed (an upsert replaces the row with the same id).
    `down=True` behaves like no connection."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {"problem_reports": [], "visitor_submissions": []}
        self.calls: list[tuple[str, str]] = []
        self.down = False

    @property
    def rows(self) -> list[dict]:
        return self.tables["problem_reports"]

    def __call__(self, method: str, path: str, body: object | None = None, prefer: str = "") -> object:
        self.calls.append((method, path))
        if self.down:
            raise urllib.error.URLError("no connection")
        table = self.tables[path.split("?")[0]]
        if method == "POST":
            row = dict(body)  # type: ignore[arg-type]
            if "merge-duplicates" in prefer:
                table[:] = [r for r in table if r.get("id") != row.get("id")]
            table.append(row)
            return None
        if path.startswith("visitor_submissions"):
            return [{"record": r["record"]} for r in table]
        return sorted(table, key=lambda r: r["reported_at"], reverse=True)


def env(**values: str | None) -> dict:
    saved = {k: os.environ.get(k) for k in values}
    for k, v in values.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    return saved


def post(text: str) -> dict:
    r = client.post("/api/problem-reports", json={"place": "Sajek Valley", "kind": "road_blocked", "text": text})
    return {"status": r.status_code, **(r.json() if r.headers.get("content-type", "").startswith("application/json") else {})}


def test_submissions(fake: "FakeSupabase", tmp: Path) -> None:
    """Visitor reviews waiting for an owner survive a restart that erases the server's files."""
    print("\nvisitor reviews: every write is kept in Supabase, a restarted server rebuilds the files")
    from backend import submissions as subs
    saved = env(TOURISTINBD_UPLOADS_DIR=str(tmp / "uploads"))
    subs._restored["done"] = False
    try:
        clean = subs.validate("Sajek Valley", False, "Rangamati", 5,
                              "We stayed two nights in a cottage; the sunrise over the clouds was the best part.",
                              {"sajek valley": "Sajek Valley"})
        record = subs.save_pending(clean)
        rows = fake.tables["visitor_submissions"]
        check("a new visitor review is stored in Supabase", [r["id"] for r in rows] == [record["id"]]
              and rows[0]["status"] == "pending", str(rows))
        subs.decide(record["id"], "approved", "owner@example.com", "a first-hand visit")
        check("a decision updates the same row (no duplicate)", len(rows) == 1 and rows[0]["status"] == "approved"
              and rows[0]["record"]["decisions"][0]["by"] == "owner@example.com", str(rows))

        for path in (tmp / "uploads").rglob("V*.json"):   # the free host restarts: its files are gone
            path.unlink()
        subs._restored["done"] = False
        fake.down = True
        check("Supabase unreachable at start: the list is empty but nothing breaks", subs.list_submissions() == [])
        check("and the server tries again later", subs._restored["done"] is False)
        fake.down = False
        listed = subs.list_submissions()
        check("once Supabase answers, the review is back with its decision",
              [(r["id"], r["status"]) for r in listed] == [(record["id"], "approved")], str(listed))
        check("it is back in the right folder", (tmp / "uploads" / "approved" / f"{record['id']}.json").exists())
        try:
            subs.save_pending(clean)
            dup = False
        except subs.DuplicateSubmission:
            dup = True
        check("the same text sent again is still recognised as a repeat after the restart", dup)
        n_calls = len(fake.calls)
        subs.list_submissions()
        check("the rebuild runs once per server start", len(fake.calls) == n_calls)
    finally:
        env(**saved)
        subs._restored["done"] = False


def test_report_limit() -> None:
    """Reports are published without approval, so one visitor's address may send only a few an hour."""
    print("\none visitor cannot flood a place with warnings")
    from backend.submissions import RateLimiter
    saved = alerts.report_limiter
    alerts.report_limiter = RateLimiter(limit=3)
    try:
        codes = [post(f"Ferry cancelled because of the storm, try {i}")["status"] for i in range(4)]
        check("the first reports are accepted", codes[:3] == [200, 200, 200], str(codes))
        check("then the visitor is asked to wait (429)", codes[3] == 429, str(codes))
        sw = (Path(__file__).resolve().parents[1] / "frontend" / "sw.js").read_text(encoding="utf-8")
        check("a phone's queued report is kept, not dropped, when it gets a 429", "res.status === 429) break" in sw)
    finally:
        alerts.report_limiter = saved


def main() -> None:
    saved_dir, saved_request, saved_fetch = alerts.REPORTS_DIR, supabase_store._request, alerts._fetch
    alerts._fetch = lambda *a: []   # no news lookups in tests
    saved_env = env(SUPABASE_URL=None, SUPABASE_SERVICE_KEY=None)
    fake = FakeSupabase()
    supabase_store._request = fake
    try:
        with tempfile.TemporaryDirectory() as tmp:
            alerts.REPORTS_DIR = Path(tmp)
            print("\nwithout Supabase (as before)")
            check("not set up", not supabase_store.configured())
            r = post("Road blocked after Dighinala since morning")
            check("a report is accepted", r["status"] == 200 and r.get("saved") is True, str(r))
            check("it is kept in the server's own file", any(Path(tmp).glob("*.jsonl")))
            check("Supabase is not called", fake.calls == [])
            check("it shows on the place", len(client.get("/api/alerts", params={"place": "Sajek Valley"}).json()["traveller_reports"]) == 1)

            print("\nwith Supabase")
            env(SUPABASE_URL="https://example.supabase.co", SUPABASE_SERVICE_KEY="service-key")
            supabase_store._cache["rows"] = None
            check("set up when the URL and service key are present", supabase_store.configured())
            env(SUPABASE_URL="http://example.supabase.co")
            check("refused over plain http", not supabase_store.configured())
            env(SUPABASE_URL="https://example.supabase.co")
            before = len(list(Path(tmp).glob("*.jsonl")))
            files_before = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in Path(tmp).glob("*.jsonl"))
            r = post("Landslide on the road near Machalong")
            check("a report is accepted", r["status"] == 200, str(r))
            check("it goes to Supabase", len(fake.rows) == 1 and fake.rows[0]["text"].startswith("Landslide"))
            check("only the listed fields are sent", set(fake.rows[0]) == set(supabase_store.FIELDS), str(fake.rows[0]))
            files_after = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in Path(tmp).glob("*.jsonl"))
            check("it is not also written to the file", files_after == files_before and before == len(list(Path(tmp).glob("*.jsonl"))))
            got = client.get("/api/alerts", params={"place": "Sajek Valley"}).json()["traveller_reports"]
            check("the place shows both: the earlier file report and the Supabase one", len(got) == 2, str(got))
            check("newest first", got[0]["text"].startswith("Landslide"))
            check("the report kept in the file before Supabase was set up has moved to Supabase",
                  any(r["text"].startswith("Road blocked") for r in fake.rows) and not any(Path(tmp).glob("*.jsonl")),
                  str([r["text"] for r in fake.rows]))
            n_rows = len(fake.rows)
            check("checks still apply: links refused", post("see http://example.com now")["status"] == 422)
            check("checks still apply: nothing sent for a refused report", len(fake.rows) == n_rows)

            print("\nreading is cached (the alerts page asks about many places at once)")
            n = sum(1 for m, _ in fake.calls if m == "GET")
            for _ in range(5):
                client.get("/api/alerts", params={"place": "Sajek Valley"})
            check("one read serves many requests", sum(1 for m, _ in fake.calls if m == "GET") == n)
            post("Heavy rain, the road is muddy and slippery")
            client.get("/api/alerts", params={"place": "Sajek Valley"})
            check("a new report clears the cache", sum(1 for m, _ in fake.calls if m == "GET") == n + 1)

            print("\nold reports drop out after the window")
            old = (datetime.now(timezone.utc) - timedelta(days=9)).isoformat()
            fake.rows.append({"id": "old1", "place": "Sajek Valley", "tier": "popular", "kind": "closed",
                              "text": "closed last week", "reported_at": old, "source": "traveller report"})
            supabase_store._cache["rows"] = None
            texts = [r["text"] for r in client.get("/api/alerts", params={"place": "Sajek Valley", "days": 7}).json()["traveller_reports"]]
            check("a 9-day-old report is not shown in a 7-day window", "closed last week" not in texts, str(texts))

            print("\nSupabase cannot be reached")
            fake.down = True
            supabase_store._cache["rows"] = None
            lines_before = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in Path(tmp).glob("*.jsonl"))
            r = post("Bridge under repair, use the other road")
            check("the report is still accepted", r["status"] == 200)
            lines = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in Path(tmp).glob("*.jsonl"))
            check("and kept in the server's file instead", lines == lines_before + 1)
            got = client.get("/api/alerts", params={"place": "Sajek Valley"}).json()["traveller_reports"]
            check("the place still shows what the file has", any(r["text"].startswith("Bridge") for r in got))
            check("while Supabase is down the report stays in the file", any(Path(tmp).glob("*.jsonl")))

            print("\nSupabase is back: the file report moves there, so a restart cannot erase it")
            fake.down = False
            alerts._last_upload["at"] = 0.0
            supabase_store._cache["rows"] = None
            got = client.get("/api/alerts", params={"place": "Sajek Valley"}).json()["traveller_reports"]
            check("moved to Supabase", any(r["text"].startswith("Bridge") for r in fake.rows))
            check("and removed from the file", not any(Path(tmp).glob("*.jsonl")))
            check("shown once, not twice", sum(r["text"].startswith("Bridge") for r in got) == 1, str(got))
            n_rows = len(fake.rows)
            alerts._last_upload["at"] = 0.0
            client.get("/api/alerts", params={"place": "Sajek Valley"})
            check("moving again sends nothing twice", len(fake.rows) == n_rows)

            test_submissions(fake, Path(tmp))
            test_report_limit()
    finally:
        alerts.REPORTS_DIR, supabase_store._request, alerts._fetch = saved_dir, saved_request, saved_fetch
        env(**{k: v for k, v in saved_env.items()})
        supabase_store._cache["rows"] = None

    print(f"\n{PASSES} passed, {len(FAILS)} failed")
    if FAILS:
        for f in FAILS:
            print("  -", f)
        sys.exit(1)
    print("All Supabase storage tests passed.")


if __name__ == "__main__":
    main()
