# Transaction Truth Engine

An automated transaction verification and reconciliation platform.

## Objective

Detect inconsistent digital transactions where payment,
booking and confirmation services report conflicting states.

## Technology Stack

- Python
- FastAPI
- Pytest
- PostgreSQL
- SQLAlchemy
- Playwright
- Docker
- GitHub Actions

## Current Features

- Transaction simulation
- Payment processing simulation
- Booking service simulation
- Confirmation service simulation
- Transaction reconciliation
- Duplicate request detection
- Idempotency key validation
- Automated transaction reports

## Supported Scenarios

- Successful transaction
- Failed payment
- Failed booking
- Delayed confirmation
- Failed confirmation

## Installation

Clone the repository and enter the project directory.

Create virtual environment:

    python -m venv .venv

Activate on Windows:

    .venv\Scripts\Activate.ps1

Install dependencies:

    pip install -r requirements.txt

## Run Application

    uvicorn app.main:app --reload

## API Documentation

Open:

    http://127.0.0.1:8000/docs

## Run Tests

    pytest -v

## Project Status

Initial development version: 0.1.0