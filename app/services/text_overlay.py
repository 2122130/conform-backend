"""FFmpeg drawtext: add custom text overlay at arbitrary position."""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from app.config import settings
from app.services.video_paths import resolve_video_path

_POSITION_MAP = {
    "top-left":      "x=20:y=20",
    "top-center":    "x=(w-tw)/2:y=20",
    "top-right":     "x=w-tw-20:y=20",
    "center":        "x=(w-tw)/2:y=(h-th)/2",
    "bottom-left":   "x=20:y=h-th-20",
    "bottom-center": "x=(w-tw)/2:y=h-th-20",
    "bottom-right":  "x=w-tw-20:y=h-th-20",
}


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode(errors="replace") or "ffmpeg failed")


def add_text_overlay(
    file_id: str,
    text: str,
    position: str = "center",
    font_size: int = 40,
    color: str = "white",
    start_time: float = 0.0,
    end_time: float = -1.0,
) -> str:
    input_path = resolve_video_path(file_id)
    out, _ = _apply_text_overlay(input_path, text, position, font_size, color, start_time, end_time)
    return out.name


def add_text_overlay_path(
    input_path: Path,
    text: str,
    position: str = "center",
    font_size: int = 40,
    color: str = "white",
    start_time: float = 0.0,
    end_time: float = -1.0,
) -> tuple[Path, dict]:
    return _apply_text_overlay(input_path, text, position, font_size, color, start_time, end_time)


def _apply_text_overlay(
    input_path: Path,
    text: str,
    position: str,
    font_size: int,
    color: str,
    start_time: float,
    end_time: float,
) -> tuple[Path, dict]:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    output_path = settings.output_dir / f"textoverlay_{job_id}.mp4"

    xy = _POSITION_MAP.get(position, _POSITION_MAP["center"])

    # Escape special chars for FFmpeg drawtext filter
    safe_text = text.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")

    enable = ""
    if start_time > 0 or end_time >= 0:
        t_end = end_time if end_time >= 0 else 999999
        enable = f":enable='between(t,{start_time},{t_end})'"

    vf = (
        f"drawtext=text='{safe_text}'"
        f":fontsize={font_size}"
        f":fontcolor={color}"
        f":box=1:boxcolor=black@0.4:boxborderw=4"
        f":{xy}"
        f"{enable}"
    )

    _run([
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264",
        "-c:a", "copy",
        "-preset", "fast",
        str(output_path),
    ])

    return output_path, {
        "text": text,
        "position": position,
        "font_size": font_size,
        "color": color,
        "start_time": start_time,
        "end_time": end_time,
    }
