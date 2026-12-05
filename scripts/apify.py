"""
A small Apify client for the collectors: run an actor, wait for it, read its
results and its real cost, and read this month's spend so the monthly limit in
the admin panel can be enforced before anything is started.

The token comes from the APIFY_TOKEN environment variable (a GitHub secret set
in the admin panel). It is sent as a header, never in a URL, so it cannot end
up in a log.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

API = "https://api.apify.com/v2"
FINISHED = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}


class ApifyError(RuntimeError):
    """A plain-language failure the collector can print as it is."""


def token() -> str:
    value = os.environ.get("APIFY_TOKEN", "").strip()
    if not value:
        raise ApifyError("No Apify key: paste one in the admin panel under API keys.")
    return value


def _call(method: str, path: str, body: dict | None = None, timeout: int = 60):
    request = urllib.request.Request(
        API + path, data=json.dumps(body).encode("utf-8") if body is not None else None, method=method,
        headers={"Authorization": f"Bearer {token()}", "Content-Type": "application/json",
                 "User-Agent": "touristinbd-collector"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        hints = {401: "the Apify key is wrong or expired", 402: "the Apify account is out of credit",
                 403: "the Apify key may not run this actor", 404: "Apify cannot find that actor (check config/collectors.json)"}
        raise ApifyError(f"Apify said no: {hints.get(exc.code, f'error {exc.code}')}.") from None
    except urllib.error.URLError:
        raise ApifyError("Cannot reach Apify right now.") from None


def month_usage() -> tuple[float | None, float | None]:
    """(spent this billing month, the account's own monthly limit) in US$, or (None, None) if unknown."""
    data = (_call("GET", "/users/me/limits") or {}).get("data") or {}
    used = (data.get("current") or {}).get("monthlyUsageUsd")
    limit = (data.get("limits") or {}).get("maxMonthlyUsageUsd")
    return (float(used) if used is not None else None, float(limit) if limit is not None else None)


def run_actor(actor: str, actor_input: dict, wait_seconds: int = 1800, poll_seconds: int = 15,
              sleep=time.sleep, info: dict | None = None) -> tuple[list[dict], float]:
    """Start an actor, wait for it, return (its result items, what it cost in US$).
    `info`, if given, receives the run's id and dataset id: Apify keeps the results for 7 days, so
    a batch that fails to import can be fetched again with dataset_items() without paying twice."""
    started = _call("POST", f"/acts/{actor.replace('/', '~')}/runs", actor_input)
    run = (started or {}).get("data") or {}
    run_id = run.get("id")
    if not run_id:
        raise ApifyError("Apify did not start the run.")
    waited = 0
    while run.get("status") not in FINISHED:
        if waited >= wait_seconds:
            raise ApifyError(f"The Apify run {run_id} is still going after {wait_seconds // 60} minutes; "
                             "its results can be imported later from the Apify console.")
        sleep(poll_seconds)
        waited += poll_seconds
        run = (_call("GET", f"/actor-runs/{run_id}") or {}).get("data") or {}
    cost = float(run.get("usageTotalUsd") or 0.0)
    if run.get("status") != "SUCCEEDED":
        raise ApifyError(f"The Apify run ended as {run.get('status')} (it cost ${cost:.2f}).")
    if info is not None:
        info.update(run_id=run_id, dataset_id=run.get("defaultDatasetId"))
    return dataset_items(run["defaultDatasetId"]), cost


def dataset_items(dataset_id: str) -> list[dict]:
    """The stored results of a finished run (reading them runs nothing and collects nothing new)."""
    return _call("GET", f"/datasets/{dataset_id}/items?clean=true&format=json", timeout=300) or []
