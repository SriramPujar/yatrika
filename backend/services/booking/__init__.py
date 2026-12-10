"""
Booking Service Package
"""

from .booking_service import (
    build_booking_links,
    build_hotel_deep_links,
    get_trip_booking_dates,
    attach_hotel_booking_links
)

__all__ = [
    "build_booking_links",
    "build_hotel_deep_links",
    "get_trip_booking_dates",
    "attach_hotel_booking_links"
]
