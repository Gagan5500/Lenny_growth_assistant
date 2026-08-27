#!/usr/bin/env bash
# Clones (or refreshes) Lenny's Podcast transcript archive into ./data,
# then builds the retrieval index. Safe to re-run any time — full rebuild,
# idempotent.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="$ROOT_DIR/data"
REPO_DIR="$DATA_DIR/lennys-podcast-transcripts"
REPO_URL="https://github.com/ChatPRD/lennys-podcast-transcripts.git"

mkdir -p "$DATA_DIR"

if [ -d "$REPO_DIR/.git" ]; then
  echo "Refreshing existing transcript repo..."
  git -C "$REPO_DIR" pull --ff-only
else
  echo "Cloning transcript repo..."
  rm -rf "$REPO_DIR"
  git clone --depth 1 "$REPO_URL" "$REPO_DIR"
fi

echo "Building retrieval index..."
cd "$ROOT_DIR/backend"
export TRANSCRIPTS_DIR="$REPO_DIR/episodes"
export INDEX_PATH="$DATA_DIR/index"
python -m app.rag.ingest

echo "Done. Index written to $DATA_DIR/index"
