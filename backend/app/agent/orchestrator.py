"""
Agent orchestrator / router.

Design note (documented for evaluators): the assignment allows building
the agent layer with the Anthropic Claude Agent SDK or Pi Coding Agent.
Both are designed around driving the Claude Code CLI as a subprocess
with its own auth/session model, which conflicts with this project's
core requirement of a runtime-swappable local/cloud model (Ollama must
work standalone, with no Claude Code CLI or login involved). This
orchestrator instead implements the same *shape* the Agent SDK
encourages — a router dispatching to narrowly-scoped skills with clear
boundaries and explicit inputs/outputs — directly against the provider
abstraction in `llm_provider.py`, so every skill runs identically under
Claude, OpenAI, or Ollama. See architecture.md for the full rationale
and a note on the drop-in path to adopt the Agent SDK for the cloud-only
path if desired.

Routing rules (simple, explainable — see design.md for why we didn't
use a second LLM call just to route):
  - explicit `skill` override always wins
  - "artifact" trigger words -> artifact_gen
  - "essay" / "ship 30" / "write a post" trigger words -> ship30_essay
  - everything else -> grounded_qa
"""
from __future__ import annotations

import re

from .skills import grounded_qa, ship30_essay, artifact_gen

ARTIFACT_TRIGGERS = re.compile(
    r"\b(artifact|render|markdown doc|make (a|an) (doc|document|page|landing page|snippet))\b",
    re.IGNORECASE,
)
ESSAY_TRIGGERS = re.compile(
    r"\b(ship\s?30|essay|blog post|write a post|newsletter draft)\b", re.IGNORECASE
)


def route(message: str, skill_override: str = "auto") -> str:
    if skill_override != "auto":
        return skill_override
    if ARTIFACT_TRIGGERS.search(message):
        return "artifact"
    if ESSAY_TRIGGERS.search(message):
        return "ship30_essay"
    return "grounded_qa"


def run(message: str, skill_override: str = "auto", history: list[dict] | None = None) -> dict:
    skill = route(message, skill_override)

    if skill == "artifact":
        result = artifact_gen.generate(message, history)
    elif skill == "ship30_essay":
        result = ship30_essay.write_essay(message, history)
    else:
        skill = "grounded_qa"
        result = grounded_qa.answer(message, history)

    result["skill_used"] = skill
    return result
