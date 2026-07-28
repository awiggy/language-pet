#!/bin/zsh
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -x ".venv/bin/python" ]; then
  echo "Missing .venv/bin/python"
  exit 1
fi

if ".venv/bin/python" -c "import PySide6" >/dev/null 2>&1; then
  ENTRYPOINT="src/qt_desk_pet.py"
else
  ENTRYPOINT="src/desk_pet_v2.py"
fi

nohup ".venv/bin/python" "$ENTRYPOINT" >>/tmp/english-pet-v2.log 2>&1 &
exit 0
