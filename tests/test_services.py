"""Unit tests for individual service functions.

subprocess / Whisper / YOLOv8 calls are mocked so no binaries are required.
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# auto_cut — silence detection parsing
# ---------------------------------------------------------------------------

class TestDetectSilenceSegments:
    def test_parses_two_silence_regions(self, tmp_path, sample_silence_ffmpeg_log):
        mock_proc = MagicMock()
        mock_proc.stderr = sample_silence_ffmpeg_log
        mock_proc.returncode = 0
        mock_proc.stdout = ""

        with patch("subprocess.run", return_value=mock_proc):
            from app.services.auto_cut import detect_silence_segments
            segs = detect_silence_segments(tmp_path / "video.mp4")

        assert len(segs) == 2
        assert segs[0]["start"] == pytest.approx(0.5)
        assert segs[0]["end"] == pytest.approx(1.2)
        assert segs[1]["start"] == pytest.approx(3.1)
        assert segs[1]["end"] == pytest.approx(3.8)

    def test_returns_type_silence(self, tmp_path, sample_silence_ffmpeg_log):
        mock_proc = MagicMock()
        mock_proc.stderr = sample_silence_ffmpeg_log
        mock_proc.returncode = 0

        with patch("subprocess.run", return_value=mock_proc):
            from app.services.auto_cut import detect_silence_segments
            segs = detect_silence_segments(tmp_path / "video.mp4")

        assert all(s["type"] == "silence" for s in segs)

    def test_no_silence_returns_empty(self, tmp_path):
        mock_proc = MagicMock()
        mock_proc.stderr = "just some normal ffmpeg output\nno silence detected\n"
        mock_proc.returncode = 0

        with patch("subprocess.run", return_value=mock_proc):
            from app.services.auto_cut import detect_silence_segments
            segs = detect_silence_segments(tmp_path / "video.mp4")

        assert segs == []

    def test_custom_threshold_passed_to_ffmpeg(self, tmp_path):
        mock_proc = MagicMock()
        mock_proc.stderr = ""
        mock_proc.returncode = 0

        with patch("subprocess.run", return_value=mock_proc) as mock_run:
            from app.services.auto_cut import detect_silence_segments
            detect_silence_segments(tmp_path / "video.mp4", threshold_db=-40.0, min_silence=1.0)

        call_args = mock_run.call_args[0][0]
        joined = " ".join(str(a) for a in call_args)
        assert "-40.0dB" in joined
        assert "d=1.0" in joined

    def test_unpaired_silence_start_handled(self, tmp_path):
        """silence_start without matching silence_end should not crash."""
        log = "[silencedetect] silence_start: 2.0\n"
        mock_proc = MagicMock()
        mock_proc.stderr = log
        mock_proc.returncode = 0

        with patch("subprocess.run", return_value=mock_proc):
            from app.services.auto_cut import detect_silence_segments
            segs = detect_silence_segments(tmp_path / "video.mp4")

        assert len(segs) == 1
        assert segs[0]["start"] == pytest.approx(2.0)
        assert segs[0]["end"] == pytest.approx(2.0)


# ---------------------------------------------------------------------------
# filler_detector — is_filler logic
# ---------------------------------------------------------------------------

class TestIsFiller:
    @pytest.mark.parametrize("word", [
        "えー",
        "えーえー",
        "あー",
        "ああ",
        "えっと",
        "えーと",
        "まあ",
        "まああ",
        "なんか",
        "あの",
        "うーん",
        "んー",
        "ちょっと",
    ])
    def test_filler_words_detected(self, word):
        from app.services.filler_detector import is_filler
        assert is_filler(word) is True, f"Expected '{word}' to be a filler"

    @pytest.mark.parametrize("word", [
        "今日は",
        "天気がいいです",
        "ありがとう",
        "hello",
        "こんにちは",
        "テスト",
        "動画",
    ])
    def test_non_filler_words_not_detected(self, word):
        from app.services.filler_detector import is_filler
        assert is_filler(word) is False, f"Expected '{word}' NOT to be a filler"

    def test_short_hiragana_is_filler(self):
        from app.services.filler_detector import is_filler
        assert is_filler("ん") is True
        assert is_filler("あ") is True

    def test_leading_trailing_spaces_stripped(self):
        from app.services.filler_detector import is_filler
        assert is_filler("  えー  ") is True


# ---------------------------------------------------------------------------
# filler_detector — detect_fillers full pipeline
# ---------------------------------------------------------------------------

class TestDetectFillers:
    def test_extracts_correct_count(self, tmp_path, sample_whisper_segments):
        dummy = tmp_path / "video.mp4"
        dummy.write_bytes(b"\x00")

        with patch(
            "app.services.filler_detector.transcribe_segments",
            return_value=sample_whisper_segments,
        ):
            from app.services.filler_detector import detect_fillers
            result = detect_fillers(dummy)

        # sample_whisper_segments has えー, えっと, まあ as fillers (3 total)
        assert result["filler_count"] == 3

    def test_response_shape(self, tmp_path, sample_whisper_segments):
        dummy = tmp_path / "video.mp4"
        dummy.write_bytes(b"\x00")

        with patch(
            "app.services.filler_detector.transcribe_segments",
            return_value=sample_whisper_segments,
        ):
            from app.services.filler_detector import detect_fillers
            result = detect_fillers(dummy)

        assert "fillers" in result
        assert "transcript" in result
        assert "total_filler_duration" in result
        assert "filler_count" in result

    def test_fillers_have_selected_true(self, tmp_path, sample_whisper_segments):
        dummy = tmp_path / "video.mp4"
        dummy.write_bytes(b"\x00")

        with patch(
            "app.services.filler_detector.transcribe_segments",
            return_value=sample_whisper_segments,
        ):
            from app.services.filler_detector import detect_fillers
            result = detect_fillers(dummy)

        assert all(f["selected"] is True for f in result["fillers"])

    def test_total_filler_duration_sum(self, tmp_path, sample_whisper_segments):
        dummy = tmp_path / "video.mp4"
        dummy.write_bytes(b"\x00")

        with patch(
            "app.services.filler_detector.transcribe_segments",
            return_value=sample_whisper_segments,
        ):
            from app.services.filler_detector import detect_fillers
            result = detect_fillers(dummy)

        # えー: 0.5s, えっと: 0.5s, まあ: 0.5s → 1.5s total
        assert result["total_filler_duration"] == pytest.approx(1.5, abs=0.01)

    def test_transcript_contains_all_segments(self, tmp_path, sample_whisper_segments):
        dummy = tmp_path / "video.mp4"
        dummy.write_bytes(b"\x00")

        with patch(
            "app.services.filler_detector.transcribe_segments",
            return_value=sample_whisper_segments,
        ):
            from app.services.filler_detector import detect_fillers
            result = detect_fillers(dummy)

        assert len(result["transcript"]) == len(sample_whisper_segments)

    def test_filler_ids_are_sequential(self, tmp_path, sample_whisper_segments):
        dummy = tmp_path / "video.mp4"
        dummy.write_bytes(b"\x00")

        with patch(
            "app.services.filler_detector.transcribe_segments",
            return_value=sample_whisper_segments,
        ):
            from app.services.filler_detector import detect_fillers
            result = detect_fillers(dummy)

        ids = [f["id"] for f in result["fillers"]]
        assert ids == list(range(len(ids)))

    def test_no_fillers_in_clean_transcript(self, tmp_path):
        clean = [
            {"start": 0.0, "end": 2.0, "text": "今日は良い天気です"},
            {"start": 2.0, "end": 4.0, "text": "ありがとうございます"},
        ]
        dummy = tmp_path / "video.mp4"
        dummy.write_bytes(b"\x00")

        with patch(
            "app.services.filler_detector.transcribe_segments",
            return_value=clean,
        ):
            from app.services.filler_detector import detect_fillers
            result = detect_fillers(dummy)

        assert result["filler_count"] == 0
        assert result["fillers"] == []
        assert result["total_filler_duration"] == 0.0


# ---------------------------------------------------------------------------
# reverse_video — validation
# ---------------------------------------------------------------------------

class TestReverseSegment:
    def test_end_before_start_raises(self, tmp_path):
        from app.services.reverse_video import reverse_segment
        with pytest.raises(ValueError, match="end_sec must be greater than start_sec"):
            reverse_segment(tmp_path / "in.mp4", tmp_path / "out.mp4", 5.0, 2.0)

    def test_equal_times_raises(self, tmp_path):
        from app.services.reverse_video import reverse_segment
        with pytest.raises(ValueError):
            reverse_segment(tmp_path / "in.mp4", tmp_path / "out.mp4", 3.0, 3.0)


# ---------------------------------------------------------------------------
# task_executor — unit tests
# ---------------------------------------------------------------------------

class TestExecutePlan:
    def test_silence_cut_task_calls_process_auto_cut(self, tmp_path):
        from app.schemas.orchestrator import EditPlan, EditTask
        from app.services.task_executor import execute_plan

        out = tmp_path / "auto.mp4"
        out.write_bytes(b"\x00")

        plan = EditPlan(tasks=[EditTask(type="silence_cut", params={})])

        with patch(
            "app.services.task_executor.process_auto_cut",
            return_value=(out, {"mode": "silence"}),
        ) as mock_cut:
            final, results = execute_plan(tmp_path / "input.mp4", plan)

        mock_cut.assert_called_once()
        assert results[0].status == "ok"
        assert results[0].type == "silence_cut"

    def test_text_cut_passes_query(self, tmp_path):
        from app.schemas.orchestrator import EditPlan, EditTask
        from app.services.task_executor import execute_plan

        out = tmp_path / "text.mp4"
        out.write_bytes(b"\x00")

        plan = EditPlan(tasks=[EditTask(type="text_cut", params={"query": "hello"})])

        with patch(
            "app.services.task_executor.process_auto_cut",
            return_value=(out, {}),
        ) as mock_cut:
            execute_plan(tmp_path / "input.mp4", plan)

        _, call_kwargs = mock_cut.call_args
        # process_auto_cut(input, mode, query)
        assert mock_cut.call_args[0][1] == "text"
        assert mock_cut.call_args[0][2] == "hello"

    def test_text_cut_without_query_raises(self, tmp_path):
        from app.schemas.orchestrator import EditPlan, EditTask
        from app.services.task_executor import execute_plan

        plan = EditPlan(tasks=[EditTask(type="text_cut", params={})])
        _, results = execute_plan(tmp_path / "input.mp4", plan)
        assert results[0].status == "error"
        assert "query" in (results[0].error or "").lower()

    def test_mosaic_task_defaults_to_person(self, tmp_path):
        from app.schemas.orchestrator import EditPlan, EditTask
        from app.services.task_executor import execute_plan

        out = tmp_path / "mosaic.mp4"
        out.write_bytes(b"\x00")

        plan = EditPlan(tasks=[EditTask(type="mosaic", params={})])

        with patch(
            "app.services.task_executor.process_mosaic_job",
            return_value=(out, {}),
        ) as mock_mosaic:
            execute_plan(tmp_path / "input.mp4", plan)

        call_kwargs = mock_mosaic.call_args[1]
        assert call_kwargs["target"] == "person"

    def test_reverse_task_passes_times(self, tmp_path):
        from app.schemas.orchestrator import EditPlan, EditTask
        from app.services.task_executor import execute_plan

        out = tmp_path / "rev.mp4"
        out.write_bytes(b"\x00")

        plan = EditPlan(
            tasks=[EditTask(type="reverse", params={"start_sec": 1.0, "end_sec": 4.0})]
        )

        with patch(
            "app.services.task_executor.process_reverse",
            return_value=(out, {}),
        ) as mock_rev:
            execute_plan(tmp_path / "input.mp4", plan)

        args = mock_rev.call_args[0]
        assert args[1] == pytest.approx(1.0)
        assert args[2] == pytest.approx(4.0)

    def test_error_in_task_recorded_and_stops_chain(self, tmp_path):
        from app.schemas.orchestrator import EditPlan, EditTask
        from app.services.task_executor import execute_plan

        plan = EditPlan(
            tasks=[
                EditTask(type="silence_cut", params={}),
                EditTask(type="mosaic", params={}),
            ]
        )

        with patch(
            "app.services.task_executor.process_auto_cut",
            side_effect=RuntimeError("ffmpeg died"),
        ):
            _, results = execute_plan(tmp_path / "input.mp4", plan)

        assert len(results) == 1
        assert results[0].status == "error"
        assert "ffmpeg died" in results[0].error

    def test_multi_task_chains_outputs(self, tmp_path):
        from app.schemas.orchestrator import EditPlan, EditTask
        from app.services.task_executor import execute_plan

        out1 = tmp_path / "step1.mp4"
        out2 = tmp_path / "step2.mp4"
        out1.write_bytes(b"\x00")
        out2.write_bytes(b"\x00")

        plan = EditPlan(
            tasks=[
                EditTask(type="silence_cut", params={}),
                EditTask(type="reverse", params={"start_sec": 0, "end_sec": 3}),
            ]
        )

        cut_calls: list = []
        rev_calls: list = []

        def fake_cut(inp, mode, query=None):
            cut_calls.append(inp)
            return out1, {}

        def fake_rev(inp, start, end):
            rev_calls.append(inp)
            return out2, {}

        with (
            patch("app.services.task_executor.process_auto_cut", side_effect=fake_cut),
            patch("app.services.task_executor.process_reverse", side_effect=fake_rev),
        ):
            final, results = execute_plan(tmp_path / "input.mp4", plan)

        # The reverse task should receive the output of the cut task
        assert rev_calls[0] == out1
        assert final == out2
        assert len(results) == 2
        assert all(r.status == "ok" for r in results)
