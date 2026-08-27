"""
Central configuration for the Lenny Growth Assistant backend.

All runtime behavior (which LLM provider is active, DB connection, data
paths) is controlled through environment variables so the evaluator can
switch providers or environments without touching application code.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    # --- App ---
    app_name: str = "Lenny Growth Assistant"
    environment: str = Field(default="local", alias="ENVIRONMENT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # --- Database ---
    # Defaults to a local SQLite file so `docker compose up` / a bare
    # `uvicorn` run works even before Postgres is configured. Set
    # DATABASE_URL to a Postgres DSN (Supabase / Railway / local) for the
    # persistence behavior the assignment actually asks for.
    database_url: str = Field(
        default="sqlite:///./data/lenny_assistant.db", alias="DATABASE_URL"
    )

    # --- LLM provider toggle ---
    # "anthropic" | "openai" | "groq" | "ollama"
    llm_provider: str = Field(default="ollama", alias="LLM_PROVIDER")

    anthropic_api_key: str | None = Field(default=None, alias="ANTHROPIC_API_KEY")
    anthropic_model: str = Field(default="claude-sonnet-4-6", alias="ANTHROPIC_MODEL")

    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")

    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    groq_model: str = Field(default="llama-3.3-70b-versatile", alias="GROQ_MODEL")
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1", alias="GROQ_BASE_URL")

    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="llama3.1:8b", alias="OLLAMA_MODEL")

    # Fallback order tried when the configured provider errors out
    # (missing key, connection refused, timeout). Comma-separated in env.
    provider_fallback_order: str = Field(
        default="ollama", alias="PROVIDER_FALLBACK_ORDER"
    )

    # --- RAG / knowledge base ---
    transcripts_dir: str = Field(default="./data/lennys-podcast-transcripts/episodes", alias="TRANSCRIPTS_DIR")
    index_path: str = Field(default="./data/index", alias="INDEX_PATH")
    retrieval_top_k: int = Field(default=6, alias="RETRIEVAL_TOP_K")
    chunk_size_words: int = Field(default=280, alias="CHUNK_SIZE_WORDS")
    chunk_overlap_words: int = Field(default=60, alias="CHUNK_OVERLAP_WORDS")

    # --- CORS ---
    cors_origins: str = Field(default="*", alias="CORS_ORIGINS")

    class Config:
        env_file = ".env"
        populate_by_name = True
        extra = "ignore"

    @property
    def fallback_providers(self) -> list[str]:
        return [p.strip() for p in self.provider_fallback_order.split(",") if p.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
