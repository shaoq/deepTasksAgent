#!/usr/bin/env bash
# Local startup script for the DeepTasks Agent service.
# Locates the repository root, prints a startup summary, and launches
# the service through the Python entrypoint.

set -euo pipefail

# --- Locate repository root ---------------------------------------------------
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export REPO_ROOT

# --- Apply conservative defaults only when env vars are absent ----------------
: "${DEEPTASKS_HOST:=127.0.0.1}"
: "${DEEPTASKS_PORT:=8000}"
: "${DEEPTASKS_DEBUG:=false}"
export DEEPTASKS_HOST DEEPTASKS_PORT DEEPTASKS_DEBUG

# --- Derive database target label for the summary -----------------------------
DB_TARGET="${DEEPTASKS_DB_URL:-sqlite+aiosqlite:///./deeptasks.db}"

# --- Startup summary ----------------------------------------------------------
echo "=== DeepTasks Agent ==="
echo "  Address : http://${DEEPTASKS_HOST}:${DEEPTASKS_PORT}"
echo "  Debug   : ${DEEPTASKS_DEBUG}"
echo "  DB      : ${DB_TARGET}"
echo "======================="

# --- Launch via the Python console entrypoint ---------------------------------
exec python -m deeptasks.api.app
