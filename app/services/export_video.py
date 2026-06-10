from __future__ import annotations

import subprocess
import uuid
from pathlib import Path
from typing import Literal

from app.config import settings

_CRF: dict[str, int] = {"high": 18, "medium": 23, "low": 28}
_EXT: dict[str, str] = {"mp4": ".mp4", "webm": ".webm", "mov": ".mov"}


def export_video(
    inp: Path,
    format: Literal["mp4", "webm", "mov"] = "mp4",
    resolution: Literal["original", "1080p", "720p", "480p"] = "original",
    quality: Literal["high", "medium", "low"] = "medium",
    include_audio: bool = True,
) -> tuple[Path, dict]:
    out_name = f"{uuid.uuid4().hex}{_EXT[format]}"
    out = settings.output_dir / out_name

    cmd = ["ffmpeg", "-y", "-i", str(inp)]

    scale_map = {"1080p": "scale=-2:1080", "720p": "scale=-2:720", "480p": "scale=-2:480"}
    if resolution in scale_map:
        cmd += ["-vf", scale_map[resolution]]

    crf = _CRF[quality]

    if format == "webm":
        cmd += ["-c:v", "libvpx-vp9", "-crf", str(crf), "-b:v", "0"]
        cmd += ["-c:a", "libopus"] if include_audio else ["-an"]
    else:
        cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", "fast"]
        cmd += ["-c:a", "aac", "-b:a", "128k"] if include_audio else ["-an"]
        if format == "mov":
            cmd += ["-movflags", "+faststart"]

    cmd.append(str(out))

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-2000:])

    size = out.stat().st_size
    return out, {"size_bytes": size, "format": format, "resolution": resolution, "quality": quality}
