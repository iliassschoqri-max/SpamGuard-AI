"""Gmail OAuth 2.0 + Gmail API integration.

Supports: OAuth connect, token refresh, watch (Pub/Sub), history incremental sync,
webhook-driven ingestion, catch-up sync, and explicit user-triggered actions.
Automatic actions on emails are never performed.
"""
from __future__ import annotations

import base64
import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import GmailAccount, Message, User
from app.security import decrypt_secret, encrypt_secret
from app.services.analysis import analyze_message

logger = logging.getLogger("spamguard.gmail")

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1"
GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"

_sync_locks: dict[int, threading.Lock] = {}
_sync_locks_guard = threading.Lock()
_certs_cache: dict[str, Any] = {"keys": {}, "exp": 0}


class GmailError(RuntimeError):
    pass


class GmailReconnectRequired(GmailError):
    pass


def _account_lock(user_id: int) -> threading.Lock:
    with _sync_locks_guard:
        if user_id not in _sync_locks:
            _sync_locks[user_id] = threading.Lock()
        return _sync_locks[user_id]


def build_authorization_url(state: str) -> str:
    params = {
        "client_id": settings.gmail_client_id,
        "redirect_uri": settings.gmail_redirect_uri,
        "response_type": "code",
        "scope": " ".join(settings.gmail_scope_list),
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def exchange_code(code: str) -> dict:
    with httpx.Client(timeout=20) as client:
        response = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.gmail_client_id,
                "client_secret": settings.gmail_client_secret,
                "redirect_uri": settings.gmail_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    if response.status_code != 200:
        raise GmailError(f"Echange OAuth echoue ({response.status_code})")
    return response.json()


def _refresh_access_token(refresh_token: str) -> dict:
    with httpx.Client(timeout=20) as client:
        response = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "refresh_token": refresh_token,
                "client_id": settings.gmail_client_id,
                "client_secret": settings.gmail_client_secret,
                "grant_type": "refresh_token",
            },
        )
    if response.status_code != 200:
        detail = ""
        try:
            detail = str(response.json().get("error", ""))
        except Exception:
            detail = response.text[:200]
        if response.status_code in (400, 401) and detail in {"invalid_grant", "invalid_client", "unauthorized_client"}:
            raise GmailReconnectRequired("Jeton Gmail expire ou revoque, reconnectez le compte")
        raise GmailError(f"Rafraichissement du jeton OAuth echoue ({response.status_code})")
    return response.json()


def _auth_header(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


def _load_tokens(account: GmailAccount) -> dict:
    try:
        return json.loads(decrypt_secret(account.encrypted_tokens_ref) or "{}")
    except (json.JSONDecodeError, TypeError):
        return {}


def _store_tokens(account: GmailAccount, tokens: dict) -> None:
    account.encrypted_tokens_ref = encrypt_secret(json.dumps(tokens))


def _token_expired(tokens: dict) -> bool:
    expires_at = tokens.get("expires_at")
    if not expires_at:
        return False
    try:
        return int(time.time()) >= int(expires_at) - 60
    except (TypeError, ValueError):
        return False


def _ensure_access_token(db: Session, account: GmailAccount, force_refresh: bool = False) -> str:
    tokens = _load_tokens(account)
    access_token = tokens.get("access_token")
    refresh_token = tokens.get("refresh_token")
    if access_token and not force_refresh and not _token_expired(tokens):
        return access_token
    if not refresh_token or not settings.gmail_configured:
        raise GmailReconnectRequired("Aucun refresh token Gmail. Reconnectez le compte.")
    refreshed = _refresh_access_token(refresh_token)
    if refreshed.get("access_token"):
        tokens["access_token"] = refreshed["access_token"]
    # preserve existing refresh_token if Google does not return a new one
    if refreshed.get("refresh_token"):
        tokens["refresh_token"] = refreshed["refresh_token"]
    if refreshed.get("expires_in"):
        tokens["expires_at"] = int(time.time()) + int(refreshed["expires_in"])
    tokens["token_type"] = refreshed.get("token_type", tokens.get("token_type", "Bearer"))
    _store_tokens(account, tokens)
    account.last_error = ""
    db.commit()
    return str(tokens["access_token"])


def _gmail_request(db: Session, account: GmailAccount, method: str, url: str, **kwargs) -> httpx.Response:
    access_token = _ensure_access_token(db, account)
    with httpx.Client(timeout=30) as client:
        response = client.request(method, url, headers=_auth_header(access_token), **kwargs)
        if response.status_code == 401:
            access_token = _ensure_access_token(db, account, force_refresh=True)
            response = client.request(method, url, headers=_auth_header(access_token), **kwargs)
    return response


def get_gmail_profile(db: Session, account: GmailAccount) -> dict:
    response = _gmail_request(db, account, "GET", f"{GMAIL_API}/users/me/profile")
    if response.status_code != 200:
        raise GmailError("Impossible de lire le profil Gmail")
    return response.json()


def _decode_b64(data: str) -> str:
    try:
        padding = "=" * (-len(data) % 4)
        return base64.urlsafe_b64decode(data + padding).decode("utf-8", errors="replace")
    except (ValueError, TypeError):
        return ""


def _extract_body(payload: dict) -> str:
    if not payload:
        return ""
    mime = payload.get("mimeType", "")
    body = payload.get("body", {})
    if mime == "text/plain" and body.get("data"):
        return _decode_b64(body["data"])
    for part in payload.get("parts", []) or []:
        text = _extract_body(part)
        if text:
            return text
    if body.get("data"):
        return _decode_b64(body["data"])
    return ""


def _get_header(headers: list[dict], name: str) -> str:
    for header in headers or []:
        if str(header.get("name", "")).lower() == name.lower():
            return str(header.get("value", ""))
    return ""


def _parse_internal_date(raw: dict) -> datetime | None:
    value = raw.get("internalDate")
    if not value:
        return None
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


def _fetch_message(db: Session, account: GmailAccount, message_id: str) -> dict:
    response = _gmail_request(
        db, account, "GET", f"{GMAIL_API}/users/me/messages/{message_id}", params={"format": "full"}
    )
    if response.status_code == 404:
        return {}
    if response.status_code != 200:
        raise GmailError(f"Recuperation de l'email {message_id} echouee ({response.status_code})")
    return response.json()


def _message_exists(db: Session, user_id: int, gmail_id: str) -> bool:
    return (
        db.execute(select(Message.id).where(Message.user_id == user_id, Message.gmail_message_id == gmail_id)).first()
        is not None
    )


def _ingest_gmail_message(db: Session, account: GmailAccount, gmail_id: str) -> bool:
    if not gmail_id or _message_exists(db, account.user_id, gmail_id):
        return False
    raw = _fetch_message(db, account, gmail_id)
    if not raw:
        return False
    payload = raw.get("payload", {})
    headers = payload.get("headers", [])
    content = _extract_body(payload) or str(raw.get("snippet", ""))
    if not content:
        return False
    try:
        with db.begin_nested():
            analyze_message(
                db,
                user_id=account.user_id,
                source_type="EMAIL",
                content=content,
                sender=_get_header(headers, "From"),
                recipient=_get_header(headers, "To"),
                subject=_get_header(headers, "Subject"),
                external_id=gmail_id,
                gmail_message_id=gmail_id,
                received_at=_parse_internal_date(raw),
            )
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def _list_recent_ids(db: Session, account: GmailAccount, max_results: int) -> list[str]:
    response = _gmail_request(
        db, account, "GET", f"{GMAIL_API}/users/me/messages", params={"maxResults": max_results}
    )
    if response.status_code != 200:
        raise GmailError("Recuperation de la liste des emails echouee")
    return [str(item["id"]) for item in response.json().get("messages", []) if item.get("id")]


def _history_ids(db: Session, account: GmailAccount, start_history_id: str) -> tuple[list[str], str | None, bool]:
    ids: list[str] = []
    page_token = None
    latest_history_id = start_history_id
    while True:
        params: dict[str, Any] = {
            "startHistoryId": start_history_id,
            "historyTypes": ["messageAdded"],
            "maxResults": 500,
        }
        if page_token:
            params["pageToken"] = page_token
        response = _gmail_request(db, account, "GET", f"{GMAIL_API}/users/me/history", params=params)
        if response.status_code == 404:
            return [], None, True  # historyId too old/invalid -> caller should full resync
        if response.status_code != 200:
            raise GmailError(f"Lecture de l'historique Gmail echouee ({response.status_code})")
        data = response.json()
        latest_history_id = str(data.get("historyId") or latest_history_id)
        for record in data.get("history", []) or []:
            for added in record.get("messagesAdded", []) or []:
                msg = (added or {}).get("message") or {}
                if msg.get("id"):
                    ids.append(str(msg["id"]))
            for msg in record.get("messages", []) or []:
                if msg.get("id"):
                    ids.append(str(msg["id"]))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    seen: set[str] = set()
    unique: list[str] = []
    for msg_id in ids:
        if msg_id not in seen:
            seen.add(msg_id)
            unique.append(msg_id)
    return unique, latest_history_id, False


def get_status(db: Session, user: User) -> GmailAccount | None:
    return db.execute(select(GmailAccount).where(GmailAccount.user_id == user.id)).scalar_one_or_none()


def _watch_label() -> str:
    labels = [s.strip() for s in settings.gmail_watch_label_ids.split(",") if s.strip()]
    return labels[0] if labels else "INBOX"


def start_watch(db: Session, account: GmailAccount) -> dict | None:
    if not settings.gmail_pubsub_topic:
        logger.warning("Gmail watch non demarre: GMAIL_PUBSUB_TOPIC manquant")
        account.last_error = "GMAIL_PUBSUB_TOPIC non configure"
        db.commit()
        return None
    body = {"topicName": settings.gmail_pubsub_topic, "labelIds": [_watch_label()]}
    response = _gmail_request(db, account, "POST", f"{GMAIL_API}/users/me/watch", json=body)
    if response.status_code != 200:
        raise GmailError(f"Activation du watch Gmail echouee ({response.status_code}): {response.text[:200]}")
    data = response.json()
    account.history_id = str(data.get("historyId") or account.history_id or "")
    exp_ms = data.get("expiration")
    if exp_ms:
        try:
            account.watch_expiration = datetime.fromtimestamp(int(exp_ms) / 1000, tz=timezone.utc)
        except (TypeError, ValueError, OSError):
            account.watch_expiration = None
    account.watch_label = _watch_label()
    account.last_error = ""
    account.last_sync_status = account.last_sync_status or "watch_active"
    db.commit()
    logger.info("Gmail watch actif user_id=%s exp=%s history_id=%s", account.user_id, account.watch_expiration, account.history_id)
    return data


def ensure_watch(db: Session, account: GmailAccount, force: bool = False) -> None:
    if not account.connected or not settings.gmail_pubsub_topic:
        return
    now = datetime.now(timezone.utc)
    renew_before = now + timedelta(minutes=max(10, settings.gmail_watch_renew_minutes))
    if not force and account.watch_expiration and account.watch_expiration > renew_before:
        return
    start_watch(db, account)


def connect_account(db: Session, user: User, tokens: dict) -> GmailAccount:
    # keep existing refresh_token if Google omitted it on re-consent
    account = db.execute(select(GmailAccount).where(GmailAccount.user_id == user.id)).scalar_one_or_none()
    if account is None:
        account = GmailAccount(user_id=user.id)
        db.add(account)
        db.flush()
    existing = _load_tokens(account)
    merged = dict(existing)
    merged.update({k: v for k, v in tokens.items() if v})
    if not merged.get("refresh_token") and existing.get("refresh_token"):
        merged["refresh_token"] = existing["refresh_token"]
    if merged.get("expires_in") and not merged.get("expires_at"):
        try:
            merged["expires_at"] = int(time.time()) + int(merged["expires_in"])
        except (TypeError, ValueError):
            pass
    _store_tokens(account, merged)
    account.connected = True
    account.last_error = ""
    account.last_sync_status = "connected"
    # need access token to read profile/watch
    db.commit()
    db.refresh(account)
    try:
        profile = get_gmail_profile(db, account)
        account.gmail_address = str(profile.get("emailAddress", account.gmail_address or ""))
        account.history_id = str(profile.get("historyId", account.history_id or ""))
        db.commit()
    except GmailError as exc:
        logger.warning("Profil Gmail indisponible apres connexion: %s", exc)
    # start watch (best-effort: if topic missing we keep account connected but report)
    try:
        ensure_watch(db, account, force=True)
    except GmailError as exc:
        account.last_error = str(exc)
        account.last_sync_status = "watch_error"
        db.commit()
        logger.warning("Watch Gmail non active: %s", exc)
    db.refresh(account)
    return account


def disconnect(db: Session, user: User) -> None:
    account = get_status(db, user)
    if not account:
        return
    # best-effort stop watch
    try:
        if account.connected:
            _gmail_request(db, account, "POST", f"{GMAIL_API}/users/me/stop")
    except Exception as exc:
        logger.info("Stop Gmail watch ignore: %s", exc)
    account.connected = False
    account.encrypted_tokens_ref = ""
    account.watch_expiration = None
    account.last_sync_status = "disconnected"
    account.last_error = ""
    db.commit()


def _mark_sync_error(account: GmailAccount, exc: Exception) -> None:
    account.last_error = str(exc)[:500]
    account.last_sync_status = "reconnect_required" if isinstance(exc, GmailReconnectRequired) else "error"
    account.last_sync_at = datetime.now(timezone.utc)


def sync_mailbox(db: Session, user: User, max_results: int = 50) -> dict:
    account = db.execute(
        select(GmailAccount).where(GmailAccount.user_id == user.id, GmailAccount.connected.is_(True))
    ).scalar_one_or_none()
    if account is None:
        raise GmailError("Aucun compte Gmail connecte")
    lock = _account_lock(user.id)
    if not lock.acquire(blocking=False):
        logger.info("Sync Gmail ignoree (deja en cours) user_id=%s", user.id)
        return {"synced": 0, "new_messages": 0, "skipped": True}
    try:
        # refresh account state inside lock
        db.refresh(account)
        created = 0
        processed = 0
        history_reset = False
        start_history_id = account.history_id
        ids: list[str] = []
        latest_history_id = None
        if start_history_id:
            ids, latest_history_id, history_reset = _history_ids(db, account, start_history_id)
            processed = len(ids)
        if not start_history_id or history_reset:
            ids = _list_recent_ids(db, account, max_results)
            processed = len(ids)
            # get current mailbox historyId for next incremental sync
            try:
                profile = get_gmail_profile(db, account)
                latest_history_id = str(profile.get("historyId") or latest_history_id or "")
                if profile.get("emailAddress"):
                    account.gmail_address = str(profile.get("emailAddress"))
            except GmailError as exc:
                logger.warning("Profil Gmail indisponible pendant sync: %s", exc)
        for gmail_id in ids:
            try:
                if _ingest_gmail_message(db, account, gmail_id):
                    created += 1
            except GmailError as exc:
                logger.warning("Message Gmail %s ignore: %s", gmail_id, exc)
            except Exception:
                logger.exception("Erreur ingestion message Gmail %s", gmail_id)
        if latest_history_id:
            account.history_id = str(latest_history_id)
        account.last_sync_at = datetime.now(timezone.utc)
        account.last_sync_status = "ok"
        account.last_error = ""
        db.commit()
        # keep watch alive (best-effort)
        try:
            ensure_watch(db, account)
        except Exception as exc:
            logger.warning("Renouvellement watch apres sync echoue: %s", exc)
        return {"synced": processed, "new_messages": created, "history_reset": history_reset}
    except Exception as exc:
        db.rollback()
        # reload account to persist error state
        account2 = db.execute(select(GmailAccount).where(GmailAccount.user_id == user.id)).scalar_one_or_none()
        if account2:
            _mark_sync_error(account2, exc)
            db.commit()
        if isinstance(exc, GmailReconnectRequired):
            raise
        if isinstance(exc, GmailError):
            raise
        logger.exception("Sync Gmail echouee")
        raise GmailError("Synchronisation Gmail echouee") from exc
    finally:
        lock.release()
def connect_account(db: Session, user: User, tokens: dict) -> GmailAccount:
    # keep existing refresh_token if Google omitted it on re-consent
    account = db.execute(select(GmailAccount).where(GmailAccount.user_id == user.id)).scalar_one_or_none()
    if account is None:
        account = GmailAccount(user_id=user.id)
        db.add(account)
        db.flush()
    existing = _load_tokens(account)
    merged = dict(existing)
    merged.update({k: v for k, v in tokens.items() if v})
    if not merged.get("refresh_token") and existing.get("refresh_token"):
        merged["refresh_token"] = existing["refresh_token"]
    if merged.get("expires_in") and not merged.get("expires_at"):
        try:
            merged["expires_at"] = int(time.time()) + int(merged["expires_in"])
        except (TypeError, ValueError):
            pass
    _store_tokens(account, merged)
    account.connected = True
    account.last_error = ""
    account.last_sync_status = "connected"
    db.commit()
    db.refresh(account)
    try:
        profile = get_gmail_profile(db, account)
        account.gmail_address = str(profile.get("emailAddress", account.gmail_address or ""))
        account.history_id = str(profile.get("historyId", account.history_id or ""))
        db.commit()
    except GmailError as exc:
        logger.warning("Profil Gmail indisponible apres connexion: %s", exc)
    try:
        ensure_watch(db, account, force=True)
    except GmailError as exc:
        account.last_error = str(exc)
        account.last_sync_status = "watch_error"
        db.commit()
        logger.warning("Watch Gmail non active: %s", exc)
    db.refresh(account)
    return account


def disconnect(db: Session, user: User) -> None:
    account = get_status(db, user)
    if not account:
        return
    try:
        if account.connected:
            _gmail_request(db, account, "POST", f"{GMAIL_API}/users/me/stop")
    except Exception as exc:
        logger.info("Stop Gmail watch ignore: %s", exc)
    account.connected = False
    account.encrypted_tokens_ref = ""
    account.watch_expiration = None
    account.last_sync_status = "disconnected"
    account.last_error = ""
    db.commit()


def _mark_sync_error(account: GmailAccount, exc: Exception) -> None:
    account.last_error = str(exc)[:500]
    account.last_sync_status = "reconnect_required" if isinstance(exc, GmailReconnectRequired) else "error"
    account.last_sync_at = datetime.now(timezone.utc)


def sync_mailbox(db: Session, user: User, max_results: int = 50) -> dict:
    account = db.execute(
        select(GmailAccount).where(GmailAccount.user_id == user.id, GmailAccount.connected.is_(True))
    ).scalar_one_or_none()
    if account is None:
        raise GmailError("Aucun compte Gmail connecte")
    lock = _account_lock(user.id)
    if not lock.acquire(blocking=False):
        logger.info("Sync Gmail ignoree (deja en cours) user_id=%s", user.id)
        return {"synced": 0, "new_messages": 0, "skipped": True}
    try:
        db.refresh(account)
        created = 0
        processed = 0
        history_reset = False
        start_history_id = account.history_id
        ids: list[str] = []
        latest_history_id = None
        if start_history_id:
            ids, latest_history_id, history_reset = _history_ids(db, account, start_history_id)
            processed = len(ids)
        if not start_history_id or history_reset:
            ids = _list_recent_ids(db, account, max_results)
            processed = len(ids)
            try:
                profile = get_gmail_profile(db, account)
                latest_history_id = str(profile.get("historyId") or latest_history_id or "")
                if profile.get("emailAddress"):
                    account.gmail_address = str(profile.get("emailAddress"))
            except GmailError as exc:
                logger.warning("Profil Gmail indisponible pendant sync: %s", exc)
        for gmail_id in ids:
            try:
                if _ingest_gmail_message(db, account, gmail_id):
                    created += 1
            except GmailError as exc:
                logger.warning("Message Gmail %s ignore: %s", gmail_id, exc)
            except Exception:
                logger.exception("Erreur ingestion message Gmail %s", gmail_id)
        if latest_history_id:
            account.history_id = str(latest_history_id)
        account.last_sync_at = datetime.now(timezone.utc)
        account.last_sync_status = "ok"
        account.last_error = ""
        db.commit()
        try:
            ensure_watch(db, account)
        except Exception as exc:
            logger.warning("Renouvellement watch apres sync echoue: %s", exc)
        return {"synced": processed, "new_messages": created, "history_reset": history_reset}
    except Exception as exc:
        db.rollback()
        account2 = db.execute(select(GmailAccount).where(GmailAccount.user_id == user.id)).scalar_one_or_none()
        if account2:
            _mark_sync_error(account2, exc)
            db.commit()
        if isinstance(exc, (GmailReconnectRequired, GmailError)):
            raise
        logger.exception("Sync Gmail echouee")
        raise GmailError("Synchronisation Gmail echouee") from exc
    finally:
        lock.release()


def sync_account_by_id(db: Session, account_id: int, max_results: int = 50) -> dict:
    account = db.get(GmailAccount, account_id)
    if account is None or not account.connected:
        return {"synced": 0, "new_messages": 0, "skipped": True}
    user = db.get(User, account.user_id)
    if user is None:
        return {"synced": 0, "new_messages": 0, "skipped": True}
    return sync_mailbox(db, user, max_results=max_results)


def sync_account_by_email(db: Session, email_address: str, history_id: str | None = None, max_results: int = 50) -> dict:
    if not email_address:
        return {"synced": 0, "new_messages": 0, "skipped": True}
    account = db.execute(
        select(GmailAccount).where(GmailAccount.connected.is_(True), GmailAccount.gmail_address == email_address.lower().strip())
    ).scalar_one_or_none()
    if account is None:
        logger.info("Notification Gmail ignoree: aucun compte pour %s", email_address)
        return {"synced": 0, "new_messages": 0, "skipped": True}
    return sync_account_by_id(db, account.id, max_results=max_results)


def renew_due_watches(db: Session) -> int:
    now = datetime.now(timezone.utc)
    renew_before = now + timedelta(minutes=max(10, settings.gmail_watch_renew_minutes))
    accounts = db.execute(select(GmailAccount).where(GmailAccount.connected.is_(True))).scalars().all()
    renewed = 0
    for account in accounts:
        if account.watch_expiration and account.watch_expiration > renew_before:
            continue
        try:
            start_watch(db, account)
            renewed += 1
        except GmailReconnectRequired as exc:
            _mark_sync_error(account, exc)
            db.commit()
        except Exception as exc:
            logger.warning("Renouvellement watch impossible user_id=%s: %s", account.user_id, exc)
            account.last_error = str(exc)[:500]
            db.commit()
    return renewed


def catchup_all_connected(db: Session, max_results: int = 25) -> dict:
    accounts = db.execute(select(GmailAccount).where(GmailAccount.connected.is_(True))).scalars().all()
    total_new = 0
    errors = 0
    for account in accounts:
        try:
            res = sync_account_by_id(db, account.id, max_results=max_results)
            total_new += int(res.get("new_messages", 0) or 0)
        except GmailReconnectRequired as exc:
            logger.warning("Catch-up Gmail reconnect requis user_id=%s: %s", account.user_id, exc)
            errors += 1
        except Exception as exc:
            logger.warning("Catch-up Gmail echoue user_id=%s: %s", account.user_id, exc)
            errors += 1
    return {"accounts": len(accounts), "new_messages": total_new, "errors": errors}


def _b64url_decode(data: str) -> bytes:
    pad = '=' * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def _get_google_certs() -> dict:
    now = int(time.time())
    if _certs_cache["keys"] and now < int(_certs_cache["exp"]):
        return _certs_cache["keys"]
    with httpx.Client(timeout=10) as client:
        resp = client.get(GOOGLE_CERTS_URL)
        resp.raise_for_status()
        keys = {k["kid"]: k for k in resp.json().get("keys", []) if k.get("kid")}
    _certs_cache["keys"] = keys
    _certs_cache["exp"] = now + 300
    return keys


def verify_pubsub_oidc(auth_header: str | None, audience: str | None) -> dict | None:
    if not auth_header or not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
        header = json.loads(_b64url_decode(header_b64))
        payload = json.loads(_b64url_decode(payload_b64))
        if header.get("alg") != "RS256" or not header.get("kid"):
            return None
        if audience and payload.get("aud") != audience:
            return None
        iss = payload.get("iss")
        if iss not in {"accounts.google.com", "https://accounts.google.com"}:
            return None
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        expected_sa = (settings.gmail_pubsub_oidc_service_account or "").strip()
        if expected_sa and payload.get("email") != expected_sa:
            return None
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers

        certs = _get_google_certs()
        jwk = certs.get(header["kid"])
        if not jwk:
            return None
        n = int.from_bytes(_b64url_decode(jwk["n"]), "big")
        e = int.from_bytes(_b64url_decode(jwk["e"]), "big")
        pub = RSAPublicNumbers(e, n).public_key()
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        signature = _b64url_decode(sig_b64)
        pub.verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
        return payload
    except Exception as exc:
        logger.warning("Verification OIDC Pub/Sub echouee: %s", exc)
        return None


def verify_pubsub_request(auth_header: str | None, token_param: str | None, audience: str | None) -> bool:
    if settings.gmail_pubsub_oidc_audience or (auth_header and auth_header.lower().startswith("bearer ")):
        claims = verify_pubsub_oidc(auth_header, audience or settings.gmail_pubsub_oidc_audience)
        if claims:
            return True
        if settings.gmail_pubsub_oidc_audience and not settings.gmail_pubsub_verification_token:
            return False
    expected = settings.gmail_pubsub_verification_token
    if expected and token_param and token_param == expected:
        return True
    if not settings.gmail_pubsub_oidc_audience and not expected:
        logger.warning("Webhook Gmail rejete: aucune verification Pub/Sub configuree")
        return False
    return False


def handle_pubsub_push(db: Session, payload: dict[str, Any], auth_header: str | None, token_param: str | None, audience: str | None) -> dict:
    if not verify_pubsub_request(auth_header, token_param, audience):
        raise GmailError("Authentification Pub/Sub invalide")

    message = payload.get("message", {}) or {}
    data = message.get("data")
    decoded: dict[str, Any] = {}
    if data:
        try:
            decoded = json.loads(base64.b64decode(str(data)).decode("utf-8"))
        except Exception:
            decoded = {}
    email_address = str(decoded.get("emailAddress") or "").strip().lower()
    history_id = str(decoded.get("historyId") or "") or None

    account = None
    if email_address:
        account = db.execute(
            select(GmailAccount).where(GmailAccount.connected.is_(True), GmailAccount.gmail_address == email_address)
        ).scalar_one_or_none()
    if account is None:
        connected = db.execute(select(GmailAccount).where(GmailAccount.connected.is_(True))).scalars().all()
        if len(connected) == 1:
            account = connected[0]
        else:
            logger.warning("Push Gmail sans compte correspondant: email=%s", email_address)
            return {"status": "ignored", "reason": "unknown_account", "email": email_address}

    result = sync_account_by_id(db, account.id, max_results=50)
    return {"status": "ok", "email": account.gmail_address, "history_id": history_id, **result}


# Label ids used by Gmail for the supported user-triggered actions.
_ACTION_LABELS = {
    "archive": {"add": [], "remove": ["INBOX"]},
    "spam": {"add": ["SPAM"], "remove": ["INBOX"]},
    "inbox": {"add": ["INBOX"], "remove": ["SPAM", "TRASH"]},
    "trash": {"add": ["TRASH"], "remove": ["INBOX"]},
}


def apply_gmail_action(db: Session, user: User, gmail_message_id: str, action: str) -> bool:
    """Explicit, user-triggered Gmail label modification. Never automatic."""
    if action not in _ACTION_LABELS or not gmail_message_id:
        return False
    account = get_status(db, user)
    if account is None or not account.connected:
        raise GmailError("Compte Gmail non connecte")
    labels = _ACTION_LABELS[action]
    response = _gmail_request(
        db,
        account,
        "POST",
        f"{GMAIL_API}/users/me/messages/{gmail_message_id}/modify",
        json={"addLabelIds": labels["add"], "removeLabelIds": labels["remove"]},
    )
    if response.status_code == 401:
        raise GmailReconnectRequired("Session Gmail expiree, reconnectez le compte")
    return response.status_code == 200

