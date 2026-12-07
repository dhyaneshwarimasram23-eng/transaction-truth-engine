class ReportGenerator:

    def generate(
        self,
        transaction,
        payment,
        booking,
        confirmation,
        reconciliation,
        events,
        replayed=False,
    ):
        return {
            "transaction_id": transaction.transaction_id,
            "customer_id": transaction.customer_id,
            "amount": str(transaction.amount),
            "currency": transaction.currency,
            "scenario": transaction.scenario,
            "created_at": transaction.created_at.isoformat(),

            "payment_status": (
                payment.status if payment else None
            ),

            "booking_status": (
                booking.status if booking else None
            ),

            "confirmation_status": (
                confirmation.status if confirmation else None
            ),

            "services": {
                "payment": payment.status if payment else None,
                "booking": booking.status if booking else None,
                "confirmation": confirmation.status if confirmation else None,
            },

            "reconciliation": reconciliation,

            "replayed": replayed,

            "event_history": [
                {
                    "event_id": event.event_id,
                    "transaction_id": event.transaction_id,
                    "event_type": event.event_type,
                    "service_name": event.service_name,
                    "status": event.status,
                    "message": event.message,
                    "created_at": event.created_at.isoformat(),
                }
                for event in events
            ],
        }