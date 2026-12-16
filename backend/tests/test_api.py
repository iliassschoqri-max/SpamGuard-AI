"""End-to-end API tests for SpamGuard AI."""
from __future__ import annotations

import hashlib
import hmac
import json
import time

from app.config import settings

SPAM_TEXT = "Congratulations! You have won a $1000 gift card. Claim now at http://example.xyz/win"
HAM_TEXT = "Hi team, the meeting is moved to 3pm tomorrow in room B."
PHISHING_URL = "http://paypa1-secure-login.xyz/verify-account"


def _classify(client, auth, **overrides):
    payload = {"content": SPAM_TEXT, "source_type": "SMS", "sender": "+212600000000", **overrides}
    response = client.post("/api/messages/classify", json=payload, headers=auth["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def _wait_import(client, auth, import_id, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        response = client.get(f"/api/messages/import/{import_id}", headers=auth["headers"])
        assert response.status_code == 200, response.text
        job = response.json()
        if job["status"] in {"completed", "failed"}:
            return job
        time.sleep(0.2)
    raise AssertionError(f"Import {import_id} did not finish in time")


def test_health_and_models(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/").json()["version"] == "3.2.0"

    response = client.get("/api/model/current")
    assert response.status_code == 200
    models = response.json()
    assert models["nlp"]["name"]
    assert models["url"]["name"]
    assert models["nlp"]["metrics"]
    assert models["url"]["metrics"]


def test_auth_flow(client, auth):
    me = client.get("/api/auth/me", headers=auth["headers"])
    assert me.status_code == 200
    assert me.json()["email"] == auth["email"]

    bad_login = client.post(
        "/api/auth/login", json={"email": auth["email"], "password": "wrong-password"}
    )
    assert bad_login.status_code == 401

    login = client.post(
        "/api/auth/login", json={"email": auth["email"], "password": auth["password"]}
    )
    assert login.status_code == 200
    assert login.json()["user"]["email"] == auth["email"]

    duplicate = client.post(
        "/api/auth/register",
        json={"email": auth["email"], "password": auth["password"], "full_name": "Dup"},
    )
    assert duplicate.status_code == 409

    assert client.get("/api/messages").status_code == 401


def test_classify_message_history_and_statistics(client, auth):
    data = _classify(client, auth, subject="You won a prize")
    assert data["source_type"] == "SMS"
    assert data["classification"]["prediction"] in {"SPAM", "HAM"}
    assert data["classification"]["confidence_score"] >= 0
    assert len(data["links"]) >= 1
    assert data["links"][0]["prediction"]["predicted_label"] in {
        "PHISHING",
        "LEGITIMATE",
        "A_VERIFIER",
    }

    message_id = data["message_id"]
    detail = client.get(f"/api/messages/{message_id}", headers=auth["headers"])
    assert detail.status_code == 200
    assert detail.json()["id"] == message_id

    listing = client.get("/api/messages?limit=10", headers=auth["headers"]).json()
    assert listing["total"] >= 1
    assert any(item["id"] == message_id for item in listing["items"])

    history = client.get("/api/history?source_type=SMS", headers=auth["headers"]).json()
    assert history["total"] >= 1

    stats = client.get("/api/statistics", headers=auth["headers"])
    assert stats.status_code == 200
    body = stats.json()
    assert body["totals"]["sms"] >= 1
    assert body["totals"]["messages"] >= 1
    assert body["totals"]["links"] >= 1
    assert sum(body["links"]["by_label"].values()) == body["totals"]["links"]
    assert len(body["trend"]) == 7
    assert body["models"]["nlp"]["name"]


def test_ham_classification_and_actions(client, auth):
    data = _classify(client, auth, content=HAM_TEXT, subject="Meeting", source_type="SMS")
    message_id = data["message_id"]

    read = client.post(
        f"/api/messages/{message_id}/actions", json={"action": "read"}, headers=auth["headers"]
    )
    assert read.status_code == 200
    assert read.json()["apply"] == "local"

    archive_sms = client.post(
        f"/api/messages/{message_id}/actions", json={"action": "archive"}, headers=auth["headers"]
    )
    assert archive_sms.status_code == 400


def test_link_analyzer(client, auth):
    phishing = client.post("/api/links/analyze", json={"url": PHISHING_URL})
    assert phishing.status_code == 200
    result = phishing.json()
    assert result["url_label"] == "PHISHING"
    assert result["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
    assert result["model_name"]
    assert result["disclaimer"]
    assert result["normalized_domain"]

    legit = client.post("/api/links/analyze", json={"url": "https://www.google.com"})
    assert legit.status_code == 200
    assert legit.json()["url_label"] == "LEGITIMATE"

    empty = client.post("/api/links/analyze", json={"url": ""})
    assert empty.status_code == 422


def test_import_flow(client, auth):
    csv_content = (
        "content,sender,subject\n"
        "You won a free prize, click http://example.xyz/win,Alice,Big prize\n"
        "Hello, the report is ready for review,Bob,Weekly report\n"
    )

    def upload():
        response = client.post(
            "/api/messages/import",
            headers=auth["headers"],
            files={"file": ("batch.csv", csv_content.encode("utf-8"), "text/csv")},
            data={"channel": "SMS"},
        )
        assert response.status_code == 202, response.text
        return response.json()

    first = upload()
    job = _wait_import(client, auth, first["id"])
    assert job["status"] == "completed"
    assert job["valid_lines"] == 2
    assert job["rejected_lines"] == 0
    assert job["total_lines"] == 2

    imported = client.get(
        f"/api/messages?import_id={first['id']}", headers=auth["headers"]
    ).json()
    assert imported["total"] == 2

    second = upload()
    job2 = _wait_import(client, auth, second["id"])
    assert job2["duplicates"] == 2
    assert job2["valid_lines"] == 0

    jobs = client.get("/api/messages/imports", headers=auth["headers"]).json()
    assert any(item["id"] == first["id"] for item in jobs)


def test_import_rejects_invalid_extension_and_content(client, auth):
    bad_ext = client.post(
        "/api/messages/import",
        headers=auth["headers"],
        files={"file": ("notes.pdf", b"%PDF-1.4", "application/pdf")},
        data={"channel": "SMS"},
    )
    assert bad_ext.status_code == 400

    bad_json = client.post(
        "/api/messages/import",
        headers=auth["headers"],
        files={"file": ("data.json", b"{not-json", "application/json")},
        data={"channel": "SMS"},
    )
    assert bad_json.status_code == 400


def test_sms_gateway_configuration_and_webhook(client, auth, unique_gateway):
    status = client.get("/api/sms/gateway/status", headers=auth["headers"]).json()
    assert status["webhook_url"].endswith("/api/sms/gateway/webhook")

    secret = "gateway-test-secret"
    configured = client.post(
        "/api/sms/gateway/configure",
        headers=auth["headers"],
        json={
            "provider": "mock-gateway",
            "gateway_number": unique_gateway,
            "provider_account_ref": "ref-1",
            "webhook_secret": secret,
        },
    )
    assert configured.status_code == 200, configured.text
    assert configured.json()["active"] is True

    status = client.get("/api/sms/gateway/status", headers=auth["headers"]).json()
    assert status["configured"] is True
    assert status["active"] is True
    assert status["gateway_number"] == unique_gateway

    body = {
        "from": "+212611111111",
        "to": unique_gateway,
        "text": "Félicitations, vous avez gagné un cadeau http://example.xyz/win",
        "id": f"ext-{unique_gateway}",
    }
    raw = json.dumps(body).encode("utf-8")
    signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    headers = {"content-type": "application/json", settings.sms_signature_header: signature}

    inbound = client.post("/api/sms/gateway/webhook", content=raw, headers=headers)
    assert inbound.status_code == 200, inbound.text
    assert inbound.json()["status"] == "ok"

    duplicate = client.post("/api/sms/gateway/webhook", content=raw, headers=headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["status"] == "duplicate"

    invalid = client.post(
        "/api/sms/gateway/webhook",
        content=raw,
        headers={"content-type": "application/json", settings.sms_signature_header: "deadbeef"},
    )
    assert invalid.status_code == 401

    simulate = client.post(
        "/api/sms/gateway/simulate",
        headers=auth["headers"],
        json={"sender": "+212622222222", "content": SPAM_TEXT},
    )
    assert simulate.status_code == 200, simulate.text
    assert simulate.json()["simulated"] is True
    assert simulate.json()["classification"]["prediction"] in {"SPAM", "HAM"}

    disconnected = client.delete("/api/sms/gateway/disconnect", headers=auth["headers"])
    assert disconnected.status_code == 200
    status = client.get("/api/sms/gateway/status", headers=auth["headers"]).json()
    assert status["active"] is False


def test_notifications_mark_read(client, auth):
    data = _classify(client, auth, content=SPAM_TEXT, source_type="EMAIL")
    assert data["message_id"]

    notifications = client.get("/api/notifications?limit=50", headers=auth["headers"]).json()
    assert isinstance(notifications, list)

    unread = client.get(
        "/api/notifications?unread_only=true", headers=auth["headers"]
    ).json()
    if unread:
        notification_id = unread[0]["id"]
        marked = client.post(
            f"/api/notifications/{notification_id}/read", headers=auth["headers"]
        )
        assert marked.status_code == 200

    all_read = client.post("/api/notifications/read-all", headers=auth["headers"])
    assert all_read.status_code == 200
    assert all_read.json()["ok"] is True


def test_gmail_status_when_not_configured(client, auth):
    status = client.get("/api/gmail/status", headers=auth["headers"])
    assert status.status_code == 200
    body = status.json()
    assert body["configured"] is False
    assert body["connected"] is False

    start = client.get("/api/auth/gmail", headers=auth["headers"])
    assert start.status_code == 200
    assert start.json()["configured"] is False
    assert start.json()["authorization_url"] is None

def test_gmail_webhook_rejects_without_verification(client):
    # no verification configured in tests -> should be rejected
    payload = {
        "message": {
            "data": __import__("base64").b64encode(b'{"emailAddress":"user@example.com","historyId":"123"}').decode(),
            "messageId": "1",
        },
        "subscription": "projects/test/subscriptions/test",
    }
    res = client.post("/api/gmail/webhook", json=payload)
    assert res.status_code in (400, 401)


def test_gmail_webhook_ignored_unknown_account_with_token(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "gmail_pubsub_verification_token", "tok")
    monkeypatch.setattr(settings, "gmail_pubsub_oidc_audience", "")
    payload = {
        "message": {
            "data": __import__("base64").b64encode(b'{"emailAddress":"nobody@example.com","historyId":"123"}').decode(),
            "messageId": "2",
        }
    }
    res = client.post("/api/gmail/webhook?token=tok", json=payload)
    assert res.status_code == 200
    assert res.json()["status"] == "ignored"


def test_gmail_sync_requires_connection(client, auth):
    res = client.post("/api/gmail/sync", headers=auth["headers"])
    assert res.status_code == 400

def test_gmail_ingest_inside_nested_transaction(client, auth, monkeypatch):
    """Regression: analyze_message inside db.begin_nested() must not close the transaction."""
    import base64

    from app.database import SessionLocal
    from app.models import GmailAccount, User
    from app.services import gmail as gmail_service

    db = SessionLocal()
    try:
        user = db.get(User, auth["user"]["id"])
        account = GmailAccount(user_id=user.id, connected=True, gmail_address="nested@example.com")
        db.add(account)
        db.commit()
        db.refresh(account)

        gmail_id = f"gmail-nested-{user.id}"
        fake = {
            "id": gmail_id,
            "snippet": "Regression test body",
            "internalDate": "1700000000000",
            "payload": {
                "mimeType": "text/plain",
                "headers": [
                    {"name": "From", "value": "sender@example.com"},
                    {"name": "To", "value": "nested@example.com"},
                    {"name": "Subject", "value": "Nested tx"},
                ],
                "body": {"data": base64.urlsafe_b64encode(b"Regression test body").decode()},
            },
        }
        monkeypatch.setattr(gmail_service, "_fetch_message", lambda db_, account_, message_id: fake)
        assert gmail_service._ingest_gmail_message(db, account, gmail_id) is True
        assert gmail_service._ingest_gmail_message(db, account, gmail_id) is False
    finally:
        db.close()
