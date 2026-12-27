"""Private Vercel Blob persistence for the portal SQLite snapshot."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

os.environ["DISABLE_BACKGROUND"] = "1"
os.environ["DISABLE_HISTORICAL_SYNC"] = "1"
os.environ["SESSION_SECRET"] = "portal-test-session-secret"
os.environ["PORTAL_API_KEY"] = "portal-test-api-key"
os.environ["PORTAL_ADMIN_EMAIL"] = "dawn@example.test"
os.environ["PORTAL_ADMIN_PASSWORD"] = "admin-test-password"
os.environ["PORTAL_STORAGE"] = "local"
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY"):
    os.environ.pop(_name, None)

import portal_auth
import portal_store

BLOB_TOKEN = "vercel_blob_rw_HAsqC8nFI7mwE3w0_testsecretvalue"
STORE_ID = "HAsqC8nFI7mwE3w0"


class FakeResponse:
    def __init__(self, status_code: int, payload: bytes | dict | None = None, reason: str = ""):
        self.status_code = status_code
        self.reason = reason
        self.ok = 200 <= status_code < 300
        if isinstance(payload, dict):
            self._json = payload
            self.content = json.dumps(payload).encode("utf-8")
            self.text = self.content.decode("utf-8")
        elif isinstance(payload, bytes):
            self._json = None
            self.content = payload
            self.text = payload.decode("utf-8", errors="replace")
        else:
            self._json = None
            self.content = b""
            self.text = ""

    def json(self):
        if self._json is None:
            raise ValueError("No JSON object could be decoded")
        return self._json


class FakeBlobApi:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.put_calls: list[dict] = []
        self.get_calls: list[dict] = []
        self.fail_put: FakeResponse | None = None

    def put(self, url, headers=None, data=None, timeout=None):
        self.put_calls.append({"url": url, "headers": dict(headers or {}), "data": data})
        if self.fail_put is not None:
            return self.fail_put
        parsed = urlparse(url)
        pathname = parse_qs(parsed.query).get("pathname", [""])[0]
        if parsed.netloc != "vercel.com" or parsed.path.rstrip("/") != "/api/blob" or not pathname:
            return FakeResponse(400, {"error": {"code": "bad_request", "message": "Invalid pathname"}})
        self.objects[pathname] = data or b""
        return FakeResponse(
            200,
            {
                "url": f"https://{STORE_ID.lower()}.private.blob.vercel-storage.com/{pathname}",
                "pathname": pathname,
            },
        )

    def get(self, url, headers=None, timeout=None, params=None):
        self.get_calls.append({"url": url, "headers": dict(headers or {}), "params": dict(params or {})})
        parsed = urlparse(url)
        if parsed.netloc == "vercel.com" and parsed.path == "/api/blob":
            prefix = (params or {}).get("prefix") or parse_qs(parsed.query).get("prefix", [""])[0]
            blobs = [
                {
                    "pathname": pathname,
                    "url": f"https://{STORE_ID.lower()}.private.blob.vercel-storage.com/{pathname}",
                }
                for pathname in self.objects
                if pathname.startswith(prefix)
            ]
            return FakeResponse(200, {"blobs": blobs, "hasMore": False})
        pathname = parsed.path.lstrip("/")
        if pathname not in self.objects:
            return FakeResponse(404, {"error": {"code": "not_found", "message": "Not Found"}})
        return FakeResponse(200, self.objects[pathname])


class PortalBlobStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmpdir.name)
        portal_store.reset_for_tests(self.folder)
        self.api = FakeBlobApi()
        self.env = {
            "PORTAL_STORAGE": "blob",
            "BLOB_READ_WRITE_TOKEN": BLOB_TOKEN,
            "BLOB_STORE_ID": f"store_{STORE_ID}",
            "PORTAL_BLOB_ACCESS": "private",
            "PORTAL_DATA_DIR": str(self.folder),
        }

    def tearDown(self):
        self._tmpdir.cleanup()
        os.environ["PORTAL_STORAGE"] = "local"
        os.environ.pop("BLOB_READ_WRITE_TOKEN", None)
        os.environ.pop("BLOB_STORE_ID", None)
        os.environ.pop("PORTAL_BLOB_SNAPSHOT_PATH", None)

    def _enable_blob(self, **overrides):
        env = dict(self.env)
        env.update(overrides)
        return patch.dict(os.environ, env, clear=False)

    def test_put_uses_current_blob_api_and_private_headers(self):
        with self._enable_blob(), patch("portal_store.requests.put", self.api.put), patch(
            "portal_store.requests.get", self.api.get
        ):
            portal_store._HYDRATED = False
            portal_store.init_db()
            portal_store.create_user(
                tenant="emerald",
                email="dawn@example.test",
                password_hash="hash",
                role="admin",
            )
        self.assertTrue(self.api.put_calls)
        put = self.api.put_calls[-1]
        parsed = urlparse(put["url"])
        self.assertEqual(parsed.scheme, "https")
        self.assertEqual(parsed.netloc, "vercel.com")
        self.assertEqual(parsed.path.rstrip("/"), "/api/blob")
        self.assertEqual(parse_qs(parsed.query).get("pathname"), ["portal/portal.db"])
        self.assertNotIn("blob.vercel-storage.com/portal", put["url"])
        headers = put["headers"]
        self.assertEqual(headers["x-api-version"], "13")
        self.assertEqual(headers["x-vercel-blob-access"], "private")
        self.assertEqual(headers["x-vercel-blob-store-id"], STORE_ID)
        self.assertEqual(headers["x-allow-overwrite"], "1")
        self.assertEqual(headers["authorization"], f"Bearer {BLOB_TOKEN}")
        self.assertIn("portal/portal.db", self.api.objects)

    def test_private_download_uses_store_host_and_bypasses_cache(self):
        snapshot = b"sqlite-snapshot"
        self.api.objects["portal/portal.db"] = snapshot
        with self._enable_blob(), patch("portal_store.requests.put", self.api.put), patch(
            "portal_store.requests.get", self.api.get
        ):
            payload = portal_store._blob_get("portal/portal.db")
        self.assertEqual(payload, snapshot)
        get = self.api.get_calls[0]
        parsed = urlparse(get["url"])
        self.assertEqual(parsed.netloc, f"{STORE_ID}.private.blob.vercel-storage.com")
        self.assertEqual(parsed.path, "/portal/portal.db")
        self.assertEqual(parse_qs(parsed.query).get("cache"), ["0"])
        self.assertEqual(get["headers"]["authorization"], f"Bearer {BLOB_TOKEN}")

    def test_failed_put_logs_status_and_blob_error_without_secrets(self):
        self.api.fail_put = FakeResponse(
            400,
            {"error": {"code": "bad_request", "message": "Invalid pathname"}},
        )
        log = io.StringIO()
        with self._enable_blob(), patch("portal_store.requests.put", self.api.put), patch(
            "portal_store.requests.get", self.api.get
        ), redirect_stdout(log):
            portal_store._HYDRATED = False
            portal_store.init_db()
            saved = portal_store.persist_snapshot()
        self.assertFalse(saved)
        output = log.getvalue()
        self.assertIn("Portal Blob snapshot was not saved", output)
        self.assertIn("HTTP 400", output)
        self.assertIn("bad_request", output)
        self.assertIn("Invalid pathname", output)
        self.assertNotIn(BLOB_TOKEN, output)
        self.assertNotIn("testsecretvalue", output)

    def test_required_persist_raises_when_blob_save_fails(self):
        self.api.fail_put = FakeResponse(
            403,
            {"error": {"code": "forbidden", "message": "Access denied"}},
        )
        with self._enable_blob(), patch("portal_store.requests.put", self.api.put), patch(
            "portal_store.requests.get", self.api.get
        ):
            portal_store._HYDRATED = False
            portal_store.init_db()
            with self.assertRaises(portal_store.PortalPersistError) as raised:
                portal_store.persist_snapshot(required=True)
        self.assertIn("HTTP 403", str(raised.exception))
        self.assertIn("forbidden", str(raised.exception))
        self.assertNotIn(BLOB_TOKEN, str(raised.exception))

    def test_unchanged_snapshot_is_not_uploaded_again(self):
        with self._enable_blob(), patch("portal_store.requests.put", self.api.put), patch(
            "portal_store.requests.get", self.api.get
        ):
            portal_store._HYDRATED = False
            portal_store.init_db()
            portal_auth.seed_accounts()
            first_puts = len(self.api.put_calls)
            self.assertGreaterEqual(first_puts, 1)
            portal_store.persist_snapshot()
            portal_auth.seed_accounts()
            portal_store.persist_snapshot()
        self.assertEqual(len(self.api.put_calls), first_puts)

    def test_cold_start_hydrate_does_not_rewrite_unchanged_snapshot(self):
        with self._enable_blob(), patch("portal_store.requests.put", self.api.put), patch(
            "portal_store.requests.get", self.api.get
        ):
            portal_store._HYDRATED = False
            portal_store.init_db()
            portal_auth.seed_accounts()
            first_puts = len(self.api.put_calls)
            snapshot = self.api.objects["portal/portal.db"]

            second = Path(tempfile.mkdtemp())
            os.environ["PORTAL_DATA_DIR"] = str(second)
            portal_store._HYDRATED = False
            portal_store._LAST_SNAPSHOT_HASH = ""
            portal_store.init_db()
            portal_auth.seed_accounts()
            hydrated = portal_store.get_admin_by_email("dawn@example.test")
        self.assertIsNotNone(hydrated)
        self.assertEqual(self.api.objects["portal/portal.db"], snapshot)
        self.assertEqual(len(self.api.put_calls), first_puts)

    def test_snapshot_path_can_be_configured_per_project(self):
        with self._enable_blob(PORTAL_BLOB_SNAPSHOT_PATH="portal/osint-hotspot-map/portal.db"), patch(
            "portal_store.requests.put", self.api.put
        ), patch("portal_store.requests.get", self.api.get):
            portal_store._HYDRATED = False
            portal_store.init_db()
            portal_store.create_user(
                tenant="emerald",
                email="ops@example.test",
                password_hash="hash",
                role="admin",
            )
            portal_store.save_pdf("report1", b"%PDF-1.1\n%%EOF\n")
        self.assertIn("portal/osint-hotspot-map/portal.db", self.api.objects)
        self.assertIn("portal/osint-hotspot-map/pdfs/report1.pdf", self.api.objects)
        self.assertNotIn("portal/portal.db", self.api.objects)
        put_paths = [parse_qs(urlparse(call["url"]).query).get("pathname", [""])[0] for call in self.api.put_calls]
        self.assertIn("portal/osint-hotspot-map/portal.db", put_paths)

    def test_password_and_reset_token_fail_when_snapshot_cannot_be_saved(self):
        with self._enable_blob(), patch("portal_store.requests.put", self.api.put), patch(
            "portal_store.requests.get", self.api.get
        ):
            portal_store._HYDRATED = False
            portal_store.init_db()
            user = portal_store.create_user(
                tenant="emerald",
                email="dawn@example.test",
                password_hash="old-hash",
                role="admin",
            )
            self.api.fail_put = FakeResponse(
                400,
                {"error": {"code": "bad_request", "message": "Invalid pathname"}},
            )
            with self.assertRaises(portal_store.PortalPersistError):
                portal_store.set_user_password(user["id"], "new-hash")
            with self.assertRaises(portal_store.PortalPersistError):
                portal_store.create_password_reset_token(
                    user_id=user["id"],
                    token_hash="abc",
                    expires_at="2099-01-01T00:00:00Z",
                )


if __name__ == "__main__":
    unittest.main()
