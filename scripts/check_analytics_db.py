"""Supabase analytics views の存在確認。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402


def main() -> int:
    if not settings.supabase_url or not settings.supabase_key:
        print("ERROR: SUPABASE_URL / SUPABASE_KEY not set")
        return 1

    from supabase import create_client

    client = create_client(settings.supabase_url, settings.supabase_key)
    try:
        res = client.from_("v_management_summary").select("*").limit(1).execute()
    except Exception as exc:
        err = str(exc)
        if "does not exist" in err or "PGRST205" in err:
            print("WARN: analytics.sql not run yet")
            print("  -> Supabase SQL Editor: paste full_setup.sql and Run")
            return 2
        print(f"ERROR: {err}")
        return 1

    if res.data is not None:
        print("OK: analytics views ready (v_management_summary)")
        if res.data:
            row = res.data[0]
            print(f"  registered={row.get('total_registered')} remaining={row.get('remaining_slots')}")
        return 0

    print("ERROR: unexpected response from v_management_summary")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
