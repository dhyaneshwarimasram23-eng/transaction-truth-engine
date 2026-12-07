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

        # Each transaction ID maps to an ordered list of events.
        self.events = {}

    def reset(self):
        self.transactions.clear()
        self.payments.clear()
        self.bookings.clear()
        self.confirmations.clear()
        self.idempotency_index.clear()
        self.events.clear()

    def save_transaction(self, transaction: Transaction):
        self.transactions[transaction.transaction_id] = transaction

    def save_payment(self, payment: Payment):
        self.payments[payment.transaction_id] = payment

    def save_booking(self, booking: Booking):
        self.bookings[booking.transaction_id] = booking

    def save_confirmation(self, confirmation: Confirmation):
        self.confirmations[confirmation.transaction_id] = confirmation

    def save_event(self, event: TransactionEvent):
        self.events.setdefault(event.transaction_id, []).append(event)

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


store = TransactionStore()