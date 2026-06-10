"""Execute EditPlan tasks sequentially using existing video services."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.schemas.orchestrator import EditPlan, EditTask, TaskExecutionResult, TaskType
from app.services.auto_cut import process_auto_cut
from app.services.mosaic_tracker import process_mosaic_job
from app.services.reverse_video import process_reverse
from app.services.subtitle_generator import generate_subtitles


def execute_plan(input_path: Path, plan: EditPlan) -> tuple[Path, list[TaskExecutionResult]]:
    current = input_path
    results: list[TaskExecutionResult] = []

    for task in plan.tasks:
        try:
            current, result = _run_task(current, task)
            results.append(result)
        except Exception as e:
            results.append(
                TaskExecutionResult(
                    type=task.type,
                    status="error",
                    error=str(e),
                )
            )
            break

    return current, results


def _run_task(input_path: Path, task: EditTask) -> tuple[Path, TaskExecutionResult]:
    params = task.params or {}

    if task.type == "silence_cut":
        out, meta = process_auto_cut(input_path, "silence")
        return out, _ok(task.type, out, meta)

    if task.type == "text_cut":
        query = params.get("query") or params.get("text")
        if not query:
            raise ValueError("text_cut requires params.query")
        out, meta = process_auto_cut(input_path, "text", str(query))
        return out, _ok(task.type, out, meta)

    if task.type == "mosaic":
        target = params.get("target", "person")
        if target not in ("face", "person", "all"):
            target = "person"
        strength = int(params.get("strength", 14))
        out, meta = process_mosaic_job(
            input_path,
            target=target,  # type: ignore[arg-type]
            mosaic_strength=strength,
        )
        return out, _ok(task.type, out, meta)

    if task.type == "reverse":
        start = float(params.get("start_sec", 0))
        end = float(params.get("end_sec", 3))
        out, meta = process_reverse(input_path, start, end)
        return out, _ok(task.type, out, meta)

    if task.type == "subtitle":
        lang = str(params.get("language", "ja"))
        out, meta = generate_subtitles(input_path, language=lang)
        return out, _ok(task.type, out, meta)

    if task.type == "range_cut":
        from .range_cut import cut_range_path
        start = float(params.get("start", 0))
        end = float(params.get("end", 0))
        if end <= start:
            raise ValueError(f"range_cut: end ({end}) must be greater than start ({start})")
        out, meta = cut_range_path(input_path, start, end)
        return out, _ok(task.type, out, meta)

    if task.type == "speed_change":
        from .speed_change import change_speed_path
        speed = float(params.get("speed", 1.0))
        out, meta = change_speed_path(input_path, speed)
        return out, _ok(task.type, out, meta)

    if task.type == "volume_adjust":
        from .volume_adjust import adjust_volume_path
        volume = float(params.get("volume", 1.0))
        out, meta = adjust_volume_path(input_path, volume)
        return out, _ok(task.type, out, meta)

    if task.type == "color_grade":
        from .color_grade import color_grade_path
        brightness = float(params.get("brightness", 0.0))
        contrast = float(params.get("contrast", 1.0))
        saturation = float(params.get("saturation", 1.0))
        gamma = float(params.get("gamma", 1.0))
        out, meta = color_grade_path(input_path, brightness, contrast, saturation, gamma)
        return out, _ok(task.type, out, meta)

    if task.type == "text_overlay":
        from .text_overlay import add_text_overlay_path
        text = str(params.get("text", ""))
        if not text:
            raise ValueError("text_overlay requires params.text")
        position = str(params.get("position", "center"))
        font_size = int(params.get("font_size", 40))
        color = str(params.get("color", "white"))
        start_time = float(params.get("start_time", 0.0))
        end_time = float(params.get("end_time", -1.0))
        out, meta = add_text_overlay_path(input_path, text, position, font_size, color, start_time, end_time)
        return out, _ok(task.type, out, meta)

    if task.type == "crop":
        from .crop_video import crop_video_path
        preset = str(params.get("preset", ""))
        x = int(params.get("x", 0))
        y = int(params.get("y", 0))
        width = int(params.get("width", -1))
        height = int(params.get("height", -1))
        out, meta = crop_video_path(input_path, x, y, width, height, preset)
        return out, _ok(task.type, out, meta)

    if task.type == "extract_audio":
        from .audio_extract import extract_audio_path
        fmt = str(params.get("format", "mp3"))
        out, meta = extract_audio_path(input_path, fmt)
        return out, _ok(task.type, out, meta)

    if task.type == "remove_audio":
        from .remove_audio import remove_audio_path
        out, meta = remove_audio_path(input_path)
        return out, _ok(task.type, out, meta)

    if task.type == "add_bgm":
        from .bgm_add import bgm_add_path
        from app.services.video_paths import resolve_video_path
        bgm_file_id = str(params.get("bgm_file_id", ""))
        if not bgm_file_id:
            raise ValueError("add_bgm requires params.bgm_file_id")
        bgm_path = resolve_video_path(bgm_file_id)
        bgm_volume = float(params.get("bgm_volume", 0.3))
        out, meta = bgm_add_path(input_path, bgm_path, bgm_volume)
        return out, _ok(task.type, out, meta)

    if task.type == "filler_cut":
        import shutil as _shutil
        import uuid as _uuid
        from app.config import settings as _settings
        from .filler_detector import detect_fillers
        from .filler_cut import remove_fillers
        result = detect_fillers(input_path)
        fillers = result.get("fillers", [])
        if not fillers:
            job_id = _uuid.uuid4().hex[:12]
            out = _settings.output_dir / f"filler_noop_{job_id}.mp4"
            _shutil.copy2(input_path, out)
            noop_meta = {"removed_count": 0, "removed_duration_sec": 0.0, "message": "フィラーワードは検出されませんでした"}
            return out, _ok(task.type, out, noop_meta)
        selected = [f for f in fillers if f.get("selected", True)]
        if not selected:
            job_id = _uuid.uuid4().hex[:12]
            out = _settings.output_dir / f"filler_noop_{job_id}.mp4"
            _shutil.copy2(input_path, out)
            noop_meta = {"removed_count": 0, "removed_duration_sec": 0.0, "filler_count": len(fillers), "message": "選択されたフィラーワードがありません"}
            return out, _ok(task.type, out, noop_meta)
        out, meta = remove_fillers(input_path, selected)
        return out, _ok(task.type, out, meta)

    if task.type == "trim":
        from .trim_video import trim_video_path
        start_sec = float(params.get("start_sec", 0.0))
        end_sec = float(params.get("end_sec", -1.0))
        out, meta = trim_video_path(input_path, start_sec, end_sec)
        return out, _ok(task.type, out, meta)

    raise ValueError(f"Unknown task type: {task.type}")


def _ok(task_type: TaskType, out: Path, meta: dict[str, Any]) -> TaskExecutionResult:
    return TaskExecutionResult(
        type=task_type,
        status="ok",
        output_id=out.name,
        meta=meta,
    )
