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