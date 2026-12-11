"""
TravelPlannerAgent - Indian Railways Graph & Intermediate Hub Resolver
Uses DataMeet Indian Railways datasets (stations.json: 8,990 stations, schedules.json: 5,208 trains)
to resolve city station codes, detect direct train connectivity, discover optimal intermediate
stations (e.g. Hubli -> Bhubaneswar -> Puri) when no direct train exists, and find 2-train
interchange alternatives with strict deduplication.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "indian_railways"
_STATIONS_PATH = _DATA_DIR / "stations.json"
_SCHEDULES_PATH = _DATA_DIR / "schedules.json"

# Canonical city -> primary railway station code overrides
CITY_STATION_OVERRIDES: Dict[str, str] = {
    "hubli": "UBL",
    "hubballi": "UBL",
    "dharwad": "DWR",
    "dharwar": "DWR",
    "puri": "PURI",
    "bhubaneswar": "BBS",
    "bhubaneshwar": "BBS",
    "khurda": "KUR",
    "khurda road": "KUR",
    "cuttack": "CTC",
    "bengaluru": "SBC",
    "bangalore": "SBC",
    "mysuru": "MYS",
    "mysore": "MYS",
    "mangaluru": "MAQ",
    "mangalore": "MAQ",
    "chennai": "MAS",
    "madras": "MAS",
    "mumbai": "CSMT",
    "bombay": "CSMT",
    "delhi": "NDLS",
    "new delhi": "NDLS",
    "kolkata": "HWH",
    "calcutta": "HWH",
    "howrah": "HWH",
    "hyderabad": "SC",
    "secunderabad": "SC",
    "pune": "PUNE",
    "goa": "MAO",
    "madgaon": "MAO",
    "panaji": "MAO",
    "kochi": "ERS",
    "cochin": "ERS",
    "ernakulam": "ERS",
    "thiruvananthapuram": "TVC",
    "trivandrum": "TVC",
    "coimbatore": "CBE",
    "jaipur": "JP",
    "varanasi": "BSB",
    "agra": "AGC",
    "ahmedabad": "ADI",
    "lucknow": "LKO",
    "amritsar": "ASR",
    "vijayawada": "BZA",
    "visakhapatnam": "VSKP",
    "vishakhapatnam": "VSKP",
    "vizag": "VSKP",
    "tirupati": "TPTY",
    "nagpur": "NGP",
    "patna": "PNBE",
    "guwahati": "GHY",
    "ranchi": "RNC",
    "bhopal": "BPL",
    "indore": "INDB",
    "surat": "ST",
    "vadodara": "BRC",
    "udaipur": "UDZ",
    "jodhpur": "JU",
    "jaisalmer": "JSM",
    "madurai": "MDU",
    "rameswaram": "RMM",
    "kanyakumari": "CAPE",
    "pondicherry": "PDY",
    "puducherry": "PDY",
    "chandigarh": "CDG",
    "dehradun": "DDN",
    "haridwar": "HW",
    "rishikesh": "YNRK",
    "shimla": "SML",
    "kalka": "KLK",
    "jammu": "JAT",
    "hampi": "HPT",
    "hospet": "HPT",
    "hosapete": "HPT",
    "ballari": "BAY",
    "bellary": "BAY",
    "kalaburagi": "KLBG",
    "gulbarga": "KLBG",
    "vijayapura": "BJP",
    "bijapur": "BJP",
    "gadag": "GDG",
    "davangere": "DVG",
    "davanagere": "DVG",
    "shivamogga": "SMET",
    "shimoga": "SMET",
    "tumakuru": "TK",
    "tumkur": "TK",
    "hassan": "HAS",
    "chitradurga": "CTA",
    "koppal": "KBL",
    "raichur": "RC",
    "bagalkot": "BGK",
    "bidar": "BIDR",
    "karwar": "KAWR",
    "haveri": "HVR",
    "mandya": "MYA",
    "belgaum": "BGM",
    "belagavi": "BGM",
    "udupi": "UD",
    "gokarna": "GOK",
    "sakleshpur": "SKLR",
    "chikmagalur": "CMGR",
    "chikkamagaluru": "CMGR",
    "ooty": "UAM",
    "udhagamandalam": "UAM",
    "mettupalayam": "MTP",
    "kadur": "DRU",
    "birur": "RRB",
    "arsikere": "ASK",
    "vasco": "VSG",
    "vasco da gama": "VSG",
    "raipur": "R",
    "bilaspur": "BSP",
    "tatanagar": "TATA",
    "berhampur": "BAM",
    "brahmapur": "BAM",
    "prayagraj": "PRYJ",
    "allahabad": "PRYJ",
    "ayodhya": "AY",
    "chhatrapati sambhajinagar": "AWB",
    "aurangabad": "AWB",
    "kozhikode": "CLT",
    "calicut": "CLT",
    "kannur": "CAN",
    "thrissur": "TCR",
    "kollam": "QLN",
    "palakkad": "PGT",
    "salem": "SA",
    "tiruchirappalli": "TPJ",
    "trichy": "TPJ",
    "erode": "ED",
    "vellore": "KPD",
    "nashik": "NK",
    "kolhapur": "KOP",
    "solapur": "SUR",
    "jabalpur": "JBP",
    "gwalior": "GWL",
    "kota": "KOTA",
    "ajmer": "AII",
    "bikaner": "BKN",
    "kanpur": "CNB",
    "gorakhpur": "GKP",
    "dhanbad": "DHN",
    "rourkela": "ROU",
    "sambalpur": "SBP",
    "guntur": "GNT",
    "warangal": "WL",
    "nizamabad": "NZB",
    "rajahmundry": "RJY",
    "nellore": "NLR",
    "kurnool": "KRNT",
}

# Sister/terminal station codes within the same metro rail cluster
METRO_STATION_CLUSTERS: Dict[str, Tuple[str, ...]] = {
    "SBC": ("SBC", "YPR", "BNC", "KJM", "SMVB"),
    "YPR": ("SBC", "YPR", "BNC", "KJM", "SMVB"),
    "BNC": ("SBC", "YPR", "BNC", "KJM", "SMVB"),
    "CSMT": ("CSMT", "CSTM", "DR", "LTT", "BDTS", "BCT", "MMCT", "KYN", "TNA"),
    "CSTM": ("CSMT", "CSTM", "DR", "LTT", "BDTS", "BCT", "MMCT", "KYN", "TNA"),
    "LTT": ("CSMT", "CSTM", "DR", "LTT", "BDTS", "BCT", "MMCT", "KYN", "TNA"),
    "NDLS": ("NDLS", "DLI", "NZM", "ANVT", "DEE"),
    "DLI": ("NDLS", "DLI", "NZM", "ANVT", "DEE"),
    "DEL": ("NDLS", "DLI", "NZM", "ANVT", "DEE"),
    "NZM": ("NDLS", "DLI", "NZM", "ANVT", "DEE"),
    "HWH": ("HWH", "SDAH", "SHM", "KOAA"),
    "SDAH": ("HWH", "SDAH", "SHM", "KOAA"),
    "SC": ("SC", "HYB", "KCG", "LPI"),
    "HYB": ("SC", "HYB", "KCG", "LPI"),
    "MAS": ("MAS", "MS", "TBM"),
    "MS": ("MAS", "MS", "TBM"),
    "BBS": ("BBS", "BBSN"),
    "MAO": ("MAO", "VSG", "KRMI"),
    "VSG": ("MAO", "VSG", "KRMI"),
}

# Major railway & intercity transport hub codes (receive priority over small suburban halts)
MAJOR_INTERMEDIATE_HUBS = {
    "BBS", "VSKP", "BZA", "SC", "SBC", "YPR", "MAS", "HWH", "PUNE", "CSMT", "CSTM",
    "LTT", "NDLS", "NZM", "NGP", "ADI", "BRC", "ST", "JP", "LKO", "CNB", "PNBE",
    "GHY", "NJP", "CBE", "MYS", "MAQ", "MAO", "ERS", "TVC", "MDU", "R", "BSP",
    "TATA", "JSG", "CTC", "KUR", "BPL", "ET", "JBP", "KGP", "KOTA", "AGC", "BSB",
    "PRYJ", "ALD", "GKP", "DRU", "UBL", "DWR", "BGM", "CDG", "UMB", "LDH", "JAT",
    "UDR", "UDZ", "JU", "KTYM", "CLT", "CAN", "TPTY", "GNT", "RTM", "KYN", "DD",
}

# Friendly human-readable city names for common station codes
STATION_CODE_TO_CITY: Dict[str, str] = {
    "UBL": "Hubli",
    "DWR": "Dharwad",
    "PURI": "Puri",
    "BBS": "Bhubaneswar",
    "BBSN": "Bhubaneswar",
    "KUR": "Khurda Road",
    "CTC": "Cuttack",
    "BAM": "Berhampur",
    "VSKP": "Visakhapatnam",
    "BZA": "Vijayawada",
    "SC": "Hyderabad",
    "HYB": "Hyderabad",
    "KCG": "Hyderabad",
    "SBC": "Bengaluru",
    "YPR": "Bengaluru",
    "BNC": "Bengaluru",
    "MYS": "Mysuru",
    "CBE": "Coimbatore",
    "MTP": "Mettupalayam",
    "MAS": "Chennai",
    "MS": "Chennai",
    "HWH": "Kolkata",
    "SDAH": "Kolkata",
    "SHM": "Kolkata",
    "PUNE": "Pune",
    "CSMT": "Mumbai",
    "CSTM": "Mumbai",
    "LTT": "Mumbai",
    "DR": "Mumbai",
    "BDTS": "Mumbai",
    "NDLS": "New Delhi",
    "DLI": "Delhi",
    "NZM": "New Delhi",
    "MAO": "Madgaon",
    "VSG": "Vasco Da Gama",
    "MAQ": "Mangaluru",
    "MAJN": "Mangaluru",
    "ERS": "Kochi",
    "TVC": "Thiruvananthapuram",
    "CLT": "Kozhikode",
    "NGP": "Nagpur",
    "ADI": "Ahmedabad",
    "BRC": "Vadodara",
    "ST": "Surat",
    "JP": "Jaipur",
    "LKO": "Lucknow",
    "PNBE": "Patna",
    "GHY": "Guwahati",
    "NJP": "Siliguri",
    "DRU": "Kadur",
    "BPL": "Bhopal",
    "ET": "Itarsi",
    "R": "Raipur",
    "BSP": "Bilaspur",
    "JSG": "Jharsuguda",
    "TPTY": "Tirupati",
}

_INDEX: Optional[Dict[str, Any]] = None


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    return 6371.0 * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _clean_place(name: str) -> str:
    raw = str(name or "").strip().lower()
    raw = re.sub(r"\([^)]*\)", "", raw)
    raw = raw.split(",")[0].strip()
    raw = re.sub(r"\b(?:junction|jn|railway\s+station|station|terminal|cantt|city)\b", "", raw).strip()
    return re.sub(r"\s+", " ", raw)


def _normalize_train_number(num: Any) -> str:
    s = str(num or "").strip().upper()
    if s.endswith("-SLIP"):
        s = s[:-5]
    return s


def _station_display_name(code: str, raw_name: str = "") -> str:
    c = (code or "").upper()
    if c in STATION_CODE_TO_CITY:
        base = STATION_CODE_TO_CITY[c]
        if raw_name and ("JN" in raw_name.upper() or "JUNCTION" in raw_name.upper()):
            return f"{base} Junction"
        return f"{base} Railway Station" if base.lower() not in raw_name.lower() else raw_name.title()
    return (raw_name or c).title()


def _hub_city_name(code: str, raw_name: str = "") -> str:
    c = (code or "").upper()
    if c in STATION_CODE_TO_CITY:
        return STATION_CODE_TO_CITY[c]
    cleaned = _clean_place(raw_name)
    return cleaned.title() if cleaned else c


def _load_index() -> Dict[str, Any]:
    global _INDEX
    if _INDEX is not None:
        return _INDEX

    stations: Dict[str, Dict[str, Any]] = {}
    coord_to_code: Dict[Tuple[float, float], str] = {}
    name_to_codes: Dict[str, List[str]] = {}

    if _STATIONS_PATH.exists():
        try:
            with open(_STATIONS_PATH, "r", encoding="utf-8") as f:
                st_features = json.load(f).get("features", [])
            for feat in st_features:
                props = feat.get("properties") or {}
                geom = feat.get("geometry") or {}
                code = str(props.get("code") or "").strip().upper()
                if not code or code.startswith(("XX-", "YY-")):
                    continue
                coords = geom.get("coordinates")
                if not coords or len(coords) < 2:
                    continue
                lon, lat = float(coords[0]), float(coords[1])
                raw_name = str(props.get("name") or code).strip()
                stations[code] = {
                    "code": code,
                    "name": raw_name,
                    "state": props.get("state"),
                    "zone": props.get("zone"),
                    "lat": lat,
                    "lon": lon,
                }
                coord_to_code[(round(lon, 4), round(lat, 4))] = code
                clean_nm = _clean_place(raw_name)
                if clean_nm:
                    name_to_codes.setdefault(clean_nm, []).append(code)
        except Exception:
            pass

    trains: List[Dict[str, Any]] = []
    station_trains: Dict[str, List[Tuple[int, int]]] = {}

    if _SCHEDULES_PATH.exists():
        try:
            with open(_SCHEDULES_PATH, "r", encoding="utf-8") as f:
                sc_features = json.load(f).get("features", [])
            for feat in sc_features:
                props = feat.get("properties") or {}
                coords = (feat.get("geometry") or {}).get("coordinates") or []
                stops: List[str] = []
                stop_coord_idx: Dict[str, int] = {}
                cum_dist: List[float] = [0.0]

                for i, pt in enumerate(coords):
                    lon, lat = float(pt[0]), float(pt[1])
                    if i > 0:
                        prev_lon, prev_lat = float(coords[i - 1][0]), float(coords[i - 1][1])
                        cum_dist.append(cum_dist[-1] + _haversine_km(prev_lat, prev_lon, lat, lon))
                    c = coord_to_code.get((round(lon, 4), round(lat, 4)))
                    if c and c not in stop_coord_idx:
                        stop_coord_idx[c] = i
                        stops.append(c)

                fc = str(props.get("from_station_code") or "").strip().upper()
                tc = str(props.get("to_station_code") or "").strip().upper()
                if fc:
                    if fc in stops:
                        stops.remove(fc)
                    stops.insert(0, fc)
                    stop_coord_idx.setdefault(fc, 0)
                if tc:
                    if tc in stops:
                        stops.remove(tc)
                    stops.append(tc)
                    stop_coord_idx.setdefault(tc, max(0, len(coords) - 1))

                if not stops:
                    continue

                t_idx = len(trains)
                trains.append({
                    "props": props,
                    "stops": stops,
                    "stop_coord_idx": stop_coord_idx,
                    "cum_dist": cum_dist,
                    "total_geo_km": cum_dist[-1] if cum_dist else 0.0,
                })
                for pos, s_code in enumerate(stops):
                    station_trains.setdefault(s_code, []).append((t_idx, pos))
        except Exception:
            pass

    _INDEX = {
        "stations": stations,
        "name_to_codes": name_to_codes,
        "trains": trains,
        "station_trains": station_trains,
    }
    return _INDEX


def _parse_hhmm_to_mins(time_str: str, default_mins: int = 480) -> int:
    try:
        parts = str(time_str or "").strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return default_mins


def _fmt_mins(total_mins: int) -> str:
    m = total_mins % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


def _fmt_duration(mins: int) -> str:
    mins = max(15, int(round(mins)))
    return f"{mins // 60}h {mins % 60:02d}m"


def resolve_city_station(city_name: str) -> Optional[Dict[str, Any]]:
    """Resolve an Indian city/place name to its primary station entry from stations.json."""
    idx = _load_index()
    stations = idx["stations"]
    station_trains = idx["station_trains"]
    name_to_codes = idx["name_to_codes"]

    raw_upper = str(city_name or "").strip().upper()
    if raw_upper in stations:
        s = stations[raw_upper]
        return {**s, "city": _hub_city_name(raw_upper, s["name"]), "degree": len(station_trains.get(raw_upper, []))}

    clean = _clean_place(city_name)
    if not clean:
        return None

    # 1. Explicit override map
    if clean in CITY_STATION_OVERRIDES:
        code = CITY_STATION_OVERRIDES[clean]
        if code in stations:
            s = stations[code]
            return {**s, "city": _hub_city_name(code, s["name"]), "degree": len(station_trains.get(code, []))}
        return {
            "code": code,
            "name": _station_display_name(code, clean),
            "city": _hub_city_name(code, clean),
            "lat": None,
            "lon": None,
            "degree": len(station_trains.get(code, [])),
        }

    # 2. Exact clean name match in stations.json (prefer highest train count)
    candidates: List[str] = list(name_to_codes.get(clean, []))
    if not candidates:
        for nm, codes in name_to_codes.items():
            if clean == nm or (len(clean) >= 4 and (nm.startswith(clean + " ") or clean in nm.split())):
                candidates.extend(codes)

    if candidates:
        best_code = max(
            set(candidates),
            key=lambda c: (1 if c in MAJOR_INTERMEDIATE_HUBS else 0, len(station_trains.get(c, []))),
        )
        s = stations[best_code]
        return {**s, "city": _hub_city_name(best_code, s["name"]), "degree": len(station_trains.get(best_code, []))}

    # 3. Geospatial nearest operational station fallback using city coordinates
    try:
        from backend.agents_models.coord_resolver import resolve_destination_coords
        coords = resolve_destination_coords(city_name)
        if coords:
            c_lat, c_lon = float(coords[0]), float(coords[1])
            best_near = None
            best_score = float("inf")
            for c_code, s_info in stations.items():
                deg = len(station_trains.get(c_code, []))
                if deg == 0:
                    continue
                s_lat, s_lon = s_info.get("lat"), s_info.get("lon")
                if s_lat is None or s_lon is None:
                    continue
                dist = _haversine_km(c_lat, c_lon, float(s_lat), float(s_lon))
                if dist <= 120.0:
                    # Prefer close stations with higher traffic
                    score = dist - (min(deg, 80) * 0.15)
                    if score < best_score:
                        best_score = score
                        best_near = (c_code, s_info, deg, dist)
            if best_near:
                c_code, s_info, deg, _ = best_near
                return {**s_info, "city": _hub_city_name(c_code, s_info["name"]), "degree": deg}
    except Exception:
        pass

    return None


def get_station_coords(station_code: str) -> Optional[Tuple[float, float]]:
    idx = _load_index()
    s = idx["stations"].get((station_code or "").strip().upper())
    if s and s.get("lat") is not None and s.get("lon") is not None:
        return (float(s["lat"]), float(s["lon"]))
    return None


def _expand_cluster(code: str) -> Tuple[str, ...]:
    c = (code or "").strip().upper()
    return METRO_STATION_CLUSTERS.get(c, (c,)) if c else ()


def _interpolate_segment(train_entry: Dict[str, Any], board_code: str, alight_code: str) -> Dict[str, Any]:
    props = train_entry["props"]
    stop_coord_idx = train_entry["stop_coord_idx"]
    cum_dist = train_entry["cum_dist"]
    total_geo = train_entry["total_geo_km"] or 1.0

    total_dist_km = float(props.get("distance") or total_geo or 400.0)
    total_dur_mins = int(props.get("duration_h") or 0) * 60 + int(props.get("duration_m") or 0)
    if total_dur_mins <= 0:
        total_dur_mins = max(60, round((total_dist_km / 52.0) * 60))

    dep_mins_origin = _parse_hhmm_to_mins(props.get("departure", "08:00:00"), 480)

    i_board = stop_coord_idx.get(board_code, 0)
    i_alight = stop_coord_idx.get(alight_code, max(0, len(cum_dist) - 1))
    if cum_dist and i_board < len(cum_dist) and i_alight < len(cum_dist) and i_alight > i_board:
        frac_start = cum_dist[i_board] / total_geo
        frac_end = cum_dist[i_alight] / total_geo
    else:
        stops = train_entry["stops"]
        n = max(1, len(stops) - 1)
        p_b = stops.index(board_code) if board_code in stops else 0
        p_a = stops.index(alight_code) if alight_code in stops else n
        frac_start = p_b / n
        frac_end = max(frac_start + 0.1, p_a / n)

    frac_span = max(0.05, frac_end - frac_start)
    seg_dist_km = max(25.0, round(total_dist_km * frac_span, 1))
    seg_dur_mins = max(30, round(total_dur_mins * frac_span))

    board_dep_mins = dep_mins_origin + round(total_dur_mins * frac_start)
    alight_arr_mins = board_dep_mins + seg_dur_mins

    fc = str(props.get("from_station_code") or "").upper()
    tc = str(props.get("to_station_code") or "").upper()
    if board_code == fc:
        board_dep_str = _fmt_mins(dep_mins_origin)
    else:
        board_dep_str = _fmt_mins(board_dep_mins)

    if alight_code == tc:
        alight_arr_str = _fmt_mins(_parse_hhmm_to_mins(props.get("arrival", "18:00:00"), alight_arr_mins))
    else:
        alight_arr_str = _fmt_mins(alight_arr_mins)

    day_offset = (alight_arr_mins // (24 * 60)) - (board_dep_mins // (24 * 60))
    arr_display = f"{alight_arr_str} (+{day_offset})" if day_offset > 0 else alight_arr_str

    return {
        "train_number": str(props.get("number") or "").strip(),
        "train_name": str(props.get("name") or "Express").strip(),
        "train_type": str(props.get("type") or "Express").strip(),
        "board_code": board_code,
        "alight_code": alight_code,
        "departure": board_dep_str,
        "arrival": arr_display,
        "arrival_hhmm": alight_arr_str,
        "duration": _fmt_duration(seg_dur_mins),
        "duration_mins": seg_dur_mins,
        "distance_km": seg_dist_km,
        "has_1a": bool(props.get("first_ac")),
        "has_2a": bool(props.get("second_ac")),
        "has_3a": bool(props.get("third_ac")),
        "has_cc": bool(props.get("chair_car")),
        "has_sl": bool(props.get("sleeper")),
    }


def find_direct_trains(src_code: str, dst_code: str, max_results: int = 8) -> List[Dict[str, Any]]:
    """
    Return deduplicated direct trains from src_code (or its metro cluster) to dst_code (or its metro cluster).
    """
    src_u = (src_code or "").strip().upper()
    dst_u = (dst_code or "").strip().upper()
    if not src_u or not dst_u or src_u == dst_u:
        return []

    idx = _load_index()
    trains = idx["trains"]
    station_trains = idx["station_trains"]
    stations = idx["stations"]

    src_cluster = _expand_cluster(src_u)
    dst_cluster = set(_expand_cluster(dst_u))
    if set(src_cluster) & dst_cluster:
        return []

    results: List[Dict[str, Any]] = []
    seen_train_nums = set()

    for b_code in src_cluster:
        for t_idx, pos in station_trains.get(b_code, []):
            tr = trains[t_idx]
            norm_num = _normalize_train_number(tr["props"].get("number"))
            if not norm_num or norm_num in seen_train_nums:
                continue
            downstream = tr["stops"][pos + 1 :]
            # Prefer exact dst_u if present on this train
            matched_alight = dst_u if dst_u in downstream else next((s for s in downstream if s in dst_cluster), None)
            if not matched_alight:
                continue

            seen_train_nums.add(norm_num)
            seg = _interpolate_segment(tr, b_code, matched_alight)
            seg["board_name"] = _station_display_name(b_code, (stations.get(b_code) or {}).get("name", b_code))
            seg["alight_name"] = _station_display_name(matched_alight, (stations.get(matched_alight) or {}).get("name", matched_alight))
            seg["is_exact_endpoints"] = (b_code == src_u and matched_alight == dst_u)
            results.append(seg)

    # Sort: exact endpoints first, then faster duration, then non-passenger expresses first
    def _rank(r: Dict[str, Any]) -> Tuple[int, int, int]:
        is_pass = 1 if "pass" in r["train_type"].lower() or "demu" in r["train_type"].lower() else 0
        return (0 if r["is_exact_endpoints"] else 1, is_pass, r["duration_mins"])

    results.sort(key=_rank)
    return results[:max_results]


def find_intermediate_rail_hubs(
    src_code: str,
    dst_code: str,
    dst_coords: Optional[Tuple[float, float]] = None,
    max_results: int = 4,
    max_air_km: float = 150.0,
) -> List[Dict[str, Any]]:
    """
    When no direct train exists between src_code and dst_code, find reachable trains from
    src_code to an intermediate station near dst_code (e.g., Hubli -> Bhubaneswar for Puri).

    Deduplicates strictly per train_number (selecting the single best intermediate hub on each
    train so adjacent stops like Khurda Road / Retang / Lingaraj / Bhubaneswar never duplicate).
    """
    src_u = (src_code or "").strip().upper()
    dst_u = (dst_code or "").strip().upper()
    if not src_u or (not dst_u and not dst_coords):
        return []

    idx = _load_index()
    stations = idx["stations"]
    trains = idx["trains"]
    station_trains = idx["station_trains"]

    if dst_coords and None not in dst_coords:
        dlat, dlon = float(dst_coords[0]), float(dst_coords[1])
    elif dst_u in stations:
        dlat, dlon = stations[dst_u]["lat"], stations[dst_u]["lon"]
    else:
        return []

    src_cluster = _expand_cluster(src_u)
    src_cluster_set = set(src_cluster)
    dst_cluster_set = set(_expand_cluster(dst_u)) if dst_u else set()

    # Best candidate hub per normalized train number
    best_per_train: Dict[str, Dict[str, Any]] = {}

    for b_code in src_cluster:
        for t_idx, pos in station_trains.get(b_code, []):
            tr = trains[t_idx]
            norm_num = _normalize_train_number(tr["props"].get("number"))
            if not norm_num:
                continue

            for hub_code in tr["stops"][pos + 1 :]:
                if hub_code in src_cluster_set or hub_code in dst_cluster_set:
                    continue
                st_info = stations.get(hub_code)
                if not st_info:
                    continue

                air_km = _haversine_km(dlat, dlon, st_info["lat"], st_info["lon"])
                if air_km > max_air_km or air_km < 5.0:
                    continue

                degree = len(station_trains.get(hub_code, []))
                is_major = hub_code in MAJOR_INTERMEDIATE_HUBS
                # Score prioritizes major transport hubs (capital/airport/bus hub) + short road transfer
                road_km = round(air_km * 1.25, 1)
                score = (1000 if is_major else 0) + min(degree, 300) * 2.0 - (road_km * 3.5)
                if hub_code in ("BBS", "VSKP", "BZA", "SC", "SBC", "MAS", "HWH", "MYS", "CBE", "PUNE"):
                    score += 350

                prev = best_per_train.get(norm_num)
                if prev is None or score > prev["score"]:
                    seg = _interpolate_segment(tr, b_code, hub_code)
                    hub_city = _hub_city_name(hub_code, st_info["name"])
                    hub_name = _station_display_name(hub_code, st_info["name"])
                    transfer_hours = max(0.5, round(road_km / 45.0, 1))
                    best_per_train[norm_num] = {
                        **seg,
                        "score": score,
                        "board_name": _station_display_name(b_code, (stations.get(b_code) or {}).get("name", b_code)),
                        "hub_code": hub_code,
                        "hub_name": hub_name,
                        "hub_city": hub_city,
                        "hub_lat": st_info["lat"],
                        "hub_lon": st_info["lon"],
                        "transfer_air_km": round(air_km, 1),
                        "transfer_road_km": road_km,
                        "transfer_hours": transfer_hours,
                    }

    candidates = sorted(
        best_per_train.values(),
        key=lambda x: (-x["score"], x["duration_mins"]),
    )

    # Deduplicate so we never return near-identical routes on the same (train_number) or (train_name, hub_city)
    deduped: List[Dict[str, Any]] = []
    seen_keys = set()
    for c in candidates:
        t_key = (_normalize_train_number(c["train_number"]), c["hub_code"])
        city_key = (c["train_name"].lower(), c["hub_city"].lower())
        if t_key in seen_keys or city_key in seen_keys:
            continue
        seen_keys.add(t_key)
        seen_keys.add(city_key)
        deduped.append(c)
        if len(deduped) >= max_results:
            break

    return deduped


def find_two_train_connections(
    src_code: str,
    dst_code: str,
    max_results: int = 2,
    exclude_leg1_trains: Optional[set] = None,
) -> List[Dict[str, Any]]:
    """
    Find deduplicated 2-train connecting routes (src -> interchange -> dst) minimizing detour distance.
    """
    src_u = (src_code or "").strip().upper()
    dst_u = (dst_code or "").strip().upper()
    if not src_u or not dst_u or src_u == dst_u:
        return []

    idx = _load_index()
    stations = idx["stations"]
    trains = idx["trains"]
    station_trains = idx["station_trains"]

    if src_u not in stations or dst_u not in stations:
        return []

    s_lat, s_lon = stations[src_u]["lat"], stations[src_u]["lon"]
    d_lat, d_lon = stations[dst_u]["lat"], stations[dst_u]["lon"]
    direct_air = max(50.0, _haversine_km(s_lat, s_lon, d_lat, d_lon))

    src_cluster = _expand_cluster(src_u)
    dst_cluster = set(_expand_cluster(dst_u))
    excluded_l1 = {_normalize_train_number(t) for t in (exclude_leg1_trains or set())}

    # Map reachable downstream hubs from src -> list of (train_idx, board_code, hub_code)
    leg1_by_hub: Dict[str, List[Tuple[int, str, str]]] = {}
    for b_code in src_cluster:
        for t_idx, pos in station_trains.get(b_code, []):
            tr = trains[t_idx]
            for h_code in tr["stops"][pos + 1 :]:
                if h_code in MAJOR_INTERMEDIATE_HUBS and h_code not in dst_cluster and h_code not in src_cluster:
                    leg1_by_hub.setdefault(h_code, []).append((t_idx, b_code, h_code))

    # Map upstream hubs reaching dst -> list of (train_idx, hub_code, alight_code)
    leg2_by_hub: Dict[str, List[Tuple[int, str, str]]] = {}
    for a_code in dst_cluster:
        for t_idx, pos in station_trains.get(a_code, []):
            tr = trains[t_idx]
            for h_code in tr["stops"][:pos]:
                if h_code in leg1_by_hub:
                    leg2_by_hub.setdefault(h_code, []).append((t_idx, h_code, a_code))

    common_hubs = []
    for h_code in leg2_by_hub:
        st = stations.get(h_code)
        if not st:
            continue
        detour = _haversine_km(s_lat, s_lon, st["lat"], st["lon"]) + _haversine_km(st["lat"], st["lon"], d_lat, d_lon)
        # Reject huge backtracking detours (> 1.45x direct air distance)
        if detour > direct_air * 1.45:
            continue
        common_hubs.append((detour, -len(station_trains.get(h_code, [])), h_code))

    common_hubs.sort()

    connections: List[Dict[str, Any]] = []
    seen_pairs = set()
    seen_hubs = set()
    seen_leg1 = set(excluded_l1)

    for _, _, h_code in common_hubs:
        if h_code in seen_hubs:
            continue
        l1_candidates = []
        for t_idx, b_code, _ in leg1_by_hub[h_code]:
            seg1 = _interpolate_segment(trains[t_idx], b_code, h_code)
            l1_candidates.append(seg1)
        l1_candidates.sort(key=lambda x: x["duration_mins"])

        l2_candidates = []
        for t_idx, _, a_code in leg2_by_hub[h_code]:
            seg2 = _interpolate_segment(trains[t_idx], h_code, a_code)
            l2_candidates.append(seg2)
        l2_candidates.sort(key=lambda x: x["duration_mins"])

        if not l1_candidates or not l2_candidates:
            continue

        # Prefer leg1 train not already seen in intermediate-hub routes or prior 2-train routes
        best1 = next(
            (c for c in l1_candidates if _normalize_train_number(c["train_number"]) not in seen_leg1),
            None,
        )
        if not best1:
            continue

        best1_num = _normalize_train_number(best1["train_number"])
        best2 = next(
            (c for c in l2_candidates if _normalize_train_number(c["train_number"]) != best1_num),
            None,
        )
        if not best2:
            continue

        pair_key = (best1_num, _normalize_train_number(best2["train_number"]))
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)
        seen_hubs.add(h_code)
        seen_leg1.add(best1_num)

        hub_st = stations[h_code]
        connections.append({
            "hub_code": h_code,
            "hub_name": _station_display_name(h_code, hub_st["name"]),
            "hub_city": _hub_city_name(h_code, hub_st["name"]),
            "leg1": best1,
            "leg2": best2,
        })
        if len(connections) >= max_results:
            break

    return connections
