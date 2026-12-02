#!/usr/bin/env bash
# Собирает архив для переноса на сервер. Секреты, окружение и сборки внутрь не кладёт.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p release
STAMP="$(date -u +%Y%m%d)"
ARCHIVE="$ROOT/release/ritual-crm-${STAMP}.tar.gz"

tar -czf "$ARCHIVE" \
  --exclude-vcs \
  --exclude './.venv' \
  --exclude './.env' \
  --exclude './frontend/node_modules' \
  --exclude './frontend/dist' \
  --exclude './backend/media' \
  --exclude './backend/staticfiles' \
  --exclude './release' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude '.DS_Store' \
  -C "$ROOT" .

echo "$ARCHIVE"
