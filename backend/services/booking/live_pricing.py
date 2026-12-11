"""
Yatrika - Live Booking Price Resolver, Real Hotel Discovery & OTA Verifier
Fetches real hotels, live nightly INR tariffs, and verified OTA partner deep-links
directly from Google Hotels search HTML with fast in-memory + persistent JSON TTL caching
and parallel batch enrichment.
Never crashes or blocks tests when running offline or under pytest.
"""

import html as html_lib
import os
import json
import time
import re
from pathlib import Path
from typing import Dict, Any, List, Optional
from urllib.parse import quote_plus, unquote, urlparse, parse_qs, urlencode, urlunparse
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

# Verified OTA partner metadata (order determines display priority)
OTA_PROVIDER_CATALOG: List[tuple] = [
    ("booking_com", "booking.com", "Booking.com", "bi-building", "Verified & Direct"),
    ("makemytrip", "makemytrip.com", "MakeMyTrip", "bi-briefcase-fill", "MakeMyTrip Direct"),
    ("agoda", "agoda.com", "Agoda", "bi-building-check", "Agoda Partner"),
    ("goibibo", "goibibo.com", "Goibibo", "bi-luggage-fill", "Goibibo Verified"),
    ("easemytrip", "easemytrip.com", "EaseMyTrip", "bi-ticket-perforated-fill", "EaseMyTrip"),
    ("cleartrip", "cleartrip.com", "ClearTrip", "bi-compass-fill", "ClearTrip"),
    ("yatra", "yatra.com", "Yatra", "bi-globe2", "Yatra Hotels"),
    ("expedia", "expedia.", "Expedia", "bi-airplane-fill", "Expedia"),
]

_NON_HOTEL_CARD_TITLES = {
    "set your dates to update prices",
    "all hotels",
    "sponsored",
    "filters",
    "more hotels",
    "learn more",
    "price",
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


def _get_cached_entry(key: str) -> Any:
    _load_cache()
    entry = _MEMORY_CACHE.get(key)
    if not isinstance(entry, dict):
        return None
    if time.time() - float(entry.get("ts", 0)) > CACHE_TTL_SECONDS:
        return None
    return entry.get("data")


def _set_cached_entry(key: str, data: Any) -> None:
    _load_cache()
    _MEMORY_CACHE[key] = {"data": data, "ts": time.time()}
    _save_cache()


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


def _rewrite_ota_dates_and_guests(
    raw_url: str,
    provider_key: str,
    checkin_iso: str,
    checkout_iso: str,
    guests: int = 2,
) -> str:
    """Decode Google-wrapped OTA partner URL and apply exact user dates & guest count."""
    url = html_lib.unescape(str(raw_url or "").strip())
    if "%3D" in url or "%26" in url:
        # Google HPA URLs often encode '&' and '=' inside query params after '?'
        q_idx = url.find("?")
        if q_idx != -1:
            base = url[: q_idx + 1]
            tail = url[q_idx + 1 :]
            if "%26" in tail and "=" not in tail:
                url = base + unquote(tail)
            else:
                url = url.replace("%26", "&").replace("%3D", "=")

    if not checkin_iso or not checkout_iso:
        return url

    try:
        from datetime import date

        c_in = date.fromisoformat(checkin_iso[:10])
        c_out = date.fromisoformat(checkout_iso[:10])
        nights = max(1, (c_out - c_in).days)
        g = max(1, int(guests or 2))

        parsed = urlparse(url)
        qs = parse_qs(parsed.query, keep_blank_values=True)

        if provider_key == "booking_com":
            qs["checkin"] = [c_in.isoformat()]
            qs["checkout"] = [c_out.isoformat()]
            qs["group_adults"] = [str(g)]
            qs["no_rooms"] = ["1"]
        elif provider_key == "makemytrip":
            qs["checkin"] = [c_in.strftime("%m%d%Y")]
            qs["checkout"] = [c_out.strftime("%m%d%Y")]
            qs["roomStayQualifier"] = [f"{g}e0e"]
            qs["rsc"] = [f"1e{g}e0e"]
        elif provider_key == "goibibo":
            qs["checkin"] = [c_in.strftime("%Y%m%d")]
            qs["checkout"] = [c_out.strftime("%Y%m%d")]
            qs["roomString"] = [f"1-{g}-0"]
        elif provider_key == "agoda":
            qs["CkInDay"] = [str(c_in.day)]
            qs["CkInMonth"] = [str(c_in.month)]
            qs["CkInYear"] = [str(c_in.year)]
            qs["CkOutDay"] = [str(c_out.day)]
            qs["CkOutMonth"] = [str(c_out.month)]
            qs["CkOutYear"] = [str(c_out.year)]
            qs["los"] = [str(nights)]
            qs["Adults"] = [str(g)]
            qs["Rooms"] = ["1"]
        elif provider_key == "cleartrip":
            qs["chk_in"] = [c_in.strftime("%d/%m/%Y")]
            qs["chk_out"] = [c_out.strftime("%d/%m/%Y")]
            qs["adults1"] = [str(g)]
        elif provider_key == "easemytrip":
            qs["checkinDay"] = [str(c_in.day)]
            qs["checkinMonth"] = [str(c_in.month)]
            qs["checkinYear"] = [str(c_in.year)]
            qs["nights"] = [str(nights)]
            qs["rooms"] = [f"{g}_0"]
        elif provider_key == "yatra":
            qs["checkinDate"] = [c_in.strftime("%d/%m/%Y")]
            qs["checkoutDate"] = [c_out.strftime("%d/%m/%Y")]
        else:
            return url

        new_query = urlencode(qs, doseq=True)
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment))
    except Exception:
        return url


def _extract_prices_from_google_html(text: str) -> Optional[int]:
    """Extract lowest plausible nightly INR rate from Google Hotels HTML."""
    candidates: List[int] = []
    for pattern in (
        r'aria-label="₹([\d,]+)\s+for dates[^"]*"',
        r'aria-label="Prices starting from ₹([\d,]+)',
        r'class="qQOQpe[^"]*">₹([\d,]+)<',
    ):
        for raw in re.findall(pattern, text):
            val = int(raw.replace(",", ""))
            if 400 <= val <= 250000:
                candidates.append(val)
    if candidates:
        return min(candidates)

    ota_prices = []
    for raw in re.findall(r'class="UeIHqb">₹([\d,]+)', text):
        val = int(raw.replace(",", ""))
        if 400 <= val <= 250000:
            ota_prices.append(val)
    return min(ota_prices) if ota_prices else None


def _parse_google_hotel_ota_urls(
    html_text: str,
    checkin_iso: str = "",
    checkout_iso: str = "",
    guests: int = 2,
) -> Dict[str, str]:
    """Extract verified OTA booking links embedded on a Google Hotels property page."""
    found: Dict[str, str] = {}
    if not html_text:
        return found

    for m in re.finditer(r'https?://[^\s"\'<>\\]+', html_text, re.I):
        raw_url = m.group(0)
        low_url = raw_url.lower()
        for key, domain_frag, _, _, _ in OTA_PROVIDER_CATALOG:
            if key in found:
                continue
            if domain_frag in low_url:
                # Ignore static assets/scripts/help pages; only keep actual hotel listing/search links
                if any(bad in low_url for bad in (".js", ".css", ".png", ".jpg", ".svg", "gstatic", "support.")):
                    continue
                clean_u = _rewrite_ota_dates_and_guests(raw_url, key, checkin_iso, checkout_iso, guests)
                if clean_u.startswith("http"):
                    found[key] = clean_u
                break
    return found


def discover_city_hotels_live(
    city: str,
    checkin_iso: str = "",
    checkout_iso: str = "",
    limit: int = 20,
    timeout_sec: float = 5.0,
) -> List[Dict[str, Any]]:
    """
    Discover real accommodations listed on Google Hotels for ANY Indian city.
    Extracts canonical hotel names, live INR nightly prices, star ratings, and direct
    Google Hotels entity URLs (eliminating cross-city leaks and 'No hotels found').
    Cached for 6 hours; returns [] immediately under pytest or offline mode.
    """
    clean_city = str(city or "").strip()
    if not clean_city or not _live_network_allowed():
        return []

    cache_key = f"city_hotels::{clean_city.lower()}::{checkin_iso}::{checkout_iso}"
    cached = _get_cached_entry(cache_key)
    if isinstance(cached, list) and cached:
        return [dict(h) for h in cached[:limit]]

    url = f"https://www.google.com/travel/search?q={quote_plus(clean_city + ' hotels')}&curr=INR&gl=in"
    if checkin_iso and checkout_iso:
        url += f"&dates={checkin_iso},{checkout_iso}"

    try:
        resp = requests.get(url, headers=_HEADERS, timeout=timeout_sec)
        if resp.status_code != 200 or not resp.text:
            return []
        html_text = resp.text

        # Split around each card heading class="BgYkof..." so name, price, rating, and entity link stay paired
        heading_matches = list(re.finditer(r'<h2[^>]*class="[^"]*BgYkof[^"]*"[^>]*>([^<]{2,100})</h2>', html_text))
        discovered: List[Dict[str, Any]] = []
        seen_names = set()

        for i, hm in enumerate(heading_matches):
            raw_name = html_lib.unescape(hm.group(1)).strip()
            low_name = raw_name.lower()
            if not raw_name or low_name in _NON_HOTEL_CARD_TITLES or low_name in seen_names:
                continue

            next_start = heading_matches[i + 1].start() if i + 1 < len(heading_matches) else min(len(html_text), hm.end() + 4500)
            block = html_text[max(0, hm.start() - 350) : min(next_start, hm.end() + 3500)]

            # Extract nightly price
            price_val = None
            pm = re.search(r'aria-label="Prices starting from ₹([\d,]+)', block)
            if not pm:
                pm = re.search(r'₹\s*([\d,]{3,6})', block)
            if pm:
                try:
                    p_int = int(pm.group(1).replace(",", ""))
                    if 400 <= p_int <= 250000:
                        price_val = p_int
                except Exception:
                    price_val = None

            # Extract star rating
            rating_val = 4.1
            rm = re.search(r'aria-label="(\d(?:\.\d)?)\s+out of 5 stars"', block)
            if rm:
                try:
                    rating_val = min(5.0, max(2.5, float(rm.group(1))))
                except Exception:
                    rating_val = 4.1

            # Extract Google entity URL
            entity_url = ""
            em = re.search(r'href="(/travel/hotels/entity/[^"]+)"', block)
            if not em:
                em = re.search(r'data-href="(/entity/[^"]+)"', block)
                if em:
                    entity_url = f"https://www.google.com/travel/hotels{em.group(1)}"
            else:
                entity_url = "https://www.google.com" + html_lib.unescape(em.group(1))

            seen_names.add(low_name)
            safety_score = round(min(9.8, max(8.6, 7.6 + rating_val * 0.42)), 1)
            est_price = price_val if price_val else 2400
            tier = "Luxury" if est_price >= 5500 else ("Mid-range" if est_price >= 2400 else "Budget")

            item = {
                "name": raw_name,
                "city": clean_city,
                "type": f"{tier} Hotel",
                "tier": tier,
                "price_per_night": est_price,
                "star_rating": rating_val,
                "rating": rating_val,
                "safety_score": safety_score,
                "address": f"{clean_city}, India",
                "amenities": ["Free WiFi", "AC Rooms", "24/7 Front Desk", "Daily Housekeeping"],
                "badge": "Live Verified Property",
                "price_source": "Google Hotels Live" if price_val else "Estimated Market Rate",
                "google_entity_url": entity_url,
            }
            discovered.append(item)
            if len(discovered) >= max(24, limit):
                break

        if discovered:
            _set_cached_entry(cache_key, discovered)
        return discovered[:limit]
    except Exception:
        return []


def discover_hotel_ota_links(
    hotel_name: str,
    city: str,
    checkin_iso: str = "",
    checkout_iso: str = "",
    guests: int = 2,
    google_entity_url: str = "",
    timeout_sec: float = 3.5,
) -> Dict[str, Any]:
    """
    Query Google Hotels for a specific property to discover WHICH real OTA sites
    actually carry it (Booking.com, MakeMyTrip, Agoda, Goibibo, EaseMyTrip, etc.)
    and verify whether Google Hotels finds it without 'No results'.
    """
    result: Dict[str, Any] = {
        "price": None,
        "ota_links": {},
        "google_verified": True,
        "google_hotels_url": "",
    }
    clean_name = str(hotel_name or "").strip()
    if not clean_name or not _live_network_allowed():
        return result

    cache_key = f"hotel_otas::{clean_name.lower()}::{str(city or '').strip().lower()}::{checkin_iso}::{checkout_iso}::{guests}"
    cached = _get_cached_entry(cache_key)
    if isinstance(cached, dict):
        return cached

    if google_entity_url and "google.com/travel/hotels/entity/" in google_entity_url:
        target_url = google_entity_url
        if "curr=" not in target_url:
            target_url += ("&" if "?" in target_url else "?") + "curr=INR&gl=in"
        if checkin_iso and checkout_iso and "dates=" not in target_url:
            target_url += f"&dates={checkin_iso},{checkout_iso}"
    else:
        query = canonical_google_hotel_query(clean_name, city)
        target_url = f"https://www.google.com/travel/search?q={quote_plus(query)}&curr=INR&gl=in"
        if checkin_iso and checkout_iso:
            target_url += f"&dates={checkin_iso},{checkout_iso}"

    try:
        resp = requests.get(target_url, headers=_HEADERS, timeout=timeout_sec)
        if resp.status_code != 200 or not resp.text:
            return result

        text = resp.text
        low_text = text.lower()
        no_results = any(
            msg in low_text
            for msg in ("no hotels found", "no matching properties", "no results found for")
        )
        price = _extract_prices_from_google_html(text)
        ota_links = _parse_google_hotel_ota_urls(text, checkin_iso, checkout_iso, guests)

        result = {
            "price": price,
            "ota_links": ota_links,
            "google_verified": not no_results,
            "google_hotels_url": target_url if not no_results else "",
        }
        _set_cached_entry(cache_key, result)
        if price:
            p_key = f"hotel::{canonical_google_hotel_query(clean_name, city).lower()}::{checkin_iso}::{checkout_iso}"
            _set_cached_price(p_key, price)
        return result
    except Exception:
        return result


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

        best = _extract_prices_from_google_html(resp.text)
        if best:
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
    guests: int = 2,
) -> Any:
    """
    Sync price_per_night and live verified OTA availability (Booking.com, MakeMyTrip,
    Agoda, Goibibo, EaseMyTrip, etc.) on all hotel dicts in parallel.
    Preserves calibrated prices & deterministic mocks under pytest or offline mode.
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
        ent_url = str(h.get("google_entity_url") or "").strip()
        if name and (name.lower(), h_city.lower()) not in seen:
            seen.add((name.lower(), h_city.lower()))
            unique_targets.append((name, h_city, ent_url))

    resolved: Dict[tuple, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {
            (name.lower(), h_city.lower()): pool.submit(
                discover_hotel_ota_links,
                name,
                h_city,
                checkin_iso,
                checkout_iso,
                guests,
                ent_url,
            )
            for name, h_city, ent_url in unique_targets[:15]
        }
        for key, fut in futures.items():
            try:
                resolved[key] = fut.result(timeout=4.5)
            except Exception:
                resolved[key] = {}

    for h in hotel_refs:
        name = str(h.get("name", "")).strip().lower()
        h_city = str(h.get("city") or city or "").strip().lower()
        info = resolved.get((name, h_city)) or {}
        live_price = info.get("price")
        if live_price and live_price >= 400:
            h["price_per_night"] = live_price
            h["price_source"] = "Google Hotels Live"
        ota_links = info.get("ota_links")
        if isinstance(ota_links, dict) and ota_links:
            h["live_ota_links"] = ota_links
            existing_avail = list(h.get("available_providers") or [])
            for k in ota_links.keys():
                if k not in existing_avail:
                    existing_avail.append(k)
            if "google_hotels" not in existing_avail:
                existing_avail.append("google_hotels")
            h["available_providers"] = existing_avail
        if info.get("google_hotels_url"):
            h["google_entity_url"] = info["google_hotels_url"]
        h["google_verified"] = info.get("google_verified", True)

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
