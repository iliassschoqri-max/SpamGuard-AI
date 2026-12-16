"""Gmail OAuth, synchronization and Pub/Sub webhook endpoints."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.config import settings
from app.deps import CurrentUser, DbSession
from app.schemas import GmailStatus, GmailSyncResult
from app.security import create_access_token, decode_access_token
from app.services import gmail as gmail_service

logger = logging.getLogger("spamguard.gmail")
router = APIRouter(tags=["gmail"])


@router.get("/auth/gmail")
def start_gmail_oauth(current_user: CurrentUser) -> dict:
    if not settings.gmail_configured:
        return {
            "configured": False,
            "authorization_url": None,
            "message": (
                "L'integration Gmail n'est pas configuree. Renseignez GMAIL_CLIENT_ID et "
                "GMAIL_CLIENT_SECRET dans le fichier .env pour activer la connexion OAuth."
            ),
        }
    state = create_access_token(str(current_user.id), {"purpose": "gmail_oauth"})
    return {"configured": True, "authorization_url": gmail_service.build_authorization_url(state)}


@router.get("/auth/gmail/callback")
def gmail_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    if error:
        logger.warning("OAuth Gmail refuse: %s", error)
        return RedirectResponse(f"{settings.frontend_url}/settings?gmail=denied")
    if not code or not state:
        raise HTTPException(status_code=400, detail="Parametres OAuth manquants")

    payload = decode_access_token(state)
    if not payload or payload.get("purpose") != "gmail_oauth":
        raise HTTPException(status_code=400, detail="State OAuth invalide")

    from app.database import SessionLocal
    from app.models import User

    db = SessionLocal()
    try:
        user = db.get(User, int(payload["sub"]))
        if user is None:
            raise HTTPException(status_code=404, detail="Utilisateur introuvable")
        tokens = gmail_service.exchange_code(code)
        gmail_service.connect_account(db, user, tokens)
        # immediate initial sync (best-effort) so messages appear without waiting
        try:
            gmail_service.sync_mailbox(db, user, max_results=50)
        except Exception as exc:
            logger.warning("Sync initiale Gmail apres connexion echouee: %s", exc)
    except gmail_service.GmailError as exc:
        logger.warning("Connexion Gmail echouee: %s", exc)
        return RedirectResponse(f"{settings.frontend_url}/settings?gmail=error")
    finally:
        db.close()
    return RedirectResponse(f"{settings.frontend_url}/settings?gmail=connected")


@router.get("/gmail/status", response_model=GmailStatus)
def gmail_status(current_user: CurrentUser, db: DbSession) -> GmailStatus:
    account = gmail_service.get_status(db, current_user)
    authorization_url = None
    if settings.gmail_configured and (account is None or not account.connected):
        state = create_access_token(str(current_user.id), {"purpose": "gmail_oauth"})
        authorization_url = gmail_service.build_authorization_url(state)
    # renew watch opportunistically when status is checked (safe no-op if not due)
    if account and account.connected:
        try:
            gmail_service.ensure_watch(db, account)
        except Exception as exc:
            logger.info("Verification watch Gmail ignoree: %s", exc)
    return GmailStatus(
        configured=settings.gmail_configured,
        connected=bool(account and account.connected),
        gmail_address=account.gmail_address if account else "",
        watch_expiration=account.watch_expiration if account else None,
        authorization_url=authorization_url,
        last_sync_at=account.last_sync_at if account else None,
        last_sync_status=(account.last_sync_status if account else "never") or "never",
        last_error=(account.last_error if account else "") or "",
        watch_active=bool(account and account.connected and account.watch_expiration),
    )


@router.post("/gmail/sync", response_model=GmailSyncResult)
def gmail_sync(current_user: CurrentUser, db: DbSession, max_results: int = 50) -> GmailSyncResult:
    try:
        result = gmail_service.sync_mailbox(db, current_user, max_results=max(1, min(max_results, 200)))
    except gmail_service.GmailReconnectRequired as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except gmail_service.GmailError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return GmailSyncResult(synced=int(result.get("synced", 0)), new_messages=int(result.get("new_messages", 0)))


@router.post("/gmail/webhook")
async def gmail_webhook(
    request: Request,
    authorization: str | None = Header(default=None),
    token: str | None = None,
) -> dict:
    """Receive a Google Pub/Sub push notification."""
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Payload Pub/Sub invalide")

    from app.database import SessionLocal

    db = SessionLocal()
    try:
        audience = str(request.url).replace("http://", "https://") if str(request.url).startswith("http://") else str(request.url)
        # In local dev behind tunnel, allow configured audience override
        configured_aud = settings.gmail_pubsub_oidc_audience or None
        result = gmail_service.handle_pubsub_push(
            db,
            body,
            auth_header=authorization,
            token_param=token,
            audience=configured_aud or audience,
        )
        return result
    except gmail_service.GmailError as exc:
        logger.warning("Webhook Gmail rejete/erreur: %s", exc)
        # Return 200 for duplicates/ignored to avoid Pub/Sub retry storms on our own validation rejects? no: 401/400 is fine
        # For auth errors, return 401; for others 400.
        msg = str(exc)
        status = 401 if "Authentification" in msg else 400
        raise HTTPException(status_code=status, detail=msg)
    except Exception:
        logger.exception("Erreur webhook Gmail")
        raise HTTPException(status_code=500, detail="Erreur interne webhook Gmail")
    finally:
        db.close()


@router.post("/gmail/disconnect")
def gmail_disconnect(current_user: CurrentUser, db: DbSession) -> dict:
    gmail_service.disconnect(db, current_user)
    return {"ok": True}




