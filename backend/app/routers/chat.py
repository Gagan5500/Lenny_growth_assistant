from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from .. import models
from ..schemas import ChatRequest, ChatResponse, SourceRef
from ..agent.orchestrator import run
from ..agent.llm_provider import ProviderError

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)

MAX_HISTORY_MESSAGES = 12


@router.post("", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Session = Depends(get_db)):
    session = db.get(models.ChatSession, payload.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found. Create one via POST /sessions first.")

    # Persist the user's message first so it isn't lost if generation fails.
    user_msg = models.Message(session_id=session.id, role="user", content=payload.message)
    db.add(user_msg)
    db.commit()

    history_rows = (
        db.query(models.Message)
        .filter(models.Message.session_id == session.id)
        .order_by(models.Message.created_at.asc())
        .limit(MAX_HISTORY_MESSAGES)
        .all()
    )
    history = [
        {"role": "user" if m.role == "user" else "assistant", "content": m.content}
        for m in history_rows
        if m.id != user_msg.id
    ]

    try:
        result = run(payload.message, skill_override=payload.skill, history=history)
    except ProviderError as e:
        logger.error("All LLM providers failed: %s", e)
        raise HTTPException(
            status_code=503,
            detail=(
                "No LLM provider could serve this request. If LLM_PROVIDER=ollama, "
                "confirm `ollama serve` is running and the model is pulled "
                "(`ollama pull <model>`). If LLM_PROVIDER=groq, set GROQ_API_KEY. "
                "Otherwise check the configured API key."
            ),
        )

    assistant_msg = models.Message(
        session_id=session.id,
        role="assistant",
        content=result["content"],
        skill_used=result["skill_used"],
        provider_used=result.get("provider_used", "unknown"),
        sources=result.get("sources", []),
    )
    db.add(assistant_msg)

    artifact_id = None
    if "artifact" in result:
        art = result["artifact"]
        artifact_row = models.Artifact(
            session_id=session.id,
            message_id=assistant_msg.id,
            kind=art["kind"],
            title=art["title"],
            content=art["content"],
        )
        db.add(artifact_row)
        db.flush()
        artifact_id = artifact_row.id

    db.commit()
    db.refresh(assistant_msg)

    return ChatResponse(
        session_id=session.id,
        message_id=assistant_msg.id,
        content=result["content"],
        skill_used=result["skill_used"],
        provider_used=result.get("provider_used", "unknown"),
        grounded=result.get("grounded", False),
        sources=[SourceRef(**s) for s in result.get("sources", [])],
        artifact_id=artifact_id,
    )
