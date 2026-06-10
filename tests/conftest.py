"""Shared fixtures for Conform backend tests.

Heavy ML libraries (cv2, ultralytics, faster_whisper) are not installed in the
test environment, so they are stubbed out via sys.modules BEFORE any app
module is imported.  Environment variables are also set here before
pydantic-settings constructs Settings().
"""
from __future__ import annotations

import sys
import types
from unittest.mock import MagicMock

# ---------------------------------------------------------------------------
# Stub out uninstalled ML/binary dependencies.
# Must appear before any `from app.*` import that would trigger loading them.
# ---------------------------------------------------------------------------

def _stub(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


_stub("faster_whisper", WhisperModel=MagicMock())

_stub(
    "cv2",
    VideoCapture=MagicMock(),
    VideoWriter=MagicMock(),
    VideoWriter_fourcc=MagicMock(return_value=0),
    CAP_PROP_FPS=5,
    CAP_PROP_FRAME_WIDTH=3,
    CAP_PROP_FRAME_HEIGHT=4,
    INTER_LINEAR=1,
    INTER_NEAREST=0,
    resize=MagicMock(return_value=MagicMock()),
    rectangle=MagicMock(),
)

_stub("ultralytics", YOLO=MagicMock())

# ---------------------------------------------------------------------------
# Environment variables (must be before `from app.config import settings`)
# ---------------------------------------------------------------------------

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="conform_test_"))
_UPLOAD = _TMP / "uploads"
_OUTPUT = _TMP / "outputs"
_UPLOAD.mkdir(parents=True, exist_ok=True)
_OUTPUT.mkdir(parents=True, exist_ok=True)

os.environ["UPLOAD_DIR"] = str(_UPLOAD)
os.environ["OUTPUT_DIR"] = str(_OUTPUT)
os.environ.setdefault("OPENAI_API_KEY", "")
os.environ.setdefault("SUPABASE_URL", "")
os.environ.setdefault("SUPABASE_KEY", "")
os.environ.setdefault("STRIPE_SECRET_KEY", "")
os.environ.setdefault("STRIPE_WEBHOOK_SECRET", "")
os.environ.setdefault("STRIPE_PRICE_ID", "")

# ---------------------------------------------------------------------------

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def client() -> TestClient:
    from app.main import app
    return TestClient(app)


@pytest.fixture
def uploaded_file_id() -> str:
    """Place a minimal MP4-header file in upload_dir and yield its name."""
    path = _UPLOAD / "test_input.mp4"
    # Minimal ftyp box bytes — real ffmpeg/service calls are mocked anyway.
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")
    yield path.name
    path.unlink(missing_ok=True)


@pytest.fixture
def sample_silence_ffmpeg_log() -> str:
    """Typical stderr from `ffmpeg -af silencedetect`."""
    return (
        "[silencedetect @ 0xabc] silence_start: 0.5\n"
        "[silencedetect @ 0xabc] silence_end: 1.2 | silence_duration: 0.7\n"
        "[silencedetect @ 0xabc] silence_start: 3.1\n"
        "[silencedetect @ 0xabc] silence_end: 3.8 | silence_duration: 0.7\n"
    )


@pytest.fixture
def sample_whisper_segments() -> list[dict]:
    """Small transcript: えー/えっと/まあ are fillers, the rest is content."""
    return [
        {"start": 0.0, "end": 0.5, "text": "えー"},           # filler
        {"start": 0.5, "end": 2.5, "text": "今日は"},          # content
        {"start": 2.5, "end": 3.0, "text": "えっと"},          # filler
        {"start": 3.0, "end": 5.0, "text": "天気がいいです"},  # content
        {"start": 5.0, "end": 5.5, "text": "まあ"},            # filler
    ]
