"""SpamGuard AI - FastAPI application entry point."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import SessionLocal, init_db
from app.ml.registry import model_info
from app.routers import (
    auth,
    gmail,
    history,
    links,
    messages,
    model,
    notifications,
    sms_gateway,
    statistics,
)
from app.services import gmail as gmail_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("spamguard")


async def _gmail_scheduler(stop_event: asyncio.Event) -> None:
    # small startup delay to avoid competing with app startup
    await asyncio.sleep(5)
    while not stop_event.is_set():
        try:
            db = SessionLocal()
            try:
                renewed = gmail_service.renew_due_watches(db)
                result = gmail_service.catchup_all_connected(db, max_results=25)
                if renewed or result.get("new_messages"):
                    logger.info("Gmail scheduler: renewed=%s new_messages=%s", renewed, result.get("new_messages"))
            finally:
                db.close()
        except Exception:
            logger.exception("Erreur scheduler Gmail")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=max(30, settings.gmail_sync_interval_seconds))
        except asyncio.TimeoutError:
            continue


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    info = model_info()
    logger.info(
        "Modeles charges - NLP %s v%s | URL %s v%s",
        info["nlp"]["name"], info["nlp"]["version"],
        info["url"]["name"], info["url"]["version"],
    )
    stop_event = asyncio.Event()
    task = asyncio.create_task(_gmail_scheduler(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title=f"{settings.app_name} API",
    version=settings.app_version,
    description=(
        "Plateforme intelligente de detection des spams, SMS/emails suspects et analyse "
        "des liens par Machine Learning (NLP + modele URL independant)."
    ),
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _ensure_utf8_charset(request, call_next):
    response = await call_next(request)
    content_type = response.headers.get("content-type", "")
    if content_type.startswith("application/json") and "charset=" not in content_type.lower():
        response.headers["content-type"] = "application/json; charset=utf-8"
    return response


for router in (
    auth.router,
    gmail.router,
    sms_gateway.router,
    messages.router,
    links.router,
    history.router,
    statistics.router,
    model.router,
    notifications.router,
):
    app.include_router(router, prefix=settings.api_prefix)


@app.get("/", tags=["meta"])
def root() -> dict:
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "docs": "/api/docs",
        "status": "running",
    }


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "version": settings.app_version}
