"""Language Pet daily launcher for Windows (no console window)."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent
VENV_PYTHON = HERE / ".venv" / "Scripts" / "pythonw.exe"
MAIN_SCRIPT = HERE / "src" / "qt_desk_pet.py"
LOG_DIR = Path(
    os.environ.get("LOCALAPPDATA")
    or os.environ.get("TEMP")
    or os.environ.get("TMP")
    or Path.home()
) / "LanguagePet"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_PATH = LOG_DIR / "english-pet-v2.log"


def fail(reason: str) -> None:
    try:
        LOG_PATH.write_text(
            f"LanguagePet.pyw 启动失败: {reason}\n"
            "首次使用请先双击 run_pet_windows.bat 完成环境准备。\n",
            encoding="utf-8",
        )
    finally:
        raise SystemExit(1)


if not VENV_PYTHON.exists():
    fail(".venv 不存在，请先运行 run_pet_windows.bat")
if not MAIN_SCRIPT.exists():
    fail("src/qt_desk_pet.py 缺失，请检查项目完整性")
creation_flags = 0
if sys.platform == "win32":
    creation_flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS

try:
    subprocess.Popen(
        [str(VENV_PYTHON), str(MAIN_SCRIPT)],
        cwd=str(HERE),
        creationflags=creation_flags,
    )
except OSError as exc:
    fail(f"无法启动桌宠: {exc}")
