"""Supabase waitlist — LP email signups with capacity limit."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
TABLE = "waitlist_signups"


def _client():
    from supabase import create_client

    return create_client(settings.supabase_url, settings.supabase_key)


def _sync_stats() -> dict[str, int]:
    if not settings.supabase_url or not settings.supabase_key:
        return {"total": 0, "max": settings.waitlist_max, "remaining": settings.waitlist_max}

    client = _client()
    res = (
        client.table(TABLE)
        .select("id", count="exact")
        .limit(0)
        .execute()
    )
    total = res.count or 0
    max_slots = settings.waitlist_max
    return {
        "total": total,
        "max": max_slots,
        "remaining": max(0, max_slots - total),
    }


def _sync_signup(email: str, source: str, plan_id: str | None = None) -> dict[str, Any]:
    if not settings.supabase_url or not settings.supabase_key:
        raise RuntimeError(
            "Supabase is not configured. Set SUPABASE_URL and SUPABASE_KEY in backend/.env"
        )

    normalized = email.strip().lower()
    if not EMAIL_RE.match(normalized):
        raise ValueError("invalid_email")

    stats = _sync_stats()
    if stats["remaining"] <= 0:
        raise ValueError("waitlist_full")

    client = _client()

    existing = (
        client.table(TABLE)
        .select("id")
        .eq("email", normalized)
        .limit(1)
        .execute()
    )
    if existing.data:
        raise ValueError("already_registered")

    row: dict[str, Any] = {"email": normalized, "source": source}
    if plan_id and plan_id.strip():
        row["plan_id"] = plan_id.strip()

    client.table(TABLE).insert(row).execute()
    stats = _sync_stats()
    return {
        "email": normalized,
        "total": stats["total"],
        "remaining": stats["remaining"],
        "max": stats["max"],
    }


async def get_stats_async() -> dict[str, int]:
    try:
        return await asyncio.to_thread(_sync_stats)
    except Exception:
        logger.exception("Failed to fetch waitlist stats")
        return {"total": 0, "max": settings.waitlist_max, "remaining": settings.waitlist_max}


async def signup_async(email: str, source: str = "lp", plan_id: str | None = None) -> dict[str, Any]:
    return await asyncio.to_thread(_sync_signup, email, source, plan_id)
