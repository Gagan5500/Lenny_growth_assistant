# PRD — The Lenny Growth Assistant

## 1. Forward Deployment Brief

### User and problem
**Primary user:** a product manager, founder, or growth lead inside a
company (the "product and growth team" in the engagement brief) who
wants tactical, credible answers to product/growth questions without
reading or searching through 300+ hours of podcast transcripts
themselves.

**Job to be done:** "When I have a specific product or growth decision
in front of me (pricing, onboarding, PMF, retention, positioning), let
me ask a question and get an answer grounded in what actual operators
have said — with enough of a citation trail that I trust it — instead
of a generic LLM answer that could be making things up."

**Pain removed:** the user currently either (a) doesn't know an episode
exists that's relevant, or (b) knows a rough source but doesn't want to
scrub a 90-minute transcript for the two paragraphs that matter. The
assistant collapses that search-and-skim time to a single question, and
turns useful answers into shareable written artifacts (an essay, a
one-pager) instead of a throwaway chat message.

### Success metric
Primary (product): **% of assistant answers marked "grounded" (i.e. a
useful transcript match was found) out of all questions asked**,
tracked via the `grounded` field already returned on every `/chat`
response and logged with each message. Target for this take-home: ≥70%
grounded rate on a test set of 20 realistic PM/growth questions
(tracked informally — see manual test plan in README).

Secondary (operational): **p50 end-to-end response latency** under the
local Ollama path, logged per-request via the `X-Request-ID` /
structured JSON logs, so a client engineer can see whether the local
model is a usable default before ever touching cloud costs.

### Assumptions
The client brief was intentionally incomplete. Assumptions made:
1. "Users" are internal (product/growth team), not public end-customers
   — so no auth/multi-tenant user management was built; sessions are
   anonymous by session ID, not by logged-in account. `user_metadata` on
   a session is a JSON field left open for whatever the client wants to
   attach later (team, role, etc.) without a schema migration.
2. "Reusable written content" = the Ship 30 for 30 essay skill is the
   one explicitly named format; other formats (LinkedIn post, tweet
   thread) are out of scope for this submission.
3. Grounding means **retrieval over the transcript archive**, not
   fine-tuning a model on it — the assignment's ingestion/indexing
   language and the size of the corpus (300+ episodes) both point to
   RAG, not fine-tuning.
4. "Reasonable business" scale — this is a small internal tool, not a
   consumer product, so no rate limiting, no horizontal autoscaling
   design, no multi-region concerns were built, though the FastAPI/
   Postgres split makes adding those later straightforward.
5. Cost/latency trade-off favors a lightweight, dependency-free
   retrieval method (TF-IDF) over hosted embeddings for the *default*
   path, so the mandatory local-Ollama demo works fully offline with no
   embedding API call in the loop. See Scope choices below.

### Scope choices
**Included:**
- Grounded conversational Q&A over the full transcript archive (RAG).
- Ship 30 for 30 essay skill, encoded as a structured skill (system
  prompt + checklist), not a one-off prompt.
- Markdown/HTML artifact generation with an in-app, sandboxed Artifact
  Viewer.
- Session persistence (Postgres/SQLite), full message history per
  session.
- Three-way LLM provider toggle (Anthropic / OpenAI / Ollama) with
  automatic fallback and truthful `provider_used` reporting.
- Structured logging, health endpoint, Docker Compose one-command
  startup, automated tests.

**Explicitly excluded (and why):**
- **Dense/embedding-based retrieval.** TF-IDF was chosen instead: it
  requires no embedding API call (keeping the mandatory Ollama-only
  demo path fully offline and free), is deterministic and fast to
  rebuild, and is easy for an evaluator to audit. Documented as a
  drop-in upgrade in `architecture.md`.
- **User authentication / accounts.** Out of scope for an internal
  evaluation tool; sessions are the unit of isolation instead.
- **Streaming token-by-token responses.** The UI shows a single
  request/response cycle per turn rather than SSE/websockets streaming,
  to keep the FastAPI surface small and the failure modes easy to
  reason about under time pressure. Documented as a near-term follow-up.
- **Automatic index refresh / scheduling.** Ingestion is a manual,
  idempotent script (`scripts/ingest_transcripts.sh`) rather than a
  background cron/worker — appropriate for a slowly-changing archive,
  and it keeps the deployment topology to three containers.
- **Multi-format content skills beyond Ship 30 for 30** (LinkedIn,
  Twitter threads, etc.) — one well-built skill was prioritized over
  several shallow ones.

### Risks and trade-offs
| Risk | Mitigation / current status |
|---|---|
| **Hallucination** | System prompts constrain both skills to answer *only* from retrieved excerpts and to say so explicitly when material is missing; `grounded_qa` short-circuits to a "no match" response without even calling the LLM when retrieval scores are too low. |
| **Local model quality** (Ollama) | Quality depends entirely on which model the evaluator pulls; smaller models may follow the grounding instructions less reliably than Claude/GPT-4o. Documented in README's troubleshooting section with a recommended minimum model size. |
| **Latency** | TF-IDF retrieval is near-instant; the dominant cost is LLM generation time, which is worst-case on local CPU-only Ollama. `/health` and logs expose this so it's not a silent problem. |
| **Cost** | Cloud providers are opt-in via env var; default is Ollama (free, local). No cost safeguards (token limits) beyond `max_tokens` caps per skill. |
| **Data leakage** | The knowledge base is public podcast transcripts only — no user-uploaded or proprietary data flows into the LLM context beyond the current conversation. No conversation data is sent anywhere except the configured LLM provider. |
| **Unsafe artifact rendering** | Generated HTML is rendered in a `sandbox` iframe with `allow-scripts` deliberately omitted, so any `<script>` the model emits cannot execute. Markdown artifacts are rendered as escaped plain text, never interpreted as HTML. See `design.md` and `architecture.md` for detail. |
| **Provider outage** | `generate_with_fallback` walks a configurable provider order and returns a clear 503 with actionable detail (e.g. "is `ollama serve` running?") rather than a generic 500. |

## 2. User flows
1. **Ask a grounded question** → user opens/creates a session → types a
   product/growth question → assistant retrieves relevant transcript
   chunks → answers with inline guest attribution → sources shown as
   chips under the message.
2. **Request an essay** → user asks (or explicitly selects the Ship
   30/30 skill) → assistant retrieves relevant chunks on the topic →
   produces a ~1250-word structured essay grounded in those chunks.
3. **Request an artifact** → user asks for a doc/page/artifact →
   assistant produces Markdown or HTML → Artifact Viewer panel opens
   automatically showing the rendered result, sandboxed.
4. **Switch models** → operator sets `LLM_PROVIDER` (and optionally
   `PROVIDER_FALLBACK_ORDER`) in `.env` → restart → UI's provider badge
   and every response's `provider_used` field reflect the change with
   no code edits.
5. **Operational check** → `/health` reports DB connectivity, index
   status + chunk count, and LLM reachability in one call.

## 3. Acceptance criteria
- [ ] A fresh clone + `docker compose up --build` (with Ollama running
      on the host and a model pulled) serves a working chat at
      `localhost:3000` backed by `localhost:8000`.
- [ ] Asking a specific, well-covered product/growth question returns a
      `grounded: true` response with ≥1 source citation.
- [ ] Asking something absent from the corpus returns a graceful
      "couldn't find grounded material" response, not a hallucinated
      answer, and not an error.
- [ ] Requesting an essay produces a Markdown document close to 1250
      words with headings, bullets, and a clear takeaway section.
- [ ] Requesting an artifact opens the Artifact Viewer with rendered
      content; any HTML artifact cannot execute embedded scripts.
- [ ] Killing Ollama mid-session causes `/chat` to return HTTP 503 with
      an actionable message, not a crash or hang.
- [ ] Switching `LLM_PROVIDER` to `anthropic` or `openai` (with a valid
      key) works without any code change.
- [ ] All automated tests in `backend/tests/` pass.

## 4. Implementation plan (as executed)
1. Backend scaffold: config, DB models/session layer, logging.
2. RAG: ingestion (parse/chunk/index) + TF-IDF retriever.
3. LLM provider abstraction with fallback.
4. Skills: grounded Q&A, Ship 30/30 essay, artifact generation.
5. Orchestrator/router tying skills together.
6. API routers: health, sessions, chat, artifacts; wire into FastAPI app
   with request-ID middleware and global exception handling.
7. Automated tests (health, sessions/persistence, retrieval, routing).
8. Frontend: chat UI + sandboxed Artifact Viewer.
9. Deployment: Dockerfiles, docker-compose, `.env.example`, ingestion
   script.
10. Documentation: README, PRD (this doc), design.md, architecture.md.
