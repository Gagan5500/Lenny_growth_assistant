# The Lenny Growth Assistant

A grounded conversational assistant over [Lenny's Podcast](https://www.lennysnewsletter.com/)
transcripts — answers product/growth questions, drafts Ship 30 for 30
style essays, and generates Markdown/HTML artifacts rendered in an
in-app viewer. Built as a Forward Deployed Engineer take-home
assignment.

See also: [`PRD.md`](PRD.md) (product brief), [`design.md`](design.md)
(UI/UX rationale), [`architecture.md`](architecture.md) (technical deep
dive).

## Architecture at a glance

```
Frontend (vanilla JS, :3000) → FastAPI backend (:8000) → Postgres/SQLite
                                        │
                                        ├── RAG retriever (TF-IDF over 300+ transcripts)
                                        └── LLM provider (Anthropic | OpenAI | Groq | Ollama)
```

Full detail in [`architecture.md`](architecture.md).

## Prerequisites

- **Docker + Docker Compose** (recommended path), OR Python 3.11+ and
  Node.js 20+ for running services directly.
- **[Ollama](https://ollama.com/)** installed and running on your host
  machine — this is the mandatory path for the local demo.
- `git` (to clone the transcript archive).
- Optional: an Anthropic, OpenAI, or Groq API key if you want to try the cloud
  provider path.

## Quick start (Docker Compose — recommended)

```bash
# 1. Pull and run a local model (separate terminal, stays running)
ollama serve
ollama pull llama3.1:8b   # or any model that fits your machine

# 2. Clone transcripts + build the retrieval index
cp .env.example .env
./scripts/ingest_transcripts.sh

# 3. Start everything
docker compose up --build
```

Then open:
- Frontend: http://localhost:3000
- Backend docs (Swagger UI): http://localhost:8000/docs
- Health check: http://localhost:8000/health

The first chat message may be slow the first time Ollama loads the
model into memory — subsequent messages are faster.

## Running without Docker

**Backend:**
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cd ..
cp .env.example .env
./scripts/ingest_transcripts.sh
cd backend
uvicorn app.main:app --reload --port 8000
```

**Frontend** (separate terminal):
```bash
cd frontend
npx serve -s . -l 3000
# or simply open frontend/index.html directly in a browser —
# it talks to http://localhost:8000 by default (see app.js's API_BASE).
```

**Database:** without Docker, the backend defaults to a local SQLite
file (`data/lenny_assistant.db`) — no Postgres setup required to try
the app. To use Postgres locally: run any Postgres instance and point
`DATABASE_URL` in `.env` at it, e.g.
`postgresql+psycopg2://user:pass@localhost:5432/lenny_assistant`.

## Environment variables

See [`.env.example`](.env.example) for the full list with inline
comments. Key ones:

| Variable | Purpose | Default |
|---|---|---|
| `LLM_PROVIDER` | `anthropic` \| `openai` \| `groq` \| `ollama` | `ollama` |
| `PROVIDER_FALLBACK_ORDER` | comma-separated retry order | `ollama` |
| `OLLAMA_MODEL` | model tag to use locally | `llama3.1:8b` |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GROQ_API_KEY` | only needed for those providers | empty |
| `DATABASE_URL` | Postgres DSN or `sqlite:///...` | SQLite local file |
| `TRANSCRIPTS_DIR` / `INDEX_PATH` | where ingestion reads/writes | `./data/...` |

**Never commit a real `.env`** — it's gitignored; only `.env.example`
(no secrets) is tracked.

## Using cloud providers instead of / alongside Ollama

```bash
# In .env:
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
PROVIDER_FALLBACK_ORDER=anthropic,ollama   # falls back to local if cloud fails
```
No code changes needed — restart the backend and the new provider takes
effect. The UI's sidebar badge and every response's `provider_used`
field confirm which provider actually served each request.

For Groq, set these values in `.env`:

```bash
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_...
GROQ_MODEL=llama-3.3-70b-versatile
PROVIDER_FALLBACK_ORDER=groq,ollama
```

## Refreshing the knowledge base

```bash
./scripts/ingest_transcripts.sh
```
Safe to re-run any time — pulls the latest transcripts and rebuilds the
index from scratch (idempotent, no manual cleanup needed).

## Running tests

```bash
cd backend
pip install -r requirements.txt   # if not already installed
python -m pytest tests/ -v
```
17 tests covering health, session/message persistence, retrieval
quality, routing logic, and resilience (e.g. a user's message is saved
even if the LLM provider is unreachable).

### Manual UI test plan
1. Start a new chat; ask a specific product question (e.g. "How does
   Superhuman think about onboarding?") → expect a grounded answer with
   source chips.
2. Ask something unrelated to product/growth (e.g. "write me a haiku
   about the ocean") → expect a graceful "couldn't find grounded
   material" response, not a hallucinated one.
3. Ask for an essay ("write a Ship 30 for 30 essay about retention") →
   expect a ~1250-word Markdown essay with headings/bullets/takeaway.
4. Ask for an artifact ("make me a one-page landing page for this
   idea") → expect the Artifact Viewer panel to open with rendered
   HTML; verify no script executes (open browser devtools — no console
   errors/side effects from the artifact).
5. Stop `ollama serve` mid-session and send another message → expect a
   clear error bubble in the UI (not a hang), and confirm `/health`
   reflects `llm_reachable: false`.
6. Switch `LLM_PROVIDER` in `.env`, restart the backend, send a message
   → confirm the sidebar/response `provider_used` reflects the new
   provider.
7. Refresh the page → confirm the most recent session and its full
   message history reload from the database.

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `/health` shows `index_loaded: false` | Ingestion hasn't run. Run `./scripts/ingest_transcripts.sh`. |
| `/chat` returns 503 "No LLM provider could serve this request" | `LLM_PROVIDER=ollama` but `ollama serve` isn't running, or the model in `OLLAMA_MODEL` hasn't been pulled (`ollama pull <model>`). If using a cloud provider, check the API key is set and valid. |
| Backend container can't reach Ollama on the host | Confirm `OLLAMA_BASE_URL=http://host.docker.internal:11434` (default) and that Docker Desktop / your Docker install supports `host.docker.internal` (the compose file adds the `host-gateway` mapping needed on Linux). |
| `docker compose up` fails on Postgres health check | Give it a few more seconds on first run (image pull + initdb); rerun `docker compose up` once the `postgres` container is healthy. |
| Grounded answers feel generic/off-topic | Try a more specific query — TF-IDF retrieval favors exact/overlapping terminology; e.g. "pricing" beats "how should I charge people." |
| Frontend shows "Backend unreachable" | Confirm the backend is running on port 8000 and `LENNY_API_BASE` (in `frontend/app.js`, or set on `window` before load) points at it. |

## Repository structure

```
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app, middleware, startup
│   │   ├── config.py          # env-driven settings
│   │   ├── db.py / models.py  # SQLAlchemy session + ORM models
│   │   ├── schemas.py         # Pydantic request/response contracts
│   │   ├── logging_config.py  # structured JSON logging
│   │   ├── routers/           # health, sessions, chat, artifacts
│   │   ├── rag/                # ingest.py, retriever.py
│   │   └── agent/              # llm_provider.py, orchestrator.py, skills/
│   ├── tests/                  # pytest suite + fixtures
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/                   # vanilla JS chat UI + Artifact Viewer
├── scripts/ingest_transcripts.sh
├── agent-transcripts/           # coding-agent session logs (see its README)
├── data/                        # gitignored: cloned transcripts + index + sqlite db
├── docker-compose.yml
├── .env.example
├── PRD.md / design.md / architecture.md
└── README.md                    # this file
```

## Handoff notes for a client engineer

- Every skill (`grounded_qa`, `ship30_essay`, `artifact`) lives in its
  own file under `backend/app/agent/skills/` with a narrow input/output
  contract — extending or replacing one doesn't require touching the
  others or the router.
- The `LLMProvider` interface (`backend/app/agent/llm_provider.py`) is
  the seam to add a new model provider: implement `generate`,
  `is_configured`, `health_check`, register it in `_PROVIDERS`, done.
- The `Retriever` interface (`backend/app/rag/retriever.py`) is the seam
  to swap in dense/embedding-based retrieval later without touching
  ingestion callers or skills — see architecture.md's Future work.
- All operational state you'd want in a first debugging pass is in one
  place: `GET /health`.
