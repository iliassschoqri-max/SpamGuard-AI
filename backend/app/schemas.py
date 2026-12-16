"""Pydantic request/response schemas (API contract)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SourceType = Literal["EMAIL", "SMS"]
URLLabel = Literal["PHISHING", "LEGITIMATE", "A_VERIFIER"]
RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "UNKNOWN"]


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #
class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=255)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or "." not in value.split("@")[-1]:
            raise ValueError("Adresse email invalide")
        return value


class UserLogin(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --------------------------------------------------------------------------- #
# Classification / links
# --------------------------------------------------------------------------- #
class ClassificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    prediction: str
    confidence_score: float
    indicators: list[Any] = []
    model_name: str = ""
    model_version: str = ""
    mlflow_run_id: str = ""
    dataset_version: str = ""
    analyzed_at: datetime | None = None


class URLPredictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    predicted_label: str
    confidence_score: float
    risk_level: str
    model_name: str = ""
    model_version: str = ""
    indicators: list[Any] = []
    analyzed_at: datetime | None = None


class LinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    original_url: str
    normalized_domain: str
    risk_level: str
    indicators: list[Any] = []
    checked_at: datetime | None = None
    prediction: URLPredictionOut | None = None


class MessageListItem(BaseModel):
    id: int
    source_type: str
    sender: str
    recipient: str
    subject: str
    content_preview: str
    received_at: datetime
    prediction: str | None = None
    confidence_score: float | None = None
    max_link_risk: str | None = None
    links_count: int = 0
    is_read: bool = False
    import_id: int | None = None


class MessageDetail(BaseModel):
    id: int
    source_type: str
    external_id: str
    sender: str
    recipient: str
    subject: str
    content: str
    received_at: datetime
    is_read: bool
    import_id: int | None = None
    gmail_message_id: str | None = None
    classification: ClassificationOut | None = None
    links: list[LinkOut] = []


class MessageListResponse(BaseModel):
    total: int
    items: list[MessageListItem]


class ClassifyRequest(BaseModel):
    content: str = Field(min_length=1, max_length=50_000)
    source_type: SourceType = "SMS"
    sender: str = ""
    subject: str = ""
    recipient: str = ""


class LinkAnalyzeRequest(BaseModel):
    url: str = Field(min_length=1, max_length=4096)


class LinkAnalysisResult(BaseModel):
    url: str
    normalized_url: str
    normalized_domain: str
    url_label: str
    confidence_score: float
    risk_level: str
    indicators: list[Any] = []
    rules_indicators: list[Any] = []
    phishing_proba: float = 0.0
    model_name: str = ""
    model_version: str = ""
    mlflow_run_id: str = ""
    dataset_version: str = ""
    disclaimer: str = (
        "Une classification LEGITIMATE indique l'absence de signal de phishing détecté, "
        "elle ne garantit pas que le lien est totalement sécurisé."
    )


class UnifiedAnalysisResponse(BaseModel):
    message_id: int
    source_type: str
    classification: ClassificationOut
    links: list[LinkOut] = []
    analyzed_at: datetime


# --------------------------------------------------------------------------- #
# Import
# --------------------------------------------------------------------------- #
class ImportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    filename: str
    format: str
    status: str
    total_lines: int
    valid_lines: int
    rejected_lines: int
    duplicates: int
    report: list[Any] = []
    created_at: datetime
    completed_at: datetime | None = None


# --------------------------------------------------------------------------- #
# SMS Gateway
# --------------------------------------------------------------------------- #
class GatewayConfigIn(BaseModel):
    provider: str = Field(default="mock-gateway", max_length=100)
    gateway_number: str = Field(min_length=3, max_length=50)
    provider_account_ref: str = ""
    webhook_secret: str = Field(default="", max_length=255)


class GatewayConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    provider: str
    gateway_number: str
    provider_account_ref: str
    webhook_status: str
    active: bool
    created_at: datetime


class GatewayStatus(BaseModel):
    configured: bool
    active: bool
    provider: str = ""
    gateway_number: str = ""
    webhook_url: str = ""
    webhook_status: str = "not_configured"


class SmsSimulateIn(BaseModel):
    sender: str = Field(default="+212600000000", max_length=50)
    content: str = Field(min_length=1, max_length=5000)


# --------------------------------------------------------------------------- #
# Gmail
# --------------------------------------------------------------------------- #
class GmailStatus(BaseModel):
    configured: bool
    connected: bool
    gmail_address: str = ""
    watch_expiration: datetime | None = None
    authorization_url: str | None = None
    last_sync_at: datetime | None = None
    last_sync_status: str = "never"
    last_error: str = ""
    watch_active: bool = False


class GmailSyncResult(BaseModel):
    synced: int
    new_messages: int


# --------------------------------------------------------------------------- #
# Notifications / model / stats
# --------------------------------------------------------------------------- #
class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    message_id: int | None = None
    notification_text: str
    is_read: bool
    created_at: datetime


class ModelInfo(BaseModel):
    name: str
    version: str
    stage: str = "champion"
    run_id: str = ""
    dataset_version: str = ""
    metrics: dict[str, Any] = {}


class CurrentModelsResponse(BaseModel):
    nlp: ModelInfo
    url: ModelInfo


class ActionRequest(BaseModel):
    action: Literal["archive", "spam", "inbox", "read", "unread", "trash"]


