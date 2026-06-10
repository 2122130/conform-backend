"""動画の頭・尾を秒指定でトリミングする。"""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from app.config import settings


def _run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "ffmpeg failed")


def _get_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip() or "0")


def trim_video_path(
    input_path: Path,
    start_sec: float = 0.0,
    end_sec: float = -1.0,
) -> tuple[Path, dict]:
    """
    動画を [start_sec, end_sec] の範囲にトリミングする。
    end_sec = -1 の場合は動画の終端まで。

    例:
    - 頭の3秒を削除: start_sec=3, end_sec=-1
    - 最後の5秒を削除: start_sec=0, end_sec=(duration-5)
    - 10秒〜30秒を抽出: start_sec=10, end_sec=30
    """
    duration = _get_duration(input_path)
    if duration <= 0:
        raise ValueError("動画の長さを取得できませんでした")

    if end_sec < -0.5:
        # 負の値は「末尾からN秒前まで」を意味する: end_sec = -3 → duration - 3
        end_sec = duration + end_sec
        if end_sec <= 0:
            raise ValueError(f"trim: end_sec の計算結果が0以下です（動画が短すぎる可能性があります）")
    elif end_sec < 0 or end_sec > duration:
        end_sec = duration

    if start_sec < 0:
        start_sec = 0.0

    if end_sec <= start_sec:
        raise ValueError(f"trim: end_sec ({end_sec:.2f}) は start_sec ({start_sec:.2f}) より大きくなければなりません")

    job_id = uuid.uuid4().hex[:12]
    out = settings.output_dir / f"trim_{job_id}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)

    _run_ffmpeg([
        "-ss", str(start_sec),
        "-to", str(end_sec),
        "-i", str(input_path),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "aac",
        str(out),
    ])

    trimmed_duration = end_sec - start_sec
    return out, {
        "original_duration_sec": round(duration, 2),
        "start_sec": round(start_sec, 2),
        "end_sec": round(end_sec, 2),
        "trimmed_duration_sec": round(trimmed_duration, 2),
    }
