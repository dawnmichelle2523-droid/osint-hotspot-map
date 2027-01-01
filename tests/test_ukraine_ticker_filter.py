import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

os.environ["DISABLE_BACKGROUND"] = "1"
os.environ["DISABLE_HISTORICAL_SYNC"] = "1"
os.environ["SESSION_SECRET"] = "portal-test-session-secret"
os.environ["PORTAL_API_KEY"] = "portal-test-api-key"
os.environ["PORTAL_ADMIN_EMAIL"] = "dawn@example.test"
os.environ["PORTAL_ADMIN_PASSWORD"] = "admin-test-password"
os.environ["PORTAL_STORAGE"] = "local"

import feed_quality
import global_feeds
import portal_ops_room


INCIWEB_DESCRIPTION = (
    "Prescribed Fire. State: Michigan. County Line 10, South of Valley Road, "
    "between Odessa and Mt. Pindus Roads."
)


class UkraineTickerFilterTests(unittest.TestCase):
    def test_inciweb_michigan_odessa_stays_in_the_united_states(self):
        placed = feed_quality.geolocate(
            "MIHMF 202627 Huron Manistee NF FallWinter Pile Burning",
            INCIWEB_DESCRIPTION,
            "United States",
            salt="inciweb-michigan",
        )
        self.assertEqual(placed["country"], "United States")
        self.assertNotEqual(placed["area"], "Odesa")
        self.assertLess(placed["lng"], 0)

        bare = feed_quality.geolocate(
            "Prescribed fire near Odessa and Mt. Pindus Roads, Michigan",
            "",
            "",
            salt="michigan-bare",
        )
        self.assertEqual(bare["country"], "United States")

        ukraine = feed_quality.geolocate("Clash reported in Odessa", "", "Ukraine", salt="odesa")
        self.assertEqual(ukraine["country"], "Ukraine")
        self.assertEqual(ukraine["area"], "Odesa")

    def test_fcdo_items_use_fcdo_wording_without_level_numbers(self):
        wording = global_feeds.uk_fcdo_wording(["avoid_all_travel_to_parts"])
        self.assertEqual(wording, "advises against all travel to parts of the country")
        self.assertNotIn("Level", wording)

        payload = {
            "description": "FCDO travel advice for Ukraine. Includes safety and security.",
            "public_updated_at": "2026-12-30T12:00:00Z",
            "web_url": "https://www.gov.uk/foreign-travel-advice/ukraine",
            "details": {
                "country": {"name": "Ukraine"},
                "alert_status": ["avoid_all_travel_to_parts"],
            },
        }
        feed = {"id": "uk-fcdo-atom", "name": "UK FCDO Travel Advice", "region": "Global", "category": "Travel Advisory", "url": "https://www.gov.uk/foreign-travel-advice.atom"}
        with patch("global_feeds._get", return_value=__import__("json").dumps(payload).encode()), patch(
            "global_feeds.UK_WATCH", ("ukraine",)
        ):
            events = global_feeds._uk_watched(feed)
        self.assertEqual(len(events), 1)
        title = events[0]["title"]
        self.assertIn("FCDO", title)
        self.assertIn("advises against all travel to parts of the country", title)
        self.assertNotIn("Level 3", title)
        self.assertNotIn("Level 4", title)
        self.assertNotIn("Level", events[0]["summary"])

    def test_room_ticker_rejects_outside_duplicate_and_stale_live_items(self):
        recent = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        stale = (datetime.now(timezone.utc) - timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
        desk_title = "Desk travel note for Ukraine"
        current = portal_ops_room.merge_content(
            None,
            {
                "mode": "merge",
                "areas": {
                    "ukraine": {
                        "rating": "EXTREME",
                        "tickers": {
                            "travel": {
                                "status": "Updated",
                                "items": [{"title": desk_title, "summary": "Filed by the desk", "source_name": "Desk"}],
                            }
                        },
                    }
                },
            },
        )
        live = {
            "ok": True,
            "events": [],
            "operational": [
                {
                    "title": "Wildfire near Odessa and Mt. Pindus Roads, Michigan",
                    "summary": INCIWEB_DESCRIPTION,
                    "country": "Ukraine",
                    "place": "Odesa",
                    "areas": ["ukraine"],
                    "category": "Natural Disaster",
                    "section": "disasters",
                    "lat": 44.3,
                    "lng": -85.6,
                    "timestamp": recent,
                    "source_name": "InciWeb Wildfires",
                    "source_url": "https://example.test/inciweb",
                },
                {
                    "title": desk_title,
                    "summary": "Same desk line from the live feed",
                    "country": "Ukraine",
                    "areas": ["ukraine"],
                    "category": "Travel Advisory",
                    "section": "travel",
                    "lat": 50.45,
                    "lng": 30.52,
                    "timestamp": recent,
                    "source_name": "Live report",
                    "source_url": "https://example.test/duplicate",
                },
                {
                    "title": "Old Ukraine travel advice",
                    "summary": "FCDO travel advice for Ukraine",
                    "country": "Ukraine",
                    "areas": ["ukraine"],
                    "category": "Travel Advisory",
                    "section": "travel",
                    "lat": 50.45,
                    "lng": 30.52,
                    "timestamp": stale,
                    "source_name": "UK FCDO Travel Advice",
                    "source_url": "https://example.test/fcdo",
                },
                {
                    "title": "Weather warning for heavy rain in Kyiv",
                    "summary": "A weather warning for heavy rain was issued for Kyiv.",
                    "country": "Ukraine",
                    "areas": ["ukraine"],
                    "category": "Weather",
                    "section": "weather",
                    "lat": 50.45,
                    "lng": 30.52,
                    "timestamp": recent,
                    "source_name": "Live report",
                    "source_url": "https://example.test/kyiv",
                },
            ],
            "last_polled_at": recent,
        }
        with tempfile.TemporaryDirectory() as folder:
            import portal_store
            portal_store.reset_for_tests(Path(folder))
            portal_store.save_ops_room_content("emerald", current)
            with patch("portal_ops.stored_live_reported_events", return_value=live):
                payload = portal_ops_room.room_payload("emerald")
        tickers = payload["area_data"]["ukraine"]["tickers"]
        disaster_titles = [item["title"] for item in tickers["disasters"]["items"]]
        travel_titles = [item["title"] for item in tickers["travel"]["items"]]
        weather_titles = [item["title"] for item in tickers["weather"]["items"]]
        self.assertNotIn("Wildfire near Odessa and Mt. Pindus Roads, Michigan", disaster_titles)
        self.assertEqual(travel_titles.count(desk_title), 1)
        self.assertNotIn("Old Ukraine travel advice", travel_titles)
        self.assertIn("Weather warning for heavy rain in Kyiv", weather_titles)


if __name__ == "__main__":
    unittest.main()
