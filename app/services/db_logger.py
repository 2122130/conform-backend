"""Supabase edit_logs — async insert for data moat / future ML."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)


def _sync_insert(
    user_prompt: str,
    parsed_tasks: dict[str, Any],
    is_undone: bool = False,
) -> str | None:
    if not settings.supabase_url or not settings.supabase_key:
        logger.info("Supabase not configured; skipping edit_logs insert")
        return None

    from supabase import create_client

    client = create_client(settings.supabase_url, settings.supabase_key)
    row_id = str(uuid.uuid4())
    payload = {
        "id": row_id,
        "user_prompt": user_prompt,
        "parsed_tasks": parsed_tasks,
        "is_undone": is_undone,
    }
    client.table("edit_logs").insert(payload).execute()
    return row_id


async def log_edit_async(
    user_prompt: str,
    parsed_tasks: dict[str, Any],
    is_undone: bool = False,
) -> str | None:
    """INSERT into edit_logs without blocking the event loop."""
    try:
        return await asyncio.to_thread(
            _sync_insert,
            user_prompt,
            parsed_tasks,
            is_undone,
        )
    except Exception:
        logger.exception("Failed to write edit_logs to Supabase")
        return None


async def mark_undone_async(log_id: str) -> bool:
    if not settings.supabase_url or not settings.supabase_key:
        return False

    def _update() -> None:
        from supabase import create_client

        client = create_client(settings.supabase_url, settings.supabase_key)
        client.table("edit_logs").update({"is_undone": True}).eq("id", log_id).execute()

    try:
        await asyncio.to_thread(_update)
        return True
    except Exception:
        logger.exception("Failed to mark edit_logs is_undone")
        return False
