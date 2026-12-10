"""
Agent 1: Geospatial & Transit Model
Calculates door-to-door transit to Base Camp Stay, road distance matrices, and driving geometry.
"""

import math
from backend.services.transit.location_resolver import resolve_location_hubs
from backend.services.transit.transit_service import calculate_intercity_transit


class GeospatialTransitModel:
    """Agent 1: Geospatial & Multimodal Transit Engine."""

    def __init__(self, osrm_url: str = "http://router.project-osrm.org"):
        self.osrm_url = osrm_url

    def calculate_door_to_door_transit(self, source: str, destination: str, stay_info: dict,
                                      travelers: int = 2, selected_mode: str = "train",
                                      travel_date: str = "") -> dict:
        """
        Calculates transit from source city directly to Base Camp stay entrance
        using live + calibrated fares across flights, trains, buses, and cabs.
        """
        transit_calc = calculate_intercity_transit(
            source=source,
            dest=destination,
            selected_mode=selected_mode,
            travelers=travelers,
            selected_class=None,
            total_budget=25000,
            travel_style="adventure",
            travel_date=travel_date,
        )

        chosen = transit_calc.get("chosen_details") or {}
        all_modes = transit_calc.get("all_options") or {}
        dist_km = float(transit_calc.get("distance_km") or chosen.get("distance_km") or 0.0)
        trav = max(1, int(travelers or 1))

        total_cost = float(chosen.get("total_cost") or transit_calc.get("transit_cost") or 0.0)
        per_seat = chosen.get("fare_per_traveler") or chosen.get("min_fare_per_seat")
        if per_seat is None:
            per_seat = (total_cost / trav) if chosen.get("mode") in ("train", "bus", "flight") else total_cost
        per_seat_int = int(round(float(per_seat)))
        total_int = int(round(total_cost))

        # Parse accurate duration hours from chosen transit option
        dur_str = chosen.get("travel_duration") or "5h 30m"
        dur_hours = chosen.get("total_transit_hours")
        if dur_hours is None:
            import re as _re
            m_dur = _re.match(r"(\d+)\s*h(?:\s*(\d+)\s*m)?", str(dur_str))
            if m_dur:
                dur_hours = round(int(m_dur.group(1)) + (int(m_dur.group(2) or 0) / 60.0), 1)
            else:
                dur_hours = round(dist_km / 50.0, 1) if dist_km else 0.0

        car_opt = all_modes.get("car") or {}
        return {
            "source": source.title(),
            "destination": destination.title(),
            "same_place": bool(transit_calc.get("same_place", False)),
            "stay_name": stay_info.get("name", "Base Camp"),
            "stay_address": stay_info.get("address", ""),
            "selected_mode": chosen.get("mode") or selected_mode,
            "distance_km": round(dist_km, 1),
            "estimated_fare_inr": per_seat_int,
            "estimated_total_fare_inr": total_int,
            "duration_str": dur_str,
            "duration_hours": dur_hours,
            "live_fare_synced": True,
            "carbon_kg": chosen.get("carbon_kg", 24.5),
            "legs": chosen.get("multimodal_legs") or chosen.get("legs", []),
            "all_options": all_modes,
            "fuel_and_tolls": {
                "petrol_rate_inr": car_opt.get("fuel_price_per_l", 102.86),
                "estimated_tolls_inr": car_opt.get("toll_charges", round(dist_km * 1.25)),
                "highway_route": f"Highway Corridor connecting {source.title()} to {destination.title()}"
            }
        }

    def compute_distance_km(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Haversine distance calculation in kilometers."""
        R = 6371.0
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat / 2) ** 2 +
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        return round(R * c, 1)

    def estimate_drive_minutes(self, distance_km: float, is_ghat: bool = True) -> int:
        """Estimate driving time in minutes considering mountain/ghat road factor."""
        avg_speed = 35.0 if is_ghat else 50.0
        return max(5, int(round((distance_km / avg_speed) * 60)))

    def calculate_stay_to_poi_matrix(self, stay_info: dict, poi_list: list) -> list:
        """
        Computes road distances and drive times from Base Camp stay to each sightseeing attraction.
        """
        stay_lat = stay_info.get("latitude", 12.4)
        stay_lon = stay_info.get("longitude", 75.7)

        enriched = []
        for poi in poi_list:
            poi_copy = dict(poi)
            p_lat = poi_copy.get("latitude") or poi_copy.get("Latitude") or stay_lat + 0.08
            p_lon = poi_copy.get("longitude") or poi_copy.get("Longitude") or stay_lon + 0.05
            dist = self.compute_distance_km(stay_lat, stay_lon, float(p_lat), float(p_lon))
            drive_time = self.estimate_drive_minutes(dist)

            poi_copy["distance_from_stay_km"] = dist
            poi_copy["drive_minutes_from_stay"] = drive_time
            poi_copy["stay_proximity_badge"] = f"📍 {dist} km from {stay_info.get('name', 'Stay')} (~{drive_time}m drive)"
            enriched.append(poi_copy)

        return enriched
