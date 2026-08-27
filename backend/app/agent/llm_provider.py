"""
LLM provider abstraction.

`LLM_PROVIDER` env var selects the active provider without any code
change (section 3.2 of the assignment). If the active provider raises
(missing key, connection refused, timeout), the orchestrator falls back
through `PROVIDER_FALLBACK_ORDER` and reports which provider actually
served the response in `provider_used`, so the UI/toggle is always
truthful about what ran — never a silent, unlabeled swap.

Ollama is the mandatory path for the local demo and has no external
dependency beyond a running `ollama serve`.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import httpx

from ..config import get_settings

logger = logging.getLogger(__name__)


class ProviderError(RuntimeError):
    def __init__(self, provider: str, message: str):
        super().__init__(f"[{provider}] {message}")
        self.provider = provider


class LLMProvider(ABC):
    name: str

    @abstractmethod
    def generate(self, system: str, messages: list[dict], max_tokens: int = 1500) -> str:
        ...

    @abstractmethod
    def is_configured(self) -> bool:
        ...

    def health_check(self) -> bool:
        """Cheap reachability check; overridden per-provider."""
        return self.is_configured()


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self):
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return bool(self.settings.anthropic_api_key)

    def generate(self, system: str, messages: list[dict], max_tokens: int = 1500) -> str:
        if not self.is_configured():
            raise ProviderError(self.name, "ANTHROPIC_API_KEY not set")
        try:
            import anthropic
        except ImportError as e:
            raise ProviderError(self.name, f"anthropic package not installed: {e}")

        client = anthropic.Anthropic(api_key=self.settings.anthropic_api_key)
        try:
            resp = client.messages.create(
                model=self.settings.anthropic_model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,
            )
            return "".join(block.text for block in resp.content if hasattr(block, "text"))
        except Exception as e:
            raise ProviderError(self.name, str(e))

    def health_check(self) -> bool:
        return self.is_configured()


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self):
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return bool(self.settings.openai_api_key)

    def generate(self, system: str, messages: list[dict], max_tokens: int = 1500) -> str:
        if not self.is_configured():
            raise ProviderError(self.name, "OPENAI_API_KEY not set")
        try:
            from openai import OpenAI
        except ImportError as e:
            raise ProviderError(self.name, f"openai package not installed: {e}")

        client = OpenAI(api_key=self.settings.openai_api_key)
        try:
            resp = client.chat.completions.create(
                model=self.settings.openai_model,
                max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, *messages],
            )
            return resp.choices[0].message.content or ""
        except Exception as e:
            raise ProviderError(self.name, str(e))

    def health_check(self) -> bool:
        return self.is_configured()


class GroqProvider(LLMProvider):
    name = "groq"

    def __init__(self):
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return bool(self.settings.groq_api_key)

    def generate(self, system: str, messages: list[dict], max_tokens: int = 1500) -> str:
        if not self.is_configured():
            raise ProviderError(self.name, "GROQ_API_KEY not set")
        try:
            from openai import OpenAI
        except ImportError as e:
            raise ProviderError(self.name, f"openai package not installed: {e}")

        client = OpenAI(api_key=self.settings.groq_api_key, base_url=self.settings.groq_base_url)
        try:
            resp = client.chat.completions.create(
                model=self.settings.groq_model,
                max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, *messages],
            )
            return resp.choices[0].message.content or ""
        except Exception as e:
            raise ProviderError(self.name, str(e))

    def health_check(self) -> bool:
        return self.is_configured()


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self):
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return True  # no API key required; reachability is the real gate

    def generate(self, system: str, messages: list[dict], max_tokens: int = 1500) -> str:
        prompt_messages = [{"role": "system", "content": system}, *messages]
        try:
            with httpx.Client(timeout=300.0) as client:
                resp = client.post(
                    f"{self.settings.ollama_base_url}/api/chat",
                    json={
                        "model": self.settings.ollama_model,
                        "messages": prompt_messages,
                        "stream": False,
                        "options": {"num_predict": max_tokens},
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                return data.get("message", {}).get("content", "")
        except httpx.ConnectError as e:
            raise ProviderError(
                self.name,
                f"Could not reach Ollama at {self.settings.ollama_base_url}. "
                f"Is `ollama serve` running and is the model pulled? ({e})",
            )
        except httpx.HTTPStatusError as e:
            raise ProviderError(self.name, f"Ollama returned {e.response.status_code}: {e.response.text[:200]}")
        except Exception as e:
            raise ProviderError(self.name, str(e))

    def health_check(self) -> bool:
        try:
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(f"{self.settings.ollama_base_url}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False


_PROVIDERS = {
    "anthropic": AnthropicProvider,
    "openai": OpenAIProvider,
    "groq": GroqProvider,
    "ollama": OllamaProvider,
}


def get_provider(name: str) -> LLMProvider:
    cls = _PROVIDERS.get(name)
    if not cls:
        raise ValueError(f"Unknown provider '{name}'. Options: {list(_PROVIDERS)}")
    return cls()


def generate_with_fallback(
    system: str, messages: list[dict], max_tokens: int = 1500
) -> tuple[str, str]:
    """Try the configured provider, then walk PROVIDER_FALLBACK_ORDER.
    Returns (text, provider_name_that_served_it). Raises ProviderError if
    every candidate fails."""
    settings = get_settings()
    order = [settings.llm_provider] + [
        p for p in settings.fallback_providers if p != settings.llm_provider
    ]

    last_error: Exception | None = None
    for name in order:
        try:
            provider = get_provider(name)
            text = provider.generate(system, messages, max_tokens=max_tokens)
            return text, name
        except Exception as e:
            logger.warning("Provider '%s' failed, trying next: %s", name, e)
            last_error = e
            continue

    raise ProviderError("all", f"All providers in fallback order {order} failed. Last error: {last_error}")
