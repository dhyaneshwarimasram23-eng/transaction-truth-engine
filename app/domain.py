from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal


@dataclass
class Transaction:
    transaction_id: str
    customer_id: str
    amount: Decimal
    currency: str
    scenario: str
    idempotency_key: str
    created_at: datetime


@dataclass
class Payment:
    transaction_id: str
    amount: Decimal
    currency: str
    status: str


@dataclass
class Booking:
    transaction_id: str
    status: str


@dataclass
class Confirmation:
    transaction_id: str
    status: str


def utc_now():
    return datetime.now(timezone.utc)