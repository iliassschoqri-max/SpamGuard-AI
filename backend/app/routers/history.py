"""Unified history (Email + SMS) endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbSession
from app.models import Classification, ExtractedLink, Message
from app.schemas import MessageListItem, MessageListResponse
from app.services.analysis import message_list_item

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=MessageListResponse)
def history(
    current_user: CurrentUser,
    db: DbSession,
    source_type: str | None = Query(default=None, pattern="^(EMAIL|SMS)$"),
    label: str | None = Query(default=None, pattern="^(SPAM|HAM)$"),
    search: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> MessageListResponse:
    stmt = select(Message).where(Message.user_id == current_user.id)
    if source_type:
        stmt = stmt.where(Message.source_type == source_type)
    if label:
        stmt = stmt.where(Message.classification.has(Classification.prediction == label))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(Message.content.ilike(pattern), Message.sender.ilike(pattern), Message.subject.ilike(pattern))
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    messages = db.execute(
        stmt.options(
            selectinload(Message.classification),
            selectinload(Message.links).selectinload(ExtractedLink.predictions),
        )
        .order_by(Message.received_at.desc(), Message.id.desc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()

    return MessageListResponse(total=total, items=[MessageListItem(**message_list_item(m)) for m in messages])
