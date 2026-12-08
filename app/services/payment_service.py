from app.domain import Payment


class PaymentService:

    def __init__(self, store):
        self.store = store

    def process_payment(self, transaction, scenario):

        status = (
            "FAILED"
            if scenario == "payment_failed"
            else "SUCCESS"
        )

        payment = Payment(
            transaction_id=transaction.transaction_id,
            amount=transaction.amount,
            currency=transaction.currency,
            status=status
        )

        self.store.save_payment(payment)

        if scenario == "payment_response_lost":
            raise TimeoutError("Payment response was lost")

        return payment