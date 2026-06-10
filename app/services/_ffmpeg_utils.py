from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from app.config import settings


def get_ffmpeg() -> str:
    """FFmpegのパスを取得。なければエラー。"""
    path = shutil.which("ffmpeg")
    if path:
        return path
    candidates = [
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    raise RuntimeError("FFmpeg not found. Install from https://ffmpeg.org/download.html")


def run_ffmpeg(args: list, timeout: int = 300) -> subprocess.CompletedProcess:
    """FFmpegコマンドを実行。失敗時は詳細エラーを返す。"""
    cmd = [get_ffmpeg()] + args
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg error: {result.stderr[-500:]}")
    return result


def get_upload_path(file_id: str) -> Path:
    settings.upload_dir.mkdir(exist_ok=True)
    for ext in [".mp4", ".mov", ".avi", ".mkv", ".webm", ".mp3", ".wav", ".m4a"]:
        p = settings.upload_dir / f"{file_id}{ext}"
        if p.exists():
            return p
    raise FileNotFoundError(f"File not found: {file_id}")


def get_output_path(output_id: str, ext: str = ".mp4") -> Path:
    settings.output_dir.mkdir(exist_ok=True)
    return settings.output_dir / f"{output_id}{ext}"
