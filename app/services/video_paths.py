from pathlib import Path

from app.config import settings


def resolve_video_path(file_id: str) -> Path:
    for base in (settings.upload_dir, settings.output_dir):
        path = base / file_id
        if path.exists():
            return path
    raise FileNotFoundError(f"File not found: {file_id}")
