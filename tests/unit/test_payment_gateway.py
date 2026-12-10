"""
Unit Tests for Yatrika Payment Gateway Service and Checkout Workflow
"""

import pytest
from app import create_app
from backend.services.payment.payment_service import (
    calculate_pricing,
    create_payment_order,
    process_payment_verification,
    get_booking_by_ref,
    verify_upi_vpa,
    format_inr,
    ensure_bookings_table
)


def test_format_inr():
    assert format_inr(500) == "₹500"
    assert format_inr(1500) == "₹1,500"
    assert format_inr(125000) == "₹1,25,000"


def test_upi_vpa_validation():
    # Valid VPAs
    v1 = verify_upi_vpa("user@okhdfcbank")
    assert v1["valid"] is True
    assert "Google Pay" in v1["app_hint"]

    v2 = verify_upi_vpa("merchant@paytm")
    assert v2["valid"] is True

    # Invalid VPAs
    v3 = verify_upi_vpa("invalidvpa")
    assert v3["valid"] is False

    v4 = verify_upi_vpa("")
    assert v4["valid"] is False


def test_pricing_calculation_hotel_standard():
    pricing = calculate_pricing("hotel", "Standard Stay", 4000.0)
    assert pricing["base_amount"] == 4000.0
    assert pricing["gst_rate"] == 0.12
    assert pricing["gst_amount"] == 480.0
    assert pricing["convenience_fee"] == 0.0
    assert pricing["total_amount"] == 4480.0
    assert pricing["currency"] == "INR"


def test_pricing_calculation_hotel_luxury():
    # Stays >= 7500 INR have 18% GST in India
    pricing = calculate_pricing("hotel", "Luxury Palace", 10000.0)
    assert pricing["base_amount"] == 10000.0
    assert pricing["gst_rate"] == 0.18
    assert pricing["gst_amount"] == 1800.0
    assert pricing["total_amount"] == 11800.0


def test_pricing_calculation_transit():
    # Transit passenger fare (Train / Bus) has 5% GST
    pricing_train = calculate_pricing("train", "Vande Bharat Express", 1200.0)
    assert pricing_train["gst_rate"] == 0.05
    assert pricing_train["gst_amount"] == 60.0
    assert pricing_train["total_amount"] == 1260.0

    pricing_bus = calculate_pricing("bus", "KSRTC Airavat Club Class", 900.0)
    assert pricing_bus["gst_rate"] == 0.05
    assert pricing_bus["gst_amount"] == 45.0
    assert pricing_bus["total_amount"] == 945.0


def test_create_payment_order():
    order = create_payment_order(
        trip_id=1,
        item_type="hotel",
        item_name="The Tamara Coorg",
        base_amount=6000.0,
        provider="MakeMyTrip Partner",
        dates="2026-12-01 to 2026-12-03"
    )
    assert order["status"] == "ready"
    assert order["order_id"].startswith("ORD_YAT_2026_")
    assert "upi://pay" in order["upi_qr_payload"]
    assert order["pricing"]["total_amount"] == 6720.0
    assert order["expires_in_seconds"] == 600


def test_payment_verification_and_voucher():
    payload = {
        "trip_id": None,
        "item_type": "hotel",
        "item_name": "Heritage Resort",
        "provider": "Booking.com Partner",
        "base_amount": 5000.0,
        "payment_method": "upi",
        "payment_detail": "traveler@okhdfcbank",
        "customer_name": "Arjun Sharma",
        "customer_email": "arjun@example.com",
        "customer_phone": "+91 9988776655"
    }
    result = process_payment_verification(payload)
    assert result["success"] is True
    assert "voucher" in result

    voucher = result["voucher"]
    assert voucher["status"] == "CONFIRMED"
    assert voucher["booking_ref"].startswith("YAT-BK-2026-")
    assert voucher["payment_status"] == "PAID_IN_FULL"
    assert voucher["pricing"]["total_amount"] == 5600.0
    assert voucher["customer_name"] == "Arjun Sharma"

    # Verify retrieval
    retrieved = get_booking_by_ref(voucher["booking_ref"])
    assert retrieved is not None
    assert retrieved["booking_ref"] == voucher["booking_ref"]
    assert retrieved["item_name"] == "Heritage Resort"


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_api_payment_create_order(client):
    res = client.post("/api/payment/create-order", json={
        "item_type": "hotel",
        "item_name": "Taj MG Road Bengaluru",
        "amount": 7000.0,
        "travelers": 2,
        "provider": "MakeMyTrip Partner"
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert "order" in data
    assert data["order"]["pricing"]["total_amount"] == 7840.0


def test_api_payment_verify_vpa(client):
    res = client.post("/api/payment/verify-vpa", json={"vpa": "traveler@okhdfcbank"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["valid"] is True
    assert "Google Pay" in data["app_hint"]


def test_api_payment_process_and_voucher(client):
    res = client.post("/api/payment/process", json={
        "item_type": "train",
        "item_name": "Vande Bharat Express",
        "amount": 1500.0,
        "payment_method": "upi",
        "customer_name": "Priya Patel"
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    booking_ref = data["voucher"]["booking_ref"]

    # Retrieve voucher via API
    v_res = client.get(f"/api/payment/voucher/{booking_ref}")
    assert v_res.status_code == 200
    v_data = v_res.get_json()
    assert v_data["success"] is True
    assert v_data["booking"]["booking_ref"] == booking_ref


def test_checkout_view_route(client):
    res = client.get("/checkout?item_name=The+Tamara+Coorg&item_type=hotel&amount=5500")
    assert res.status_code == 200
    assert b"Payment Gateway" in res.data
    assert b"The Tamara Coorg" in res.data
