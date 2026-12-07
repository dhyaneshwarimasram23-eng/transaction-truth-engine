from decimal import Decimal
from app.domain import Transaction, utc_now
from app.database.store import TransactionStore
from app.domain import Payment, Booking, Confirmation
from app.reconciliation.engine import ReconciliationEngine


def create_transaction(store, transaction_id):
    transaction = Transaction(
        transaction_id=transaction_id,
        customer_id="CUSTOMER001",
        amount=Decimal("500.00"),
        currency="INR",
        scenario="success",
        idempotency_key=f"KEY-{transaction_id}",
        created_at=utc_now(),
    )
    store.save_transaction(transaction)


def test_payment_success_booking_failure():
    store = TransactionStore()
    create_transaction(store, "TXN001")

    store.save_payment(
        Payment(
            transaction_id="TXN001",
            amount=Decimal("500.00"),
            currency="INR",
            status="SUCCESS",
        )
    )

    store.save_booking(
        Booking(
            transaction_id="TXN001",
            status="FAILED",
        )
    )

    engine = ReconciliationEngine(store)

    result = engine.reconcile("TXN001")

    assert result["truth_status"] == "PAYMENT_WITHOUT_BOOKING"
    assert result["verified"] is False


def test_fully_completed_transaction():
    store = TransactionStore()
    create_transaction(store, "TXN002")

    store.save_payment(
        Payment(
            transaction_id="TXN002",
            amount=Decimal("500.00"),
            currency="INR",
            status="SUCCESS",
        )
    )

    store.save_booking(
        Booking(
            transaction_id="TXN002",
            status="SUCCESS",
        )
    )

    store.save_confirmation(
        Confirmation(
            transaction_id="TXN002",
            status="SUCCESS",
        )
    )

    engine = ReconciliationEngine(store)

    result = engine.reconcile("TXN002")

    assert result["truth_status"] == "COMPLETED"
    assert result["verified"] is True


def test_pending_confirmation():
    store = TransactionStore()
    create_transaction(store, "TXN003")

    store.save_payment(
        Payment(
            transaction_id="TXN003",
            amount=Decimal("500.00"),
            currency="INR",
            status="SUCCESS",
        )
    )

    store.save_booking(
        Booking(
            transaction_id="TXN003",
            status="SUCCESS",
        )
    )

    store.save_confirmation(
        Confirmation(
            transaction_id="TXN003",
            status="PENDING",
        )
    )

    engine = ReconciliationEngine(store)

    result = engine.reconcile("TXN003")

    assert result["truth_status"] == "CONFIRMATION_PENDING"
    assert result["verified"] is False


def test_failed_payment():
    store = TransactionStore()
    create_transaction(store, "TXN004")

    store.save_payment(
        Payment(
            transaction_id="TXN004",
            amount=Decimal("500.00"),
            currency="INR",
            status="FAILED",
        )
    )

    engine = ReconciliationEngine(store)

    result = engine.reconcile("TXN004")

    assert result["truth_status"] == "PAYMENT_FAILED"
    assert result["verified"] is False


def test_payment_amount_mismatch():
    store = TransactionStore()
    create_transaction(store, "TXN005")

    store.save_payment(
        Payment(
            transaction_id="TXN005",
            amount=Decimal("700.00"),
            currency="INR",
            status="SUCCESS",
        )
    )

    engine = ReconciliationEngine(store)

    result = engine.reconcile("TXN005")

    assert result["truth_status"] == "PAYMENT_AMOUNT_MISMATCH"
    assert result["verified"] is False


def test_payment_currency_mismatch():
    store = TransactionStore()
    create_transaction(store, "TXN006")

    store.save_payment(
        Payment(
            transaction_id="TXN006",
            amount=Decimal("500.00"),
            currency="USD",
            status="SUCCESS",
        )
    )

    engine = ReconciliationEngine(store)

    result = engine.reconcile("TXN006")

    assert result["truth_status"] == "PAYMENT_CURRENCY_MISMATCH"
    assert result["verified"] is False