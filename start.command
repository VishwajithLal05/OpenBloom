#!/bin/sh
# Sets OpenBloom up the first time, then starts it.
set -e
cd "$(dirname "$0")"
PYTHON=""
for name in python3.14 python3.13 python3.12 python3.11 python3 python; do
  if command -v "$name" >/dev/null 2>&1 && "$name" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then PYTHON="$name"; break; fi
done
if [ -z "$PYTHON" ]; then
  echo "OpenBloom needs Python 3.11 or newer. Get it from https://www.python.org/downloads/ and run this again."
  exit 1
fi
if [ ! -f .venv/openbloom-ready ] || [ pyproject.toml -nt .venv/openbloom-ready ]; then
  echo "Setting up OpenBloom. This takes a minute the first time."
  "$PYTHON" -m venv .venv
  # Text recognition isn't made for every system. OpenBloom works without it.
  .venv/bin/python -m pip install --quiet --disable-pip-version-check --only-binary tesserocr -e ".[pictures]" 2>/dev/null ||
    .venv/bin/python -m pip install --quiet --disable-pip-version-check -e .
  touch .venv/openbloom-ready
fi
exec .venv/bin/python -m openbloom "$@"
