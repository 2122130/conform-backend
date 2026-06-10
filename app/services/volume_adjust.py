"""FFmpeg volume adjustment using -af volume filter."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.config import settings
from app.services.video_paths import resolve_video_path
from app.services._ffmpeg_utils import run_ffmpeg


def adjust_volume(file_id: str, volume: float) -> str:
    """volume: 0.0=mute, 1.0=original, 2.0=double."""
    if volume < 0:
        raise ValueError("volume must be >= 0")

    input_path = resolve_video_path(file_id)
    out, _ = _apply_volume(input_path, volume)
    return out.name


def adjust_volume_path(input_path: Path, volume: float) -> tuple[Path, dict]:
    if volume < 0:
        raise ValueError("volume must be >= 0")
    return _apply_volume(input_path, volume)


def _apply_volume(input_path: Path, volume: float) -> tuple[Path, dict]:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    output_path = settings.output_dir / f"volume_{job_id}.mp4"

    run_ffmpeg([
        "-y", "-i", str(input_path),
        "-af", f"volume={volume:.4f}",
        "-c:v", "copy",
        str(output_path),
    ])

    return output_path, {"volume": volume}
