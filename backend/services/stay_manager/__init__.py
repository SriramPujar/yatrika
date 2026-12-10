"""
Yatrika - Stay Manager Service Package
Provides intelligent business & work stay discovery, commute calculation, and productivity schedules.
"""
from backend.services.stay_manager.stay_manager_service import (
    build_work_stay_package,
    save_work_trip_to_database,
    WORK_HUBS_CATALOG,
    get_all_work_hubs,
    calculate_point_commute,
    get_saved_work_trips,
    score_business_stay,
    resolve_workplace,
    get_nearby_business_stays,
    calculate_commute_details,
    generate_work_day_schedule
)

__all__ = [
    "build_work_stay_package",
    "save_work_trip_to_database",
    "WORK_HUBS_CATALOG",
    "get_all_work_hubs",
    "calculate_point_commute",
    "get_saved_work_trips",
    "score_business_stay",
    "resolve_workplace",
    "get_nearby_business_stays",
    "calculate_commute_details",
    "generate_work_day_schedule"
]
