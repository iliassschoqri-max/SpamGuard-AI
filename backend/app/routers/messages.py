"""Message classification, listing, detail, actions and file import endpoints."""
from __future__ import annotations

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbSession
from app.models import Classification, ExtractedLink, ImportJob, Message
from app.schemas import (
    ActionRequest,
    ClassifyRequest,
    ImportOut,
    MessageDetail,
    MessageListItem,
    MessageListResponse,
    UnifiedAnalysisResponse,
)
from app.services import gmail as gmail_service
from app.services.analysis import analyze_message, message_detail, message_list_item
from app.services.imports import (
    ImportValidationError,
    create_import,
    process_import_job,
)

router = APIRouter(prefix="/messages", tags=["messages"])


def _load_options():
    return (
        selectinload(Message.classification),
        selectinload(Message.links).selectinload(ExtractedLink.predictions),
    )


@router.post("/classify", response_model=UnifiedAnalysisResponse)
def classify(payload: ClassifyRequest, current_user: CurrentUser, db: DbSession) -> dict:
    message = analyze_message(
        db,
        user_id=current_user.id,
        source_type=payload.source_type,
        content=payload.content,
        sender=payload.sender,
        subject=payload.subject,
        recipient=payload.recipient,
    )
    db.commit()
    db.refresh(message)
    detail = message_detail(message)
    return {
        "message_id": message.id,
        "source_type": message.source_type,
        "classification": detail["classification"],
        "links": detail["links"],
        "analyzed_at": detail["classification"]["analyzed_at"],
    }


@router.post("/import", response_model=ImportOut, status_code=202)
async def import_messages(
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
    db: DbSession,
    file: UploadFile = File(...),
    channel: str = Form("SMS"),
) -> ImportOut:
    data = await file.read()
    try:
        job, records = create_import(
            db,
            user_id=current_user.id,
            filename=file.filename or "import.csv",
            data=data,
            channel=channel.upper(),
        )
    except ImportValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    background_tasks.add_task(process_import_job, job.id, records)
    return ImportOut.model_validate(job)


@router.get("/imports", response_model=list[ImportOut])
def list_imports(current_user: CurrentUser, db: DbSession, limit: int = 50) -> list[ImportOut]:
    jobs = db.execute(
        select(ImportJob)
        .where(ImportJob.user_id == current_user.id)
        .order_by(ImportJob.created_at.desc())
        .limit(max(1, min(limit, 100)))
    ).scalars().all()
    return [ImportOut.model_validate(job) for job in jobs]


@router.get("/import/{import_id}", response_model=ImportOut)
def get_import(import_id: int, current_user: CurrentUser, db: DbSession) -> ImportOut:
    job = db.get(ImportJob, import_id)
    if job is None or job.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Import introuvable")
    return ImportOut.model_validate(job)


@router.get("", response_model=MessageListResponse)
def list_messages(
    current_user: CurrentUser,
    db: DbSession,
    source_type: str | None = Query(default=None, pattern="^(EMAIL|SMS)$"),
    label: str | None = Query(default=None, pattern="^(SPAM|HAM)$"),
    search: str | None = None,
    risk: str | None = Query(default=None, pattern="^(LOW|MEDIUM|HIGH)$"),
    import_id: int | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> MessageListResponse:
    stmt = select(Message).where(Message.user_id == current_user.id)
    if source_type:
        stmt = stmt.where(Message.source_type == source_type)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Message.content.ilike(pattern),
                Message.sender.ilike(pattern),
                Message.subject.ilike(pattern),
            )
        )
    if label:
        stmt = stmt.where(Message.classification.has(Classification.prediction == label))
    if risk:
        stmt = stmt.where(Message.links.any(ExtractedLink.risk_level == risk))
    if import_id is not None:
        stmt = stmt.where(Message.import_id == import_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    messages = db.execute(
        stmt.options(*_load_options())
        .order_by(Message.received_at.desc(), Message.id.desc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()

    return MessageListResponse(
        total=total,
        items=[MessageListItem(**message_list_item(m)) for m in messages],
    )


@router.get("/{message_id}", response_model=MessageDetail)
def get_message(message_id: int, current_user: CurrentUser, db: DbSession) -> MessageDetail:
    message = db.execute(
        select(Message)
        .where(Message.id == message_id, Message.user_id == current_user.id)
        .options(*_load_options())
    ).scalar_one_or_none()
    if message is None:
        raise HTTPException(status_code=404, detail="Message introuvable")
    return MessageDetail(**message_detail(message))


@router.post("/{message_id}/actions")
def message_action(
    message_id: int, payload: ActionRequest, current_user: CurrentUser, db: DbSession
) -> dict:
    message = db.get(Message, message_id)
    if message is None or message.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Message introuvable")

    if message.source_type == "SMS":
        if payload.action in {"read", "unread"}:
            message.is_read = payload.action == "read"
            db.commit()
            return {"ok": True, "apply": "local"}
        raise HTTPException(status_code=400, detail="Les SMS ne peuvent pas être déplacés ou supprimés")

    if payload.action in {"read", "unread"}:
        message.is_read = payload.action == "read"
        db.commit()
        return {"ok": True, "apply": "local"}

    try:
        applied = gmail_service.apply_gmail_action(
            db, current_user, message.gmail_message_id, payload.action
        )
    except gmail_service.GmailError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "apply": "gmail", "gmail_applied": applied}
