"""
Unit Tests for Stay Manager Service & API
Verifies business workplace resolution, nearby stays discovery, commute routing,
productivity schedule generation, multi-criteria scoring, tier filtering, and trip saving.
"""

import unittest
from app import create_app
from backend.services.stay_manager import (
    build_work_stay_package,
    save_work_trip_to_database,
    get_all_work_hubs,
    score_business_stay,
    WORK_HUBS_CATALOG
)


class StayManagerUnitTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_curated_hub_package(self):
        """Verify Manyata Tech Park curated package returns stays, routes, and schedule."""
        pkg = build_work_stay_package("Manyata Tech Park, Bengaluru", tier="smart_corporate", num_days=3)
        self.assertTrue(pkg["success"])
        self.assertIn("Manyata", pkg["work_hub"]["name"])
        self.assertGreaterEqual(len(pkg["stays"]), 1)
        
        # Verify stay structure
        stay = pkg["stays"][0]
        self.assertIn("name", stay)
        self.assertIn("distance_km", stay)
        self.assertIn("price_per_night", stay)
        self.assertIn("amenities", stay)
        self.assertIn("booking_links", stay)
        self.assertIn("composite_score", stay)

        # Verify commute structure
        commute = pkg["commute"]
        self.assertIn("distance_km", commute)
        self.assertIn("normal_commute_mins", commute)
        self.assertIn("modes", commute)
        self.assertIn("cab", commute["modes"])
        self.assertIn("metro", commute["modes"])

        # Verify schedule structure
        schedule = pkg["schedule"]
        self.assertEqual(len(schedule), 3)
        self.assertIn("items", schedule[0])

    def test_arbitrary_destination_fallback(self):
        """Verify arbitrary city/workplace falls back gracefully without crashing."""
        pkg = build_work_stay_package("Infosys Mysore Campus", tier="executive_business", num_days=2)
        self.assertTrue(pkg["success"])
        self.assertGreaterEqual(len(pkg["stays"]), 1)
        self.assertIsNotNone(pkg["commute"]["distance_km"])

    def test_save_work_trip_to_database(self):
        """Verify saving work trip to database persists valid trip row."""
        with self.app.app_context():
            pkg = build_work_stay_package("BKC Mumbai", tier="smart_corporate", num_days=2)
            trip_id = save_work_trip_to_database(1, pkg)
            self.assertIsInstance(trip_id, int)
            self.assertGreater(trip_id, 0)

    def test_api_search_endpoint_post(self):
        """Verify POST /api/stay-manager/search returns 200 with valid payload."""
        res = self.client.post("/api/stay-manager/search", json={
            "work_location": "HITEC City, Hyderabad",
            "num_days": 2,
            "tier": "smart_corporate"
        })
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertIn("HITEC", data.get("package", {}).get("work_hub", {}).get("name", ""))

    def test_api_search_endpoint_get(self):
        """Verify GET /api/stay-manager/search accepts query parameters and returns 200."""
        res = self.client.get("/api/stay-manager/search?work_location=DLF+Cyber+City&tier=budget_professional&num_days=2")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertIn("Cyber", data.get("package", {}).get("work_hub", {}).get("name", ""))

    def test_api_hubs_catalog_endpoint(self):
        """Verify /api/stay-manager/hubs returns curated tech park catalog."""
        res = self.client.get("/api/stay-manager/hubs")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertGreaterEqual(len(data.get("hubs", [])), 7)
        first_hub = data["hubs"][0]
        self.assertIn("name", first_hub)
        self.assertIn("city", first_hub)
        self.assertIn("nearest_metro", first_hub)

    def test_api_commute_endpoint(self):
        """Verify /api/stay-manager/commute computes multimodal commute."""
        res = self.client.post("/api/stay-manager/commute", json={
            "work_location": "Manyata Tech Park, Bengaluru",
            "stay_name": "Courtyard Marriott",
            "stay_lat": 13.045,
            "stay_lon": 77.625
        })
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertIn("commute", data)
        self.assertIn("cab", data["commute"]["modes"])
        self.assertIn("metro", data["commute"]["modes"])

    def test_api_schedule_endpoint(self):
        """Verify /api/stay-manager/schedule generates productivity timeline."""
        res = self.client.get("/api/stay-manager/schedule?work_location=Whitefield+ITPL&num_days=2")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("success"))
        self.assertEqual(len(data.get("schedule", [])), 2)

    def test_api_save_and_trips_endpoints(self):
        """Verify saving a trip and retrieving it via /api/stay-manager/trips."""
        pkg = build_work_stay_package("BKC Bandra Kurla Complex, Mumbai", tier="executive_business", num_days=2)
        save_res = self.client.post("/api/stay-manager/save", json={"package": pkg})
        self.assertEqual(save_res.status_code, 200)
        save_data = save_res.get_json()
        self.assertTrue(save_data.get("success"))
        self.assertIn("trip_id", save_data)

        # Retrieve saved trips
        trips_res = self.client.get("/api/stay-manager/trips")
        self.assertEqual(trips_res.status_code, 200)
        trips_data = trips_res.get_json()
        self.assertTrue(trips_data.get("success"))
        self.assertIsInstance(trips_data.get("trips"), list)

    def test_dedicated_stay_manager_view(self):
        """Verify GET /stay-manager renders 200 with project font styling and empty default input."""
        res = self.client.get("/stay-manager")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("Stay Manager", html)
        self.assertIn("smWorkLocation", html)
        self.assertIn("Plus Jakarta Sans", html)
        self.assertNotIn('value="Manyata Tech Park, Bengaluru"', html)

    def test_non_metropolitan_city_excludes_metro_option(self):
        """Verify non-metro cities do not receive a Metro commute option, while metro cities do."""
        pkg_non_metro = build_work_stay_package("Infosys Mysore Campus", tier="smart_corporate", num_days=2)
        self.assertFalse(pkg_non_metro["work_hub"]["has_metro"])
        self.assertIsNone(pkg_non_metro["work_hub"]["nearest_metro"])
        self.assertFalse(pkg_non_metro["commute"]["has_metro"])
        self.assertNotIn("metro", pkg_non_metro["commute"]["modes"])
        self.assertIn("cab", pkg_non_metro["commute"]["modes"])
        self.assertIn("auto", pkg_non_metro["commute"]["modes"])
        self.assertIn("walking", pkg_non_metro["commute"]["modes"])

        pkg_metro = build_work_stay_package("Manyata Tech Park, Bengaluru", tier="smart_corporate", num_days=2)
        self.assertTrue(pkg_metro["work_hub"]["has_metro"])
        self.assertTrue(pkg_metro["commute"]["has_metro"])
        self.assertIn("metro", pkg_metro["commute"]["modes"])

    def test_empty_work_location_rejected_instead_of_defaulting(self):
        """Verify /api/stay-manager/search requires user-provided location."""
        res = self.client.post("/api/stay-manager/search", json={"work_location": ""})
        self.assertEqual(res.status_code, 400)
        data = res.get_json()
        self.assertFalse(data.get("success"))

    def test_tier_filtering_ranks_matching_stays_first(self):
        """Verify selecting budget_professional puts budget options at the top."""
        pkg_budget = build_work_stay_package("Manyata Tech Park, Bengaluru", tier="budget_professional")
        first_budget = pkg_budget["stays"][0]
        self.assertIn("Budget", first_budget["tier"])
        self.assertLess(first_budget["price_per_night"], 2500)

        pkg_exec = build_work_stay_package("Manyata Tech Park, Bengaluru", tier="executive_business")
        first_exec = pkg_exec["stays"][0]
        self.assertIn("Executive", first_exec["tier"])
        self.assertGreaterEqual(first_exec["price_per_night"], 5000)

    def test_section_4_3_multi_criteria_scoring(self):
        """Verify Section 4.3 scoring function scores stay between 1.0 and 10.0."""
        dummy_stay = {
            "distance_km": 0.5,
            "star_rating": 4.8,
            "safety_score": 9.8,
            "amenities": ["High-Speed Wi-Fi (250 Mbps)", "Ergonomic Work Desk", "24/7 Power Backup", "Early Buffet Breakfast", "Soundproof Glazing"]
        }
        score = score_business_stay(dummy_stay)
        self.assertGreaterEqual(score, 8.0)
        self.assertLessEqual(score, 10.0)


if __name__ == "__main__":
    unittest.main()
