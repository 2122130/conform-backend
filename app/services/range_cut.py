"""
指定した時間範囲をカットするサービス
例: start=24.0, end=26.0 → 0〜24秒 + 26秒〜末尾 を結合
"""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from app.config import settings
from app.services.video_paths import resolve_video_path
from app.services._ffmpeg_utils import run_ffmpeg


def cut_range_path(input_path: Path, start: float, end: float) -> tuple[Path, dict]:
    """任意Pathを受け取りカット。task_executor向け。"""
    output_dir = settings.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    job_id = uuid.uuid4().hex[:12]
    part1 = output_dir / f"range_p1_{job_id}.mp4"
    part2 = output_dir / f"range_p2_{job_id}.mp4"
    final = output_dir / f"range_cut_{job_id}.mp4"
    concat_list = output_dir / f"range_list_{job_id}.txt"

    if start > 0:
        run_ffmpeg(["-y", "-i", str(input_path),
                    "-t", str(start), "-c", "copy", str(part1)])

    run_ffmpeg(["-y", "-i", str(input_path),
                "-ss", str(end), "-c", "copy", str(part2)])

    parts: list[str] = []
    if start > 0 and part1.exists():
        parts.append(str(part1))
    if part2.exists():
        parts.append(str(part2))

    if not parts:
        raise ValueError("カット後に映像が残りません")

    if len(parts) == 1:
        shutil.copy(parts[0], str(final))
    else:
        concat_list.write_text(
            "\n".join(f"file '{p}'" for p in parts), encoding="utf-8"
        )
        run_ffmpeg(["-y", "-f", "concat", "-safe", "0",
                    "-i", str(concat_list), "-c", "copy", str(final)])

    for p in [part1, part2, concat_list]:
        try:
            p.unlink()
        except OSError:
            pass

    meta = {
        "start": start,
        "end": end,
        "removed_sec": round(end - start, 3),
    }
    return final, meta


def cut_range(file_id: str, start: float, end: float) -> str:
    """file_idからファイルを解決してカット。HTTPエンドポイント向け。"""
    input_path = resolve_video_path(file_id)
    final, _ = cut_range_path(input_path, start, end)
    return final.name


