"""
Retrieval over the ingested transcript index.

Uses TF-IDF + cosine similarity rather than dense embeddings. This is a
deliberate scope decision (documented in the PRD): it needs no embedding
API call, works fully offline for the mandatory local/Ollama demo path,
is deterministic, and is easy for an evaluator to reason about. Swapping
in a dense retriever (e.g. Ollama `nomic-embed-text` or a hosted
embeddings API) is a drop-in replacement behind this same interface —
see architecture.md "Future work".
"""
from __future__ import annotations

import json
import pickle
import threading
from pathlib import Path

from sklearn.metrics.pairwise import cosine_similarity

from ..config import get_settings


class Retriever:
    _lock = threading.Lock()

    def __init__(self, index_path: str | None = None):
        settings = get_settings()
        self.index_path = Path(index_path or settings.index_path)
        self.top_k = settings.retrieval_top_k
        self._chunks: list[dict] = []
        self._vectorizer = None
        self._matrix = None
        self._loaded = False

    def load(self) -> bool:
        with self._lock:
            try:
                chunks_file = self.index_path / "chunks.json"
                vec_file = self.index_path / "vectorizer.pkl"
                mat_file = self.index_path / "matrix.npz"
                if not (chunks_file.exists() and vec_file.exists() and mat_file.exists()):
                    self._loaded = False
                    return False

                import scipy.sparse as sp

                with open(chunks_file, encoding="utf-8") as f:
                    self._chunks = json.load(f)
                with open(vec_file, "rb") as f:
                    self._vectorizer = pickle.load(f)
                self._matrix = sp.load_npz(mat_file)
                self._loaded = True
                return True
            except Exception:
                self._loaded = False
                return False

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def num_chunks(self) -> int:
        return len(self._chunks)

    def search(self, query: str, top_k: int | None = None) -> list[dict]:
        if not self._loaded:
            self.load()
        if not self._loaded:
            return []

        k = top_k or self.top_k
        q_vec = self._vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self._matrix)[0]
        ranked_idx = sims.argsort()[::-1][:k]

        results = []
        for idx in ranked_idx:
            score = float(sims[idx])
            if score <= 0.0:
                continue
            chunk = self._chunks[idx]
            results.append({**chunk, "score": score})
        return results


_retriever_singleton: Retriever | None = None


def get_retriever() -> Retriever:
    global _retriever_singleton
    if _retriever_singleton is None:
        _retriever_singleton = Retriever()
        _retriever_singleton.load()
    return _retriever_singleton
