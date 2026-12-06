#!/usr/bin/env bash
set -euo pipefail

DSN="${1:-${CORE_DATABASE_URL:-${DATABASE_URL:-postgresql://postgres@127.0.0.1:5432/toptovar_test}}}"
PYTHONPATH="${PYTHONPATH:-services}" python -m core.devtools.bootstrap_stand --dsn "$DSN"
