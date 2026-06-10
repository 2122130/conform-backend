"""FFmpeg BGM mixing into video."""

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


def _has_audio(path: Path) -> bool:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a",
            "-show_entries", "stream=codec_type",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True, text=True,
    )
    return bool(proc.stdout.strip())


def bgm_add(video_file_id: str, bgm_file_id: str, bgm_volume: float = 0.3) -> str:
    """Mix BGM into video. Returns output_id."""
    video_path = resolve_video_path(video_file_id)
    bgm_path = resolve_video_path(bgm_file_id)
    out, _ = _mix(video_path, bgm_path, bgm_volume)
    return out.name


def bgm_add_path(video_path: Path, bgm_path: Path, bgm_volume: float = 0.3) -> tuple[Path, dict]:
    return _mix(video_path, bgm_path, bgm_volume)


def _mix(video_path: Path, bgm_path: Path, bgm_volume: float) -> tuple[Path, dict]:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    output_path = settings.output_dir / f"bgm_{job_id}.mp4"

    video_has_audio = _has_audio(video_path)

    if video_has_audio:
        filter_complex = (
            f"[1:a]volume={bgm_volume:.4f}[bgm];"
            "[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
    else:
        filter_complex = f"[1:a]volume={bgm_volume:.4f}[aout]"

    _run([
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-stream_loop", "-1", "-i", str(bgm_path),
        "-filter_complex", filter_complex,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-shortest",
        str(output_path),
    ])

    return output_path, {"bgm_volume": bgm_volume, "had_audio": video_has_audio}
