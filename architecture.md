# architecture.md

## System overview

```
┌─────────────┐      HTTP/JSON       ┌──────────────────┐
│  Frontend    │ ───────────────────▶│  FastAPI backend  │
│ (vanilla JS) │◀─────────────────── │  (app/main.py)    │
└─────────────┘                      └─────────┬─────────┘
                                                │
                     ┌──────────────────────────┼───────────────────────────┐
                     ▼                          ▼                           ▼
             ┌───────────────┐         ┌────────────────┐          ┌───────────────┐
             │  PostgreSQL /  │         │  RAG retriever  │          │ LLM provider   │
             │  SQLite (data) │         │  (TF-IDF index) │          │ (Anthropic /   │
             │  sessions,     │         │  over 300+      │          │  OpenAI /      │
             │  messages,     │         │  transcript     │          │  Ollama)       │
             │  artifacts     │         │  chunks         │          │                │
             └───────────────┘         └────────────────┘          └───────────────┘
```

Three containers in `docker-compose.yml`: `postgres`, `backend`,
`frontend`. Ollama runs on the **host**, not in a container (see
Deployment topology below).

## Database schema

`backend/app/models.py` (SQLAlchemy):

**chat_sessions**
| column | type | notes |
|---|---|---|
| id | string (UUID) | PK |
| title | string, nullable | optional label |
| user_metadata | JSON | open-ended, for future team/role tagging |
| created_at / updated_at | datetime | |

**messages**
| column | type | notes |
|---|---|---|
| id | string (UUID) | PK |
| session_id | string | FK → chat_sessions.id |
| role | string | `user` \| `assistant` \| `system` |
| content | text | |
| skill_used | string, nullable | `grounded_qa` \| `ship30_essay` \| `artifact` |
| provider_used | string, nullable | `anthropic` \| `openai` \| `groq` \| `ollama` \| `none` |
| sources | JSON, nullable | list of `{guest, episode_slug, chunk_preview, url}` |
| created_at | datetime | |

**artifacts**
| column | type | notes |
|---|---|---|
| id | string (UUID) | PK |
| session_id | string | FK → chat_sessions.id |
| message_id | string, nullable | FK → messages.id |
| kind | string | `markdown` \| `html` |
| title | string, nullable | |
| content | text | full artifact body |
| created_at | datetime | |

Tables are created via `Base.metadata.create_all` on startup
(`app/db.py::init_db`), not Alembic — a deliberate scope cut for a
take-home with a stable, small schema. A real deployment would replace
this with an Alembic migration chain; noted under Future work.

## API endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Root info (links to `/docs`, `/health`) |
| GET | `/health` | DB, index, and LLM-provider reachability in one call |
| GET | `/health/live` | Bare liveness probe, no dependency checks |
| POST | `/sessions` | Create a session |
| GET | `/sessions` | List sessions (most recently updated first) |
| GET | `/sessions/{id}` | Get one session |
| GET | `/sessions/{id}/messages` | Full message history for a session |
| DELETE | `/sessions/{id}` | Delete a session (cascades to its messages) |
| POST | `/chat` | Main conversational endpoint — see flow below |
| GET | `/artifacts/{id}` | Fetch one artifact by id |
| GET | `/artifacts/session/{session_id}` | List artifacts for a session |

All request/response bodies are typed Pydantic models in
`app/schemas.py`; validation errors surface as FastAPI's standard 422
with field-level detail. Unhandled exceptions are caught by a global
handler (`app/main.py`) and returned as `{"error", "detail",
"request_id"}` with the same `request_id` echoed in the
`X-Request-ID` response header and in structured logs, so a client
engineer can correlate a user-reported error with a specific log line.

### `POST /chat` flow
1. Validate the session exists (404 if not).
2. **Persist the user's message immediately** — before any generation
   is attempted — so a downstream LLM failure never loses what the user
   typed (covered by an automated test).
3. Load up to the last 12 messages in the session as conversation
   history.
4. Call `agent.orchestrator.run(message, skill_override, history)`.
5. On success: persist the assistant message (with `skill_used`,
   `provider_used`, `sources`), persist an `Artifact` row if one was
   produced, commit, and return `ChatResponse`.
6. On `ProviderError` (every configured LLM candidate failed): return
   HTTP 503 with actionable detail instead of a generic 500.

## Ingestion / retrieval flow

`app/rag/ingest.py`:
1. Walk `TRANSCRIPTS_DIR` (`episodes/{guest-slug}/transcript.md`).
2. Parse YAML frontmatter (`guest`, `title`, `youtube_url`,
   `publish_date`) + transcript body via a simple regex frontmatter
   split (avoids a full Markdown-parser dependency for a well-known,
   consistent file format).
3. Chunk the body into overlapping word windows
   (`CHUNK_SIZE_WORDS=280`, `CHUNK_OVERLAP_WORDS=60` by default) —
   overlap prevents a fact from being invisibly split across a chunk
   boundary.
4. Fit a `TfidfVectorizer` (unigrams+bigrams, English stopwords) over
   every chunk across all 300+ episodes; persist chunks (`chunks.json`),
   the fitted vectorizer (`vectorizer.pkl`), and the sparse TF-IDF
   matrix (`matrix.npz`) to `INDEX_PATH`.

`app/rag/retriever.py`:
- Loads the three artifacts above once (singleton, thread-lock guarded)
  and serves `search(query, top_k)` via cosine similarity between the
  query's TF-IDF vector and the chunk matrix.
- Every result carries its source episode/guest/YouTube URL, which is
  how grounding/citation (section 3.3) is satisfied end-to-end.
- If the index files are missing (ingestion never run), `load()`
  returns `False` and `search()` returns `[]` rather than raising —
  `/health` reports `index_loaded: false` so this is visible
  immediately instead of surfacing as a mysterious empty-answer bug.

**Why TF-IDF instead of embeddings:** it requires no embedding API call
at query time, keeping the mandatory local/Ollama demo fully
self-contained (no network dependency beyond `ollama serve` itself),
deterministic to rebuild, and cheap to audit (an evaluator can inspect
`chunks.json` directly). The retriever is behind a narrow interface
(`search(query, top_k) -> list[dict]`) specifically so a dense retriever
can be substituted later without touching ingestion callers or skills —
see Future work.

## Agent layer & routing

`app/agent/llm_provider.py` defines `LLMProvider` (abstract:
`generate`, `is_configured`, `health_check`) with three implementations
— `AnthropicProvider`, `OpenAIProvider`, `GroqProvider`, `OllamaProvider` — selected by
`LLM_PROVIDER` and retried through `PROVIDER_FALLBACK_ORDER` via
`generate_with_fallback()`. Every skill calls this one function; none of
them know which provider actually served the request until it returns,
and the true provider name always flows back into `provider_used` — the
UI is never told the primary provider ran when a fallback actually did.

`app/agent/orchestrator.py` routes each incoming message to one of
three skills:

| Skill | Trigger | File |
|---|---|---|
| `grounded_qa` | default | `agent/skills/grounded_qa.py` |
| `ship30_essay` | keywords: "ship 30", "essay", "blog post", "write a post", "newsletter draft" | `agent/skills/ship30_essay.py` |
| `artifact` | keywords: "artifact", "render", "markdown doc", "make a doc/document/page/landing page/snippet" | `agent/skills/artifact_gen.py` |

An explicit `skill` field on the request always overrides keyword
routing (see design.md for why the UI exposes this rather than hiding
it). Routing is regex/keyword-based rather than a second LLM call — see
design.md and the routing tests (`tests/test_routing.py`) for the
rationale: it's free, instant, and fully deterministic/testable, at the
cost of being less flexible than an LLM router for oddly-phrased
requests. The explicit override exists precisely to cover that gap.

### Note on the Claude Agent SDK / Pi Coding Agent
The assignment names the Anthropic Claude Agent SDK and Pi Coding Agent
as the expected agent-layer tooling. Both are built around driving the
Claude Code CLI as a subprocess with its own session/auth model. That
conflicts with a hard requirement elsewhere in the same assignment: the
demo **must** run against a local Ollama model with no cloud
dependency, and the provider must be swappable by an env var alone. So
the orchestrator here implements the same *architectural shape* the
Agent SDK encourages — a router dispatching to narrowly-scoped,
independently-testable skills with explicit inputs/outputs — directly
against `llm_provider.py`, so every skill runs identically under
Claude, GPT, or Ollama. If a future iteration drops the local-model
requirement, swapping the cloud-provider skills to actually run inside
the Claude Agent SDK (keeping Ollama on this lighter-weight path) is a
contained change — it would replace `orchestrator.py`'s dispatch with
Agent SDK tool/subagent definitions, without touching the DB layer,
retriever, or frontend contract.

## Security: artifact rendering

Generated HTML is treated as fully untrusted, per the assignment's
explicit security expectation:
- The frontend renders HTML artifacts inside `<iframe sandbox="allow-same-origin">`
  — note `allow-scripts` is **not** in the sandbox token list, so any
  `<script>` tag the model emits is inert; the browser will not execute
  it under any circumstance, regardless of what the HTML contains.
- Markdown artifacts are rendered via `textContent` (escaped), never
  parsed into live HTML — so a Markdown artifact can't smuggle
  executable markup by, say, embedding a raw `<script>` tag inside a
  fenced code block that a naive Markdown-to-HTML renderer might not
  escape.
- The artifact generation skill's system prompt (`artifact_gen.py`)
  additionally instructs the model to keep any HTML self-contained
  (inline `<style>`, no external requests, no non-trivial `<script>`) —
  this is a defense-in-depth / quality measure, not the actual security
  boundary; the sandboxed iframe is the real boundary and holds even if
  the model ignores the instruction.
- What the viewer explicitly **permits**: inline CSS, static markup,
  same-origin-scoped iframe content (so it can't reach cookies/storage
  of the parent app either, since `allow-same-origin` combined with no
  `allow-scripts` means no script execution to read them in the first
  place). What it **blocks**: script execution, top-level navigation,
  form submission, popups — none of the tokens enabling those
  (`allow-scripts`, `allow-top-navigation`, `allow-popups`,
  `allow-forms`) are present in the sandbox attribute.

## Model toggle & fallback behavior

Set via env vars only — no code change required:
- `LLM_PROVIDER=ollama|anthropic|openai|groq` picks the primary.
- `PROVIDER_FALLBACK_ORDER=ollama,anthropic` (comma-separated) is tried
  in order if the primary raises `ProviderError` (missing key,
  connection refused, timeout, non-2xx from Ollama).
- The frontend's sidebar badge and every chat response's
  `provider_used` field reflect whichever provider actually served the
  request, so the toggle's effect is always visible and truthful, never
  silently overridden.

## Resilience / failure handling

| Failure | Behavior |
|---|---|
| Missing/invalid cloud API key | `is_configured()` returns `False` before any network call; provider is skipped in the fallback chain. |
| Ollama unreachable | `httpx.ConnectError` caught and re-raised as `ProviderError` with a specific "is `ollama serve` running?" message. |
| Model timeout | `httpx.Client(timeout=120.0)` bounds the wait; a timeout surfaces as a `ProviderError`, not a hung request. |
| Empty retrieval results | `grounded_qa`/`ship30_essay` return a graceful, clearly-labeled "not grounded" response (HTTP 200) instead of calling the LLM at all — see `MIN_USEFUL_SCORE` threshold in each skill. |
| DB connection failure | Surfaces via `/health`'s `database: false` and `detail.database_error`; FastAPI's dependency injection (`get_db`) will raise on an actually-broken engine, caught by the global exception handler. |
| Index not built yet | `/health` reports `index_loaded: false, chunks_indexed: 0` immediately at startup via a warning log, rather than failing silently on first query. |
| All LLM providers fail | `generate_with_fallback` raises `ProviderError("all", ...)`; the `/chat` router catches this specifically and returns 503 (not the generic 500 handler), with guidance in the response body. |

## Deployment topology

`docker-compose.yml` — three services:
- `postgres:16-alpine` with a health check gate so `backend` doesn't
  start against a not-yet-ready DB.
- `backend` (this FastAPI app), reaching Ollama on the **host** machine
  via `host.docker.internal` (enabled cross-platform through the
  `extra_hosts: host-gateway` mapping) — Ollama is intentionally not
  containerized so it can use host GPU/Metal acceleration.
- `frontend`, a minimal static file server (`serve`) for the vanilla
  JS/HTML/CSS app.

`data/` is a bind-mounted volume so the ingested transcript archive,
retrieval index, and (if using SQLite locally instead of the Postgres
container) the SQLite file all survive container restarts.

## Observability

`app/logging_config.py` emits structured JSON logs (one object per line)
tagged with a `request_id` propagated through a `ContextVar` and set
per-request in `app/main.py`'s middleware. Every request logs method,
path, status code, and duration; the same `request_id` is returned in
the `X-Request-ID` response header so a report from the UI can be
matched to server-side logs directly.

## Future work (explicitly out of scope for this submission)
- Swap TF-IDF for a dense retriever (Ollama `nomic-embed-text` or a
  hosted embeddings endpoint) behind the same `Retriever.search()`
  interface, with TF-IDF kept as a fully-offline fallback.
- Alembic migrations instead of `create_all`.
- Token-streaming responses (SSE/websocket) instead of one-shot replies.
- Background/scheduled re-ingestion instead of a manual script.
- Adopt the Claude Agent SDK for the cloud-only provider path (see note
  above) while keeping today's lighter dispatcher for Ollama.
