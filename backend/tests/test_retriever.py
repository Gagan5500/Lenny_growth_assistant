import os
from app.rag.retriever import Retriever


def test_retriever_loads_index():
    r = Retriever(index_path=os.environ["INDEX_PATH"])
    assert r.load() is True
    assert r.num_chunks > 0


def test_retriever_returns_relevant_chunk_for_pmf_query():
    r = Retriever(index_path=os.environ["INDEX_PATH"])
    r.load()
    results = r.search("how do I know if I have product market fit")
    assert len(results) > 0
    assert any("product market fit" in res["text"].lower() for res in results)
    assert results[0]["guest"] == "Test Guest"


def test_retriever_low_score_for_unrelated_query():
    r = Retriever(index_path=os.environ["INDEX_PATH"])
    r.load()
    results = r.search("recipe for chocolate chip cookies")
    # Either no results or all with low relevance score
    assert all(res["score"] < 0.2 for res in results)


def test_retriever_handles_missing_index_gracefully(tmp_path):
    r = Retriever(index_path=str(tmp_path / "nonexistent"))
    assert r.load() is False
    assert r.search("anything") == []
