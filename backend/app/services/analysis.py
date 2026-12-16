"""Core analysis orchestration: NLP classification + independent URL analysis.

A message verdict (SPAM/HAM) and a link verdict (PHISHING/LEGITIMATE/A_VERIFIER)
are always computed and stored independently, as required by the specification.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.ml.registry import get_nlp_model, get_url_model
from app.ml.text_signals import signals_with_labels
from app.ml.url_rules import analyze_url_rules, combine_risk
from app.models import (
    Classification,
    ExtractedLink,
    Message,
    Notification,
    URLPrediction,
)
from app.security import sha256_hex
from app.services.extraction import extract_urls

DISCLAIMER = (
    "Une classification LEGITIMATE indique l'absence de signal de phishing détecté, "
    "elle ne garantit pas que le lien est totalement sécurisé."
)


def analyze_url(url: str) -> dict:
    """Analyze a single URL with the URL ML model + complementary security rules."""
    model = get_url_model()
    rules = analyze_url_rules(url)
    label, confidence, probs = model.predict(url)
    risk_level = combine_risk(label, confidence, rules["rule_risk"], rules["blocked"])

    indicator_payload = [
        {"code": code, "label": label_text}
        for code, label_text in zip(rules["indicators"], rules["indicator_labels"])
    ]

    return {
        "url": url,
        "normalized_url": url if "://" in url else f"http://{url}",
        "normalized_domain": rules["registrable_domain"] or rules["hostname"],
        "url_label": label,
        "confidence_score": confidence,
        "risk_level": risk_level,
        "indicators": indicator_payload,
        "rules_indicators": indicator_payload,
        "model_name": model.name,
        "model_version": model.version,
        "mlflow_run_id": model.metadata.get("run_id", ""),
        "dataset_version": model.metadata.get("dataset_version", ""),
        "phishing_proba": probs.get("phishing_proba", 0.0),
        "disclaimer": DISCLAIMER,
    }


def _notify(db: Session, user_id: int, message: Message, text: str) -> None:
    db.add(Notification(user_id=user_id, message_id=message.id, notification_text=text))


def analyze_message(
    db: Session,
    *,
    user_id: int,
    source_type: str,
    content: str,
    sender: str = "",
    recipient: str = "",
    subject: str = "",
    external_id: str = "",
    received_at: datetime | None = None,
    import_id: int | None = None,
    gmail_message_id: str | None = None,
) -> Message:
    """Persist a message, classify it and analyze each URL it contains."""
    content_hash = sha256_hex(f"{source_type}:{(content or '').strip()}")
    received_at = received_at or datetime.now(timezone.utc)

    message = Message(
        user_id=user_id,
        source_type=source_type,
        external_id=external_id,
        sender=sender or "",
        recipient=recipient or "",
        subject=subject or "",
        content_hash=content_hash,
        content=content or "",
        received_at=received_at,
        import_id=import_id,
        gmail_message_id=gmail_message_id or None,
    )
    db.add(message)
    db.flush()

    # --- 1) NLP classification -------------------------------------------------
    nlp = get_nlp_model()
    scoring_text = f"{subject}\n{content}".strip() if subject else content
    prediction, confidence = nlp.predict(scoring_text)
    indicators = signals_with_labels(scoring_text)
    if confidence < 0.60:
        indicators.append({"code": "low_confidence", "label": "Confiance du modèle faible"})

    classification = Classification(
        message_id=message.id,
        prediction=prediction,
        confidence_score=confidence,
        indicators=indicators,
        model_name=nlp.name,
        model_version=nlp.version,
        mlflow_run_id=nlp.metadata.get("run_id", ""),
        dataset_version=nlp.metadata.get("dataset_version", ""),
    )
    db.add(classification)

    # --- 2) Independent URL analysis ------------------------------------------
    url_model = get_url_model()
    risky_link = False
    for item in extract_urls(f"{content}\n{subject}"):
        url = item["normalized"]
        result = analyze_url(url)
        link = ExtractedLink(
            message_id=message.id,
            original_url=item["original"],
            normalized_domain=result["normalized_domain"],
            risk_level=result["risk_level"],
            indicators=result["indicators"],
        )
        db.add(link)
        db.flush()
        db.add(
            URLPrediction(
                extracted_link_id=link.id,
                predicted_label=result["url_label"],
                confidence_score=result["confidence_score"],
                risk_level=result["risk_level"],
                model_name=url_model.name,
                model_version=url_model.version,
                mlflow_run_id=url_model.metadata.get("run_id", ""),
                dataset_version=url_model.metadata.get("dataset_version", ""),
                indicators=result["indicators"],
            )
        )
        if result["risk_level"] == "HIGH" or result["url_label"] == "PHISHING":
            risky_link = True

    # --- 3) Notifications (no message content, privacy-safe) -------------------
    if prediction == "SPAM":
        pct = int(round(confidence * 100))
        _notify(db, user_id, message, f"Message SPAM dǸtectǸ ({pct}% de confiance).")
    if risky_link:
        _notify(db, user_id, message, "Un lien potentiellement dangereux a ǸtǸ dǸtectǸ dans ce message.")

    return message



def message_list_item(message: Message) -> dict:
    classification = message.classification
    links = message.links or []
    risk_order = {"HIGH": 3, "MEDIUM": 2, "LOW": 1, "UNKNOWN": 0}
    max_risk = None
    if links:
        max_risk = max((link.risk_level for link in links), key=lambda r: risk_order.get(r, 0))
    preview = (message.content or "").strip().replace("\n", " ")
    if len(preview) > 140:
        preview = preview[:140] + "…"
    return {
        "id": message.id,
        "source_type": message.source_type,
        "sender": message.sender,
        "recipient": message.recipient,
        "subject": message.subject,
        "content_preview": preview,
        "received_at": message.received_at,
        "prediction": classification.prediction if classification else None,
        "confidence_score": classification.confidence_score if classification else None,
        "max_link_risk": max_risk,
        "links_count": len(links),
        "is_read": message.is_read,
        "import_id": message.import_id,
    }


def link_dict(link: ExtractedLink) -> dict:
    prediction = link.predictions[0] if link.predictions else None
    return {
        "id": link.id,
        "original_url": link.original_url,
        "normalized_domain": link.normalized_domain,
        "risk_level": link.risk_level,
        "indicators": link.indicators or [],
        "checked_at": link.checked_at,
        "prediction": (
            {
                "predicted_label": prediction.predicted_label,
                "confidence_score": prediction.confidence_score,
                "risk_level": prediction.risk_level,
                "model_name": prediction.model_name,
                "model_version": prediction.model_version,
                "indicators": prediction.indicators or [],
                "analyzed_at": prediction.analyzed_at,
            }
            if prediction
            else None
        ),
    }


def message_detail(message: Message) -> dict:
    classification = message.classification
    return {
        "id": message.id,
        "source_type": message.source_type,
        "external_id": message.external_id,
        "sender": message.sender,
        "recipient": message.recipient,
        "subject": message.subject,
        "content": message.content,
        "received_at": message.received_at,
        "is_read": message.is_read,
        "import_id": message.import_id,
        "gmail_message_id": message.gmail_message_id,
        "classification": (
            {
                "prediction": classification.prediction,
                "confidence_score": classification.confidence_score,
                "indicators": classification.indicators or [],
                "model_name": classification.model_name,
                "model_version": classification.model_version,
                "mlflow_run_id": classification.mlflow_run_id,
                "dataset_version": classification.dataset_version,
                "analyzed_at": classification.analyzed_at,
            }
            if classification
            else None
        ),
        "links": [link_dict(link) for link in (message.links or [])],
    }
