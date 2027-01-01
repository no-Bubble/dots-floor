#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
  exec python3 floors.py serve --open
elif command -v python >/dev/null 2>&1; then
  exec python floors.py serve --open
else
  printf '%s\n' 'Install Python 3 from python.org, then rerun this launcher.' >&2
  exit 1
fi
