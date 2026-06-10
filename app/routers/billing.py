from fastapi import APIRouter, Header, HTTPException, Query, Request
from pydantic import BaseModel, HttpUrl

from app.services.stripe_billing import create_checkout_session, create_checkout_for_email
from app.services.stripe_webhook import process_stripe_event, verify_and_construct_event

router = APIRouter(prefix="/api/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    success_url: HttpUrl
    cancel_url: HttpUrl


class CreateCheckoutRequest(BaseModel):
    email: str = ""


@router.post("/checkout")
async def checkout(body: CheckoutRequest):
    return create_checkout_session(str(body.success_url), str(body.cancel_url))


@router.post("/create-checkout")
async def create_checkout(body: CreateCheckoutRequest):
    return create_checkout_for_email(body.email)


@router.get("/status")
async def billing_status(email: str = Query(default="")):
    # ベータ期間中は全ユーザー無料
    return {"paid": True, "plan": "beta"}


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(None, alias="stripe-signature"),
):
    payload = await request.body()
    try:
        event = verify_and_construct_event(payload, stripe_signature)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    try:
        process_stripe_event(event)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"received": True}
