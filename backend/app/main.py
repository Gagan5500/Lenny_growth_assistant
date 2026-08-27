from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .logging_config import configure_logging, request_id_ctx, new_request_id, log_with_fields
from .db import init_db
from .rag.retriever import get_retriever
from .routers import health, sessions, chat, artifacts

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger("lenny_assistant")

app = FastAPI(
    title=settings.app_name,
    description="Grounded conversational assistant over Lenny's Podcast transcripts.",
    version="1.0.0",
)

origins = ["*"] if settings.cors_origins.strip() == "*" else [o.strip() for o in settings.cors_origins.split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = new_request_id()
    token = request_id_ctx.set(rid)
    start = time.time()
    try:
        response = await call_next(request)
    except Exception:
        log_with_fields(logger, logging.ERROR, "unhandled_exception", path=request.url.path)
        raise
    finally:
        request_id_ctx.reset(token)
    duration_ms = round((time.time() - start) * 1000, 1)
    log_with_fields(
        logger,
        logging.INFO,
        "request_handled",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=duration_ms,
    )
    response.headers["X-Request-ID"] = rid
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    rid = request_id_ctx.get()
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "detail": str(exc), "request_id": rid},
    )


@app.on_event("startup")
def on_startup():
    init_db()
    retriever = get_retriever()
    if retriever.is_loaded:
        logger.info("Retrieval index loaded: %d chunks", retriever.num_chunks)
    else:
        logger.warning(
            "Retrieval index not found at startup — grounded answers will be empty until "
            "`python -m app.rag.ingest` is run. See README."
        )


app.include_router(health.router)
app.include_router(sessions.router)
app.include_router(chat.router)
app.include_router(artifacts.router)


@app.get("/", tags=["root"])
def root():
    return {
        "name": settings.app_name,
        "docs": "/docs",
        "health": "/health",
    }
