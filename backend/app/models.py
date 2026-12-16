"""ORM models mirroring section 8 of the specification."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    gmail_accounts: Mapped[list["GmailAccount"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    gateway_configs: Mapped[list["SMSGatewayConfig"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    messages: Mapped[list["Message"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class GmailAccount(Base):
    __tablename__ = "gmail_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    gmail_address: Mapped[str] = mapped_column(String(255), default="")
    encrypted_tokens_ref: Mapped[str] = mapped_column(Text, default="")  # Fernet-encrypted JSON
    history_id: Mapped[str] = mapped_column(String(255), default="")
    watch_expiration: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    connected: Mapped[bool] = mapped_column(Boolean, default=False)
    watch_label: Mapped[str] = mapped_column(String(64), default="INBOX")
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str] = mapped_column(String(50), default="never")
    last_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped["User"] = relationship(back_populates="gmail_accounts")


class SMSGatewayConfig(Base):
    __tablename__ = "sms_gateway_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(100), default="mock-gateway")
    gateway_number: Mapped[str] = mapped_column(String(50), default="")
    provider_account_ref: Mapped[str] = mapped_column(String(255), default="")
    webhook_status: Mapped[str] = mapped_column(String(50), default="pending")
    secret_ref: Mapped[str] = mapped_column(Text, default="")  # Fernet-encrypted webhook secret
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped["User"] = relationship(back_populates="gateway_configs")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(10), index=True, nullable=False)  # EMAIL | SMS
    external_id: Mapped[str] = mapped_column(String(255), index=True, default="")
    sender: Mapped[str] = mapped_column(String(255), default="")
    recipient: Mapped[str] = mapped_column(String(255), default="")
    subject: Mapped[str] = mapped_column(String(512), default="")
    content_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, default="")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    import_id: Mapped[int | None] = mapped_column(ForeignKey("imports.id"), nullable=True, index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    gmail_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped["User"] = relationship(back_populates="messages")
    classification: Mapped["Classification | None"] = relationship(
        back_populates="message", cascade="all, delete-orphan", uselist=False
    )
    links: Mapped[list["ExtractedLink"]] = relationship(back_populates="message", cascade="all, delete-orphan")


class ImportJob(Base):
    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), default="")
    format: Mapped[str] = mapped_column(String(10), default="csv")
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|running|completed|failed
    total_lines: Mapped[int] = mapped_column(Integer, default=0)
    valid_lines: Mapped[int] = mapped_column(Integer, default=0)
    rejected_lines: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    report: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Classification(Base):
    __tablename__ = "classifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"), index=True, nullable=False)
    prediction: Mapped[str] = mapped_column(String(10), nullable=False)  # SPAM | HAM
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0)
    indicators: Mapped[list] = mapped_column(JSON, default=list)
    model_name: Mapped[str] = mapped_column(String(100), default="")
    model_version: Mapped[str] = mapped_column(String(50), default="")
    mlflow_run_id: Mapped[str] = mapped_column(String(100), default="")
    dataset_version: Mapped[str] = mapped_column(String(100), default="")
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    message: Mapped["Message"] = relationship(back_populates="classification")


class ExtractedLink(Base):
    __tablename__ = "extracted_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"), index=True, nullable=False)
    original_url: Mapped[str] = mapped_column(Text, default="")
    normalized_domain: Mapped[str] = mapped_column(String(255), default="")
    risk_level: Mapped[str] = mapped_column(String(20), default="UNKNOWN")  # LOW|MEDIUM|HIGH
    indicators: Mapped[list] = mapped_column(JSON, default=list)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    message: Mapped["Message"] = relationship(back_populates="links")
    predictions: Mapped[list["URLPrediction"]] = relationship(back_populates="link", cascade="all, delete-orphan")


class URLPrediction(Base):
    __tablename__ = "url_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    extracted_link_id: Mapped[int] = mapped_column(ForeignKey("extracted_links.id"), index=True, nullable=False)
    predicted_label: Mapped[str] = mapped_column(String(20), nullable=False)  # PHISHING|LEGITIMATE|A_VERIFIER
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0)
    risk_level: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    model_name: Mapped[str] = mapped_column(String(100), default="")
    model_version: Mapped[str] = mapped_column(String(50), default="")
    mlflow_run_id: Mapped[str] = mapped_column(String(100), default="")
    dataset_version: Mapped[str] = mapped_column(String(100), default="")
    indicators: Mapped[list] = mapped_column(JSON, default=list)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    link: Mapped["ExtractedLink"] = relationship(back_populates="predictions")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id"), nullable=True)
    notification_text: Mapped[str] = mapped_column(String(512), default="")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
