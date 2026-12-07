class ReportGenerator:

    def __init__(self, store, reconciliation_engine):
        self.store = store
        self.reconciliation_engine = reconciliation_engine

    def generate(self, transaction_id, replayed=False):

        transaction = self.store.get_transaction(transaction_id)

        if transaction is None:
            return None

        payment = self.store.get_payment(transaction_id)
        booking = self.store.get_booking(transaction_id)
        confirmation = self.store.get_confirmation(transaction_id)

        reconciliation = self.reconciliation_engine.reconcile(
            transaction_id
        )

        return {
            "transaction_id": transaction.transaction_id,
            "customer_id": transaction.customer_id,
            "amount": str(transaction.amount),
            "currency": transaction.currency,
            "scenario": transaction.scenario,
            "created_at": transaction.created_at.isoformat(),

            "services": {
                "payment": payment.status if payment else None,
                "booking": booking.status if booking else None,
                "confirmation": (
                    confirmation.status if confirmation else None
                )
            },

            "reconciliation": reconciliation,
            "replayed": replayed
        }