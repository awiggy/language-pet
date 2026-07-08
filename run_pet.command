#!/bin/zsh
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -x ".venv/bin/python" ]; then
  echo "Missing .venv/bin/python"
  exit 1
fi

nohup ".venv/bin/python" "src/desk_pet_v2.py" >/tmp/english-pet-v2.log 2>&1 &
exit 0
