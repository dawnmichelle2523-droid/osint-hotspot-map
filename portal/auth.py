"""Session helpers for portal login."""

from __future__ import annotations

import os
from functools import wraps
from typing import Any, Callable

from flask import jsonify, redirect, request, session

from portal import store
from portal.tenants import get_tenant, tenant_for_host

SESSION_USER_KEY = "portal_user_id"


def configure_app(app) -> None:
    secret = (os.environ.get("SESSION_SECRET") or os.environ.get("PORTAL_SESSION_SECRET") or "").strip()
    if secret:
        app.secret_key = secret
    elif not app.secret_key:
        app.secret_key = os.urandom(32)
        if (os.environ.get("VERCEL") or "").strip():
            print("SESSION_SECRET is unset; portal sessions will reset between serverless instances.")
    app.config.setdefault("SESSION_COOKIE_HTTPONLY", True)
    app.config.setdefault("SESSION_COOKIE_SAMESITE", "Lax")
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024


def current_user() -> dict[str, Any] | None:
    user_id = session.get(SESSION_USER_KEY)
    if not user_id:
        return None
    return store.get_user(str(user_id))


def login_user(user: dict[str, Any]) -> None:
    session.clear()
    session[SESSION_USER_KEY] = user["id"]
    session["portal_role"] = user["role"]
    session["portal_tenant"] = user["tenant"]


def logout_user() -> None:
    session.clear()


def can_access_tenant(user: dict[str, Any] | None, tenant_slug: str) -> bool:
    if not user:
        return False
    if user.get("role") == "admin":
        return True
    return user.get("tenant") == tenant_slug


def login_redirect(tenant_slug: str | None = None):
    host_tenant = tenant_for_host(request.host)
    if host_tenant and (tenant_slug is None or tenant_slug == host_tenant.slug):
        return redirect("/portal/login")
    if tenant_slug:
        return redirect(f"/portal/{tenant_slug}/login")
    return redirect("/portal/admin/login")


def require_user(tenant_slug: str | None = None, admin: bool = False, api: bool = False):
    def decorator(fn: Callable):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                if api:
                    return jsonify({"ok": False, "message": "Authentication is required."}), 401
                return login_redirect(tenant_slug or kwargs.get("tenant_slug"))
            if admin and user.get("role") != "admin":
                if api:
                    return jsonify({"ok": False, "message": "Admin access is required."}), 403
                return login_redirect(tenant_slug)
            slug = tenant_slug or kwargs.get("tenant_slug")
            if slug and not can_access_tenant(user, slug):
                if api:
                    return jsonify({"ok": False, "message": "This account cannot open that tenant."}), 403
                return login_redirect(user.get("tenant") if user.get("tenant") != "*" else None)
            return fn(*args, **kwargs)

        return wrapped

    return decorator


def api_key_ok(header: str | None) -> bool:
    expected = (os.environ.get("PORTAL_API_KEY") or "").strip()
    if not expected:
        return False
    value = (header or "").strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    if not value:
        return False
    import hmac

    return hmac.compare_digest(value.encode("utf-8"), expected.encode("utf-8"))


def default_tenant_for_request() -> str:
    host_tenant = tenant_for_host(request.host)
    if host_tenant:
        return host_tenant.slug
    user = current_user()
    if user and user.get("tenant") not in {None, "*"}:
        return str(user["tenant"])
    return "emerald"


def tenant_or_404(slug: str):
    tenant = get_tenant(slug)
    if tenant is None:
        from flask import abort

        abort(404)
    return tenant
