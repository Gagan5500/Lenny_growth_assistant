# Agent Transcripts

This folder is where **your** coding-agent session logs go — the record of
how you (and whichever AI coding tool you used: Claude, Codex, Cursor,
Devin, etc.) built this project, per deliverable #6 of the assignment.

## What to include

- Full or lightly-trimmed transcripts of your coding-agent sessions.
- Explicitly include **failed attempts** and how you diagnosed/corrected
  them — the assignment specifically asks for this, and it's the part
  that shows judgment, not just output.
- One file per session is fine, e.g.:
  - `01-scaffold-backend.md`
  - `02-rag-ingestion-debugging.md`
  - `03-frontend-artifact-viewer.md`
  - `04-docker-compose-fixes.md`

## Before committing

**Scrub every file for secrets first.** Search for and remove:
- API keys (Anthropic, OpenAI, etc.)
- Database connection strings with real credentials
- Any `.env` contents that leaked into a pasted terminal session

A quick pass:
```bash
grep -rniE "sk-ant-|sk-proj-|postgresql://[^@]+:[^@]+@|api[_-]?key" agent-transcripts/
```
Replace anything that matches with `<REDACTED>` before pushing.

## Note on this submission

This project's initial implementation was built with Claude (Sonnet) in an
agentic chat session. Export or paste that session's transcript here,
redacted per the above, before you submit.
