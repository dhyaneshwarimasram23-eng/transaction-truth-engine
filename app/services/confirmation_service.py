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

    def recover_confirmation(self, transaction_id):

        confirmation = self.store.get_confirmation(transaction_id)

        if confirmation is None:
            return None

        if confirmation.status != "PENDING":
            return confirmation

        recovered_confirmation = Confirmation(
            transaction_id=transaction_id,
            status="SUCCESS"
        )

        self.store.save_confirmation(recovered_confirmation)

        return recovered_confirmation