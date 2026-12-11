"""
TravelPlannerAgent - Realistic Inter-City Transit Service
Integrates authentic Indian Railway (IRCTC), State RTC (KSRTC/MSRTC), and Domestic Aviation tariff models.
Calculates route distance, travel duration, fares, schedules, and class tiers
(SL, 3A, 2A, 1A for Train; Non-AC/AC Seater/AC Sleeper for Bus; Economy/Business for Flight).
"""

import math
import requests

# Authentic Indian fuel price & highway tariff parameters
FUEL_PRICE_PER_LITER = 102.86  # Current Indian Petrol rate (INR/L)
CAR_MILEAGE_KMPL = 15.5        # Average Indian sedan/hatchback mileage
BIKE_MILEAGE_KMPL = 45.0       # Average Indian motorcycle mileage
TOLL_RATE_PER_KM = 1.25        # NHAI toll rate average (INR/km)


def estimate_distance_km(source: str, dest: str) -> float:
    """
    Estimate road distance between source and destination using cached centroids,
    Nominatim, and OSRM with safe haversine fallback.
    """
    try:
        from backend.agents_models.coord_resolver import resolve_destination_coords
        s_coords = resolve_destination_coords(source)
        d_coords = resolve_destination_coords(dest)

        s_lat = s_coords[0] if s_coords else None
        s_lon = s_coords[1] if s_coords else None
        d_lat = d_coords[0] if d_coords else None
        d_lon = d_coords[1] if d_coords else None

        headers = {"User-Agent": "TravelPlannerAgent/1.0 (IndianTransitModule)"}
        if s_lat is None:
            try:
                src_res = requests.get(
                    f"https://nominatim.openstreetmap.org/search?format=json&q={requests.utils.quote(source)}&limit=1",
                    headers=headers, timeout=4
                ).json()
                if src_res:
                    s_lat, s_lon = float(src_res[0]["lat"]), float(src_res[0]["lon"])
            except Exception:
                pass

        if d_lat is None:
            try:
                dst_res = requests.get(
                    f"https://nominatim.openstreetmap.org/search?format=json&q={requests.utils.quote(dest)}&limit=1",
                    headers=headers, timeout=4
                ).json()
                if dst_res:
                    d_lat, d_lon = float(dst_res[0]["lat"]), float(dst_res[0]["lon"])
            except Exception:
                pass

        if s_lat is not None and d_lat is not None:
            # Try OSRM with secure HTTPS and User-Agent
            osrm_url = f"https://router.project-osrm.org/route/v1/driving/{s_lon},{s_lat};{d_lon},{d_lat}?overview=false"
            try:
                route_res = requests.get(osrm_url, headers=headers, timeout=4).json()
                if route_res.get("code") == "Ok" and route_res.get("routes"):
                    dist_m = route_res["routes"][0]["distance"]
                    return round(dist_m / 1000.0, 1)
            except Exception:
                pass

            # Haversine fallback with 1.25 Indian road winding factor
            dlat = math.radians(d_lat - s_lat)
            dlon = math.radians(d_lon - s_lon)
            a = math.sin(dlat/2)**2 + math.cos(math.radians(s_lat)) * math.cos(math.radians(d_lat)) * math.sin(dlon/2)**2
            c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
            air_dist = 6371 * c
            return round(air_dist * 1.25, 1)
    except Exception:
        pass

    # Fallback default road distance
    return 280.0


from .railway_ai import fetch_railway_ai_fares
from .flight_api import fetch_flight_fares
from .ksrtc_api import fetch_ksrtc_bus_fares


def calculate_flight_transit(source: str, dest: str, dist_km: float, travelers: int = 1, flight_class: str = "Economy", travel_date: str = "") -> dict:
    """
    Domestic Flight Fare Model integrated with live Google Flights / Flight API & IndiGo / Air India Pricing.
    """
    return fetch_flight_fares(source, dest, dist_km, travelers, flight_class, travel_date=travel_date)


def calculate_train_transit(source: str, dest: str, dist_km: float, travelers: int = 1, train_class: str = "3A") -> dict:
    """
    Authentic Indian Railways Model integrated with Railway AI & IRCTC Rail Connect App Pricing.
    """
    return fetch_railway_ai_fares(source, dest, dist_km, travelers, train_class)


def calculate_bus_transit(source: str, dest: str, dist_km: float, travelers: int = 1, bus_type: str = "AC Sleeper") -> dict:
    """
    Authentic Bus Model integrated with KSRTC Awatar App Pricing (Sarige, Rajahamsa, Airavat, Ambaari Dream Class).
    """
    return fetch_ksrtc_bus_fares(source, dest, dist_km, travelers, bus_type)



def calculate_vehicle_transit(source: str, dest: str, dist_km: float, vehicle_type: str = "car") -> dict:
    """
    Calculate Outstation Cabs (Savaari/MMT tariff: min 250 km + ₹350 driver allowance + tolls + 5% GST)
    and Self-Drive fuel/tolls breakdown.
    """
    mileage = CAR_MILEAGE_KMPL if vehicle_type.lower() == "car" else BIKE_MILEAGE_KMPL
    speed_kmh = 60.0 if vehicle_type.lower() == "car" else 50.0

    travel_hours = round(dist_km / speed_kmh, 1)
    dep_mins = 7 * 60 + 0  # Departure 07:00 AM
    arr_mins = dep_mins + int(travel_hours * 60)

    arr_h = (arr_mins // 60) % 24
    arr_m = arr_mins % 60
    arrival_time_str = f"{arr_h:02d}:{arr_m:02d}"

    fuel_liters = round(dist_km / mileage, 2)
    fuel_cost = round(fuel_liters * FUEL_PRICE_PER_LITER, 2)
    tolls = round(dist_km * TOLL_RATE_PER_KM) if vehicle_type.lower() in ("car", "cab") else 0
    total_fuel_toll = round(fuel_cost + tolls)

    # Actual Savaari / Outstation Cab rates (250 km minimum charge + driver allowance + tolls + 5% GST)
    billable_km = max(float(dist_km), 250.0)
    cab_sedan_fare = round((billable_km * 12.5 + 350 + tolls) * 1.05)  # Dzire / Etios AC
    cab_suv_fare = round((billable_km * 17.5 + 450 + tolls) * 1.05)    # Innova Crysta / Ertiga AC

    class_tiers = [
        {"code": "Self-Drive", "name": f"Self Drive ({fuel_liters}L Fuel + Tolls)", "price_per_seat": total_fuel_toll, "total": total_fuel_toll, "status": "AVAILABLE"},
        {"code": "Sedan Cab", "name": "Outstation Sedan (Dzire / Etios AC)", "price_per_seat": cab_sedan_fare, "total": cab_sedan_fare, "status": "INSTANT CONFIRM"},
        {"code": "SUV Cab", "name": "Outstation SUV (Innova Crysta AC)", "price_per_seat": cab_suv_fare, "total": cab_suv_fare, "status": "TOP COMFORT"}
    ]

    schedules = [
        {
            "operator": "Outstation Sedan (Dzire / Etios AC)",
            "type": "Chauffeur Driven Dedicated Cab",
            "vehicle_model": "Maruti Dzire / Toyota Etios AC (4+1)",
            "departure": "Doorstep Pickup On-Demand",
            "arrival": arrival_time_str,
            "duration": f"{int(travel_hours)}h {int((travel_hours % 1) * 60)}m",
            "fare_per_seat": cab_sedan_fare,
            "total": cab_sedan_fare,
            "fuel_liters": fuel_liters,
            "details": "Min 250 km/day billing + ₹350 Driver Batta + NHAI Tolls + 5% GST"
        },
        {
            "operator": "Premium Intercity SUV (Innova / Ertiga)",
            "type": "Spacious Chauffeur Driven SUV",
            "vehicle_model": "Toyota Innova Crysta / Ertiga (6+1)",
            "departure": "Doorstep Pickup On-Demand",
            "arrival": arrival_time_str,
            "duration": f"{int(travel_hours)}h {int((travel_hours % 1) * 60)}m",
            "fare_per_seat": cab_suv_fare,
            "total": cab_suv_fare,
            "fuel_liters": fuel_liters,
            "details": "Spacious 6-Seater AC + Driver Allowance + Tolls + 5% GST"
        },
        {
            "operator": "Self-Drive Own Car",
            "type": "Private Driving",
            "vehicle_model": "Own Car / Self-Drive Fuel + Tolls",
            "departure": "Flexible (07:00 Suggested)",
            "arrival": arrival_time_str,
            "duration": f"{int(travel_hours)}h {int((travel_hours % 1) * 60)}m",
            "fare_per_seat": total_fuel_toll,
            "total": total_fuel_toll,
            "fuel_liters": fuel_liters,
            "fuel_cost": fuel_cost,
            "toll_charges": tolls,
            "details": f"Fuel: {fuel_liters}L (@ ₹102.86/L) + NHAI Tolls: ₹{tolls}"
        }
    ]

    # Add Ola Outstation & Uber Intercity options for overland intercity car travel (<= 1000 km, non-island)
    non_overland_kw = ("port blair", "andaman", "nicobar", "lakshadweep", "kavaratti", "havelock")
    is_island = any(k in source.lower() or k in dest.lower() for k in non_overland_kw)
    if vehicle_type.lower() in ("car", "cab") and not is_island and dist_km <= 1000.0:
        from backend.services.booking.booking_service import build_ola_uber_deep_links
        ola_fare = round((max(float(dist_km), 150.0) * 12.5 + 300 + tolls) * 1.05)
        uber_fare = round((max(float(dist_km), 80.0) * 13.5 + tolls) * 1.05)
        deep = build_ola_uber_deep_links(source, dest)

        rideshare_entries = [
            {
                "operator": "Ola Outstation",
                "type": "App-Booked Intercity Cab (One-Way / Round-Trip)",
                "vehicle_model": "Ola Prime Sedan / SUV (AC 4+1)",
                "departure": "Doorstep Pickup On-Demand",
                "arrival": arrival_time_str,
                "duration": f"{int(travel_hours)}h {int((travel_hours % 1) * 60)}m",
                "fare_per_seat": ola_fare,
                "total": ola_fare,
                "fuel_liters": fuel_liters,
                "booking_url": deep["ola_url"],
                "pickup": deep["source"],
                "dropoff": deep["destination"],
                "pickup_lat": deep["source_lat"],
                "pickup_lon": deep["source_lon"],
                "dropoff_lat": deep["dest_lat"],
                "dropoff_lon": deep["dest_lon"],
                "provider": "Ola Outstation",
                "details": "One-way & round-trip city-to-city packages · Tolls & state tax extra"
            },
            {
                "operator": "Uber Intercity",
                "type": "App-Booked Intercity Ride (One-Way / Round-Trip)",
                "vehicle_model": "Uber Go Intercity / Sedan / XL (AC)",
                "departure": "On-Demand or Reserve up to 90 Days",
                "arrival": arrival_time_str,
                "duration": f"{int(travel_hours)}h {int((travel_hours % 1) * 60)}m",
                "fare_per_seat": uber_fare,
                "total": uber_fare,
                "fuel_liters": fuel_liters,
                "booking_url": deep["uber_url"],
                "pickup": deep["source"],
                "dropoff": deep["destination"],
                "pickup_lat": deep["source_lat"],
                "pickup_lon": deep["source_lon"],
                "dropoff_lat": deep["dest_lat"],
                "dropoff_lon": deep["dest_lon"],
                "provider": "Uber Intercity",
                "details": "Upfront intercity estimate + multi-day return · Tolls & state tax extra"
            }
        ]
        # Place Ola Outstation & Uber Intercity right alongside outstation cabs
        schedules = rideshare_entries + schedules
        class_tiers.extend([
            {"code": "Ola Outstation", "name": "Ola Outstation (Prime Sedan AC)", "price_per_seat": ola_fare, "total": ola_fare, "status": "APP BOOKING"},
            {"code": "Uber Intercity", "name": "Uber Intercity (Sedan / XL AC)", "price_per_seat": uber_fare, "total": uber_fare, "status": "APP BOOKING"}
        ])

    primary_total = cab_sedan_fare if "cab" in vehicle_type.lower() else total_fuel_toll

    return {
        "mode": vehicle_type.lower(),
        "mode_title": f"Own Vehicle / Outstation Cabs ({source.title()} to {dest.title()})",
        "distance_km": dist_km,
        "mileage_kmpl": mileage,
        "fuel_price_per_l": FUEL_PRICE_PER_LITER,
        "fuel_needed_liters": fuel_liters,
        "fuel_cost": fuel_cost,
        "toll_charges": tolls,
        "cab_sedan_fare": cab_sedan_fare,
        "cab_suv_fare": cab_suv_fare,
        "min_fare_per_seat": cab_sedan_fare if "cab" in vehicle_type.lower() else total_fuel_toll,
        "departure_time": "07:00",
        "arrival_time": arrival_time_str,
        "travel_duration": f"{int(travel_hours)}h {int((travel_hours % 1) * 60)}m",
        "selected_class": "Sedan Cab" if "cab" in vehicle_type.lower() else "Fuel & Tolls",
        "total_cost": primary_total,
        "class_tiers": class_tiers,
        "schedules": schedules,
        "details_summary": f"Drive {dist_km} km · Outstation Sedan: ₹{cab_sedan_fare:,} · Self-Drive Fuel+Tolls: ₹{total_fuel_toll:,} · Arrives {arrival_time_str}"
    }


from .agent import InterCityTransitAgent

# Singleton instance of InterCityTransitAgent
transit_agent = InterCityTransitAgent()


def calculate_intercity_transit(source: str, dest: str, selected_mode: str = "car",
                                travelers: int = 1, selected_class: str = None,
                                total_budget: float = 30000.0, travel_style: str = "balanced",
                                travel_date: str = "") -> dict:
    """
    Main orchestrator function executing InterCityTransitAgent perception, reasoning & planning.
    Returns multi-criteria optimization, carbon footprint, door-to-door metrics, IBM Granite rationale,
    and Day-1 timeline auto-locking status.
    """
    from backend.services.booking.booking_service import is_same_place
    if is_same_place(source, dest):
        return {
            "source": source,
            "destination": dest,
            "same_place": True,
            "distance_km": 0.0,
            "selected_mode": "local",
            "selected_class": "Local",
            "transit_cost": 0,
            "arrival_time": "10:00",
            "agent_name": "InterCityTransitAgent",
            "multi_criteria_scores": {},
            "ai_recommended_mode": "local",
            "ai_tradeoff_rationale": f"Origin and destination are the same city ({dest.title()}). Inter-city transit options are not shown.",
            "timeline_lock_status": "local",
            "source_perception": {},
            "dest_perception": {},
            "chosen_details": {
                "mode": "local",
                "mode_title": "Local City Transit (Same Origin & Destination)",
                "total_cost": 0,
                "arrival_time": "10:00",
                "distance_km": 0.0,
                "travel_duration": "0h 0m",
                "schedules": []
            },
            "all_options": {}
        }

    dist_km = estimate_distance_km(source, dest)

    # Class defaults per mode if not specified
    if not selected_class:
        if selected_mode.lower() == "train": selected_class = "3A"
        elif selected_mode.lower() == "flight": selected_class = "Economy"
        elif selected_mode.lower() == "bus": selected_class = "AC Sleeper"
        else: selected_class = "Fuel & Tolls"

    options = {
        "flight": calculate_flight_transit(source, dest, dist_km, travelers, selected_class if selected_mode.lower() == "flight" else "Economy", travel_date=travel_date),
        "train": calculate_train_transit(source, dest, dist_km, travelers, selected_class if selected_mode.lower() == "train" else "3A"),
        "bus": calculate_bus_transit(source, dest, dist_km, travelers, selected_class if selected_mode.lower() == "bus" else "AC Sleeper"),
        "car": calculate_vehicle_transit(source, dest, dist_km, "cab" if "cab" in selected_mode.lower() else "car"),
        "bike": calculate_vehicle_transit(source, dest, dist_km, "bike")
    }

    # Run Autonomous Agent Reasoning Loop
    agent_res = transit_agent.run_agent_workflow(source, dest, options, selected_mode, travelers, total_budget, travel_style)
    chosen = agent_res["chosen_details"]

    return {
        "source": source,
        "destination": dest,
        "distance_km": dist_km,
        "selected_mode": chosen["mode"],
        "selected_class": selected_class,
        "transit_cost": chosen["total_cost"],
        "arrival_time": chosen["arrival_time"],
        "agent_name": agent_res["agent_name"],
        "multi_criteria_scores": agent_res["multi_criteria_scores"],
        "ai_recommended_mode": agent_res["ai_recommended_mode"],
        "ai_tradeoff_rationale": agent_res["ai_tradeoff_rationale"],
        "timeline_lock_status": agent_res["timeline_lock_status"],
        "source_perception": agent_res["source_perception"],
        "dest_perception": agent_res["dest_perception"],
        "chosen_details": chosen,
        "all_options": options
    }


def fetch_rideshare_vehicles(
    provider: str,
    source: str,
    dest: str,
    travelers: int = 2,
    trip_type: str = "one_way",
    source_coords: tuple = None,
    dest_coords: tuple = None,
) -> dict:
    """
    Resolve source & destination coordinates, road distance, duration, and calibrated
    intercity vehicle fleet details (Mini, Sedan, SUV/XL) for Ola Outstation or Uber Intercity,
    along with an exact coordinate-prefilled external booking link.
    """
    from backend.agents_models.coord_resolver import resolve_destination_coords
    from backend.services.booking.booking_service import build_ola_uber_deep_links, is_same_place

    src_clean = str(source or "").strip() or "Bengaluru"
    dst_clean = str(dest or "").strip() or "Chikmagalur"
    prov_low = str(provider or "ola").strip().lower()
    is_uber = "uber" in prov_low
    trav = max(1, int(travelers or 1))

    s_c = source_coords if (source_coords and None not in source_coords) else resolve_destination_coords(src_clean)
    d_c = dest_coords if (dest_coords and None not in dest_coords) else resolve_destination_coords(dst_clean)

    # Nominatim fallback only if offline resolver didn't find coordinates
    headers = {"User-Agent": "TravelPlannerAgent/1.0 (RideshareLookup)"}
    if not s_c:
        try:
            r = requests.get(
                f"https://nominatim.openstreetmap.org/search?format=json&q={requests.utils.quote(src_clean)}&limit=1",
                headers=headers, timeout=4
            ).json()
            if r:
                s_c = (float(r[0]["lat"]), float(r[0]["lon"]))
        except Exception:
            pass
    if not d_c:
        try:
            r = requests.get(
                f"https://nominatim.openstreetmap.org/search?format=json&q={requests.utils.quote(dst_clean)}&limit=1",
                headers=headers, timeout=4
            ).json()
            if r:
                d_c = (float(r[0]["lat"]), float(r[0]["lon"]))
        except Exception:
            pass

    if is_same_place(src_clean, dst_clean):
        dist_km = 12.0
    elif s_c and d_c:
        dlat = math.radians(float(d_c[0]) - float(s_c[0]))
        dlon = math.radians(float(d_c[1]) - float(s_c[1]))
        a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(float(s_c[0]))) * math.cos(math.radians(float(d_c[0]))) * math.sin(dlon / 2) ** 2
        dist_km = round(6371.0 * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))) * 1.25, 1)
    else:
        dist_km = estimate_distance_km(src_clean, dst_clean)

    travel_hours = max(0.5, round(dist_km / 56.0, 1))
    dur_h = int(travel_hours)
    dur_m = int(round((travel_hours - dur_h) * 60))
    duration_text = f"{dur_h}h {dur_m}m" if dur_h > 0 else f"{max(15, dur_m)}m"
    tolls = round(dist_km * TOLL_RATE_PER_KM)

    deep = build_ola_uber_deep_links(src_clean, dst_clean, s_coords=s_c, d_coords=d_c)
    deep_link_url = deep["uber_url"] if is_uber else deep["ola_url"]

    non_overland_kw = ("port blair", "andaman", "nicobar", "lakshadweep", "kavaratti", "havelock")
    is_island = any(k in src_clean.lower() or k in dst_clean.lower() for k in non_overland_kw)
    eligible = (not is_same_place(src_clean, dst_clean)) and (not is_island) and (dist_km <= 1000.0)

    if is_uber:
        specs = [
            {
                "id": "uber_go_intercity",
                "name": "Uber Go Intercity",
                "sample_cars": "WagonR, Tiago, Celerio (AC)",
                "seats": 4,
                "luggage": "2 Cabin Bags",
                "rate_km": 12.0,
                "min_km": 70.0,
                "batta": 0,
                "extra_km_rate": 12.5,
                "eta_mins": 6,
                "badge": "Best Value",
                "highlights": "Upfront one-way estimate · Free 60 mins wait buffer"
            },
            {
                "id": "uber_sedan_intercity",
                "name": "Uber Intercity Sedan",
                "sample_cars": "Maruti Dzire, Honda Amaze, Aura (AC)",
                "seats": 4,
                "luggage": "3 Bags",
                "rate_km": 13.5,
                "min_km": 80.0,
                "batta": 0,
                "extra_km_rate": 14.0,
                "eta_mins": 8,
                "badge": "Recommended",
                "highlights": "Reserved boot space · Up to 90-day advance booking"
            },
            {
                "id": "uber_xl_intercity",
                "name": "Uber XL Intercity",
                "sample_cars": "Toyota Innova, Maruti Ertiga, Kia Carens (AC)",
                "seats": 6,
                "luggage": "4 Large Bags",
                "rate_km": 18.5,
                "min_km": 80.0,
                "batta": 0,
                "extra_km_rate": 19.0,
                "eta_mins": 11,
                "badge": "Family & Group SUV",
                "highlights": "Spacious 6-seater AC SUV · Ideal for highway & ghats"
            }
        ]
    else:
        specs = [
            {
                "id": "ola_mini_outstation",
                "name": "Ola Mini Outstation",
                "sample_cars": "Maruti Swift, Tiago, i10 Grand (AC)",
                "seats": 4,
                "luggage": "2 Cabin Bags",
                "rate_km": 11.0,
                "min_km": 150.0,
                "batta": 250,
                "extra_km_rate": 11.5,
                "eta_mins": 5,
                "badge": "Economy Outstation",
                "highlights": "Verified highway drivers · One-way & multi-day return"
            },
            {
                "id": "ola_prime_sedan",
                "name": "Ola Prime Sedan",
                "sample_cars": "Maruti Dzire, Toyota Etios, Xcent (AC)",
                "seats": 4,
                "luggage": "3 Bags",
                "rate_km": 12.5,
                "min_km": 150.0,
                "batta": 300,
                "extra_km_rate": 13.0,
                "eta_mins": 7,
                "badge": "Most Booked",
                "highlights": "Top-rated chauffeur · Free Wi-Fi & highway permit support"
            },
            {
                "id": "ola_prime_suv",
                "name": "Ola Prime SUV",
                "sample_cars": "Toyota Innova Crysta, Ertiga, Marazzo (AC)",
                "seats": 7,
                "luggage": "4 Large Bags",
                "rate_km": 17.5,
                "min_km": 150.0,
                "batta": 400,
                "extra_km_rate": 18.0,
                "eta_mins": 10,
                "badge": "Spacious 6-7 Seater",
                "highlights": "Comfort 6-7 seater AC SUV · Extra luggage & hill-climb ready"
            }
        ]

    vehicles = []
    for sp in specs:
        billable = max(float(dist_km), sp["min_km"])
        one_way = round((billable * sp["rate_km"] + sp["batta"] + tolls) * 1.05)
        round_trip = round((max(float(dist_km) * 2.0, sp["min_km"] * 1.6) * sp["rate_km"] + sp["batta"] * 2 + tolls * 2) * 1.05)
        vehicles.append({
            "id": sp["id"],
            "name": sp["name"],
            "sample_cars": sp["sample_cars"],
            "seats": sp["seats"],
            "luggage": sp["luggage"],
            "ac": True,
            "one_way_fare": one_way,
            "round_trip_fare": round_trip,
            "per_person_one_way": round(one_way / trav),
            "per_person_round_trip": round(round_trip / trav),
            "extra_km_rate": sp["extra_km_rate"],
            "tolls_estimate": tolls,
            "driver_allowance": sp["batta"],
            "eta_mins": sp["eta_mins"],
            "badge": sp["badge"],
            "highlights": sp["highlights"],
            "booking_url": deep_link_url
        })

    return {
        "provider": "Uber Intercity" if is_uber else "Ola Outstation",
        "provider_key": "uber" if is_uber else "ola",
        "eligible": eligible,
        "source": src_clean,
        "destination": dst_clean,
        "source_lat": deep["source_lat"],
        "source_lon": deep["source_lon"],
        "dest_lat": deep["dest_lat"],
        "dest_lon": deep["dest_lon"],
        "distance_km": dist_km,
        "duration_text": duration_text,
        "tolls_estimate": tolls,
        "trip_type": trip_type,
        "travelers": trav,
        "booking_url": deep_link_url,
        "ola_url": deep["ola_url"],
        "uber_url": deep["uber_url"],
        "vehicles": vehicles,
        "notice": (
            f"Auto-captured pickup ({src_clean}) to drop-off ({dst_clean}) · ~{dist_km} km ({duration_text})"
            if eligible
            else f"Outstation intercity cabs are not operated on {src_clean} → {dst_clean}."
        )
    }

