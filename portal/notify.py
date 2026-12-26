"""Publish-time subscriber notifications."""

from __future__ import annotations

from typing import Any

from portal import mail, store
from portal.tenants import get_tenant


def notify_report(report: dict[str, Any], *, base_url: str | None = None, attach_pdf: bool | None = None) -> list[dict[str, Any]]:
    tenant = get_tenant(report["tenant"])
    if tenant is None:
        return []
    pdf_bytes = None
    if mail.attach_pdf_enabled(attach_pdf):
        full = store.get_report(report["id"], include_pdf=True)
        pdf_bytes = (full or {}).get("pdf")
    results = []
    portal_url = mail.portal_link(tenant, report["id"], base_url=base_url)
    for subscriber in store.matching_subscribers(report["tenant"], report["region"], report["tier"]):
        payload = mail.build_email(
            tenant_slug=report["tenant"],
            report=report,
            recipient=subscriber["email"],
            portal_url=portal_url,
            pdf_bytes=pdf_bytes,
            attach_pdf=attach_pdf,
        )
        outcome = mail.send_email(payload)
        store.add_delivery_log(
            tenant=report["tenant"],
            report_id=report["id"],
            recipient=subscriber["email"],
            status=str(outcome.get("status") or "error"),
            detail=str(outcome.get("detail") or outcome.get("id") or ""),
        )
        results.append({"email": subscriber["email"], **outcome})
    if not results:
        store.add_delivery_log(
            tenant=report["tenant"],
            report_id=report["id"],
            recipient="",
            status="skipped",
            detail="No matching subscribers.",
        )
    return results
