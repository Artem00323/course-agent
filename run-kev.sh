#!/bin/sh
# Launch one pinned model at a time. Use downloaded release assets if present.
set -eu
cd "$(dirname "$0")"
case "${1:-}" in
  kev-0.8b) port=8009 ;;
  kev-4b) port=8010 ;;
  *) echo "Usage: ./run-kev.sh kev-0.8b | kev-4b" >&2; exit 2 ;;
esac
run="jaredpalmer/$1@v1.0"
if [ -f ".kev/weights/$1/head.pt" ]; then run="$(pwd)/.kev/weights/$1"; fi
if [ ! -d .kev/src ]; then
  git clone --depth 1 --branch kev-1.0 https://github.com/jaredpalmer/kev.git .kev/src
fi
cd .kev/src
if [ ! -x .venv/bin/python ] || [ ! -f .venv/bin/uvicorn ]; then
  uv sync --frozen --extra serve --python 3.12
fi
exec .venv/bin/python -m kev.serve --run "$run" --host 127.0.0.1 --port "$port"
