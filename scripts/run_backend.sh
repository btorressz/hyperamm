#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../backend"
exec python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers --timeout-graceful-shutdown 30
