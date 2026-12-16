"""SMS Gateway integration: webhook parsing and HMAC signature verification.

The provider posts inbound SMS to ``/api/sms/gateway/webhook``. The backend
validates the shared-secret signature, identifies the destination gateway number,
de-duplicates the message and then analyzes it like any other message.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import SMSGatewayConfig
from app.security import decrypt_secret, verify_hmac_signature

SENDER_KEYS = ("from", "sender", "msisdn", "phone", "originator")
RECIPIENT_KEYS = ("to", "recipient", "destination", "gateway_number")
CONTENT_KEYS = ("text", "message", "body", "content", "sms")
ID_KEYS = ("id", "message_id", "messageId", "sms_id", "uuid")


def _pick(payload: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        if key in payload and payload[key] not in (None, ""):
            return str(payload[key])
    # nested "message" object common in some providers
    nested = payload.get("message")
    if isinstance(nested, dict):
        for key in keys:
            if key in nested and nested[key] not in (None, ""):
                return str(nested[key])
    return ""


def parse_inbound(payload: dict[str, Any]) -> dict[str, Any]:
    content = _pick(payload, CONTENT_KEYS)
    received_raw = payload.get("timestamp") or payload.get("received_at") or payload.get("date")
    received_at = None
    if received_raw:
        try:
            received_at = datetime.fromisoformat(str(received_raw).replace("Z", "+00:00"))
            if received_at.tzinfo is None:
                received_at = received_at.replace(tzinfo=timezone.utc)
        except ValueError:
            received_at = None
    return {
        "sender": _pick(payload, SENDER_KEYS),
        "recipient": _pick(payload, RECIPIENT_KEYS),
        "content": content,
        "external_id": _pick(payload, ID_KEYS),
        "received_at": received_at or datetime.now(timezone.utc),
    }


def find_config(db: Session, recipient: str) -> SMSGatewayConfig | None:
    stmt = select(SMSGatewayConfig).where(SMSGatewayConfig.active.is_(True))
    if recipient:
        config = db.execute(stmt.where(SMSGatewayConfig.gateway_number == recipient)).scalar_one_or_none()
        if config:
            return config
    return db.execute(stmt).scalars().first()


def config_secret(config: SMSGatewayConfig | None) -> str:
    if config is not None:
        secret = decrypt_secret(config.secret_ref)
        if secret:
            return secret
    return settings.sms_webhook_secret


def verify_signature(
    config: SMSGatewayConfig | None, raw_body: bytes, signature: str | None
) -> bool:
    if not signature:
        return False
    return verify_hmac_signature(config_secret(config), raw_body, signature)


def get_user_config(db: Session, user_id: int) -> SMSGatewayConfig | None:
    return db.execute(
        select(SMSGatewayConfig).where(SMSGatewayConfig.user_id == user_id)
    ).scalar_one_or_none()
