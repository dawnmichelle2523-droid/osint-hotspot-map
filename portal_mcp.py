"""Streamable HTTP MCP server for Claude.ai custom connectors.

JSON-RPC 2.0 over POST /mcp. Authenticate with Authorization: Bearer
<PORTAL_API_KEY>, X-Api-Key / X-Auth-Token, or ?token= / ?api_key= so Claude
Custom Connector URLs can carry the key when custom headers are unavailable.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from flask import Request, Response, request

import portal_auth
import portal_config
import portal_service
import portal_store

PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {"name": "emerald-solutions-portal", "version": "1.0.0"}
ALLOWED_ORIGINS = (
    "https://claude.ai",
    "https://www.claude.ai",
    "https://claude.com",
    "https://www.claude.com",
)
_SESSIONS: set[str] = set()

TOOLS = [
    {
        "name": "publish_report",
        "description": (
            "Upload a finished PDF intelligence report to the Emerald Solutions client portal. "
            "Use status 'draft' to hold the report for Dawn's sign-off, or 'published' to release it. "
            "When status is published and notify_subscribers is true, subscriber emails are sent."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenant": {"type": "string", "description": "Tenant slug. Defaults to emerald."},
                "region": {
                    "type": "string",
                    "enum": list(portal_config.REGIONS),
                    "description": "Report region.",
                },
                "tier": {
                    "type": "string",
                    "enum": list(portal_config.TIERS),
                    "description": "Report tier.",
                },
                "report_date": {"type": "string", "description": "Report date as YYYY-MM-DD."},
                "title": {"type": "string", "description": "Report title."},
                "headlines": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 3,
                    "description": "Up to three headline lines.",
                },
                "pdf_base64": {"type": "string", "description": "Base64-encoded PDF bytes."},
                "pdf_url": {"type": "string", "description": "HTTPS URL of the finished PDF."},
                "filename": {"type": "string", "description": "Download filename ending in .pdf."},
                "status": {
                    "type": "string",
                    "enum": ["published", "draft"],
                    "description": "published releases the report; draft holds it for sign-off.",
                },
                "notify_subscribers": {
                    "type": "boolean",
                    "description": "Send subscriber emails when the report is published.",
                },
                "risk_rating": {
                    "type": "string",
                    "description": "Optional masthead risk label, for example HIGH RISK.",
                },
                "rating_badges": {
                    "type": "array",
                    "description": "Optional rating pills. Each item may be a string or {label, bg, border}.",
                },
                "window_label": {
                    "type": "string",
                    "description": "Optional coverage window label shown under the masthead heading.",
                },
                "kpis": {
                    "type": "array",
                    "maxItems": 4,
                    "description": "Optional KPI strip items: {value, label, color, label_color}.",
                },
                "movement": {"type": "string", "description": "Optional movement advice for the operational strip."},
                "watch_72h": {"type": "string", "description": "Optional 72-hour watch note."},
                "access": {"type": "string", "description": "Optional access and route summary."},
                "quick_context": {
                    "type": "string",
                    "description": "Optional 1-2 sentence operational context for the email Quick Context box.",
                },
                "summary": {
                    "type": "string",
                    "description": "Optional summary used for Quick Context when quick_context is absent.",
                },
                "cover_image_base64": {
                    "type": "string",
                    "description": "Optional JPEG or PNG of report Page 1 for the inline email cover. If omitted, Page 1 is rendered from the PDF when possible.",
                },
                "cover_image_mime": {
                    "type": "string",
                    "enum": ["image/jpeg", "image/png"],
                    "description": "MIME type for cover_image_base64.",
                },
                "fromName": {
                    "type": "string",
                    "description": "Optional sender display name override for the subscriber email.",
                },
                "from_name": {
                    "type": "string",
                    "description": "Alias for fromName.",
                },
            },
            "required": ["region", "tier", "title", "headlines"],
        },
    },
    {
        "name": "list_reports",
        "description": "List recent portal reports, including drafts waiting for sign-off.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenant": {"type": "string"},
                "region": {"type": "string"},
                "tier": {"type": "string"},
                "status": {"type": "string", "enum": ["draft", "held", "published"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
    },
    {
        "name": "approve_and_publish_report",
        "description": "Promote a draft or held report to published and optionally email subscribers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "report_id": {"type": "string", "description": "Report ID returned by publish_report or list_reports."},
                "notify_subscribers": {"type": "boolean"},
            },
            "required": ["report_id"],
        },
    },
]


def origin_allowed(req: Request | None = None) -> bool:
    source = req or request
    origin = (source.headers.get("Origin") or "").strip()
    if not origin:
        return True
    if origin in ALLOWED_ORIGINS:
        return True
    host = (source.host or "").split(":")[0].lower()
    origin_host = origin.split("://", 1)[-1].split("/", 1)[0].split(":")[0].lower()
    if origin_host == host:
        return True
    if origin_host in {"localhost", "127.0.0.1"}:
        return True
    return False


def _rpc_error(rpc_id: Any, code: int, message: str, status: int = 200) -> Response:
    payload = {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": code, "message": message}}
    response = Response(json.dumps(payload), status=status, mimetype="application/json")
    response.headers["Cache-Control"] = "no-store"
    return response


def _rpc_result(rpc_id: Any, result: dict[str, Any], session_id: str | None = None) -> Response:
    payload = {"jsonrpc": "2.0", "id": rpc_id, "result": result}
    response = Response(json.dumps(payload, ensure_ascii=False), mimetype="application/json")
    response.headers["Cache-Control"] = "no-store"
    response.headers["MCP-Protocol-Version"] = PROTOCOL_VERSION
    if session_id:
        response.headers["Mcp-Session-Id"] = session_id
    return response


def _tool_text(payload: dict[str, Any], is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
        "isError": is_error,
        "structuredContent": payload,
    }


def _call_tool(name: str, arguments: dict[str, Any], request_origin: str) -> dict[str, Any]:
    if name == "publish_report":
        result = portal_service.publish_report(
            arguments,
            created_by="mcp",
            request_origin=request_origin,
        )
        return _tool_text(
            {
                "ok": True,
                "report_id": result["id"],
                "portal_link": result["portal_url"],
                "email_delivery_count": result.get("email_delivery_count") or 0,
                "status": result.get("status"),
                "report": result,
            }
        )
    if name == "list_reports":
        tenant = (arguments.get("tenant") or "").strip().lower() or None
        region = portal_config.normalize_region(arguments.get("region")) if arguments.get("region") else None
        tier = portal_config.normalize_tier(arguments.get("tier")) if arguments.get("tier") else None
        status = arguments.get("status")
        if status:
            status = portal_config.normalize_status(str(status), default="")
            if status not in portal_config.STATUSES:
                status = None
        limit = int(arguments.get("limit") or 50)
        reports = portal_store.list_reports(
            tenant=tenant,
            region=region,
            tier=tier,
            status=status,
            include_unpublished=True,
            limit=limit,
        )
        public = [portal_service.public_report(item, request_origin) for item in reports]
        return _tool_text({"ok": True, "count": len(public), "reports": public})
    if name == "approve_and_publish_report":
        report_id = str(arguments.get("report_id") or arguments.get("id") or "").strip()
        if not report_id:
            raise portal_service.PortalError("report_id is required.")
        notify = arguments.get("notify_subscribers")
        if notify is None:
            notify = True
        result = portal_service.approve_and_publish(
            report_id,
            notify_subscribers=bool(notify),
            request_origin=request_origin,
        )
        return _tool_text(
            {
                "ok": True,
                "report_id": result["id"],
                "portal_link": result["portal_url"],
                "email_delivery_count": result.get("email_delivery_count") or 0,
                "status": result.get("status"),
                "report": result,
            }
        )
    raise portal_service.PortalError(f"Unknown tool: {name}", 404)


def handle_rpc(message: dict[str, Any], request_origin: str, session_id: str | None) -> Response:
    rpc_id = message.get("id")
    method = message.get("method")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}
    if method == "initialize":
        new_session = uuid.uuid4().hex
        _SESSIONS.add(new_session)
        requested = str(params.get("protocolVersion") or PROTOCOL_VERSION)
        version = requested if requested in {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"} else PROTOCOL_VERSION
        return _rpc_result(
            rpc_id,
            {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": (
                    "Emerald Solutions client portal. Use publish_report to upload a finished PDF, "
                    "list_reports to review drafts, and approve_and_publish_report after Dawn signs off."
                ),
            },
            session_id=new_session,
        )
    if method == "notifications/initialized" or (method or "").startswith("notifications/"):
        return Response(status=202)
    if method == "ping":
        return _rpc_result(rpc_id, {}, session_id=session_id)
    if method == "tools/list":
        return _rpc_result(rpc_id, {"tools": TOOLS}, session_id=session_id)
    if method == "tools/call":
        name = str(params.get("name") or "")
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            result = _call_tool(name, arguments, request_origin)
        except portal_service.PortalError as exc:
            result = _tool_text({"ok": False, "message": str(exc)}, is_error=True)
        except Exception as exc:
            result = _tool_text({"ok": False, "message": f"Tool failed: {exc.__class__.__name__}"}, is_error=True)
        return _rpc_result(rpc_id, result, session_id=session_id)
    if rpc_id is None:
        return Response(status=202)
    return _rpc_error(rpc_id, -32601, f"Method not found: {method}")


def _cors(response: Response) -> Response:
    origin = (request.headers.get("Origin") or "").strip()
    if origin and origin_allowed():
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    else:
        response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = (
        "Authorization, Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version, X-Api-Key, X-Auth-Token"
    )
    response.headers["Access-Control-Expose-Headers"] = "Mcp-Session-Id, MCP-Protocol-Version"
    response.headers["Access-Control-Max-Age"] = "86400"
    return response


def unauthorized() -> Response:
    response = Response(
        json.dumps({"ok": False, "message": "A valid PORTAL_API_KEY bearer token is required."}),
        status=401,
        mimetype="application/json",
    )
    response.headers["WWW-Authenticate"] = 'Bearer realm="Emerald Portal MCP"'
    response.headers["Cache-Control"] = "no-store"
    return _cors(response)


def dispatch() -> Response:
    if request.method == "OPTIONS":
        return _cors(Response(status=204))
    if not origin_allowed():
        return _cors(Response("Origin is not allowed.", status=403))
    if not portal_auth.api_key():
        return _cors(
            Response(
                json.dumps({"ok": False, "message": "PORTAL_API_KEY is not configured."}),
                status=503,
                mimetype="application/json",
            )
        )
    if not portal_auth.request_has_api_key():
        return unauthorized()
    if request.method == "GET":
        response = Response(
            json.dumps(
                {
                    "ok": True,
                    "name": SERVER_INFO["name"],
                    "version": SERVER_INFO["version"],
                    "transport": "streamable-http",
                    "protocolVersion": PROTOCOL_VERSION,
                    "tools": [tool["name"] for tool in TOOLS],
                }
            ),
            mimetype="application/json",
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["MCP-Protocol-Version"] = PROTOCOL_VERSION
        return _cors(response)
    if request.method == "DELETE":
        session_id = (request.headers.get("Mcp-Session-Id") or "").strip()
        _SESSIONS.discard(session_id)
        return _cors(Response(status=200))
    if request.method != "POST":
        return _cors(Response(status=405))
    try:
        payload = request.get_json(force=True, silent=False)
    except Exception:
        return _cors(_rpc_error(None, -32700, "Parse error", status=400))
    request_origin = request.url_root.rstrip("/")
    session_id = (request.headers.get("Mcp-Session-Id") or "").strip() or None
    if isinstance(payload, list):
        responses = []
        status = 200
        session_header = session_id
        for item in payload:
            if not isinstance(item, dict):
                continue
            result = handle_rpc(item, request_origin, session_id)
            if result.status_code == 202:
                continue
            body = result.get_json(silent=True)
            if body is not None:
                responses.append(body)
            if result.headers.get("Mcp-Session-Id"):
                session_header = result.headers.get("Mcp-Session-Id")
        if not responses:
            return _cors(Response(status=202))
        response = Response(json.dumps(responses, ensure_ascii=False), status=status, mimetype="application/json")
        if session_header:
            response.headers["Mcp-Session-Id"] = session_header
        return _cors(response)
    if not isinstance(payload, dict):
        return _cors(_rpc_error(None, -32600, "Invalid Request", status=400))
    return _cors(handle_rpc(payload, request_origin, session_id))
