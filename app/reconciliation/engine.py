class ReconciliationEngine:

    def __init__(self, store):
        self.store = store

    def reconcile(self, transaction_id):

        transaction = self.store.get_transaction(transaction_id)
        payment = self.store.get_payment(transaction_id)
        booking = self.store.get_booking(transaction_id)
        confirmation = self.store.get_confirmation(transaction_id)

        if transaction is None:
            return {
                "truth_status": "TRANSACTION_MISSING",
                "findings": ["Original transaction not found."],
                "verified": False
            }

        if payment is None:
            return {
                "truth_status": "PAYMENT_MISSING",
                "findings": ["Payment record not found."],
                "verified": False
            }

        if payment.amount != transaction.amount:
            return {
                "truth_status": "PAYMENT_AMOUNT_MISMATCH",
                "findings": ["Payment amount differs from transaction amount."],
                "verified": False
            }

        if payment.currency != transaction.currency:
            return {
                "truth_status": "PAYMENT_CURRENCY_MISMATCH",
                "findings": ["Payment currency differs from transaction currency."],
                "verified": False
            }

        if payment.status != "SUCCESS":
            return {
                "truth_status": "PAYMENT_FAILED",
                "findings": ["Payment was not successful."],
                "verified": False
            }

        if booking is None:
            return {
                "truth_status": "PAYMENT_WITHOUT_BOOKING",
                "findings": ["Payment succeeded but booking is missing."],
                "verified": False
            }

        if booking.status != "SUCCESS":
            return {
                "truth_status": "PAYMENT_WITHOUT_BOOKING",
                "findings": ["Payment succeeded but booking failed."],
                "verified": False
            }

        if confirmation is None:
            return {
                "truth_status": "CONFIRMATION_MISSING",
                "findings": ["Booking succeeded but confirmation is missing."],
                "verified": False
            }

        if confirmation.status == "PENDING":
            return {
                "truth_status": "CONFIRMATION_PENDING",
                "findings": ["Confirmation is still pending."],
                "verified": False
            }

        if confirmation.status != "SUCCESS":
            return {
                "truth_status": "CONFIRMATION_FAILED",
                "findings": ["Booking succeeded but confirmation failed."],
                "verified": False
            }

        return {
            "truth_status": "COMPLETED",
            "findings": [
                "Payment amount, currency, booking and confirmation are consistent."
            ],
            "verified": True
        }