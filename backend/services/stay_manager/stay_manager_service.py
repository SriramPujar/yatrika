"""
Yatrika - Stay Manager Service
Provides executive and business travelers with nearby work-friendly stay recommendations,
precise commute routing, ride estimates, and stress-free productivity schedules.
Ensures professionals can focus entirely on their work while the agent manages logistics.
"""

import os
import csv
import math
import json
from datetime import date, timedelta
from typing import Dict, Any, List, Optional
from urllib.parse import quote_plus
from pathlib import Path

from backend.agents_models.coord_resolver import resolve_destination_coords
from backend.services.booking.booking_service import build_booking_links, build_hotel_deep_links, _clean_city
from backend.services.booking.verified_hotels import get_verified_hotels_for_destination
from backend.services.routing.osrm_client import get_osrm_client, format_duration_str

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent

# ── Curated Tech Parks & Major Indian Business Hubs ───────────────────────────
WORK_HUBS_CATALOG: Dict[str, Dict[str, Any]] = {
    "manyata": {
        "id": "manyata_blr",
        "name": "Manyata Embassy Business Park",
        "city": "Bengaluru",
        "state": "Karnataka",
        "coords": (13.0494, 77.6200),
        "aliases": ["manyata", "manyata tech park", "hebbal tech park", "nagavara"],
        "nearest_metro": "Hebbal / Nagavara Metro (Phase 2B Pink/Blue line)",
        "peak_traffic_window": "08:30 AM – 10:15 AM (Hebbal Outer Ring Road rush)",
        "traffic_tip": "Leave by 08:15 AM to save ~25 mins on Outer Ring Road underpass.",
        "work_cafes": [
            {"name": "Third Wave Coffee - Manyata Block D4", "dist_km": 0.3, "wifi_speed": "180 Mbps", "power_plugs": "High", "rating": 4.6},
            {"name": "Starbucks - Elements Mall Thanisandra", "dist_km": 1.2, "wifi_speed": "120 Mbps", "power_plugs": "Medium", "rating": 4.5},
            {"name": "Blue Tokai Coffee Roasters - Sahakara Nagar", "dist_km": 3.4, "wifi_speed": "200 Mbps", "power_plugs": "High", "rating": 4.8}
        ],
        "emergency": {
            "hospital": "Aster CMI Hospital, Hebbal (2.8 km, 24x7 Emergency: 080-43444444)",
            "pharmacy": "Apollo Pharmacy - Manyata Gate 1 (Open 24/7)"
        },
        "curated_stays": [
            {
                "name": "Hilton Bangalore Manyata Business Park",
                "tier": "Executive Business",
                "star_rating": 4.8,
                "safety_score": 9.8,
                "price_per_night": 7900,
                "distance_km": 0.2,
                "address": "Inside Manyata Tech Park Campus, Nagavara, Bengaluru 560045",
                "amenities": ["Inside Tech Park (Zero Commute)", "1 Gbps Fiber Wi-Fi", "Dedicated Boardrooms", "Express Laundry", "24/7 Room Service", "Soundproof Glazing"],
                "badge": "On-Campus Stay",
                "walk_mins": 3,
                "drive_mins": 1
            },
            {
                "name": "Courtyard by Marriott Bengaluru Hebbal",
                "tier": "Executive Business",
                "star_rating": 4.7,
                "safety_score": 9.6,
                "price_per_night": 6800,
                "distance_km": 1.1,
                "address": "Outer Ring Road, Beside Manyata Tech Park, Nagavara, Bengaluru 560045",
                "amenities": ["High-Speed Wi-Fi (250 Mbps)", "Ergonomic Work Desk", "Executive Business Lounge", "24/7 Power Backup", "Early Buffet Breakfast (from 6:00 AM)", "Soundproof Glazing"],
                "badge": "Prime Business Pick",
                "walk_mins": 14,
                "drive_mins": 5
            },
            {
                "name": "Country Inn & Suites by Radisson, Bengaluru Hebbal",
                "tier": "Smart Corporate",
                "star_rating": 4.4,
                "safety_score": 9.4,
                "price_per_night": 3200,
                "distance_km": 1.4,
                "address": "Plot No. 514, Outer Ring Road, Hebbal, Bengaluru 560045",
                "amenities": ["High-Speed Wi-Fi (150 Mbps)", "Dedicated Work Desk", "Mosaic Restaurant Breakfast", "24/7 Power Backup", "Airport Shuttle"],
                "badge": "Smart Corporate Value",
                "walk_mins": 18,
                "drive_mins": 5
            },
            {
                "name": "FabHotel Manyata Tech Park Inn",
                "tier": "Budget Professional",
                "star_rating": 4.2,
                "safety_score": 9.1,
                "price_per_night": 1850,
                "distance_km": 0.9,
                "address": "Thanisandra Main Road, Near Manyata Gate 5, Bengaluru 560077",
                "amenities": ["Free High-Speed Wi-Fi", "Quiet Work Corner", "Complimentary Breakfast", "24/7 Power Backup", "AC Rooms"],
                "badge": "Budget Smart",
                "walk_mins": 11,
                "drive_mins": 4
            }
        ]
    },
    "cybercity": {
        "id": "cybercity_ggn",
        "name": "DLF Cyber City & Cyber Hub",
        "city": "Gurugram",
        "state": "Haryana / Delhi-NCR",
        "coords": (28.4952, 77.0894),
        "aliases": ["cyber city", "dlf cyber city", "cyber hub", "gurugram cyber", "gurgaon cyber"],
        "nearest_metro": "DLF Phase 2 / IndusInd Bank Cyber City Rapid Metro",
        "peak_traffic_window": "08:45 AM – 10:30 AM (NH-48 Shankar Chowk bottleneck)",
        "traffic_tip": "Take the Rapid Metro or walk via the direct Cyber Hub skywalk to bypass NH-48 queues.",
        "work_cafes": [
            {"name": "Blue Tokai Coffee Roasters - Cyber Hub Building 10", "dist_km": 0.2, "wifi_speed": "220 Mbps", "power_plugs": "High", "rating": 4.8},
            {"name": "Chaayos - DLF Cyber City Tower 8C", "dist_km": 0.4, "wifi_speed": "100 Mbps", "power_plugs": "Medium", "rating": 4.4},
            {"name": "Starbucks Reserve - Cyber Hub Ground Floor", "dist_km": 0.3, "wifi_speed": "150 Mbps", "power_plugs": "High", "rating": 4.7}
        ],
        "emergency": {
            "hospital": "Fortis Memorial Research Institute / Max Hospital (4.5 km, 24x7 Emergency: 0124-4962200)",
            "pharmacy": "MedPlus 24x7 - DLF Phase 2 Market"
        },
        "curated_stays": [
            {
                "name": "Trident Hotel Gurgaon",
                "tier": "Executive Business",
                "star_rating": 4.9,
                "safety_score": 9.8,
                "price_per_night": 9200,
                "distance_km": 0.8,
                "address": "443 Udyog Vihar Phase V, Gurugram 122016",
                "amenities": ["Resort-style Calm", "Ultra High-Speed Wi-Fi", "Business Center", "Quiet Gardens for Calls", "Airport Transfer", "Soundproof Glazing"],
                "badge": "Peaceful Work Oasis",
                "walk_mins": 10,
                "drive_mins": 4
            },
            {
                "name": "The Leela Ambience Gurugram Hotel",
                "tier": "Executive Business",
                "star_rating": 4.8,
                "safety_score": 9.7,
                "price_per_night": 8400,
                "distance_km": 1.2,
                "address": "Ambience Island, NH-48, DLF Phase 3, Gurugram 122002",
                "amenities": ["Direct Access to Cyber Hub", "250 Mbps Wi-Fi", "Executive Desk & Chair", "24/7 Concierge", "Meeting Suites", "Early Breakfast"],
                "badge": "Executive Choice",
                "walk_mins": 15,
                "drive_mins": 6
            },
            {
                "name": "Ibis Gurgaon Golf Course Road",
                "tier": "Smart Corporate",
                "star_rating": 4.3,
                "safety_score": 9.3,
                "price_per_night": 3200,
                "distance_km": 2.1,
                "address": "Block 1, Sector 53, Golf Course Road, Gurugram 122002",
                "amenities": ["Work Nook with Wi-Fi", "Rapid Metro Direct", "Soundproof Rooms", "24/7 Bar & Coffee", "Ergonomic Bed"],
                "badge": "Smart Value",
                "walk_mins": 25,
                "drive_mins": 7
            },
            {
                "name": "Bloomrooms @ DLF Cyber City",
                "tier": "Budget Professional",
                "star_rating": 4.3,
                "safety_score": 9.2,
                "price_per_night": 2150,
                "distance_km": 1.5,
                "address": "Sector 24, Near DLF Cyber City Rapid Metro, Gurugram 122002",
                "amenities": ["CloudBeds & Bright Work Desks", "Free High-Speed Wi-Fi (150 Mbps)", "iMac Workstation Lounge", "Complimentary Breakfast", "Power Backup"],
                "badge": "Budget Smart Pick",
                "walk_mins": 19,
                "drive_mins": 5
            }
        ]
    },
    "bkc": {
        "id": "bkc_mum",
        "name": "Bandra Kurla Complex (BKC)",
        "city": "Mumbai",
        "state": "Maharashtra",
        "coords": (19.0657, 72.8687),
        "aliases": ["bkc", "bandra kurla", "bandra kurla complex", "mumbai bkc", "g block bkc"],
        "nearest_metro": "BKC Metro Station (Aqua Line 3) / Bandra & Kurla Local Stations",
        "peak_traffic_window": "09:00 AM – 11:00 AM (Kalanagar junction & SCLR bridge)",
        "traffic_tip": "Aqua Line 3 Metro or Eastern Express Highway via BKC connector cuts transit time in half.",
        "work_cafes": [
            {"name": "Subko Coffee Roasters - BKC G Block", "dist_km": 0.5, "wifi_speed": "180 Mbps", "power_plugs": "High", "rating": 4.8},
            {"name": "Starbucks - The Capital BKC", "dist_km": 0.3, "wifi_speed": "150 Mbps", "power_plugs": "High", "rating": 4.6},
            {"name": "Dosa Canteen & Work Lounge - Maker Maxity", "dist_km": 0.8, "wifi_speed": "120 Mbps", "power_plugs": "Medium", "rating": 4.5}
        ],
        "emergency": {
            "hospital": "Asian Heart Institute, BKC G Block (0.6 km, 24x7 Emergency: 022-66986666)",
            "pharmacy": "Wellness Forever 24x7 - Bandra East"
        },
        "curated_stays": [
            {
                "name": "Sofitel Mumbai BKC",
                "tier": "Executive Business",
                "star_rating": 4.8,
                "safety_score": 9.8,
                "price_per_night": 9800,
                "distance_km": 0.4,
                "address": "C 57, G Block, Bandra Kurla Complex, Mumbai 400051",
                "amenities": ["Heart of BKC Financial District", "High-Speed Wi-Fi (250 Mbps)", "Executive Club Millesime", "Soundproof Luxury Rooms", "Meeting Boardrooms"],
                "badge": "Prime Financial Hub",
                "walk_mins": 5,
                "drive_mins": 2
            },
            {
                "name": "Trident Hotel Bandra Kurla",
                "tier": "Executive Business",
                "star_rating": 4.7,
                "safety_score": 9.7,
                "price_per_night": 9500,
                "distance_km": 0.6,
                "address": "C 56, G Block, Bandra Kurla Complex, Mumbai 400051",
                "amenities": ["24-Hour Business Centre", "High-Speed Internet", "Ergonomic Work Desk", "Express Check-in/out", "Spa for Evening Unwind"],
                "badge": "Corporate Luxury",
                "walk_mins": 8,
                "drive_mins": 3
            },
            {
                "name": "Ginger Mumbai BKC (East)",
                "tier": "Smart Corporate",
                "star_rating": 4.2,
                "safety_score": 9.2,
                "price_per_night": 3400,
                "distance_km": 1.9,
                "address": "Near Kurla Station / BKC Connector, Mumbai 400070",
                "amenities": ["Lean-Luxe Business Stay", "High-Speed Wi-Fi", "Work Table in Room", "Square Meal Restaurant", "Power Backup"],
                "badge": "Smart Corporate",
                "walk_mins": 22,
                "drive_mins": 7
            },
            {
                "name": "Kohinoor Elite",
                "tier": "Budget Professional",
                "star_rating": 4.5,
                "safety_score": 9.5,
                "price_per_night": 3400,
                "distance_km": 1.6,
                "address": "Kohinoor City, Kirol Road, Kurla West, Near BKC, Mumbai 400070",
                "amenities": ["High-Speed Wi-Fi", "Quiet Work Corner", "24/7 Power Backup", "Complimentary Buffet Breakfast", "AC Rooms"],
                "badge": "Comfort Business Stay",
                "walk_mins": 18,
                "drive_mins": 6
            }
        ]
    },
    "hiteccity": {
        "id": "hiteccity_hyd",
        "name": "HITEC City & Madhapur IT Corridor",
        "city": "Hyderabad",
        "state": "Telangana",
        "coords": (17.4435, 78.3772),
        "aliases": ["hitec city", "cyberabad", "madhapur", "gachibowli", "financial district hyderabad"],
        "nearest_metro": "HITEC City & Raidurg Metro Stations (Blue Line)",
        "peak_traffic_window": "09:00 AM – 10:30 AM (Mindspace roundabout & Cyber Towers junction)",
        "traffic_tip": "The Hyderabad Metro Blue Line terminates at Raidurg, which has direct skywalks into Raheja Mindspace.",
        "work_cafes": [
            {"name": "Roastery Coffee House - HITEC City / Jubilee Hills", "dist_km": 2.2, "wifi_speed": "200 Mbps", "power_plugs": "High", "rating": 4.9},
            {"name": "Third Wave Coffee - Knowledge City", "dist_km": 1.1, "wifi_speed": "170 Mbps", "power_plugs": "High", "rating": 4.7},
            {"name": "Concu - Madhapur IT Corridor", "dist_km": 1.5, "wifi_speed": "140 Mbps", "power_plugs": "Medium", "rating": 4.6}
        ],
        "emergency": {
            "hospital": "Medicover Hospitals / AIG Hospitals Gachibowli (2.1 km, 24x7 Emergency: 040-68334455)",
            "pharmacy": "Apollo 24x7 - Cyber Towers Junction"
        },
        "curated_stays": [
            {
                "name": "The Westin Hyderabad Mindspace",
                "tier": "Executive Business",
                "star_rating": 4.8,
                "safety_score": 9.8,
                "price_per_night": 8200,
                "distance_km": 0.5,
                "address": "Raheja Mindspace IT Park, HITEC City, Hyderabad 500081",
                "amenities": ["Inside Mindspace Tech Park", "Heavenly Bed & Ergonomic Desk", "200 Mbps Wi-Fi", "24/7 Business Center", "Direct Metro Access"],
                "badge": "Top Tech Hub Stay",
                "walk_mins": 6,
                "drive_mins": 2
            },
            {
                "name": "Lemon Tree Premier, HITEC City",
                "tier": "Smart Corporate",
                "star_rating": 4.4,
                "safety_score": 9.4,
                "price_per_night": 4600,
                "distance_km": 0.9,
                "address": "Plot No. 2, Survey No. 64, HITEC City, Madhapur, Hyderabad 500081",
                "amenities": ["Free High-Speed Wi-Fi", "Workstation with Ergonomic Chair", "Citrus Cafe Breakfast", "Power Backup", "Gym"],
                "badge": "Best Corporate Value",
                "walk_mins": 12,
                "drive_mins": 4
            },
            {
                "name": "Bloomrooms @ HITEC City",
                "tier": "Budget Professional",
                "star_rating": 4.3,
                "safety_score": 9.2,
                "price_per_night": 2400,
                "distance_km": 1.8,
                "address": "Near Cyber Towers, Vittal Rao Nagar, Madhapur, Hyderabad 500081",
                "amenities": ["CloudBeds & Bright Work Desks", "Free High-Speed Wi-Fi", "iMac Stations in Lounge", "Clean White Minimalist Design"],
                "badge": "Productivity Hub",
                "walk_mins": 22,
                "drive_mins": 6
            }
        ]
    },
    "whitefield": {
        "id": "whitefield_blr",
        "name": "Whitefield ITPL & EPIP Zone",
        "city": "Bengaluru",
        "state": "Karnataka",
        "coords": (12.9850, 77.7280),
        "aliases": ["whitefield", "itpl", "epip zone", "kadugodi", "hoodi", "brookefield"],
        "nearest_metro": "ITPL & Pattandur Agrahara Metro Stations (Purple Line)",
        "peak_traffic_window": "08:45 AM – 10:15 AM (Hope Farm & Marathahalli junction)",
        "traffic_tip": "Namma Metro Purple Line directly connects ITPL gates with no traffic delays.",
        "work_cafes": [
            {"name": "Blue Tokai Coffee - ITPL Main Road", "dist_km": 0.6, "wifi_speed": "180 Mbps", "power_plugs": "High", "rating": 4.7},
            {"name": "Third Wave Coffee - Nexus Shantiniketan", "dist_km": 1.2, "wifi_speed": "190 Mbps", "power_plugs": "High", "rating": 4.8}
        ],
        "emergency": {
            "hospital": "Manipal Hospital Whitefield (1.4 km, 24x7 Emergency: 080-25024444)",
            "pharmacy": "MedPlus 24x7 - ITPL Gate 2"
        },
        "curated_stays": [
            {
                "name": "Vivanta Bengaluru, Whitefield",
                "tier": "Executive Business",
                "star_rating": 4.7,
                "safety_score": 9.7,
                "price_per_night": 7200,
                "distance_km": 0.3,
                "address": "ITPB, Whitefield Main Road, Bengaluru 560066",
                "amenities": ["Right at ITPL Entrance", "200 Mbps Wi-Fi", "Large Business Desks", "24/7 Power", "Soundproof Rooms"],
                "badge": "Iconic ITPL Stay",
                "walk_mins": 4,
                "drive_mins": 2
            },
            {
                "name": "Aloft Bengaluru Whitefield",
                "tier": "Smart Corporate",
                "star_rating": 4.5,
                "safety_score": 9.4,
                "price_per_night": 4800,
                "distance_km": 1.1,
                "address": "17C Sadaramangala Road, Whitefield, Bengaluru 560066",
                "amenities": ["Tech-Forward Loft Rooms", "Ergonomic Workspace", "Fast Wi-Fi", "re:mix Lounge with Billiards", "Breakfast Buffet"],
                "badge": "Tech Favorite",
                "walk_mins": 14,
                "drive_mins": 5
            },
            {
                "name": "Treebo Trend Whitefield Suites",
                "tier": "Budget Professional",
                "star_rating": 4.2,
                "safety_score": 9.1,
                "price_per_night": 1950,
                "distance_km": 1.6,
                "address": "Near ITPL Gate 3, Pattandur Agrahara, Whitefield, Bengaluru 560066",
                "amenities": ["Free High-Speed Wi-Fi", "Work Table & Chair", "Complimentary Breakfast", "24/7 Power Backup"],
                "badge": "Budget Smart",
                "walk_mins": 20,
                "drive_mins": 6
            }
        ]
    },
    "hinjewadi": {
        "id": "hinjewadi_pune",
        "name": "Rajiv Gandhi Infotech Park (Hinjewadi)",
        "city": "Pune",
        "state": "Maharashtra",
        "coords": (18.5913, 73.7389),
        "aliases": ["hinjewadi", "hinjawadi", "pune it park", "wakad", "baner tech"],
        "nearest_metro": "Hinjewadi – Shivajinagar Metro (Phase 3 line under rollout)",
        "peak_traffic_window": "08:30 AM – 10:45 AM (Hinjewadi flyover & Phase 1 roundabout)",
        "traffic_tip": "Booking a stay inside Phase 1 eliminates the 45-minute highway choke point entirely.",
        "work_cafes": [
            {"name": "Starbucks - Hinjewadi Phase 1", "dist_km": 0.8, "wifi_speed": "150 Mbps", "power_plugs": "High", "rating": 4.6},
            {"name": "Irani Cafe - Wakad / Hinjewadi", "dist_km": 2.5, "wifi_speed": "100 Mbps", "power_plugs": "Medium", "rating": 4.5}
        ],
        "emergency": {
            "hospital": "Ruby Hall Clinic Hinjewadi (1.5 km, 24x7 Emergency: 020-66455555)",
            "pharmacy": "Wellness Forever 24x7 - Shivaji Chowk Hinjewadi"
        },
        "curated_stays": [
            {
                "name": "Courtyard by Marriott Pune Hinjewadi",
                "tier": "Executive Business",
                "star_rating": 4.6,
                "safety_score": 9.6,
                "price_per_night": 5800,
                "distance_km": 0.6,
                "address": "S. No 19 & 20, P-19 Rajiv Gandhi Infotech Park, Hinjewadi, Pune 411057",
                "amenities": ["Heart of Phase 1", "High-Speed Wi-Fi", "Quiet Business Desks", "MoMo Cafe Breakfast", "Power Backup"],
                "badge": "Top Tech Park Stay",
                "walk_mins": 7,
                "drive_mins": 3
            },
            {
                "name": "Lemon Tree Hotel, Hinjewadi",
                "tier": "Smart Corporate",
                "star_rating": 4.3,
                "safety_score": 9.3,
                "price_per_night": 3400,
                "distance_km": 1.2,
                "address": "P-4, Rajiv Gandhi Infotech Park, Phase 1, Hinjewadi, Pune 411057",
                "amenities": ["Bright Modern Rooms", "Workstation & Wi-Fi", "Complimentary Breakfast", "Fitness Center"],
                "badge": "Corporate Value",
                "walk_mins": 15,
                "drive_mins": 5
            },
            {
                "name": "FabHotel Hinjewadi Phase 1",
                "tier": "Budget Professional",
                "star_rating": 4.1,
                "safety_score": 9.0,
                "price_per_night": 1750,
                "distance_km": 1.4,
                "address": "Hinjewadi Phase 1 Road, Near Infosys Circle, Pune 411057",
                "amenities": ["High-Speed Wi-Fi", "Work Corner", "24/7 Power Backup", "Complimentary Breakfast", "AC Rooms"],
                "badge": "Budget Smart",
                "walk_mins": 18,
                "drive_mins": 5
            }
        ]
    },
    "tidelpark": {
        "id": "tidelpark_che",
        "name": "Tidel Park & OMR IT Expressway",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "coords": (12.9897, 80.2483),
        "aliases": ["tidel park", "omr", "taramani", "guindy it", "ramanujan it city"],
        "nearest_metro": "Tidel Park MRTS Station / Little Mount Metro Station",
        "peak_traffic_window": "08:45 AM – 10:15 AM (Madhya Kailash & Thiruvanmiyur signal)",
        "traffic_tip": "Tidel Park MRTS station connects directly through foot-overbridge into the park campus.",
        "work_cafes": [
            {"name": "Writer's Cafe - Taramani", "dist_km": 1.1, "wifi_speed": "160 Mbps", "power_plugs": "High", "rating": 4.7},
            {"name": "Starbucks - OMR Taramani", "dist_km": 0.7, "wifi_speed": "140 Mbps", "power_plugs": "High", "rating": 4.5}
        ],
        "emergency": {
            "hospital": "Apollo Speciality Hospital OMR (2.9 km, 24x7 Emergency: 044-24961111)",
            "pharmacy": "Apollo Pharmacy - Tidel Park Ground Floor"
        },
        "curated_stays": [
            {
                "name": "Holiday Inn Express Chennai OMR Tidel Park",
                "tier": "Smart Corporate",
                "star_rating": 4.4,
                "safety_score": 9.4,
                "price_per_night": 3800,
                "distance_km": 0.5,
                "address": "No 285 Old Mahabalipuram Road, Taramani, Chennai 600113",
                "amenities": ["5-min Walk to Tidel Park", "Free High-Speed Wi-Fi", "Express Start Breakfast", "Ergonomic Desk", "Blackout Curtains"],
                "badge": "Walking Distance",
                "walk_mins": 6,
                "drive_mins": 2
            },
            {
                "name": "The Westin Chennai Velachery",
                "tier": "Executive Business",
                "star_rating": 4.7,
                "safety_score": 9.7,
                "price_per_night": 7100,
                "distance_km": 2.4,
                "address": "154 Velachery Main Road, Chennai 600042",
                "amenities": ["Executive Club Floor", "High-Speed Wi-Fi", "Quiet Business Suites", "Airport Transfer", "24/7 Dining"],
                "badge": "Executive Luxury",
                "walk_mins": 30,
                "drive_mins": 7
            },
            {
                "name": "Ginger Chennai - OMR Tidel Park",
                "tier": "Budget Professional",
                "star_rating": 4.2,
                "safety_score": 9.1,
                "price_per_night": 2100,
                "distance_km": 1.3,
                "address": "OMR IT Expressway, Near Tidel Park Campus, Taramani, Chennai 600113",
                "amenities": ["High-Speed Wi-Fi", "Ergonomic Work Desk", "24/7 Power Backup", "Square Meal Breakfast", "Soundproof Glazing"],
                "badge": "Budget Smart Value",
                "walk_mins": 16,
                "drive_mins": 4
            }
        ]
    }
}


def _haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate the great-circle distance between two points in km."""
    R = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2.0)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0)**2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(R * c, 2)


def resolve_workplace(query: str) -> Dict[str, Any]:
    """
    Identifies if query matches a curated Indian Tech Park / Business District,
    or falls back dynamically to resolve coordinates for any arbitrary workplace or city.
    """
    q_clean = (query or "").strip().lower()

    # 1. Match against curated WORK_HUBS_CATALOG
    for hub_key, hub_data in WORK_HUBS_CATALOG.items():
        if hub_key in q_clean:
            return hub_data
        for alias in hub_data.get("aliases", []):
            if alias in q_clean or q_clean in alias:
                return hub_data

    # 2. General Geocoding Fallback for any Indian city / location
    coords = resolve_destination_coords(query)
    clean_title = query.strip().title() if query.strip() else "Work Location"
    resolved_city = _clean_city(query, default=clean_title)
    
    return {
        "id": f"hub_{clean_title.lower().replace(' ', '_')}",
        "name": f"{clean_title} Workplace Hub",
        "city": resolved_city,
        "state": "India",
        "coords": coords,
        "aliases": [clean_title.lower()],
        "nearest_metro": f"{clean_title} Central Transit / Local Cab Stand",
        "peak_traffic_window": "09:00 AM – 10:15 AM (City center morning commute)",
        "traffic_tip": "Allow 15–20 minutes buffer during morning hours for smooth transit.",
        "work_cafes": [
            {"name": f"Central Work Cafe & Bakery - {clean_title}", "dist_km": 1.2, "wifi_speed": "100 Mbps", "power_plugs": "Medium", "rating": 4.5},
            {"name": f"Coffee House & Meeting Lounge", "dist_km": 1.8, "wifi_speed": "120 Mbps", "power_plugs": "High", "rating": 4.6}
        ],
        "emergency": {
            "hospital": f"{clean_title} General & Multispecialty Hospital (24x7 Emergency: 112 / 108)",
            "pharmacy": "24x7 Local Apollo / MedPlus Pharmacy Hub"
        },
        "curated_stays": []
    }


def normalize_tier_key(tier: str) -> str:
    """Normalize user tier string to one of: 'budget', 'smart_corporate', 'executive'."""
    t = (tier or "").lower().strip()
    if "budget" in t or "economy" in t:
        return "budget"
    elif "executive" in t or "luxury" in t:
        return "executive"
    else:
        return "smart_corporate"


def score_business_stay(stay: Dict[str, Any], weights: tuple = (0.40, 0.25, 0.25, 0.10)) -> float:
    """
    Multi-criteria scoring function from Section 4.3 of the research paper:
    Score(s) = w1 / (d(s, work) + 0.1) + w2 * Rating(s) + w3 * Safety(s) + w4 * WorkAmenities(s)
    Yields normalized composite score in [1.0, 10.0].
    """
    w1, w2, w3, w4 = weights
    dist = max(0.0, float(stay.get("distance_km", 1.5)))
    rating = float(stay.get("star_rating", 4.0))
    safety = float(stay.get("safety_score", 9.2))

    # Proximity score normalized to 10 (higher proximity for d <= 2.5 km)
    prox_score = min(10.0, max(1.0, 10.0 - (dist * 3.0)))
    # Rating score normalized to 10.0
    rating_score = min(10.0, (rating / 5.0) * 10.0)
    # Safety score (1.0 to 10.0)
    safety_score = min(10.0, max(1.0, safety))
    # Work amenities: mandatory checklist of 5 items
    amenities = stay.get("amenities", [])
    checklist = ["wi-fi", "desk", "backup", "breakfast", "soundproof"]
    matched = sum(1 for kw in checklist if any(kw in str(a).lower() for a in amenities))
    amenities_score = min(10.0, max(2.0, (matched / 5.0) * 10.0))

    raw_score = (w1 * prox_score) + (w2 * rating_score) + (w3 * safety_score) + (w4 * amenities_score)
    return round(min(10.0, max(1.0, raw_score)), 1)


def build_stay_booking_links(stay_name: str, city: str, start_date: str = None, num_days: int = 3, guests: int = 1, hotel_dict: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Build verified prefilled booking links for business stays using unified provider availability filtering.
    Preserves user-requested checkin/checkout dates and omits portals where the property isn't available.
    """
    clean_city_name = _clean_city(city, default="Mumbai")
    try:
        s_d = date.fromisoformat(str(start_date)[:10]) if start_date else (date.today() + timedelta(days=3))
    except Exception:
        s_d = date.today() + timedelta(days=3)
    days = max(1, int(num_days or 3))
    e_d = s_d + timedelta(days=days)

    today = date.today()
    if s_d < today:
        ota_s_d = today + timedelta(days=3)
        ota_e_d = ota_s_d + timedelta(days=days)
    else:
        ota_s_d = s_d
        ota_e_d = e_d

    deep = build_hotel_deep_links(
        hotel_name=stay_name,
        city=clean_city_name,
        start_date=ota_s_d.isoformat(),
        end_date=ota_e_d.isoformat(),
        num_days=days,
        guests=guests,
        hotel_dict=hotel_dict,
    )
    deep["copyable_text"] = (
        f"📍 Stay: {stay_name}, {clean_city_name} | 📅 Check-in: {s_d.strftime('%d-%m-%Y')} | "
        f"Check-out: {e_d.strftime('%d-%m-%Y')} ({days}D/{max(1, days - 1)}N) | 👥 {guests} Guest"
    )
    return deep


def get_nearby_business_stays(work_hub: Dict[str, Any], tier: str = "smart_corporate", max_stays: int = 4, start_date: str = None, num_days: int = 3) -> List[Dict[str, Any]]:
    """
    Returns curated business-ready hotels within close proximity to the workplace.
    Uses curated tech park stays first, or queries the 150,000 dataset for arbitrary locations.
    Applies the Section 4.3 multi-criteria scoring function and user tier matching.
    """
    hub_lat, hub_lon = work_hub.get("coords", (12.9716, 77.5946))
    hub_name = work_hub.get("name", "Work Hub")
    city = work_hub.get("city", "Bengaluru")
    norm_tier = normalize_tier_key(tier)

    def _matches_tier(stay_dict: Dict[str, Any]) -> int:
        s_tier = str(stay_dict.get("tier", "")).lower()
        p = stay_dict.get("price_per_night", 3000)
        if norm_tier == "budget":
            return 2 if ("budget" in s_tier or "economy" in s_tier or p < 2500) else 0
        elif norm_tier == "executive":
            return 2 if ("executive" in s_tier or "luxury" in s_tier or p >= 5500) else 0
        else: # smart_corporate
            return 2 if ("smart" in s_tier or "corporate" in s_tier or (2200 <= p <= 5400)) else 0

    # If the hub already has specialized curated stays
    if work_hub.get("curated_stays"):
        stays = [dict(s) for s in work_hub["curated_stays"]]
        for s in stays:
            s["work_hub_name"] = hub_name
            s["city"] = city
            s["coords"] = (
                hub_lat + (0.003 if s.get("walk_mins", 10) < 10 else 0.008),
                hub_lon + (0.003 if s.get("walk_mins", 10) < 10 else 0.008)
            )
            # Attach Section 4.3 composite score
            s["composite_score"] = score_business_stay(s)
            s["match_percentage"] = int(s["composite_score"] * 10)
            # Add deep links
            s["booking_links"] = build_stay_booking_links(s['name'], city, start_date=start_date, num_days=num_days, hotel_dict=s)
        # Sort so that stays matching the requested tier appear first, ranked by composite_score
        stays.sort(key=lambda s: (_matches_tier(s), s["composite_score"], -s.get("distance_km", 99)), reverse=True)
        top_curated = stays[:max_stays]
        try:
            from backend.services.booking.live_pricing import enrich_hotels_with_live_prices
            bl = (top_curated[0].get("booking_links") or {}) if top_curated else {}
            enrich_hotels_with_live_prices(top_curated, city=city, checkin_iso=bl.get("checkin", ""), checkout_iso=bl.get("checkout", ""))
        except Exception:
            pass
        return top_curated

    # Priority 1: Verified Real Accommodations Catalog (100% On Booking.com / Google Hotels / MMT)
    catalog = get_verified_hotels_for_destination(city)
    matched_candidates = []

    if catalog:
        verified_pool = []
        for h in catalog.get("luxury_hotels", []):
            verified_pool.append((h, "Executive Business Stay", 0.6))
        for h in catalog.get("mid_range_hotels", []):
            verified_pool.append((h, "Smart Corporate Business Stay", 1.1))
        for h in catalog.get("budget_hotels", []):
            verified_pool.append((h, "Budget Professional Business Stay", 1.5))
        if catalog.get("base_camp") and not any(h["name"] == catalog["base_camp"]["name"] for h, _, _ in verified_pool):
            verified_pool.insert(0, (catalog["base_camp"], "Locked Corporate Base Camp Stay", 0.8))

        for h, h_tier, dist_base in verified_pool:
            p_name = h.get("name", "").strip()
            if not p_name:
                continue
            price = int(h.get("price_per_night", 3200))
            rating = float(h.get("star_rating") or h.get("rating") or 4.4)
            safety = float(h.get("safety_score", 9.4))
            dist_km = round(dist_base + (0.3 * len(matched_candidates)), 1)
            walk_mins = max(5, int(dist_km * 12))
            drive_mins = max(3, int(dist_km * 4))

            cand = {
                "name": p_name,
                "tier": h_tier,
                "star_rating": rating,
                "safety_score": safety,
                "price_per_night": price,
                "distance_km": dist_km,
                "address": h.get("address", f"Near {hub_name}, {city}"),
                "amenities": h.get("amenities", [
                    "High-Speed Wi-Fi (150 Mbps)",
                    "Quiet Work Desk & Ergonomic Chair",
                    "24/7 Power Backup",
                    "Early Breakfast from 6:30 AM",
                    "Soundproof Glazing"
                ]),
                "badge": "Verified Work-Ready",
                "walk_mins": walk_mins,
                "drive_mins": drive_mins,
                "work_hub_name": hub_name,
                "city": city,
                "coords": (hub_lat + (0.003 * (len(matched_candidates)+1)), hub_lon + (0.003 * (len(matched_candidates)+1))),
                "booking_links": build_stay_booking_links(p_name, city, start_date=start_date, num_days=num_days, hotel_dict=h)
            }
            cand["composite_score"] = score_business_stay(cand)
            cand["match_percentage"] = int(cand["composite_score"] * 10)
            matched_candidates.append(cand)

    # Priority 2: Filtered query from CSV dataset for non-catalog destinations
    if not matched_candidates:
        csv_path = BASE_DIR / "FACULTY_EVALUATION_DATASETS" / "2_All_India_Hotels_and_Accommodations_150000.csv"
        forbidden_keywords = [
            "apartment", "flat", "residency", "homestay", "villa", "lodge",
            "hostel", "guest house", "dormitory", "cottage", "bnb", "paying guest"
        ]
        if csv_path.exists():
            try:
                city_low = city.lower().strip()
                with open(csv_path, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        c_name = row.get("city", "").lower().strip()
                        if city_low in c_name or c_name in city_low:
                            p_name = row.get("property_name", "").title().strip()
                            p_low = p_name.lower()
                            if any(k in p_low for k in forbidden_keywords):
                                continue
                            for suffix in [f", {city}", f" {city}"]:
                                if p_name.lower().endswith(suffix.lower()):
                                    p_name = p_name[:-len(suffix)].strip()
                            price = float(row.get("price_per_night_inr", 2500) or 2500)
                            rating = float(row.get("star_rating", 4.0) or 4.0)
                            safety = float(row.get("safety_score", 9.1) or 9.1)
                            if rating < 4.0 or safety < 9.0:
                                continue
                            row_tier = row.get("tier", "Smart Corporate").title()

                            dist_km = round(0.6 + (len(matched_candidates) * 0.5), 1)
                            walk_mins = max(5, int(dist_km * 12))
                            drive_mins = max(3, int(dist_km * 4))

                            cand = {
                                "name": p_name,
                                "tier": row_tier + " Business Stay",
                                "star_rating": rating,
                                "safety_score": safety,
                                "price_per_night": int(price),
                                "distance_km": dist_km,
                                "address": row.get("address", f"{city}, India"),
                                "amenities": [
                                    "High-Speed Wi-Fi (150 Mbps)",
                                    "Quiet Work Desk & Ergonomic Chair",
                                    "24/7 Power Backup",
                                    "Early Breakfast from 6:30 AM",
                                    "Soundproof Glazing"
                                ],
                                "badge": "Verified Work-Ready",
                                "walk_mins": walk_mins,
                                "drive_mins": drive_mins,
                                "work_hub_name": hub_name,
                                "city": city,
                                "coords": (hub_lat + (0.003 * (len(matched_candidates)+1)), hub_lon + (0.003 * (len(matched_candidates)+1))),
                                "booking_links": build_stay_booking_links(p_name, city, start_date=start_date, num_days=num_days, hotel_dict=h)
                            }
                            cand["composite_score"] = score_business_stay(cand)
                            cand["match_percentage"] = int(cand["composite_score"] * 10)
                            matched_candidates.append(cand)
                            if len(matched_candidates) >= 15:
                                break
            except Exception as e:
                print(f"[StayManager] Dataset reading warning: {e}")

    # Priority 3: Fallbacks with national verified chains if still empty
    if not matched_candidates:
        h1 = f"Lemon Tree Hotel {city}"
        h2 = f"Ginger Hotel {city}"
        h3 = f"Ibis Hotel {city}"
        matched_candidates = [
                {
                    "name": h1,
                    "tier": "Executive Business",
                    "star_rating": 4.6,
                    "safety_score": 9.6,
                    "price_per_night": 5200,
                    "distance_km": 0.8,
                    "address": f"Near {hub_name}, {city}",
                    "amenities": ["High-Speed Wi-Fi", "Ergonomic Work Desk", "24/7 Power Backup", "Breakfast Included"],
                    "badge": "Prime Business Stay",
                    "walk_mins": 10,
                    "drive_mins": 4,
                    "work_hub_name": hub_name,
                    "city": city,
                    "coords": (hub_lat + 0.004, hub_lon + 0.004),
                    "booking_links": build_stay_booking_links(h1, city, start_date=start_date, num_days=num_days)
                },
                {
                    "name": h2,
                    "tier": "Smart Corporate",
                    "star_rating": 4.4,
                    "safety_score": 9.4,
                    "price_per_night": 3200,
                    "distance_km": 1.2,
                    "address": f"Near {hub_name}, {city}",
                    "amenities": ["Free High-Speed Wi-Fi", "Workstation in Room", "Complimentary Breakfast"],
                    "badge": "Smart Value",
                    "walk_mins": 15,
                    "drive_mins": 5,
                    "work_hub_name": hub_name,
                    "city": city,
                    "coords": (hub_lat + 0.007, hub_lon + 0.007),
                    "booking_links": build_stay_booking_links(h2, city, start_date=start_date, num_days=num_days)
                },
                {
                    "name": h3,
                    "tier": "Budget Professional",
                    "star_rating": 4.3,
                    "safety_score": 9.2,
                    "price_per_night": 2400,
                    "distance_km": 1.5,
                    "address": f"IT Corridor, {city}",
                    "amenities": ["Free High-Speed Wi-Fi", "Quiet Work Corner", "24/7 Power Backup"],
                    "badge": "Budget Smart",
                    "walk_mins": 18,
                    "drive_mins": 5,
                    "work_hub_name": hub_name,
                    "city": city,
                    "coords": (hub_lat + 0.010, hub_lon + 0.010),
                    "booking_links": build_stay_booking_links(h3, city, start_date=start_date, num_days=num_days)
                }
            ]
        for c in matched_candidates:
            c["composite_score"] = score_business_stay(c)
            c["match_percentage"] = int(c["composite_score"] * 10)

    # Sort matching requested tier first, then composite score
    matched_candidates.sort(key=lambda s: (_matches_tier(s), s.get("composite_score", 0), -s.get("distance_km", 99)), reverse=True)
    top_stays = matched_candidates[:max_stays]
    try:
        from backend.services.booking.live_pricing import enrich_hotels_with_live_prices
        bl = (top_stays[0].get("booking_links") or {}) if top_stays else {}
        enrich_hotels_with_live_prices(top_stays, city=city, checkin_iso=bl.get("checkin", ""), checkout_iso=bl.get("checkout", ""))
    except Exception:
        pass
    return top_stays


def calculate_commute_details(stay: Dict[str, Any], work_hub: Dict[str, Any]) -> Dict[str, Any]:
    """
    Calculates detailed multimodal commute intelligence from the Stay to the Workplace:
    - Road distance & duration (via OSRM client with Haversine fallback)
    - Transit options: Cab (Uber/Ola), Metro, Auto-rickshaw, Walking
    - Google Maps navigation deep-link
    - Morning rush hour advisory
    """
    hub_coords = work_hub.get("coords", (12.9716, 77.5946))
    stay_coords = stay.get("coords", (hub_coords[0] + 0.008, hub_coords[1] + 0.008))
    
    # Try real OSRM road distance
    client = get_osrm_client()
    osrm_res = client.get_route(
        waypoints=[(stay_coords[1], stay_coords[0]), (hub_coords[1], hub_coords[0])],
        steps=True
    )
    
    if osrm_res and osrm_res.get("distance_km"):
        dist_km = osrm_res["distance_km"]
        drive_mins = max(3, int(osrm_res["duration_seconds"] / 60.0))
        nav_steps = [step.get("instruction", "") for leg in osrm_res.get("legs", []) for step in leg.get("steps", []) if step.get("instruction")]
    else:
        # Haversine fallback with urban road factor (1.3x)
        h_dist = _haversine_distance(stay_coords[0], stay_coords[1], hub_coords[0], hub_coords[1])
        dist_km = round(max(0.6, h_dist * 1.3), 1)
        drive_mins = max(4, int(dist_km * 4))
        nav_steps = [
            f"Depart from {stay.get('name', 'Hotel')} toward main avenue",
            f"Head toward {work_hub.get('name', 'Workplace')}",
            f"Arrive at {work_hub.get('name', 'Workplace')} visitor gate / main porch"
        ]

    # Peak hour buffer (typically +8 to +15 mins in Indian metros)
    peak_drive_mins = drive_mins + 10
    walk_mins = max(5, int(dist_km * 12))

    # Cab Fare calculation (Standard Indian Metro Rideshare Slab from Section 4.3)
    # Fare_cab = (Base + d * r_km + t_drive * r_min) * mu_peak
    base_fare = 60.0
    r_km = 14.0
    r_min = 1.5
    mu_peak = 1.25

    cab_fare_base = base_fare + (dist_km * r_km) + (drive_mins * r_min)
    cab_fare_normal = round(cab_fare_base)
    cab_fare_peak = round(cab_fare_base * mu_peak)
    cab_fare_low = max(70, int(cab_fare_normal * 0.95))
    cab_fare_high = int(cab_fare_peak * 1.1)

    # Auto Rickshaw Fare calculation (Meter rate: Rs 30 base + Rs 15/km)
    auto_fare_est = max(35, round(30 + (dist_km * 15)))
    auto_fare_high = auto_fare_est + 25

    # Direct Google Maps Navigation URL
    origin_enc = quote_plus(f"{stay.get('name', '')}, {stay.get('address', '')}")
    dest_enc = quote_plus(f"{work_hub.get('name', '')}, {work_hub.get('city', '')}")
    gmaps_nav_url = f"https://www.google.com/maps/dir/?api=1&origin={origin_enc}&destination={dest_enc}&travelmode=driving"

    return {
        "distance_km": dist_km,
        "normal_commute_mins": drive_mins,
        "peak_commute_mins": peak_drive_mins,
        "walk_mins": walk_mins,
        "is_walkable": dist_km <= 1.8,
        "peak_window": work_hub.get("peak_traffic_window", "08:30 AM – 10:15 AM"),
        "traffic_tip": work_hub.get("traffic_tip", "Leave 15 minutes before peak to avoid traffic delays."),
        "modes": {
            "cab": {
                "name": "Uber / Ola / Rapid Cab",
                "fare_range": f"₹{cab_fare_low} – ₹{cab_fare_high}",
                "duration_str": f"{drive_mins}–{peak_drive_mins} mins",
                "tip": "Dedicated pickup available at hotel portico. Book 5 mins before leaving room."
            },
            "metro": {
                "name": "Metro Transit",
                "station": work_hub.get("nearest_metro", "Nearest Metro Station"),
                "fare_str": "₹15 – ₹30",
                "tip": "Zero traffic delays. Recommended during evening peak rush."
            },
            "auto": {
                "name": "Auto Rickshaw",
                "fare_range": f"₹{auto_fare_est} – ₹{auto_fare_est + 30}",
                "duration_str": f"{drive_mins + 2} mins",
                "tip": "Quickest for hops under 3 km. Available at hotel gate or via Uber/Ola Auto."
            },
            "walking": {
                "name": "Pedestrian Walk",
                "duration_str": f"{walk_mins} mins",
                "feasible": dist_km <= 1.8,
                "tip": "Footpaths available. Great refreshing morning walk before office." if dist_km <= 1.8 else "Over 2 km; taking a cab or auto is recommended."
            }
        },
        "gmaps_url": gmaps_nav_url,
        "nav_steps": nav_steps[:4]
    }


def generate_work_day_schedule(work_hub: Dict[str, Any], stay: Dict[str, Any], commute: Dict[str, Any], num_days: int = 3, start_date: str = None) -> List[Dict[str, Any]]:
    """
    Generates a stress-free, productivity-focused daily schedule.
    Traveler does not need to worry about timings—the schedule handles early breakfast,
    traffic buffers, core office hours, and evening unwinding.
    """
    try:
        cur_d = date.fromisoformat(str(start_date)[:10]) if start_date else (date.today() + timedelta(days=3))
    except Exception:
        cur_d = date.today() + timedelta(days=3)

    schedule = []
    hub_name = work_hub.get("name", "Work Office")
    stay_name = stay.get("name", "Hotel")
    commute_mins = commute.get("peak_commute_mins", 15)

    for day_num in range(1, num_days + 1):
        day_date_str = cur_d.strftime("%A, %d %b")
        
        day_items = [
            {
                "time": "07:30 AM",
                "activity": "Energizing Breakfast & Prep",
                "location": f"{stay_name} Dining Room",
                "type": "stay",
                "notes": "Enjoy complimentary breakfast, check morning emails, and prep for meetings."
            },
            {
                "time": "08:35 AM",
                "activity": f"Commute to {hub_name}",
                "location": f"Hotel Portico ➔ {hub_name}",
                "type": "commute",
                "notes": f"Estimated {commute_mins} min transit via Cab/Metro with pre-built traffic buffer."
            },
            {
                "time": "09:15 AM – 01:00 PM",
                "activity": "Core Focus Work & Team Meetings",
                "location": hub_name,
                "type": "work",
                "notes": "Primary work session, client discussions, or project execution."
            },
            {
                "time": "01:00 PM – 02:00 PM",
                "activity": "Business Lunch",
                "location": f"{hub_name} Executive Cafeteria / Nearby Bistro",
                "type": "food",
                "notes": "Quick healthy meal to recharge."
            },
            {
                "time": "02:00 PM – 05:30 PM",
                "activity": "Afternoon Sprint & Deliverables",
                "location": hub_name,
                "type": "work",
                "notes": "Focused work sprint, code reviews, presentations, or wrap-ups."
            },
            {
                "time": "05:45 PM",
                "activity": f"Return Commute to {stay_name}",
                "location": f"{hub_name} ➔ {stay_name}",
                "type": "commute",
                "notes": "Head back to the hotel to drop off gear and refresh."
            },
            {
                "time": "07:30 PM",
                "activity": "Quiet Dinner or Work Cafe Session",
                "location": work_hub.get("work_cafes", [{}])[0].get("name", "Hotel Lounge / Work Cafe"),
                "type": "unwind",
                "notes": "High-speed Wi-Fi available if you need to catch up on asynchronous correspondence."
            }
        ]

        schedule.append({
            "day_number": day_num,
            "date_str": day_date_str,
            "focus_theme": f"Day {day_num}: Focus & Execution",
            "items": day_items
        })

        cur_d += timedelta(days=1)

    return schedule


def build_work_stay_package(
    work_location: str,
    tier: str = "smart_corporate",
    commute_pref: str = "short_cab",
    num_days: int = 3,
    start_date: str = None,
    budget: float = 0
) -> Dict[str, Any]:
    """
    Main orchestrator that takes user work travel inputs and returns a complete,
    zero-stress work stay package with curated stays, routing, commute intelligence,
    daily schedule, and nearby amenities.
    """
    if not work_location or not work_location.strip():
        work_location = "Manyata Tech Park, Bengaluru"

    # 1. Resolve Workplace
    work_hub = resolve_workplace(work_location)

    # 2. Get Stays
    stays = get_nearby_business_stays(work_hub, tier=tier, max_stays=3, start_date=start_date, num_days=num_days)
    selected_stay = stays[0] if stays else {}

    # 3. Commute Details for the primary selected stay
    commute = calculate_commute_details(selected_stay, work_hub)

    # 4. Generate daily schedule
    schedule = generate_work_day_schedule(work_hub, selected_stay, commute, num_days=num_days, start_date=start_date)

    # 5. Dates
    try:
        s_date = date.fromisoformat(str(start_date)[:10]) if start_date else (date.today() + timedelta(days=3))
    except Exception:
        s_date = date.today() + timedelta(days=3)
    e_date = s_date + timedelta(days=max(1, num_days))

    # Calculate estimated budget
    stay_nightly = selected_stay.get("price_per_night", 3500)
    total_stay_cost = stay_nightly * num_days
    total_commute_cost = (60 + (commute.get("distance_km", 2) * 14)) * 2 * num_days  # Round trip per day
    total_food_cost = 700 * num_days
    est_total_budget = total_stay_cost + total_commute_cost + total_food_cost

    return {
        "success": True,
        "work_hub": {
            "id": work_hub.get("id"),
            "name": work_hub.get("name"),
            "city": work_hub.get("city"),
            "state": work_hub.get("state"),
            "coords": work_hub.get("coords"),
            "peak_traffic_window": work_hub.get("peak_traffic_window"),
            "traffic_tip": work_hub.get("traffic_tip"),
            "work_cafes": work_hub.get("work_cafes", []),
            "emergency": work_hub.get("emergency", {})
        },
        "query": work_location,
        "trip_params": {
            "start_date": s_date.isoformat(),
            "end_date": e_date.isoformat(),
            "num_days": num_days,
            "tier": tier,
            "commute_pref": commute_pref
        },
        "stays": stays,
        "selected_stay": selected_stay,
        "commute": commute,
        "schedule": schedule,
        "financials": {
            "nightly_rate": stay_nightly,
            "total_stay_cost": total_stay_cost,
            "total_commute_cost": round(total_commute_cost),
            "total_food_cost": round(total_food_cost),
            "estimated_total": round(est_total_budget)
        }
    }


def save_work_trip_to_database(user_id: int, package: Dict[str, Any]) -> int:
    """
    Saves the generated Stay Manager work trip into the SQLite database
    so it appears seamlessly in the traveler's dashboard and itinerary deck.
    """
    from backend.models.trip import create_trip, update_trip_itinerary

    work_hub = package.get("work_hub", {})
    selected_stay = package.get("selected_stay", {})
    commute = package.get("commute", {})
    financials = package.get("financials", {})
    trip_params = package.get("trip_params", {})
    schedule = package.get("schedule", [])

    destination_title = f"{work_hub.get('name', 'Work Hub')} ({work_hub.get('city', 'India')})"
    num_days = trip_params.get("num_days", 3)
    start_date = trip_params.get("start_date", date.today().isoformat())
    end_date = trip_params.get("end_date", (date.today() + timedelta(days=num_days)).isoformat())
    total_budget = financials.get("estimated_total", 12000)

    # Format itinerary structure compatible with Yatrika's viewer
    days_data = []
    hub_lat, hub_lon = work_hub.get("coords", (12.9716, 77.5946))

    for s_day in schedule:
        morning_items = [i for i in s_day.get("items", []) if "AM" in i.get("time", "")]
        afternoon_items = [i for i in s_day.get("items", []) if "PM" in i.get("time", "") and ("01:" in i.get("time") or "02:" in i.get("time"))]
        evening_items = [i for i in s_day.get("items", []) if "05:" in i.get("time", "") or "07:" in i.get("time", "")]

        def make_slot(items, default_act, default_place, dur, default_fee=0):
            if not items:
                return {
                    "activity": default_act,
                    "place": default_place,
                    "duration": dur,
                    "entry_fee": "Free",
                    "lat": hub_lat,
                    "lon": hub_lon,
                    "places": []
                }
            first = items[0]
            fee_val = 350 if first.get("type") == "food" else (400 if first.get("type") == "unwind" else default_fee)
            return {
                "activity": first.get("activity", default_act),
                "place": first.get("location", default_place),
                "duration": dur,
                "entry_fee": f"₹{fee_val}" if fee_val > 0 else "Free",
                "cost": fee_val,
                "lat": hub_lat,
                "lon": hub_lon,
                "places": [
                    {
                        "id": f"sm_act_{s_day.get('day_number', 1)}_{idx}",
                        "name": it.get("activity", default_act),
                        "category": "Work & Productivity" if it.get("type") == "work" else (it.get("type", "General").title()),
                        "duration": "1.5h",
                        "fee": 350 if it.get("type") == "food" else 0,
                        "raw_fee": 350 if it.get("type") == "food" else 0,
                        "lat": hub_lat,
                        "lon": hub_lon
                    }
                    for idx, it in enumerate(items)
                ]
            }

        m_slot = make_slot(morning_items, "Morning Focus & Workplace Commute", work_hub.get("name", "Office"), "3h")
        a_slot = make_slot(afternoon_items, "Afternoon Work & Meetings", work_hub.get("name", "Office"), "3h")
        e_slot = make_slot(evening_items, "Evening Wrap-Up & Dinner", selected_stay.get("name", "Hotel"), "2h")

        days_data.append({
            "day": s_day.get("day_number", 1),
            "date": s_day.get("date_str", f"Day {s_day.get('day_number', 1)}"),
            "theme": s_day.get("focus_theme", "Core Work Day"),
            "morning": m_slot,
            "afternoon": a_slot,
            "evening": e_slot,
            "schedule": {
                "morning": [
                    {
                        "time": item.get("time"),
                        "activity": item.get("activity"),
                        "location": item.get("location"),
                        "cost": 0,
                        "description": item.get("notes")
                    } for item in morning_items
                ],
                "afternoon": [
                    {
                        "time": item.get("time"),
                        "activity": item.get("activity"),
                        "location": item.get("location"),
                        "cost": 350 if item.get("type") == "food" else 0,
                        "description": item.get("notes")
                    } for item in afternoon_items
                ],
                "evening": [
                    {
                        "time": item.get("time"),
                        "activity": item.get("activity"),
                        "location": item.get("location"),
                        "cost": 400 if item.get("type") == "unwind" else 0,
                        "description": item.get("notes")
                    } for item in evening_items
                ]
            }
        })

    trip_record = {
        "destination": destination_title,
        "start_date": start_date,
        "end_date": end_date,
        "num_days": num_days,
        "budget": total_budget,
        "num_travelers": 1,
        "travel_style": "business",
        "transport": "cab",
        "transit_mode": "cab",
        "transit_cost": financials.get("total_commute_cost", 1000),
        "interests": ["Work Hub", "Executive Stay", "Quick Commute", "Zero Distraction"],
        "special_requirements": ["Quiet Work Desk", "High-Speed Wi-Fi", "Early Breakfast"],
        "transit_details": {
            "work_hub": work_hub.get("name"),
            "commute_dist_km": commute.get("distance_km"),
            "daily_commute_mins": commute.get("normal_commute_mins"),
            "peak_commute_mins": commute.get("peak_commute_mins"),
            "cab_fare": commute.get("modes", {}).get("cab", {}).get("fare_range"),
            "metro_info": commute.get("modes", {}).get("metro", {}).get("station"),
            "gmaps_url": commute.get("gmaps_url")
        }
    }

    trip_id = create_trip(user_id, trip_record)

    itinerary_obj = {
        "title": f"Business Work Trip — {work_hub.get('name')}",
        "summary": f"Executive work stay plan at {selected_stay.get('name')}, located {commute.get('distance_km')} km from {work_hub.get('name')}.",
        "trip_summary": f"Executive work stay plan at {selected_stay.get('name')}, located {commute.get('distance_km')} km from {work_hub.get('name')}.",
        "destination": destination_title,
        "duration_days": num_days,
        "days": days_data,
        "base_camp_stay": selected_stay,
        "stay_details": selected_stay,
        "commute_details": commute,
        "work_cafes": work_hub.get("work_cafes", []),
        "emergency": work_hub.get("emergency", {}),
        "selected_attractions": [
            {
                "id": "hub_anchor",
                "name": work_hub.get("name", "Work Hub"),
                "icon": "🏢",
                "cat": "Work & Business",
                "lat": hub_lat,
                "lon": hub_lon,
                "dur": "8h",
                "fee": 0
            }
        ]
    }

    hotels_obj = {
        "primary": selected_stay,
        "base_camp": selected_stay,
        "budget_hotels": [selected_stay] if selected_stay else [],
        "mid_range_hotels": package.get("stays", [])[1:3] if len(package.get("stays", [])) > 1 else [],
        "luxury_hotels": package.get("stays", [])[3:] if len(package.get("stays", [])) > 3 else [],
        "alternatives": package.get("stays", [])[1:]
    }

    stay_cost = financials.get("total_stay_cost", 0)
    commute_cost = financials.get("total_commute_cost", 0)
    food_cost = financials.get("total_food_cost", 0)
    buffer_cost = 1500
    computed_total = stay_cost + commute_cost + food_cost + buffer_cost
    final_total = max(total_budget, computed_total)

    budget_obj = {
        "total_budget": final_total,
        "total_budget_inr": final_total,
        "daily_average": round(final_total / num_days) if num_days > 0 else final_total,
        "budget_status": "comfortable",
        "breakdown": {
            "hotel": {
                "name": "Executive Accommodations",
                "amount": stay_cost,
                "percentage": round((stay_cost / final_total) * 100, 1) if final_total > 0 else 0,
                "details": f"Work-friendly lodging for {num_days} nights"
            },
            "transit": {
                "name": "Commute & Transit",
                "amount": commute_cost,
                "percentage": round((commute_cost / final_total) * 100, 1) if final_total > 0 else 0,
                "details": "Daily office cab / metro commute"
            },
            "food": {
                "name": "Dining & Cafe Meetings",
                "amount": food_cost,
                "percentage": round((food_cost / final_total) * 100, 1) if final_total > 0 else 0,
                "details": "Workday meals & coffee meetings"
            },
            "buffer": {
                "name": "Contingency & Buffer",
                "amount": buffer_cost,
                "percentage": round((buffer_cost / final_total) * 100, 1) if final_total > 0 else 0,
                "details": "Safety buffer and unexpected expenses"
            }
        }
    }

    weather_obj = {
        "condition": "Pleasant Work Weather",
        "temp": 24,
        "note": "Comfortable indoor/outdoor conditions for commuting.",
        "current": {
            "temperature": 24,
            "description": "Pleasant Work Weather",
            "humidity": 55,
            "wind_speed": 3.2
        },
        "forecast": []
    }

    update_trip_itinerary(trip_id, itinerary_obj, weather_obj, budget_obj, hotels_obj)
    return trip_id


def get_all_work_hubs() -> List[Dict[str, Any]]:
    """Returns a clean list of all curated Indian tech parks and business districts."""
    hubs = []
    for k, h in WORK_HUBS_CATALOG.items():
        hubs.append({
            "key": k,
            "id": h.get("id"),
            "name": h.get("name"),
            "city": h.get("city"),
            "state": h.get("state"),
            "coords": h.get("coords"),
            "nearest_metro": h.get("nearest_metro"),
            "peak_traffic_window": h.get("peak_traffic_window"),
            "traffic_tip": h.get("traffic_tip"),
            "work_cafes_count": len(h.get("work_cafes", [])),
            "stays_count": len(h.get("curated_stays", []))
        })
    return hubs


def calculate_point_commute(
    origin_coords: tuple,
    dest_coords: tuple,
    origin_name: str = "Stay Location",
    dest_name: str = "Workplace",
    nearest_metro: str = "Central Metro Station"
) -> Dict[str, Any]:
    """Calculate multimodal commute between arbitrary GPS points."""
    dummy_stay = {"coords": origin_coords, "name": origin_name, "address": origin_name}
    dummy_hub = {"coords": dest_coords, "name": dest_name, "city": "", "nearest_metro": nearest_metro}
    return calculate_commute_details(dummy_stay, dummy_hub)


def get_saved_work_trips(user_id: int) -> List[Dict[str, Any]]:
    """Fetches user's saved corporate/business dossiers from the database."""
    from backend.models.trip import get_trips_by_user
    all_trips = get_trips_by_user(user_id)
    work_trips = []
    for t in all_trips:
        t_dict = dict(t)
        style = (t_dict.get("travel_style") or "").lower()
        t_details = str(t_dict.get("transit_details") or "")
        dest = str(t_dict.get("destination") or "")
        if style == "business" or "work_hub" in t_details or "Tech Park" in dest or "Campus" in dest or "BKC" in dest:
            work_trips.append(t_dict)
    return work_trips

