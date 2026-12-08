from app.domain import Booking


class BookingService:

    def __init__(self, store):
        self.store = store

    def create_booking(self, transaction, scenario):

        # Simulate a crash before booking creation.
        if scenario == "booking_interrupted":
            raise RuntimeError("Booking service interrupted")

        status = (
            "FAILED"
            if scenario == "booking_failed"
            else "SUCCESS"
        )

        booking = Booking(
            transaction_id=transaction.transaction_id,
            status=status
        )

        self.store.save_booking(booking)

        return booking

    def retry_booking(self, transaction):

        transaction_id = transaction.transaction_id

        existing_booking = self.store.get_booking(transaction_id)

        # A successful booking must never be duplicated.
        if (
            existing_booking is not None
            and existing_booking.status == "SUCCESS"
        ):
            return existing_booking

        booking = Booking(
            transaction_id=transaction_id,
            status="SUCCESS"
        )

        self.store.save_booking(booking)

        return booking