"""
選択されたフィラーワードを動画から削除する。
"""
from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from app.config import settings


def _run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or "ffmpeg failed")


def remove_fillers(
    input_path: Path,
    filler_segments: list[dict],
) -> tuple[Path, dict]:
    """
    指定されたフィラー区間を全て削除して結合した動画を返す。
    """
    if not filler_segments:
        raise ValueError("削除するフィラーが指定されていません")

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(input_path),
        ],
        capture_output=True,
        text=True,
    )
    total_duration = float(probe.stdout.strip() or "0")

    sorted_fillers = sorted(filler_segments, key=lambda x: x["start"])

    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for f in sorted_fillers:
        if f["start"] > cursor + 0.05:
            keep.append((cursor, f["start"]))
        cursor = max(cursor, f["end"])
    if cursor < total_duration - 0.05:
        keep.append((cursor, total_duration))

    if not keep:
        raise ValueError("全区間が削除対象です")

    job_id = uuid.uuid4().hex[:12]
    out = settings.output_dir / f"filler_removed_{job_id}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)

    part_paths: list[Path] = []
    list_file = settings.output_dir / f"filler_list_{job_id}.txt"

    for i, (start, end) in enumerate(keep):
        if end - start < 0.05:
            continue
        part = settings.output_dir / f"filler_part_{job_id}_{i}.mp4"
        _run_ffmpeg(
            [
                "-ss",
                str(start),
                "-to",
                str(end),
                "-i",
                str(input_path),
                "-c",
                "copy",
                str(part),
            ]
        )
        part_paths.append(part)

    if not part_paths:
        raise ValueError("有効なクリップがありません")

    if len(part_paths) == 1:
        part_paths[0].rename(out)
    else:
        list_file.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in part_paths),
            encoding="utf-8",
        )
        _run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "23",
                "-c:a",
                "aac",
                str(out),
            ]
        )
        for p in part_paths:
            p.unlink(missing_ok=True)
        list_file.unlink(missing_ok=True)

    removed_count = len(sorted_fillers)
    removed_duration = sum(f["end"] - f["start"] for f in sorted_fillers)

    return out, {
        "removed_count": removed_count,
        "removed_duration_sec": round(removed_duration, 2),
        "original_duration_sec": round(total_duration, 2),
        "output_duration_sec": round(total_duration - removed_duration, 2),
    }
