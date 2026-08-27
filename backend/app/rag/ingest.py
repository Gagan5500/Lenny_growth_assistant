"""
Ingestion pipeline for Lenny's Podcast transcripts.

Flow:
  1. Walk TRANSCRIPTS_DIR (episodes/{guest}/transcript.md).
  2. Parse YAML frontmatter (guest, title, youtube_url, publish_date) +
     transcript body.
  3. Chunk the body into overlapping word windows (simple, deterministic,
     cheap — no embedding API required to build/refresh the index).
  4. Persist chunks + metadata to a JSON store and fit a TF-IDF matrix
     over all chunks, saved alongside it.

Re-running ingestion fully rebuilds the index (idempotent). Each chunk
keeps enough metadata (guest, episode slug, youtube_url, chunk index) to
trace every answer back to its source, which is what section 3.3 of the
assignment (grounding) requires.
"""
from __future__ import annotations

import json
import logging
import pickle
import re
from dataclasses import dataclass, asdict
from pathlib import Path

import yaml
from sklearn.feature_extraction.text import TfidfVectorizer

from ..config import get_settings

logger = logging.getLogger(__name__)

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)


@dataclass
class Chunk:
    chunk_id: str
    guest: str
    episode_slug: str
    title: str
    youtube_url: str | None
    publish_date: str | None
    chunk_index: int
    text: str


def _parse_transcript_file(path: Path) -> tuple[dict, str] | None:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    m = FRONTMATTER_RE.match(raw)
    if not m:
        return None
    fm_raw, body = m.group(1), m.group(2)
    try:
        meta = yaml.safe_load(fm_raw) or {}
    except yaml.YAMLError:
        meta = {}
    return meta, body.strip()


def _chunk_text(text: str, size_words: int, overlap_words: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    step = max(size_words - overlap_words, 1)
    chunks = []
    for start in range(0, len(words), step):
        window = words[start : start + size_words]
        if not window:
            break
        chunks.append(" ".join(window))
        if start + size_words >= len(words):
            break
    return chunks


def build_index(transcripts_dir: str | None = None, index_path: str | None = None) -> dict:
    settings = get_settings()
    transcripts_dir = Path(transcripts_dir or settings.transcripts_dir)
    index_path = Path(index_path or settings.index_path)
    index_path.mkdir(parents=True, exist_ok=True)

    if not transcripts_dir.exists():
        raise FileNotFoundError(
            f"Transcripts directory not found: {transcripts_dir}. "
            "Run scripts/ingest_transcripts.sh first to clone the source repo."
        )

    all_chunks: list[Chunk] = []
    episode_dirs = sorted(p for p in transcripts_dir.iterdir() if p.is_dir())

    for ep_dir in episode_dirs:
        tfile = ep_dir / "transcript.md"
        if not tfile.exists():
            continue
        parsed = _parse_transcript_file(tfile)
        if not parsed:
            logger.warning("Skipping (no frontmatter): %s", tfile)
            continue
        meta, body = parsed
        guest = meta.get("guest", ep_dir.name)
        title = meta.get("title", guest)
        youtube_url = meta.get("youtube_url")
        publish_date = str(meta.get("publish_date")) if meta.get("publish_date") else None

        pieces = _chunk_text(body, settings.chunk_size_words, settings.chunk_overlap_words)
        for i, piece in enumerate(pieces):
            all_chunks.append(
                Chunk(
                    chunk_id=f"{ep_dir.name}::{i}",
                    guest=guest,
                    episode_slug=ep_dir.name,
                    title=title,
                    youtube_url=youtube_url,
                    publish_date=publish_date,
                    chunk_index=i,
                    text=piece,
                )
            )

    if not all_chunks:
        raise RuntimeError("No chunks produced — check TRANSCRIPTS_DIR contents.")

    corpus = [c.text for c in all_chunks]
    vectorizer = TfidfVectorizer(
        lowercase=True, stop_words="english", ngram_range=(1, 2), max_features=60000
    )
    matrix = vectorizer.fit_transform(corpus)

    with open(index_path / "chunks.json", "w", encoding="utf-8") as f:
        json.dump([asdict(c) for c in all_chunks], f)

    with open(index_path / "vectorizer.pkl", "wb") as f:
        pickle.dump(vectorizer, f)

    import scipy.sparse as sp

    sp.save_npz(index_path / "matrix.npz", matrix)

    manifest = {
        "num_episodes": len(episode_dirs),
        "num_chunks": len(all_chunks),
        "chunk_size_words": settings.chunk_size_words,
        "chunk_overlap_words": settings.chunk_overlap_words,
    }
    with open(index_path / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    logger.info("Index built: %s", manifest)
    return manifest


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(build_index())
