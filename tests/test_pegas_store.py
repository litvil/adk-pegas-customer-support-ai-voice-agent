import pytest

from pegas_agent.mocks import store


def setup_function():
    store.clear_appointments()


def test_normalizers():
    assert store.normalize_dob(" 1988/05/12 ") == "1988-05-12"
    assert store.normalize_phone("416-555-0100") == "+14165550100"
    assert store.normalize_phone("+1 (514) 555-0199") == "+15145550199"
    assert store.normalize_postal_code("m5v 2t6") == "M5V2T6"
    assert store.normalize_branch_number("Branch #101") == "101"


def test_find_customer_by_pii_matches_alex_and_sam():
    alex = store.find_customer_by_pii("1988-05-12", "416-555-0100", "m5v 2t6")
    assert alex is not None
    assert alex["customer_id"] == "pegas_cust_001"
    assert alex["profile"]["full_name"] == "Alex Rivard"

    sam = store.find_customer_by_pii(
        "1992/11/23", "+1 514 555 0199", "H2X-1Y4"
    )
    assert sam is not None
    assert sam["customer_id"] == "pegas_cust_002"
    assert sam["profile"]["full_name"] == "Sam Nguyen"

    missing = store.find_customer_by_pii(
        "1999-01-01", "416-555-0100", "M5V 2T6"
    )
    assert missing is None


def test_dispatch_mock_otp_and_verify():
    sms_res = store.dispatch_mock_otp("pegas_cust_001", "sms")
    assert sms_res["channel"] == "sms"
    assert "***" in sms_res["destination"]

    email_res = store.dispatch_mock_otp("pegas_cust_001", "email")
    assert email_res["channel"] == "email"
    assert "@" in email_res["destination"]

    assert store.verify_otp_code("123-456") is True
    assert store.verify_otp_code("000000") is False


def test_create_and_list_appointments():
    appt = store.create_appointment(
        customer_id="pegas_cust_001",
        full_name="Alex Rivard",
        branch_number="#101",
        date="2025-05-20",
        time="10:30",
    )
    assert appt is not None
    assert appt["appointment_id"] == "PEGAS-APT-1001"
    assert appt["branch_number"] == "101"
    assert appt["full_name"] == "Alex Rivard"
    assert len(store.list_appointments()) == 1

    with pytest.raises(ValueError, match="Unknown branch_number"):
        store.create_appointment(
            customer_id="pegas_cust_001",
            full_name="Alex Rivard",
            branch_number="999",
            date="2025-05-20",
            time="10:30",
        )
