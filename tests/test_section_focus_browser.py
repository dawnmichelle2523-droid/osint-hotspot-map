"""Browser checks that country section buttons open the matching panel."""

from __future__ import annotations

import os
import unittest

BASE = os.environ.get("PORTAL_REVIEW_URL", "http://127.0.0.1:5056")


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@unittest.skipUnless(_playwright(), "Playwright is not installed")
class SectionFocusBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._pw = _playwright()().start()
        cls.browser = cls._pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls._pw.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1440, "height": 900})
        self.page.goto(BASE + "/portal/login", wait_until="networkidle")
        email = os.environ.get("PORTAL_REVIEW_EMAIL")
        password = os.environ.get("PORTAL_REVIEW_PASSWORD")
        if not email or not password:
            self.skipTest("Review sign-in is not configured")
        self.page.fill("#email", email)
        self.page.fill("#password", password)
        self.page.click("button[type=submit]")
        self.page.wait_for_load_state("networkidle")

    def tearDown(self):
        self.page.close()

    def _visible(self, selector):
        return self.page.evaluate(
            """(sel) => {
              const node = document.querySelector(sel);
              if (!node) return false;
              const style = getComputedStyle(node);
              return style.display !== "none" && node.getClientRects().length > 0;
            }""",
            selector,
        )

    def _assert_active(self, tab):
        button = self.page.locator('#section-rings [data-section-tab="{}"]'.format(tab))
        self.assertIn("is-active", button.get_attribute("class") or "")

    def test_admin_section_buttons_open_the_matching_panel(self):
        targets = {
            "flash": "#flash-pin",
            "vitals": "#section-vitals",
            "map": "#ops-map",
            "journey": "#journey-site-card",
            "headlines": "#headline-list",
            "triggers": "#trigger-list",
            "air": "#air-list",
        }
        for area in ("syria", "sudan"):
            self.page.goto(BASE + "/admin/ops#" + area, wait_until="networkidle")
            self.page.wait_for_selector("#section-rings [data-section-tab]")
            for tab, selector in targets.items():
                self.page.locator('#section-rings [data-section-tab="{}"]'.format(tab)).click()
                self._assert_active(tab)
                self.assertTrue(self._visible(selector), area + " " + tab)
                if tab == "flash":
                    self.assertIn("No active flash alerts", self.page.locator("#flash-pin").inner_text())
                if tab != "map":
                    self.assertFalse(self._visible("#ops-map"), area + " map hidden for " + tab)

    def test_operations_section_buttons_open_the_matching_panel(self):
        targets = {
            "flash": "#flash-pin",
            "vitals": "#section-vitals",
            "map": "#section-map",
            "journey": "#journey-form",
            "aviation": "#operational-feeds",
            "reports": "#country-reports-inline",
        }
        for area in ("syria", "sudan"):
            self.page.goto(BASE + "/operations?area=" + area, wait_until="networkidle")
            self.page.wait_for_selector("#country-screen:not([hidden])")
            for tab, selector in targets.items():
                self.page.locator('#section-rings [data-section-tab="{}"]'.format(tab)).click()
                self._assert_active(tab)
                self.assertTrue(self._visible(selector), area + " " + tab)
                if tab == "flash":
                    self.assertIn("No active flash alerts", self.page.locator("#flash-pin").inner_text())


if __name__ == "__main__":
    unittest.main()
