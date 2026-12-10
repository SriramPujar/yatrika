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
        from urllib.parse import quote_plus
        ola_fare = round((max(float(dist_km), 150.0) * 12.5 + 300 + tolls) * 1.05)
        uber_fare = round((max(float(dist_km), 80.0) * 13.5 + tolls) * 1.05)
        uber_url = "https://www.uber.com/in/en/ride/intercity/"
        try:
            from backend.agents_models.coord_resolver import resolve_destination_coords
            s_c = resolve_destination_coords(source)
            d_c = resolve_destination_coords(dest)
            if s_c and d_c:
                uber_url = (
                    f"https://m.uber.com/ul/?action=setPickup"
                    f"&pickup[latitude]={s_c[0]}&pickup[longitude]={s_c[1]}"
                    f"&pickup[nickname]={quote_plus(source)}&pickup[formatted_address]={quote_plus(source)}"
                    f"&dropoff[latitude]={d_c[0]}&dropoff[longitude]={d_c[1]}"
                    f"&dropoff[nickname]={quote_plus(dest)}&dropoff[formatted_address]={quote_plus(dest)}"
                )
        except Exception:
            pass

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
                "booking_url": "https://book.olacabs.com/outstation",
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
                "booking_url": uber_url,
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

