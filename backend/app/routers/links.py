"""Standalone URL analysis endpoint (independent from the message classifier)."""
from __future__ import annotations

from fastapi import APIRouter

from app.schemas import LinkAnalyzeRequest, LinkAnalysisResult
from app.services.analysis import analyze_url

router = APIRouter(prefix="/links", tags=["links"])


@router.post("/analyze", response_model=LinkAnalysisResult)
def analyze_link(payload: LinkAnalyzeRequest) -> LinkAnalysisResult:
    result = analyze_url(payload.url.strip())
    return LinkAnalysisResult(**result)
