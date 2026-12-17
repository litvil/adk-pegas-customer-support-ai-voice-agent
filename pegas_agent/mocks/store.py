"""In-memory mock customer store, OTP dispatcher, and branch booking service."""

from __future__ import annotations

import copy
import re
from datetime import datetime
from typing import Any

MOCK_OTP = "123456"

BRANCHES: dict[str, dict[str, str]] = {
    "101": {
        "branch_number": "101",
        "name": "Pegas Bank Downtown Toronto",
        "address": "100 King St W, Toronto, ON M5X 1A9",
        "hours": "Mon-Fri 9:00 AM - 5:00 PM, Sat 10:00 AM - 3:00 PM",
    },
    "202": {
        "branch_number": "202",
        "name": "Pegas Bank Montreal Peel",
        "address": "1250 Rene-Levesque Blvd W, Montreal, QC H3B 4W8",
        "hours": "Mon-Fri 9:00 AM - 5:00 PM, Sat 10:00 AM - 2:00 PM",
    },
    "303": {
        "branch_number": "303",
        "name": "Pegas Bank North York Centre",
        "address": "5000 Yonge St, North York, ON M2N 7E9",
        "hours": "Mon-Fri 9:30 AM - 6:00 PM, Sat 10:00 AM - 4:00 PM",
    },
}

CUSTOMERS: dict[str, dict[str, Any]] = {
    "pegas_cust_001": {
        "dob": "1988-05-12",
        "phone": "+14165550100",
        "postal_code": "M5V2T6",
        "profile": {
            "customer_id": "pegas_cust_001",
            "full_name": "Alex Rivard",
            "email": "alex.rivard@example.com",
            "phone": "+14165550100",
            "dob": "1988-05-12",
            "postal_code": "M5V 2T6",
            "tier": "Pegas Premier Gold",
            "home_branch_number": "101",
            "accounts": [
                {
                    "type": "Everyday Chequing",
                    "account_number_masked": "...4401",
                    "balance_cad": 4820.50,
                },
                {
                    "type": "High-Interest Savings",
                    "account_number_masked": "...8812",
                    "balance_cad": 25400.00,
                },
                {
                    "type": "Cashback Visa",
                    "account_number_masked": "...9014",
                    "balance_cad": -340.25,
                    "credit_limit_cad": 15000.00,
                },
            ],
        },
    },
    "pegas_cust_002": {
        "dob": "1992-11-23",
        "phone": "+15145550199",
        "postal_code": "H2X1Y4",
        "profile": {
            "customer_id": "pegas_cust_002",
            "full_name": "Sam Nguyen",
            "email": "sam.nguyen@example.com",
            "phone": "+15145550199",
            "dob": "1992-11-23",
            "postal_code": "H2X 1Y4",
            "tier": "Pegas Classic Silver",
            "home_branch_number": "202",
            "accounts": [
                {
                    "type": "Everyday Chequing",
                    "account_number_masked": "...1109",
                    "balance_cad": 1250.75,
                },
                {
                    "type": "High-Interest Savings",
                    "account_number_masked": "...3320",
                    "balance_cad": 8900.00,
                },
            ],
        },
    },
}

_APPOINTMENTS: list[dict[str, str]] = []


def normalize_phone(phone: str) -> str:
    """Normalize phone numbers to North American E.164 (+1XXXXXXXXXX)."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        return f"+1{digits}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    return f"+{digits}" if digits else ""


def normalize_postal_code(postal_code: str) -> str:
    """Normalize postal codes by stripping non-alphanumerics and uppercasing."""
    return re.sub(r"[^A-Za-z0-9]", "", postal_code or "").upper()


def normalize_dob(dob: str) -> str:
    """Normalize date of birth to YYYY-MM-DD format."""
    cleaned = (dob or "").strip()
    if not cleaned:
        return ""
    # Fast path for YYYY-MM-DD or YYYY/MM/DD or YYYY.MM.DD
    match = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", cleaned)
    if match:
        year, month, day = match.groups()
        return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"

    for fmt in (
        "%B %d, %Y",
        "%B %d %Y",
        "%b %d, %Y",
        "%b %d %Y",
        "%d %B %Y",
        "%d %b %Y",
        "%m/%d/%Y",
        "%d/%m/%Y",
    ):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            return parsed.strftime("%Y-%m-%d")
        except ValueError:
            continue
    return cleaned


def normalize_branch_number(branch_number: str) -> str:
    """Extract the 3-digit branch code (e.g. '#101' or 'Branch 101' -> '101')."""
    digits = re.sub(r"\D", "", branch_number or "")
    return digits or (branch_number or "").strip()


def mask_phone(phone: str) -> str:
    """Return a masked phone string showing only the last 4 digits."""
    digits = re.sub(r"\D", "", phone or "")
    last4 = digits[-4:] if len(digits) >= 4 else digits
    return f"***-***-{last4}"


def mask_email(email: str) -> str:
    """Return a masked email address (e.g. 'a***@example.com')."""
    if "@" not in (email or ""):
        return "***"
    local, domain = email.split("@", 1)
    first = local[0] if local else "*"
    return f"{first}***@{domain}"


def find_customer_by_pii(
    dob: str,
    phone: str,
    postal_code: str,
) -> dict[str, Any] | None:
    """Find a customer record matching normalized DOB, phone, and postal code."""
    norm_dob = normalize_dob(dob)
    norm_phone = normalize_phone(phone)
    norm_postal = normalize_postal_code(postal_code)
    for cust_id, record in CUSTOMERS.items():
        if (
            record["dob"] == norm_dob
            and record["phone"] == norm_phone
            and record["postal_code"] == norm_postal
        ):
            return {
                "customer_id": cust_id,
                "profile": copy.deepcopy(record["profile"]),
            }
    return None


def get_customer_profile(customer_id: str) -> dict[str, Any] | None:
    """Return a deep copy of the customer profile for customer_id."""
    record = CUSTOMERS.get(customer_id)
    if not record:
        return None
    return copy.deepcopy(record["profile"])


def dispatch_mock_otp(customer_id: str, channel: str) -> dict[str, str]:
    """Mock dispatching a 6-digit OTP via 'sms' or 'email'."""
    norm_channel = (channel or "").strip().lower()
    if norm_channel not in ("sms", "email"):
        raise ValueError("Channel must be 'sms' or 'email'.")
    profile = get_customer_profile(customer_id)
    if not profile:
        raise ValueError(f"Unknown customer_id: {customer_id}")

    if norm_channel == "sms":
        destination = mask_phone(profile["phone"])
    else:
        destination = mask_email(profile["email"])

    return {
        "channel": norm_channel,
        "destination": destination,
        "mock_otp_hint": MOCK_OTP,
    }


def verify_otp_code(code: str) -> bool:
    """Verify whether the provided 6-digit OTP matches MOCK_OTP."""
    digits = re.sub(r"\D", "", code or "")
    return digits == MOCK_OTP


def get_branch_info(branch_number: str) -> dict[str, str] | None:
    """Return branch metadata for a given branch number."""
    norm_branch = normalize_branch_number(branch_number)
    branch = BRANCHES.get(norm_branch)
    return copy.deepcopy(branch) if branch else None


def list_branches() -> list[dict[str, str]]:
    """Return all Pegas Bank branches."""
    return [copy.deepcopy(b) for b in BRANCHES.values()]


def create_appointment(
    customer_id: str,
    full_name: str,
    branch_number: str,
    date: str,
    time: str,
) -> dict[str, str]:
    """Book a branch visit appointment in the mock booking service."""
    norm_branch = normalize_branch_number(branch_number)
    branch = BRANCHES.get(norm_branch)
    if not branch:
        raise ValueError(f"Unknown branch_number: {branch_number}")

    appointment_id = f"PEGAS-APT-{len(_APPOINTMENTS) + 1001}"
    record = {
        "appointment_id": appointment_id,
        "customer_id": customer_id,
        "full_name": full_name.strip(),
        "branch_number": norm_branch,
        "branch_name": branch["name"],
        "branch_address": branch["address"],
        "date": date.strip(),
        "time": time.strip(),
        "status": "CONFIRMED",
    }
    _APPOINTMENTS.append(record)
    return copy.deepcopy(record)


def list_appointments(customer_id: str | None = None) -> list[dict[str, str]]:
    """Return booked appointments, optionally filtered by customer_id."""
    if customer_id is None:
        return [copy.deepcopy(a) for a in _APPOINTMENTS]
    return [
        copy.deepcopy(a)
        for a in _APPOINTMENTS
        if a.get("customer_id") == customer_id
    ]


def clear_appointments() -> None:
    """Clear in-memory appointments (for deterministic tests)."""
    _APPOINTMENTS.clear()
