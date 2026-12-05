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
    """Records requests; GET answers from what was POSTed. `down=True` behaves like no connection."""

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.calls: list[tuple[str, str]] = []
        self.down = False

    def __call__(self, method: str, path: str, body: object | None = None) -> object:
        self.calls.append((method, path))
        if self.down:
            raise urllib.error.URLError("no connection")
        if method == "POST":
            self.rows.append(dict(body))  # type: ignore[arg-type]
            return None
        return sorted(self.rows, key=lambda r: r["reported_at"], reverse=True)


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
            check("checks still apply: links refused", post("see http://example.com now")["status"] == 422)
            check("checks still apply: nothing sent for a refused report", len(fake.rows) == 1)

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
            r = post("Bridge under repair, use the other road")
            check("the report is still accepted", r["status"] == 200)
            lines = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in Path(tmp).glob("*.jsonl"))
            check("and kept in the server's file instead", lines == files_before + 1)
            got = client.get("/api/alerts", params={"place": "Sajek Valley"}).json()["traveller_reports"]
            check("the place still shows what the file has", any(r["text"].startswith("Bridge") for r in got))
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
