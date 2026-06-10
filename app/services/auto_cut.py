"""FFmpeg + faster-whisper: silence trim and transcript-based cuts."""

from __future__ import annotations

import json
import re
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


def detect_silence_segments(
    input_path: Path,
    threshold_db: float | None = None,
    min_silence: float | None = None,
) -> list[dict[str, float]]:
    threshold = threshold_db if threshold_db is not None else settings.silence_threshold_db
    min_dur = min_silence if min_silence is not None else settings.min_silence_sec

    cmd = [
        "ffmpeg",
        "-i",
        str(input_path),
        "-af",
        f"silencedetect=noise={threshold}dB:d={min_dur}",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    log = proc.stderr

    starts: list[float] = []
    ends: list[float] = []
    for line in log.splitlines():
        if "silence_start:" in line:
            m = re.search(r"silence_start:\s*([\d.]+)", line)
            if m:
                starts.append(float(m.group(1)))
        if "silence_end:" in line:
            m = re.search(r"silence_end:\s*([\d.]+)", line)
            if m:
                ends.append(float(m.group(1)))

    segments: list[dict[str, float]] = []
    for i, start in enumerate(starts):
        end = ends[i] if i < len(ends) else start
        segments.append({"start": start, "end": end, "type": "silence"})
    return segments


def _probe_duration(input_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(input_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        return 0.0
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return 0.0


def cut_remove_silence(input_path: Path, output_path: Path) -> dict:
    silence = detect_silence_segments(input_path)
    duration = _probe_duration(input_path)

    # Keep non-silent ranges
    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for seg in sorted(silence, key=lambda s: s["start"]):
        if seg["start"] > cursor:
            keep.append((cursor, seg["start"]))
        cursor = max(cursor, seg["end"])
    if cursor < duration:
        keep.append((cursor, duration))

    if not keep:
        keep = [(0.0, duration)]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    list_file = output_path.parent / f"concat_{uuid.uuid4().hex[:8]}.txt"
    part_paths: list[Path] = []

    for i, (start, end) in enumerate(keep):
        if end - start < 0.05:
            continue
        part = output_path.parent / f"part_{i}.mp4"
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
        list_file.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in part_paths),
            encoding="utf-8",
        )

    if len(part_paths) == 1:
        part_paths[0].rename(output_path)
    else:
        _run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-c",
                "copy",
                str(output_path),
            ]
        )

    for p in part_paths:
        if p.exists() and p != output_path:
            p.unlink(missing_ok=True)
    list_file.unlink(missing_ok=True)

    return {
        "mode": "silence",
        "removed_segments": len(silence),
        "kept_clips": len(keep),
        "duration_sec": duration,
    }


def transcribe_segments(input_path: Path) -> list[dict]:
    model = WhisperModel(settings.whisper_model, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(input_path), beam_size=5, word_timestamps=False)
    return [
        {"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
        for s in segments
        if s.text.strip()
    ]


def cut_by_text_query(input_path: Path, output_path: Path, query: str) -> dict:
    segments = transcribe_segments(input_path)
    query_lower = query.lower().strip()
    matches = [s for s in segments if query_lower in s["text"].lower()]

    if not matches:
        raise ValueError(f"No segment matching query: {query}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    list_file = output_path.parent / f"text_concat_{uuid.uuid4().hex[:8]}.txt"
    parts: list[Path] = []

    for i, seg in enumerate(matches):
        part = output_path.parent / f"text_part_{i}.mp4"
        pad = 0.15
        start = max(0.0, seg["start"] - pad)
        end = seg["end"] + pad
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
        parts.append(part)

    list_file.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in parts),
        encoding="utf-8",
    )
    if len(parts) == 1:
        parts[0].rename(output_path)
    else:
        _run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-c",
                "copy",
                str(output_path),
            ]
        )
        for p in parts:
            if p.exists() and p != output_path:
                p.unlink(missing_ok=True)

    list_file.unlink(missing_ok=True)
    return {
        "mode": "text",
        "query": query,
        "matches": matches,
        "transcript": segments,
    }


def process_auto_cut(
    input_path: Path,
    mode: str,
    query: str | None = None,
) -> tuple[Path, dict]:
    job_id = uuid.uuid4().hex[:12]
    out = settings.output_dir / f"autocut_{job_id}.mp4"

    if mode == "silence":
        meta = cut_remove_silence(input_path, out)
    elif mode == "text":
        if not query:
            raise ValueError("query is required for text mode")
        meta = cut_by_text_query(input_path, out, query)
    else:
        raise ValueError(f"Unknown mode: {mode}")

    return out, meta


def export_transcript_json(input_path: Path) -> Path:
    segments = transcribe_segments(input_path)
    out = settings.output_dir / f"transcript_{uuid.uuid4().hex[:8]}.json"
    out.write_text(json.dumps(segments, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
