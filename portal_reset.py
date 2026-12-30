"""Administrator password reset for the client portal.

A one-time link is emailed to PORTAL_ADMIN_RECOVERY_EMAIL. The token is stored
only as a hash, expires after 30 minutes, and is consumed on first use.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from flask import Request, session

import portal_auth
import portal_config
import portal_mail
import portal_store

RESET_TTL = timedelta(minutes=30)
MIN_PASSWORD_LENGTH = 12
IP_WINDOW = timedelta(minutes=15)
IP_LIMIT = 5
EMAIL_WINDOW = timedelta(minutes=60)
EMAIL_LIMIT = 3
CSRF_SESSION_KEY = "portal_csrf"
RESET_TOKEN_SESSION_KEY = "portal_reset_token"
GENERIC_REQUEST_MESSAGE = (
    "If that login email matches the administrator account, a password link "
    "has been sent to the recovery address."
)
GENERIC_TOKEN_MESSAGE = "This password link is invalid or has expired. Request a new one."
PASSWORD_SAVED_MESSAGE = "Password saved. Sign in with your login email and the new password."
PERSIST_FAILED_MESSAGE = "The password change could not be saved. Try again."


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_reset_token(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def recovery_email() -> str:
    return (os.environ.get("PORTAL_ADMIN_RECOVERY_EMAIL") or "").strip()


def admin_login_email() -> str:
    return (os.environ.get("PORTAL_ADMIN_EMAIL") or "").strip().lower()


def reset_origin() -> str:
    return portal_config.configured_emerald_origin()


def reset_link(token: str) -> str:
    return f"{reset_origin()}/portal/reset-password?token={token}"


def csrf_token() -> str:
    token = str(session.get(CSRF_SESSION_KEY) or "")
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_SESSION_KEY] = token
    return token


def csrf_ok(supplied: str | None) -> bool:
    expected = str(session.get(CSRF_SESSION_KEY) or "")
    given = str(supplied or "")
    if not expected or not given:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), given.encode("utf-8"))


def client_ip(req: Request) -> str:
    trust = (os.environ.get("TRUST_PROXY") or "").strip().lower() in {"1", "true", "yes", "on"}
    if trust or os.environ.get("VERCEL") or os.environ.get("K_SERVICE"):
        forwarded = (req.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        if forwarded:
            return forwarded[:80]
    return (req.remote_addr or "")[:80]


def _rate_limited(ip: str, email: str) -> bool:
    now = _utc_now()
    ip_since = _stamp(now - IP_WINDOW)
    email_since = _stamp(now - EMAIL_WINDOW)
    if ip and portal_store.count_password_reset_events(ip=ip, since=ip_since) >= IP_LIMIT:
        return True
    if email and portal_store.count_password_reset_events(email=email, since=email_since) >= EMAIL_LIMIT:
        return True
    return False


def request_reset(email: str, *, ip: str = "", http_post=None) -> dict[str, Any]:
    """Return a generic public message unless durable storage cannot save the token."""
    portal_store.refresh_from_blob(force=True)
    email_key = (email or "").strip().lower()
    result = {"ok": True, "message": GENERIC_REQUEST_MESSAGE, "sent": False}
    try:
        if _rate_limited(ip, email_key):
            portal_store.record_password_reset_event(ip=ip, email=email_key)
            return result
        portal_store.record_password_reset_event(ip=ip, email=email_key)
        recovery = recovery_email()
        admin_email = admin_login_email()
        if not recovery or "@" not in recovery or not admin_email:
            return result
        if email_key != admin_email:
            return result
        user = portal_store.get_admin_by_email(admin_email)
        if user is None:
            return result
        raw_token = secrets.token_urlsafe(32)
        expires = _stamp(_utc_now() + RESET_TTL)
        portal_store.create_password_reset_token(
            user_id=user["id"],
            token_hash=hash_reset_token(raw_token),
            expires_at=expires,
        )
    except portal_store.PortalPersistError:
        return {"ok": False, "message": PERSIST_FAILED_MESSAGE, "sent": False}
    link = reset_link(raw_token)
    delivered = portal_mail.send_password_reset(
        recipient=recovery,
        reset_url=link,
        http_post=http_post,
    )
    result["sent"] = bool(delivered.get("ok") and not delivered.get("dry_run"))
    return result


def token_is_usable(token: str) -> bool:
    portal_store.refresh_from_blob(force=True)
    raw = (token or "").strip()
    if not raw:
        return False
    record = portal_store.get_password_reset_token(hash_reset_token(raw))
    if record is None or record.get("used_at"):
        return False
    return str(record.get("expires_at") or "") > portal_store.utc_now()


def remember_reset_token(token: str) -> bool:
    if token_is_usable(token):
        session[RESET_TOKEN_SESSION_KEY] = token.strip()
        return True
    session.pop(RESET_TOKEN_SESSION_KEY, None)
    return False


def session_reset_token() -> str:
    return str(session.get(RESET_TOKEN_SESSION_KEY) or "").strip()


def clear_reset_token() -> None:
    session.pop(RESET_TOKEN_SESSION_KEY, None)


def password_errors(password: str, confirm: str) -> str:
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return f"Use at least {MIN_PASSWORD_LENGTH} characters."
    if password != confirm:
        return "The password confirmation does not match."
    return ""


def complete_reset(password: str, confirm: str) -> dict[str, Any]:
    portal_store.refresh_from_blob(force=True)
    error = password_errors(password, confirm)
    if error:
        return {"ok": False, "message": error}
    token = session_reset_token()
    if not token:
        return {"ok": False, "message": GENERIC_TOKEN_MESSAGE, "expired": True}
    try:
        consumed = portal_store.consume_password_reset_token(hash_reset_token(token))
        clear_reset_token()
        if consumed is None:
            return {"ok": False, "message": GENERIC_TOKEN_MESSAGE, "expired": True}
        user = portal_store.set_user_password(consumed["user_id"], portal_auth.hash_password(password))
    except portal_store.PortalPersistError:
        clear_reset_token()
        return {"ok": False, "message": PERSIST_FAILED_MESSAGE}
    if user is None:
        return {"ok": False, "message": GENERIC_TOKEN_MESSAGE, "expired": True}
    return {"ok": True, "message": PASSWORD_SAVED_MESSAGE}
