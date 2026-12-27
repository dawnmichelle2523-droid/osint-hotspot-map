"""Private admin document library: auth, storage-only isolation, and replace."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["DISABLE_BACKGROUND"] = "1"
os.environ["DISABLE_HISTORICAL_SYNC"] = "1"
os.environ["SESSION_SECRET"] = "portal-test-session-secret"
os.environ["PORTAL_API_KEY"] = "portal-test-api-key"
os.environ["PORTAL_ADMIN_EMAIL"] = "dawn@example.test"
os.environ["PORTAL_ADMIN_PASSWORD"] = "admin-test-password"
os.environ["PORTAL_DEMO_EMAIL"] = "client@example.test"
os.environ["PORTAL_DEMO_PASSWORD"] = "client-test-password"
os.environ["PORTAL_STORAGE"] = "local"
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY"):
    os.environ.pop(_name, None)

import app as app_module
import portal_auth
import portal_config
import portal_store

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
MINIMAL_DOCX = b"PK\x03\x04" + b"example-word-document"
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}
SAMPLE_META = {
    "tenant": "emerald",
    "title": "Example Province Daily Brief",
    "region": "Syria",
    "doc_type": "daily",
    "document_date": "2027-01-02",
    "client": "Example Client",
    "note": "Fictional sample for automated tests",
    "filename": "example-province-daily-brief.pdf",
}


class PortalLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        portal_store.reset_for_tests(Path(cls._tmpdir.name))
        portal_auth.seed_accounts()
        app_module.app.testing = True
        app_module.app.secret_key = "portal-test-session-secret"
        cls.client = app_module.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls._tmpdir.cleanup()

    def setUp(self):
        portal_store.reset_for_tests(Path(self._tmpdir.name))
        portal_auth.seed_accounts()
        self.client = app_module.app.test_client()
        portal_store.upsert_subscriber(
            tenant="emerald",
            email="desk@example.test",
            name="Desk Recipient",
            regions=["Syria"],
            tiers=["Daily Brief"],
            active=True,
        )

    def _login(self, email: str, password: str, tenant: str = "emerald"):
        return self.client.post(
            "/portal/login",
            data={"email": email, "password": password, "tenant": tenant, "next": "/admin/library"},
            follow_redirects=False,
        )

    def _upload(self, meta=None, payload=None, filename="example-province-daily-brief.pdf", key="portal-test-api-key"):
        data = dict(SAMPLE_META)
        if meta:
            data.update(meta)
        body = dict(data)
        file_payload = MINIMAL_PDF if payload is None else payload
        headers = {}
        if key is not None:
            headers["Authorization"] = f"Bearer {key}"
        return self.client.post(
            "/api/v1/library",
            data={
                **body,
                "file": (io.BytesIO(file_payload), filename),
            },
            headers=headers,
            content_type="multipart/form-data",
        )

    def test_page_listing_and_file_require_admin_or_api_key(self):
        uploaded = self._upload()
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        document_id = uploaded.get_json()["document"]["id"]

        page = self.client.get("/admin/library")
        self.assertEqual(page.status_code, 302)
        self.assertIn("/portal/login", page.headers.get("Location", ""))

        for path in (
            "/api/v1/library",
            "/portal/api/admin/library",
            f"/api/v1/library/{document_id}",
            f"/api/v1/library/{document_id}/file",
        ):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 401, path)
            self.assertNotIn("Example Province Daily Brief", response.get_data(as_text=True))

        denied = self._upload(key=None)
        self.assertEqual(denied.status_code, 401)

        self._login("client@example.test", "client-test-password")
        self.assertEqual(self.client.get("/admin/library").status_code, 403)
        listing = self.client.get("/portal/api/admin/library")
        self.assertEqual(listing.status_code, 403)
        file_response = self.client.get(f"/api/v1/library/{document_id}/file")
        self.assertEqual(file_response.status_code, 403)
        self.assertNotIn(b"%PDF", file_response.get_data())

        self.client.get("/portal/logout")
        self._login("dawn@example.test", "admin-test-password")
        admin_page = self.client.get("/admin/library")
        self.assertEqual(admin_page.status_code, 200)
        html = admin_page.get_data(as_text=True)
        self.assertIn("Document library", html)
        self.assertIn("storage only", html.lower())
        admin_list = self.client.get("/portal/api/admin/library")
        self.assertEqual(admin_list.status_code, 200)
        self.assertEqual(admin_list.get_json()["documents"][0]["title"], "Example Province Daily Brief")
        opened = self.client.get(f"/api/v1/library/{document_id}/file")
        self.assertEqual(opened.status_code, 200)
        self.assertTrue(opened.get_data().startswith(b"%PDF"))
        self.assertEqual(opened.headers.get("Cache-Control"), "no-store")
        self.assertNotIn("blob.vercel-storage.com", opened.get_data(as_text=True))

        api_list = self.client.get("/api/v1/library", headers=API_HEADERS)
        self.assertEqual(api_list.status_code, 200)
        payload = api_list.get_json()
        self.assertTrue(payload["storage_only"])
        self.assertNotIn("blob.vercel-storage.com", json.dumps(payload))
        self.assertNotIn("https://", payload["documents"][0]["open_path"])

    def test_reupload_replaces_the_same_document(self):
        first = self._upload()
        self.assertEqual(first.status_code, 201, first.get_data(as_text=True))
        first_id = first.get_json()["document"]["id"]
        replacement = b"%PDF-1.1\n1 0 obj<< /Title (Replacement) >>endobj\ntrailer<<>>\n%%EOF\n"
        second = self._upload(meta={"note": "Replacement copy"}, payload=replacement)
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        body = second.get_json()
        self.assertTrue(body["replaced"])
        self.assertEqual(body["document"]["id"], first_id)
        listed = self.client.get("/api/v1/library", headers=API_HEADERS).get_json()["documents"]
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["note"], "Replacement copy")
        downloaded = self.client.get(f"/api/v1/library/{first_id}/file?download=1", headers=API_HEADERS)
        self.assertEqual(downloaded.status_code, 200)
        self.assertIn(b"Replacement", downloaded.get_data())
        self.assertIn("attachment", downloaded.headers.get("Content-Disposition", ""))

    def test_search_and_filters_return_newest_first(self):
        self._upload()
        self._upload(
            meta={
                "title": "Example Region Weekly Brief",
                "doc_type": "weekly",
                "document_date": "2027-01-08",
                "filename": "example-region-weekly-brief.pdf",
            },
            filename="example-region-weekly-brief.pdf",
        )
        self._upload(
            meta={
                "title": "Example Forecast",
                "region": "Iraq",
                "doc_type": "forecast",
                "document_date": "2027-01-03",
                "filename": "example-forecast.pdf",
            },
            filename="example-forecast.pdf",
        )
        newest = self.client.get("/api/v1/library", headers=API_HEADERS).get_json()["documents"]
        self.assertEqual([item["document_date"] for item in newest], ["2027-01-08", "2027-01-03", "2027-01-02"])
        weekly = self.client.get("/api/v1/library?doc_type=weekly", headers=API_HEADERS).get_json()["documents"]
        self.assertEqual(len(weekly), 1)
        self.assertEqual(weekly[0]["title"], "Example Region Weekly Brief")
        iraq = self.client.get("/api/v1/library?region=Iraq", headers=API_HEADERS).get_json()["documents"]
        self.assertEqual(iraq[0]["doc_type"], "forecast")
        dated = self.client.get("/api/v1/library?from=2027-01-03&to=2027-01-03", headers=API_HEADERS).get_json()["documents"]
        self.assertEqual(len(dated), 1)
        searched = self.client.get("/api/v1/library?q=Province", headers=API_HEADERS).get_json()["documents"]
        self.assertEqual(searched[0]["title"], "Example Province Daily Brief")

    def test_chunked_upload_and_range_download_bypass_small_request_limits(self):
        payload = MINIMAL_PDF + (b"A" * (portal_config.LIBRARY_CHUNK_BYTES + 120))
        start = self.client.post(
            "/api/v1/library/uploads",
            data=json.dumps(
                {
                    **SAMPLE_META,
                    "title": "Example Large Assessment",
                    "doc_type": "risk assessment",
                    "filename": "example-large-assessment.pdf",
                    "size_bytes": len(payload),
                    "chunk_count": 2,
                }
            ),
            headers={**API_HEADERS, "Content-Type": "application/json"},
        )
        self.assertEqual(start.status_code, 201, start.get_data(as_text=True))
        upload_id = start.get_json()["upload_id"]
        first = payload[: portal_config.LIBRARY_CHUNK_BYTES]
        second = payload[portal_config.LIBRARY_CHUNK_BYTES :]
        chunk0 = self.client.put(
            f"/api/v1/library/uploads/{upload_id}/chunks/0",
            data=first,
            headers=API_HEADERS,
        )
        self.assertEqual(chunk0.status_code, 200, chunk0.get_data(as_text=True))
        chunk1 = self.client.put(
            f"/api/v1/library/uploads/{upload_id}/chunks/1",
            data=second,
            headers=API_HEADERS,
        )
        self.assertEqual(chunk1.status_code, 200, chunk1.get_data(as_text=True))
        complete = self.client.post(f"/api/v1/library/uploads/{upload_id}/complete", headers=API_HEADERS)
        self.assertEqual(complete.status_code, 201, complete.get_data(as_text=True))
        document_id = complete.get_json()["document"]["id"]
        ranged = self.client.get(
            f"/api/v1/library/{document_id}/file",
            headers={**API_HEADERS, "Range": "bytes=0-15"},
        )
        self.assertEqual(ranged.status_code, 206)
        self.assertEqual(ranged.get_data(), payload[:16])
        self.assertEqual(ranged.headers.get("Content-Range"), f"bytes 0-15/{len(payload)}")
        full = self.client.get(f"/api/v1/library/{document_id}/file", headers=API_HEADERS)
        self.assertEqual(full.status_code, 200)
        self.assertEqual(full.get_data(), payload)

        too_big = self.client.post(
            "/api/v1/library",
            data={
                **SAMPLE_META,
                "title": "Too large for a direct upload",
                "file": (io.BytesIO(b"%PDF" + b"B" * portal_config.LIBRARY_DIRECT_UPLOAD_BYTES), "too-large.pdf"),
            },
            headers=API_HEADERS,
            content_type="multipart/form-data",
        )
        self.assertEqual(too_big.status_code, 413)

    def test_word_documents_are_accepted(self):
        uploaded = self._upload(
            meta={
                "title": "Example Monthly Word Brief",
                "doc_type": "monthly",
                "filename": "example-monthly-brief.docx",
            },
            payload=MINIMAL_DOCX,
            filename="example-monthly-brief.docx",
        )
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        document = uploaded.get_json()["document"]
        self.assertEqual(document["filename"], "example-monthly-brief.docx")
        self.assertIn("wordprocessingml", document["content_type"])

    def test_library_writes_do_not_email_subscribe_or_publish(self):
        created = self.client.post(
            "/api/v1/reports",
            data=json.dumps(
                {
                    "tenant": "emerald",
                    "region": "Syria",
                    "tier": "Daily Brief",
                    "report_date": "2026-12-27",
                    "title": "Portal draft",
                    "headlines": ["One", "Two", "Three"],
                    "status": "draft",
                    "notify_subscribers": False,
                    "pdf_base64": __import__("base64").b64encode(MINIMAL_PDF).decode("ascii"),
                }
            ),
            headers={**API_HEADERS, "Content-Type": "application/json"},
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        reports_before = portal_store.list_reports(tenant="emerald", include_unpublished=True)
        subscribers_before = portal_store.list_subscribers("emerald")
        logs_before = portal_store.list_delivery_logs("emerald")

        with patch("portal_mail.requests.post") as mail_post, patch("portal_mail.send_alert") as send_alert:
            uploaded = self._upload()
            viewed = self.client.get(
                f"/api/v1/library/{uploaded.get_json()['document']['id']}/file",
                headers=API_HEADERS,
            )
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        self.assertEqual(viewed.status_code, 200)
        mail_post.assert_not_called()
        send_alert.assert_not_called()

        reports_after = portal_store.list_reports(tenant="emerald", include_unpublished=True)
        subscribers_after = portal_store.list_subscribers("emerald")
        logs_after = portal_store.list_delivery_logs("emerald")
        self.assertEqual([item["id"] for item in reports_after], [item["id"] for item in reports_before])
        self.assertEqual([item["email"] for item in subscribers_after], [item["email"] for item in subscribers_before])
        self.assertEqual(len(logs_after), len(logs_before))

        self._login("client@example.test", "client-test-password")
        library = self.client.get("/portal/api/reports?tenant=emerald")
        self.assertEqual(library.status_code, 200)
        body = library.get_data(as_text=True)
        self.assertNotIn("Example Province Daily Brief", body)
        self.assertNotIn("storage_only", body)
        page = self.client.get("/portal/emerald")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("Example Province Daily Brief", page.get_data(as_text=True))

    def test_file_bytes_stay_out_of_the_sqlite_snapshot(self):
        marker = b"%PDF-1.1\nLIBRARY-BYTES-MUST-NOT-ENTER-SQLITE\n%%EOF\n"
        uploaded = self._upload(payload=marker)
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        snapshot = portal_store.db_path().read_bytes()
        self.assertNotIn(b"LIBRARY-BYTES-MUST-NOT-ENTER-SQLITE", snapshot)
        stored = list(portal_store.library_dir().glob("*"))
        self.assertTrue(stored)
        self.assertIn(marker, stored[0].read_bytes())

    def test_admin_pages_link_to_the_library(self):
        self._login("dawn@example.test", "admin-test-password")
        reports = self.client.get("/admin/reports")
        ops = self.client.get("/admin/ops")
        self.assertEqual(reports.status_code, 200)
        self.assertEqual(ops.status_code, 200)
        self.assertIn('href="/admin/library"', reports.get_data(as_text=True))
        self.assertIn('href="/admin/library"', ops.get_data(as_text=True))
        js_response = self.client.get("/static/portal/admin-library.js")
        js = js_response.get_data(as_text=True)
        js_response.close()
        self.assertIn("Range", js)
        self.assertIn("chunk_count", js)
        self.assertIn('/admin/library/', js)
        self.assertNotIn("window.open", js)
        self.assertNotIn("blob.vercel-storage.com", js)

    def test_pdf_open_uses_same_tab_viewer_and_stays_admin_only(self):
        uploaded = self._upload()
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        document_id = uploaded.get_json()["document"]["id"]
        viewer_path = f"/admin/library/{document_id}"

        anonymous = self.client.get(viewer_path)
        self.assertEqual(anonymous.status_code, 302)
        self.assertIn("/portal/login", anonymous.headers.get("Location", ""))

        self._login("client@example.test", "client-test-password")
        self.assertEqual(self.client.get(viewer_path).status_code, 403)
        self.client.get("/portal/logout")

        self._login("dawn@example.test", "admin-test-password")
        viewer = self.client.get(viewer_path)
        self.assertEqual(viewer.status_code, 200)
        html = viewer.get_data(as_text=True)
        self.assertIn("admin-library-view.js", html)
        self.assertIn("Back to library", html)
        self.assertIn("Content-Security-Policy", viewer.headers)
        policy = viewer.headers["Content-Security-Policy"]
        self.assertIn("worker-src 'self'", policy)
        self.assertIn("script-src 'self'", policy)
        self.assertNotIn("blob:", policy.split("script-src", 1)[0])

        view_js = self.client.get("/static/portal/admin-library-view.js")
        script = view_js.get_data(as_text=True)
        view_js.close()
        self.assertIn("pdf.worker.min.mjs", script)
        self.assertIn("Range", script)
        self.assertNotIn("window.open", script)

        worker = self.client.get("/static/portal/pdfjs/pdf.worker.min.mjs")
        self.assertEqual(worker.status_code, 200)
        self.assertIn("javascript", (worker.content_type or "").lower())
        worker.close()
        library = self.client.get("/static/portal/pdfjs/pdf.min.mjs")
        self.assertEqual(library.status_code, 200)
        self.assertIn("javascript", (library.content_type or "").lower())
        library.close()


if __name__ == "__main__":
    unittest.main()
