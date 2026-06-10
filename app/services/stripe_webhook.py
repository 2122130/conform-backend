"""Stripe webhook → Supabase (payments + waitlist status)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

import stripe

from app.config import settings

logger = logging.getLogger(__name__)

stripe.api_key = settings.stripe_secret_key


def _client():
    from supabase import create_client

    if not settings.supabase_url or not settings.supabase_key:
        raise RuntimeError("Supabase is not configured")
    return create_client(settings.supabase_url, settings.supabase_key)


def _ts_to_iso(ts: int | None) -> str:
    if not ts:
        return datetime.now(timezone.utc).isoformat()
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _store_event(event: dict[str, Any]) -> bool:
    """Returns False if event was already stored (idempotent)."""
    client = _client()
    existing = (
        client.table("stripe_events")
        .select("id")
        .eq("id", event["id"])
        .limit(1)
        .execute()
    )
    if existing.data:
        return False

    client.table("stripe_events").insert(
        {
            "id": event["id"],
            "type": event["type"],
            "payload": event,
        }
    ).execute()
    return True


def _mark_event_processed(event_id: str, error: str | None = None) -> None:
    client = _client()
    client.table("stripe_events").update(
        {
            "processed_at": datetime.now(timezone.utc).isoformat(),
            "error": error,
        }
    ).eq("id", event_id).execute()


def _update_waitlist_paid(email: str, plan_id: str | None, paid_at: str) -> None:
    if not email:
        return

    client = _client()
    normalized = email.strip().lower()
    payload: dict[str, Any] = {
        "status": "paid",
        "paid_at": paid_at,
    }
    if plan_id:
        payload["plan"] = plan_id
        payload["plan_id"] = plan_id

    client.table("waitlist_signups").update(payload).eq("email", normalized).execute()


def _insert_payment(
    *,
    stripe_event_id: str,
    email: str | None,
    plan_id: str | None,
    amount_cents: int,
    currency: str,
    paid_at: str,
    stripe_customer_id: str | None = None,
    stripe_checkout_session_id: str | None = None,
    stripe_subscription_id: str | None = None,
    stripe_invoice_id: str | None = None,
    status: str = "succeeded",
) -> None:
    client = _client()
    waitlist_id = None
    if email:
        row = (
            client.table("waitlist_signups")
            .select("id")
            .eq("email", email.strip().lower())
            .limit(1)
            .execute()
        )
        if row.data:
            waitlist_id = row.data[0]["id"]

    if stripe_invoice_id:
        existing = (
            client.table("payments")
            .select("id")
            .eq("stripe_invoice_id", stripe_invoice_id)
            .limit(1)
            .execute()
        )
        if existing.data:
            return

    client.table("payments").insert(
        {
            "stripe_event_id": stripe_event_id,
            "stripe_customer_id": stripe_customer_id,
            "stripe_checkout_session_id": stripe_checkout_session_id,
            "stripe_subscription_id": stripe_subscription_id,
            "stripe_invoice_id": stripe_invoice_id,
            "email": email,
            "waitlist_id": waitlist_id,
            "plan_id": plan_id,
            "amount_cents": amount_cents,
            "currency": currency.lower(),
            "status": status,
            "paid_at": paid_at,
        }
    ).execute()


def _handle_checkout_completed(event: dict[str, Any]) -> None:
    session = event["data"]["object"]
    email = session.get("customer_details", {}).get("email") or session.get("customer_email")
    metadata = session.get("metadata") or {}
    plan_id = metadata.get("plan_id")
    amount_cents = session.get("amount_total") or 0
    currency = session.get("currency") or "jpy"
    paid_at = _ts_to_iso(session.get("created"))

    _insert_payment(
        stripe_event_id=event["id"],
        email=email,
        plan_id=plan_id,
        amount_cents=amount_cents,
        currency=currency,
        paid_at=paid_at,
        stripe_customer_id=session.get("customer"),
        stripe_checkout_session_id=session.get("id"),
        stripe_subscription_id=session.get("subscription"),
    )
    if email:
        _update_waitlist_paid(email, plan_id, paid_at)


def _handle_invoice_paid(event: dict[str, Any]) -> None:
    invoice = event["data"]["object"]
    email = invoice.get("customer_email")
    metadata = invoice.get("metadata") or {}
    plan_id = metadata.get("plan_id")
    amount_cents = invoice.get("amount_paid") or 0
    currency = invoice.get("currency") or "jpy"
    paid_at = _ts_to_iso(invoice.get("status_transitions", {}).get("paid_at") or invoice.get("created"))

    _insert_payment(
        stripe_event_id=event["id"],
        email=email,
        plan_id=plan_id,
        amount_cents=amount_cents,
        currency=currency,
        paid_at=paid_at,
        stripe_customer_id=invoice.get("customer"),
        stripe_subscription_id=invoice.get("subscription"),
        stripe_invoice_id=invoice.get("id"),
    )
    if email:
        _update_waitlist_paid(email, plan_id, paid_at)


def process_stripe_event(event: dict[str, Any]) -> None:
    if not _store_event(event):
        logger.info("Stripe event already processed: %s", event["id"])
        return

    try:
        event_type = event["type"]
        if event_type == "checkout.session.completed":
            _handle_checkout_completed(event)
        elif event_type == "invoice.paid":
            _handle_invoice_paid(event)
        _mark_event_processed(event["id"])
    except Exception as exc:
        logger.exception("Failed to process Stripe event %s", event.get("id"))
        _mark_event_processed(event["id"], error=str(exc))
        raise


def verify_and_construct_event(payload: bytes, sig_header: str | None) -> dict[str, Any]:
    if not settings.stripe_webhook_secret:
        raise RuntimeError("STRIPE_WEBHOOK_SECRET is not configured")

    event = stripe.Webhook.construct_event(
        payload,
        sig_header,
        settings.stripe_webhook_secret,
    )
    if hasattr(event, "to_dict"):
        return event.to_dict()
    return dict(event)
