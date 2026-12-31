"""Read-only viewer accounts for the client operations room.

Creating a viewer never sends email unless the caller explicitly asks.
The one-time set-password link is returned to the administrator or API caller.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import portal_auth
import portal_config
import portal_mail
import portal_reset
import portal_store

INVITE_TTL = timedelta(days=7)
VIEWER_ROLE = "viewer"


class ViewerError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _email(value: object) -> str:
    return str(value or "").strip().lower()


def public_viewer(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "tenant": user["tenant"],
        "email": user["email"],
        "role": user["role"],
        "display_name": user.get("display_name") or "",
        "disabled": bool(user.get("disabled")),
        "created_at": user.get("created_at") or "",
        "scope": str(user.get("scope") or ""),
    }


def list_viewers(tenant: str = "emerald") -> list[dict[str, Any]]:
    users = portal_store.list_users(tenant)
    return [public_viewer(item) for item in users if item.get("role") == VIEWER_ROLE]


def _issue_set_password_link(user_id: str) -> str:
    raw_token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + INVITE_TTL).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    portal_store.create_password_reset_token(
        user_id=user_id,
        token_hash=portal_reset.hash_reset_token(raw_token),
        expires_at=expires,
    )
    return f"{portal_reset.reset_origin()}/portal/reset-password?token={raw_token}"


def create_viewer(
    *,
    email: str,
    display_name: str = "",
    tenant: str = "emerald",
    send_email: bool = False,
    scope: str = "",
) -> dict[str, Any]:
    slug = (tenant or "emerald").strip().lower() or "emerald"
    if portal_config.get_tenant(slug) is None:
        raise ViewerError("Unknown tenant.")
    email_key = _email(email)
    if "@" not in email_key:
        raise ViewerError("A valid email is required.")
    try:
        import portal_syria

        scope_key = portal_syria.normalize_scope(scope)
    except ValueError as exc:
        raise ViewerError(str(exc)) from exc
    existing = portal_store.get_user_by_email(slug, email_key)
    if existing and existing.get("role") != VIEWER_ROLE:
        raise ViewerError("That email already belongs to another account.", 409)
    if existing and existing.get("role") == VIEWER_ROLE:
        raise ViewerError("That viewer account already exists.", 409)
    placeholder = portal_auth.hash_password(secrets.token_urlsafe(24))
    user = portal_store.create_user(
        tenant=slug,
        email=email_key,
        password_hash=placeholder,
        role=VIEWER_ROLE,
        display_name=(display_name or "Operations viewer").strip() or "Operations viewer",
        scope=scope_key,
    )
    link = _issue_set_password_link(user["id"])
    emailed = False
    if send_email:
        delivered = portal_mail.send_password_reset(recipient=email_key, reset_url=link)
        emailed = bool(delivered.get("ok") and not delivered.get("dry_run"))
    return {
        "ok": True,
        "viewer": public_viewer(user),
        "set_password_url": link,
        "email_sent": emailed,
        "email_requested": bool(send_email),
    }


def set_scope(user_id: str, scope: str) -> dict[str, Any]:
    user = portal_store.get_user(user_id)
    if user is None or user.get("role") != VIEWER_ROLE:
        raise ViewerError("Viewer account not found.", 404)
    try:
        import portal_syria

        scope_key = portal_syria.normalize_scope(scope)
    except ValueError as exc:
        raise ViewerError(str(exc)) from exc
    updated = portal_store.set_user_scope(user_id, scope_key)
    if updated is None:
        raise ViewerError("Viewer account not found.", 404)
    updated.pop("password_hash", None)
    return public_viewer(updated)


def set_disabled(user_id: str, disabled: bool) -> dict[str, Any]:
    user = portal_store.get_user(user_id)
    if user is None or user.get("role") != VIEWER_ROLE:
        raise ViewerError("Viewer account not found.", 404)
    updated = portal_store.set_user_disabled(user_id, disabled)
    if updated is None:
        raise ViewerError("Viewer account not found.", 404)
    updated.pop("password_hash", None)
    return public_viewer(updated)


def reset_viewer(user_id: str, *, send_email: bool = False) -> dict[str, Any]:
    user = portal_store.get_user(user_id)
    if user is None or user.get("role") != VIEWER_ROLE:
        raise ViewerError("Viewer account not found.", 404)
    link = _issue_set_password_link(user_id)
    emailed = False
    if send_email:
        delivered = portal_mail.send_password_reset(recipient=user["email"], reset_url=link)
        emailed = bool(delivered.get("ok") and not delivered.get("dry_run"))
    return {
        "ok": True,
        "viewer": public_viewer(user),
        "set_password_url": link,
        "email_sent": emailed,
        "email_requested": bool(send_email),
    }
