from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_endpoint():

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_successful_transaction():

    payload = {
        "customer_id": "CUSTOMER001",
        "amount": "500.00",
        "currency": "INR",
        "scenario": "success",
        "idempotency_key": "KEY001"
    }

    response = client.post(
        "/api/v1/transactions",
        json=payload
    )

    assert response.status_code == 200

    data = response.json()

    assert data["reconciliation"]["truth_status"] == "COMPLETED"
    assert data["reconciliation"]["verified"] is True


def test_payment_success_booking_failure():

    payload = {
        "customer_id": "CUSTOMER002",
        "amount": "750.00",
        "currency": "INR",
        "scenario": "booking_failed",
        "idempotency_key": "KEY002"
    }

    response = client.post(
        "/api/v1/transactions",
        json=payload
    )

    assert response.status_code == 200

    data = response.json()

    assert data["services"]["payment"] == "SUCCESS"
    assert data["services"]["booking"] == "FAILED"

    assert (
        data["reconciliation"]["truth_status"]
        == "PAYMENT_WITHOUT_BOOKING"
    )


def test_idempotent_request():

    payload = {
        "customer_id": "CUSTOMER003",
        "amount": "300.00",
        "currency": "INR",
        "scenario": "success",
        "idempotency_key": "KEY003"
    }

    first = client.post(
        "/api/v1/transactions",
        json=payload
    )

    second = client.post(
        "/api/v1/transactions",
        json=payload
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert (
        first.json()["transaction_id"]
        == second.json()["transaction_id"]
    )

    assert second.json()["replayed"] is True


def test_idempotency_key_reuse_with_different_request():

    payload = {
        "customer_id": "CUSTOMER004",
        "amount": "300.00",
        "currency": "INR",
        "scenario": "success",
        "idempotency_key": "KEY004"
    }

    client.post("/api/v1/transactions", json=payload)

    payload["amount"] = "900.00"

    response = client.post(
        "/api/v1/transactions",
        json=payload
    )

    assert response.status_code == 409

def test_confirmation_recovery_api():

    payload = {
        "customer_id": "CUSTOMER_API_RECOVERY",
        "amount": "1500.00",
        "currency": "INR",
        "scenario": "confirmation_delayed",
        "idempotency_key": "KEY_API_RECOVERY",
    }

    create_response = client.post(
        "/api/v1/transactions",
        json=payload,
    )

    assert create_response.status_code == 200

    initial_data = create_response.json()
    transaction_id = initial_data["transaction_id"]

    assert initial_data["confirmation_status"] == "PENDING"
    assert (
        initial_data["reconciliation"]["truth_status"]
        == "CONFIRMATION_PENDING"
    )

    recovery_response = client.post(
        f"/api/v1/transactions/{transaction_id}/recover-confirmation"
    )

    assert recovery_response.status_code == 200

    recovered_data = recovery_response.json()

    assert recovered_data["confirmation_status"] == "SUCCESS"
    assert (
        recovered_data["reconciliation"]["truth_status"]
        == "COMPLETED"
    )

    event_types = [
        event["event_type"]
        for event in recovered_data["event_history"]
    ]

    assert "CONFIRMATION_RECOVERED" in event_types


def test_confirmation_recovery_api_unknown_transaction():

    response = client.post(
        "/api/v1/transactions/UNKNOWN_TRANSACTION/recover-confirmation"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Transaction not found."


def test_booking_recovery_api():

    payload = {
        "customer_id": "CUSTOMER_API_BOOKING_RECOVERY",
        "amount": "1800.00",
        "currency": "INR",
        "scenario": "booking_interrupted",
        "idempotency_key": "KEY_API_BOOKING_RECOVERY",
    }

    create_response = client.post(
        "/api/v1/transactions",
        json=payload,
    )

    assert create_response.status_code == 200

    initial_data = create_response.json()
    transaction_id = initial_data["transaction_id"]

    assert initial_data["payment_status"] == "SUCCESS"
    assert initial_data["booking_status"] is None

    recovery_response = client.post(
        f"/api/v1/transactions/{transaction_id}/recover-booking"
    )

    assert recovery_response.status_code == 200

    recovered_data = recovery_response.json()

    assert recovered_data["booking_status"] == "SUCCESS"
    assert recovered_data["confirmation_status"] == "SUCCESS"
    assert recovered_data["reconciliation"]["truth_status"] == "COMPLETED"

    event_types = [
        event["event_type"]
        for event in recovered_data["event_history"]
    ]

    assert "BOOKING_INTERRUPTED" in event_types
    assert "BOOKING_RECOVERED" in event_types


def test_failed_booking_recovery_api():

    payload = {
        "customer_id": "CUSTOMER_API_FAILED_BOOKING",
        "amount": "1900.00",
        "currency": "INR",
        "scenario": "booking_failed",
        "idempotency_key": "KEY_API_FAILED_BOOKING",
    }

    create_response = client.post(
        "/api/v1/transactions",
        json=payload,
    )

    assert create_response.status_code == 200

    initial_data = create_response.json()
    transaction_id = initial_data["transaction_id"]

    assert initial_data["booking_status"] == "FAILED"

    recovery_response = client.post(
        f"/api/v1/transactions/{transaction_id}/recover-booking"
    )

    assert recovery_response.status_code == 200

    recovered_data = recovery_response.json()

    assert recovered_data["booking_status"] == "SUCCESS"
    assert recovered_data["reconciliation"]["truth_status"] == "COMPLETED"


def test_booking_recovery_api_unknown_transaction():

    response = client.post(
        "/api/v1/transactions/UNKNOWN_TRANSACTION/recover-booking"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Transaction not found."
