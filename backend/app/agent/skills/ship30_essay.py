"""
Ship 30 for 30 essay-writing skill.

Encodes the Ship 30 for 30 writing principles (atomic essay: one idea,
strong hook, skimmable structure, concrete takeaway — see
https://www.ship30for30.com/post/how-to-start-writing-online-the-ship-30-for-30-ultimate-guide)
as a structured prompt/checklist rather than a one-off freeform ask, per
section 4.2. Grounds the essay's claims in retrieved transcript chunks
the same way grounded_qa does.
"""
from __future__ import annotations

from ...rag.retriever import get_retriever
from ..llm_provider import generate_with_fallback

TARGET_WORDS = 1250
MIN_USEFUL_SCORE = 0.04

SHIP30_PRINCIPLES = """Ship 30 for 30 atomic essay principles to encode in the output:
1. ONE clear idea — do not try to cover everything retrieved; pick the sharpest angle.
2. Hook: the first 1-2 sentences must create curiosity or tension — no throat-clearing intros.
3. Narrative progression: problem -> insight -> tactical breakdown -> takeaway. Don't just list facts.
4. Skimmable formatting: short paragraphs (2-4 sentences), a few bolded key phrases, bullets for \
frameworks or steps, descriptive subheadings.
5. Concrete and specific: use the guest's real language/examples/numbers, not generic advice.
6. End with ONE specific, actionable takeaway the reader can apply this week — not a vague summary.
7. Length: approximately 1250 words. Do not pad; cut filler instead of stretching.
"""

SYSTEM_PROMPT = f"""You are a skilled essayist writing in the Ship 30 for 30 atomic-essay style, \
using ONLY the Lenny's Podcast transcript excerpts provided as source material and grounding.

{SHIP30_PRINCIPLES}

Output format: a single essay in Markdown with a title (H1), a strong opening hook, H2 subheadings \
for sections, bullets where they aid skimmability, bold for key phrases, and a clearly marked final \
"Takeaway" section. Attribute ideas to the guest by name inline (e.g., "As Guest Name put it...").
If the provided excerpts are too thin to responsibly hit ~{TARGET_WORDS} words without padding, say \
so first, then write the best-grounded essay the material actually supports.
"""


def _format_context(chunks: list[dict]) -> str:
    parts = []
    for c in chunks:
        parts.append(f"---\nGuest: {c['guest']}\nEpisode: {c['title']}\nExcerpt:\n{c['text']}\n")
    return "\n".join(parts)


def write_essay(topic: str, history: list[dict] | None = None) -> dict:
    retriever = get_retriever()
    chunks = retriever.search(topic, top_k=10)
    useful_chunks = [c for c in chunks if c["score"] >= MIN_USEFUL_SCORE]

    if not useful_chunks:
        return {
            "content": (
                "I don't have enough grounded material on that topic in Lenny's "
                "Podcast transcripts to responsibly write a Ship 30 for 30 essay. "
                "Try a more specific product/growth topic likely covered in an episode."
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
            "content": (
                f"Transcript excerpts:\n{context}\n\n"
                f"Write a Ship 30 for 30 style essay (~{TARGET_WORDS} words) on: {topic}"
            ),
        }
    )

    text, provider = generate_with_fallback(SYSTEM_PROMPT, messages, max_tokens=3000)

    sources = []
    seen = set()
    for c in useful_chunks:
        if c["episode_slug"] in seen:
            continue
        seen.add(c["episode_slug"])
        sources.append(
            {
                "guest": c["guest"],
                "episode_slug": c["episode_slug"],
                "chunk_preview": c["text"][:180].strip() + "...",
                "url": c.get("youtube_url"),
            }
        )

    return {"content": text, "provider_used": provider, "grounded": True, "sources": sources}
