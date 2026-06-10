from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

TaskType = Literal[
    "silence_cut", "text_cut", "mosaic", "reverse", "subtitle",
    "range_cut", "speed_change", "volume_adjust", "color_grade",
    "text_overlay", "crop", "extract_audio", "remove_audio", "add_bgm",
    "filler_cut", "trim",
]


class EditTask(BaseModel):
    type: TaskType
    params: dict[str, Any] = Field(default_factory=dict)


class EditPlan(BaseModel):
    tasks: list[EditTask] = Field(min_length=1)


class TaskExecutionResult(BaseModel):
    type: TaskType
    status: Literal["ok", "error"]
    output_id: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class ChatEditResponse(BaseModel):
    log_id: str | None
    plan: EditPlan
    output_id: str
    results: list[TaskExecutionResult]
