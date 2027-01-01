"""Session login and API-key checks for the client portal.

Passwords are stored as Werkzeug hashes. Bootstrap accounts are created only
when PORTAL_ADMIN_PASSWORD or PORTAL_DEMO_PASSWORD is set in the environment.
An existing password is never overwritten from those variables, so a password
chosen through the reset flow survives later logins and redeployments.
"""

from __future__ import annotations

import hmac
import os
from functools import wraps
from typing import Any, Callable

from flask import Request, jsonify, redirect, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import portal_config
import portal_store

SESSION_USER_KEY = "portal_user_id"
SESSION_TENANT_KEY = "portal_tenant"
SESSION_ROLE_KEY = "portal_role"


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    if not password_hash or password is None:
        return False
    return check_password_hash(password_hash, password)


def api_key() -> str:
    return (os.environ.get("PORTAL_API_KEY") or "").strip()


def extract_request_token(req: Request | None = None) -> str:
    source = req or request
    header = (source.headers.get("Authorization") or "").strip()
    if header.lower().startswith("bearer "):
        return header.split(" ", 1)[1].strip()
    for name in ("X-Api-Key", "X-Auth-Token"):
        value = (source.headers.get(name) or "").strip()
        if value:
            return value
    query = (source.args.get("token") or source.args.get("api_key") or "").strip()
    return query


def api_key_matches(supplied: str) -> bool:
    expected = api_key()
    if not expected or not supplied:
        return False
    return hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))


def request_has_api_key(req: Request | None = None) -> bool:
    return api_key_matches(extract_request_token(req))


def seed_accounts() -> dict[str, Any]:
    """Create bootstrap admin and demo accounts from env vars.

    Existing accounts keep the password already stored. Environment passwords
    are used only when the account does not yet exist.
    """
    portal_store.refresh_from_blob(force=True)
    created = {"admin": None, "demo": None}
    admin_email = (os.environ.get("PORTAL_ADMIN_EMAIL") or "").strip().lower()
    admin_password = os.environ.get("PORTAL_ADMIN_PASSWORD") or ""
    if admin_email and admin_password:
        created["admin"] = portal_store.upsert_user(
            tenant=portal_config.DEFAULT_TENANT,
            email=admin_email,
            password_hash=hash_password(admin_password),
            role="admin",
            display_name=(os.environ.get("PORTAL_ADMIN_NAME") or "Dawn").strip() or "Dawn",
            overwrite_password=False,
        )
        created["admin"].pop("password_hash", None)
    demo_email = (os.environ.get("PORTAL_DEMO_EMAIL") or "").strip().lower()
    demo_password = os.environ.get("PORTAL_DEMO_PASSWORD") or ""
    demo_tenant = (os.environ.get("PORTAL_DEMO_TENANT") or portal_config.DEFAULT_TENANT).strip().lower()
    if demo_email and demo_password and portal_config.get_tenant(demo_tenant):
        created["demo"] = portal_store.upsert_user(
            tenant=demo_tenant,
            email=demo_email,
            password_hash=hash_password(demo_password),
            role="client",
            display_name=(os.environ.get("PORTAL_DEMO_NAME") or "Emerald Client").strip(),
            overwrite_password=False,
        )
        created["demo"].pop("password_hash", None)
    return created


def login_user(user: dict[str, Any]) -> None:
    session.clear()
    session[SESSION_USER_KEY] = user["id"]
    session[SESSION_TENANT_KEY] = user["tenant"]
    session[SESSION_ROLE_KEY] = user["role"]
    session.permanent = True


def logout_user() -> None:
    session.clear()


def current_user() -> dict[str, Any] | None:
    user_id = session.get(SESSION_USER_KEY)
    if not user_id:
        return None
    user = portal_store.get_user(str(user_id))
    if not user or user.get("disabled"):
        logout_user()
        return None
    user.pop("password_hash", None)
    return user


def authenticate(email: str, password: str, tenant: str | None = None) -> dict[str, Any] | None:
    portal_store.refresh_from_blob(force=True)
    email_key = (email or "").strip().lower()
    if not email_key or not password:
        return None
    user = None
    if tenant:
        user = portal_store.get_user_by_email(tenant, email_key)
    if user is None:
        user = portal_store.get_admin_by_email(email_key)
    if user is None and tenant:
        # Allow a client to sign in from the tenant portal even if the form
        # omitted the slug, as long as the email is unique to that tenant.
        user = portal_store.get_user_by_email(tenant, email_key)
    if user is None:
        return None
    if not verify_password(user["password_hash"], password):
        return None
    if user.get("disabled"):
        return None
    user.pop("password_hash", None)
    return user


def user_can_access_tenant(user: dict[str, Any] | None, tenant: str) -> bool:
    if not user:
        return False
    if user.get("role") == "admin":
        return True
    return user.get("tenant") == tenant


def is_admin(user: dict[str, Any] | None) -> bool:
    return bool(user) and user.get("role") == "admin" and not user.get("disabled")


def is_viewer(user: dict[str, Any] | None) -> bool:
    return bool(user) and user.get("role") == "viewer" and not user.get("disabled")


def is_syria_only_viewer(user: dict[str, Any] | None) -> bool:
    return is_viewer(user) and str(user.get("scope") or "").strip().lower() == "syria"


def is_middle_east_only_viewer(user: dict[str, Any] | None) -> bool:
    return is_viewer(user) and str(user.get("scope") or "").strip().lower() == "me"


def is_ksa_only_viewer(user: dict[str, Any] | None) -> bool:
    return is_viewer(user) and str(user.get("scope") or "").strip().lower() == "ksa"


def is_iraq_only_viewer(user: dict[str, Any] | None) -> bool:
    return is_viewer(user) and str(user.get("scope") or "").strip().lower() == "iraq"


def is_sudan_only_viewer(user: dict[str, Any] | None) -> bool:
    return is_viewer(user) and str(user.get("scope") or "").strip().lower() == "sudan"


def is_kenya_only_viewer(user: dict[str, Any] | None) -> bool:
    return is_viewer(user) and str(user.get("scope") or "").strip().lower() == "kenya"


def is_standalone_site_viewer(user: dict[str, Any] | None) -> bool:
    return (
        is_syria_only_viewer(user)
        or is_middle_east_only_viewer(user)
        or is_ksa_only_viewer(user)
        or is_iraq_only_viewer(user)
        or is_sudan_only_viewer(user)
        or is_kenya_only_viewer(user)
    )


def can_open_operations_room(user: dict[str, Any] | None) -> bool:
    return (is_admin(user) or is_viewer(user)) and not is_standalone_site_viewer(user)


def can_view_admin_backend(user: dict[str, Any] | None) -> bool:
    """Administrators and full read-only viewers may open back-end pages and GET APIs."""
    return (is_admin(user) or is_viewer(user)) and not is_standalone_site_viewer(user)


def require_login(view: Callable) -> Callable:
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            if request.path.startswith("/portal/api/") or request.path.startswith("/api/"):
                return jsonify({"ok": False, "message": "Sign in is required."}), 401
            nxt = request.path
            return redirect(f"/portal/login?next={nxt}")
        return view(*args, **kwargs)

    return wrapped


def require_admin(view: Callable) -> Callable:
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            if request.path.startswith("/portal/api/") or request.path.startswith("/api/"):
                return jsonify({"ok": False, "message": "Sign in is required."}), 401
            return redirect("/portal/login?next=/portal/admin")
        if user.get("role") != "admin":
            return jsonify({"ok": False, "message": "Administrator access is required."}), 403
        return view(*args, **kwargs)

    return wrapped


def require_admin_read(view: Callable) -> Callable:
    """Allow administrators and viewers to read back-end GET endpoints."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            if request.path.startswith("/portal/api/") or request.path.startswith("/api/"):
                return jsonify({"ok": False, "message": "Sign in is required."}), 401
            return redirect("/portal/login?next=/portal/admin")
        if not can_view_admin_backend(user):
            return jsonify({"ok": False, "message": "Administrator or viewer access is required."}), 403
        return view(*args, **kwargs)

    return wrapped
