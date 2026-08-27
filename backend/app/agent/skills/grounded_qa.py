"""
Grounded Q&A skill.

Retrieves relevant transcript chunks, then asks the active LLM to answer
*strictly* from that material, citing the guest/episode for each claim.
If retrieval comes back empty or too weak, the assistant says so rather
than guessing — this is the "acknowledge when material does not support
an answer" requirement in section 4.1.
"""
from __future__ import annotations

from ...rag.retriever import get_retriever
from ..llm_provider import generate_with_fallback

MIN_USEFUL_SCORE = 0.05

SYSTEM_PROMPT = """You are the Lenny Growth Assistant, a product & growth advisor grounded \
strictly in transcript excerpts from Lenny's Podcast provided to you below.

Rules:
- Answer ONLY using the provided excerpts. Do not use outside knowledge.
- Every non-trivial claim must reference which guest/episode it came from, e.g. "(Guest Name)".
- If the excerpts don't contain enough to answer, say so plainly and suggest what to ask instead. \
Do not fill gaps with speculation.
- Prefer concrete, tactical language similar to how the podcast guests speak.
- Keep answers focused and skimmable: short paragraphs and bullets where useful.
"""


def _format_context(chunks: list[dict]) -> str:
    parts = []
    for c in chunks:
        parts.append(
            f"---\nGuest: {c['guest']}\nEpisode: {c['title']}\n"
            f"Excerpt:\n{c['text']}\n"
        )
    return "\n".join(parts)


def answer(question: str, history: list[dict] | None = None) -> dict:
    retriever = get_retriever()
    chunks = retriever.search(question)
    useful_chunks = [c for c in chunks if c["score"] >= MIN_USEFUL_SCORE]

    if not useful_chunks:
        return {
            "content": (
                "I couldn't find anything in Lenny's Podcast transcripts that "
                "directly supports an answer to that. Try rephrasing, or ask "
                "about a specific product/growth topic (e.g. onboarding, "
                "pricing, PMF, retention) that's likely covered in an episode."
            ),
            "provider_used": "none",
            "grounded": False,
            "sources": [],
        }

    context = _format_context(useful_chunks)
    messages = list(history or [])
    messages.append(
        {
            "role": "user",
            "content": f"Transcript excerpts:\n{context}\n\nQuestion: {question}",
        }
    )

    text, provider = generate_with_fallback(SYSTEM_PROMPT, messages, max_tokens=1200)

    sources = [
        {
            "guest": c["guest"],
            "episode_slug": c["episode_slug"],
            "chunk_preview": c["text"][:180].strip() + "...",
            "url": c.get("youtube_url"),
        }
        for c in useful_chunks
    ]
    # de-dup by episode
    seen = set()
    deduped = []
    for s in sources:
        if s["episode_slug"] in seen:
            continue
        seen.add(s["episode_slug"])
        deduped.append(s)

    return {
        "content": text,
        "provider_used": provider,
        "grounded": True,
        "sources": deduped,
    }
