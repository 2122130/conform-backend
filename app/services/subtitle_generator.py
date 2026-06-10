"""faster-whisper + FFmpeg: transcribe audio and burn subtitles into video."""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from faster_whisper import WhisperModel

from app.config import settings


def _run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "ffmpeg failed")


def _srt_timestamp(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _write_srt(segments: list[dict], path: Path) -> None:
    lines = []
    for i, seg in enumerate(segments, 1):
        start = _srt_timestamp(seg["start"])
        end = _srt_timestamp(seg["end"])
        text = seg["text"]
        lines.append(f"{i}\n{start} --> {end}\n{text}\n")
    # UTF-8 with BOM for broad compatibility
    path.write_text("\n".join(lines), encoding="utf-8-sig")


def _subtitle_filter_path(path: Path) -> str:
    """Escape path for FFmpeg subtitles filter (handles Windows drive-letter colon)."""
    posix = path.as_posix()
    # Escape the drive-letter colon: C:/ → C\:/
    if len(posix) >= 2 and posix[1] == ":":
        posix = posix[0] + r"\:" + posix[2:]
    posix = posix.replace("'", r"\'")
    return posix


def _burn_subtitles(input_path: Path, srt_path: Path, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    srt_escaped = _subtitle_filter_path(srt_path)
    style = (
        "FontSize=24,"
        "PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,"
        "Outline=2,"
        "Alignment=2,"
        "MarginV=20"
    )
    vf = f"subtitles='{srt_escaped}':force_style='{style}'"
    _run_ffmpeg([
        "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264",
        "-c:a", "copy",
        "-preset", "fast",
        str(output_path),
    ])


def generate_subtitles(
    input_path: Path,
    language: str = "ja",
) -> tuple[Path, dict]:
    job_id = uuid.uuid4().hex[:12]
    srt_path = settings.output_dir / f"subtitle_{job_id}.srt"
    out = settings.output_dir / f"subtitle_{job_id}.mp4"

    model = WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")
    raw_segments, info = model.transcribe(
        str(input_path),
        language=language,
        beam_size=5,
        word_timestamps=False,
    )
    segments = [
        {"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
        for s in raw_segments
        if s.text.strip()
    ]

    if not segments:
        raise ValueError("音声が検出されませんでした。動画に音声トラックが含まれているか確認してください。")

    _write_srt(segments, srt_path)
    try:
        _burn_subtitles(input_path, srt_path, out)
    finally:
        srt_path.unlink(missing_ok=True)

    return out, {
        "language": language,
        "detected_language": info.language,
        "segments": len(segments),
        "duration_sec": float(info.duration) if info.duration else 0.0,
    }
