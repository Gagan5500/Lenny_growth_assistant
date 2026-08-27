import os
import sys
import tempfile
from pathlib import Path

import pytest

# Ensure app package is importable and uses an isolated sqlite DB + tiny
# fixture index for the whole test session (never touches dev data).
TEST_DIR = Path(__file__).parent
sys.path.insert(0, str(TEST_DIR.parent))

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["INDEX_PATH"] = str(TEST_DIR / "fixtures" / "index")
os.environ["TRANSCRIPTS_DIR"] = str(TEST_DIR / "fixtures" / "episodes")
os.environ["LLM_PROVIDER"] = "ollama"
os.environ["PROVIDER_FALLBACK_ORDER"] = "ollama"
os.environ["OLLAMA_BASE_URL"] = "http://localhost:1"  # deliberately unreachable in CI


@pytest.fixture(scope="session", autouse=True)
def build_fixture_index():
    from app.rag.ingest import build_index

    build_index(
        transcripts_dir=os.environ["TRANSCRIPTS_DIR"],
        index_path=os.environ["INDEX_PATH"],
    )
    yield


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.db import init_db

    init_db()
    with TestClient(app) as c:
        yield c
