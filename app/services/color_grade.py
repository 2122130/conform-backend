"""FFmpeg color grading using eq filter."""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from app.config import settings
from app.services.video_paths import resolve_video_path


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode(errors="replace") or "ffmpeg failed")


def color_grade(
    file_id: str,
    brightness: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    gamma: float = 1.0,
) -> str:
    input_path = resolve_video_path(file_id)
    out, _ = _apply_color_grade(input_path, brightness, contrast, saturation, gamma)
    return out.name


def color_grade_path(
    input_path: Path,
    brightness: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    gamma: float = 1.0,
) -> tuple[Path, dict]:
    return _apply_color_grade(input_path, brightness, contrast, saturation, gamma)


def _apply_color_grade(
    input_path: Path,
    brightness: float,
    contrast: float,
    saturation: float,
    gamma: float,
) -> tuple[Path, dict]:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    output_path = settings.output_dir / f"color_{job_id}.mp4"

    vf = (
        f"eq=brightness={brightness:.4f}"
        f":contrast={contrast:.4f}"
        f":saturation={saturation:.4f}"
        f":gamma={gamma:.4f}"
    )

    _run([
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", vf,
        str(output_path),
    ])

    return output_path, {
        "brightness": brightness,
        "contrast": contrast,
        "saturation": saturation,
        "gamma": gamma,
    }
