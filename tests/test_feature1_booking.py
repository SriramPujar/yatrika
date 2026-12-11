"""
Feature 1 Tests - Actionable Booking Links
Verifies:
1. build_booking_links() returns structured deep links for Hotels, Trains, and Buses.
2. Hotel links contain destination, checkin, checkout, and guests.
3. Train links contain source, destination, and date (ConfirmTkt & IRCTC).
4. Bus links contain source, destination, and date (RedBus).
5. Zero crash resilience against empty, malformed, or missing inputs.
6. Integration test on view_trip route ensuring booking buttons are rendered in HTML.
"""

import unittest
from datetime import date, timedelta
from urllib.parse import unquote

from app import create_app
from backend.services.booking.booking_service import build_booking_links
from backend.database.db import init_db
from backend.models.user import create_user
from backend.models.trip import create_trip, update_trip_itinerary


class Feature1BookingTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app("testing")
        cls.app.config["TESTING"] = True
        cls.app.config["WTF_CSRF_ENABLED"] = False
        with cls.app.app_context():
            init_db()

    def test_build_booking_links_structure(self):
        trip = {
            "destination": "Goa, India",
            "source": "Mumbai, Maharashtra",
            "start_date": "2026-11-10",
            "end_date": "2026-11-14",
            "num_days": 4,
            "num_travelers": 2
        }
        res = build_booking_links(trip)
        self.assertIn("hotels", res)
        self.assertIn("trains", res)
        self.assertIn("buses", res)
        self.assertIn("summary", res)

        # Check Hotel links (destination search without verified Booking.com hotel shows Google Hotels only)
        hotels = res["hotels"]
        providers = [h["provider"] for h in hotels]
        self.assertIn("Google Hotels", providers)
        self.assertNotIn("MakeMyTrip", providers)
        self.assertNotIn("Goibibo", providers)

        # Confirmed Booking.com hotel includes Booking.com + Google Hotels (no broken MMT)
        res_verified = build_booking_links(trip, hotel_name="Taj Fort Aguada Resort & Spa")
        v_providers = [h["provider"] for h in res_verified["hotels"]]
        self.assertIn("Booking.com", v_providers)
        self.assertIn("Google Hotels", v_providers)
        self.assertNotIn("MakeMyTrip", v_providers)
        bcom = next(h for h in res_verified["hotels"] if h["provider"] == "Booking.com")
        self.assertIn("Taj+Fort+Aguada", bcom["url"])
        self.assertIn("checkin=2026-11-10", bcom["url"])
        self.assertIn("checkout=2026-11-14", bcom["url"])
        self.assertIn("group_adults=2", bcom["url"])

        # Check Train links (ConfirmTkt & IRCTC only; duplicate MMT removed)
        trains = res["trains"]
        t_providers = [t["provider"] for t in trains]
        self.assertIn("ConfirmTkt", t_providers)
        self.assertIn("IRCTC", t_providers)
        self.assertNotIn("MakeMyTrip Trains", t_providers)

        ctkt = next(t for t in trains if t["provider"] == "ConfirmTkt")
        self.assertTrue("/from/Mumbai/to/Goa/" in ctkt["url"] or "/from/CSMT/to/MAO/" in ctkt["url"])
        self.assertIn("10-11-2026", ctkt["url"])

        # Check Bus links (RedBus only; duplicate/broken AbhiBus & MMT Bus removed)
        buses = res["buses"]
        b_providers = [b["provider"] for b in buses]
        self.assertIn("RedBus", b_providers)
        self.assertNotIn("AbhiBus", b_providers)
        self.assertNotIn("MakeMyTrip Bus", b_providers)
        rb = next(b for b in buses if b["provider"] == "RedBus")
        self.assertIn("mumbai-to-goa", rb["url"])
        self.assertTrue("10-Nov-2026" in rb["url"] or "10-11-2026" in rb["url"])

        # Check Flight & Cab filtering: no flights on short/same-airport route, no broken MMT /cabs/
        short_trip = {
            "destination": "Udupi",
            "source": "Mangalore",
            "start_date": "2026-11-10",
            "end_date": "2026-11-12",
            "num_days": 2,
            "num_travelers": 2
        }
        res_short = build_booking_links(short_trip)
        self.assertEqual(res_short["flights"], [])
        self.assertNotIn("MakeMyTrip Cabs", [c["provider"] for c in res_short["cabs"]])

        # Non-airport destination (Hampi) omits MakeMyTrip Flights and keeps Google Flights only
        hampi_flight = build_booking_links({
            "destination": "Hampi",
            "source": "Mumbai",
            "start_date": "2026-12-10",
            "end_date": "2026-12-13",
            "num_days": 3,
            "transport": "flight",
        })
        hf_providers = [f["provider"] for f in hampi_flight["flights"]]
        self.assertEqual(hf_providers, ["Google Flights"])

    def test_build_booking_links_zero_crash_on_bad_inputs(self):
        # Empty dict
        res_empty = build_booking_links({})
        self.assertIsInstance(res_empty, dict)
        self.assertTrue(len(res_empty.get("hotels", [])) > 0)
        self.assertTrue(len(res_empty.get("trains", [])) > 0)
        self.assertTrue(len(res_empty.get("buses", [])) > 0)

        # None input
        res_none = build_booking_links(None)
        self.assertIsInstance(res_none, dict)
        self.assertTrue(len(res_none.get("hotels", [])) > 0)

        # Malformed dates and negative numbers
        res_bad = build_booking_links({
            "destination": "",
            "source": "",
            "start_date": "not-a-valid-date",
            "end_date": "also-not-valid",
            "num_days": -5,
            "num_travelers": -1
        })
        self.assertIsInstance(res_bad, dict)
        self.assertTrue(len(res_bad["hotels"]) > 0)

    def test_view_trip_renders_booking_buttons(self):
        import uuid
        with self.app.app_context():
            unique_email = f"booking_{uuid.uuid4().hex[:8]}@yatrika.local"
            uid = create_user("Booking Tester", unique_email, "Pass1234!", role="user")
            trip_data = {
                "destination": "Jaipur, Rajasthan",
                "source": "Delhi",
                "start_date": "2026-12-01",
                "end_date": "2026-12-04",
                "num_days": 3,
                "num_travelers": 2,
                "budget": 30000,
                "travel_style": "cultural",
                "transport": "train"
            }
            trip_id = create_trip(uid, trip_data)
            update_trip_itinerary(
                trip_id,
                itinerary={"days": [{"day": 1, "title": "Day 1 Loop"}]},
                weather={},
                budget={"total_budget": 30000},
                hotels={"base_camp": {"name": "Jaipur Haveli", "price_per_night": 2200}}
            )

        client = self.app.test_client()
        with client.session_transaction() as sess:
            sess["user_id"] = uid
            sess["user_name"] = "Booking Tester"
            sess["user_email"] = "booking_test@yatrika.local"
            sess["user_role"] = "user"

        resp = client.get(f"/planner/{trip_id}")
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode("utf-8")

        # Verify booking button and valid provider deep links exist in rendered HTML
        self.assertIn("Book Stays &amp; Transit", html)
        self.assertIn("Google Hotels", html)
        self.assertIn("ConfirmTkt", html)
        self.assertIn("IRCTC", html)
        self.assertIn("google.com/travel/search", html)
        # Jaipur Haveli is not verified on Booking.com or MakeMyTrip
        self.assertNotIn("booking.com/searchresults.html", html)
        self.assertNotIn("makemytrip.com/hotels", html)

        # Confirm RedBus is NOT shown for train bookings
        self.assertNotIn("Book Bus (RedBus)", html)
        self.assertNotIn("redbus.in", html)

        # Verify exact hotel name and dates are embedded in Base Camp & Stays links
        self.assertIn("Jaipur+Haveli", html)
        self.assertIn("2026-12-01", html) # Google Hotels checkin
        self.assertIn("2026-12-04", html) # Google Hotels checkout

        # Verify bus trip correctly shows RedBus and does NOT show ConfirmTkt on the transit card
        bus_trip_data = {
            "destination": "Ooty, Tamil Nadu",
            "source": "Coimbatore",
            "start_date": "2026-12-01",
            "end_date": "2026-12-04",
            "num_days": 3,
            "num_travelers": 2,
            "budget": 20000,
            "travel_style": "Nature",
            "transport": "bus"
        }
        with self.app.app_context():
            bus_tid = create_trip(uid, bus_trip_data)
            update_trip_itinerary(
                bus_tid,
                itinerary={"days": [{"day": 1, "title": "Botanical Gardens"}]},
                weather={},
                budget={"total_budget": 20000},
                hotels={"base_camp": {"name": "Ooty Tea Villa", "price_per_night": 2500}}
            )
        bus_resp = client.get(f"/planner/{bus_tid}")
        self.assertEqual(bus_resp.status_code, 200)
        bus_html = bus_resp.data.decode("utf-8")
        self.assertIn("RedBus", bus_html)
        self.assertIn("Book Bus (RedBus)", bus_html)
        self.assertNotIn("Book Train (ConfirmTkt)", bus_html)

        # Verify car trip renders Ola Outstation, Uber Intercity, and Google Maps Drive for intercity corridor
        car_trip_data = {
            "destination": "Chikmagalur, Karnataka",
            "source": "Bengaluru",
            "start_date": "2026-12-20",
            "end_date": "2026-12-23",
            "num_days": 3,
            "num_travelers": 2,
            "budget": 25000,
            "travel_style": "Nature",
            "transport": "car"
        }
        with self.app.app_context():
            car_tid = create_trip(uid, car_trip_data)
            update_trip_itinerary(
                car_tid,
                itinerary={"days": [{"day": 1, "title": "Coffee Estate Drive"}]},
                weather={},
                budget={"total_budget": 25000},
                hotels={"base_camp": {"name": "Java Rain Coffee Resort & Spa", "price_per_night": 3800}}
            )
        car_resp = client.get(f"/planner/{car_tid}")
        self.assertEqual(car_resp.status_code, 200)
        car_html = car_resp.data.decode("utf-8")
        self.assertIn("Ola Outstation", car_html)
        self.assertIn("book.olacabs.com/outstation", car_html)
        self.assertIn("Uber Intercity", car_html)
        self.assertIn("m.uber.com/ul/", car_html)
        self.assertIn("Google Maps Drive", car_html)

        # Verify non-rail destination train trip (Bengaluru -> Coorg) renders intermediate Bus & Cab adjustments
        coorg_train_data = {
            "destination": "Coorg, Karnataka",
            "source": "Bengaluru",
            "start_date": "2026-12-20",
            "end_date": "2026-12-23",
            "num_days": 3,
            "num_travelers": 2,
            "budget": 25000,
            "travel_style": "Nature",
            "transport": "train"
        }
        with self.app.app_context():
            ct_tid = create_trip(uid, coorg_train_data)
            update_trip_itinerary(
                ct_tid,
                itinerary={"days": [{"day": 1, "title": "Coorg Abbey Falls"}]},
                weather={},
                budget={"total_budget": 25000},
                hotels={"base_camp": {"name": "Coorg Cliffs Resort", "price_per_night": 3500}}
            )
        ct_resp = client.get(f"/planner/{ct_tid}")
        self.assertEqual(ct_resp.status_code, 200)
        ct_html = ct_resp.data.decode("utf-8")
        self.assertIn("ConfirmTkt", ct_html)
        self.assertIn("No direct railway station in Coorg", ct_html)
        self.assertIn("Connecting Bus (Mysuru", ct_html)
        self.assertIn("Ola Outstation (Mysuru", ct_html)
        self.assertIn("handleRideshareButtonClick", ct_html)
        self.assertIn("rideshare_modal.js", ct_html)

        # Verify /planner/api/transit/rideshare_vehicles fetches vehicles directly from source & destination
        rs_resp = client.post("/planner/api/transit/rideshare_vehicles", json={
            "provider": "ola",
            "source": "Bengaluru",
            "destination": "Chikmagalur",
            "travelers": 2
        })
        self.assertEqual(rs_resp.status_code, 200)
        rs_json = rs_resp.get_json()
        self.assertTrue(rs_json["eligible"])
        self.assertEqual(len(rs_json["vehicles"]), 3)
        self.assertIn("lat=", rs_json["booking_url"])
        self.assertIn("drop_lat=", rs_json["booking_url"])

    def test_build_hotel_deep_links_exact_dates_and_property(self):
        from backend.services.booking.booking_service import build_hotel_deep_links
        # Unverified / non-Booking.com property (Clarks Inn Hampi) exposes Google Hotels only
        links_clarks = build_hotel_deep_links(
            hotel_name="Clarks Inn Hampi",
            city="Hampi",
            start_date="2026-12-10",
            end_date="2026-12-14",
            num_days=4,
            guests=3
        )
        self.assertIsNone(links_clarks["booking_com"])
        self.assertIsNone(links_clarks["makemytrip"])
        self.assertIn("dates=2026-12-10,2026-12-14", links_clarks["google_hotels"])
        self.assertEqual([p["provider"] for p in links_clarks["providers"]], ["Google Hotels"])

        # Confirmed Booking.com property (Royal Orchid Central Kireeti Hospet) keeps Booking.com + Google Hotels
        links_confirmed = build_hotel_deep_links(
            hotel_name="Royal Orchid Central Kireeti Hospet",
            city="Hampi",
            start_date="2026-12-10",
            end_date="2026-12-14",
            num_days=4,
            guests=3
        )
        self.assertIsNotNone(links_confirmed["booking_com"])
        self.assertIn("Royal+Orchid+Central+Kireeti+Hospet", links_confirmed["booking_com"])
        self.assertIn("checkin=2026-12-10", links_confirmed["booking_com"])
        self.assertIn("checkout=2026-12-14", links_confirmed["booking_com"])
        self.assertIn("group_adults=3", links_confirmed["booking_com"])
        self.assertIn("dates=2026-12-10,2026-12-14", links_confirmed["google_hotels"])
        self.assertIsNone(links_confirmed["makemytrip"])
