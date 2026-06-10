"""FFmpeg audio track removal from video."""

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


def remove_audio(file_id: str) -> str:
    """Remove audio track from video. Returns output_id."""
    input_path = resolve_video_path(file_id)
    out, _ = _remove(input_path)
    return out.name


def remove_audio_path(input_path: Path) -> tuple[Path, dict]:
    return _remove(input_path)


def _remove(input_path: Path) -> tuple[Path, dict]:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    output_path = settings.output_dir / f"muted_{job_id}.mp4"
    _run(["ffmpeg", "-y", "-i", str(input_path), "-an", "-c:v", "copy", str(output_path)])
    return output_path, {}
