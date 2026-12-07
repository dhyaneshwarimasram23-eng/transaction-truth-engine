from app.database.store import store as default_store


class ReconciliationEngine:

    def __init__(self, transaction_store=None):
        self.store = (
            transaction_store
            if transaction_store is not None
            else default_store
        )

    def reconcile(self, transaction_id, transaction_store=None):

        active_store = (
            transaction_store
            if transaction_store is not None
            else self.store
        )

        transaction = active_store.get_transaction(transaction_id)
        payment = active_store.get_payment(transaction_id)
        booking = active_store.get_booking(transaction_id)
        confirmation = active_store.get_confirmation(transaction_id)

        if transaction is None:
            return self._result("TRANSACTION_MISSING", False)

        if payment is None:
            return self._result("PAYMENT_MISSING", False)

        if payment.amount != transaction.amount:
            return self._result("PAYMENT_AMOUNT_MISMATCH", False)

        if payment.currency != transaction.currency:
            return self._result("PAYMENT_CURRENCY_MISMATCH", False)

        if payment.status != "SUCCESS":
            return self._result("PAYMENT_FAILED", False)

        if booking is None or booking.status != "SUCCESS":
            return self._result("PAYMENT_WITHOUT_BOOKING", False)

        if confirmation is None:
            return self._result("CONFIRMATION_MISSING", False)

        if confirmation.status == "PENDING":
            return self._result("CONFIRMATION_PENDING", False)

        if confirmation.status != "SUCCESS":
            return self._result("CONFIRMATION_FAILED", False)

        return self._result("COMPLETED", True)

    @staticmethod
    def _result(status, verified):
        return {
            "status": status,
            "truth_status": status,
            "verified": verified,
            "message": status.replace("_", " ").title(),
        }