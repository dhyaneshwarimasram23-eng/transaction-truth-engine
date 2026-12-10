from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event

from app.database.store import TransactionStore, store
from app.domain import Confirmation
from app.simulator.transaction_simulator import TransactionSimulator


def test_successful_transaction_records_event_history():

    simulator = TransactionSimulator(store)

    report = simulator.execute(
        customer_id="CUSTOMER001",
        amount=Decimal("500.00"),
        currency="INR",
        scenario="success",
        idempotency_key="EVENT-TEST-001",
    )

    events = report["event_history"]

    event_types = [
        event["event_type"]
        for event in events
    ]

    assert event_types == [
        "TRANSACTION_CREATED",
        "PAYMENT_PROCESSED",
        "BOOKING_ATTEMPTED",
        "BOOKING_CREATED",
        "CONFIRMATION_SENT",
        "RECONCILIATION_COMPLETED",
    ]

    assert all(event["event_id"] for event in events)

    assert all(
        event["transaction_id"] == report["transaction_id"]
        for event in events
    )


def test_booking_failure_is_recorded_in_event_history():

    simulator = TransactionSimulator(store)

    report = simulator.execute(
        customer_id="CUSTOMER002",
        amount=Decimal("750.00"),
        currency="INR",
        scenario="booking_failed",
        idempotency_key="EVENT-TEST-002",
    )

    event_types = [
        event["event_type"]
        for event in report["event_history"]
    ]

    assert "PAYMENT_PROCESSED" in event_types
    assert "BOOKING_ATTEMPTED" in event_types
    assert "BOOKING_FAILED" in event_types
    assert "RECONCILIATION_COMPLETED" in event_types

    assert "BOOKING_CREATED" not in event_types
    assert "CONFIRMATION_SENT" not in event_types

    assert report["reconciliation"]["status"] == (
        "PAYMENT_WITHOUT_BOOKING"
    )


def test_duplicate_request_is_recorded():

    simulator = TransactionSimulator(store)

    first_report = simulator.execute(
        customer_id="CUSTOMER003",
        amount=Decimal("1000.00"),
        currency="INR",
        scenario="success",
        idempotency_key="EVENT-TEST-003",
    )

    second_report = simulator.execute(
        customer_id="CUSTOMER003",
        amount=Decimal("1000.00"),
        currency="INR",
        scenario="success",
        idempotency_key="EVENT-TEST-003",
    )

    assert first_report["transaction_id"] == (
        second_report["transaction_id"]
    )

    assert second_report["replayed"] is True

    event_types = [
        event["event_type"]
        for event in second_report["event_history"]
    ]

    assert "DUPLICATE_REQUEST_DETECTED" in event_types

    # Only one transaction should have been created.
    assert len(store.transactions) == 1


def test_every_event_has_required_fields():

    simulator = TransactionSimulator(store)

    report = simulator.execute(
        customer_id="CUSTOMER004",
        amount=Decimal("250.00"),
        currency="INR",
        scenario="confirmation_delayed",
        idempotency_key="EVENT-TEST-004",
    )

    required_fields = {
        "event_id",
        "transaction_id",
        "event_type",
        "service_name",
        "status",
        "message",
        "created_at",
    }

    for event in report["event_history"]:
        assert required_fields.issubset(event.keys())
        assert event["event_id"]
        assert event["created_at"]


def test_payment_response_lost_is_recovered():
    simulator = TransactionSimulator()
    report = simulator.execute(
        customer_id="CUSTOMER_RESPONSE_LOST",
        amount=Decimal("850.00"),
        currency="INR",
        scenario="payment_response_lost",
        idempotency_key="KEY_RESPONSE_LOST",
    )
    # Payment was actually successful.
    assert report["payment_status"] == "SUCCESS"
    # Booking should proceed after payment recovery.
    assert report["booking_status"] == "SUCCESS"
    # Final reconciliation should verify completion.
    assert report["reconciliation"]["truth_status"] == "COMPLETED"
    # Verify that the interruption and recovery were recorded.
    event_types = [
        event["event_type"]
        for event in report["event_history"]
    ]
    assert "PAYMENT_RESPONSE_LOST" in event_types
    assert "PAYMENT_RECOVERED" in event_types
    assert "BOOKING_CREATED" in event_types


def test_booking_interruption_is_detected():

    simulator = TransactionSimulator()

    report = simulator.execute(
        customer_id="CUSTOMER_BOOKING_INTERRUPTED",
        amount=Decimal("1200.00"),
        currency="INR",
        scenario="booking_interrupted",
        idempotency_key="KEY_BOOKING_INTERRUPTED",
    )

    # Payment succeeded.
    assert report["payment_status"] == "SUCCESS"

    # Booking and confirmation were never created.
    assert report["booking_status"] is None
    assert report["confirmation_status"] is None

    # Reconciliation detects the incomplete transaction.
    assert (
        report["reconciliation"]["truth_status"]
        == "PAYMENT_WITHOUT_BOOKING"
    )

    # Verify interruption was recorded.
    event_types = [
        event["event_type"]
        for event in report["event_history"]
    ]

    assert "BOOKING_ATTEMPTED" in event_types
    assert "BOOKING_INTERRUPTED" in event_types

    assert "BOOKING_CREATED" not in event_types
    assert "CONFIRMATION_SENT" not in event_types


def test_delayed_confirmation_is_successfully_recovered():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)
    initial_report = simulator.execute(
        customer_id="CUSTOMER_CONFIRMATION_RECOVERY",
        amount=Decimal("1500.00"),
        currency="INR",
        scenario="confirmation_delayed",
        idempotency_key="KEY_CONFIRMATION_RECOVERY",
    )
    transaction_id = initial_report["transaction_id"]
    # Initial state should be pending.
    assert initial_report["confirmation_status"] == "PENDING"
    assert (
        initial_report["reconciliation"]["truth_status"]
        == "CONFIRMATION_PENDING"
    )
    # Recover the pending confirmation.
    recovered_report = simulator.recover_confirmation(transaction_id)
    assert recovered_report["confirmation_status"] == "SUCCESS"
    assert (
        recovered_report["reconciliation"]["truth_status"]
        == "COMPLETED"
    )
    event_types = [
        event["event_type"]
        for event in recovered_report["event_history"]
    ]
    assert "CONFIRMATION_PENDING" in event_types
    assert "CONFIRMATION_RECOVERED" in event_types


def test_repeated_confirmation_recovery_does_not_duplicate_recovery_event():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)
    initial_report = simulator.execute(
        customer_id="CUSTOMER_REPEAT_RECOVERY",
        amount=Decimal("900.00"),
        currency="INR",
        scenario="confirmation_delayed",
        idempotency_key="KEY_REPEAT_RECOVERY",
    )
    transaction_id = initial_report["transaction_id"]
    simulator.recover_confirmation(transaction_id)
    second_report = simulator.recover_confirmation(transaction_id)
    event_types = [
        event["event_type"]
        for event in second_report["event_history"]
    ]
    assert event_types.count("CONFIRMATION_RECOVERED") == 1


def test_interrupted_booking_is_successfully_recovered():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    initial_report = simulator.execute(
        customer_id="CUSTOMER_BOOKING_RECOVERY",
        amount=Decimal("1200.00"),
        currency="INR",
        scenario="booking_interrupted",
        idempotency_key="KEY_BOOKING_RECOVERY",
    )

    transaction_id = initial_report["transaction_id"]

    assert initial_report["booking_status"] is None

    recovered_report = simulator.recover_booking(transaction_id)

    assert recovered_report["booking_status"] == "SUCCESS"
    assert recovered_report["confirmation_status"] == "SUCCESS"
    assert recovered_report["reconciliation"]["truth_status"] == "COMPLETED"

    event_types = [
        event["event_type"]
        for event in recovered_report["event_history"]
    ]

    assert "BOOKING_INTERRUPTED" in event_types
    assert "BOOKING_RECOVERED" in event_types
    assert "CONFIRMATION_SENT" in event_types


def test_failed_booking_can_be_retried_successfully():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    initial_report = simulator.execute(
        customer_id="CUSTOMER_FAILED_BOOKING_RETRY",
        amount=Decimal("1300.00"),
        currency="INR",
        scenario="booking_failed",
        idempotency_key="KEY_FAILED_BOOKING_RETRY",
    )

    transaction_id = initial_report["transaction_id"]

    assert initial_report["booking_status"] == "FAILED"

    recovered_report = simulator.recover_booking(transaction_id)

    assert recovered_report["booking_status"] == "SUCCESS"
    assert recovered_report["reconciliation"]["truth_status"] == "COMPLETED"

    event_types = [
        event["event_type"]
        for event in recovered_report["event_history"]
    ]

    assert "BOOKING_FAILED" in event_types
    assert "BOOKING_RECOVERED" in event_types


def test_repeated_booking_recovery_does_not_duplicate_booking():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    initial_report = simulator.execute(
        customer_id="CUSTOMER_REPEAT_BOOKING_RECOVERY",
        amount=Decimal("1400.00"),
        currency="INR",
        scenario="booking_interrupted",
        idempotency_key="KEY_REPEAT_BOOKING_RECOVERY",
    )

    transaction_id = initial_report["transaction_id"]

    simulator.recover_booking(transaction_id)
    second_report = simulator.recover_booking(transaction_id)

    assert second_report["booking_status"] == "SUCCESS"

    event_types = [
        event["event_type"]
        for event in second_report["event_history"]
    ]

    assert event_types.count("BOOKING_RECOVERED") == 1
    assert event_types.count("CONFIRMATION_SENT") == 1

    assert len(test_store.bookings) == 1


def test_failed_payment_does_not_create_booking_during_recovery():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    initial_report = simulator.execute(
        customer_id="CUSTOMER_FAILED_PAYMENT_RECOVERY",
        amount=Decimal("1600.00"),
        currency="INR",
        scenario="payment_failed",
        idempotency_key="KEY_FAILED_PAYMENT_RECOVERY",
    )

    transaction_id = initial_report["transaction_id"]

    assert initial_report["payment_status"] == "FAILED"
    assert initial_report["booking_status"] is None

    recovered_report = simulator.recover_booking(transaction_id)

    assert recovered_report["booking_status"] is None
    assert recovered_report["confirmation_status"] is None
    assert recovered_report["reconciliation"]["truth_status"] == "PAYMENT_FAILED"

    assert test_store.get_booking(transaction_id) is None

    event_types = [
        event["event_type"]
        for event in recovered_report["event_history"]
    ]

    assert "BOOKING_RECOVERED" not in event_types


def test_booking_recovery_respects_retry_limit():
    from app.simulator.transaction_simulator import (
        TransactionSimulator,
        MAX_RECOVERY_ATTEMPTS,
    )
    from app.database.store import TransactionStore

    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    report = simulator.execute(
        customer_id="customer_retry_1",
        amount=100,
        currency="INR",
        scenario="booking_interrupted",
        idempotency_key="retry_booking_1",
    )

    transaction_id = report["transaction_id"]

    # Simulate two previous eligible attempts.
    test_store.recovery_attempts[(transaction_id, "booking")] = 2

    simulator.recover_booking(transaction_id)

    assert test_store.get_recovery_attempts(
        transaction_id,
        "booking",
    ) == MAX_RECOVERY_ATTEMPTS

    # A successful booking cannot be recovered again.
    simulator.recover_booking(transaction_id)

    assert test_store.get_recovery_attempts(
        transaction_id,
        "booking",
    ) == MAX_RECOVERY_ATTEMPTS


def test_confirmation_recovery_respects_retry_limit():
    from app.simulator.transaction_simulator import (
        TransactionSimulator,
        MAX_RECOVERY_ATTEMPTS,
    )
    from app.database.store import TransactionStore

    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    report = simulator.execute(
        customer_id="customer_retry_2",
        amount=100,
        currency="INR",
        scenario="confirmation_delayed",
        idempotency_key="retry_confirmation_1",
    )

    transaction_id = report["transaction_id"]

    # Simulate two previous eligible attempts.
    test_store.recovery_attempts[(transaction_id, "confirmation")] = 2

    simulator.recover_confirmation(transaction_id)

    assert test_store.get_recovery_attempts(
        transaction_id,
        "confirmation",
    ) == MAX_RECOVERY_ATTEMPTS

    # A successful confirmation cannot be recovered again.
    simulator.recover_confirmation(transaction_id)

    assert test_store.get_recovery_attempts(
        transaction_id,
        "confirmation",
    ) == MAX_RECOVERY_ATTEMPTS


def test_booking_recovery_recovers_failed_confirmation():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    report = simulator.execute(
        customer_id="customer_failed_confirmation",
        amount=100,
        currency="INR",
        scenario="booking_interrupted",
        idempotency_key="failed_confirmation_recovery",
    )

    transaction_id = report["transaction_id"]

    # Simulate a confirmation record left behind by a partial failure.
    test_store.save_confirmation(
        Confirmation(
            transaction_id=transaction_id,
            status="FAILED",
        )
    )

    recovered_report = simulator.recover_booking(transaction_id)

    assert test_store.get_booking(transaction_id).status == "SUCCESS"
    assert test_store.get_confirmation(transaction_id).status == "SUCCESS"


def test_booking_recovery_recovers_pending_confirmation():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    report = simulator.execute(
        customer_id="customer_pending_confirmation",
        amount=100,
        currency="INR",
        scenario="booking_interrupted",
        idempotency_key="pending_confirmation_recovery",
    )

    transaction_id = report["transaction_id"]

    # Simulate a confirmation record left behind by a partial failure.
    test_store.save_confirmation(
        Confirmation(
            transaction_id=transaction_id,
            status="PENDING",
        )
    )

    recovered_report = simulator.recover_booking(transaction_id)

    assert test_store.get_booking(transaction_id).status == "SUCCESS"
    assert test_store.get_confirmation(transaction_id).status == "SUCCESS"


def test_booking_recovery_respects_confirmation_retry_limit():

    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    report = simulator.execute(
        customer_id="customer_confirmation_retry_limit",
        amount=100,
        currency="INR",
        scenario="booking_interrupted",
        idempotency_key="confirmation_retry_limit",
    )

    transaction_id = report["transaction_id"]

    # Simulate an existing failed confirmation.
    test_store.save_confirmation(
        Confirmation(
            transaction_id=transaction_id,
            status="FAILED",
        )
    )

    # Exhaust the confirmation recovery limit.
    for _ in range(3):
        test_store.record_recovery_attempt(
            transaction_id,
            "confirmation",
        )

    # Booking recovery must not bypass the confirmation retry limit.
    simulator.recover_booking(transaction_id)

    assert test_store.get_booking(transaction_id).status == "SUCCESS"

    assert test_store.get_confirmation(transaction_id).status == "FAILED"

    assert test_store.get_recovery_attempts(
        transaction_id,
        "confirmation",
    ) == 3

    events = test_store.get_events(transaction_id)

    assert not any(
        event.event_type == "CONFIRMATION_RECOVERED"
        for event in events
    )


def test_concurrent_booking_recovery_does_not_duplicate_recovery():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    initial_report = simulator.execute(
        customer_id="CUSTOMER_CONCURRENT_RECOVERY",
        amount=Decimal("1800.00"),
        currency="INR",
        scenario="booking_interrupted",
        idempotency_key="KEY_CONCURRENT_RECOVERY",
    )

    transaction_id = initial_report["transaction_id"]

    first_entered = Event()
    second_started = Event()
    second_entered = Event()
    release_first = Event()

    original_retry = simulator.booking_service.retry_booking
    retry_calls = []

    def controlled_retry(transaction):
        retry_calls.append(transaction.transaction_id)

        if len(retry_calls) == 1:
            first_entered.set()
            assert release_first.wait(timeout=5)
        else:
            second_entered.set()

        return original_retry(transaction)

    simulator.booking_service.retry_booking = controlled_retry

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_future = executor.submit(
            simulator.recover_booking,
            transaction_id,
        )

        assert first_entered.wait(timeout=5)

        def second_recovery():
            second_started.set()
            return simulator.recover_booking(transaction_id)

        second_future = executor.submit(second_recovery)

        assert second_started.wait(timeout=5)

        # The second request must not enter the booking service
        # while the first request holds the transaction lock.
        second_entered_early = second_entered.wait(timeout=0.2)

        release_first.set()

        first_report = first_future.result(timeout=5)
        second_report = second_future.result(timeout=5)

    assert not second_entered_early

    assert first_report["booking_status"] == "SUCCESS"
    assert second_report["booking_status"] == "SUCCESS"

    assert len(retry_calls) == 1

    assert test_store.get_recovery_attempts(
        transaction_id,
        "booking",
    ) == 1

    events = test_store.get_events(transaction_id)

    assert sum(
        event.event_type == "BOOKING_RECOVERED"
        for event in events
    ) == 1


def test_concurrent_confirmation_recovery_does_not_duplicate_recovery():
    test_store = TransactionStore()
    simulator = TransactionSimulator(test_store)

    initial_report = simulator.execute(
        customer_id="CUSTOMER_CONCURRENT_CONFIRMATION",
        amount=Decimal("1900.00"),
        currency="INR",
        scenario="confirmation_delayed",
        idempotency_key="KEY_CONCURRENT_CONFIRMATION",
    )

    transaction_id = initial_report["transaction_id"]

    first_entered = Event()
    second_started = Event()
    second_entered = Event()
    release_first = Event()

    original_recovery = (
        simulator.confirmation_service.recover_confirmation
    )

    recovery_calls = []

    def controlled_recovery(transaction_id):
        recovery_calls.append(transaction_id)

        if len(recovery_calls) == 1:
            first_entered.set()
            assert release_first.wait(timeout=5)
        else:
            second_entered.set()

        return original_recovery(transaction_id)

    simulator.confirmation_service.recover_confirmation = (
        controlled_recovery
    )

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_future = executor.submit(
            simulator.recover_confirmation,
            transaction_id,
        )

        assert first_entered.wait(timeout=5)

        def second_recovery():
            second_started.set()
            return simulator.recover_confirmation(transaction_id)

        second_future = executor.submit(second_recovery)

        assert second_started.wait(timeout=5)

        second_entered_early = second_entered.wait(timeout=0.2)

        release_first.set()

        first_report = first_future.result(timeout=5)
        second_report = second_future.result(timeout=5)

    assert not second_entered_early

    assert first_report["confirmation_status"] == "SUCCESS"
    assert second_report["confirmation_status"] == "SUCCESS"

    assert len(recovery_calls) == 1

    assert test_store.get_recovery_attempts(
        transaction_id,
        "confirmation",
    ) == 1

    events = test_store.get_events(transaction_id)

    assert sum(
        event.event_type == "CONFIRMATION_RECOVERED"
        for event in events
    ) == 1
