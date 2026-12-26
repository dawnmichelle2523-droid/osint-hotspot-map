"""Flask routes for the multi-tenant client portal."""

from __future__ import annotations

import base64
import json
import os
from datetime import datetime, timezone
from io import BytesIO

from flask import (
    Blueprint,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
)

from portal import auth, notify, store
from portal.tenants import (
    REGIONS,
    TIERS,
    get_tenant,
    is_portal_path,
    tenant_for_host,
)

portal_bp = Blueprint(
    "portal",
    __name__,
    template_folder="templates",
)


def _html(template: str, **context) -> Response:
    tenant = context.get("tenant")
    if tenant is not None:
        context.setdefault("theme_bg", tenant.theme_bg)
        context.setdefault("theme_panel", tenant.theme_panel)
        context.setdefault("theme_accent", tenant.theme_accent)
        context.setdefault("theme_line", tenant.theme_line)
    return Response(render_template(template, **context), mimetype="text/html; charset=utf-8")


def _base_url() -> str:
    configured = (os.environ.get("PUBLIC_BASE_URL") or "").strip()
    if configured:
        return configured.rstrip("/")
    return request.url_root.rstrip("/")


def _parse_headlines(raw) -> list[str]:
    if isinstance(raw, list):
        values = raw
    elif isinstance(raw, str) and raw.strip().startswith("["):
        try:
            values = json.loads(raw)
        except json.JSONDecodeError:
            values = [raw]
    elif isinstance(raw, str):
        values = [line.strip() for line in raw.splitlines() if line.strip()]
    else:
        values = []
    headlines = [" ".join(str(item or "").split()) for item in values]
    return headlines[:3]


def _pdf_from_request() -> tuple[bytes, str]:
    upload = request.files.get("pdf") or request.files.get("file")
    if upload and upload.filename:
        data = upload.read()
        return data, upload.filename
    payload = request.get_json(silent=True) or {}
    encoded = payload.get("pdf_base64") or payload.get("pdf")
    if isinstance(encoded, str) and encoded.strip():
        try:
            data = base64.b64decode(encoded, validate=False)
        except (ValueError, TypeError) as exc:
            raise ValueError("pdf_base64 could not be decoded.") from exc
        name = str(payload.get("pdf_name") or "report.pdf")
        return data, name
    raise ValueError("A PDF file is required.")


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _report_date(value: object) -> str:
    text = str(value or "").strip()
    if text:
        return text[:10]
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _wants_json() -> bool:
    if request.path.startswith("/api/"):
        return True
    accept = (request.headers.get("Accept") or "").lower()
    return "application/json" in accept and "text/html" not in accept


@portal_bp.before_app_request
def _portal_prepare():
    if is_portal_path(request.path, request.host):
        store.ensure_ready()
    return None


@portal_bp.get("/portal")
@portal_bp.get("/portal/")
def portal_index():
    host_tenant = tenant_for_host(request.host)
    slug = host_tenant.slug if host_tenant else "emerald"
    return redirect(f"/portal/{slug}/")


@portal_bp.route("/portal/login", methods=["GET", "POST"])
@portal_bp.route("/signin", methods=["GET", "POST"])
def host_login():
    tenant = tenant_for_host(request.host) or get_tenant("emerald")
    return _login(tenant.slug)


@portal_bp.route("/portal/<tenant_slug>/login", methods=["GET", "POST"])
def tenant_login(tenant_slug: str):
    return _login(tenant_slug)


def _login(tenant_slug: str):
    tenant = auth.tenant_or_404(tenant_slug)
    error = ""
    if request.method == "POST":
        user = store.authenticate(request.form.get("email") or "", request.form.get("password") or "")
        if user and auth.can_access_tenant(user, tenant.slug):
            auth.login_user(user)
            nxt = request.form.get("next") or request.args.get("next") or f"/portal/{tenant.slug}/"
            if not str(nxt).startswith("/"):
                nxt = f"/portal/{tenant.slug}/"
            return redirect(nxt)
        error = "Those credentials were not accepted."
    user = auth.current_user()
    if user and auth.can_access_tenant(user, tenant.slug) and request.method == "GET":
        return redirect(f"/portal/{tenant.slug}/")
    return _html("login.html", tenant=tenant, error=error, next_url=request.args.get("next") or "")


@portal_bp.route("/portal/admin/login", methods=["GET", "POST"])
@portal_bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    tenant = get_tenant("emerald")
    error = ""
    if request.method == "POST":
        user = store.authenticate(request.form.get("email") or "", request.form.get("password") or "")
        if user and user.get("role") == "admin":
            auth.login_user(user)
            return redirect("/portal/admin")
        error = "Those credentials were not accepted."
    user = auth.current_user()
    if user and user.get("role") == "admin" and request.method == "GET":
        return redirect("/portal/admin")
    return _html("login.html", tenant=tenant, error=error, admin=True, next_url="/portal/admin")


@portal_bp.post("/portal/logout")
@portal_bp.get("/portal/logout")
def logout():
    user = auth.current_user()
    auth.logout_user()
    if user and user.get("role") == "admin":
        return redirect("/portal/admin/login")
    tenant = tenant_for_host(request.host)
    if tenant:
        return redirect("/portal/login")
    slug = (user or {}).get("tenant") if user and user.get("tenant") != "*" else "emerald"
    return redirect(f"/portal/{slug}/login")


@portal_bp.get("/portal/<tenant_slug>/")
@portal_bp.get("/portal/<tenant_slug>")
@portal_bp.get("/emerald")
@portal_bp.get("/emerald/")
@portal_bp.get("/georiskglobal")
@portal_bp.get("/georiskglobal/")
def library(tenant_slug: str | None = None):
    if request.path.startswith("/emerald"):
        tenant_slug = "emerald"
    elif request.path.startswith("/georiskglobal"):
        tenant_slug = "georiskglobal"
    tenant = auth.tenant_or_404(tenant_slug or "emerald")
    user = auth.current_user()
    if user is None:
        return auth.login_redirect(tenant.slug)
    if not auth.can_access_tenant(user, tenant.slug):
        abort(403)
    reports = store.list_reports(
        tenant=tenant.slug,
        published_only=user.get("role") != "admin",
        region=request.args.get("region"),
        tier=request.args.get("tier"),
        query=request.args.get("q"),
    )
    if user.get("role") == "admin" and request.args.get("status"):
        reports = [item for item in reports if item["status"] == request.args.get("status")]
        if user.get("role") != "admin":
            reports = [item for item in reports if item["status"] == "published"]
    return _html(
        "library.html",
        tenant=tenant,
        user=user,
        reports=reports,
        regions=REGIONS,
        tiers=TIERS,
        filters={
            "region": request.args.get("region") or "",
            "tier": request.args.get("tier") or "",
            "q": request.args.get("q") or "",
        },
    )


@portal_bp.get("/portal/<tenant_slug>/reports/<report_id>")
@portal_bp.get("/portal/reports/<report_id>")
def report_view(report_id: str, tenant_slug: str | None = None):
    report = store.get_report(report_id)
    if report is None:
        abort(404)
    tenant = auth.tenant_or_404(tenant_slug or report["tenant"])
    if report["tenant"] != tenant.slug:
        abort(404)
    user = auth.current_user()
    if user is None:
        return auth.login_redirect(tenant.slug)
    if not auth.can_access_tenant(user, tenant.slug):
        abort(403)
    if report["status"] != "published" and user.get("role") != "admin":
        abort(404)
    return _html("report.html", tenant=tenant, user=user, report=report)


def _pdf_response(report_id: str, download: bool) -> Response:
    report = store.get_report(report_id, include_pdf=True)
    if report is None:
        abort(404)
    user = auth.current_user()
    api = auth.api_key_ok(request.headers.get("Authorization"))
    if user is None and not api:
        if _wants_json():
            return jsonify({"ok": False, "message": "Authentication is required."}), 401
        return auth.login_redirect(report["tenant"])
    if user is not None and not auth.can_access_tenant(user, report["tenant"]):
        abort(403)
    if report["status"] != "published" and not api and (user or {}).get("role") != "admin":
        abort(404)
    filename = report.get("pdf_name") or f"{report_id}.pdf"
    return send_file(
        BytesIO(report["pdf"]),
        mimetype="application/pdf",
        as_attachment=download,
        download_name=filename,
        max_age=0,
    )


@portal_bp.get("/portal/<tenant_slug>/reports/<report_id>/pdf")
@portal_bp.get("/portal/reports/<report_id>/pdf")
def report_pdf(report_id: str, tenant_slug: str | None = None):
    report = store.get_report(report_id)
    if report is None:
        abort(404)
    if tenant_slug and report["tenant"] != tenant_slug:
        abort(404)
    return _pdf_response(report_id, download=False)


@portal_bp.get("/portal/<tenant_slug>/reports/<report_id>/download")
@portal_bp.get("/portal/reports/<report_id>/download")
def report_download(report_id: str, tenant_slug: str | None = None):
    report = store.get_report(report_id)
    if report is None:
        abort(404)
    if tenant_slug and report["tenant"] != tenant_slug:
        abort(404)
    return _pdf_response(report_id, download=True)


@portal_bp.get("/portal/admin")
@portal_bp.get("/portal/admin/")
@portal_bp.get("/admin")
@portal_bp.get("/admin/")
@auth.require_user(admin=True)
def admin_home():
    tenant = get_tenant(request.args.get("tenant") or "emerald") or get_tenant("emerald")
    drafts = store.list_reports(tenant=tenant.slug, status="draft")
    held = store.list_reports(tenant=tenant.slug, status="held")
    published = store.list_reports(tenant=tenant.slug, status="published")
    return _html(
        "admin.html",
        tenant=tenant,
        user=auth.current_user(),
        drafts=drafts,
        held=held,
        published=published,
        subscribers=store.list_subscribers(tenant.slug),
        logs=store.list_delivery_logs(),
        regions=REGIONS,
        tiers=TIERS,
        message=request.args.get("message") or "",
        error=request.args.get("error") or "",
    )


def _admin_redirect(message: str = "", error: str = "", tenant: str = "emerald"):
    params = []
    if tenant:
        params.append(f"tenant={tenant}")
    if message:
        params.append("message=" + message)
    if error:
        params.append("error=" + error)
    suffix = ("?" + "&".join(params)) if params else ""
    return redirect("/portal/admin" + suffix)


@portal_bp.post("/portal/admin/upload")
@auth.require_user(admin=True)
def admin_upload():
    tenant_slug = (request.form.get("tenant") or "emerald").strip().lower()
    tenant = get_tenant(tenant_slug)
    if tenant is None:
        return _admin_redirect(error="Unknown tenant.")
    try:
        pdf, pdf_name = _pdf_from_request()
        headlines = _parse_headlines(
            [
                request.form.get("headline_1"),
                request.form.get("headline_2"),
                request.form.get("headline_3"),
            ]
        )
        status = "published" if request.form.get("status") == "published" else "draft"
        report = store.create_report(
            tenant=tenant.slug,
            title=request.form.get("title") or "Untitled report",
            region=request.form.get("region") or "",
            tier=request.form.get("tier") or "",
            report_date=_report_date(request.form.get("report_date")),
            headlines=headlines,
            status=status,
            pdf=pdf,
            pdf_name=pdf_name,
            created_by=(auth.current_user() or {}).get("email") or "admin",
        )
        if report["status"] == "published" and _truthy(request.form.get("notify_subscribers")):
            notify.notify_report(report, base_url=_base_url(), attach_pdf=_truthy(request.form.get("attach_pdf")))
    except ValueError as exc:
        return _admin_redirect(error=str(exc), tenant=tenant_slug)
    return _admin_redirect(message="Report saved.", tenant=tenant_slug)


@portal_bp.post("/portal/admin/reports/<report_id>/publish")
@auth.require_user(admin=True)
def admin_publish(report_id: str):
    report = store.set_report_status(report_id, "published")
    if report is None:
        abort(404)
    notify_flag = request.form.get("notify_subscribers")
    if notify_flag is None or _truthy(notify_flag):
        notify.notify_report(report, base_url=_base_url())
    if _wants_json():
        return jsonify({"ok": True, "report": report})
    return _admin_redirect(message="Report published.", tenant=report["tenant"])


@portal_bp.post("/portal/admin/reports/<report_id>/hold")
@auth.require_user(admin=True)
def admin_hold(report_id: str):
    report = store.set_report_status(report_id, "held")
    if report is None:
        abort(404)
    if _wants_json():
        return jsonify({"ok": True, "report": report})
    return _admin_redirect(message="Report held.", tenant=report["tenant"])


@portal_bp.post("/portal/admin/subscribers")
@auth.require_user(admin=True)
def admin_subscriber():
    tenant_slug = (request.form.get("tenant") or "emerald").strip().lower()
    email = (request.form.get("email") or "").strip()
    if not email or "@" not in email:
        return _admin_redirect(error="A subscriber email is required.", tenant=tenant_slug)
    store.upsert_subscriber(
        tenant=tenant_slug,
        email=email,
        regions=request.form.getlist("regions"),
        tiers=request.form.getlist("tiers"),
        active=True,
    )
    return _admin_redirect(message="Subscriber saved.", tenant=tenant_slug)


@portal_bp.post("/portal/admin/subscribers/<sub_id>/delete")
@auth.require_user(admin=True)
def admin_subscriber_delete(sub_id: str):
    item = store.get_subscriber(sub_id)
    store.delete_subscriber(sub_id)
    return _admin_redirect(message="Subscriber removed.", tenant=(item or {}).get("tenant") or "emerald")


def _api_guard():
    if auth.api_key_ok(request.headers.get("Authorization")):
        return None
    user = auth.current_user()
    if user and user.get("role") == "admin":
        return None
    return jsonify({"ok": False, "message": "A valid PORTAL_API_KEY bearer token is required."}), 401


@portal_bp.post("/api/v1/reports")
def api_create_report():
    denied = _api_guard()
    if denied:
        return denied
    payload = request.get_json(silent=True) if request.is_json else None
    form = payload or request.form
    tenant_slug = str(form.get("tenant") or "emerald").strip().lower()
    tenant = get_tenant(tenant_slug)
    if tenant is None:
        return jsonify({"ok": False, "message": "Unknown tenant."}), 400
    try:
        pdf, pdf_name = _pdf_from_request()
        headlines = _parse_headlines(form.get("headlines") or [
            form.get("headline_1"),
            form.get("headline_2"),
            form.get("headline_3"),
        ])
        report = store.create_report(
            tenant=tenant.slug,
            title=str(form.get("title") or "Untitled report"),
            region=str(form.get("region") or ""),
            tier=str(form.get("tier") or ""),
            report_date=_report_date(form.get("report_date")),
            headlines=headlines,
            status=str(form.get("status") or "draft"),
            pdf=pdf,
            pdf_name=pdf_name,
            created_by="api",
        )
    except ValueError as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400
    deliveries = []
    if report["status"] == "published" and _truthy(form.get("notify_subscribers")):
        deliveries = notify.notify_report(
            report,
            base_url=_base_url(),
            attach_pdf=_truthy(form.get("attach_pdf")) if form.get("attach_pdf") is not None else None,
        )
    public = dict(report)
    public.pop("pdf", None)
    return jsonify({"ok": True, "report": public, "deliveries": deliveries}), 201


@portal_bp.post("/api/v1/reports/<report_id>/publish")
def api_publish_report(report_id: str):
    denied = _api_guard()
    if denied:
        return denied
    report = store.set_report_status(report_id, "published")
    if report is None:
        return jsonify({"ok": False, "message": "Report not found."}), 404
    payload = request.get_json(silent=True) or {}
    deliveries = []
    notify_flag = payload.get("notify_subscribers")
    if notify_flag is None or _truthy(notify_flag):
        deliveries = notify.notify_report(
            report,
            base_url=_base_url(),
            attach_pdf=_truthy(payload.get("attach_pdf")) if payload.get("attach_pdf") is not None else None,
        )
    return jsonify({"ok": True, "report": report, "deliveries": deliveries})


@portal_bp.get("/api/v1/reports")
def api_list_reports():
    denied = _api_guard()
    if denied:
        return denied
    tenant = request.args.get("tenant")
    reports = store.list_reports(
        tenant=tenant,
        status=request.args.get("status"),
        region=request.args.get("region"),
        tier=request.args.get("tier"),
        query=request.args.get("q"),
    )
    return jsonify({"ok": True, "reports": reports})


@portal_bp.get("/api/portal/session")
def api_session():
    user = auth.current_user()
    if not user:
        return jsonify({"ok": False, "authenticated": False}), 401
    return jsonify({"ok": True, "authenticated": True, "user": user})


def install(app) -> None:
    if app.extensions.get("portal_installed"):
        return
    auth.configure_app(app)
    store.ensure_ready()
    app.register_blueprint(portal_bp)
    app.extensions["portal_installed"] = True
