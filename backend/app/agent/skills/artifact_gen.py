"""
Artifact generation skill.

Turns the current conversation / a request into a standalone Markdown
document or a self-contained HTML/CSS snippet for the in-app Artifact
Viewer (section 4.3). HTML output is treated as untrusted: the viewer
renders it inside a sandboxed iframe (see frontend) with scripts
disabled by default.
"""
from __future__ import annotations

from ..llm_provider import generate_with_fallback

SYSTEM_PROMPT = """You produce a single rendered artifact for an Artifact Viewer panel, based on the \
conversation so far and the user's latest request.

Decide the artifact kind:
- "markdown" for documents, guides, summaries, plans, tables.
- "html" only when the user clearly wants a visual/interactive layout (a card, a mini landing page, a \
styled snippet). Keep it self-contained: inline <style>, no external requests, no <script> that does \
anything beyond trivial DOM interaction (the viewer disables scripts by default anyway).

Respond in EXACTLY this format, nothing else:

KIND: markdown|html
TITLE: <short title>
---
<the artifact content itself, starting immediately after this line>
"""


def generate(request_text: str, history: list[dict] | None = None) -> dict:
    messages = list(history or [])
    messages.append({"role": "user", "content": request_text})

    text, provider = generate_with_fallback(SYSTEM_PROMPT, messages, max_tokens=2500)

    kind = "markdown"
    title = "Untitled artifact"
    content = text

    try:
        header, body = text.split("---", 1)
        lines = [l.strip() for l in header.strip().splitlines() if l.strip()]
        for line in lines:
            if line.upper().startswith("KIND:"):
                candidate = line.split(":", 1)[1].strip().lower()
                if candidate in ("markdown", "html"):
                    kind = candidate
            elif line.upper().startswith("TITLE:"):
                title = line.split(":", 1)[1].strip()
        content = body.strip()
    except ValueError:
        # Model didn't follow the format — fall back to raw markdown.
        pass

    return {
        "content": f"Here's your {kind} artifact: **{title}**",
        "provider_used": provider,
        "grounded": False,
        "sources": [],
        "artifact": {"kind": kind, "title": title, "content": content},
    }
