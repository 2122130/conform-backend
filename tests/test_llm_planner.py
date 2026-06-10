"""Unit tests for the rule-based fallback planner in llm_planner.py.

These tests run without an OpenAI API key so they always exercise
`_fallback_plan`, which is the local regex-based parser.
"""
from __future__ import annotations

import pytest

from app.services.llm_planner import _fallback_plan
from app.schemas.orchestrator import EditPlan


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def task_types(plan: EditPlan) -> list[str]:
    return [t.type for t in plan.tasks]


def task_params(plan: EditPlan, task_type: str) -> dict:
    for t in plan.tasks:
        if t.type == task_type:
            return t.params
    return {}


# ---------------------------------------------------------------------------
# Single-keyword recognition
# ---------------------------------------------------------------------------

class TestSilenceCut:
    def test_japanese_silence_keyword(self):
        plan = _fallback_plan("無音を削除して")
        assert "silence_cut" in task_types(plan)

    def test_english_silence_keyword(self):
        plan = _fallback_plan("silence cut please")
        assert "silence_cut" in task_types(plan)

    def test_静音_keyword(self):
        plan = _fallback_plan("静音区間を消したい")
        assert "silence_cut" in task_types(plan)


class TestMosaic:
    def test_japanese_mosaic_keyword(self):
        plan = _fallback_plan("モザイクをかけて")
        assert "mosaic" in task_types(plan)

    def test_english_mosaic_keyword(self):
        plan = _fallback_plan("apply mosaic")
        assert "mosaic" in task_types(plan)

    def test_default_target_is_person(self):
        plan = _fallback_plan("モザイクかけて")
        params = task_params(plan, "mosaic")
        assert params["target"] == "person"

    def test_face_keyword_sets_face_target(self):
        plan = _fallback_plan("顔にモザイク")
        params = task_params(plan, "mosaic")
        assert params["target"] == "face"

    def test_face_english_keyword(self):
        plan = _fallback_plan("put mosaic on face")
        params = task_params(plan, "mosaic")
        assert params["target"] == "face"

    def test_mosaic_strength_set(self):
        plan = _fallback_plan("モザイクかけて")
        params = task_params(plan, "mosaic")
        assert "strength" in params
        assert isinstance(params["strength"], int)


class TestReverse:
    def test_japanese_reverse_keyword(self):
        plan = _fallback_plan("逆再生して")
        assert "reverse" in task_types(plan)

    def test_english_reverse_keyword(self):
        plan = _fallback_plan("reverse the video")
        assert "reverse" in task_types(plan)

    def test_default_times_are_set(self):
        plan = _fallback_plan("逆再生して")
        params = task_params(plan, "reverse")
        assert params["start_sec"] == 0
        assert params["end_sec"] == 3


class TestTextCut:
    def test_quoted_phrase_extracted(self):
        plan = _fallback_plan("セリフ切り出し「こんにちは」")
        assert "text_cut" in task_types(plan)
        params = task_params(plan, "text_cut")
        assert params["query"] == "こんにちは"

    def test_text_keyword_with_quoted_phrase(self):
        plan = _fallback_plan("テキスト「ありがとう」を切り出して")
        assert "text_cut" in task_types(plan)
        params = task_params(plan, "text_cut")
        assert params["query"] == "ありがとう"


# ---------------------------------------------------------------------------
# Fallback default
# ---------------------------------------------------------------------------

class TestDefault:
    def test_empty_prompt_defaults_to_silence_cut(self):
        plan = _fallback_plan("")
        assert task_types(plan) == ["silence_cut"]

    def test_unrecognized_prompt_defaults_to_silence_cut(self):
        plan = _fallback_plan("something completely unrelated xyz")
        assert task_types(plan) == ["silence_cut"]

    def test_plan_always_has_at_least_one_task(self):
        plan = _fallback_plan("gibberish!@#")
        assert len(plan.tasks) >= 1


# ---------------------------------------------------------------------------
# Multi-task combinations
# ---------------------------------------------------------------------------

class TestCombinations:
    def test_silence_and_mosaic(self):
        plan = _fallback_plan("無音カットとモザイクお願い")
        types = task_types(plan)
        assert "silence_cut" in types
        assert "mosaic" in types

    def test_silence_before_mosaic_ordering(self):
        plan = _fallback_plan("無音カットしてからモザイクかけて")
        types = task_types(plan)
        assert types.index("silence_cut") < types.index("mosaic")

    def test_mosaic_and_reverse(self):
        plan = _fallback_plan("モザイクをかけて、逆再生して")
        types = task_types(plan)
        assert "mosaic" in types
        assert "reverse" in types


# ---------------------------------------------------------------------------
# parse_edit_plan without API key falls back
# ---------------------------------------------------------------------------

class TestParseEditPlanFallback:
    def test_no_api_key_uses_fallback(self, monkeypatch):
        from app.config import settings
        monkeypatch.setattr(settings, "openai_api_key", "")

        from app.services.llm_planner import parse_edit_plan
        plan = parse_edit_plan("無音カット")
        assert "silence_cut" in task_types(plan)

    def test_returns_edit_plan_instance(self, monkeypatch):
        from app.config import settings
        monkeypatch.setattr(settings, "openai_api_key", "")

        from app.services.llm_planner import parse_edit_plan
        plan = parse_edit_plan("モザイクかけて")
        assert isinstance(plan, EditPlan)
