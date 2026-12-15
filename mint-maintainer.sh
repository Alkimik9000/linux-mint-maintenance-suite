#!/usr/bin/env bash
# Thin launcher for the stdlib Python maintenance engine.
# Keeps CLI compatibility: `bash mint-maintainer.sh [dry-run]`
#
# Legacy monolithic script preserved at: legacy/mint-maintainer.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="${ROOT}${PYTHONPATH:+:$PYTHONPATH}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required (Linux Mint 22 / Ubuntu 24.04 ship it)." >&2
  exit 127
fi

exec python3 -m mint_maintainer "$@"
