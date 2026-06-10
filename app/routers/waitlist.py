from fastapi import APIRouter, HTTPException

from app.schemas.waitlist import (
    WaitlistSignupRequest,
    WaitlistSignupResponse,
    WaitlistStatsResponse,
)
from app.services.waitlist import get_stats_async, signup_async

router = APIRouter(prefix="/api/waitlist", tags=["waitlist"])


@router.get("/stats", response_model=WaitlistStatsResponse)
async def waitlist_stats():
    stats = await get_stats_async()
    return WaitlistStatsResponse(**stats)


@router.post("/signup", response_model=WaitlistSignupResponse)
async def waitlist_signup(body: WaitlistSignupRequest):
    try:
        result = await signup_async(body.email, body.source, body.plan_id)
    except ValueError as e:
        code = str(e)
        if code == "invalid_email":
            raise HTTPException(400, "有効なメールアドレスを入力してください") from e
        if code == "already_registered":
            raise HTTPException(409, "このメールアドレスは既に登録されています") from e
        if code == "waitlist_full":
            raise HTTPException(503, "ウェイトリストは定員に達しました") from e
        raise HTTPException(400, code) from e
    except RuntimeError as e:
        raise HTTPException(503, str(e)) from e
    except Exception as e:
        raise HTTPException(500, "登録に失敗しました。しばらくしてからお試しください") from e

    return WaitlistSignupResponse(
        email=result["email"],
        total=result["total"],
        remaining=result["remaining"],
        max=result["max"],
        message="ウェイトリストへの登録が完了しました",
    )
