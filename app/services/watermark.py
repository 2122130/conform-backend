from __future__ import annotations

import subprocess
import uuid
from pathlib import Path


def _run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "ffmpeg failed")


def _escape_drawtext(text: str) -> str:
    return text.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")


def add_watermark(input_path: Path, output_path: Path, text: str) -> dict:
    escaped = _escape_drawtext(text)
    vf = f"drawtext=text='{escaped}':fontsize=24:fontcolor=white@0.7:x=w-tw-20:y=h-th-20"
    _run_ffmpeg(["-i", str(input_path), "-vf", vf, "-c:a", "copy", str(output_path)])
    return {"text": text}


def process_watermark(input_path: Path, text: str = "Made with Conform") -> tuple[Path, dict]:
    from app.config import settings

    job_id = uuid.uuid4().hex[:12]
    out = settings.output_dir / f"watermark_{job_id}.mp4"
    meta = add_watermark(input_path, out, text)
    return out, meta
