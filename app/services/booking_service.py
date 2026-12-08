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