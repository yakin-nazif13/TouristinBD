"""
Tests for scripts/understand_reviews.py and config/logic/.

The AI model is replaced by a stand-in that returns fixed answers, so these run
offline, need no key and spend nothing.

    .venv/bin/python scripts/test_understand_reviews.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import pandas as pd  # noqa: E402

import understand_reviews as ur  # noqa: E402
from gem_schema import find_span  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    if ok:
        PASSED.append(label)
        print(f"  PASS  {label}")
    else:
        FAILED.append(label)
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))


DISTRICTS = ["Cox's Bazar", "Rangamati", "Sylhet", "Bogura"]

HOTEL_REVIEW = (
    "We stayed here for three days. The beach was beautiful, but the area was crowded. "
    "We also visited a small seafood restaurant near Kolatoli. The prices were reasonable. "
    "I would recommend going in the evening."
)
BANGLA_REVIEW = "হিমছড়ি পাহাড়ে যাওয়ার এন্ট্রি ফি ৩০ টাকা জনপ্রতি এবং গাড়ি পার্ক করার জন্য ২০ টাকা চার্য।"


def row(review_id: str, text: str, language: str = "en", place: str = "Sea Cox Hotel") -> pd.Series:
    return pd.Series({
        "review_id": review_id, "source": "google_maps", "place_name": place,
        "district": "Cox's Bazar", "division": "Chattogram", "place_kind": "accommodation",
        "review_date": "2026-11-20T10:00:00Z", "language": language, "text": text,
    })


def report(**over) -> dict:
    base = {
        "text_as_written": "a small seafood restaurant near Kolatoli", "english_gloss": "seafood place",
        "kind": "food_spot", "named": False, "where_as_written": "near Kolatoli",
        "district_guess": "Cox's Bazar", "relation": "nearby", "first_hand": "yes",
        "stance": "recommends", "details": {"price": "The prices were reasonable"}, "confidence": 0.8,
    }
    base.update(over)
    return base


def test_logic_file() -> None:
    print("The rules file")
    logic = ur.load_logic()
    check("current logic version loads", logic["logic_version"] == ur.logic_version())
    for key in ["kinds", "relations", "stances", "instructions", "worked_examples", "batch", "pilot"]:
        check(f"rules file has '{key}'", key in logic)
    check("Bangla, Banglish and English worked examples are present",
          {"Banglish", "Bangla", "English"} <= {ex["note"].split(";")[0] for ex in logic["worked_examples"]})
    check("pilot language shares add up to 1",
          abs(sum(logic["pilot"]["language_quota"].values()) - 1.0) < 1e-9)

    # Every worked example must itself obey the rules it teaches.
    districts = set(ur.load_districts())
    for ex in logic["worked_examples"]:
        for rep in ex["answer"]["reports"]:
            label = f"example '{rep['text_as_written'][:30]}'"
            check(f"{label}: text is in the example review", find_span(ex["text"], rep["text_as_written"]) is not None)
            check(f"{label}: kind is allowed", rep["kind"] in logic["kinds"])
            check(f"{label}: relation is allowed", rep["relation"] in logic["relations"])
            check(f"{label}: stance is allowed", rep["stance"] in logic["stances"])
            check(f"{label}: district guess is valid",
                  rep["district_guess"] in districts | {ur.UNKNOWN, ur.OUTSIDE})
            for k, v in rep["details"].items():
                if v:
                    check(f"{label}: detail {k} is in the review", find_span(ex["text"], v) is not None)


def test_validation() -> None:
    print("Checking the AI's answer")
    logic = ur.load_logic()
    r = row("R1", HOTEL_REVIEW)
    answer = {"first_hand_visit": "yes", "looks_copied": False, "visit_time_as_written": None, "reports": [
        report(),
        report(text_as_written="a lovely hidden waterfall", kind="natural_spot"),       # not in review
        report(text_as_written="the area was crowded", kind="problem", stance="warns",
               relation="here", where_as_written=None, details={}),
        report(text_as_written="the area was crowded", kind="problem"),                  # duplicate
        report(text_as_written="seafood", kind="spaceship"),                             # bad kind
        report(text_as_written="in the evening", kind="season_tip", relation="sideways",
               stance="loves", district_guess="Atlantis", where_as_written="near the moon",
               details={"time_of_day": "in the evening", "price": "500 taka"}),
    ]}
    facts, reports, drops = ur.validate_review(r, answer, logic, set(DISTRICTS), "test-model")
    kinds = [x["kind"] for x in reports]
    check("grounded reports are kept", kinds == ["food_spot", "problem", "season_tip"], str(kinds))
    check("an invented place is dropped", drops["text_not_in_review"] == 1)
    check("a duplicate is dropped", drops["duplicate"] == 1)
    check("an unknown kind is dropped", drops["unknown_kind"] == 1)
    first = reports[0]
    check("the quote is the reviewer's own words", first["text_as_written"] == HOTEL_REVIEW[first["start"]:first["end"]])
    check("where is kept when it is in the review", first["where_as_written"] == "near Kolatoli")
    check("a price detail in the review is kept", first["detail_price"] == "The prices were reasonable")
    last = reports[-1]
    check("an unknown relation becomes 'unclear'", last["relation"] == "unclear")
    check("an unknown stance becomes 'neutral'", last["stance"] == "neutral")
    check("a made-up district becomes 'unknown'", last["district_guess"] == "unknown")
    check("a 'where' not in the review is emptied", last["where_as_written"] is None)
    check("a detail not in the review is emptied", last["detail_price"] is None)
    check("a detail in the review is kept", last["detail_time_of_day"] == "in the evening")
    check("emptied fields are counted", drops["where_not_in_text"] == 1 and drops["detail_not_in_text"] == 1)
    check("every report records the logic version and model",
          all(x["logic_version"] == logic["logic_version"] and x["model"] == "test-model" for x in reports))
    check("report ids are unique", len({x["report_id"] for x in reports}) == len(reports))
    check("review facts are read", facts["first_hand_visit"] == "yes" and facts["looks_copied"] is False)

    b = row("R2", BANGLA_REVIEW, language="bn")
    facts, reports, drops = ur.validate_review(b, {"first_hand_visit": "maybe", "reports": [
        {"text_as_written": "এন্ট্রি ফি ৩০ টাকা জনপ্রতি", "kind": "price", "relation": "nearby",
         "district_guess": "Cox's Bazar", "stance": "neutral", "details": {"price": "৩০ টাকা জনপ্রতি"}},
        {"text_as_written": "entry fee 30 taka", "kind": "price"},  # a translation, not the review's words
    ]}, logic, set(DISTRICTS), "m")
    check("Bangla text is matched in its own script", len(reports) == 1 and reports[0]["detail_price"] == "৩০ টাকা জনপ্রতি")
    check("an English translation of Bangla text is rejected", drops["text_not_in_review"] == 1)
    check("an invalid first-hand value becomes 'unclear'", facts["first_hand_visit"] == "unclear")


def test_prompt_and_estimate() -> None:
    print("The instructions sent to the AI")
    logic = ur.load_logic()
    batch = pd.DataFrame([row("R1", HOTEL_REVIEW), row("R2", BANGLA_REVIEW, "bn")])
    prompt = ur.build_prompt(batch, logic, DISTRICTS)
    check("every review id is in the prompt", "R1" in prompt and "R2" in prompt)
    check("Bangla text is sent as Bangla, not escaped", BANGLA_REVIEW in prompt)
    check("the reviewed place and its district are given", "Sea Cox Hotel" in prompt and "Cox's Bazar" in prompt)
    check("the allowed kinds are listed", all(k in prompt for k in logic["kinds"]))
    long = row("R3", "x" * 10000)
    check("very long reviews are cut to the limit",
          ("x" * (logic["batch"]["max_review_chars"] + 1)) not in ur.build_prompt(pd.DataFrame([long]), logic, DISTRICTS))
    est = ur.estimate(batch, logic, DISTRICTS)
    check("estimate counts calls", est["calls"] == 1 and est["reviews"] == 2)
    check("Bangla is estimated at more tokens per character", ur.estimate_tokens("ক" * 100) > ur.estimate_tokens("a" * 100))


class FakeLLM:
    model = "fake-model"


def test_run_is_incremental() -> None:
    print("Running: incremental, cached, never pays twice")
    logic = ur.load_logic()
    logic["batch"]["seconds_between_calls"] = 0
    logic["batch"]["reviews_per_call"] = 2
    sample = pd.DataFrame([row("R1", HOTEL_REVIEW), row("R2", BANGLA_REVIEW, "bn"),
                           row("R3", "the staff were polite enough"), row("R4", "Nice clock")])
    calls: list[str] = []

    def ask(llm, prompt, max_tokens):
        ids = [i for i in ["R1", "R2", "R3"] if f'"id": "{i}"' in prompt]
        calls.append(",".join(ids))
        answer = {"reviews": [{"id": i, "first_hand_visit": "yes", "reports": [
            report() if i == "R1" else {"text_as_written": "এন্ট্রি ফি", "kind": "price"} if i == "R2" else {}
        ]} for i in ids if i != "R3"]}  # R3 is left out of the answer on purpose
        return answer, json.dumps(answer, ensure_ascii=False)

    with tempfile.TemporaryDirectory() as tmp:
        old = ur.OUT_DIR
        ur.OUT_DIR = Path(tmp)
        try:
            log = ur.understand(sample, logic, DISTRICTS, FakeLLM(), ask=ask, now=lambda: "T")
            check("a review left out of an answer is asked once more in the same run",
                  calls == ["R1,R2", "R3", "R3"], str(calls))
            check("a review under the word limit is never sent", not any("R4" in c for c in calls))
            check("it is recorded as skipped, not failed", log["skipped_as_empty"] == 1
                  and "R4" in ur.already_understood(logic["logic_version"]))
            check("reviews answered are recorded ok", log["reviews_ok"] == 2)
            check("a review missing twice is recorded, not lost", log["reviews_failed"] == 1)
            reports = pd.read_csv(ur.paths(logic["logic_version"])["reports"])
            check("reports are written", len(reports) == 2)

            calls.clear()
            log2 = ur.understand(sample, logic, DISTRICTS, FakeLLM(), ask=ask, now=lambda: "T")
            check("a second run only retries what failed", set(calls) == {"R3"}, str(calls))
            check("finished and skipped reviews are not sent again", log2["already_done"] == 3)

            sheet = Path(tmp) / "sheet.csv"
            n = ur.write_check_sheet(sample, logic["logic_version"], sheet)
            text = sheet.read_text(encoding="utf-8-sig")
            check("check sheet lists every report", n == 2)
            est = ur.estimate(sample, logic, DISTRICTS)
            check("the estimate leaves out reviews that will be skipped",
                  est["skipped_as_empty"] == 1 and est["reviews"] == 3)
            check("check sheet has the columns a person fills", "RIGHT? (yes/no/partly)" in text and "WHAT IT MISSED" in text)
            check("check sheet keeps Bangla readable", "এন্ট্রি ফি" in text)
        finally:
            ur.OUT_DIR = old


def test_cache_reuse() -> None:
    print("A cached answer is reused instead of calling again")
    logic = ur.load_logic()
    logic["batch"]["seconds_between_calls"] = 0
    sample = pd.DataFrame([row("R1", HOTEL_REVIEW)])
    with tempfile.TemporaryDirectory() as tmp:
        old = ur.OUT_DIR
        ur.OUT_DIR = Path(tmp)
        try:
            answer = {"reviews": [{"id": "R1", "reports": [report()]}]}
            key = ur.cache_key(logic["logic_version"], "fake-model", ["R1"])
            ur.paths(logic["logic_version"])["raw"].write_text(
                json.dumps({"key": key, "raw": json.dumps(answer)}) + "\n", encoding="utf-8")

            def must_not_call(*_):
                raise AssertionError("called the AI although the answer was cached")

            log = ur.understand(sample, logic, DISTRICTS, FakeLLM(), ask=must_not_call, now=lambda: "T")
            check("no call is made when the answer is cached", log["calls"] == 0 and log["cached_calls"] == 1)
            check("the cached answer is still validated and saved", log["reports"] == 1)
        finally:
            ur.OUT_DIR = old


def test_daily_quota_stops_the_run() -> None:
    print("A used-up daily allowance stops the run at once")
    import llm_client

    class Refused(Exception):
        status_code = 429

    daily = Refused("Quota exceeded for metric: generate_content_free_tier_requests, "
                    "Generate content requests per day limit exceeded on Free Tier.")
    minute = Refused("Rate limit: requests per minute exceeded")
    check("a per-day 429 is recognised", llm_client.is_daily_quota(daily))
    check("a per-minute 429 is not treated as daily", not llm_client.is_daily_quota(minute))

    attempts: list[int] = []

    class FakeCompletions:
        def create(self, **_):
            attempts.append(1)
            raise daily

    class FakeClient:
        chat = type("C", (), {"completions": FakeCompletions()})()

    try:
        llm_client.call_json(llm_client.LLM(FakeClient(), "m", "gemini"), "p")
        check("call_json raises QuotaExhausted", False)
    except llm_client.QuotaExhausted:
        check("call_json raises QuotaExhausted", True)
    check("a daily-quota refusal is not retried", len(attempts) == 1, str(len(attempts)))

    logic = ur.load_logic()
    logic["batch"]["seconds_between_calls"] = 0
    logic["batch"]["reviews_per_call"] = 1
    sample = pd.DataFrame([row("Q1", HOTEL_REVIEW), row("Q2", HOTEL_REVIEW), row("Q3", HOTEL_REVIEW)])
    calls: list[str] = []

    def ask(llm, prompt, max_tokens):
        calls.append(prompt)
        if len(calls) == 2:
            raise llm_client.QuotaExhausted("used up")
        return {"reviews": [{"id": "Q1", "reports": [report()]}]}, "{}"

    with tempfile.TemporaryDirectory() as tmp:
        old = ur.OUT_DIR
        ur.OUT_DIR = Path(tmp)
        try:
            log = ur.understand(sample, logic, DISTRICTS, FakeLLM(), ask=ask, now=lambda: "T")
            check("the run stops at the refusal", len(calls) == 2 and "stopped_early" in log)
            check("unreached reviews are not marked failed", log["reviews_failed"] == 0)
            check("they stay on the to-do list", ur.already_understood(logic["logic_version"]) == {"Q1"})
        finally:
            ur.OUT_DIR = old


def test_run_never_stops_midway() -> None:
    print("A long run keeps everything it was given and carries on")
    import llm_client

    # 1. A cut-off answer: the finished reviews are kept, the rest ride in the next request.
    cut = ('{"reviews": [{"id": "A1", "reports": []}, {"id": "A2", "reports": [{"text_as_written": "x"}]},'
           ' {"id": "A3", "reports": [{"text_as_wr')
    got = llm_client.salvage_reviews(cut)
    check("a cut-off answer keeps its finished reviews", [r["id"] for r in got["reviews"]] == ["A1", "A2"])
    check("an answer cut off before any review keeps nothing", llm_client.salvage_reviews('{"revi') == {"reviews": []})

    class Choice:
        finish_reason = "length"
        message = type("M", (), {"content": cut})()

    sent: list[dict] = []

    class Completions:
        def create(self, **kw):
            sent.append(kw)
            return type("R", (), {"choices": [Choice()]})()

    client = type("C", (), {"chat": type("Chat", (), {"completions": Completions()})()})()
    answer, raw = llm_client.call_json(llm_client.LLM(client, "m", "gemini"), "p", 100, salvage=True,
                                       reasoning_effort="low")
    check("a cut-off answer is not asked again (it would be cut off again)", len(sent) == 1)
    check("it comes back salvaged and marked", answer.get("_truncated") and len(answer["reviews"]) == 2)
    check("thinking is turned down so the answer has room", sent[0].get("reasoning_effort") == "low")

    # 1b. A finished answer with a broken spot (seen live on 4 Dec): keep what parses, never pay again.
    broken = '```json\n{"reviews": [{"id": "B1", "reports": []}, {"id": "B2", "reports": [{"text_as_written": "a"b"}]}]}'

    class BrokenChoice:
        finish_reason = "stop"
        message = type("M", (), {"content": broken})()

    sent.clear()

    class BrokenCompletions:
        def create(self, **kw):
            sent.append(kw)
            return type("R", (), {"choices": [BrokenChoice()]})()

    bclient = type("C", (), {"chat": type("Chat", (), {"completions": BrokenCompletions()})()})()
    answer, _ = llm_client.call_json(llm_client.LLM(bclient, "m", "gemini"), "p", 100, salvage=True,
                                     sleep=lambda s: None)
    check("a broken answer is not asked again", len(sent) == 1, str(len(sent)))
    check("its complete reviews are kept", [r["id"] for r in answer["reviews"]] == ["B1"] and answer["_truncated"])

    # 2. Waits: a per-minute refusal waits a minute; an overloaded server waits longer still.
    class E(Exception):
        def __init__(self, status):
            super().__init__(f"status {status}")
            self.status_code = status
    check("a per-minute limit waits a full minute", llm_client._wait_before_retry(E(429), 1) >= 60)
    check("an overloaded server waits at least 30 s", llm_client._wait_before_retry(E(503), 1) >= 30)

    # 3. Overload, then success: retried with waits, nothing lost.
    state = {"n": 0}

    class Flaky:
        def create(self, **kw):
            state["n"] += 1
            if state["n"] < 3:
                raise E(503)
            msg = type("M", (), {"content": '{"reviews": []}'})()
            return type("R", (), {"choices": [type("Ch", (), {"finish_reason": "stop", "message": msg})()]})()

    waits: list[float] = []
    flaky = type("C", (), {"chat": type("Chat", (), {"completions": Flaky()})()})()
    llm_client.call_json(llm_client.LLM(flaky, "m", "gemini"), "p", 100, retries=4, sleep=waits.append)
    check("an overloaded server is waited out", state["n"] == 3 and len(waits) == 2 and min(waits) >= 30)

    # 4. A model that refuses the thinking setting is asked again without it.
    seen: list = []

    class NoEffort:
        def create(self, **kw):
            seen.append(kw.get("reasoning_effort"))
            if kw.get("reasoning_effort"):
                bad = E(400)
                bad.args = ("Invalid argument: reasoning_effort is not supported",)
                raise bad
            msg = type("M", (), {"content": '{"reviews": []}'})()
            return type("R", (), {"choices": [type("Ch", (), {"finish_reason": "stop", "message": msg})()]})()

    ne = type("C", (), {"chat": type("Chat", (), {"completions": NoEffort()})()})()
    llm_client.call_json(llm_client.LLM(ne, "m", "gemini"), "p", 100, reasoning_effort="low", sleep=lambda s: None)
    check("a model without the thinking setting is asked without it", seen == ["low", None], str(seen))

    # 5. The run: cut-off answers, failures and the daily cap.
    logic = ur.load_logic()
    logic["batch"].update({"seconds_between_calls": 0, "reviews_per_call": 3, "max_calls_per_run": None})
    sample = pd.DataFrame([row(f"S{i}", HOTEL_REVIEW) for i in range(7)])
    asked: list[list[str]] = []
    id_re = __import__("re").compile(r'"id": "(S\d)"')

    def ask_cut(llm, prompt, max_tokens):  # every answer is cut off after 2 reviews
        ids = id_re.findall(prompt)
        asked.append(ids)
        return {"reviews": [{"id": i, "reports": [report()]} for i in ids[:2]], "_truncated": True}, "{}"

    with tempfile.TemporaryDirectory() as tmp:
        old = ur.OUT_DIR
        ur.OUT_DIR = Path(tmp)
        try:
            log = ur.understand(sample, logic, DISTRICTS, FakeLLM(), ask=ask_cut, now=lambda: "T")
            check("every review is read although every answer was cut off",
                  log["reviews_ok"] == 7 and log["reviews_failed"] == 0, json.dumps(log, default=str)[:300])
            check("the unfinished review leads the next request", asked[1][0] == asked[0][2], str(asked))
            check("cut-off answers are counted", log.get("answers_cut_off") == len(asked))
        finally:
            ur.OUT_DIR = old

    tries = {"n": 0}

    def ask_down(llm, prompt, max_tokens):
        tries["n"] += 1
        raise RuntimeError("the AI call failed after 4 attempts: 503")

    with tempfile.TemporaryDirectory() as tmp:
        old = ur.OUT_DIR
        ur.OUT_DIR = Path(tmp)
        try:
            log = ur.understand(sample, logic, DISTRICTS, FakeLLM(), ask=ask_down, now=lambda: "T")
            check("a service that keeps failing stops the run after 3 requests", tries["n"] == 3 and "stopped_early" in log)
            check("nothing is marked failed when the service was down",
                  log["reviews_failed"] == 0 and not ur.already_understood(logic["logic_version"]))
        finally:
            ur.OUT_DIR = old

    logic["batch"]["max_calls_per_run"] = 2
    asked.clear()
    with tempfile.TemporaryDirectory() as tmp:
        old = ur.OUT_DIR
        ur.OUT_DIR = Path(tmp)
        try:
            log = ur.understand(sample, logic, DISTRICTS, FakeLLM(), ask=ask_cut, now=lambda: "T")
            check("the run never goes over its request limit", len(asked) == 2 and "stopped_early" in log)
            check("what it read before the limit is kept", len(ur.already_understood(logic["logic_version"])) == 4)
        finally:
            ur.OUT_DIR = old

    check("the client never retries on its own (each retry would spend the allowance)",
          "max_retries\": 0" in Path(llm_client.__file__).read_text(encoding="utf-8"))
    current = ur.load_logic()["batch"]
    check("today's rules cap a run at the free 20 requests", current.get("max_calls_per_run") == 20)


def test_paid_guard() -> None:
    print("Nothing is spent without permission")
    env = {k: os.environ.pop(k) for k in ["GEMINI_API_KEY", "OPENAI_API_KEY"] if k in os.environ}
    try:
        import llm_client
        try:
            llm_client.connect()
            check("connect() refuses without a key", "GEMINI_API_KEY" in os.environ)  # only if a real .env has one
        except llm_client.NoKey as exc:
            check("connect() refuses without a key, in plain words", "Paste a Gemini key" in str(exc))
    finally:
        os.environ.update(env)
    code = ur.main(["--run", "--sample", "pilot"]) if (ur.OUT_DIR / "pilot_sample.csv").exists() else 2
    check("--run without --allow-paid does not start", code == 2)


def test_pilot_sample() -> None:
    print("The pilot sample")
    logic = ur.load_logic()
    corpus = pd.DataFrame(
        [row(f"E{i}", "english review text " * 5, "en") for i in range(60)]
        + [row(f"B{i}", "বাংলা রিভিউ " * 10, "bn") for i in range(60)]
        + [row(f"M{i}", "mixed review " * 6, "mixed") for i in range(30)]
        + [row(f"L{i}", "onek sundor jaiga " * 4, "bn-latn") for i in range(30)]
    )
    corpus.loc[corpus.index % 7 == 0, "place_kind"] = "attraction"
    a = ur.pilot_sample(corpus, logic, {"E1", "B2"})
    b = ur.pilot_sample(corpus.sample(frac=1, random_state=3), logic, {"E1", "B2"})
    check("the pilot has the configured size", len(a) == logic["pilot"]["size"])
    check("no review is chosen twice", a["review_id"].is_unique)
    check("the same reviews are chosen whatever the file order", set(a["review_id"]) == set(b["review_id"]))
    counts = Counter(a["language"])
    check("every language is represented as configured",
          all(counts[lang] == round(logic["pilot"]["size"] * share)
              for lang, share in logic["pilot"]["language_quota"].items()), str(dict(counts)))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    test_logic_file()
    test_validation()
    test_prompt_and_estimate()
    test_run_is_incremental()
    test_cache_reuse()
    test_daily_quota_stops_the_run()
    test_run_never_stops_midway()
    test_paid_guard()
    test_pilot_sample()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
