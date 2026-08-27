from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..rag.retriever import get_retriever
from ..agent.llm_provider import get_provider
from ..schemas import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)):
    settings = get_settings()
    detail = {}

    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception as e:
        db_ok = False
        detail["database_error"] = str(e)

    retriever = get_retriever()
    index_loaded = retriever.is_loaded

    llm_reachable = False
    try:
        provider = get_provider(settings.llm_provider)
        llm_reachable = provider.health_check()
        if not llm_reachable:
            detail["llm_error"] = f"{settings.llm_provider} not reachable/configured"
    except Exception as e:
        detail["llm_error"] = str(e)

    status = "ok" if (db_ok and index_loaded) else "degraded"

    return HealthOut(
        status=status,
        database=db_ok,
        llm_provider=settings.llm_provider,
        llm_reachable=llm_reachable,
        index_loaded=index_loaded,
        chunks_indexed=retriever.num_chunks,
        detail=detail,
    )


@router.get("/health/live", tags=["health"])
def liveness():
    """Bare liveness probe — no dependency checks, for orchestrators/load balancers."""
    return {"status": "alive"}
