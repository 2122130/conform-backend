from pydantic import BaseModel, EmailStr, Field


class WaitlistSignupRequest(BaseModel):
    email: EmailStr
    source: str = Field(default="lp", max_length=64)
    plan_id: str | None = Field(default=None, max_length=64)


class WaitlistSignupResponse(BaseModel):
    ok: bool = True
    email: str
    total: int
    remaining: int
    max: int
    message: str


class WaitlistStatsResponse(BaseModel):
    total: int
    remaining: int
    max: int
