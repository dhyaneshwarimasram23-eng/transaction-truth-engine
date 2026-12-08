import logging

from decimal import Decimal
from enum import Enum

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from config.settings import settings
from app.database.store import store
from app.simulator.transaction_simulator import TransactionSimulator


logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Automated transaction verification and reconciliation.",
)

simulator = TransactionSimulator(store)


class Scenario(str, Enum):
    SUCCESS = "success"
    PAYMENT_FAILED = "payment_failed"
    BOOKING_FAILED = "booking_failed"
    BOOKING_INTERRUPTED = "booking_interrupted"
    CONFIRMATION_DELAYED = "confirmation_delayed"
    CONFIRMATION_FAILED = "confirmation_failed"


class TransactionRequest(BaseModel):

    customer_id: str = Field(min_length=1, max_length=100)

    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)

    currency: str = Field(
        default="INR",
        pattern=r"^[A-Z]{3}$",
    )

    scenario: Scenario = Scenario.SUCCESS

    idempotency_key: str = Field(
        min_length=1,
        max_length=128,
    )


@app.get("/")
def root():

    return {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "message": "Transaction Truth Engine is running.",
    }


@app.get("/health")
def health():

    return {
        "status": "healthy",
    }


@app.post(f"{settings.API_PREFIX}/transactions")
def create_transaction(request: TransactionRequest):

    try:

        result = simulator.execute(
            customer_id=request.customer_id,
            amount=request.amount,
            currency=request.currency,
            scenario=request.scenario.value,
            idempotency_key=request.idempotency_key,
        )

        logger.info(
            "Transaction processed: %s",
            result["transaction_id"],
        )

        return result

    except ValueError as error:

        raise HTTPException(
            status_code=409,
            detail=str(error),
        )


@app.get(f"{settings.API_PREFIX}/transactions/{{transaction_id}}")
def get_transaction(transaction_id: str):

    report = simulator.get_report(transaction_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Transaction not found.",
        )

    return report


@app.get(f"{settings.API_PREFIX}/transactions/{{transaction_id}}/report")
def get_transaction_report(transaction_id: str):

    report = simulator.get_report(transaction_id)

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Transaction report not found.",
        )

    return report


@app.get(f"{settings.API_PREFIX}/transactions/{{transaction_id}}/events")
def get_transaction_events(transaction_id: str):

    transaction = store.get_transaction(transaction_id)

    if transaction is None:
        raise HTTPException(
            status_code=404,
            detail="Transaction not found",
        )

    events = store.get_events(transaction_id)

    return {
        "transaction_id": transaction_id,
        "total_events": len(events),
        "events": [
            {
                "event_id": event.event_id,
                "transaction_id": event.transaction_id,
                "event_type": event.event_type,
                "service_name": event.service_name,
                "status": event.status,
                "message": event.message,
                "created_at": event.created_at.isoformat(),
            }
            for event in events
        ],
    }


@app.post(
    f"{settings.API_PREFIX}/transactions/{{transaction_id}}/recover-confirmation"
)
def recover_transaction_confirmation(transaction_id: str):

    result = simulator.recover_confirmation(transaction_id)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Transaction not found.",
        )

    logger.info(
        "Confirmation recovery requested for transaction: %s",
        transaction_id,
    )

    return result


@app.post(
    f"{settings.API_PREFIX}/transactions/{{transaction_id}}/recover-booking"
)
def recover_transaction_booking(transaction_id: str):

    result = simulator.recover_booking(transaction_id)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Transaction not found.",
        )

    logger.info(
        "Booking recovery requested for transaction: %s",
        transaction_id,
    )

    return result