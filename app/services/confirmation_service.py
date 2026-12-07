from app.domain import Confirmation


class ConfirmationService:

    def __init__(self, store):
        self.store = store

    def send_confirmation(self, transaction, scenario):

        if scenario == "confirmation_delayed":
            status = "PENDING"

        elif scenario == "confirmation_failed":
            status = "FAILED"

        else:
            status = "SUCCESS"

        confirmation = Confirmation(
            transaction_id=transaction.transaction_id,
            status=status
        )

        self.store.save_confirmation(confirmation)

        return confirmation