"""
Yatrika - Live Booking Price Resolver & Cache Service
Fetches actual live INR prices directly from Google Hotels and Google Flights links
with fast in-memory + persistent JSON TTL caching and parallel batch enrichment.
Never crashes or blocks tests when running offline or under pytest.
"""

import os
import json
import time
import re
from pathlib import Path
from typing import Dict, Any, List, Optional
from urllib.parse import quote_plus
from concurrent.futures import ThreadPoolExecutor

import requests

CACHE_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "live_price_cache.json"
CACHE_TTL_SECONDS = 6 * 3600  # 6 hours

_MEMORY_CACHE: Dict[str, Dict[str, Any]] = {}
_CACHE_LOADED = False

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-IN,en;q=0.9",
}

GOOGLE_HOTEL_QUERY_ALIASES = {
    "evolve back kamalapura palace": "Evolve Back, Hampi",
    "evolve back chikkana halli estate": "Evolve Back Coorg",
}


def _live_network_allowed() -> bool:
    """Skip external HTTP calls during automated pytest runs or explicit offline mode."""
    if os.getenv("PYTEST_CURRENT_TEST"):
        return False
    if os.getenv("YATRIKA_OFFLINE_PRICING") == "1":
        return False
    return True


def _load_cache() -> None:
    global _MEMORY_CACHE, _CACHE_LOADED
    if _CACHE_LOADED:
        return
    _CACHE_LOADED = True
    try:
        if CACHE_PATH.exists():
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    _MEMORY_CACHE = data
    except Exception:
        _MEMORY_CACHE = {}


def _save_cache() -> None:
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(_MEMORY_CACHE, f, ensure_ascii=False)
    except Exception:
        pass


def _get_cached_price(key: str) -> Optional[int]:
    _load_cache()
    entry = _MEMORY_CACHE.get(key)
    if not isinstance(entry, dict):
        return None
    if time.time() - float(entry.get("ts", 0)) > CACHE_TTL_SECONDS:
        return None
    val = entry.get("price")
    return int(val) if isinstance(val, (int, float)) and val > 0 else None


def _set_cached_price(key: str, price: int) -> None:
    _load_cache()
    _MEMORY_CACHE[key] = {"price": int(price), "ts": time.time()}
    _save_cache()


def canonical_google_hotel_query(hotel_name: str, city: str) -> str:
    """Resolve property query string so Google Hotels matches exact listing."""
    clean_name = re.sub(r"\s*\([^)]*\)", "", str(hotel_name or "").strip()).strip()
    low = clean_name.lower()
    if low in GOOGLE_HOTEL_QUERY_ALIASES:
        return GOOGLE_HOTEL_QUERY_ALIASES[low]
    if clean_name:
        if city and city.lower() in low:
            return clean_name
        return f"{clean_name}, {city}" if city else clean_name
    return city or "Hotels in India"


def fetch_live_google_hotel_price(
    hotel_name: str,
    city: str,
    checkin_iso: str = "",
    checkout_iso: str = "",
    timeout_sec: float = 3.0,
) -> Optional[int]:
    """
    Fetch actual live nightly INR tariff from Google Hotels search HTML.
    Returns None safely on timeout, offline mode, or unmatched layout.
    """
    query = canonical_google_hotel_query(hotel_name, city)
    cache_key = f"hotel::{query.lower()}::{checkin_iso}::{checkout_iso}"
    cached = _get_cached_price(cache_key)
    if cached:
        return cached

    if not _live_network_allowed():
        return None

    url = f"https://www.google.com/travel/search?q={quote_plus(query)}&curr=INR&gl=in"
    if checkin_iso and checkout_iso:
        url += f"&dates={checkin_iso},{checkout_iso}"

    try:
        resp = requests.get(url, headers=_HEADERS, timeout=timeout_sec)
        if resp.status_code != 200 or not resp.text:
            return None

        text = resp.text
        candidates: List[int] = []

        # 1. Exact summary nightly rate in aria-label / headline price div
        for pattern in (
            r'aria-label="₹([\d,]+)\s+for dates[^"]*"',
            r'class="qQOQpe[^"]*">₹([\d,]+)<',
        ):
            for raw in re.findall(pattern, text):
                val = int(raw.replace(",", ""))
                if 400 <= val <= 250000:
                    candidates.append(val)

        if candidates:
            best = min(candidates)
            _set_cached_price(cache_key, best)
            return best

        # 2. Fallback to lowest OTA partner button price on card
        ota_prices = []
        for raw in re.findall(r'class="UeIHqb">₹([\d,]+)', text):
            val = int(raw.replace(",", ""))
            if 400 <= val <= 250000:
                ota_prices.append(val)
        if ota_prices:
            best = min(ota_prices)
            _set_cached_price(cache_key, best)
            return best
    except Exception:
        return None
    return None


def enrich_hotels_with_live_prices(
    hotels: Any,
    city: str = "",
    checkin_iso: str = "",
    checkout_iso: str = "",
) -> Any:
    """
    Sync price_per_night on all hotel dicts (list or tiered dict) in parallel
    with live Google Hotels prices, preserving calibrated prices if offline.
    """
    if not hotels:
        return hotels

    hotel_refs: List[Dict[str, Any]] = []
    if isinstance(hotels, dict):
        if isinstance(hotels.get("base_camp"), dict):
            hotel_refs.append(hotels["base_camp"])
        for k in ("budget_hotels", "mid_range_hotels", "luxury_hotels"):
            v = hotels.get(k)
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, dict):
                        hotel_refs.append(item)
        if "name" in hotels and hotels not in hotel_refs:
            hotel_refs.append(hotels)
    elif isinstance(hotels, list):
        for item in hotels:
            if isinstance(item, dict):
                hotel_refs.append(item)

    if not hotel_refs or not _live_network_allowed():
        return hotels

    unique_targets: List[tuple] = []
    seen = set()
    for h in hotel_refs:
        name = str(h.get("name", "")).strip()
        h_city = str(h.get("city") or city or "").strip()
        if name and (name.lower(), h_city.lower()) not in seen:
            seen.add((name.lower(), h_city.lower()))
            unique_targets.append((name, h_city))

    resolved: Dict[tuple, Optional[int]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {
            (name.lower(), h_city.lower()): pool.submit(
                fetch_live_google_hotel_price, name, h_city, checkin_iso, checkout_iso
            )
            for name, h_city in unique_targets[:12]
        }
        for key, fut in futures.items():
            try:
                resolved[key] = fut.result(timeout=4.0)
            except Exception:
                resolved[key] = None

    for h in hotel_refs:
        name = str(h.get("name", "")).strip().lower()
        h_city = str(h.get("city") or city or "").strip().lower()
        live_price = resolved.get((name, h_city))
        if live_price and live_price >= 400:
            h["price_per_night"] = live_price
            h["price_source"] = "Google Hotels Live"

    return hotels


def fetch_live_google_flight_price(
    src_target: str,
    dst_target: str,
    dep_iso: str = "",
    timeout_sec: float = 3.5,
) -> Optional[int]:
    """
    Fetch actual lowest one-way domestic flight INR fare from Google Flights HTML.
    """
    s_clean = str(src_target or "").strip()
    d_clean = str(dst_target or "").strip()
    if not s_clean or not d_clean:
        return None

    cache_key = f"flight::{s_clean.lower()}::{d_clean.lower()}::{dep_iso}"
    cached = _get_cached_price(cache_key)
    if cached:
        return cached

    if not _live_network_allowed():
        return None

    q = f"one way flights from {s_clean} to {d_clean}"
    if dep_iso:
        q += f" on {dep_iso}"
    url = f"https://www.google.com/travel/flights?q={quote_plus(q)}&curr=INR&gl=in"

    try:
        resp = requests.get(url, headers=_HEADERS, timeout=timeout_sec)
        if resp.status_code != 200 or not resp.text:
            return None

        fares: List[int] = []
        for raw in re.findall(r'aria-label="([\d,]+)\s+Indian rupees"', resp.text):
            val = int(raw.replace(",", ""))
            if 1200 <= val <= 150000:
                fares.append(val)

        if fares:
            lowest = min(fares)
            _set_cached_price(cache_key, lowest)
            return lowest
    except Exception:
        return None
    return None
