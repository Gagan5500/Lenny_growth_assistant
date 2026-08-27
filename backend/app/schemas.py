from __future__ import annotations

import datetime as dt
from typing import Any, Literal
from pydantic import BaseModel, Field


class SessionCreate(BaseModel):
    title: str | None = None
    user_metadata: dict[str, Any] | None = None


class SessionOut(BaseModel):
    id: str
    title: str | None
    created_at: dt.datetime
    updated_at: dt.datetime

    class Config:
        from_attributes = True


class SourceRef(BaseModel):
    guest: str
    episode_slug: str
    chunk_preview: str
    url: str | None = None


class ChatRequest(BaseModel):
    session_id: str
    message: str = Field(min_length=1, max_length=8000)
    # Optional explicit skill override; default lets the router decide.
    skill: Literal["auto", "grounded_qa", "ship30_essay", "artifact"] = "auto"


class ChatResponse(BaseModel):
    session_id: str
    message_id: str
    role: Literal["assistant"] = "assistant"
    content: str
    skill_used: str
    provider_used: str
    grounded: bool
    sources: list[SourceRef] = []
    artifact_id: str | None = None


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    skill_used: str | None
    provider_used: str | None
    sources: list[dict] | None
    created_at: dt.datetime

    class Config:
        from_attributes = True


class ArtifactOut(BaseModel):
    id: str
    session_id: str
    kind: str
    title: str | None
    content: str
    created_at: dt.datetime

    class Config:
        from_attributes = True


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    database: bool
    llm_provider: str
    llm_reachable: bool
    index_loaded: bool
    chunks_indexed: int
    detail: dict[str, Any] = {}


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
    request_id: str | None = None
