"""
Unit Tests for Booking Link Builder
Tests booking_service.build_booking_links in isolation:
1. Structured deep links for hotels, trains, and buses.
2. Required schema: provider, name, url, icon, badge.
3. Correct query parameter injection (checkin, checkout, guests, route).
4. Zero crash on None, empty dict, or malformed trip data.
"""

import unittest
from backend.services.booking.booking_service import (
    build_booking_links,
    build_hotel_deep_links,
    attach_hotel_booking_links,
    get_trip_booking_dates
)


class BookingBuilderUnitTestCase(unittest.TestCase):
    def test_booking_links_output_shape(self):
        trip_data = {
            "destination": "Goa",
            "source": "Mumbai",
            "start_date": "2026-11-10",
            "end_date": "2026-11-14",
            "num_days": 4,
            "num_travelers": 2
        }
        res = build_booking_links(trip_data)
        self.assertIsInstance(res, dict)
        self.assertIn("hotels", res)
        self.assertIn("trains", res)
        self.assertIn("buses", res)
        self.assertIn("summary", res)

        # Check required schema per link
        for cat in ("hotels", "trains", "buses"):
            links = res[cat]
            self.assertGreater(len(links), 0)
            for link in links:
                self.assertIn("provider", link)
                self.assertIn("name", link)
                self.assertIn("url", link)
                self.assertIn("icon", link)
                self.assertIn("badge", link)
                self.assertTrue(link["url"].startswith("http"), f"Invalid link url: {link['url']}")

    def test_hotel_links_with_specific_property_and_dates(self):
        # Confirmed Booking.com property exposes Booking.com + Google Hotels (no broken MMT query URL)
        trip_confirmed = {
            "destination": "Hampi",
            "stay_name": "Kishkinda Heritage Resort",
            "start_date": "2026-12-10",
            "end_date": "2026-12-13",
            "num_days": 3,
            "num_travelers": 2
        }
        res = build_booking_links(trip_confirmed)
        hotels = {h["provider"]: h["url"] for h in res["hotels"]}
        self.assertNotIn("MakeMyTrip", hotels)
        bcom = hotels["Booking.com"]
        self.assertIn("Kishkinda+Heritage+Resort", bcom)
        self.assertIn("checkin=2026-12-10", bcom)
        self.assertIn("checkout=2026-12-13", bcom)
        self.assertIn("group_adults=2", bcom)
        ghotels = hotels["Google Hotels"]
        self.assertIn("Kishkinda+Heritage+Resort", ghotels)
        self.assertIn("dates=2026-12-10,2026-12-13", ghotels)

        # Property unavailable on Booking.com & MakeMyTrip (Heritage Resort Hampi / Clarks Inn Hampi) shows Google Hotels only
        trip_gh_only = {
            "destination": "Hampi",
            "stay_name": "Clarks Inn Hampi",
            "start_date": "2026-12-10",
            "end_date": "2026-12-13",
            "num_days": 3,
            "num_travelers": 2
        }
        res_gh = build_booking_links(trip_gh_only)
        self.assertEqual([h["provider"] for h in res_gh["hotels"]], ["Google Hotels"])

    def test_attach_hotel_booking_links_across_tiers(self):
        hotels_data = {
            "budget_hotels": [{"name": "Clarks Inn Hampi", "price_per_night": 2200}],
            "luxury_hotels": [{"name": "Royal Orchid Central Kireeti Hospet", "price_per_night": 3900}]
        }
        trip = {
            "destination": "Hampi",
            "start_date": "2026-12-10",
            "end_date": "2026-12-14",
            "num_days": 4,
            "num_travelers": 3
        }
        enriched = attach_hotel_booking_links(hotels_data, trip)
        b_hotel = enriched["budget_hotels"][0]
        self.assertIn("booking_links", b_hotel)
        self.assertIsNone(b_hotel["booking_links"]["booking_com"])
        self.assertIsNone(b_hotel["booking_links"]["makemytrip"])
        self.assertIn("Clarks+Inn+Hampi", b_hotel["booking_links"]["google_hotels"])
        self.assertIn("dates=2026-12-10,2026-12-14", b_hotel["booking_links"]["google_hotels"])

        l_hotel = enriched["luxury_hotels"][0]
        self.assertIn("booking_links", l_hotel)
        self.assertIn("Royal+Orchid+Central+Kireeti+Hospet", l_hotel["booking_links"]["booking_com"])
        self.assertIn("checkin=2026-12-10", l_hotel["booking_links"]["booking_com"])
        self.assertIn("checkout=2026-12-14", l_hotel["booking_links"]["booking_com"])
        self.assertIn("group_adults=3", l_hotel["booking_links"]["booking_com"])

    def test_get_trip_booking_dates(self):
        trip = {"start_date": "2026-12-10", "end_date": "2026-12-15", "num_days": 5, "num_travelers": 4}
        bd = get_trip_booking_dates(trip)
        self.assertEqual(bd["checkin_iso"], "2026-12-10")
        self.assertEqual(bd["checkout_iso"], "2026-12-15")
        self.assertEqual(bd["checkin_mmt"], "12102026")
        self.assertEqual(bd["checkout_mmt"], "12152026")
        self.assertEqual(bd["guests"], 4)
        self.assertEqual(bd["days"], 5)

    def test_zero_crash_on_none_and_empty(self):
        for bad_input in (None, {}, {"destination": None}, {"num_travelers": -1}):
            res = build_booking_links(bad_input)
            self.assertIsInstance(res, dict)
            self.assertIn("hotels", res)
            self.assertGreater(len(res["hotels"]), 0)

    def test_same_place_hides_intercity_options(self):
        from backend.services.booking.booking_service import is_same_place
        from backend.services.transit.transit_service import calculate_intercity_transit

        self.assertTrue(is_same_place("Bengaluru", "Bengaluru"))
        self.assertTrue(is_same_place("Bangalore", "Bengaluru"))
        self.assertTrue(is_same_place("Mysuru (Mysore)", "Mysore"))
        self.assertFalse(is_same_place("Bengaluru", "Coorg"))

        res = build_booking_links({
            "source": "Bengaluru",
            "destination": "Bangalore",
            "start_date": "2026-12-24",
            "end_date": "2026-12-27",
        })
        self.assertTrue(res.get("same_place"))
        self.assertEqual(res.get("trains"), [])
        self.assertEqual(res.get("buses"), [])
        self.assertEqual(res.get("flights"), [])
        self.assertEqual(res.get("transit_links"), [])
        self.assertGreater(len(res.get("hotels", [])), 0)

        tr = calculate_intercity_transit("Bengaluru", "Bengaluru")
        self.assertTrue(tr.get("same_place"))
        self.assertEqual(tr.get("all_options"), {})
        self.assertEqual(tr.get("transit_cost"), 0)

    def test_car_ola_uber_intercity_availability(self):
        from backend.services.transit.transit_service import calculate_vehicle_transit

        # Eligible overland different-city trip includes Ola Outstation, Uber Intercity, and Google Maps Drive
        res_intercity = build_booking_links({
            "source": "Bengaluru",
            "destination": "Chikmagalur",
            "transport": "car",
            "start_date": "2026-12-24",
            "end_date": "2026-12-27",
        })
        cab_providers = [c["provider"] for c in res_intercity["cabs"]]
        self.assertEqual(cab_providers, ["Ola Outstation", "Uber Intercity", "Google Maps Drive"])

        uber_link = next(c for c in res_intercity["cabs"] if c["provider"] == "Uber Intercity")
        self.assertIn("m.uber.com/ul/?action=setPickup", uber_link["url"])
        self.assertIn("Bengaluru", uber_link["url"])
        self.assertIn("Chikmagalur", uber_link["url"])

        # Same-city trip hides intercity cab options
        res_same = build_booking_links({
            "source": "Bengaluru",
            "destination": "Bengaluru",
            "transport": "car",
            "start_date": "2026-12-24",
            "end_date": "2026-12-27",
        })
        self.assertEqual(res_same["cabs"], [])

        # Island / sea route hides overland cab options
        res_island = build_booking_links({
            "source": "Bengaluru",
            "destination": "Port Blair, Andaman",
            "transport": "car",
            "start_date": "2026-12-24",
            "end_date": "2026-12-27",
        })
        self.assertEqual(res_island["cabs"], [])

        # Ultra-long cross-country drive (>1000 km) omits Ola/Uber Outstation and keeps Google Maps Drive
        res_long = build_booking_links({
            "source": "Delhi",
            "destination": "Kochi",
            "transport": "car",
            "start_date": "2026-12-24",
            "end_date": "2026-12-27",
        })
        self.assertEqual([c["provider"] for c in res_long["cabs"]], ["Google Maps Drive"])

        # Vehicle schedules include Ola Outstation & Uber Intercity with booking URLs
        veh = calculate_vehicle_transit("Bengaluru", "Chikmagalur", 245.0, "car")
        operators = [s["operator"] for s in veh["schedules"]]
        self.assertIn("Ola Outstation", operators)
        self.assertIn("Uber Intercity", operators)
        ola_sched = next(s for s in veh["schedules"] if s["operator"] == "Ola Outstation")
        uber_sched = next(s for s in veh["schedules"] if s["operator"] == "Uber Intercity")
        self.assertTrue(ola_sched["booking_url"].startswith("https://book.olacabs.com/outstation?"))
        self.assertIn("lat=", ola_sched["booking_url"])
        self.assertIn("drop_lat=", ola_sched["booking_url"])
        self.assertIn("address=Bengaluru", ola_sched["booking_url"])
        self.assertIn("drop_address=Chikmagalur", ola_sched["booking_url"])
        self.assertIn("category=outstation", ola_sched["booking_url"])
        self.assertIn("m.uber.com/ul/?action=setPickup", uber_sched["booking_url"])

    def test_intermediate_bus_cab_adjustments_when_no_direct_mode(self):
        from backend.services.transit.railway_ai import fetch_railway_ai_fares
        from backend.services.transit.flight_api import fetch_flight_fares

        # 1. Train to destination without railway station (Bengaluru -> Coorg via MYS railhead)
        res_train = build_booking_links({
            "source": "Bengaluru",
            "destination": "Coorg",
            "transport": "train",
            "start_date": "2026-12-20",
            "end_date": "2026-12-23",
        })
        self.assertTrue(res_train["intermediate"]["needed"])
        self.assertFalse(res_train["intermediate"]["fallback_only"])
        self.assertEqual(res_train["intermediate"]["hub_city"], "Mysuru")
        t_adj_providers = [l["provider"] for l in res_train["intermediate"]["links"]]
        self.assertIn("RedBus", t_adj_providers)
        self.assertIn("Ola Outstation", t_adj_providers)
        self.assertIn("Uber Intercity", t_adj_providers)
        rb_leg = next(l for l in res_train["intermediate"]["links"] if l["provider"] == "RedBus")
        self.assertIn("mysore-to-madikeri", rb_leg["url"])

        rail_data = fetch_railway_ai_fares("Bengaluru", "Coorg", 265.0)
        self.assertFalse(rail_data["has_direct_hub"])
        self.assertTrue(rail_data["intermediate_adjustment"]["needed"])
        self.assertEqual(rail_data["intermediate_adjustment"]["hub_code"], "MYS")
        self.assertEqual(rail_data["intermediate_adjustment"]["dist_km"], 118)

        # 2. Rail-disconnected corridor (Mysuru -> Coorg share MYS) falls back directly to Bus & Cab
        res_rail_disc = build_booking_links({
            "source": "Mysuru",
            "destination": "Coorg",
            "transport": "train",
            "start_date": "2026-12-20",
            "end_date": "2026-12-23",
        })
        self.assertEqual(res_rail_disc["trains"], [])
        self.assertTrue(res_rail_disc["intermediate"]["needed"])
        self.assertTrue(res_rail_disc["intermediate"]["fallback_only"])
        self.assertIn("RedBus", [l["provider"] for l in res_rail_disc["intermediate"]["links"]])
        self.assertIn("Uber Intercity", [l["provider"] for l in res_rail_disc["intermediate"]["links"]])

        # 3. Flight to destination without airport (Mumbai -> Chikmagalur via IXE Mangalore Airport)
        res_air = build_booking_links({
            "source": "Mumbai",
            "destination": "Chikmagalur",
            "transport": "flight",
            "start_date": "2026-12-20",
            "end_date": "2026-12-23",
        })
        self.assertTrue(res_air["intermediate"]["needed"])
        self.assertEqual(res_air["intermediate"]["hub_city"], "Mangalore")
        f_adj_providers = [l["provider"] for l in res_air["intermediate"]["links"]]
        self.assertIn("RedBus", f_adj_providers)
        self.assertIn("Ola Outstation", f_adj_providers)
        self.assertIn("Uber Intercity", f_adj_providers)

        fl_data = fetch_flight_fares("Mumbai", "Chikmagalur", 850.0)
        self.assertFalse(fl_data["has_direct_hub"])
        self.assertTrue(fl_data["intermediate_adjustment"]["needed"])
        self.assertEqual(fl_data["intermediate_adjustment"]["hub_code"], "IXE")

        # 4. Short corridor with flight selected (Bengaluru -> Mysore < 220km) adjusts to Bus & Cab
        res_short_fl = build_booking_links({
            "source": "Bengaluru",
            "destination": "Mysore",
            "transport": "flight",
            "start_date": "2026-12-20",
            "end_date": "2026-12-23",
        })
        self.assertEqual(res_short_fl["flights"], [])
        self.assertTrue(res_short_fl["intermediate"]["needed"])
        self.assertTrue(res_short_fl["intermediate"]["fallback_only"])
        self.assertIn("RedBus", [l["provider"] for l in res_short_fl["intermediate"]["links"]])
        self.assertIn("Ola Outstation", [l["provider"] for l in res_short_fl["intermediate"]["links"]])

    def test_fetch_rideshare_vehicles_prefills_locations(self):
        from backend.services.transit.transit_service import fetch_rideshare_vehicles

        for prov, expected_first in (("ola", "Ola Mini Outstation"), ("uber", "Uber Go Intercity")):
            res = fetch_rideshare_vehicles(prov, "Bengaluru", "Chikmagalur", travelers=3)
            self.assertTrue(res["eligible"])
            self.assertEqual(res["source"], "Bengaluru")
            self.assertEqual(res["destination"], "Chikmagalur")
            self.assertIsNotNone(res["source_lat"])
            self.assertIsNotNone(res["dest_lat"])
            self.assertGreater(res["distance_km"], 100)
            self.assertEqual(len(res["vehicles"]), 3)
            self.assertEqual(res["vehicles"][0]["name"], expected_first)
            if prov == "ola":
                self.assertIn("lat=", res["booking_url"])
                self.assertIn("drop_lat=", res["booking_url"])
                self.assertIn("drop_address=Chikmagalur", res["booking_url"])
            else:
                self.assertIn("m.uber.com/ul/?action=setPickup", res["booking_url"])
                self.assertIn("dropoff[nickname]=Chikmagalur", res["booking_url"])

    def test_hubli_to_puri_intermediate_station_without_duplicates(self):
        from backend.services.transit.railway_ai import fetch_railway_ai_fares

        rail = fetch_railway_ai_fares("Hubli", "Puri", 1520.0, travelers=2)
        self.assertFalse(rail["has_direct_hub"])
        self.assertTrue(rail["intermediate_adjustment"]["needed"])
        self.assertFalse(rail["intermediate_adjustment"]["fallback_only"])
        self.assertEqual(rail["intermediate_adjustment"]["hub_code"], "BBS")
        self.assertEqual(rail["intermediate_adjustment"]["hub_city"], "Bhubaneswar")

        # Connecting cab & bus options from Bhubaneswar -> Puri with zero duplicates
        cab_opts = rail["intermediate_adjustment"]["cab_options"]
        bus_opts = rail["intermediate_adjustment"]["bus_options"]
        self.assertEqual([c["provider"] for c in cab_opts], ["Ola Outstation", "Uber Intercity", "Outstation Sedan Cab"])
        self.assertEqual([b["provider"] for b in bus_opts], ["RedBus"])
        for opt in cab_opts + bus_opts:
            self.assertEqual(opt["pickup"], "Bhubaneswar")
            self.assertEqual(opt["dropoff"], "Puri")

        # Schedules must not contain duplicate train numbers or duplicate intermediate stations for the same train
        sched_keys = [(s["train_number"], s.get("intermediate_hub_code", "")) for s in rail["schedules"]]
        self.assertEqual(len(sched_keys), len(set(sched_keys)))
        self.assertEqual(rail["schedules"][0]["train_number"], "18048")
        self.assertEqual(rail["schedules"][0]["intermediate_hub_code"], "BBS")

        # Booking links should point ConfirmTkt to UBL->BBS and intermediate links to Bhubaneswar->Puri with zero duplicates
        bl = build_booking_links({
            "source": "Hubli",
            "destination": "Puri",
            "transport": "train",
            "start_date": "2026-12-20",
            "end_date": "2026-12-23",
        })
        ct = next(t for t in bl["trains"] if t["provider"] == "ConfirmTkt")
        self.assertIn("/from/UBL/to/BBS/", ct["url"])
        self.assertTrue(bl["intermediate"]["needed"])
        self.assertEqual(bl["intermediate"]["hub_code"], "BBS")
        self.assertEqual(bl["intermediate"]["hub_city"], "Bhubaneswar")

        inter_links = bl["intermediate"]["links"]
        inter_providers = [l["provider"] for l in inter_links]
        self.assertEqual(len(inter_providers), len(set(inter_providers)))
        self.assertIn("RedBus", inter_providers)
        self.assertIn("Ola Outstation", inter_providers)
        self.assertIn("Uber Intercity", inter_providers)
        rb = next(l for l in inter_links if l["provider"] == "RedBus")
        self.assertIn("bhubaneswar-to-puri", rb["url"])

        # Direct rail corridor (Bengaluru -> Puri) remains direct with no false intermediate adjustment
        direct_rail = fetch_railway_ai_fares("Bengaluru", "Puri", 1529.0, travelers=2)
        self.assertTrue(direct_rail["has_direct_hub"])
        self.assertFalse(direct_rail["intermediate_adjustment"]["needed"])
        self.assertTrue(any(s["is_direct"] for s in direct_rail["schedules"]))

    def test_non_familiar_city_hotels_no_cross_city_leaks_or_duplicates(self):
        from backend.services.booking.verified_hotels import (
            discover_verified_hotels_for_city,
            get_verified_hotels_for_destination,
            canonical_hotel_name_key,
        )
        from backend.agents_models.safety_model import AccommodationsSafetyModel

        # Ballari must never alias to Hampi resorts or leak Bangalore hotels
        self.assertIsNone(get_verified_hotels_for_destination("Ballari"))
        ballari_hotels = discover_verified_hotels_for_city("Ballari", limit=15)
        self.assertGreaterEqual(len(ballari_hotels), 3)
        keys = [canonical_hotel_name_key(h["name"], "Ballari") for h in ballari_hotels]
        self.assertEqual(len(keys), len(set(keys)), "Duplicate hotels returned for Ballari")
        for h in ballari_hotels:
            low = f"{h.get('name', '')} {h.get('address', '')}".lower()
            self.assertNotIn("hampi", low)
            self.assertNotIn("bangalore", low)
            self.assertNotIn("mugthihalli", low)

        # Tiered model accommodations for Ballari contain zero duplicates and zero fabricated resort names
        safety = AccommodationsSafetyModel()
        base = safety.select_base_camp("Ballari", travel_style="standard", max_price=4000)
        tiered = safety.get_tiered_accommodations("Ballari", base, max_price=4000)
        all_names = []
        for tk in ("budget_hotels", "mid_range_hotels", "luxury_hotels"):
            for item in tiered.get(tk, []) or []:
                all_names.append(canonical_hotel_name_key(item["name"], "Ballari"))
                self.assertNotIn("woodstock green", item["name"].lower())
                self.assertNotIn("mugthihalli", str(item.get("address", "")).lower())
        self.assertEqual(len(all_names), len(set(all_names)))

    def test_multi_ota_links_and_prefilled_non_familiar_transit(self):
        # 1. Hotel with live-discovered multi-OTA links exposes only those verified OTAs + Google entity URL
        links = build_hotel_deep_links(
            hotel_name="Model Grand Inn",
            city="Ballari",
            start_date="2026-12-20",
            end_date="2026-12-22",
            guests=2,
            hotel_dict={
                "name": "Model Grand Inn",
                "google_entity_url": "https://www.google.com/travel/hotels/entity/ChkTestEntity",
                "live_ota_links": {
                    "makemytrip": "https://www.makemytrip.com/hotels/hotel-listing/?city=CTBELL&checkin=12202026&checkout=12222026",
                    "agoda": "https://www.agoda.com/partners/partnersearch.aspx?CkInDay=20&CkInMonth=12&CkInYear=2026",
                },
            },
        )
        provs = [p["provider"] for p in links["providers"]]
        self.assertEqual(provs, ["Google Hotels", "MakeMyTrip", "Agoda"])
        self.assertIsNone(links["booking_com"])
        self.assertIn("/entity/ChkTestEntity", links["google_hotels"])
        self.assertIn("dates=2026-12-20,2026-12-22", links["google_hotels"])

        # 2. Hubli -> Ballari prefills RedBus, ConfirmTkt (UBL->BAY), RailYatri, and Cabs
        bl = build_booking_links({
            "source": "Hubli",
            "destination": "Ballari",
            "transport": "bus",
            "start_date": "2026-12-20",
            "end_date": "2026-12-22",
            "num_travelers": 2,
        })
        rb = next(b for b in bl["buses"] if b["provider"] == "RedBus")
        self.assertIn("hubballi-to-ballari", rb["url"])
        self.assertIn("fromCityName=Hubballi", rb["url"])
        self.assertIn("toCityName=Ballari", rb["url"])
        self.assertIn("20-12-2026", rb["url"])

        ct = next(t for t in bl["trains"] if t["provider"] == "ConfirmTkt")
        ry = next(t for t in bl["trains"] if t["provider"] == "RailYatri")
        self.assertIn("/from/UBL/to/BAY/20-12-2026", ct["url"])
        self.assertIn("/UBL-to-BAY", ry["url"])

        ola = next(c for c in bl["cabs"] if c["provider"] == "Ola Outstation")
        self.assertIn("lat=", ola["url"])
        self.assertIn("drop_lat=", ola["url"])
        self.assertIn("Ballari", ola["url"])


if __name__ == "__main__":
    unittest.main()
