"""Saving places to an account: what the page needs to sign a traveller in.

    GET /api/account/config

Saved places live in the owner's Supabase project (free tier is enough): the traveller signs in with
Google through Supabase, and their saved places are rows in `saved_places`, which only they can read
or change (row-level security; see `config/supabase_saved_places.sql`). This server never sees the
traveller's password or Google token; it only tells the page where the Supabase project is.

The two values are public by design (Supabase's "anon" key is meant to be in web pages; the
row-level rules are what protect the data). The owner sets them once in `.env` or the hosting
dashboard:

    SUPABASE_URL=https://<project>.supabase.co
    SUPABASE_ANON_KEY=<the project's anon public key>

Without them, saving still works, on this device only (the page keeps the list in the browser).
"""

from __future__ import annotations

import os

from fastapi import APIRouter

router = APIRouter(prefix="/api/account", tags=["account"])


@router.get("/config")
def account_config() -> dict:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    enabled = bool(url.startswith("https://") and key)
    return {
        "enabled": enabled,
        "supabase_url": url if enabled else None,
        "supabase_anon_key": key if enabled else None,
        "providers": ["google"] if enabled else [],
        "note": None if enabled else "Accounts are not set up on this server; saved places stay on this device.",
    }
