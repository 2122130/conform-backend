"""FFmpeg crop: trim video to a rectangular region or aspect-ratio preset."""

from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

from app.config import settings
from app.services.video_paths import resolve_video_path

_PRESET_RATIOS: dict[str, tuple[int, int]] = {
    "16:9": (16, 9),
    "9:16": (9, 16),
    "1:1":  (1, 1),
    "4:3":  (4, 3),
}


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode(errors="replace") or "ffmpeg failed")


def crop_video(
    file_id: str,
    x: int = 0,
    y: int = 0,
    width: int = -1,
    height: int = -1,
    preset: str = "",
) -> str:
    input_path = resolve_video_path(file_id)
    out, _ = _apply_crop(input_path, x, y, width, height, preset)
    return out.name


def crop_video_path(
    input_path: Path,
    x: int = 0,
    y: int = 0,
    width: int = -1,
    height: int = -1,
    preset: str = "",
) -> tuple[Path, dict]:
    return _apply_crop(input_path, x, y, width, height, preset)


def _apply_crop(
    input_path: Path,
    x: int,
    y: int,
    width: int,
    height: int,
    preset: str,
) -> tuple[Path, dict]:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    output_path = settings.output_dir / f"crop_{job_id}.mp4"

    if preset and preset in _PRESET_RATIOS:
        pw, ph = _PRESET_RATIOS[preset]
        # Center crop to target aspect ratio
        vf = (
            f"crop=if(gt(iw\\,ih*{pw}/{ph})\\,ih*{pw}/{ph}\\,iw):"
            f"if(gt(ih\\,iw*{ph}/{pw})\\,iw*{ph}/{pw}\\,ih)"
        )
        meta: dict = {"preset": preset}
    else:
        w_expr = str(width) if width > 0 else "iw"
        h_expr = str(height) if height > 0 else "ih"
        vf = f"crop={w_expr}:{h_expr}:{x}:{y}"
        meta = {"x": x, "y": y, "width": width, "height": height}

    _run([
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264",
        "-c:a", "copy",
        "-preset", "fast",
        str(output_path),
    ])

    return output_path, meta
