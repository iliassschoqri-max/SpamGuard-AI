"""File import (CSV / JSON / TXT): validation, de-duplication and batch analysis."""
from __future__ import annotations

import csv
import io
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import ImportJob, Message
from app.security import sha256_hex
from app.services.analysis import analyze_message

logger = logging.getLogger("spamguard.imports")

ALLOWED_EXTENSIONS = {".csv", ".json", ".txt"}
CONTENT_KEYS = {"content", "message", "text", "body", "sms", "email", "contenu", "message_text"}
SENDER_KEYS = {"sender", "from", "expediteur", "expéditeur", "source", "numero"}
SUBJECT_KEYS = {"subject", "sujet", "objet"}
DATE_KEYS = {"received_at", "date", "timestamp", "date_reception", "received"}
CHANNEL_KEYS = {"source_type", "channel", "canal", "type"}
MAX_REPORT_ENTRIES = 200


class ImportValidationError(ValueError):
    pass


def _norm_channel(value: str | None, fallback: str) -> str:
    if value:
        upper = str(value).strip().upper()
        if upper in {"EMAIL", "SMS"}:
            return upper
    return fallback if fallback in {"EMAIL", "SMS"} else "SMS"


def _parse_date(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d/%m/%Y %H:%M"):
            try:
                return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
    return datetime.now(timezone.utc)


def _pick(mapping: dict, keys: set[str]) -> str | None:
    for key, value in mapping.items():
        if str(key).strip().lower() in keys and value not in (None, ""):
            return str(value)
    return None


def _records_from_csv(text: str) -> tuple[list[dict], list[dict]]:
    records: list[dict] = []
    rejected: list[dict] = []
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return records, rejected

    header = [h.strip().lower() for h in rows[0]]
    has_header = any(h in CONTENT_KEYS for h in header)
    data_rows = rows[1:] if has_header else rows

    for index, row in enumerate(data_rows, start=2 if has_header else 1):
        if not row or all(not str(cell).strip() for cell in row):
            rejected.append({"line": index, "reason": "ligne vide"})
            continue
        if has_header:
            mapping = {header[i]: (row[i] if i < len(row) else "") for i in range(len(header))}
        else:
            mapping = {"content": row[0] if row else ""}
        content = _pick(mapping, CONTENT_KEYS)
        if not content or not content.strip():
            rejected.append({"line": index, "reason": "texte du message manquant"})
            continue
        records.append(
            {
                "line": index,
                "content": content,
                "sender": _pick(mapping, SENDER_KEYS) or "",
                "subject": _pick(mapping, SUBJECT_KEYS) or "",
                "received_at": _pick(mapping, DATE_KEYS),
                "channel": _pick(mapping, CHANNEL_KEYS),
            }
        )
    return records, rejected


def _records_from_json(text: str) -> tuple[list[dict], list[dict]]:
    records: list[dict] = []
    rejected: list[dict] = []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ImportValidationError(f"JSON invalide : {exc.msg}") from exc

    if isinstance(payload, dict):
        payload = payload.get("messages", [])
    if not isinstance(payload, list):
        raise ImportValidationError("Le JSON doit contenir un tableau d'objets")

    for index, item in enumerate(payload, start=1):
        if not isinstance(item, dict):
            rejected.append({"line": index, "reason": "objet JSON invalide"})
            continue
        content = _pick(item, CONTENT_KEYS)
        if not content or not content.strip():
            rejected.append({"line": index, "reason": "texte du message manquant"})
            continue
        records.append(
            {
                "line": index,
                "content": content,
                "sender": _pick(item, SENDER_KEYS) or "",
                "subject": _pick(item, SUBJECT_KEYS) or "",
                "received_at": _pick(item, DATE_KEYS),
                "channel": _pick(item, CHANNEL_KEYS),
            }
        )
    return records, rejected


def _records_from_txt(text: str) -> tuple[list[dict], list[dict]]:
    records: list[dict] = []
    rejected: list[dict] = []
    for index, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            rejected.append({"line": index, "reason": "ligne vide"})
            continue
        records.append(
            {
                "line": index,
                "content": line,
                "sender": "",
                "subject": "",
                "received_at": None,
                "channel": None,
            }
        )
    return records, rejected


def validate_and_parse(
    filename: str, data: bytes, channel: str
) -> tuple[str, list[dict], list[dict]]:
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ImportValidationError("Extension non supportée (CSV, JSON ou TXT attendu)")

    if len(data) > settings.max_import_size_mb * 1024 * 1024:
        raise ImportValidationError(
            f"Fichier trop volumineux (max {settings.max_import_size_mb} Mo)"
        )

    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportValidationError("Encodage non UTF-8 détecté") from exc

    fmt = extension.lstrip(".")
    if fmt == "csv":
        records, rejected = _records_from_csv(text)
    elif fmt == "json":
        records, rejected = _records_from_json(text)
    else:
        records, rejected = _records_from_txt(text)

    if len(records) + len(rejected) > settings.max_import_rows:
        raise ImportValidationError(
            f"Nombre de lignes trop élevé (max {settings.max_import_rows})"
        )

    # Normalize channel per record.
    for record in records:
        record["channel"] = _norm_channel(record.get("channel"), channel)

    return fmt, records, rejected[:MAX_REPORT_ENTRIES]


def create_import(
    db: Session, *, user_id: int, filename: str, data: bytes, channel: str
) -> tuple[ImportJob, list[dict]]:
    fmt, records, rejected = validate_and_parse(filename, data, channel)
    job = ImportJob(
        user_id=user_id,
        filename=Path(filename).name,
        format=fmt,
        status="pending",
        total_lines=len(records) + len(rejected),
        valid_lines=0,
        rejected_lines=len(rejected),
        duplicates=0,
        report=list(rejected),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job, records


def process_import_job(import_id: int, records: list[dict]) -> None:
    """Background worker: analyze each valid record and update progress."""
    db = SessionLocal()
    try:
        job = db.get(ImportJob, import_id)
        if job is None:
            return
        job.status = "running"
        db.commit()

        seen_hashes: set[str] = set()
        duplicates = 0
        valid = 0
        report = list(job.report or [])

        for record in records:
            source_type = record["channel"]
            content = record["content"]
            content_hash = sha256_hex(f"{source_type}:{content.strip()}")

            duplicate = content_hash in seen_hashes
            if not duplicate:
                exists = db.execute(
                    select(Message.id).where(
                        Message.user_id == job.user_id,
                        Message.content_hash == content_hash,
                    )
                ).first()
                duplicate = exists is not None

            if duplicate:
                duplicates += 1
                if len(report) < MAX_REPORT_ENTRIES:
                    report.append({"line": record["line"], "reason": "doublon ignoré"})
                continue

            seen_hashes.add(content_hash)
            analyze_message(
                db,
                user_id=job.user_id,
                source_type=source_type,
                content=content,
                sender=record.get("sender", ""),
                subject=record.get("subject", ""),
                received_at=_parse_date(record.get("received_at")),
                import_id=job.id,
            )
            valid += 1
            job.valid_lines = valid
            job.duplicates = duplicates
            job.report = report
            db.commit()

        job.status = "completed"
        job.valid_lines = valid
        job.duplicates = duplicates
        job.report = report
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:  # pragma: no cover - defensive
        logger.exception("Import job %s failed", import_id)
        job = db.get(ImportJob, import_id)
        if job is not None:
            job.status = "failed"
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()
