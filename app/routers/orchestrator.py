from __future__ import annotations

from fastapi import APIRouter, Form, HTTPException

from app.schemas.orchestrator import ChatEditResponse, EditPlan
from app.services.db_logger import log_edit_async
from app.services.llm_planner import parse_edit_plan
from app.services.task_executor import execute_plan
from app.services.video_paths import resolve_video_path

router = APIRouter(prefix="/api/video", tags=["orchestrator"])


@router.post("/chat-edit", response_model=ChatEditResponse)
async def chat_edit(
    file_id: str = Form(...),
    prompt: str = Form(...),
    start_sec: float | None = Form(None),
    end_sec: float | None = Form(None),
):
    if not prompt.strip():
        raise HTTPException(400, "prompt is required")

    try:
        inp = resolve_video_path(file_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e

    try:
        plan: EditPlan = parse_edit_plan(prompt.strip())
    except Exception as e:
        raise HTTPException(502, f"LLM planning failed: {e}") from e

    # Inject timeline selection into reverse tasks when provided
    if start_sec is not None and end_sec is not None:
        for task in plan.tasks:
            if task.type == "reverse" and "start_sec" not in task.params:
                task.params["start_sec"] = start_sec
                task.params["end_sec"] = end_sec

    try:
        output_path, results = execute_plan(inp, plan)
    except Exception as e:
        raise HTTPException(500, f"Execution failed: {e}") from e

    log_payload = {
        "plan": plan.model_dump(),
        "results": [r.model_dump() for r in results],
        "final_output_id": output_path.name,
    }
    log_id = await log_edit_async(prompt.strip(), log_payload)

    return ChatEditResponse(
        log_id=log_id,
        plan=plan,
        output_id=output_path.name,
        results=results,
    )
