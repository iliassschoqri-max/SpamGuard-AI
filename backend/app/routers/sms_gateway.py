"""SMS Gateway configuration + inbound webhook + simulation endpoints."""
from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.config import settings
from app.deps import CurrentUser, DbSession
from app.models import Message, SMSGatewayConfig
from app.schemas import (
    GatewayConfigIn,
    GatewayConfigOut,
    GatewayStatus,
    SmsSimulateIn,
)
from app.security import encrypt_secret, sha256_hex
from app.services.analysis import analyze_message, message_detail
from app.services.sms_gateway import (
    find_config,
    get_user_config,
    parse_inbound,
    verify_signature,
)

router = APIRouter(prefix="/sms/gateway", tags=["sms-gateway"])


@router.post("/configure", response_model=GatewayConfigOut)
def configure(payload: GatewayConfigIn, current_user: CurrentUser, db: DbSession) -> GatewayConfigOut:
    config = get_user_config(db, current_user.id)
    if config is None:
        config = SMSGatewayConfig(user_id=current_user.id)
        db.add(config)
    config.provider = payload.provider
    config.gateway_number = payload.gateway_number.strip()
    config.provider_account_ref = payload.provider_account_ref
    if payload.webhook_secret:
        config.secret_ref = encrypt_secret(payload.webhook_secret)
    config.active = True
    config.webhook_status = "active"
    db.commit()
    db.refresh(config)
    return GatewayConfigOut.model_validate(config)


@router.get("/status", response_model=GatewayStatus)
def status(current_user: CurrentUser, db: DbSession, request: Request) -> GatewayStatus:
    config = get_user_config(db, current_user.id)
    webhook_url = (
        str(request.base_url).rstrip("/")
        + settings.api_prefix
        + "/sms/gateway/webhook"
    )
    if config is None:
        return GatewayStatus(configured=False, active=False, webhook_url=webhook_url)
    return GatewayStatus(
        configured=True,
        active=config.active,
        provider=config.provider,
        gateway_number=config.gateway_number,
        webhook_url=webhook_url,
        webhook_status=config.webhook_status,
    )


@router.delete("/disconnect")
def disconnect(current_user: CurrentUser, db: DbSession) -> dict:
    config = get_user_config(db, current_user.id)
    if config:
        config.active = False
        config.webhook_status = "disabled"
        db.commit()
    return {"ok": True}


@router.post("/webhook")
async def webhook(request: Request) -> dict:
    """Inbound SMS from the provider. Authenticated via HMAC signature."""
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Corps JSON invalide") from exc

    inbound = parse_inbound(payload)
    if not inbound["content"]:
        raise HTTPException(status_code=422, detail="Contenu SMS manquant")

    from app.database import SessionLocal

    db = SessionLocal()
    try:
        config = find_config(db, inbound["recipient"])
        if config is None:
            raise HTTPException(status_code=404, detail="Aucun numéro Gateway actif pour ce destinataire")

        signature = request.headers.get(settings.sms_signature_header)
        if not verify_signature(config, raw_body, signature):
            raise HTTPException(status_code=401, detail="Signature du webhook invalide")

        content_hash = sha256_hex(f"SMS:{inbound['content'].strip()}")
        duplicate = None
        if inbound["external_id"]:
            duplicate = db.execute(
                select(Message.id).where(
                    Message.user_id == config.user_id,
                    Message.external_id == inbound["external_id"],
                )
            ).first()
        if duplicate is None:
            duplicate = db.execute(
                select(Message.id).where(
                    Message.user_id == config.user_id,
                    Message.content_hash == content_hash,
                )
            ).first()
        if duplicate is not None:
            return {"status": "duplicate", "message_id": duplicate[0]}

        message = analyze_message(
            db,
            user_id=config.user_id,
            source_type="SMS",
            content=inbound["content"],
            sender=inbound["sender"],
            recipient=inbound["recipient"] or config.gateway_number,
            external_id=inbound["external_id"] or f"gw-{uuid.uuid4().hex}",
            received_at=inbound["received_at"],
        )
        db.commit()
        return {"status": "ok", "message_id": message.id}
    finally:
        db.close()


@router.post("/simulate")
def simulate(payload: SmsSimulateIn, current_user: CurrentUser, db: DbSession) -> dict:
    """Offline simulation of an inbound SMS (clearly identified, not a real SMS)."""
    config = get_user_config(db, current_user.id)
    recipient = config.gateway_number if config else "GATEWAY-SIMULATION"
    message = analyze_message(
        db,
        user_id=current_user.id,
        source_type="SMS",
        content=payload.content,
        sender=payload.sender,
        recipient=recipient,
        external_id=f"sim-{uuid.uuid4().hex}",
    )
    db.commit()
    db.refresh(message)
    detail = message_detail(message)
    detail["simulated"] = True
    return detail
