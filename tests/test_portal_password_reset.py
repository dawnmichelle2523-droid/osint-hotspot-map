"""Administrator password reset, seed persistence, and Blob-backed storage."""

from __future__ import annotations

import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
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
os.environ["PORTAL_ADMIN_RECOVERY_EMAIL"] = "recovery@example.test"
os.environ["PORTAL_EMERALD_ORIGIN"] = "https://portal.example.test"
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY"):
    os.environ.pop(_name, None)

import app as app_module
import portal_auth
import portal_reset
import portal_store

CSRF_RE = re.compile(r'name="csrf_token" value="([^"]+)"')
TOKEN_RE = re.compile(r"token=([A-Za-z0-9_-]+)")
NEW_PASSWORD = "chosen-admin-password"


class FakeResend:
    def __init__(self):
        self.calls = []

    def __call__(self, url, headers=None, data=None, timeout=None):
        payload = json.loads(data)
        self.calls.append({"url": url, "headers": headers, "payload": payload})

        class Response:
            status_code = 200
            text = '{"id":"re_reset_1"}'

            def json(self_inner):
                return {"id": "re_reset_1"}

        return Response()


class PortalPasswordResetTests(unittest.TestCase):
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
        os.environ["PORTAL_ADMIN_RECOVERY_EMAIL"] = "recovery@example.test"
        os.environ["PORTAL_EMERALD_ORIGIN"] = "https://portal.example.test"
        os.environ["PORTAL_ADMIN_EMAIL"] = "dawn@example.test"
        os.environ["PORTAL_ADMIN_PASSWORD"] = "admin-test-password"
        os.environ.pop("RESEND_API_KEY", None)

    def _csrf(self, path: str, **kwargs) -> str:
        page = self.client.get(path, **kwargs)
        self.assertEqual(page.status_code, 200)
        match = CSRF_RE.search(page.get_data(as_text=True))
        self.assertIsNotNone(match)
        return match.group(1)

    def _request_reset(self, email: str = "dawn@example.test", **kwargs):
        token = self._csrf("/portal/forgot-password", **kwargs)
        return self.client.post(
            "/portal/forgot-password",
            data={"email": email, "csrf_token": token},
            **kwargs,
        )

    def _login(self, password: str):
        return self.client.post(
            "/portal/login",
            data={
                "email": "dawn@example.test",
                "password": password,
                "tenant": "emerald",
                "next": "/portal/admin",
            },
            follow_redirects=False,
        )

    def test_login_page_offers_forgot_or_set_password(self):
        page = self.client.get("/portal/login")
        html = page.get_data(as_text=True)
        self.assertIn("Forgot or set password", html)
        self.assertIn("/portal/forgot-password", html)
        self.assertIn('lang="en-GB"', html)

    def test_reset_request_is_generic_and_emails_recovery_address_only(self):
        fake = FakeResend()
        stdout = io.StringIO()
        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            with patch("portal_mail.requests.post", fake):
                with redirect_stdout(stdout):
                    unknown = self._request_reset("nobody@example.test")
                    known = self._request_reset(
                        "dawn@example.test",
                        headers={"Host": "evil.example"},
                    )
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(known.status_code, 200)
        unknown_html = unknown.get_data(as_text=True)
        known_html = known.get_data(as_text=True)
        self.assertIn(portal_reset.GENERIC_REQUEST_MESSAGE, unknown_html)
        self.assertIn(portal_reset.GENERIC_REQUEST_MESSAGE, known_html)
        self.assertEqual(len(fake.calls), 1)
        payload = fake.calls[0]["payload"]
        self.assertEqual(payload["to"], ["recovery@example.test"])
        self.assertNotIn("bcc", payload)
        self.assertNotIn("cc", payload)
        self.assertNotIn("dawn@example.test", json.dumps(payload["to"]))
        self.assertNotIn("bcc@example.test", json.dumps(payload))
        self.assertIn("https://portal.example.test/portal/reset-password?token=", payload["text"])
        self.assertNotIn("evil.example", payload["text"])
        token = TOKEN_RE.search(payload["text"]).group(1)
        self.assertNotIn(token, stdout.getvalue())
        self.assertNotIn(payload["text"].split("token=")[1].split()[0], stdout.getvalue())
        stored = portal_store.get_password_reset_token(portal_reset.hash_reset_token(token))
        self.assertIsNotNone(stored)
        self.assertNotEqual(stored["token_hash"], token)

    def test_recovery_email_unset_does_not_send(self):
        fake = FakeResend()
        os.environ.pop("PORTAL_ADMIN_RECOVERY_EMAIL", None)
        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            with patch("portal_mail.requests.post", fake):
                response = self._request_reset()
        self.assertEqual(response.status_code, 200)
        self.assertIn(portal_reset.GENERIC_REQUEST_MESSAGE, response.get_data(as_text=True))
        self.assertEqual(fake.calls, [])

    def test_csrf_is_required_on_reset_forms(self):
        denied = self.client.post("/portal/forgot-password", data={"email": "dawn@example.test"})
        self.assertEqual(denied.status_code, 400)
        reset_denied = self.client.post(
            "/portal/reset-password",
            data={"password": NEW_PASSWORD, "confirm": NEW_PASSWORD},
        )
        self.assertEqual(reset_denied.status_code, 400)

    def test_admin_can_set_password_and_sign_in(self):
        fake = FakeResend()
        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            with patch("portal_mail.requests.post", fake):
                self._request_reset()
        token = TOKEN_RE.search(fake.calls[0]["payload"]["text"]).group(1)
        opened = self.client.get(f"/portal/reset-password?token={token}", follow_redirects=False)
        self.assertEqual(opened.status_code, 302)
        self.assertEqual(opened.headers.get("Location"), "/portal/reset-password")
        self.assertEqual(opened.headers.get("Referrer-Policy"), "no-referrer")
        form = self.client.get("/portal/reset-password")
        self.assertEqual(form.status_code, 200)
        self.assertEqual(form.headers.get("Referrer-Policy"), "no-referrer")
        self.assertIn("at least 12 characters", form.get_data(as_text=True))
        csrf = CSRF_RE.search(form.get_data(as_text=True)).group(1)
        short = self.client.post(
            "/portal/reset-password",
            data={"password": "short", "confirm": "short", "csrf_token": csrf},
        )
        self.assertIn("Use at least 12 characters.", short.get_data(as_text=True))
        mismatch = self.client.post(
            "/portal/reset-password",
            data={"password": NEW_PASSWORD, "confirm": "different-password", "csrf_token": csrf},
        )
        self.assertIn("does not match", mismatch.get_data(as_text=True))
        saved = self.client.post(
            "/portal/reset-password",
            data={"password": NEW_PASSWORD, "confirm": NEW_PASSWORD, "csrf_token": csrf},
            follow_redirects=False,
        )
        self.assertEqual(saved.status_code, 302)
        self.assertIn("/portal/login?reset=1", saved.headers.get("Location", ""))
        reused = self.client.get(f"/portal/reset-password?token={token}", follow_redirects=True)
        self.assertIn(portal_reset.GENERIC_TOKEN_MESSAGE, reused.get_data(as_text=True))
        old = self._login("admin-test-password")
        self.assertEqual(old.status_code, 302)
        self.assertIn("error=1", old.headers.get("Location", ""))
        signed = self._login(NEW_PASSWORD)
        self.assertEqual(signed.status_code, 302)
        self.assertTrue(signed.headers.get("Location", "").endswith("/portal/admin"))

    def test_seed_and_login_do_not_overwrite_a_chosen_password(self):
        user = portal_store.get_admin_by_email("dawn@example.test")
        portal_store.set_user_password(user["id"], portal_auth.hash_password(NEW_PASSWORD))
        portal_auth.seed_accounts()
        after_seed = self._login(NEW_PASSWORD)
        self.assertEqual(after_seed.status_code, 302)
        self.assertTrue(after_seed.headers.get("Location", "").endswith("/portal/admin"))
        self.client.post("/portal/logout")
        env_password = self._login("admin-test-password")
        self.assertIn("error=1", env_password.headers.get("Location", ""))
        again = self._login(NEW_PASSWORD)
        self.assertEqual(again.status_code, 302)
        portal_auth.seed_accounts()
        persisted = portal_store.get_admin_by_email("dawn@example.test")
        self.assertTrue(portal_auth.verify_password(persisted["password_hash"], NEW_PASSWORD))
        self.assertFalse(portal_auth.verify_password(persisted["password_hash"], "admin-test-password"))

    def test_expired_token_cannot_set_a_password(self):
        fake = FakeResend()
        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            with patch("portal_mail.requests.post", fake):
                self._request_reset()
        token = TOKEN_RE.search(fake.calls[0]["payload"]["text"]).group(1)
        record = portal_store.get_password_reset_token(portal_reset.hash_reset_token(token))
        expired = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = portal_store._connect()
        try:
            conn.execute(
                "UPDATE password_reset_tokens SET expires_at = ? WHERE id = ?",
                (expired, record["id"]),
            )
            conn.commit()
        finally:
            conn.close()
        opened = self.client.get(f"/portal/reset-password?token={token}", follow_redirects=True)
        self.assertIn(portal_reset.GENERIC_TOKEN_MESSAGE, opened.get_data(as_text=True))

    def test_reset_requests_are_rate_limited(self):
        fake = FakeResend()
        with patch.dict(os.environ, {"RESEND_API_KEY": "re_test_key"}):
            with patch("portal_mail.requests.post", fake):
                for _ in range(portal_reset.EMAIL_LIMIT):
                    response = self._request_reset()
                    self.assertIn(portal_reset.GENERIC_REQUEST_MESSAGE, response.get_data(as_text=True))
                blocked = self._request_reset()
        self.assertIn(portal_reset.GENERIC_REQUEST_MESSAGE, blocked.get_data(as_text=True))
        self.assertEqual(len(fake.calls), portal_reset.EMAIL_LIMIT)

    def test_blob_snapshot_carries_reset_and_password_across_instances(self):
        blobs: dict[str, bytes] = {}

        def fake_put(pathname, payload, content_type):
            blobs[pathname] = payload

        def fake_get(pathname):
            return blobs.get(pathname)

        first = Path(tempfile.mkdtemp())
        second = Path(tempfile.mkdtemp())
        third = Path(tempfile.mkdtemp())
        fake = FakeResend()
        with patch.object(portal_store, "blob_enabled", return_value=True), patch.object(
            portal_store, "_blob_put", side_effect=fake_put
        ), patch.object(portal_store, "_blob_get", side_effect=fake_get), patch.dict(
            os.environ, {"RESEND_API_KEY": "re_test_key", "PORTAL_STORAGE": "blob"}
        ), patch("portal_mail.requests.post", fake):
            portal_store.reset_for_tests(first)
            os.environ["PORTAL_STORAGE"] = "blob"
            portal_store._HYDRATED = False
            portal_store.init_db()
            portal_auth.seed_accounts()
            self.client = app_module.app.test_client()
            self._request_reset()
            token = TOKEN_RE.search(fake.calls[0]["payload"]["text"]).group(1)
            self.assertIn("portal/portal.db", blobs)

            portal_store.reset_for_tests(second)
            os.environ["PORTAL_STORAGE"] = "blob"
            portal_store._HYDRATED = False
            portal_store.refresh_from_blob()
            portal_store.init_db()
            opened = self.client.get(f"/portal/reset-password?token={token}", follow_redirects=False)
            self.assertEqual(opened.status_code, 302)
            self.assertEqual(opened.headers.get("Location"), "/portal/reset-password")
            form = self.client.get("/portal/reset-password")
            csrf = CSRF_RE.search(form.get_data(as_text=True)).group(1)
            saved = self.client.post(
                "/portal/reset-password",
                data={"password": NEW_PASSWORD, "confirm": NEW_PASSWORD, "csrf_token": csrf},
                follow_redirects=False,
            )
            self.assertEqual(saved.status_code, 302)

            portal_store.reset_for_tests(third)
            os.environ["PORTAL_STORAGE"] = "blob"
            portal_store._HYDRATED = False
            portal_store.refresh_from_blob()
            portal_auth.seed_accounts()
            signed = self._login(NEW_PASSWORD)
            self.assertEqual(signed.status_code, 302)
            self.assertTrue(signed.headers.get("Location", "").endswith("/portal/admin"))
            self.client.post("/portal/logout")
            stale = self._login("admin-test-password")
            self.assertIn("error=1", stale.headers.get("Location", ""))

    def test_reset_request_does_not_email_when_token_cannot_be_saved(self):
        fake = FakeResend()

        def fail_put(pathname, payload, content_type):
            raise portal_store.PortalPersistError("HTTP 400: bad_request: Invalid pathname")

        with patch.object(portal_store, "blob_enabled", return_value=True), patch.object(
            portal_store, "_blob_put", side_effect=fail_put
        ), patch.object(portal_store, "_blob_get", return_value=None), patch.dict(
            os.environ, {"RESEND_API_KEY": "re_test_key", "PORTAL_STORAGE": "blob"}
        ), patch("portal_mail.requests.post", fake):
            portal_store._HYDRATED = False
            response = self._request_reset()
        html = response.get_data(as_text=True)
        self.assertIn(portal_reset.PERSIST_FAILED_MESSAGE, html)
        self.assertNotIn(portal_reset.GENERIC_REQUEST_MESSAGE, html)
        self.assertEqual(fake.calls, [])

    def test_password_reset_does_not_claim_success_when_save_fails(self):
        fake = FakeResend()
        blobs: dict[str, bytes] = {}

        def fake_put(pathname, payload, content_type):
            blobs[pathname] = payload

        def fake_get(pathname):
            return blobs.get(pathname)

        with patch.object(portal_store, "blob_enabled", return_value=True), patch.object(
            portal_store, "_blob_put", side_effect=fake_put
        ), patch.object(portal_store, "_blob_get", side_effect=fake_get), patch.dict(
            os.environ, {"RESEND_API_KEY": "re_test_key", "PORTAL_STORAGE": "blob"}
        ), patch("portal_mail.requests.post", fake):
            portal_store._HYDRATED = False
            portal_store.init_db()
            portal_auth.seed_accounts()
            self._request_reset()
            token = TOKEN_RE.search(fake.calls[0]["payload"]["text"]).group(1)
            opened = self.client.get(f"/portal/reset-password?token={token}", follow_redirects=False)
            self.assertEqual(opened.status_code, 302)
            form = self.client.get("/portal/reset-password")
            csrf = CSRF_RE.search(form.get_data(as_text=True)).group(1)

            def fail_put(pathname, payload, content_type):
                raise portal_store.PortalPersistError("HTTP 400: bad_request: Invalid pathname")

            with patch.object(portal_store, "_blob_put", side_effect=fail_put):
                saved = self.client.post(
                    "/portal/reset-password",
                    data={"password": NEW_PASSWORD, "confirm": NEW_PASSWORD, "csrf_token": csrf},
                    follow_redirects=False,
                )
        self.assertEqual(saved.status_code, 200)
        self.assertIn(portal_reset.PERSIST_FAILED_MESSAGE, saved.get_data(as_text=True))
        self.assertNotIn("/portal/login?reset=1", saved.headers.get("Location", ""))
