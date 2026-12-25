#!/bin/sh
# Launch one pinned model at a time. Use downloaded release assets if present.
set -eu
cd "$(dirname "$0")"
case "${1:-}" in
  kev-0.8b) port=8009; base=0.8 ;;
  kev-4b) port=8010; base=4 ;;
  *) echo "Usage: ./run-kev.sh kev-0.8b | kev-4b" >&2; exit 2 ;;
esac
run="jaredpalmer/$1@v1.0"
if [ -f ".kev/weights/$1/head.pt" ]; then run="$(pwd)/.kev/weights/$1"; fi
if [ ! -d .kev/src ]; then
  git clone --depth 1 --branch kev-1.0 https://github.com/jaredpalmer/kev.git .kev/src
fi
entry=kev.serve
if [ -f ".kev/weights/$1/head.pt" ] && ls ".kev/hub/models--Qwen--Qwen3.5-${base}B-Base/snapshots/"*/config.json >/dev/null 2>&1; then
  export HF_HUB_CACHE="$(pwd)/.kev/hub"
  export HF_HUB_OFFLINE=1
  entry=offline_kev
fi
if [ "${COURSE_KEV_BITS:-}" = 4 ]; then
  export KEV_BACKEND=mlx
  entry=offline_kev
fi
if [ "$entry" = offline_kev ]; then export PYTHONPATH="$(pwd)"; fi
cd .kev/src
if [ ! -x .venv/bin/python ] || [ ! -f .venv/bin/uvicorn ]; then
  uv sync --frozen --extra serve --python 3.12
fi
exec .venv/bin/python -m "$entry" --run "$run" --host 127.0.0.1 --port "$port"
