"""FFmpeg audio extraction from video."""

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


def extract_audio(file_id: str, format: str = "mp3") -> str:
    """Extract audio from video. Returns output_id."""
    if format not in ("mp3", "wav"):
        raise ValueError("format must be 'mp3' or 'wav'")
    input_path = resolve_video_path(file_id)
    out, _ = _extract(input_path, format)
    return out.name


def extract_audio_path(input_path: Path, format: str = "mp3") -> tuple[Path, dict]:
    if format not in ("mp3", "wav"):
        raise ValueError("format must be 'mp3' or 'wav'")
    return _extract(input_path, format)


def _extract(input_path: Path, format: str) -> tuple[Path, dict]:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    if format == "mp3":
        output_path = settings.output_dir / f"audio_{job_id}.mp3"
        codec_args = ["-acodec", "libmp3lame"]
    else:
        output_path = settings.output_dir / f"audio_{job_id}.wav"
        codec_args = ["-acodec", "pcm_s16le"]
    _run(["ffmpeg", "-y", "-i", str(input_path), "-vn", *codec_args, str(output_path)])
    return output_path, {"format": format}
