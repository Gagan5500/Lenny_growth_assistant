from __future__ import annotations

import uuid
import datetime as dt

from sqlalchemy import Column, String, DateTime, Text, ForeignKey, Integer, JSON
from sqlalchemy.orm import relationship

from .db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(String, primary_key=True, default=_uuid)
    title = Column(String, nullable=True)
    user_metadata = Column(JSON, nullable=True, default=dict)
    created_at = Column(DateTime, default=dt.datetime.utcnow)
    updated_at = Column(DateTime, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow)

    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(String, primary_key=True, default=_uuid)
    session_id = Column(String, ForeignKey("chat_sessions.id"), nullable=False, index=True)
    role = Column(String, nullable=False)  # "user" | "assistant" | "system"
    content = Column(Text, nullable=False)
    skill_used = Column(String, nullable=True)  # "grounded_qa" | "ship30_essay" | "artifact"
    provider_used = Column(String, nullable=True)  # "anthropic" | "openai" | "groq" | "ollama"
    sources = Column(JSON, nullable=True)  # list of {episode, guest, url}
    created_at = Column(DateTime, default=dt.datetime.utcnow)

    session = relationship("ChatSession", back_populates="messages")


class Artifact(Base):
    __tablename__ = "artifacts"

    id = Column(String, primary_key=True, default=_uuid)
    session_id = Column(String, ForeignKey("chat_sessions.id"), nullable=False, index=True)
    message_id = Column(String, ForeignKey("messages.id"), nullable=True)
    kind = Column(String, nullable=False)  # "markdown" | "html"
    title = Column(String, nullable=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=dt.datetime.utcnow)
