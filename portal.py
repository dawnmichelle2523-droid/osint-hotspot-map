"""Multi-tenant client intelligence portal routes.

Hostname emerald-georisk.com serves the Emerald portal at /. Path aliases
/portal/emerald and /emerald keep the same library available on georiskglobal.com.
The existing OSINT map routes are unchanged.
"""

from __future__ import annotations

import html
import json
import os
from pathlib import Path
from urllib.parse import quote

from flask import (
    Blueprint,
    Response,
    abort,
    jsonify,
    redirect,
    request,
    send_file,
    send_from_directory,
    session,
)

import portal_auth
import portal_config
import portal_mcp
import portal_ops
import portal_records
import portal_reset
import portal_service
import portal_store

ROOT = Path(__file__).resolve().parent
PAGES = ROOT / "static" / "portal"
portal_bp = Blueprint("portal", __name__)


def _html(name: str) -> Response:
    path = PAGES / name
    if not path.is_file():
        abort(404)
    response = Response(path.read_bytes(), mimetype="text/html; charset=utf-8")
    response.headers["Cache-Control"] = "no-store"
    return response


def _render_page(name: str, *, notice: str = "", error: str = "") -> Response:
    path = PAGES / name
    if not path.is_file():
        abort(404)
    markup = path.read_text(encoding="utf-8")
    replacements = {
        "__CSRF_TOKEN__": html.escape(portal_reset.csrf_token(), quote=True),
        "__NOTICE__": html.escape(notice or ""),
        "__ERROR__": html.escape(error or ""),
        "__NOTICE_CLASS__": "" if notice else "hidden",
        "__ERROR_CLASS__": "" if error else "hidden",
        "__COPY_CLASS__": "hidden" if notice else "",
    }
    for key, value in replacements.items():
        markup = markup.replace(key, value)
    response = Response(markup, mimetype="text/html; charset=utf-8")
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _request_origin() -> str:
    proto = (request.headers.get("X-Forwarded-Proto") or request.scheme or "https").split(",")[0].strip()
    host = (request.headers.get("X-Forwarded-Host") or request.host or "").split(",")[0].strip()
    if host:
        return f"{proto}://{host}"
    return ""


def _host_tenant() -> dict | None:
    return portal_config.tenant_for_host(request.host)


def _login_redirect(nxt: str) -> Response:
    return redirect("/portal/login?next=" + quote(nxt, safe="/?=&"))


def _safe_next(target: str | None, fallback: str) -> str:
    text = (target or "").strip()
    if not text.startswith("/") or text.startswith("//"):
        return fallback
    if any(char in text for char in "\"'<>\\\n\r"):
        return fallback
    return text


def is_portal_request_path(path: str, host: str | None = None) -> bool:
    value = path or "/"
    if value == "/mcp" or value.startswith("/mcp/"):
        return True
    if value.startswith("/portal") or value.startswith("/api/v1/"):
        return True
    if value in {"/emerald", "/admin"} or value.startswith("/emerald/") or value.startswith("/admin/"):
        return True
    if value.startswith("/static/portal/"):
        return True
    tenant = portal_config.tenant_for_host(host)
    if tenant and value in {"/", "/login", "/logout"}:
        return True
    return False


def install(app) -> None:
    secret = (os.environ.get("SESSION_SECRET") or os.environ.get("SECRET_KEY") or "").strip()
    if secret:
        app.secret_key = secret
    elif not app.secret_key:
        app.secret_key = os.environ.get("PORTAL_DEV_SECRET") or "portal-dev-only-change-me"
    app.config.setdefault("PERMANENT_SESSION_LIFETIME", 60 * 60 * 12)
    portal_store.init_db()
    portal_auth.seed_accounts()
    if "portal" not in app.blueprints:
        app.register_blueprint(portal_bp)

    @app.before_request
    def _portal_host_gate():
        tenant = _host_tenant()
        if tenant is None:
            return None
        path = request.path or "/"
        if path == "/login" and request.method in {"GET", "POST"}:
            return portal_login()
        if path == "/logout":
            return portal_logout()
        return None


@portal_bp.get("/portal")
@portal_bp.get("/portal/")
def portal_index() -> Response:
    tenant = _host_tenant() or portal_config.get_tenant("emerald")
    return redirect(str(tenant["portal_path"]))


@portal_bp.get("/emerald")
@portal_bp.get("/emerald/")
def emerald_alias() -> Response:
    return redirect("/portal/emerald")


@portal_bp.get("/portal/login")
def portal_login_page() -> Response:
    return _html("login.html")


@portal_bp.route("/portal/login", methods=["POST"])
def portal_login() -> Response:
    portal_auth.seed_accounts()
    tenant = _host_tenant()
    tenant_slug = (
        (request.form.get("tenant") or request.args.get("tenant") or (tenant["slug"] if tenant else "") or "emerald")
        .strip()
        .lower()
    )
    email = request.form.get("email") or ""
    password = request.form.get("password") or ""
    user = portal_auth.authenticate(email, password, tenant_slug or None)
    fallback = "/portal/admin" if user and user.get("role") == "admin" else (
        "/portal/" + (user["tenant"] if user else tenant_slug or "emerald")
    )
    nxt = _safe_next(request.form.get("next") or request.args.get("next"), fallback)
    wants_json = "application/json" in (request.headers.get("Accept") or "") or request.is_json
    if user is None:
        if wants_json:
            return jsonify({"ok": False, "message": "Those credentials were not accepted."}), 401
        return redirect("/portal/login?error=1&next=" + quote(nxt, safe="/?=&"))
    portal_auth.login_user(user)
    if user.get("role") == "admin" and nxt in {"/", "/portal", "/portal/emerald"}:
        nxt = "/portal/admin" if not _host_tenant() else nxt
    if wants_json:
        return jsonify({"ok": True, "role": user["role"], "tenant": user["tenant"], "next": nxt})
    return redirect(nxt)


@portal_bp.get("/portal/forgot-password")
def portal_forgot_password_page() -> Response:
    return _render_page("forgot-password.html")


@portal_bp.post("/portal/forgot-password")
def portal_forgot_password() -> Response:
    if not portal_reset.csrf_ok(request.form.get("csrf_token")):
        return _render_page(
            "forgot-password.html",
            error="The form could not be verified. Refresh the page and try again.",
        ), 400
    result = portal_reset.request_reset(
        request.form.get("email") or "",
        ip=portal_reset.client_ip(request),
    )
    if not result.get("ok"):
        return _render_page(
            "forgot-password.html",
            error=str(result.get("message") or portal_reset.PERSIST_FAILED_MESSAGE),
        )
    return _render_page("forgot-password.html", notice=portal_reset.GENERIC_REQUEST_MESSAGE)


@portal_bp.get("/portal/reset-password")
def portal_reset_password_page() -> Response:
    token = (request.args.get("token") or "").strip()
    if token:
        if portal_reset.remember_reset_token(token):
            return redirect("/portal/reset-password")
        portal_reset.clear_reset_token()
        return redirect("/portal/reset-password?error=1")
    error = ""
    if request.args.get("error") or not portal_reset.token_is_usable(portal_reset.session_reset_token()):
        if request.args.get("error") or not portal_reset.session_reset_token():
            error = portal_reset.GENERIC_TOKEN_MESSAGE
        elif not portal_reset.token_is_usable(portal_reset.session_reset_token()):
            portal_reset.clear_reset_token()
            error = portal_reset.GENERIC_TOKEN_MESSAGE
    if error:
        return _render_page("reset-password.html", error=error)
    return _render_page("reset-password.html")


@portal_bp.post("/portal/reset-password")
def portal_reset_password() -> Response:
    if not portal_reset.csrf_ok(request.form.get("csrf_token")):
        return _render_page(
            "reset-password.html",
            error="The form could not be verified. Refresh the page and try again.",
        ), 400
    result = portal_reset.complete_reset(
        request.form.get("password") or "",
        request.form.get("confirm") or "",
    )
    if result.get("ok"):
        return redirect("/portal/login?reset=1")
    return _render_page("reset-password.html", error=str(result.get("message") or portal_reset.GENERIC_TOKEN_MESSAGE))


@portal_bp.route("/portal/logout", methods=["GET", "POST"])
def portal_logout() -> Response:
    portal_auth.logout_user()
    tenant = _host_tenant()
    if tenant:
        return redirect("/portal/login")
    return redirect("/portal/login")


def _library_response(tenant_slug: str) -> Response:
    tenant = portal_config.get_tenant(tenant_slug)
    if tenant is None:
        abort(404)
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(request.path)
    if not portal_auth.user_can_access_tenant(user, tenant_slug):
        abort(403)
    return _html("library.html")


@portal_bp.get("/portal/<tenant_slug>")
def portal_library(tenant_slug: str) -> Response:
    if tenant_slug in {"login", "logout", "admin", "api", "reports"}:
        abort(404)
    return _library_response(tenant_slug)


@portal_bp.get("/admin")
@portal_bp.get("/portal/admin")
def portal_admin() -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect("/portal/admin")
    if user.get("role") != "admin":
        abort(403)
    return _html("admin.html")


def _admin_page_or_login(next_path: str, template: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(next_path)
    if user.get("role") != "admin":
        abort(403)
    return _html(template)


@portal_bp.get("/admin/reports")
@portal_bp.get("/admin/dispatch")
@portal_bp.get("/portal/admin/reports")
@portal_bp.get("/portal/admin/dispatch")
def portal_admin_reports() -> Response:
    return _admin_page_or_login(request.path, "reports.html")


@portal_bp.get("/admin/ops")
@portal_bp.get("/admin/dashboard")
@portal_bp.get("/portal/admin/ops")
@portal_bp.get("/portal/admin/dashboard")
def portal_admin_ops() -> Response:
    return _admin_page_or_login(request.path, "ops.html")


@portal_bp.get("/portal/reports/<report_id>")
def portal_report_view(report_id: str) -> Response:
    user = portal_auth.current_user()
    if user is None:
        return _login_redirect(request.path)
    report = portal_store.get_report(report_id)
    if report is None:
        abort(404)
    if not portal_auth.user_can_access_tenant(user, report["tenant"]):
        abort(403)
    if user.get("role") != "admin" and report.get("status") != "published":
        abort(404)
    return _html("view.html")


def _pdf_response(report_id: str) -> Response:
    user = portal_auth.current_user()
    api_ok = portal_auth.request_has_api_key()
    if user is None and not api_ok:
        abort(401)
    report = portal_store.get_report(report_id)
    if report is None:
        abort(404)
    if user is not None:
        if not portal_auth.user_can_access_tenant(user, report["tenant"]):
            abort(403)
        if user.get("role") != "admin" and report.get("status") != "published":
            abort(404)
    payload = portal_store.read_pdf(report_id)
    if not payload:
        abort(404)
    download = (request.args.get("download") or "").strip() in {"1", "true", "yes"}
    filename = report.get("filename") or f"{report_id}.pdf"
    response = Response(payload, mimetype="application/pdf")
    disposition = "attachment" if download else "inline"
    response.headers["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/portal/reports/<report_id>/pdf")
def portal_report_pdf(report_id: str) -> Response:
    return _pdf_response(report_id)


@portal_bp.get("/portal/api/bootstrap")
def portal_bootstrap() -> Response:
    user = portal_auth.current_user()
    host_tenant = _host_tenant()
    tenant_slug = (
        request.args.get("tenant")
        or (user["tenant"] if user and user.get("role") != "admin" else None)
        or (host_tenant["slug"] if host_tenant else None)
        or "emerald"
    )
    tenant = portal_config.get_tenant(tenant_slug) or portal_config.get_tenant("emerald")
    return jsonify(
        {
            "ok": True,
            "user": user,
            "tenant": tenant,
            "tenants": [
                {"slug": item["slug"], "name": item["name"]}
                for item in portal_config.TENANTS.values()
            ],
            "regions": list(portal_config.REGIONS),
            "tiers": list(portal_config.TIERS),
            "host_tenant": host_tenant["slug"] if host_tenant else None,
        }
    )


@portal_bp.get("/portal/api/reports")
@portal_auth.require_login
def portal_api_reports() -> Response:
    user = portal_auth.current_user()
    assert user is not None
    tenant = (request.args.get("tenant") or user.get("tenant") or "emerald").strip().lower()
    if user.get("role") != "admin":
        tenant = user["tenant"]
    if not portal_auth.user_can_access_tenant(user, tenant):
        return jsonify({"ok": False, "message": "This account cannot open that tenant."}), 403
    include_unpublished = user.get("role") == "admin" and (request.args.get("status") or "") != "published"
    status = request.args.get("status") or None
    if user.get("role") != "admin":
        status = "published"
        include_unpublished = False
    reports = portal_store.list_reports(
        tenant=tenant,
        region=portal_config.normalize_region(request.args.get("region")) if request.args.get("region") else None,
        tier=portal_config.normalize_tier(request.args.get("tier")) if request.args.get("tier") else None,
        status=status if status in portal_config.STATUSES else None,
        query=request.args.get("q"),
        include_unpublished=include_unpublished or user.get("role") == "admin",
    )
    if user.get("role") != "admin":
        reports = [item for item in reports if item.get("status") == "published"]
    origin = _request_origin()
    return jsonify({"ok": True, "reports": [portal_service.public_report(item, origin) for item in reports]})


def _api_key_or_admin() -> tuple[dict | None, Response | None]:
    if portal_auth.request_has_api_key():
        return {"role": "api", "email": "api", "tenant": "emerald"}, None
    user = portal_auth.current_user()
    if user and user.get("role") == "admin":
        return user, None
    if user:
        return None, (jsonify({"ok": False, "message": "Administrator access is required."}), 403)
    return None, (jsonify({"ok": False, "message": "A portal session or PORTAL_API_KEY is required."}), 401)


def _admin_dispatch_payload() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    return jsonify(portal_service.dispatch_dashboard(tenant, _request_origin()))


@portal_bp.get("/portal/api/admin/dispatch")
@portal_bp.get("/admin/api/dispatch")
@portal_bp.get("/api/v1/admin/dispatch")
def admin_dispatch() -> Response:
    return _admin_dispatch_payload()


def _ops_dashboard_payload() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    user = actor or {}
    tenant = (request.args.get("tenant") or user.get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    response = jsonify(portal_ops.dashboard_payload(tenant))
    response.headers["Cache-Control"] = "no-store"
    return response


@portal_bp.get("/portal/api/admin/ops")
@portal_bp.get("/admin/api/ops")
def admin_ops_dashboard() -> Response:
    return _ops_dashboard_payload()


def _records_read_payload() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    tenant = (request.args.get("tenant") or (actor or {}).get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    payload = portal_records.display_payload(tenant)
    payload["ok"] = True
    payload["tenant"] = tenant
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


def _records_write_payload() -> Response:
    if not portal_auth.request_has_api_key():
        user = portal_auth.current_user()
        if user is None:
            return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
        if user.get("role") != "admin":
            return jsonify({"ok": False, "message": "Administrator access is required."}), 403
        return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The records body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    try:
        stored = portal_records.replace_records(payload, tenant)
    except portal_records.RecordsError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    display = portal_records.display_payload(tenant)
    return jsonify(
        {
            "ok": True,
            "record_only": True,
            "tenant": tenant,
            "updated_at": stored.get("updated_at"),
            "sent_items": display.get("sent_items") or [],
            "distribution_lists": display.get("distribution_lists") or [],
            "summary": display.get("summary") or {},
        }
    )


@portal_bp.get("/api/v1/portal-records")
@portal_bp.get("/api/v1/records")
@portal_bp.get("/portal/api/admin/records")
@portal_bp.get("/admin/api/records")
def api_get_portal_records() -> Response:
    return _records_read_payload()


@portal_bp.post("/api/v1/portal-records")
@portal_bp.put("/api/v1/portal-records")
@portal_bp.post("/api/v1/records")
@portal_bp.put("/api/v1/records")
def api_replace_portal_records() -> Response:
    return _records_write_payload()


@portal_bp.post("/api/v1/ops-snapshot")
@portal_bp.post("/api/v1/ops/snapshot")
def api_ops_snapshot() -> Response:
    if not portal_auth.request_has_api_key():
        user = portal_auth.current_user()
        if user is None:
            return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
        if user.get("role") != "admin":
            return jsonify({"ok": False, "message": "Administrator access is required."}), 403
        return jsonify({"ok": False, "message": "PORTAL_API_KEY is required."}), 401
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "message": "The ingest body must be a JSON object."}), 400
    tenant = (payload.get("tenant") or request.args.get("tenant") or "emerald").strip().lower()
    try:
        snapshot = portal_ops.ingest_snapshot(payload, tenant)
    except portal_ops.OpsError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify(
        {
            "ok": True,
            "tenant": tenant,
            "updated_at": snapshot.get("updated_at"),
            "updated_areas": snapshot.get("updated_areas") or [],
            "updated_sections": snapshot.get("updated_sections") or [],
            "snapshot": snapshot,
        }
    )


def _metadata_from_request() -> tuple[dict, bytes | None]:
    pdf_bytes = None
    if request.files:
        upload = request.files.get("pdf") or request.files.get("file")
        if upload:
            pdf_bytes = upload.read()
        meta = {key: request.form.get(key) for key in request.form}
        headlines = request.form.getlist("headlines") or request.form.get("headlines")
        if isinstance(headlines, list) and len(headlines) == 1:
            headlines = headlines[0]
        if isinstance(headlines, str):
            try:
                parsed = json.loads(headlines)
                headlines = parsed
            except json.JSONDecodeError:
                headlines = [line.strip() for line in headlines.split("\n") if line.strip()]
        meta["headlines"] = headlines
        if "notify_subscribers" in request.form:
            meta["notify_subscribers"] = request.form.get("notify_subscribers")
        for key in ("kpis", "rating_badges"):
            raw = meta.get(key)
            if isinstance(raw, str) and raw.strip():
                try:
                    meta[key] = json.loads(raw)
                except json.JSONDecodeError:
                    pass
        return meta, pdf_bytes
    payload = request.get_json(silent=True) or {}
    return payload, None


@portal_bp.post("/api/v1/reports")
def api_publish_report() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    metadata, pdf_bytes = _metadata_from_request()
    try:
        report = portal_service.publish_report(
            metadata,
            pdf_bytes=pdf_bytes,
            created_by=(actor or {}).get("email") or "api",
            request_origin=_request_origin(),
        )
    except portal_service.PortalError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "report": report, "report_id": report["id"], "portal_link": report["portal_url"]}), 201


@portal_bp.get("/api/v1/reports")
def api_list_reports() -> Response:
    actor, error = _api_key_or_admin()
    if error:
        # Clients may list their own published reports with a session.
        user = portal_auth.current_user()
        if user is None:
            return error
        tenant = user["tenant"]
        reports = portal_store.list_reports(tenant=tenant, status="published")
        origin = _request_origin()
        return jsonify({"ok": True, "reports": [portal_service.public_report(item, origin) for item in reports]})
    reports = portal_store.list_reports(
        tenant=(request.args.get("tenant") or "").strip().lower() or None,
        region=portal_config.normalize_region(request.args.get("region")) if request.args.get("region") else None,
        tier=portal_config.normalize_tier(request.args.get("tier")) if request.args.get("tier") else None,
        status=request.args.get("status") or None,
        include_unpublished=True,
    )
    origin = _request_origin()
    return jsonify({"ok": True, "reports": [portal_service.public_report(item, origin) for item in reports]})


@portal_bp.post("/api/v1/reports/<report_id>/publish")
def api_publish_existing(report_id: str) -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    notify = payload.get("notify_subscribers")
    if notify is None:
        notify = True
    try:
        report = portal_service.approve_and_publish(
            report_id,
            notify_subscribers=bool(notify),
            request_origin=_request_origin(),
        )
    except portal_service.PortalError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "report": report, "email_delivery_count": report.get("email_delivery_count")})


@portal_bp.post("/api/v1/reports/<report_id>/hold")
def api_hold_existing(report_id: str) -> Response:
    actor, error = _api_key_or_admin()
    if error:
        return error
    try:
        report = portal_service.hold_report(report_id)
    except portal_service.PortalError as exc:
        return jsonify({"ok": False, "message": str(exc)}), exc.status
    return jsonify({"ok": True, "report": report})


@portal_bp.get("/portal/api/admin/overview")
@portal_auth.require_admin
def admin_overview() -> Response:
    tenant = (request.args.get("tenant") or "emerald").strip().lower()
    origin = _request_origin()
    reports = portal_store.list_reports(tenant=tenant, include_unpublished=True)
    return jsonify(
        {
            "ok": True,
            "reports": [portal_service.public_report(item, origin) for item in reports],
            "subscribers": portal_store.list_subscribers(tenant),
            "logs": portal_store.list_delivery_logs(tenant),
            "users": portal_store.list_users(tenant),
            "settings": _email_settings_payload(tenant),
        }
    )


def _email_settings_payload(tenant_slug: str) -> dict:
    tenant = portal_config.get_tenant(tenant_slug) or portal_config.get_tenant("emerald") or {}
    stored = portal_store.get_tenant_settings(tenant_slug)
    return {
        "tenant": tenant_slug,
        "bcc_email": stored.get("bcc_email") or "",
        "reply_to_email": stored.get("reply_to_email") or "",
        "effective_bcc_email": portal_config.bcc_email_for(tenant),
        "effective_reply_to_email": portal_config.reply_to_email_for(tenant),
        "from_email": portal_config.from_header_for(tenant),
    }


@portal_bp.post("/portal/api/admin/settings")
@portal_auth.require_admin
def admin_save_settings() -> Response:
    payload = request.get_json(silent=True) or {}
    tenant = (payload.get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    bcc = str(payload.get("bcc_email") or "").strip()
    reply_to = str(payload.get("reply_to_email") or "").strip()
    if bcc and "@" not in bcc:
        return jsonify({"ok": False, "message": "BCC email is not valid."}), 400
    if reply_to and "@" not in reply_to:
        return jsonify({"ok": False, "message": "Reply-To email is not valid."}), 400
    portal_store.save_tenant_settings(tenant, bcc_email=bcc, reply_to_email=reply_to)
    return jsonify({"ok": True, "settings": _email_settings_payload(tenant)})


@portal_bp.post("/portal/api/admin/subscribers")
@portal_auth.require_admin
def admin_save_subscriber() -> Response:
    payload = request.get_json(silent=True) or {}
    tenant = (payload.get("tenant") or "emerald").strip().lower()
    if portal_config.get_tenant(tenant) is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    email = str(payload.get("email") or "").strip().lower()
    if "@" not in email:
        return jsonify({"ok": False, "message": "A valid email is required."}), 400
    regions = [portal_config.normalize_region(item) for item in (payload.get("regions") or [])]
    tiers = [portal_config.normalize_tier(item) for item in (payload.get("tiers") or [])]
    name = payload.get("name")
    item = portal_store.upsert_subscriber(
        tenant=tenant,
        email=email,
        regions=[item for item in regions if item],
        tiers=[item for item in tiers if item],
        active=bool(payload.get("active", True)),
        subscriber_id=payload.get("id"),
        name=None if name is None else str(name),
    )
    return jsonify({"ok": True, "subscriber": item})


@portal_bp.delete("/portal/api/admin/subscribers/<subscriber_id>")
@portal_auth.require_admin
def admin_delete_subscriber(subscriber_id: str) -> Response:
    deleted = portal_store.delete_subscriber(subscriber_id)
    if not deleted:
        return jsonify({"ok": False, "message": "Subscriber not found."}), 404
    return jsonify({"ok": True})


@portal_bp.route("/mcp", methods=["GET", "POST", "DELETE", "OPTIONS"])
@portal_bp.route("/mcp/", methods=["GET", "POST", "DELETE", "OPTIONS"])
def mcp_endpoint() -> Response:
    return portal_mcp.dispatch()


def emerald_root() -> Response | None:
    tenant = _host_tenant()
    if tenant is None:
        return None
    return _library_response(tenant["slug"])
