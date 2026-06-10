"""FFmpeg speed change using setpts + atempo filters."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.config import settings
from app.services.video_paths import resolve_video_path
from app.services._ffmpeg_utils import run_ffmpeg


def _build_atempo_chain(speed: float) -> str:
    """Build atempo filter chain. atempo is limited to 0.5-2.0, so chain for extremes."""
    filters: list[str] = []
    remaining = speed

    if speed >= 1.0:
        while remaining > 2.0 + 1e-9:
            filters.append("atempo=2.0")
            remaining /= 2.0
        filters.append(f"atempo={remaining:.6f}")
    else:
        while remaining < 0.5 - 1e-9:
            filters.append("atempo=0.5")
            remaining /= 0.5
        filters.append(f"atempo={remaining:.6f}")

    return ",".join(filters)


def change_speed(file_id: str, speed: float) -> str:
    if speed <= 0:
        raise ValueError("speed must be positive")

    input_path = resolve_video_path(file_id)
    out, _ = _apply_speed(input_path, speed)
    return out.name


def change_speed_path(input_path: Path, speed: float) -> tuple[Path, dict]:
    if speed <= 0:
        raise ValueError("speed must be positive")
    return _apply_speed(input_path, speed)


def _apply_speed(input_path: Path, speed: float) -> tuple[Path, dict]:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    output_path = settings.output_dir / f"speed_{job_id}.mp4"

    pts_factor = 1.0 / speed
    vf = f"setpts={pts_factor:.6f}*PTS"
    af = _build_atempo_chain(speed)

    run_ffmpeg([
        "-y", "-i", str(input_path),
        "-vf", vf,
        "-af", af,
        str(output_path),
    ])

    return output_path, {"speed": speed}
