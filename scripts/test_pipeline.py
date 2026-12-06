"""
Tests for the one-click pipeline: scripts/run_pipeline.py, the GitHub workflow
it generates, backend/github_actions.py and the admin panel's pipeline routes.

GitHub is replaced by a stand-in that records what would have been sent, so no
token is needed and nothing is started, stored or spent.

    .venv/bin/python scripts/test_pipeline.py
"""

from __future__ import annotations

import base64
import json
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import run_pipeline as rp  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        PASSED.append(label)
        print(f"  PASS  {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))


def test_steps() -> None:
    print("The steps")
    steps = rp.steps()
    ids = [s.id for s in steps]
    check("step ids are unique", len(ids) == len(set(ids)))
    for s in steps:
        script = Path(s.command[1])
        check(f"{s.id}: its script exists", script.exists(), str(script))
    order = {s: i for i, s in enumerate(ids)}
    for before, after in [("clean", "label_language"), ("find_mentions", "merge_spellings"),
                          ("merge_spellings", "score_gems"), ("score_gems", "queue"),
                          ("find_topics", "name_topics"), ("name_topics", "validation"),
                          ("validation", "statistics"), ("queue", "build_database"),
                          ("build_database", "test_site")]:
        check(f"{before} runs before {after}", order[before] < order[after])
    check("the run ends with the quality gate", all(s.gate for s in steps[-3:]))
    check("every step has a plain label", all(5 <= len(s.label) <= 60 and "_" not in s.label for s in steps))


def test_topic_rule() -> None:
    print("\nTopics are found, named and validated together, or not at all")
    off = rp.load_settings()
    off["refresh_topics"] = False
    off["sources"] = {k: False for k in off["sources"]}  # no paid collection either
    off["read_reviews"] = False  # and no AI reading
    skipped = {s.id for s, reason in rp.plan(off, allow_paid=True) if reason}
    check("with topics off, finding and naming topics are both skipped", {"find_topics", "name_topics"} <= skipped)
    check("...and so are the research steps that need them", {"validation", "statistics", "sensitivity"} <= skipped)
    check("...but gems, places and the database still refresh",
          not {"find_mentions", "score_gems", "place_offers", "build_database"} & skipped)
    on = dict(off, refresh_topics=True)
    unconfirmed = {s.id: reason for s, reason in rp.plan(on, allow_paid=False)}
    check("with topics on but the run not confirmed, finding topics is skipped too",
          unconfirmed["find_topics"] and unconfirmed["name_topics"], str(unconfirmed))
    confirmed = {s.id for s, reason in rp.plan(on, allow_paid=True) if not reason}
    check("confirmed, all topic steps run", {"find_topics", "name_topics", "validation", "statistics"} <= confirmed)
    check("a normal run asks for no confirmation", not rp.estimate(off)["needs_confirmation"])
    reading = dict(off, read_reviews=True)
    check("reading reviews with AI asks first, and says how many requests at most",
          rp.estimate(reading)["needs_confirmation"] and rp.estimate(reading)["ai_calls"] == rp.reading_estimate() > 0)
    check("reading reviews is skipped when the run was not confirmed",
          dict((s.id, r) for s, r in rp.plan(reading, allow_paid=False))["read_reviews"])
    check("reading reviews runs before the database is rebuilt",
          [s.id for s in rp.steps()].index("read_reviews") < [s.id for s in rp.steps()].index("build_database"))
    est = rp.estimate(on)
    check("a topics run says how many AI calls and asks first", est["needs_confirmation"] and est["ai_calls"] > 0, str(est))


def test_settings() -> None:
    print("\nSettings")
    good = rp.load_settings()
    check("the committed settings are valid", rp.validate_settings(good) == [], str(rp.validate_settings(good)))
    for change, why in [({"monthly_cap_usd": 500}, "a limit over $50"), ({"gemini_model": "rm -rf /"}, "a model name with spaces"),
                        ({"refresh_topics": "yes"}, "a switch that is not on/off"), ({"districts": "Sylhet"}, "districts as text")]:
        check(f"refuses {why}", rp.validate_settings({**good, **change}) != [])


def test_workflow() -> None:
    print("\nThe GitHub workflow")
    text = rp.WORKFLOW_PATH.read_text(encoding="utf-8")
    check("the workflow's steps match run_pipeline.py exactly", rp.workflow_steps_block() in text,
          "run: python scripts/run_pipeline.py --write-workflow")
    check("inputs reach the shell only through variables, never ${{ inputs }} in a run line",
          not any("${{ inputs." in line for line in text.splitlines() if line.strip().startswith("run:") or
                  line.startswith("          ") and "${{ inputs." in line and "REQUESTED_BY" not in line and "PAID_FLAG" not in line))
    check("results are saved only after every step passed (no if: always())", "always()" not in text)
    check("weekly runs check the switch first", "weekly_schedule" in text and "schedule:" in text)
    check("keys come from GitHub secrets", "secrets.GEMINI_API_KEY" in text and "secrets.APIFY_TOKEN" in text)
    check("two runs never overlap", "concurrency:" in text)
    check("CPU-only torch is installed", "download.pytorch.org/whl/cpu" in text)


class FakeGitHub:
    """Stands in for backend.github_actions; records calls instead of sending them."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.settings = rp.load_settings()
        self.secrets: set[str] = {"GEMINI_API_KEY"}

    def install(self, gh):
        gh.configured = lambda: True
        gh.config = lambda: {"token": "x", "repo": "owner/repo", "branch": "main"}
        gh.read_settings = lambda: (json.loads(json.dumps(self.settings)), "sha1")
        gh.save_settings = lambda s, sha, by: (self.calls.append(("save_settings", by)), setattr(self, "settings", s))
        gh.keys_set = lambda: {k: k in self.secrets for k in gh.KEY_NAMES}
        gh.set_key = self._set_key
        gh.start_run = lambda by, allow_paid: self.calls.append(("start_run", by, allow_paid))
        gh.recent_runs = lambda limit=10: [{"id": 7, "status": "in_progress", "conclusion": None, "event": "workflow_dispatch",
                                            "started_at": "2026-11-20T10:00:00Z", "updated_at": None, "url": "https://x", "title": "t"}]
        gh.run_steps = lambda run_id: [{"name": "Score hidden-gem candidates", "status": "completed",
                                        "conclusion": "success", "number": 9}]

    def _set_key(self, name, value):
        self.calls.append(("set_key", name, len(value)))
        self.secrets.add(name)


def test_admin_routes() -> None:
    print("\nAdmin panel routes (GitHub replaced by a stand-in)")
    from fastapi.testclient import TestClient
    from backend import admin_auth, github_actions as gh
    from backend.main import app

    saved = {name: getattr(gh, name) for name in ("configured", "config", "read_settings", "save_settings",
                                                 "keys_set", "set_key", "start_run", "recent_runs", "run_steps")}
    fake = FakeGitHub()
    fake.install(gh)
    from backend import key_checks
    saved_get = key_checks._get
    asked: list[str] = []

    def fake_provider(url, headers=None):
        """Stands in for Apify / Google: a key containing GOOD is accepted, BAD refused, DOWN unreachable."""
        asked.append(url.split("?")[0])
        sent = url + json.dumps(headers or {})
        if "DOWN" in sent:
            raise OSError("no connection")
        if "BAD" in sent:
            return (400, {"error": {"status": "INVALID_ARGUMENT", "message": "API key not valid."}}) if "googleapis" in url else (401, {})
        return 200, {"data": {"username": "someone", "plan": {"id": "FREE"}}}
    key_checks._get = fake_provider
    client = TestClient(app)
    try:
        check("the pipeline needs a signed-in owner", client.get("/api/admin/pipeline").status_code == 401)
        token, _ = admin_auth.sessions.create("owner@example.com")
        h = {"Authorization": f"Bearer {token}"}
        body = client.get("/api/admin/pipeline", headers=h).json()
        check("the panel sees settings, keys, an estimate, steps and runs",
              {"settings", "keys", "estimate", "steps", "runs"} <= set(body) and body["connected"], str(sorted(body)))
        check("keys show only set / not set, never a value", set(body["keys"].values()) <= {True, False})

        r = client.put("/api/admin/pipeline/keys/YOUTUBE_API_KEY", headers=h, json={"value": "AIzaGOODKEY1234567890"})
        check("a key can be saved", r.status_code == 200 and fake.calls[-1][:2] == ("set_key", "YOUTUBE_API_KEY"))
        check("the saved key is not sent back", "AIza" not in r.text)
        check("the key is checked with its provider first and the answer shown",
              r.json().get("check") == "ok" and "youtube" in asked[-1], r.text)
        n = len(fake.calls)
        r = client.put("/api/admin/pipeline/keys/GEMINI_API_KEY", headers=h, json={"value": "AIzaBADKEY1234567890"})
        check("a key the provider refuses is not saved, with a plain reason",
              r.status_code == 422 and "Not saved" in r.text and len(fake.calls) == n, r.text)
        check("the refused key is not echoed back", "AIzaBAD" not in r.text)
        r = client.put("/api/admin/pipeline/keys/APIFY_TOKEN", headers=h, json={"value": "apify_api_BADTOKEN"})
        check("a wrong Apify token is refused too", r.status_code == 422 and "Apify" in r.text, r.text)
        r = client.put("/api/admin/pipeline/keys/APIFY_TOKEN", headers=h, json={"value": "apify_api_DOWNTOKEN"})
        check("with no internet the key is saved but marked unchecked",
              r.status_code == 200 and r.json().get("check") == "unchecked" and fake.calls[-1][:2] == ("set_key", "APIFY_TOKEN"), r.text)
        r = client.put("/api/admin/pipeline/keys/APIFY_TOKEN", headers=h, json={"value": "  apify_api_GOODTOKEN \n"})
        check("spaces and line breaks around a pasted key are removed", fake.calls[-1] == ("set_key", "APIFY_TOKEN", len("apify_api_GOODTOKEN")))
        check("only the pipeline's own keys can be written",
              client.put("/api/admin/pipeline/keys/GITHUB_TOKEN", headers=h, json={"value": "x" * 20}).status_code == 404)

        new = dict(fake.settings, weekly_schedule=True, unknown_key="dropped")
        r = client.put("/api/admin/pipeline/settings", headers=h, json={"settings": new})
        check("settings are saved, with who changed them", r.status_code == 200 and fake.calls[-1] == ("save_settings", "owner@example.com"))
        check("unknown settings are dropped, not stored", "unknown_key" not in fake.settings and fake.settings["weekly_schedule"])
        bad = client.put("/api/admin/pipeline/settings", headers=h, json={"settings": dict(new, monthly_cap_usd=999)})
        check("bad settings are refused with a plain reason", bad.status_code == 422 and "$50" in bad.text)

        fake.settings["refresh_topics"] = False
        fake.settings["sources"] = {k: False for k in fake.settings["sources"]}
        fake.settings["read_reviews"] = False
        r = client.post("/api/admin/pipeline/run", headers=h, json={})
        check("a normal run starts without a question", r.status_code == 202 and fake.calls[-1] == ("start_run", "owner@example.com", False))
        fake.settings["refresh_topics"] = True
        n = len(fake.calls)
        r = client.post("/api/admin/pipeline/run", headers=h, json={})
        check("a run that uses AI quota asks first and starts nothing", r.status_code == 409 and len(fake.calls) == n
              and "needs_confirmation" in r.text)
        r = client.post("/api/admin/pipeline/run", headers=h, json={"confirm": True})
        check("once confirmed it starts, allowed to use the quota", r.status_code == 202 and fake.calls[-1] == ("start_run", "owner@example.com", True))
        r = client.post("/api/admin/pipeline/run", headers=h, json={"free_only": True})
        check("'Refresh without collecting' starts without a question and may not spend",
              r.status_code == 202 and fake.calls[-1] == ("start_run", "owner@example.com", False))
        steps = client.get("/api/admin/pipeline/runs/7", headers=h).json()
        check("a run's steps can be read", steps["steps"][0]["name"] == "Score hidden-gem candidates")
        admin_auth.sessions.revoke(token)
    finally:
        for name, fn in saved.items():
            setattr(gh, name, fn)
        key_checks._get = saved_get


def test_not_connected() -> None:
    print("\nWithout GitHub connected")
    from fastapi.testclient import TestClient
    from backend import admin_auth, github_actions as gh
    from backend.main import app
    import backend.routers.admin as admin_router

    saved_configured, saved_path = gh.configured, rp.SETTINGS_PATH
    gh.configured = lambda: False
    folder = Path(tempfile.mkdtemp())
    rp.SETTINGS_PATH = folder / "pipeline_settings.json"
    admin_router._pipeline().SETTINGS_PATH = rp.SETTINGS_PATH
    client = TestClient(app)
    try:
        token, _ = admin_auth.sessions.create("owner@example.com")
        h = {"Authorization": f"Bearer {token}"}
        body = client.get("/api/admin/pipeline", headers=h).json()
        check("the panel says GitHub is not connected", body["connected"] is False and body["keys"] is None)
        r = client.post("/api/admin/pipeline/run", headers=h, json={})
        check("the run button explains what is missing", r.status_code == 409 and "GITHUB_TOKEN" in r.text)
        r = client.put("/api/admin/pipeline/settings", headers=h, json={"settings": rp.DEFAULT_SETTINGS})
        check("settings still save, to this computer", r.status_code == 200 and rp.SETTINGS_PATH.exists()
              and "this computer" in r.json()["saved"])
        admin_auth.sessions.revoke(token)
    finally:
        gh.configured, rp.SETTINGS_PATH = saved_configured, saved_path
        admin_router._pipeline().SETTINGS_PATH = saved_path


def test_key_encryption() -> None:
    print("\nKey encryption")
    try:
        from nacl import encoding, public
    except ImportError:
        check("PyNaCl is installed (pip install pynacl)", False)
        return
    from backend import github_actions as gh
    private = public.PrivateKey.generate()
    sent: list = []
    saved = gh._request

    def fake_request(method, path, body=None):
        if path.endswith("/public-key"):
            return {"key": private.public_key.encode(encoding.Base64Encoder()).decode(), "key_id": "k1"}
        sent.append((method, path, body))
        return None

    gh._request = fake_request
    try:
        gh.set_key("GEMINI_API_KEY", "AIzaSECRETVALUE123")
        method, path, body = sent[-1]
        check("the key goes to the repository's secret store", method == "PUT" and path.endswith("/actions/secrets/GEMINI_API_KEY"))
        check("only the encrypted value is sent, never the key itself", "AIzaSECRET" not in json.dumps(body))
        opened = public.SealedBox(private).decrypt(base64.b64decode(body["encrypted_value"])).decode()
        check("GitHub's private key opens it back to the same key", opened == "AIzaSECRETVALUE123")
        for bad in ("short", "has spaces in it ok", ""):
            try:
                gh.set_key("GEMINI_API_KEY", bad)
                check(f"refuses a value that is not a key ({bad!r})", False)
            except gh.GitHubError:
                check(f"refuses a value that is not a key ({bad!r})", True)
    finally:
        gh._request = saved


def main() -> int:
    test_steps()
    test_topic_rule()
    test_settings()
    test_workflow()
    test_admin_routes()
    test_not_connected()
    test_key_encryption()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        for label in FAILED:
            print(f"  - {label}")
        return 1
    print("All pipeline tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
