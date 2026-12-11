"""
Yatrika - Actionable Booking Links Service (Feature 1)
Generates direct booking deep links for:
- Hotels: MakeMyTrip, Goibibo, Booking.com (prefilling destination, checkin/checkout, guests)
- Trains: IRCTC, ConfirmTkt (prefilling from-station, to-station, date)
- Buses: RedBus (prefilling from-city, to-city, date)

Requires zero external API keys. 100% URL construction with zero crash guarantee.
"""

import re
import json
from datetime import date, timedelta
from typing import Dict, Any, List, Optional
from urllib.parse import quote_plus, quote


# ── Railway Station Code Dictionary (Major Indian Cities & Tech Hubs) ──────
CITY_TO_STATION: Dict[str, str] = {
    "bengaluru": "SBC", "bangalore": "SBC",
    "mysuru": "MYS", "mysore": "MYS",
    "coorg": "MYS", "madikeri": "MYS",
    "chennai": "MAS", "madras": "MAS",
    "delhi": "NDLS", "new delhi": "NDLS",
    "mumbai": "CSMT", "bombay": "CSMT",
    "hyderabad": "SC", "secunderabad": "SC",
    "kolkata": "HWH", "calcutta": "HWH", "howrah": "HWH",
    "pune": "PUNE",
    "goa": "MAO", "panaji": "MAO", "madgaon": "MAO",
    "kochi": "ERS", "cochin": "ERS", "ernakulam": "ERS",
    "thiruvananthapuram": "TVC", "trivandrum": "TVC",
    "coimbatore": "CBE",
    "jaipur": "JP",
    "varanasi": "BSB", "benaras": "BSB",
    "agra": "AGC",
    "ooty": "UAM", "udhagamandalam": "UAM",
    "pondicherry": "PDY", "puducherry": "PDY",
    "shimla": "SML",
    "manali": "CDG",
    "munnar": "AWY",
    "ahmedabad": "ADI",
    "lucknow": "LKO",
    "amritsar": "ASR",
    "mangalore": "MAQ", "mangaluru": "MAQ",
    "kannur": "CAN",
    "udupi": "UD",
    "hampi": "HPT", "hospet": "HPT", "hosapete": "HPT",
    "hubli": "UBL", "hubballi": "UBL", "dharwad": "DWR",
    "ballari": "BAY", "bellary": "BAY",
    "kalaburagi": "KLBG", "gulbarga": "KLBG",
    "vijayapura": "BJP", "bijapur": "BJP",
    "gadag": "GDG", "davangere": "DVG", "davanagere": "DVG",
    "shivamogga": "SMET", "shimoga": "SMET",
    "tumakuru": "TK", "tumkur": "TK",
    "hassan": "HAS", "chitradurga": "CTA", "koppal": "KBL",
    "raichur": "RC", "bagalkot": "BGK", "bidar": "BIDR",
    "karwar": "KAWR", "haveri": "HVR", "mandya": "MYA",
    "puri": "PURI", "bhubaneswar": "BBS", "bhubaneshwar": "BBS",
    "cuttack": "CTC", "vijayawada": "BZA", "visakhapatnam": "VSKP", "vizag": "VSKP",
    "nagpur": "NGP", "patna": "PNBE", "guwahati": "GHY", "ranchi": "RNC", "bhopal": "BPL",
}


# ── Airport IATA Code Dictionary (Major Indian Air Terminals & Hubs) ──────
CITY_TO_AIRPORT: Dict[str, str] = {
    "bengaluru": "BLR", "bangalore": "BLR",
    "mysuru": "MYQ", "mysore": "MYQ",
    "coorg": "MYQ", "madikeri": "MYQ",
    "chennai": "MAA", "madras": "MAA",
    "delhi": "DEL", "new delhi": "DEL",
    "mumbai": "BOM", "bombay": "BOM",
    "hyderabad": "HYD", "secunderabad": "HYD",
    "kolkata": "CCU", "calcutta": "CCU",
    "pune": "PNQ",
    "goa": "GOI", "panaji": "GOI", "madgaon": "GOI", "mopa": "GOX",
    "kochi": "COK", "cochin": "COK",
    "thiruvananthapuram": "TRV", "trivandrum": "TRV",
    "coimbatore": "CJB",
    "jaipur": "JAI",
    "varanasi": "VNS",
    "agra": "AGR",
    "ahmedabad": "AMD",
    "lucknow": "LKO",
    "amritsar": "ATQ",
    "mangalore": "IXE", "mangaluru": "IXE",
    "kannur": "CNN",
    "hubli": "HBX", "hubballi": "HBX",
    "belgaum": "IXG", "belagavi": "IXG",
    "hampi": "VDY", "hospet": "VDY", "bellary": "VDY", "ballari": "VDY",
    "kalaburagi": "GBI", "gulbarga": "GBI",
    "shivamogga": "RQY", "shimoga": "RQY",
    "bidar": "IXX",
    "bhubaneswar": "BBI", "bhubaneshwar": "BBI", "puri": "BBI",
    "vijayawada": "VGA", "visakhapatnam": "VTZ", "vizag": "VTZ",
    "nagpur": "NAG", "patna": "PAT", "guwahati": "GAU", "ranchi": "IXR", "bhopal": "BHO",
}


def get_airport_code(city_name: str, default: str = "") -> str:
    """Resolve city to nearest Airport IATA code using dictionary and location hub resolver."""
    clean = re.sub(r"\s*\([^)]*\)", "", str(city_name or "").strip().lower()).split(",")[0].strip()
    if clean in CITY_TO_AIRPORT:
        return CITY_TO_AIRPORT[clean]
    for k, v in CITY_TO_AIRPORT.items():
        if re.search(rf"\b{re.escape(k)}\b", clean):
            return v
    try:
        from backend.services.transit.location_resolver import resolve_location_hubs
        hub = resolve_location_hubs(clean)
        if hub and hub.get("nearest_airport_code"):
            return str(hub["nearest_airport_code"])
    except Exception:
        pass
    return default or "BLR"


def get_station_code(city_name: str, default: str = "") -> str:
    """Resolve city to nearest Indian Railway station code using dictionary and rail graph resolver."""
    clean = re.sub(r"\s*\([^)]*\)", "", str(city_name or "").strip().lower()).split(",")[0].strip()
    if clean in CITY_TO_STATION:
        return CITY_TO_STATION[clean]
    for k, v in CITY_TO_STATION.items():
        if re.search(rf"\b{re.escape(k)}\b", clean):
            return v
    try:
        from backend.services.transit.rail_network import resolve_city_station
        st = resolve_city_station(clean)
        if st and st.get("code"):
            return str(st["code"])
    except Exception:
        pass
    try:
        from backend.services.transit.location_resolver import resolve_location_hubs
        hub = resolve_location_hubs(clean)
        if hub and hub.get("nearest_station_code"):
            return str(hub["nearest_station_code"])
    except Exception:
        pass
    return default or "SBC"


REDBUS_CITY_SLUGS: Dict[str, str] = {
    "bengaluru": "bangalore", "bangalore": "bangalore",
    "mysuru": "mysore", "mysore": "mysore",
    "mangaluru": "mangalore", "mangalore": "mangalore",
    "hubballi": "hubballi", "hubli": "hubballi",
    "ballari": "ballari", "bellary": "ballari",
    "belagavi": "belagavi", "belgaum": "belagavi",
    "shivamogga": "shivamogga", "shimoga": "shivamogga",
    "kalaburagi": "kalaburagi", "gulbarga": "kalaburagi",
    "vijayapura": "vijayapura", "bijapur": "vijayapura",
    "tumakuru": "tumakuru", "tumkur": "tumakuru",
    "coorg": "madikeri", "madikeri": "madikeri", "kodagu": "madikeri",
    "hampi": "hospet", "hospet": "hospet", "hosapete": "hospet",
    "thiruvananthapuram": "trivandrum", "trivandrum": "trivandrum",
    "kozhikode": "calicut", "calicut": "calicut",
    "puducherry": "pondicherry", "pondicherry": "pondicherry",
    "mumbai": "mumbai", "bombay": "mumbai",
    "new delhi": "delhi", "delhi": "delhi",
    "panaji": "goa", "madgaon": "goa", "goa": "goa",
    "chikmagalur": "chikmagalur", "chikkamagaluru": "chikmagalur",
    "kalasa": "kalasa", "samse": "kalasa", "kudremukh": "kalasa",
    "bhubaneswar": "bhubaneswar", "bhubaneshwar": "bhubaneswar",
    "puri": "puri",
    "visakhapatnam": "visakhapatnam", "vishakhapatnam": "visakhapatnam", "vizag": "visakhapatnam",
    "vijayawada": "vijayawada",
}

_REDBUS_DISPLAY_NAME: Dict[str, str] = {
    "bangalore": "Bangalore",
    "mysore": "Mysore",
    "mangalore": "Mangalore",
    "hubballi": "Hubballi",
    "ballari": "Ballari",
    "belagavi": "Belagavi",
    "shivamogga": "Shivamogga",
    "kalaburagi": "Kalaburagi",
    "vijayapura": "Vijayapura",
    "tumakuru": "Tumakuru",
    "madikeri": "Madikeri",
    "hospet": "Hospet",
    "trivandrum": "Trivandrum",
    "calicut": "Kozhikode",
}


def _build_redbus_url(
    src_city: str,
    dst_city: str,
    date_dd_mm_yyyy: str,
    date_dd_mon_yyyy: str,
) -> str:
    """Build canonical RedBus route URL with prefilled city names and travel date."""
    s_slug = get_city_slug(src_city, default="bangalore")
    d_slug = get_city_slug(dst_city, default="madikeri")
    s_disp = _REDBUS_DISPLAY_NAME.get(s_slug, re.sub(r"\s*\([^)]*\)", "", str(src_city or "")).split(",")[0].strip() or s_slug.title())
    d_disp = _REDBUS_DISPLAY_NAME.get(d_slug, re.sub(r"\s*\([^)]*\)", "", str(dst_city or "")).split(",")[0].strip() or d_slug.title())
    return (
        f"https://www.redbus.in/bus-tickets/{quote_plus(s_slug)}-to-{quote_plus(d_slug)}"
        f"?fromCityName={quote_plus(s_disp)}&toCityName={quote_plus(d_disp)}"
        f"&onward={quote_plus(date_dd_mon_yyyy)}&DOJ={quote_plus(date_dd_mm_yyyy)}"
    )


def _extract_hub_city(hub_name: str, fallback: str = "Bengaluru") -> str:
    """Convert an airport or railway hub label (e.g. 'Kannur Int'l Airport') into its base city name."""
    raw = str(hub_name or "").strip()
    if not raw:
        return fallback
    low = raw.lower()
    special_hubs = {
        "new jalpaiguri": "Siliguri",
        "bagdogra": "Siliguri",
        "jindal vijayanagar": "Hospet",
        "calicut": "Kozhikode",
        "cochin": "Kochi",
        "kempegowda": "Bengaluru",
        "chhatrapati shivaji": "Mumbai",
        "indira gandhi": "Delhi",
        "netaji subhash": "Kolkata",
        "rajiv gandhi": "Hyderabad",
        "dabolim": "Goa",
        "manohar": "Goa",
        "kangra": "Dharamshala",
        "kullu bhuntar": "Kullu",
        "bhopal raja bhoj": "Bhopal",
        "pantnagar": "Haldwani",
        "dehradun jolly grant": "Dehradun",
        "thiruvananthapuram": "Thiruvananthapuram",
    }
    for kw, mapped in special_hubs.items():
        if kw in low:
            return mapped
    cleaned = re.sub(r"\([^)]*\)", "", raw)
    cleaned = re.sub(
        r"\b(?:Int'l|International|Airport|Railway\s+Station|Junction|Terminal|Cantt|Rly|Stn|Bus\s+Stand)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    return cleaned or fallback


def build_ola_uber_deep_links(
    src_city: str,
    dest_city: str,
    s_coords: Optional[tuple] = None,
    d_coords: Optional[tuple] = None,
) -> Dict[str, Any]:
    """Build exact source & destination prefilled deep links and coordinates for Ola Outstation and Uber Intercity."""
    src_clean = str(src_city or "").strip() or "Bengaluru"
    dest_clean = str(dest_city or "").strip() or "Chikmagalur"
    if not (s_coords and d_coords):
        try:
            from backend.agents_models.coord_resolver import resolve_destination_coords
            if not s_coords:
                s_coords = resolve_destination_coords(src_clean)
            if not d_coords:
                d_coords = resolve_destination_coords(dest_clean)
        except Exception:
            pass

    s_lat = float(s_coords[0]) if s_coords and len(s_coords) >= 2 else None
    s_lon = float(s_coords[1]) if s_coords and len(s_coords) >= 2 else None
    d_lat = float(d_coords[0]) if d_coords and len(d_coords) >= 2 else None
    d_lon = float(d_coords[1]) if d_coords and len(d_coords) >= 2 else None

    src_enc = quote(src_clean, safe="")
    dest_enc = quote(dest_clean, safe="")

    if s_lat is not None and s_lon is not None and d_lat is not None and d_lon is not None:
        ola_url = (
            f"https://book.olacabs.com/outstation?"
            f"lat={s_lat}&lng={s_lon}&address={src_enc}"
            f"&drop_lat={d_lat}&drop_lng={d_lon}&drop_address={dest_enc}&category=outstation"
        )
        uber_url = (
            f"https://m.uber.com/ul/?action=setPickup"
            f"&pickup[latitude]={s_lat}&pickup[longitude]={s_lon}"
            f"&pickup[nickname]={src_enc}&pickup[formatted_address]={src_enc}"
            f"&dropoff[latitude]={d_lat}&dropoff[longitude]={d_lon}"
            f"&dropoff[nickname]={dest_enc}&dropoff[formatted_address]={dest_enc}"
        )
    else:
        ola_url = f"https://book.olacabs.com/outstation?address={src_enc}&drop_address={dest_enc}&category=outstation"
        uber_url = (
            f"https://m.uber.com/ul/?action=setPickup"
            f"&pickup[nickname]={src_enc}&pickup[formatted_address]={src_enc}"
            f"&dropoff[nickname]={dest_enc}&dropoff[formatted_address]={dest_enc}"
        )

    return {
        "ola_url": ola_url,
        "uber_url": uber_url,
        "source": src_clean,
        "destination": dest_clean,
        "source_lat": s_lat,
        "source_lon": s_lon,
        "dest_lat": d_lat,
        "dest_lon": d_lon,
    }


def _build_intercity_cab_links(src_city: str, dest_city: str, dist_km: float,
                               trip_badge: str = "") -> List[Dict[str, str]]:
    """Build Ola Outstation, Uber Intercity, and Google Maps Drive links between two overland cities."""
    cab_links: List[Dict[str, str]] = []
    if is_same_place(src_city, dest_city):
        return cab_links
    if dist_km <= 1000.0:
        deep = build_ola_uber_deep_links(src_city, dest_city)
        cab_links.extend([
            {
                "provider": "Ola Outstation",
                "name": "Ola Outstation",
                "url": deep["ola_url"],
                "pickup": deep["source"],
                "dropoff": deep["destination"],
                "pickup_lat": deep["source_lat"],
                "pickup_lon": deep["source_lon"],
                "dropoff_lat": deep["dest_lat"],
                "dropoff_lon": deep["dest_lon"],
                "label": f"Book Ola Outstation ({src_city} → {dest_city})",
                "badge": trip_badge or "Intercity Sedan & SUV",
                "icon": "bi-taxi-front-fill"
            },
            {
                "provider": "Uber Intercity",
                "name": "Uber Intercity",
                "url": deep["uber_url"],
                "pickup": deep["source"],
                "dropoff": deep["destination"],
                "pickup_lat": deep["source_lat"],
                "pickup_lon": deep["source_lon"],
                "dropoff_lat": deep["dest_lat"],
                "dropoff_lon": deep["dest_lon"],
                "label": f"Book Uber Intercity ({src_city} → {dest_city})",
                "badge": trip_badge or f"{src_city} ➔ {dest_city}",
                "icon": "bi-car-front-fill"
            }
        ])

    gmaps_drive_url = (
        f"https://www.google.com/maps/dir/?api=1&origin={quote_plus(src_city)}&destination={quote_plus(dest_city)}&travelmode=driving"
    )
    cab_links.append({
        "provider": "Google Maps Drive",
        "name": "Google Maps Drive",
        "url": gmaps_drive_url,
        "label": f"Open Driving Route ({src_city} → {dest_city})",
        "badge": "Turn-by-Turn Navigation",
        "icon": "bi-geo-alt-fill"
    })
    return cab_links


def get_city_slug(city_name: str, default: str = "bangalore") -> str:
    """Convert city name to canonical RedBus lowercase hyphenated slug."""
    clean = re.sub(r"[^a-zA-Z0-9\s]", "", str(city_name or "")).strip().lower()
    if clean in REDBUS_CITY_SLUGS:
        return REDBUS_CITY_SLUGS[clean]
    for kw, mapped in REDBUS_CITY_SLUGS.items():
        if re.search(rf"\b{re.escape(kw)}\b", clean):
            return mapped
    slug = re.sub(r"\s+", "-", clean)
    return slug if slug else default


def _estimate_offline_corridor_km(src_city: str, dest_city: str) -> float:
    """Fast non-blocking haversine distance estimate (with Indian road factor) between two cities."""
    try:
        import math
        from backend.agents_models.coord_resolver import resolve_destination_coords
        s_coords = resolve_destination_coords(src_city)
        d_coords = resolve_destination_coords(dest_city)
        if s_coords and d_coords:
            s_lat, s_lon = float(s_coords[0]), float(s_coords[1])
            d_lat, d_lon = float(d_coords[0]), float(d_coords[1])
            dlat = math.radians(d_lat - s_lat)
            dlon = math.radians(d_lon - s_lon)
            a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(s_lat)) * math.cos(math.radians(d_lat)) * math.sin(dlon / 2) ** 2
            c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
            return round(6371.0 * c * 1.25, 1)
    except Exception:
        pass
    return 400.0


def _clean_city(city_str: str, default: str = "Bengaluru") -> str:
    """Extract clean city name from comma-separated, nested, or parenthesized location strings."""
    if not city_str:
        return default
    raw = str(city_str).strip()
    low = raw.lower()

    # Canonical city dictionary for subdistricts, abbreviations, and common IT hubs
    city_map = {
        "mumbai": "Mumbai",
        "bombay": "Mumbai",
        "bkc": "Mumbai",
        "bandra": "Mumbai",
        "kurla": "Mumbai",
        "santacruz": "Mumbai",
        "andheri": "Mumbai",
        "colaba": "Mumbai",
        "delhi": "Delhi",
        "new delhi": "Delhi",
        "ncr": "Delhi",
        "gurgaon": "Gurugram",
        "gurugram": "Gurugram",
        "noida": "Noida",
        "bengaluru": "Bengaluru",
        "bangalore": "Bengaluru",
        "whitefield": "Bengaluru",
        "electronic city": "Bengaluru",
        "manyata": "Bengaluru",
        "hebbal": "Bengaluru",
        "jaipur": "Jaipur",
        "goa": "Goa",
        "panaji": "Goa",
        "calangute": "Goa",
        "baga": "Goa",
        "candolim": "Goa",
        "hampi": "Hampi",
        "hospet": "Hampi",
        "hosapete": "Hampi",
        "hubli": "Hubli",
        "hubballi": "Hubli",
        "ballari": "Ballari",
        "bellary": "Ballari",
        "kalaburagi": "Kalaburagi",
        "gulbarga": "Kalaburagi",
        "vijayapura": "Vijayapura",
        "bijapur": "Vijayapura",
        "gadag": "Gadag",
        "davangere": "Davangere",
        "belagavi": "Belagavi",
        "belgaum": "Belagavi",
        "shivamogga": "Shivamogga",
        "shimoga": "Shivamogga",
        "tumakuru": "Tumakuru",
        "tumkur": "Tumakuru",
        "coorg": "Coorg",
        "madikeri": "Coorg",
        "kodagu": "Coorg",
        "mysore": "Mysore",
        "mysuru": "Mysore",
        "chikmagalur": "Chikmagalur",
        "chikkamagaluru": "Chikmagalur",
        "chickmagalur": "Chikmagalur",
        "kudremukh": "Chikmagalur",
        "ooty": "Ooty",
        "udagamandalam": "Ooty",
        "hyderabad": "Hyderabad",
        "hitec city": "Hyderabad",
        "cyberabad": "Hyderabad",
        "pune": "Pune",
        "hinjewadi": "Pune",
        "chennai": "Chennai",
        "tidel park": "Chennai",
        "kolkata": "Kolkata",
        "manali": "Manali",
        "shimla": "Shimla",
        "munnar": "Munnar",
        "kochi": "Kochi",
        "cochin": "Kochi",
        "agra": "Agra",
        "varanasi": "Varanasi",
        "rishikesh": "Rishikesh",
        "pondicherry": "Puducherry",
        "puducherry": "Puducherry",
        "ahmedabad": "Ahmedabad",
        "kozhikode": "Kozhikode",
        "thiruvananthapuram": "Thiruvananthapuram",
        "trivandrum": "Thiruvananthapuram",
        "mangalore": "Mangalore",
        "mangaluru": "Mangalore",
        "chandigarh": "Chandigarh",
        "lucknow": "Lucknow",
        "amritsar": "Amritsar",
        "udaipur": "Udaipur",
        "jaisalmer": "Jaisalmer",
        "jodhpur": "Jodhpur",
        "puri": "Puri",
        "bhubaneswar": "Bhubaneswar",
        "bhubaneshwar": "Bhubaneswar",
        "vijayawada": "Vijayawada",
        "visakhapatnam": "Visakhapatnam",
        "vishakhapatnam": "Visakhapatnam",
        "vizag": "Visakhapatnam",
    }
    for kw, canon in city_map.items():
        if re.search(rf"\b{re.escape(kw)}\b", low):
            return canon

    # Strip parentheses and special characters
    clean = re.sub(r"\s*\([^)]*\)", "", raw).strip()
    if "," in clean:
        parts = [p.strip() for p in clean.split(",") if p.strip()]
        if parts:
            clean = parts[0]
    return clean if clean else default


def normalize_place_key(place_str: str) -> str:
    """Normalize a city or place string to a canonical lowercase key for same-place comparison."""
    if not place_str:
        return ""
    raw = str(place_str).strip().lower()
    if not raw:
        return ""
    cleaned = _clean_city(raw, default="").strip().lower()
    alias_groups = {
        "bangalore": "bengaluru",
        "bengaluru": "bengaluru",
        "blr": "bengaluru",
        "sbc": "bengaluru",
        "mysuru": "mysore",
        "mysore": "mysore",
        "mumbai": "mumbai",
        "bombay": "mumbai",
        "bom": "mumbai",
        "delhi": "delhi",
        "new delhi": "delhi",
        "ncr": "delhi",
        "delhi ncr": "delhi",
        "gurgaon": "gurugram",
        "gurugram": "gurugram",
        "chennai": "chennai",
        "madras": "chennai",
        "kolkata": "kolkata",
        "calcutta": "kolkata",
        "kochi": "kochi",
        "cochin": "kochi",
        "ernakulam": "kochi",
        "hubballi": "hubli",
        "hubli": "hubli",
        "ballari": "ballari",
        "bellary": "ballari",
        "kalaburagi": "kalaburagi",
        "gulbarga": "kalaburagi",
        "mangaluru": "mangalore",
        "mangalore": "mangalore",
        "belagavi": "belgaum",
        "belgaum": "belgaum",
        "shivamogga": "shivamogga",
        "shimoga": "shivamogga",
        "pondicherry": "puducherry",
        "puducherry": "puducherry",
        "thiruvananthapuram": "thiruvananthapuram",
        "trivandrum": "thiruvananthapuram",
        "kozhikode": "kozhikode",
        "calicut": "kozhikode",
        "varanasi": "varanasi",
        "kashi": "varanasi",
        "banaras": "varanasi",
        "madgaon": "goa",
        "goa": "goa",
        "bhubaneswar": "bhubaneswar",
        "bhubaneshwar": "bhubaneswar",
        "puri": "puri",
    }
    key = re.sub(r"\s*\([^)]*\)", "", cleaned).split(",")[0].strip().lower()
    return alias_groups.get(key, key)


def is_same_place(place_a: str, place_b: str) -> bool:
    """Return True if two place strings resolve to the same city/place."""
    k1 = normalize_place_key(place_a)
    k2 = normalize_place_key(place_b)
    return bool(k1 and k2 and k1 == k2)


def _parse_dates(trip: Dict[str, Any]) -> tuple[date, date, int]:
    """Extract start_date, end_date, and num_days safely."""
    start_str = trip.get("start_date") or ""
    try:
        start_d = date.fromisoformat(str(start_str)[:10])
    except Exception:
        start_d = date.today() + timedelta(days=7)

    days = int(trip.get("num_days") or 3)
    if days < 1:
        days = 1

    end_str = trip.get("end_date") or ""
    try:
        end_d = date.fromisoformat(str(end_str)[:10])
    except Exception:
        end_d = start_d + timedelta(days=days)

    if end_d <= start_d:
        end_d = start_d + timedelta(days=max(1, days))

    return start_d, end_d, days


def build_hotel_deep_links(
    hotel_name: str,
    city: str,
    start_date: str = None,
    end_date: str = None,
    num_days: int = 3,
    guests: int = 2,
    hotel_dict: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Build direct booking links ONLY for providers verified/available for the given hotel.
    Supports Booking.com, MakeMyTrip, Agoda, Goibibo, EaseMyTrip, ClearTrip, Yatra,
    Expedia, and Google Hotels (with entity-level deep links where discovered).
    """
    from backend.services.booking.verified_hotels import get_hotel_available_providers
    from backend.services.booking.live_pricing import canonical_google_hotel_query, OTA_PROVIDER_CATALOG

    dest_city = _clean_city(city, default="Coorg")
    try:
        guests_count = int(guests or 2)
        if guests_count < 1:
            guests_count = 1
    except Exception:
        guests_count = 2

    dummy_trip = {"start_date": start_date, "end_date": end_date, "num_days": num_days}
    start_d, end_d, days = _parse_dates(dummy_trip)

    checkin_iso = start_d.isoformat()
    checkout_iso = end_d.isoformat()
    checkin_mmddyyyy = start_d.strftime("%m%d%Y")
    checkout_mmddyyyy = end_d.strftime("%m%d%Y")

    clean_name = re.sub(r"\s*\([^)]*\)", "", str(hotel_name or "").strip()).strip()
    is_city_directory = isinstance(hotel_dict, dict) and bool(hotel_dict.get("google_hotels_query"))
    if is_city_directory:
        search_query = f"{dest_city}"
    elif clean_name:
        if dest_city.lower() in clean_name.lower():
            search_query = clean_name
        else:
            search_query = f"{clean_name}, {dest_city}"
    else:
        search_query = dest_city

    available_providers = get_hotel_available_providers(clean_name, dest_city, hotel_dict=hotel_dict)
    live_ota = (hotel_dict.get("live_ota_links") or {}) if isinstance(hotel_dict, dict) else {}

    # Google Hotels URL: prefer exact verified entity URL or explicit city query
    entity_url = str(hotel_dict.get("google_entity_url") or "").strip() if isinstance(hotel_dict, dict) else ""
    if entity_url and "google.com/travel/hotels/entity/" in entity_url:
        google_url = entity_url
        if "dates=" not in google_url:
            google_url += ("&" if "?" in google_url else "?") + f"dates={checkin_iso},{checkout_iso}"
        if "curr=" not in google_url:
            google_url += "&curr=INR&gl=in"
    elif is_city_directory:
        google_url = (
            f"https://www.google.com/travel/search"
            f"?q={quote_plus(str(hotel_dict.get('google_hotels_query')))}&dates={checkin_iso},{checkout_iso}&curr=INR&gl=in"
        )
    else:
        google_query = canonical_google_hotel_query(clean_name, dest_city)
        google_url = (
            f"https://www.google.com/travel/search"
            f"?q={quote_plus(google_query + (' hotels' if not clean_name else ''))}&dates={checkin_iso},{checkout_iso}&curr=INR&gl=in"
        )

    booking_url = (
        live_ota.get("booking_com")
        or (
            f"https://www.booking.com/searchresults.html"
            f"?ss={quote_plus(search_query)}"
            f"&checkin={checkin_iso}&checkout={checkout_iso}"
            f"&group_adults={guests_count}&no_rooms=1"
        )
    ) if "booking_com" in available_providers else None

    mmt_url = (
        (
            live_ota.get("makemytrip")
            or (hotel_dict.get("makemytrip_url") if isinstance(hotel_dict, dict) else None)
        )
        if "makemytrip" in available_providers
        else None
    )

    display_name = clean_name or dest_city
    providers_list: List[Dict[str, str]] = []
    added_keys = set()

    if booking_url:
        providers_list.append({
            "provider": "Booking.com",
            "name": "Booking.com",
            "url": booking_url,
            "label": f"Book {display_name} on Booking.com",
            "badge": "Verified & Direct",
            "icon": "bi-building"
        })
        added_keys.add("booking_com")

    providers_list.append({
        "provider": "Google Hotels",
        "name": "Google Hotels",
        "url": google_url,
        "label": f"Compare {display_name} on Google Hotels",
        "badge": "Live Rates",
        "icon": "bi-google"
    })
    added_keys.add("google_hotels")

    if mmt_url:
        providers_list.append({
            "provider": "MakeMyTrip",
            "name": "MakeMyTrip",
            "url": mmt_url,
            "label": f"Book {display_name} on MakeMyTrip",
            "badge": "Verified Listing",
            "icon": "bi-box-arrow-up-right"
        })
        added_keys.add("makemytrip")

    for p_key, _, p_label, p_icon, p_badge in OTA_PROVIDER_CATALOG:
        if p_key in added_keys or p_key not in available_providers:
            continue
        p_url = live_ota.get(p_key)
        if p_url:
            providers_list.append({
                "provider": p_label,
                "name": p_label,
                "url": p_url,
                "label": f"Book {display_name} on {p_label}",
                "badge": p_badge,
                "icon": p_icon,
            })
            added_keys.add(p_key)

    return {
        "booking_com": booking_url,
        "primary_url": providers_list[0]["url"],
        "google_hotels": google_url,
        "makemytrip": mmt_url,
        "agoda": live_ota.get("agoda") if "agoda" in added_keys else None,
        "goibibo": live_ota.get("goibibo") if "goibibo" in added_keys else None,
        "easemytrip": live_ota.get("easemytrip") if "easemytrip" in added_keys else None,
        "cleartrip": live_ota.get("cleartrip") if "cleartrip" in added_keys else None,
        "yatra": live_ota.get("yatra") if "yatra" in added_keys else None,
        "expedia": live_ota.get("expedia") if "expedia" in added_keys else None,
        "available_providers": available_providers,
        "providers": providers_list,
        "hotel_name": display_name,
        "city": dest_city,
        "checkin": checkin_iso,
        "checkout": checkout_iso,
        "checkin_mmt": checkin_mmddyyyy,
        "checkout_mmt": checkout_mmddyyyy,
        "checkin_formatted": start_d.strftime("%a, %d %b %Y"),
        "checkout_formatted": end_d.strftime("%a, %d %b %Y"),
        "nights": max(1, (end_d - start_d).days),
        "days": days,
        "guests": guests_count
    }


def get_trip_booking_dates(trip: Dict[str, Any]) -> Dict[str, Any]:
    """Returns standardized check-in/check-out dates in ISO and MMT formats for template rendering."""
    start_d, end_d, days = _parse_dates(trip or {})
    return {
        "checkin_iso": start_d.isoformat(),
        "checkout_iso": end_d.isoformat(),
        "checkin_mmt": start_d.strftime("%m%d%Y"),
        "checkout_mmt": end_d.strftime("%m%d%Y"),
        "checkin_formatted": start_d.strftime("%a, %d %b %Y"),
        "checkout_formatted": end_d.strftime("%a, %d %b %Y"),
        "nights": max(1, (end_d - start_d).days),
        "days": days,
        "guests": int((trip or {}).get("num_travelers") or 2)
    }


def attach_hotel_booking_links(hotels: Any, trip: Dict[str, Any]) -> Any:
    """Syncs live prices + OTA availability first, then attaches verified prefilled booking_links."""
    if not hotels:
        return hotels
    city = trip.get("destination", "Coorg") if isinstance(trip, dict) else "Coorg"
    s_date = trip.get("start_date") if isinstance(trip, dict) else None
    e_date = trip.get("end_date") if isinstance(trip, dict) else None
    days = trip.get("num_days", 3) if isinstance(trip, dict) else 3
    guests = trip.get("num_travelers", 2) if isinstance(trip, dict) else 2

    from backend.services.booking.verified_hotels import sanitize_hotel_dict
    from backend.services.booking.live_pricing import enrich_hotels_with_live_prices

    s_d, e_d, _ = _parse_dates(trip if isinstance(trip, dict) else {})
    enrich_hotels_with_live_prices(
        hotels,
        city=_clean_city(city, default="Coorg"),
        checkin_iso=s_d.isoformat(),
        checkout_iso=e_d.isoformat(),
        guests=int(guests or 2),
    )

    def _enrich_h(h, index=0):
        if isinstance(h, dict) and "name" in h:
            h = sanitize_hotel_dict(h, city, index=index)
            h["booking_links"] = build_hotel_deep_links(
                hotel_name=h.get("name", ""),
                city=city,
                start_date=s_date,
                end_date=e_date,
                num_days=days,
                guests=guests,
                hotel_dict=h
            )
        return h

    if isinstance(hotels, dict):
        for k, v in list(hotels.items()):
            if isinstance(v, list):
                for i in range(len(v)):
                    v[i] = _enrich_h(v[i], index=i)
            elif isinstance(v, dict):
                hotels[k] = _enrich_h(v, index=0)
    elif isinstance(hotels, list):
        for i in range(len(hotels)):
            hotels[i] = _enrich_h(hotels[i], index=i)

    return hotels


def build_booking_links(trip: Dict[str, Any], hotel_name: Optional[str] = None) -> Dict[str, List[Dict[str, str]]]:
    """
    Build structured deep booking links for hotels, trains, and buses.
    Safe against empty or malformed trip data; guaranteed not to raise exceptions.
    """
    if not isinstance(trip, dict):
        trip = {}

    try:
        dest_city = _clean_city(trip.get("destination", "Coorg"), default="Coorg")
        raw_src = trip.get("source")
        if not raw_src and trip.get("itinerary_json"):
            try:
                _it = json.loads(trip["itinerary_json"]) if isinstance(trip["itinerary_json"], str) else (trip["itinerary_json"] or {})
                raw_src = _it.get("transit", {}).get("source") or _it.get("transit", {}).get("origin") or _it.get("source")
            except Exception:
                pass
        if raw_src:
            src_city = _clean_city(raw_src, default="Bengaluru")
        else:
            src_city = "" if is_same_place("Bengaluru", dest_city) else "Bengaluru"
        same_place = (not src_city) or is_same_place(src_city, dest_city)
        guests = int(trip.get("num_travelers") or 2)
        if guests < 1:
            guests = 1

        start_d, end_d, days = _parse_dates(trip)

        # Date string formats
        checkin_iso = start_d.isoformat()
        checkout_iso = end_d.isoformat()

        checkin_mmddyyyy = start_d.strftime("%m%d%Y")
        checkout_mmddyyyy = end_d.strftime("%m%d%Y")

        date_ddmmyyyy = start_d.strftime("%d%m%Y")
        date_dd_mm_yyyy = start_d.strftime("%d-%m-%Y")
        date_dd_mon_yyyy = start_d.strftime("%d-%b-%Y")

        # Resolve hotel name if not explicitly passed
        if not hotel_name:
            hotel_name = trip.get("stay_name") or trip.get("hotel_name")
            if not hotel_name and trip.get("itinerary_json"):
                try:
                    _it = json.loads(trip["itinerary_json"]) if isinstance(trip["itinerary_json"], str) else (trip["itinerary_json"] or {})
                    hotel_name = (_it.get("base_camp_stay") or {}).get("name") or _it.get("stay_name")
                except Exception:
                    pass
            if not hotel_name and isinstance(trip.get("itinerary"), dict):
                hotel_name = (trip["itinerary"].get("base_camp_stay") or {}).get("name") or trip["itinerary"].get("stay_name")

        clean_hotel = str(hotel_name or "").strip()
        if clean_hotel:
            if dest_city.lower() in clean_hotel.lower():
                hotel_query = clean_hotel
            else:
                hotel_query = f"{clean_hotel}, {dest_city}"
        else:
            hotel_query = dest_city

        # ── 1. Hotels Deep Links (Filtered strictly by verified provider availability) ──
        hotel_deep = build_hotel_deep_links(
            hotel_name=clean_hotel,
            city=dest_city,
            start_date=checkin_iso,
            end_date=checkout_iso,
            num_days=days,
            guests=guests
        )
        hotel_links = list(hotel_deep.get("providers") or [])

        # Resolve hub capabilities for accurate transit availability checks
        try:
            from backend.services.transit.location_resolver import resolve_location_hubs
            src_hub = resolve_location_hubs(src_city) if src_city else {}
            dst_hub = resolve_location_hubs(dest_city) if dest_city else {}
        except Exception:
            src_hub, dst_hub = {}, {}

        dist_km = _estimate_offline_corridor_km(src_city, dest_city) if (src_city and not same_place) else 0.0
        non_overland_keywords = ("port blair", "andaman", "nicobar", "lakshadweep", "kavaratti", "havelock")
        is_island_corridor = (
            any(k in src_city.lower() for k in non_overland_keywords)
            or any(k in dest_city.lower() for k in non_overland_keywords)
        )
        no_rail_high_altitude = ("leh", "ladakh", "manali", "kullu", "spiti", "kasol", "gangtok", "shillong", "cherrapunji")

        def _dedupe_links(links: List[Dict[str, Any]], exclude: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
            """Deduplicate booking links by (provider, url) and (provider, pickup, dropoff)."""
            seen_urls = set()
            seen_routes = set()
            for ex in (exclude or []):
                u = str(ex.get("url") or "").strip()
                p = str(ex.get("provider") or "").strip().lower()
                if u:
                    seen_urls.add((p, u))
                pk = str(ex.get("pickup") or "").strip().lower()
                dp = str(ex.get("dropoff") or "").strip().lower()
                if p and pk and dp:
                    seen_routes.add((p, pk, dp))

            out: List[Dict[str, Any]] = []
            for item in (links or []):
                if not isinstance(item, dict):
                    continue
                u = str(item.get("url") or "").strip()
                p = str(item.get("provider") or "").strip().lower()
                pk = str(item.get("pickup") or "").strip().lower()
                dp = str(item.get("dropoff") or "").strip().lower()
                url_key = (p, u)
                route_key = (p, pk, dp) if (p and pk and dp) else None
                if u and url_key in seen_urls:
                    continue
                if route_key and route_key in seen_routes:
                    continue
                if u:
                    seen_urls.add(url_key)
                if route_key:
                    seen_routes.add(route_key)
                out.append(item)
            return out

        hotel_links = _dedupe_links(hotel_links)

        # ── 2. Train Deep Links (Valid rail hubs only; intermediate-hub aware; omit duplicates) ──────
        src_stn = get_station_code(src_city)
        dest_stn = get_station_code(dest_city)
        train_links: List[Dict[str, str]] = []
        rail_disconnected = (
            same_place
            or is_island_corridor
            or not src_stn
            or not dest_stn
            or src_stn == dest_stn
        )
        rail_intermediate_hub = None
        if not rail_disconnected:
            irctc_url = "https://www.irctc.co.in/nget/train-search"
            dest_has_direct_rail = dst_hub.get("has_railway", True)

            # Check whether a direct train exists in the Indian Railways timetable when dest has a station
            has_direct_rail_service = True
            if dest_has_direct_rail:
                try:
                    from backend.services.transit.railway_ai import VERIFIED_IRCTC_CORRIDORS
                    from backend.services.transit.rail_network import find_direct_trains, find_intermediate_rail_hubs
                    if (src_stn, dest_stn) not in VERIFIED_IRCTC_CORRIDORS:
                        direct_list = find_direct_trains(src_stn, dest_stn, max_results=1)
                        if not direct_list:
                            has_direct_rail_service = False
                            inter_list = find_intermediate_rail_hubs(src_stn, dest_stn, max_results=1)
                            if inter_list:
                                rail_intermediate_hub = inter_list[0]
                except Exception:
                    has_direct_rail_service = True

            if rail_intermediate_hub:
                h_code = rail_intermediate_hub["hub_code"]
                confirmtkt_url = (
                    f"https://www.confirmtkt.com/rbooking/trains/from/{quote_plus(src_stn)}/to/{quote_plus(h_code)}/{date_dd_mm_yyyy}"
                )
                railyatri_url = (
                    f"https://www.railyatri.in/trains-between-stations/{quote_plus(src_stn)}-to-{quote_plus(h_code)}"
                )
                train_links = [
                    {
                        "provider": "ConfirmTkt",
                        "name": "ConfirmTkt",
                        "url": confirmtkt_url,
                        "label": f"Search Trains ({src_stn} → {h_code})",
                        "badge": f"{src_stn} ➔ {h_code} (Intermediate Hub)",
                        "icon": "bi-ticket-detailed-fill"
                    },
                    {
                        "provider": "RailYatri",
                        "name": "RailYatri Trains",
                        "url": railyatri_url,
                        "label": f"Live Trains ({src_stn} → {h_code})",
                        "badge": f"{src_stn} ➔ {h_code} Timetable",
                        "icon": "bi-train-freight-front"
                    },
                    {
                        "provider": "IRCTC",
                        "name": "IRCTC Official",
                        "url": irctc_url,
                        "label": "Book on IRCTC Official Portal",
                        "badge": "Govt Ticket Booking",
                        "icon": "bi-train-front-fill"
                    }
                ]
            elif has_direct_rail_service or not dest_has_direct_rail:
                confirmtkt_url = (
                    f"https://www.confirmtkt.com/rbooking/trains/from/{quote_plus(src_stn)}/to/{quote_plus(dest_stn)}/{date_dd_mm_yyyy}"
                )
                railyatri_url = (
                    f"https://www.railyatri.in/trains-between-stations/{quote_plus(src_stn)}-to-{quote_plus(dest_stn)}"
                )
                train_links = [
                    {
                        "provider": "ConfirmTkt",
                        "name": "ConfirmTkt",
                        "url": confirmtkt_url,
                        "label": f"Search Trains ({src_stn} → {dest_stn})",
                        "badge": f"{src_stn} ➔ {dest_stn}" + ("" if dest_has_direct_rail else " (Nearest Railhead)"),
                        "icon": "bi-ticket-detailed-fill"
                    },
                    {
                        "provider": "RailYatri",
                        "name": "RailYatri Trains",
                        "url": railyatri_url,
                        "label": f"Live Trains ({src_stn} → {dest_stn})",
                        "badge": f"{src_stn} ➔ {dest_stn} Timetable",
                        "icon": "bi-train-freight-front"
                    },
                    {
                        "provider": "IRCTC",
                        "name": "IRCTC Official",
                        "url": irctc_url,
                        "label": "Book on IRCTC Official Portal",
                        "badge": "Govt Ticket Booking",
                        "icon": "bi-train-front-fill"
                    }
                ]
            else:
                confirmtkt_url = (
                    f"https://www.confirmtkt.com/rbooking/trains/from/{quote_plus(src_stn)}/to/{quote_plus(dest_stn)}/{date_dd_mm_yyyy}"
                )
                railyatri_url = (
                    f"https://www.railyatri.in/trains-between-stations/{quote_plus(src_stn)}-to-{quote_plus(dest_stn)}"
                )
                train_links = [
                    {
                        "provider": "ConfirmTkt",
                        "name": "ConfirmTkt",
                        "url": confirmtkt_url,
                        "label": f"Search Connecting Trains ({src_stn} → {dest_stn})",
                        "badge": f"{src_stn} ➔ {dest_stn} (Connecting)",
                        "icon": "bi-ticket-detailed-fill"
                    },
                    {
                        "provider": "RailYatri",
                        "name": "RailYatri Trains",
                        "url": railyatri_url,
                        "label": f"Live Trains ({src_stn} → {dest_stn})",
                        "badge": f"{src_stn} ➔ {dest_stn} Timetable",
                        "icon": "bi-train-freight-front"
                    },
                    {
                        "provider": "IRCTC",
                        "name": "IRCTC Official",
                        "url": irctc_url,
                        "label": "Book on IRCTC Official Portal",
                        "badge": "Govt Ticket Booking",
                        "icon": "bi-train-front-fill"
                    }
                ]
        train_links = _dedupe_links(train_links)

        # ── 3. Bus Deep Links (Valid bus hubs, prefilled RedBus + MakeMyTrip Bus) ───
        src_slug = get_city_slug(src_city, default="bangalore")
        dest_slug = get_city_slug(dest_city, default="madikeri")
        bus_links: List[Dict[str, str]] = []
        bus_available = (
            not same_place
            and not is_island_corridor
            and src_hub.get("has_bus", True)
            and dst_hub.get("has_bus", True)
            and src_slug != dest_slug
        )
        if bus_available:
            redbus_url = _build_redbus_url(src_city, dest_city, date_dd_mm_yyyy, date_dd_mon_yyyy)
            bus_links = _dedupe_links([
                {
                    "provider": "RedBus",
                    "name": "RedBus",
                    "url": redbus_url,
                    "label": f"Book Buses on RedBus ({src_city} → {dest_city})",
                    "badge": "State RTC & Private Sleeper",
                    "icon": "bi-bus-front-fill"
                }
            ])

        # ── 4. Flight Deep Links (Real commercial air corridors only) ──────────
        src_air = get_airport_code(src_city)
        dest_air = get_airport_code(dest_city)
        flight_links: List[Dict[str, str]] = []
        flight_corridor_valid = (
            not same_place
            and bool(src_air)
            and bool(dest_air)
            and src_air != dest_air
            and (is_island_corridor or dist_km >= 220)
        )
        if flight_corridor_valid:
            src_air_target = src_city if src_hub.get("has_airport", True) else (src_hub.get("nearest_airport_name") or src_air)
            dst_air_target = dest_city if dst_hub.get("has_airport", True) else (dst_hub.get("nearest_airport_name") or dest_air)
            google_flights_url = (
                f"https://www.google.com/travel/flights?"
                f"q=one+way+flights+from+{quote_plus(src_air_target)}+to+{quote_plus(dst_air_target)}+on+{checkin_iso}&curr=INR&gl=in"
            )
            flight_links.append({
                "provider": "Google Flights",
                "name": "Google Flights",
                "url": google_flights_url,
                "label": f"Search Flights ({src_air} → {dest_air}) on Google",
                "badge": "Live Fares" if dst_hub.get("has_airport", True) else f"To {dest_air} Airport",
                "icon": "bi-airplane-engines-fill"
            })
            # MakeMyTrip + Skyscanner prefilled air links on commercial corridors
            if src_hub.get("has_airport", True) and dst_hub.get("has_airport", True) and dist_km >= 350:
                mmt_flights_url = (
                    f"https://www.makemytrip.com/flight/search?"
                    f"itinerary={src_air}-{dest_air}-{date_ddmmyyyy}&tripType=O&paxType=A-{guests}_C-0_I-0&intl=false&cabinClass=E"
                )
                flight_links.append({
                    "provider": "MakeMyTrip Flights",
                    "name": "MakeMyTrip Flights",
                    "url": mmt_flights_url,
                    "label": "Book Flights on MakeMyTrip",
                    "badge": f"{src_air} ➔ {dest_air} Direct",
                    "icon": "bi-airplane-fill"
                })
                sky_date = start_d.strftime("%y%m%d")
                flight_links.append({
                    "provider": "Skyscanner",
                    "name": "Skyscanner Flights",
                    "url": f"https://www.skyscanner.co.in/transport/flights/{src_air.lower()}/{dest_air.lower()}/{sky_date}/?adults={guests}",
                    "label": f"Compare {src_air} → {dest_air} on Skyscanner",
                    "badge": f"{src_air} ➔ {dest_air} Compare",
                    "icon": "bi-airplane"
                })
        flight_links = _dedupe_links(flight_links)

        # ── 5. Car / Outstation Cab Deep Links (Drivable overland corridors only) ──
        cab_links: List[Dict[str, str]] = []
        if not same_place and not is_island_corridor:
            cab_links = _dedupe_links(_build_intercity_cab_links(src_city, dest_city, dist_km))

        # ── 6. Intermediate Bus & Cab Adjustments (when no direct train / flight / bus) ──
        def _build_hub_transfer_links(hub_city: str, target_city: str, leg_dist: float,
                                      leg_hrs: float, cab_est: int, has_bus_conn: bool = True) -> List[Dict[str, str]]:
            t_links: List[Dict[str, str]] = []
            h_slug = get_city_slug(hub_city, default="bangalore")
            t_slug = get_city_slug(target_city, default="madikeri")
            if has_bus_conn and h_slug != t_slug and not is_island_corridor:
                t_links.append({
                    "provider": "RedBus",
                    "name": f"Connecting Bus ({hub_city} → {target_city})",
                    "url": _build_redbus_url(hub_city, target_city, date_dd_mm_yyyy, date_dd_mon_yyyy),
                    "label": f"Connecting Bus: {hub_city} → {target_city}",
                    "badge": f"~{int(round(leg_dist))} km · RTC / Bus" if leg_dist else "Connecting Bus",
                    "icon": "bi-bus-front-fill",
                    "pickup": hub_city,
                    "dropoff": target_city,
                })
            if not is_island_corridor and not is_same_place(hub_city, target_city):
                badge_txt = f"~{int(round(leg_dist))} km · ₹{cab_est:,}" if (leg_dist and cab_est) else f"{hub_city} ➔ {target_city}"
                for cl in _build_intercity_cab_links(hub_city, target_city, leg_dist or 50.0, trip_badge=badge_txt):
                    if cl["provider"] == "Google Maps Drive":
                        cl["name"] = f"Transfer Route ({hub_city} → {target_city})"
                        cl["pickup"] = hub_city
                        cl["dropoff"] = target_city
                    else:
                        cl["name"] = f"{cl['provider']} ({hub_city} → {target_city})"
                    t_links.append(cl)
            return _dedupe_links(t_links)

        intermediate_by_mode: Dict[str, Dict[str, Any]] = {}
        if not same_place and not is_island_corridor:
            # A) Train adjustments: disconnected OR intermediate rail station OR no rail at destination -> Bus/Cab
            if rail_disconnected:
                fb_train_links = _dedupe_links(list(bus_links) + list(cab_links), exclude=train_links)
                intermediate_by_mode["train"] = {
                    "needed": True,
                    "fallback_only": True,
                    "notice": f"No direct train operates between {src_city} and {dest_city}. Adjusted with intercity Bus & Cab options.",
                    "links": fb_train_links
                }
            elif rail_intermediate_hub:
                ih_city = rail_intermediate_hub["hub_city"]
                ih_code = rail_intermediate_hub["hub_code"]
                ih_name = rail_intermediate_hub["hub_name"]
                r_dist = float(rail_intermediate_hub["transfer_road_km"])
                r_hrs = float(rail_intermediate_hub["transfer_hours"])
                r_cab = round((max(r_dist, 45.0) * 14.0 + 180 + round(r_dist * 1.25)) * 1.05)
                r_bus = max(60, round(r_dist * 1.85))
                conn_links = _dedupe_links(
                    _build_hub_transfer_links(ih_city, dest_city, r_dist, r_hrs, r_cab, dst_hub.get("has_bus", True)),
                    exclude=train_links,
                )
                intermediate_by_mode["train"] = {
                    "needed": True,
                    "fallback_only": False,
                    "hub_name": ih_name,
                    "hub_code": ih_code,
                    "hub_city": ih_city,
                    "dist_km": r_dist,
                    "hours": r_hrs,
                    "cab_cost": r_cab,
                    "bus_cost": r_bus,
                    "notice": (
                        f"No direct train operates between {src_city} ({src_stn}) and {dest_city} ({dest_stn}). "
                        f"Train reaches intermediate station {ih_city} ({ih_code}), adjusted with {int(round(r_dist))} km ({r_hrs}h) connecting bus or cab."
                    ),
                    "links": conn_links
                }
            elif not dst_hub.get("has_railway", True):
                rail_hub_city = _extract_hub_city(dst_hub.get("nearest_station_name", ""), fallback=dest_city)
                r_dist = float(dst_hub.get("rail_dist_km") or 0)
                r_hrs = float(dst_hub.get("rail_transfer_hours") or 0)
                r_cab = int(dst_hub.get("rail_transfer_cab_cost") or 0)
                conn_links = _dedupe_links(
                    _build_hub_transfer_links(rail_hub_city, dest_city, r_dist, r_hrs, r_cab, dst_hub.get("has_bus", True)),
                    exclude=train_links,
                )
                intermediate_by_mode["train"] = {
                    "needed": True,
                    "fallback_only": False,
                    "hub_name": dst_hub.get("nearest_station_name", ""),
                    "hub_code": dest_stn,
                    "hub_city": rail_hub_city,
                    "dist_km": r_dist,
                    "hours": r_hrs,
                    "cab_cost": r_cab,
                    "notice": f"No direct railway station in {dest_city}. Train arrives at {dst_hub.get('nearest_station_name', dest_stn)} ({dest_stn}), adjusted with {int(round(r_dist)) if r_dist else ''} km ({r_hrs}h) connecting bus or cab.",
                    "links": conn_links
                }

            # B) Flight adjustments: either no commercial flight corridor OR destination has no airport -> Bus/Cab
            if not flight_corridor_valid:
                fb_flight_links = _dedupe_links(list(bus_links) + list(cab_links), exclude=flight_links)
                intermediate_by_mode["flight"] = {
                    "needed": True,
                    "fallback_only": True,
                    "notice": f"No direct commercial flights operate on {src_city} → {dest_city}. Adjusted with intercity Bus & Cab options.",
                    "links": fb_flight_links
                }
            elif not dst_hub.get("has_airport", True):
                air_hub_city = _extract_hub_city(dst_hub.get("nearest_airport_name", ""), fallback=dest_city)
                a_dist = float(dst_hub.get("airport_dist_km") or 0)
                a_hrs = float(dst_hub.get("airport_transfer_hours") or 0)
                a_cab = int(dst_hub.get("airport_transfer_cab_cost") or 0)
                conn_links = _dedupe_links(
                    _build_hub_transfer_links(air_hub_city, dest_city, a_dist, a_hrs, a_cab, dst_hub.get("has_bus", True)),
                    exclude=flight_links,
                )
                intermediate_by_mode["flight"] = {
                    "needed": True,
                    "fallback_only": False,
                    "hub_name": dst_hub.get("nearest_airport_name", ""),
                    "hub_code": dest_air,
                    "hub_city": air_hub_city,
                    "dist_km": a_dist,
                    "hours": a_hrs,
                    "cab_cost": a_cab,
                    "notice": f"No commercial airport in {dest_city}. Flight lands at {dst_hub.get('nearest_airport_name', dest_air)} ({dest_air}), adjusted with {int(round(a_dist)) if a_dist else ''} km ({a_hrs}h) transfer bus or cab.",
                    "links": conn_links
                }

            # C) Bus adjustments: if no direct bus route -> Cab (and Rail if available)
            if not bus_available:
                fb_bus_links = _dedupe_links(list(cab_links) + list(train_links), exclude=bus_links)
                intermediate_by_mode["bus"] = {
                    "needed": True,
                    "fallback_only": True,
                    "notice": f"No direct bus corridor available between {src_city} and {dest_city}. Adjusted with Outstation Cab & alternate transit options.",
                    "links": fb_bus_links
                }

        # Resolve mode
        raw_mode = str(
            trip.get("transport") or
            trip.get("transit_mode") or
            ""
        ).strip().lower()

        if any(w in raw_mode for w in ["train", "rail"]):
            resolved_mode = "train"
            active_transit = train_links
        elif any(w in raw_mode for w in ["bus", "ksrtc", "coach", "rtc"]):
            resolved_mode = "bus"
            active_transit = bus_links
        elif any(w in raw_mode for w in ["flight", "air", "plane"]):
            resolved_mode = "flight"
            active_transit = flight_links
        elif any(w in raw_mode for w in ["car", "cab", "drive", "taxi"]):
            resolved_mode = "car"
            active_transit = cab_links
        else:
            resolved_mode = "train"
            active_transit = train_links

        active_intermediate = intermediate_by_mode.get(
            resolved_mode,
            {"needed": False, "fallback_only": False, "notice": "", "links": []}
        )

        if same_place:
            train_links = []
            bus_links = []
            flight_links = []
            cab_links = []
            active_transit = []
            intermediate_by_mode = {}
            active_intermediate = {"needed": False, "fallback_only": False, "notice": "", "links": []}

        copy_text = (
            f"📍 Destination: {dest_city} | 📅 Check-in: {start_d.strftime('%d-%m-%Y')} | Check-out: {end_d.strftime('%d-%m-%Y')} ({days}D/{max(1, days-1)}N) | 👥 Travelers: {guests}"
            if same_place
            else f"📍 Destination: {dest_city} | 📅 Check-in: {start_d.strftime('%d-%m-%Y')} | Check-out: {end_d.strftime('%d-%m-%Y')} ({days}D/{max(1, days-1)}N) | 👥 Travelers: {guests} | 🚆 From: {src_city}"
        )

        return {
            "hotels": hotel_links,
            "trains": train_links,
            "buses": bus_links,
            "flights": flight_links,
            "cabs": cab_links,
            "mode": resolved_mode,
            "same_place": same_place,
            "transit_links": active_transit,
            "intermediate": active_intermediate,
            "intermediate_by_mode": intermediate_by_mode,
            "copyable_text": copy_text,
            "summary": {
                "destination": dest_city,
                "source": src_city,
                "same_place": same_place,
                "mode": resolved_mode,
                "checkin": checkin_iso,
                "checkout": checkout_iso,
                "checkin_formatted": start_d.strftime("%a, %d %b %Y"),
                "checkout_formatted": end_d.strftime("%a, %d %b %Y"),
                "days": days,
                "nights": max(1, days - 1),
                "guests": guests,
                "copyable_text": copy_text
            }
        }

    except Exception as e:
        # Zero crash fallback: return valid non-broken portals only
        return {
            "hotels": [
                {
                    "provider": "Google Hotels",
                    "name": "Google Hotels",
                    "url": "https://www.google.com/travel/search?q=hotels+in+India",
                    "label": "Search Hotels on Google Hotels",
                    "badge": "Live Rates",
                    "icon": "bi-google"
                }
            ],
            "trains": [
                {
                    "provider": "ConfirmTkt",
                    "name": "ConfirmTkt",
                    "url": "https://www.confirmtkt.com/",
                    "label": "Search Trains on ConfirmTkt",
                    "badge": "Live Seat Probability",
                    "icon": "bi-train-front-fill"
                }
            ],
            "buses": [
                {
                    "provider": "RedBus",
                    "name": "RedBus",
                    "url": "https://www.redbus.in/",
                    "label": "Search Buses on RedBus",
                    "badge": "State RTC & Private",
                    "icon": "bi-bus-front-fill"
                }
            ],
            "flights": [
                {
                    "provider": "Google Flights",
                    "name": "Google Flights",
                    "url": "https://www.google.com/travel/flights",
                    "label": "Search Flights on Google Flights",
                    "badge": "Live Flight Tracker",
                    "icon": "bi-airplane-engines-fill"
                }
            ],
            "cabs": [
                {
                    "provider": "Google Maps Drive",
                    "name": "Google Maps Drive",
                    "url": "https://www.google.com/maps",
                    "label": "Open Google Maps Navigation",
                    "badge": "Turn-by-Turn Navigation",
                    "icon": "bi-geo-alt-fill"
                }
            ],
            "mode": "train",
            "intermediate": {"needed": False, "fallback_only": False, "notice": "", "links": []},
            "intermediate_by_mode": {},
            "transit_links": [
                {
                    "provider": "ConfirmTkt",
                    "name": "ConfirmTkt",
                    "url": "https://www.confirmtkt.com/",
                    "label": "Search Trains on ConfirmTkt",
                    "badge": "Live Seat Probability",
                    "icon": "bi-train-front-fill"
                }
            ],
            "summary": {"destination": "India", "source": "Bengaluru", "checkin": "", "checkout": "", "guests": 2}
        }
