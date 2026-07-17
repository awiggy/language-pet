"""
Language Pet — 无窗口启动器
双击此文件直接启动桌宠，零终端窗口。
首次运行请先执行 run_pet_windows.bat 创建虚拟环境并安装依赖。
"""
import subprocess, sys, os
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENV_PYTHON = HERE / ".venv" / "Scripts" / "pythonw.exe"
MAIN_SCRIPT = HERE / "src" / "qt_desk_pet.py"
ENV_FILE = HERE / ".env"
LOG_PATH = Path(os.environ.get("TEMP", os.environ.get("TMP", ""))) / "english-pet-v2.log"


def fail(reason: str) -> None:
    LOG_PATH.write_text(
        f"LanguagePet.pyw 启动失败: {reason}\n"
        "首次使用请先双击 run_pet_windows.bat 完成环境准备。\n",
        encoding="utf-8",
    )
    sys.exit(1)


if not VENV_PYTHON.exists():
    fail(".venv 不存在，请先运行 run_pet_windows.bat")
if not MAIN_SCRIPT.exists():
    fail("src/qt_desk_pet.py 缺失，请检查项目完整性")
if not ENV_FILE.exists():
    fail(".env 不存在，请复制 .env.example 并填入 DEEPSEEK_API_KEY")

try:
    subprocess.Popen(
        [str(VENV_PYTHON), str(MAIN_SCRIPT)],
        cwd=str(HERE),
        creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
        if sys.platform == "win32"
        else 0,
    )
except OSError as exc:
    fail(f"无法启动桌宠进程: {exc}")
