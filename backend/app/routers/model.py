"""Expose the active champion models and allow a manual reload after training."""
from __future__ import annotations

from fastapi import APIRouter

from app.deps import CurrentUser
from app.ml.registry import model_info, reload_models
from app.schemas import CurrentModelsResponse, ModelInfo

router = APIRouter(prefix="/model", tags=["model"])


@router.get("/current", response_model=CurrentModelsResponse)
def current_models() -> CurrentModelsResponse:
    info = model_info()
    return CurrentModelsResponse(nlp=ModelInfo(**info["nlp"]), url=ModelInfo(**info["url"]))


@router.post("/reload")
def reload_champions(current_user: CurrentUser) -> dict:
    reload_models()
    return {"ok": True, "models": model_info()}
