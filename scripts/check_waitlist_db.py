"""Supabase waitlist 接続確認スクリプト。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.services.waitlist import _sync_stats  # noqa: E402


def main() -> int:
    if not settings.supabase_url or not settings.supabase_key:
        print("ERROR: SUPABASE_URL / SUPABASE_KEY が backend/.env に未設定です")
        return 1

    if "/rest/v1" in settings.supabase_url:
        print("WARN: SUPABASE_URL に /rest/v1/ が含まれています。https://xxxx.supabase.co 形式に修正してください")

    try:
        stats = _sync_stats()
    except Exception as exc:
        print(f"ERROR: Supabase 接続失敗 — {exc}")
        return 1

    print("OK: Supabase 接続成功")
    print(f"  登録数: {stats['total']} / {stats['max']}")
    print(f"  残り枠: {stats['remaining']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
