"""Stripe Checkout Session for monthly subscription."""

from __future__ import annotations

import os

import stripe

from app.config import settings

stripe.api_key = settings.stripe_secret_key

_SITE_URL = os.getenv("NEXT_PUBLIC_SITE_URL", "http://localhost:3000")


def create_checkout_session(success_url: str, cancel_url: str) -> dict:
    if not settings.stripe_secret_key or not settings.stripe_price_id:
        return {
            "demo": True,
            "message": "Stripe keys not configured. Set STRIPE_SECRET_KEY and STRIPE_PRICE_ID.",
            "checkout_url": success_url + "?demo=1",
        }

    session = stripe.checkout.Session.create(
        mode="subscription",
        line_items=[{"price": settings.stripe_price_id, "quantity": 1}],
        success_url=success_url,
        cancel_url=cancel_url,
    )
    return {"checkout_url": session.url, "session_id": session.id}


def create_checkout_for_email(email: str) -> dict:
    """Create a checkout session using env-var URLs; email is optional."""
    success_url = f"{_SITE_URL}/editor?payment=success"
    cancel_url = f"{_SITE_URL}/editor?payment=cancel"

    if not settings.stripe_secret_key or not settings.stripe_price_id:
        return {
            "demo": True,
            "message": "Stripe keys not configured. Set STRIPE_SECRET_KEY and STRIPE_PRICE_ID.",
            "url": success_url + "&demo=1",
        }

    params: dict = {
        "payment_method_types": ["card"],
        "mode": "subscription",
        "line_items": [{"price": settings.stripe_price_id, "quantity": 1}],
        "success_url": success_url,
        "cancel_url": cancel_url,
        "metadata": {"source": "conform_editor"},
    }
    if email:
        params["customer_email"] = email

    session = stripe.checkout.Session.create(**params)
    return {"url": session.url, "session_id": session.id}
