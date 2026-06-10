"""FFmpeg reverse for a timeline segment."""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path


def _run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "ffmpeg failed")


def reverse_segment(
    input_path: Path,
    output_path: Path,
    start_sec: float,
    end_sec: float,
) -> dict:
    if end_sec <= start_sec:
        raise ValueError("end_sec must be greater than start_sec")

    work = output_path.parent
    work.mkdir(parents=True, exist_ok=True)
    seg_id = uuid.uuid4().hex[:8]
    before = work / f"before_{seg_id}.mp4"
    segment = work / f"segment_{seg_id}.mp4"
    reversed_seg = work / f"reversed_{seg_id}.mp4"
    after = work / f"after_{seg_id}.mp4"

    duration = end_sec - start_sec

    # Part before
    if start_sec > 0.01:
        _run_ffmpeg(
            ["-ss", "0", "-to", str(start_sec), "-i", str(input_path), "-c", "copy", str(before)]
        )

    # Segment to reverse
    _run_ffmpeg(
        [
            "-ss",
            str(start_sec),
            "-t",
            str(duration),
            "-i",
            str(input_path),
            "-c",
            "copy",
            str(segment),
        ]
    )
    _run_ffmpeg(
        [
            "-i",
            str(segment),
            "-vf",
            "reverse",
            "-af",
            "areverse",
            str(reversed_seg),
        ]
    )

    # Part after
    probe_cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(input_path),
    ]
    proc = subprocess.run(probe_cmd, capture_output=True, text=True)
    total = float(proc.stdout.strip()) if proc.returncode == 0 else end_sec + 1

    if end_sec < total - 0.01:
        _run_ffmpeg(
            ["-ss", str(end_sec), "-i", str(input_path), "-c", "copy", str(after)]
        )

    parts: list[Path] = []
    if before.exists() and start_sec > 0.01:
        parts.append(before)
    parts.append(reversed_seg)
    if after.exists() and end_sec < total - 0.01:
        parts.append(after)

    list_file = work / f"rev_list_{seg_id}.txt"
    list_file.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in parts),
        encoding="utf-8",
    )

    if len(parts) == 1:
        reversed_seg.rename(output_path)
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

    for p in [before, segment, reversed_seg, after, list_file]:
        if p.exists() and p != output_path:
            p.unlink(missing_ok=True)

    return {
        "start_sec": start_sec,
        "end_sec": end_sec,
        "duration_sec": duration,
    }


def process_reverse(input_path: Path, start_sec: float, end_sec: float) -> tuple[Path, dict]:
    job_id = uuid.uuid4().hex[:12]
    out = Path("outputs") / f"reverse_{job_id}.mp4"
    from app.config import settings

    out = settings.output_dir / f"reverse_{job_id}.mp4"
    meta = reverse_segment(input_path, out, start_sec, end_sec)
    return out, meta
