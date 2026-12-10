from uuid import uuid4
from app.domain import Transaction, TransactionEvent, utc_now
from app.services.payment_service import PaymentService
from app.services.booking_service import BookingService
from app.services.confirmation_service import ConfirmationService
from app.reconciliation.engine import ReconciliationEngine
from app.reports.report_generator import ReportGenerator
from app.database.store import store as default_store

MAX_RECOVERY_ATTEMPTS = 3


class TransactionSimulator:

    def __init__(self, transaction_store=None):
        self.store = (
            transaction_store
            if transaction_store is not None
            else default_store
        )
        self.payment_service = PaymentService(self.store)
        self.booking_service = BookingService(self.store)
        self.confirmation_service = ConfirmationService(self.store)
        self.reconciliation_engine = ReconciliationEngine(self.store)
        self.report_generator = ReportGenerator()

    def record_event(
        self,
        transaction_id,
        event_type,
        service_name,
        status,
        message,
    ):
        event = TransactionEvent(
            event_id=str(uuid4()),
            transaction_id=transaction_id,
            event_type=event_type,
            service_name=service_name,
            status=status,
            message=message,
            created_at=utc_now(),
        )

        self.store.save_event(event)
        return event

    def generate_report(self, transaction, replayed=False):
        transaction_id = transaction.transaction_id

        payment = self.store.get_payment(transaction_id)
        booking = self.store.get_booking(transaction_id)
        confirmation = self.store.get_confirmation(transaction_id)

        reconciliation = self.reconciliation_engine.reconcile(
            transaction_id
        )

        self.record_event(
            transaction_id=transaction_id,
            event_type="RECONCILIATION_COMPLETED",
            service_name="reconciliation",
            status=reconciliation.get("status", "UNKNOWN"),
            message=(
                "Reconciliation result: "
                f"{reconciliation.get('status', 'UNKNOWN')}"
            ),
        )

        return self.report_generator.generate(
            transaction=transaction,
            payment=payment,
            booking=booking,
            confirmation=confirmation,
            reconciliation=reconciliation,
            events=self.store.get_events(transaction_id),
            replayed=replayed,
        )

    def _recover_existing_confirmation(self, transaction_id, message):
        confirmation = self.store.get_confirmation(transaction_id)

        # Only FAILED and PENDING confirmations are recoverable.
        if (
            confirmation is None
            or confirmation.status not in ("PENDING", "FAILED")
        ):
            return confirmation

        # Enforce the confirmation recovery retry limit.
        attempts = self.store.get_recovery_attempts(
            transaction_id,
            "confirmation",
        )
        if attempts >= MAX_RECOVERY_ATTEMPTS:
            return confirmation

        # Count this eligible recovery attempt.
        self.store.record_recovery_attempt(
            transaction_id,
            "confirmation",
        )
        recovered_confirmation = (
            self.confirmation_service.recover_confirmation(
                transaction_id
            )
        )
        # Record a recovery event only after successful recovery.
        if (
            recovered_confirmation is not None
            and recovered_confirmation.status == "SUCCESS"
        ):
            self.record_event(
                transaction_id=transaction_id,
                event_type="CONFIRMATION_RECOVERED",
                service_name="confirmation_service",
                status="SUCCESS",
                message=message,
            )

        return recovered_confirmation

    def recover_booking(self, transaction_id):
        lock = self.store.get_transaction_lock(transaction_id)

        with lock:
            transaction = self.store.get_transaction(transaction_id)

            if transaction is None:
                return None

            payment = self.store.get_payment(transaction_id)

            # Booking recovery requires a successful payment.
            if payment is None or payment.status != "SUCCESS":
                return self.generate_report(transaction)

            existing_booking = self.store.get_booking(transaction_id)

            # Never retry an already successful booking.
            if (
                existing_booking is not None
                and existing_booking.status == "SUCCESS"
            ):
                return self.generate_report(transaction)

            # Enforce the booking recovery retry limit.
            attempts = self.store.get_recovery_attempts(
                transaction_id,
                "booking",
            )

            if attempts >= MAX_RECOVERY_ATTEMPTS:
                return self.generate_report(transaction)

            # Count only an eligible recovery attempt.
            self.store.record_recovery_attempt(
                transaction_id,
                "booking",
            )

            booking = self.booking_service.retry_booking(transaction)

            self.record_event(
                transaction_id=transaction_id,
                event_type="BOOKING_RECOVERED",
                service_name="booking_service",
                status="SUCCESS",
                message="Booking successfully recovered after interruption",
            )

            # Handle confirmation after booking recovery.
            existing_confirmation = self.store.get_confirmation(
                transaction_id
            )

            if existing_confirmation is None:
                confirmation = self.confirmation_service.send_confirmation(
                    transaction,
                    transaction.scenario,
                )

                self.store.save_confirmation(confirmation)

                event_type = (
                    "CONFIRMATION_SENT"
                    if confirmation.status == "SUCCESS"
                    else f"CONFIRMATION_{confirmation.status}"
                )

                self.record_event(
                    transaction_id=transaction_id,
                    event_type=event_type,
                    service_name="confirmation_service",
                    status=confirmation.status,
                    message="Confirmation processed after booking recovery",
                )

            elif existing_confirmation.status in ("PENDING", "FAILED"):
                self._recover_existing_confirmation(
                    transaction_id,
                    "Existing confirmation recovered after booking recovery",
                )

            return self.generate_report(transaction)

    def recover_confirmation(self, transaction_id):
        lock = self.store.get_transaction_lock(transaction_id)

        with lock:
            transaction = self.store.get_transaction(transaction_id)

            if transaction is None:
                return None

            booking = self.store.get_booking(transaction_id)

            # Confirmation recovery requires a successful booking.
            if booking is None or booking.status != "SUCCESS":
                return self.generate_report(transaction)

            self._recover_existing_confirmation(
                transaction_id,
                "Confirmation successfully recovered",
            )

            return self.generate_report(transaction)

    def get_report(self, transaction_id):
        transaction = self.store.get_transaction(transaction_id)

        if transaction is None:
            return None

        payment = self.store.get_payment(transaction_id)
        booking = self.store.get_booking(transaction_id)
        confirmation = self.store.get_confirmation(transaction_id)

        reconciliation = self.reconciliation_engine.reconcile(
            transaction_id
        )

        return self.report_generator.generate(
            transaction=transaction,
            payment=payment,
            booking=booking,
            confirmation=confirmation,
            reconciliation=reconciliation,
            events=self.store.get_events(transaction_id),
            replayed=False,
        )

    def execute(
        self,
        customer_id,
        amount,
        currency,
        scenario,
        idempotency_key,
    ):

        idempotency_lookup = (customer_id, idempotency_key)

        # -------------------------------------------------
        # 1. Check for a repeated request
        # -------------------------------------------------

        existing_transaction_id = self.store.idempotency_index.get(
            idempotency_lookup
        )

        if existing_transaction_id:

            existing_transaction = self.store.get_transaction(
                existing_transaction_id
            )

            same_request = (
                existing_transaction.amount == amount
                and existing_transaction.currency == currency
                and existing_transaction.scenario == scenario
            )

            if not same_request:
                self.record_event(
                    transaction_id=existing_transaction_id,
                    event_type="DUPLICATE_REQUEST_DETECTED",
                    service_name="transaction_simulator",
                    status="REJECTED",
                    message=(
                        "Idempotency key was reused with "
                        "different transaction details"
                    ),
                )

                raise ValueError(
                    "Idempotency key already used with different request data"
                )

            self.record_event(
                transaction_id=existing_transaction_id,
                event_type="DUPLICATE_REQUEST_DETECTED",
                service_name="transaction_simulator",
                status="REPLAYED",
                message=(
                    "Repeated request detected. "
                    "Returning the existing transaction result."
                ),
            )

            return self.generate_report(
                existing_transaction,
                replayed=True,
            )

        # -------------------------------------------------
        # 2. Create transaction
        # -------------------------------------------------

        transaction = Transaction(
            transaction_id=str(uuid4()),
            customer_id=customer_id,
            amount=amount,
            currency=currency,
            scenario=scenario,
            idempotency_key=idempotency_key,
            created_at=utc_now(),
        )

        self.store.save_transaction(transaction)

        self.store.idempotency_index[idempotency_lookup] = (
            transaction.transaction_id
        )

        self.record_event(
            transaction_id=transaction.transaction_id,
            event_type="TRANSACTION_CREATED",
            service_name="transaction_simulator",
            status="SUCCESS",
            message="Transaction initialized",
        )

        # -------------------------------------------------
        # 3. Process payment
        # -------------------------------------------------
        payment_response_lost = False
        try:
            payment = self.payment_service.process_payment(
                transaction,
                scenario,
            )
        except TimeoutError:
            payment_response_lost = True
            self.record_event(
                transaction_id=transaction.transaction_id,
                event_type="PAYMENT_RESPONSE_LOST",
                service_name="payment_service",
                status="TIMEOUT",
                message="Payment response was lost or timed out",
            )
            # Verify whether payment was actually processed.
            payment = self.store.get_payment(
                transaction.transaction_id
            )
            if payment is None:
                self.record_event(
                    transaction_id=transaction.transaction_id,
                    event_type="PAYMENT_STATUS_UNKNOWN",
                    service_name="transaction_simulator",
                    status="UNKNOWN",
                    message="No payment record found after response timeout",
                )
                return self.generate_report(transaction)
        if payment is not None:
            self.store.save_payment(payment)
            if payment_response_lost:
                self.record_event(
                    transaction_id=transaction.transaction_id,
                    event_type="PAYMENT_RECOVERED",
                    service_name="transaction_simulator",
                    status=payment.status,
                    message=(
                        "Payment status recovered from the "
                        "stored payment record"
                    ),
                )
            else:
                self.record_event(
                    transaction_id=transaction.transaction_id,
                    event_type="PAYMENT_PROCESSED",
                    service_name="payment_service",
                    status=payment.status,
                    message=f"Payment service returned {payment.status}",
                )

        # -------------------------------------------------
        # 4. Create booking if payment succeeded
        # -------------------------------------------------
        if payment.status == "SUCCESS":
            self.record_event(
                transaction_id=transaction.transaction_id,
                event_type="BOOKING_ATTEMPTED",
                service_name="booking_service",
                status="STARTED",
                message="Booking service processing request",
            )
            try:
                booking = self.booking_service.create_booking(
                    transaction,
                    scenario,
                )
            except RuntimeError:
                booking = None
                self.record_event(
                    transaction_id=transaction.transaction_id,
                    event_type="BOOKING_INTERRUPTED",
                    service_name="booking_service",
                    status="INTERRUPTED",
                    message="Booking service interrupted before booking creation",
                )
            if booking is not None:
                self.store.save_booking(booking)
                if booking.status == "SUCCESS":
                    self.record_event(
                        transaction_id=transaction.transaction_id,
                        event_type="BOOKING_CREATED",
                        service_name="booking_service",
                        status="SUCCESS",
                        message="Booking successfully created",
                    )
                else:
                    self.record_event(
                        transaction_id=transaction.transaction_id,
                        event_type="BOOKING_FAILED",
                        service_name="booking_service",
                        status="FAILED",
                        message="Booking service returned FAILED",
                    )
                # ---------------------------------------------
                # 5. Send confirmation if booking succeeded
                # ---------------------------------------------
                if booking.status == "SUCCESS":
                    confirmation = self.confirmation_service.send_confirmation(
                        transaction,
                        scenario,
                    )

                    self.store.save_confirmation(confirmation)

                    if confirmation.status == "SUCCESS":
                        event_type = "CONFIRMATION_SENT"
                        message = "Confirmation successfully sent"
                    elif confirmation.status == "PENDING":
                        event_type = "CONFIRMATION_PENDING"
                        message = "Confirmation is pending"
                    else:
                        event_type = "CONFIRMATION_FAILED"
                        message = "Confirmation service returned FAILED"

                    self.record_event(
                        transaction_id=transaction.transaction_id,
                        event_type=event_type,
                        service_name="confirmation_service",
                        status=confirmation.status,
                        message=message,
                    )

        # -------------------------------------------------
        # 6. Reconcile and return report
        # -------------------------------------------------

        return self.generate_report(transaction)
