from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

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

@dataclass
class TransactionEvent:
    event_id: str
    transaction_id: str
    event_type: str
    service_name: str
    status: str
    message: str
    created_at: datetime

def utc_now():
    return datetime.now(timezone.utc)