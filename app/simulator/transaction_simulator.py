from uuid import uuid4

from app.domain import Transaction, utc_now
from app.services.payment_service import PaymentService
from app.services.booking_service import BookingService
from app.services.confirmation_service import ConfirmationService
from app.reconciliation.engine import ReconciliationEngine
from app.reports.report_generator import ReportGenerator


class TransactionSimulator:

    def __init__(self, store):

        self.store = store

        self.payment_service = PaymentService(store)
        self.booking_service = BookingService(store)
        self.confirmation_service = ConfirmationService(store)

        self.report_generator = ReportGenerator(
            store,
            ReconciliationEngine(store)
        )

    def execute(
        self,
        customer_id,
        amount,
        currency,
        scenario,
        idempotency_key
    ):

        index_key = (customer_id, idempotency_key)

        # Check whether this request was already processed
        existing_id = self.store.idempotency_index.get(index_key)

        if existing_id:

            existing = self.store.get_transaction(existing_id)

            same_request = (
                existing.amount == amount
                and existing.currency == currency
                and existing.scenario == scenario
            )

            if not same_request:
                raise ValueError(
                    "Idempotency key reused with different request data."
                )

            return self.report_generator.generate(
                existing_id,
                replayed=True
            )

        transaction = Transaction(
            transaction_id=str(uuid4()),
            customer_id=customer_id,
            amount=amount,
            currency=currency,
            scenario=scenario,
            idempotency_key=idempotency_key,
            created_at=utc_now()
        )

        self.store.save_transaction(transaction)
        self.store.idempotency_index[index_key] = transaction.transaction_id

        # Process payment
        payment = self.payment_service.process_payment(
            transaction,
            scenario
        )

        # Continue only when payment succeeds
        if payment.status == "SUCCESS":

            booking = self.booking_service.create_booking(
                transaction,
                scenario
            )

            # Send confirmation only after successful booking
            if booking.status == "SUCCESS":

                self.confirmation_service.send_confirmation(
                    transaction,
                    scenario
                )

        return self.report_generator.generate(
            transaction.transaction_id,
            replayed=False
        )