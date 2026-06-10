import time
import logging
from app.config import settings

logger = logging.getLogger(__name__)

UPLOAD_MAX_AGE = 24 * 60 * 60  # 24 hours
OUTPUT_MAX_AGE = 2 * 60 * 60   # 2 hours


def cleanup_old_files() -> list[str]:
    """Delete upload files older than 24h and output files older than 2h."""
    now = time.time()
    deleted = []

    for directory, max_age in [
        (settings.upload_dir, UPLOAD_MAX_AGE),
        (settings.output_dir, OUTPUT_MAX_AGE),
    ]:
        if not directory.exists():
            continue
        for f in directory.iterdir():
            if not f.is_file():
                continue
            age = now - f.stat().st_mtime
            if age > max_age:
                try:
                    f.unlink()
                    deleted.append(str(f))
                    logger.info("Deleted old file: %s (age: %.1fh)", f, age / 3600)
                except Exception as e:
                    logger.error("Failed to delete %s: %s", f, e)

    return deleted


def get_storage_stats() -> dict:
    """Return file count and total size for uploads and outputs directories."""
    stats = {}
    for name, directory in [("uploads", settings.upload_dir), ("outputs", settings.output_dir)]:
        if directory.exists():
            files = [f for f in directory.iterdir() if f.is_file()]
            total_bytes = sum(f.stat().st_size for f in files)
            stats[name] = {
                "file_count": len(files),
                "total_mb": round(total_bytes / 1024 / 1024, 2),
            }
        else:
            stats[name] = {"file_count": 0, "total_mb": 0}
    return stats
