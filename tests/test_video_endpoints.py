"""Integration tests for /api/video/* endpoints.

All heavy external calls (FFmpeg, Whisper, YOLO, OpenAI, Supabase) are mocked
so the suite runs fast without GPU/binary dependencies.
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

class TestHealth:
    def test_returns_ok(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

class TestUploadVideo:
    def test_upload_mp4_returns_file_id(self, client):
        r = client.post(
            "/api/video/upload",
            files={"file": ("demo.mp4", b"\x00\x01\x02", "video/mp4")},
        )
        assert r.status_code == 200
        body = r.json()
        assert "file_id" in body
        assert body["file_id"].endswith(".mp4")

    def test_upload_webm_accepted(self, client):
        r = client.post(
            "/api/video/upload",
            files={"file": ("clip.webm", b"\x1a\x45\xdf\xa3", "video/webm")},
        )
        assert r.status_code == 200

    def test_upload_text_file_rejected(self, client):
        r = client.post(
            "/api/video/upload",
            files={"file": ("note.txt", b"hello", "text/plain")},
        )
        assert r.status_code == 400
        assert "Video file required" in r.json()["detail"]

    def test_upload_image_rejected(self, client):
        r = client.post(
            "/api/video/upload",
            files={"file": ("photo.jpg", b"\xff\xd8", "image/jpeg")},
        )
        assert r.status_code == 400

    def test_upload_octet_stream_rejected(self, client):
        r = client.post(
            "/api/video/upload",
            files={"file": ("data.bin", b"\x00", "application/octet-stream")},
        )
        assert r.status_code == 400


# ---------------------------------------------------------------------------
# Autocut
# ---------------------------------------------------------------------------

class TestAutocut:
    _MOCK_OUT = Path("outputs") / "autocut_abc123.mp4"

    def test_silence_mode_success(self, client, uploaded_file_id):
        meta = {"mode": "silence", "removed_segments": 2, "kept_clips": 3}
        with patch("app.routers.video.process_auto_cut", return_value=(self._MOCK_OUT, meta)):
            r = client.post(
                "/api/video/autocut",
                data={"file_id": uploaded_file_id, "mode": "silence"},
            )
        assert r.status_code == 200
        body = r.json()
        assert body["output_id"] == "autocut_abc123.mp4"
        assert body["meta"]["mode"] == "silence"
        assert body["meta"]["removed_segments"] == 2

    def test_text_mode_success(self, client, uploaded_file_id):
        meta = {"mode": "text", "query": "こんにちは", "matches": []}
        out = Path("outputs") / "autocut_text.mp4"
        with patch("app.routers.video.process_auto_cut", return_value=(out, meta)):
            r = client.post(
                "/api/video/autocut",
                data={"file_id": uploaded_file_id, "mode": "text", "query": "こんにちは"},
            )
        assert r.status_code == 200
        assert r.json()["meta"]["mode"] == "text"

    def test_missing_file_returns_404(self, client):
        r = client.post(
            "/api/video/autocut",
            data={"file_id": "nonexistent.mp4", "mode": "silence"},
        )
        assert r.status_code == 404

    def test_value_error_returns_400(self, client, uploaded_file_id):
        with patch(
            "app.routers.video.process_auto_cut",
            side_effect=ValueError("query is required for text mode"),
        ):
            r = client.post(
                "/api/video/autocut",
                data={"file_id": uploaded_file_id, "mode": "text"},
            )
        assert r.status_code == 400

    def test_runtime_error_returns_500(self, client, uploaded_file_id):
        with patch(
            "app.routers.video.process_auto_cut",
            side_effect=RuntimeError("ffmpeg crashed"),
        ):
            r = client.post(
                "/api/video/autocut",
                data={"file_id": uploaded_file_id, "mode": "silence"},
            )
        assert r.status_code == 500


# ---------------------------------------------------------------------------
# Mosaic
# ---------------------------------------------------------------------------

class TestMosaic:
    def test_person_target_default(self, client, uploaded_file_id):
        out = Path("outputs") / "mosaic_abc.mp4"
        meta = {"target": "person", "tracks": 1}
        with patch("app.routers.video.process_mosaic_job", return_value=(out, meta)):
            r = client.post(
                "/api/video/mosaic",
                data={"file_id": uploaded_file_id, "target": "person", "strength": "14"},
            )
        assert r.status_code == 200
        body = r.json()
        assert body["output_id"] == "mosaic_abc.mp4"
        assert body["meta"]["target"] == "person"

    def test_face_target(self, client, uploaded_file_id):
        out = Path("outputs") / "mosaic_face.mp4"
        with patch("app.routers.video.process_mosaic_job", return_value=(out, {})):
            r = client.post(
                "/api/video/mosaic",
                data={"file_id": uploaded_file_id, "target": "face"},
            )
        assert r.status_code == 200

    def test_all_target(self, client, uploaded_file_id):
        out = Path("outputs") / "mosaic_all.mp4"
        with patch("app.routers.video.process_mosaic_job", return_value=(out, {})):
            r = client.post(
                "/api/video/mosaic",
                data={"file_id": uploaded_file_id, "target": "all"},
            )
        assert r.status_code == 200

    def test_missing_file_returns_404(self, client):
        r = client.post(
            "/api/video/mosaic",
            data={"file_id": "ghost.mp4", "target": "person"},
        )
        assert r.status_code == 404

    def test_service_error_returns_500(self, client, uploaded_file_id):
        with patch(
            "app.routers.video.process_mosaic_job",
            side_effect=RuntimeError("YOLO load failed"),
        ):
            r = client.post(
                "/api/video/mosaic",
                data={"file_id": uploaded_file_id},
            )
        assert r.status_code == 500


# ---------------------------------------------------------------------------
# Reverse
# ---------------------------------------------------------------------------

class TestReverse:
    def test_reverse_success(self, client, uploaded_file_id):
        out = Path("outputs") / "reverse_abc.mp4"
        meta = {"start_sec": 0.0, "end_sec": 3.0, "duration_sec": 3.0}
        with patch("app.routers.video.process_reverse", return_value=(out, meta)):
            r = client.post(
                "/api/video/reverse",
                data={"file_id": uploaded_file_id, "start_sec": "0.0", "end_sec": "3.0"},
            )
        assert r.status_code == 200
        body = r.json()
        assert body["output_id"] == "reverse_abc.mp4"
        assert body["meta"]["start_sec"] == pytest.approx(0.0)
        assert body["meta"]["end_sec"] == pytest.approx(3.0)

    def test_reverse_value_error_returns_400(self, client, uploaded_file_id):
        with patch(
            "app.routers.video.process_reverse",
            side_effect=ValueError("end_sec must be greater than start_sec"),
        ):
            r = client.post(
                "/api/video/reverse",
                data={"file_id": uploaded_file_id, "start_sec": "5.0", "end_sec": "1.0"},
            )
        assert r.status_code == 400

    def test_missing_file_returns_404(self, client):
        r = client.post(
            "/api/video/reverse",
            data={"file_id": "missing.mp4", "start_sec": "0", "end_sec": "3"},
        )
        assert r.status_code == 404


# ---------------------------------------------------------------------------
# Chat Edit (orchestrator)
# ---------------------------------------------------------------------------

class TestChatEdit:
    def _mock_plan_and_result(self):
        from app.schemas.orchestrator import EditPlan, EditTask, TaskExecutionResult

        plan = EditPlan(tasks=[EditTask(type="silence_cut", params={})])
        result = TaskExecutionResult(
            type="silence_cut",
            status="ok",
            output_id="chat_out.mp4",
            meta={"removed_segments": 1},
        )
        output_path = Path("outputs") / "chat_out.mp4"
        return plan, result, output_path

    def test_success_returns_plan_and_output(self, client, uploaded_file_id):
        plan, result, out = self._mock_plan_and_result()
        with (
            patch("app.routers.orchestrator.parse_edit_plan", return_value=plan),
            patch("app.routers.orchestrator.execute_plan", return_value=(out, [result])),
            patch(
                "app.routers.orchestrator.log_edit_async",
                new=AsyncMock(return_value="log_abc"),
            ),
        ):
            r = client.post(
                "/api/video/chat-edit",
                data={"file_id": uploaded_file_id, "prompt": "無音カットして"},
            )

        assert r.status_code == 200
        body = r.json()
        assert body["output_id"] == "chat_out.mp4"
        assert body["log_id"] == "log_abc"
        assert len(body["plan"]["tasks"]) == 1
        assert body["plan"]["tasks"][0]["type"] == "silence_cut"
        assert body["results"][0]["status"] == "ok"

    def test_empty_prompt_returns_400(self, client, uploaded_file_id):
        r = client.post(
            "/api/video/chat-edit",
            data={"file_id": uploaded_file_id, "prompt": "   "},
        )
        assert r.status_code == 400

    def test_missing_file_returns_404(self, client):
        r = client.post(
            "/api/video/chat-edit",
            data={"file_id": "no_such_file.mp4", "prompt": "無音カット"},
        )
        assert r.status_code == 404

    def test_llm_failure_returns_502(self, client, uploaded_file_id):
        with patch(
            "app.routers.orchestrator.parse_edit_plan",
            side_effect=Exception("OpenAI timeout"),
        ):
            r = client.post(
                "/api/video/chat-edit",
                data={"file_id": uploaded_file_id, "prompt": "モザイクかけて"},
            )
        assert r.status_code == 502

    def test_timeline_injected_into_reverse_task(self, client, uploaded_file_id):
        from app.schemas.orchestrator import EditPlan, EditTask, TaskExecutionResult

        reverse_task = EditTask(type="reverse", params={})
        plan = EditPlan(tasks=[reverse_task])
        result = TaskExecutionResult(type="reverse", status="ok", output_id="rev_out.mp4")
        out = Path("outputs") / "rev_out.mp4"

        captured: dict = {}

        def fake_execute(inp, p):
            captured["plan"] = p
            return out, [result]

        with (
            patch("app.routers.orchestrator.parse_edit_plan", return_value=plan),
            patch("app.routers.orchestrator.execute_plan", side_effect=fake_execute),
            patch(
                "app.routers.orchestrator.log_edit_async",
                new=AsyncMock(return_value=None),
            ),
        ):
            r = client.post(
                "/api/video/chat-edit",
                data={
                    "file_id": uploaded_file_id,
                    "prompt": "逆再生して",
                    "start_sec": "2.0",
                    "end_sec": "5.0",
                },
            )

        assert r.status_code == 200
        injected = captured["plan"].tasks[0].params
        assert injected["start_sec"] == pytest.approx(2.0)
        assert injected["end_sec"] == pytest.approx(5.0)

    def test_no_timeline_injection_for_non_reverse(self, client, uploaded_file_id):
        from app.schemas.orchestrator import EditPlan, EditTask, TaskExecutionResult

        silence_task = EditTask(type="silence_cut", params={})
        plan = EditPlan(tasks=[silence_task])
        result = TaskExecutionResult(type="silence_cut", status="ok", output_id="out.mp4")
        out = Path("outputs") / "out.mp4"

        captured: dict = {}

        def fake_execute(inp, p):
            captured["plan"] = p
            return out, [result]

        with (
            patch("app.routers.orchestrator.parse_edit_plan", return_value=plan),
            patch("app.routers.orchestrator.execute_plan", side_effect=fake_execute),
            patch(
                "app.routers.orchestrator.log_edit_async",
                new=AsyncMock(return_value=None),
            ),
        ):
            r = client.post(
                "/api/video/chat-edit",
                data={
                    "file_id": uploaded_file_id,
                    "prompt": "無音カット",
                    "start_sec": "1.0",
                    "end_sec": "4.0",
                },
            )

        assert r.status_code == 200
        # silence_cut task should NOT have start_sec/end_sec injected
        params = captured["plan"].tasks[0].params
        assert "start_sec" not in params


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

class TestDownload:
    def test_download_existing_output(self, client, tmp_path):
        from app.config import settings
        out_file = settings.output_dir / "result.mp4"
        out_file.write_bytes(b"\x00\x01\x02\x03")
        r = client.get("/api/video/download/result.mp4")
        assert r.status_code == 200

    def test_download_nonexistent_returns_404(self, client):
        r = client.get("/api/video/download/does_not_exist_xyz.mp4")
        assert r.status_code == 404
