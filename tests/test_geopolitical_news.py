"""Site-wide Geopolitical News stays signed-in, sourced, and uninvented."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path

os.environ["DISABLE_BACKGROUND"] = "1"
os.environ["DISABLE_HISTORICAL_SYNC"] = "1"
os.environ["SESSION_SECRET"] = "portal-test-session-secret"
os.environ["PORTAL_API_KEY"] = "portal-test-api-key"
os.environ["PORTAL_ADMIN_EMAIL"] = "dawn@example.test"
os.environ["PORTAL_ADMIN_PASSWORD"] = "admin-test-password"
os.environ["PORTAL_DEMO_EMAIL"] = "client@example.test"
os.environ["PORTAL_DEMO_PASSWORD"] = "client-test-password"
os.environ["PORTAL_STORAGE"] = "local"
for _name in ("PREVIEW_PASSWORD", "PREVIEW_USER", "BASIC_AUTH_PASSWORD", "BASIC_AUTH_USERNAME", "RESEND_API_KEY", "ALLOW_INDEXING"):
    os.environ.pop(_name, None)

from unittest.mock import patch

import app as app_module
import geopolitical_news
import news_stream
import portal_auth
import portal_store

MINIMAL_PDF = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
API_HEADERS = {"Authorization": "Bearer portal-test-api-key"}
EMERALD = {"Host": "emerald-georisk.com"}


class GeopoliticalNewsTests(unittest.TestCase):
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
        with news_stream._lock:
            news_stream._memory["items"] = []
            news_stream._memory["at"] = 0.0

    def _login(self, host=None):
        return self.client.post(
            "/portal/login",
            data={
                "email": "dawn@example.test",
                "password": "admin-test-password",
                "tenant": "emerald",
                "next": "/geopolitical-news",
            },
            headers=host or {},
            follow_redirects=False,
        )

    def test_region_mapping_and_filters(self):
        self.assertEqual(geopolitical_news.region_for("Iraq"), "Middle East")
        self.assertEqual(geopolitical_news.region_for("Kenya"), "Africa")
        self.assertEqual(geopolitical_news.region_for("Ukraine"), "Europe and Russia/Ukraine")
        self.assertEqual(geopolitical_news.region_for("Japan"), "Asia-Pacific")
        self.assertEqual(geopolitical_news.region_for("Brazil"), "Americas")
        self.assertEqual(geopolitical_news.normalize_region_filter("asia pacific"), "Asia-Pacific")
        self.assertFalse(geopolitical_news._is_geopolitical("Wembanyama makes San Antonio Spurs history"))
        self.assertTrue(geopolitical_news._is_geopolitical("Taiwan's Lai calls for peace with China"))

    def test_signed_out_visitors_are_sent_to_sign_in(self):
        emerald = self.client.get("/geopolitical-news", headers=EMERALD, follow_redirects=False)
        self.assertEqual(emerald.status_code, 302)
        self.assertIn("/portal/login", emerald.headers.get("Location", ""))
        self.assertIn("next=/geopolitical-news", emerald.headers.get("Location", ""))
        georisk = self.client.get("/geopolitical-news", follow_redirects=False)
        self.assertEqual(georisk.status_code, 302)
        self.assertIn("/portal/login", georisk.headers.get("Location", ""))
        api = self.client.get("/geopolitical-news/api/headlines", headers=EMERALD)
        self.assertEqual(api.status_code, 401)

    def test_empty_feed_and_empty_library(self):
        self._login(EMERALD)
        page = self.client.get("/geopolitical-news", headers=EMERALD)
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('data-site="emerald"', html)
        self.assertIn("esg-logo-light.png", html)
        self.assertIn("Powered by", html)
        self.assertIn("emerald-georiskglobal-light.webp", html)
        self.assertIn("Geopolitical News Reports", html)
        self.assertIn('name="robots" content="noindex, nofollow"', html)
        self.assertEqual(page.headers.get("X-Robots-Tag"), "noindex, nofollow, noarchive")
        self.assertNotIn(":", html.split("<h1>", 1)[1].split("</h1>", 1)[0])
        with patch.object(geopolitical_news, "_live_items", return_value=[]), patch.object(geopolitical_news, "_news_items", return_value=[]):
            feed = self.client.get("/geopolitical-news/api/headlines", headers=EMERALD).get_json()
        self.assertTrue(feed["ok"])
        self.assertEqual(feed["items"], [])
        self.assertTrue(feed["empty"])
        reports = self.client.get("/geopolitical-news/api/reports?type=daily", headers=EMERALD).get_json()
        self.assertEqual(reports["documents"], [])
        self.assertTrue(reports["empty"])

    def test_headlines_keep_source_time_and_link(self):
        with news_stream._lock:
            news_stream._memory["items"] = [
                {
                    "title": "Example cabinet meets in Baghdad",
                    "source_name": "BBC World",
                    "source": "https://example.test/baghdad",
                    "timestamp": "2027-01-01T08:15:00Z",
                    "country": "Iraq",
                    "region": "Middle East",
                },
                {
                    "title": "Example talks open in Nairobi",
                    "source_name": "DW World",
                    "source": "https://example.test/nairobi",
                    "timestamp": "2027-01-01T07:00:00Z",
                    "country": "Kenya",
                    "region": "Africa",
                },
            ]
            news_stream._memory["at"] = 1.0
        self._login(EMERALD)
        with patch.object(geopolitical_news, "_live_items", return_value=[]):
            middle_east = self.client.get(
                "/geopolitical-news/api/headlines?region=Middle%20East",
                headers=EMERALD,
            ).get_json()
            kenya = self.client.get(
                "/geopolitical-news/api/headlines?country=Kenya",
                headers=EMERALD,
            ).get_json()
        self.assertEqual(len(middle_east["items"]), 1)
        item = middle_east["items"][0]
        self.assertEqual(item["title"], "Example cabinet meets in Baghdad")
        self.assertEqual(item["source_name"], "BBC World")
        self.assertEqual(item["url"], "https://example.test/baghdad")
        self.assertIn("UK", item["time_uk"])
        self.assertEqual([row["country"] for row in kenya["items"]], ["Kenya"])

    def test_filed_report_lists_filename_and_date(self):
        uploaded = self.client.post(
            "/api/v1/library",
            data={
                "tenant": "emerald",
                "title": "Example geopolitical daily",
                "region": "Geopolitical News",
                "doc_type": "daily",
                "document_date": "2026-12-30",
                "filename": "geopolitical-daily-2026-12-30.pdf",
                "file": (io.BytesIO(MINIMAL_PDF), "geopolitical-daily-2026-12-30.pdf"),
            },
            headers=API_HEADERS,
        )
        self.assertEqual(uploaded.status_code, 201, uploaded.get_data(as_text=True))
        self._login(EMERALD)
        listing = self.client.get(
            "/geopolitical-news/api/reports?type=daily&month=2026-12",
            headers=EMERALD,
        ).get_json()
        self.assertEqual(len(listing["documents"]), 1)
        document = listing["documents"][0]
        self.assertEqual(document["filename"], "geopolitical-daily-2026-12-30.pdf")
        self.assertEqual(document["document_date"], "2026-12-30")
        opened = self.client.get(document["open_path"], headers=EMERALD)
        self.assertEqual(opened.status_code, 200)
        self.assertTrue(opened.data.startswith(b"%PDF"))
        other_month = self.client.get(
            "/geopolitical-news/api/reports?type=daily&month=2026-11",
            headers=EMERALD,
        ).get_json()
        self.assertEqual(other_month["documents"], [])

    def test_both_sites_link_the_section_and_public_page_does_not(self):
        self._login(EMERALD)
        operations = self.client.get("/operations", headers=EMERALD)
        self.assertIn('href="/geopolitical-news"', operations.get_data(as_text=True))
        kenya = self.client.get("/kenya", headers=EMERALD)
        self.assertEqual(kenya.status_code, 200)
        self.assertIn('href="/geopolitical-news"', kenya.get_data(as_text=True))
        public = self.client.get("/", headers=EMERALD)
        self.assertEqual(public.status_code, 200)
        self.assertNotIn("/geopolitical-news", public.get_data(as_text=True))
        self.client.get("/portal/logout", headers=EMERALD)
        georisk_login = self._login()
        self.assertEqual(georisk_login.status_code, 302)
        page = self.client.get("/geopolitical-news")
        html = page.get_data(as_text=True)
        self.assertIn('data-site="georisk"', html)
        self.assertIn("/static/logo.png", html)
        self.assertIn("Geopolitical News", html)
        home = self.client.get("/map")
        self.assertIn('href="/geopolitical-news"', home.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
