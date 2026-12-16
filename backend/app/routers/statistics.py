"""Dashboard statistics (separate Email/SMS, NLP verdicts and URL verdicts)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbSession
from app.ml.registry import model_info
from app.models import (
    Classification,
    ExtractedLink,
    Message,
    Notification,
    URLPrediction,
)
from app.services.analysis import message_list_item

router = APIRouter(prefix="/statistics", tags=["statistics"])


@router.get("")
def statistics(current_user: CurrentUser, db: DbSession) -> dict:
    user_id = current_user.id

    channel_totals = dict(
        db.execute(
            select(Message.source_type, func.count())
            .where(Message.user_id == user_id)
            .group_by(Message.source_type)
        ).all()
    )
    email_total = int(channel_totals.get("EMAIL", 0))
    sms_total = int(channel_totals.get("SMS", 0))

    class_rows = db.execute(
        select(Message.source_type, Classification.prediction, func.count())
        .join(Classification, Classification.message_id == Message.id)
        .where(Message.user_id == user_id)
        .group_by(Message.source_type, Classification.prediction)
    ).all()
    by_channel = {
        "EMAIL": {"total": email_total, "spam": 0, "ham": 0},
        "SMS": {"total": sms_total, "spam": 0, "ham": 0},
    }
    for channel, prediction, count in class_rows:
        if channel in by_channel and prediction in {"SPAM", "HAM"}:
            by_channel[channel][prediction.lower()] = int(count)

    link_rows = db.execute(
        select(URLPrediction.predicted_label, func.count())
        .join(ExtractedLink, URLPrediction.extracted_link_id == ExtractedLink.id)
        .join(Message, ExtractedLink.message_id == Message.id)
        .where(Message.user_id == user_id)
        .group_by(URLPrediction.predicted_label)
    ).all()
    by_label = {"PHISHING": 0, "LEGITIMATE": 0, "A_VERIFIER": 0}
    for label, count in link_rows:
        if label in by_label:
            by_label[label] = int(count)

    risk_rows = db.execute(
        select(URLPrediction.risk_level, func.count())
        .join(ExtractedLink, URLPrediction.extracted_link_id == ExtractedLink.id)
        .join(Message, ExtractedLink.message_id == Message.id)
        .where(Message.user_id == user_id)
        .group_by(URLPrediction.risk_level)
    ).all()
    by_risk = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "UNKNOWN": 0}
    for risk_level, count in risk_rows:
        if risk_level in by_risk:
            by_risk[risk_level] = int(count)

    total_links = sum(by_label.values())
    unread_alerts = db.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.user_id == user_id, Notification.is_read.is_(False)
        )
    ) or 0
    recent_notifications = db.execute(
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc())
        .limit(5)
    ).scalars().all()

    recent_messages = db.execute(
        select(Message)
        .where(Message.user_id == user_id)
        .options(
            selectinload(Message.classification),
            selectinload(Message.links).selectinload(ExtractedLink.predictions),
        )
        .order_by(Message.received_at.desc(), Message.id.desc())
        .limit(5)
    ).scalars().all()

    # 7-day trend (computed in Python to stay database-agnostic).
    start = datetime.now(timezone.utc) - timedelta(days=6)
    trend_rows = db.execute(
        select(Message.received_at, Classification.prediction)
        .outerjoin(Classification, Classification.message_id == Message.id)
        .where(Message.user_id == user_id)
        .order_by(Message.received_at.desc())
        .limit(1000)
    ).all()
    buckets = {
        (start + timedelta(days=i)).date().isoformat(): {"spam": 0, "ham": 0}
        for i in range(7)
    }
    for received_at, prediction in trend_rows:
        if received_at is None:
            continue
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=timezone.utc)
        key = received_at.date().isoformat()
        if key in buckets:
            if prediction == "SPAM":
                buckets[key]["spam"] += 1
            elif prediction == "HAM":
                buckets[key]["ham"] += 1
    trend = [{"date": day, **values} for day, values in sorted(buckets.items())]

    return {
        "totals": {
            "email": email_total,
            "sms": sms_total,
            "messages": email_total + sms_total,
            "links": total_links,
        },
        "by_channel": by_channel,
        "classifications": {
            "spam": by_channel["EMAIL"]["spam"] + by_channel["SMS"]["spam"],
            "ham": by_channel["EMAIL"]["ham"] + by_channel["SMS"]["ham"],
        },
        "links": {
            "total": total_links,
            "by_label": by_label,
            "by_risk": by_risk,
        },
        "alerts": {
            "unread": int(unread_alerts),
            "recent": [
                {
                    "id": n.id,
                    "message_id": n.message_id,
                    "notification_text": n.notification_text,
                    "is_read": n.is_read,
                    "created_at": n.created_at,
                }
                for n in recent_notifications
            ],
        },
        "recent_messages": [message_list_item(m) for m in recent_messages],
        "trend": trend,
        "models": model_info(),
    }
