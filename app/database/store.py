from threading import RLock

from app.domain import (
    Transaction,
    Payment,
    Booking,
    Confirmation,
    TransactionEvent,
)


class TransactionStore:
    def __init__(self):
        self.transactions = {}
        self.payments = {}
        self.bookings = {}
        self.confirmations = {}
        self.idempotency_index = {}
        self.recovery_attempts = {}

        # Each transaction ID maps to an ordered list of events.
        self.events = {}

        # One lock per transaction, allowing unrelated transactions
        # to recover independently.
        self.transaction_locks = {}

        # Protect creation and retrieval of transaction locks.
        self.lock_registry_lock = RLock()

    def reset(self):
        self.transactions.clear()
        self.payments.clear()
        self.bookings.clear()
        self.confirmations.clear()
        self.idempotency_index.clear()
        self.recovery_attempts.clear()
        self.events.clear()
        self.transaction_locks.clear()

    def get_transaction_lock(self, transaction_id):
        with self.lock_registry_lock:
            if transaction_id not in self.transaction_locks:
                self.transaction_locks[transaction_id] = RLock()
            return self.transaction_locks[transaction_id]

    def save_transaction(self, transaction: Transaction):
        self.transactions[transaction.transaction_id] = transaction

    def save_payment(self, payment: Payment):
        self.payments[payment.transaction_id] = payment

    def save_booking(self, booking: Booking):
        self.bookings[booking.transaction_id] = booking

    def save_confirmation(self, confirmation: Confirmation):
        self.confirmations[confirmation.transaction_id] = confirmation

    def save_event(self, event: TransactionEvent):
        self.events.setdefault(
            event.transaction_id,
            [],
        ).append(event)
        return True

    def get_events(self, transaction_id: str):
        return list(self.events.get(transaction_id, []))

    def get_transaction(self, transaction_id):
        return self.transactions.get(transaction_id)

    def get_payment(self, transaction_id):
        return self.payments.get(transaction_id)

    def get_booking(self, transaction_id):
        return self.bookings.get(transaction_id)

    def get_confirmation(self, transaction_id):
        return self.confirmations.get(transaction_id)

    def get_recovery_attempts(self, transaction_id, recovery_type):
        key = (transaction_id, recovery_type)
        return self.recovery_attempts.get(key, 0)

    def record_recovery_attempt(self, transaction_id, recovery_type):
        key = (transaction_id, recovery_type)
        current_attempts = self.recovery_attempts.get(key, 0)
        new_attempts = current_attempts + 1
        self.recovery_attempts[key] = new_attempts
        return new_attempts


store = TransactionStore()
