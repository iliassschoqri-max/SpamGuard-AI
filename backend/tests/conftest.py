"""Pytest fixtures: isolated test database + authenticated client."""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEST_DB = BACKEND_DIR / "tests" / "test_spamguard.db"
TEST_DB.unlink(missing_ok=True)

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET"] = "test-jwt-secret-not-for-production"
os.environ["SECRET_KEY"] = "test-app-secret-not-for-production"
os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["SMS_WEBHOOK_SECRET"] = "test-sms-webhook-secret"
os.environ["GMAIL_CLIENT_ID"] = ""
os.environ["GMAIL_CLIENT_SECRET"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth(client):
    email = f"user-{uuid.uuid4().hex[:12]}@example.com"
    password = "StrongPassword123"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": "Test User"},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    headers = {"Authorization": f"Bearer {payload['access_token']}"}
    return {"headers": headers, "user": payload["user"], "email": email, "password": password}


@pytest.fixture()
def unique_gateway():
    return f"+2126{uuid.uuid4().int % 10_000_000:07d}"
