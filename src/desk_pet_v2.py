"""Desk Pet v2

A cleaned-up local migration of the Windows desk pet prototype.

Goals for this stage:
1. Remove the hard-coded API key.
2. Split prompt behavior into quick/explain modes.
3. Keep the original clipboard -> translate -> bubble loop intact.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
import urllib.request
from dataclasses import dataclass
from pathlib import Path

try:
    import pyperclip
except ImportError:  # pragma: no cover - depends on local environment
    pyperclip = None

API_URL = "https://api.deepseek.com/v1/chat/completions"
DEFAULT_MODEL = "deepseek-chat"
MAX_INPUT_CHARS = 1200
MIN_TRIGGER_INTERVAL_SECONDS = 1.5
STARTUP_HINT = "英语桌宠已启动。复制英文会自动速读翻译；双击我可以预览气泡，右键关闭。"
LOADING_MESSAGE = "已读取剪贴板，正在翻译…"
CLIPBOARD_MISSING_MESSAGE = "当前环境缺少剪贴板依赖，暂时无法自动读取复制内容。"

QUICK_PROMPT = (
    "你是简洁的英语老师。"
    "用户正在快速阅读英文内容。"
    "请只返回：1.中文翻译 2.一句要点。"
    "控制在60字内，优先保证阅读不中断。"
)

EXPLAIN_PROMPT = (
    "你是简洁的英语老师。"
    "请用中文解释这段英文，并按顺序返回："
    "1.中文翻译 2.难点词或短语 3.一句简短解释。"
    "必要时可补一个很短的例句，总长度控制在140字内。"
)


class MissingAPIKeyError(RuntimeError):
    """Raised when no API key is available in the environment."""


@dataclass
class TranslationResult:
    mode: str
    text: str


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PET_TRANSPARENT_COLOR = "#010101"
BUBBLE_TRANSPARENT_COLOR = "#010102"
LOG_PATH = Path("/tmp/english-pet-v2.log")
PID_PATH = Path("/tmp/english-pet-v2.pid")

logging.basicConfig(
    filename=LOG_PATH,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def _load_api_key_from_env_file() -> str:
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return ""

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() == "DEEPSEEK_API_KEY":
            return value.strip().strip("\"'")

    return ""


def _normalize_explain_line(line: str) -> str:
    numbered = re.sub(r"^\s*[1-4][\.\、]\s*", "", line).strip()

    label_map = [
        ("翻译", ["中文翻译", "翻译", "译文"]),
        ("难点", ["难点词或短语", "难点词", "短语", "词汇难点", "难点"]),
        ("说明", ["简短解释", "解释", "说明", "要点解释"]),
        ("例句", ["例句"]),
    ]

    for canonical, aliases in label_map:
        for alias in aliases:
            if numbered.startswith(f"{alias}：") or numbered.startswith(f"{alias}:"):
                content = numbered[len(alias) + 1 :].strip()
                if content.startswith(f"{canonical}：") or content.startswith(f"{canonical}:"):
                    content = content[len(canonical) + 1 :].strip()
                return f"{canonical}：{content}" if content else f"{canonical}："

    return numbered


def format_result_text(mode: str, text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        return "这次没有拿到有效结果。"

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    if not lines:
        return cleaned

    if mode == "quick":
        return "\n".join(lines[:2])

    if mode == "explain":
        normalized: list[str] = []
        for line in lines:
            normalized_line = _normalize_explain_line(line)
            if normalized_line:
                normalized.append(normalized_line)
        return "\n\n".join(normalized[:4])

    return cleaned


def setup_window_background(
    window: tk.Tk | tk.Toplevel,
    transparent_color: str,
    fallback_bg: str,
) -> str:
    try:
        window.attributes("-transparentcolor", transparent_color)
        window.configure(bg=transparent_color)
        return transparent_color
    except tk.TclError:
        pass

    try:
        window.attributes("-transparent", True)
        window.configure(bg="systemTransparent")
        return "systemTransparent"
    except tk.TclError:
        pass

    window.configure(bg=fallback_bg)
    try:
        window.attributes("-alpha", 0.96)
    except tk.TclError:
        pass
    return fallback_bg


class DeepSeekClient:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL) -> None:
        self.api_key = api_key
        self.model = model

    def translate(self, text: str, mode: str) -> TranslationResult:
        prompt = EXPLAIN_PROMPT if mode == "explain" else QUICK_PROMPT
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": text[:2000]},
                ],
                "max_tokens": 220 if mode == "explain" else 120,
                "temperature": 0.4 if mode == "quick" else 0.6,
            }
        ).encode()

        request = urllib.request.Request(API_URL, data=payload)
        request.add_header("Content-Type", "application/json")
        request.add_header("Authorization", f"Bearer {self.api_key}")

        with urllib.request.urlopen(request, timeout=12) as response:
            body = json.loads(response.read())
            content = body["choices"][0]["message"]["content"]
            return TranslationResult(mode=mode, text=format_result_text(mode, content))


def load_api_key() -> str:
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        api_key = _load_api_key_from_env_file()
    if not api_key:
        raise MissingAPIKeyError("Missing DEEPSEEK_API_KEY")
    return api_key


def show_startup_error(message: str) -> None:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror("桌宠式英语助手 v2", message)
    root.destroy()


class DeskPet:
    def __init__(self) -> None:
        self._claim_single_instance()
        logging.info("desk_pet_start pid=%s", os.getpid())
        self.client = DeepSeekClient(load_api_key())
        self.last_clipboard_text = ""
        self.current_text = ""
        self.last_trigger_at = 0.0
        self.bubble_win: tk.Toplevel | None = None
        self.ui_queue: queue.Queue[tuple] = queue.Queue()

        self.win = tk.Tk()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.window_bg = setup_window_background(
            self.win,
            transparent_color=PET_TRANSPARENT_COLOR,
            fallback_bg="#111827",
        )
        self.win.geometry(
            "+%d+%d"
            % (
                self.win.winfo_screenwidth() - 100,
                self.win.winfo_screenheight() - 160,
            )
        )

        self._build_pet()
        self._bind_events()
        self._show_startup_hint()
        self._drain_ui_queue()
        self._poll_clipboard()
        self.win.mainloop()

    def _run_on_ui(self, func, *args) -> None:
        self.ui_queue.put((func, args))

    def _drain_ui_queue(self) -> None:
        while True:
            try:
                func, args = self.ui_queue.get_nowait()
            except queue.Empty:
                break

            try:
                logging.info(
                    "ui_callback_start func=%s",
                    getattr(func, "__name__", repr(func)),
                )
                func(*args)
                logging.info(
                    "ui_callback_done func=%s",
                    getattr(func, "__name__", repr(func)),
                )
            except Exception:
                logging.exception(
                    "ui_callback_failed func=%s",
                    getattr(func, "__name__", repr(func)),
                )

        self.win.after(120, self._drain_ui_queue)

    def _start_translation_request(self, text: str, mode: str) -> None:
        self._set_pet_state("loading")
        logging.info("start_translation mode=%s chars=%s", mode, len(text))
        if mode == "quick":
            self._show_message(LOADING_MESSAGE)
        threading.Thread(
            target=self._perform_translation,
            args=(text, mode),
            daemon=True,
        ).start()

    def _build_pet(self) -> None:
        self.cv = tk.Canvas(
            self.win,
            width=72,
            height=72,
            bg=self.window_bg,
            highlightthickness=0,
        )
        self.cv.pack()

        self.body = self.cv.create_oval(8, 10, 64, 66, fill="#8b8cfc", outline="")
        self.eye_l = self.cv.create_oval(24, 24, 32, 32, fill="white", outline="")
        self.eye_r = self.cv.create_oval(40, 24, 48, 32, fill="white", outline="")
        self.cv.create_oval(26, 26, 30, 30, fill="#1a1b1e", outline="")
        self.cv.create_oval(42, 26, 46, 30, fill="#1a1b1e", outline="")
        self.mouth = self.cv.create_arc(
            32,
            34,
            40,
            42,
            start=0,
            extent=-180,
            style=tk.ARC,
            outline="white",
            width=2,
        )

    def _claim_single_instance(self) -> None:
        if PID_PATH.exists():
            try:
                previous_pid = int(PID_PATH.read_text(encoding="utf-8").strip())
                if previous_pid and previous_pid != os.getpid():
                    os.kill(previous_pid, signal.SIGTERM)
                    logging.info("terminated_previous_instance pid=%s", previous_pid)
            except Exception:
                logging.exception("terminate_previous_instance_failed")

        PID_PATH.write_text(str(os.getpid()), encoding="utf-8")

    def _bind_events(self) -> None:
        self.drag_x = 0
        self.drag_y = 0
        self.win.bind("<Button-1>", self._drag_start)
        self.win.bind("<Double-Button-1>", self._show_demo_result)
        self.win.bind("<B1-Motion>", self._drag_move)
        self.win.bind("<Button-3>", lambda _event: self.win.destroy())

    def _drag_start(self, event: tk.Event) -> None:
        self.drag_x = event.x
        self.drag_y = event.y

    def _drag_move(self, event: tk.Event) -> None:
        x = self.win.winfo_x() + event.x - self.drag_x
        y = self.win.winfo_y() + event.y - self.drag_y
        self.win.geometry("+%d+%d" % (x, y))

    def _poll_clipboard(self) -> None:
        try:
            if pyperclip is None:
                self._set_pet_state("error")
                self._show_error_message(CLIPBOARD_MISSING_MESSAGE, recover=False)
                self.win.after(5000, self._poll_clipboard)
                return
            text = pyperclip.paste()
            candidate = text.strip()
            if (
                candidate
                and candidate != self.last_clipboard_text
                and len(candidate) > 3
                and any("a" <= ch.lower() <= "z" for ch in candidate)
            ):
                now = time.monotonic()
                if now - self.last_trigger_at < MIN_TRIGGER_INTERVAL_SECONDS:
                    self.win.after(2000, self._poll_clipboard)
                    return
                self.last_clipboard_text = candidate
                self.last_trigger_at = now
                self.current_text = candidate[:MAX_INPUT_CHARS]
                logging.info("clipboard_trigger chars=%s", len(self.current_text))
                self._start_translation_request(self.current_text, "quick")
        except Exception:
            logging.exception("clipboard_poll_failed")

        self.win.after(2000, self._poll_clipboard)

    def _perform_translation(self, text: str, mode: str) -> None:
        try:
            result = self.client.translate(text, mode)
            logging.info("translation_success mode=%s text=%r", mode, result.text[:120])
            self._run_on_ui(self._show_bubble, result)
            self._run_on_ui(self._notify_result, result)
            self._run_on_ui(self._set_pet_state, "idle")
        except MissingAPIKeyError:
            logging.exception("translation_missing_key")
            self._run_on_ui(self._set_pet_state, "error")
            self._run_on_ui(
                self._show_error_message,
                "缺少 DEEPSEEK_API_KEY，暂时无法调用翻译。",
                False,
            )
        except Exception as exc:
            logging.exception("translation_failed mode=%s", mode)
            self._run_on_ui(self._set_pet_state, "error")
            self._run_on_ui(self._show_error_message, self._friendly_error_text(exc))

    def _friendly_error_text(self, exc: Exception) -> str:
        text = str(exc).lower()
        if "timed out" in text or "timeout" in text:
            return "这次响应有点慢，我先回到待机。你可以稍后重新复制一次。"
        if "401" in text or "403" in text:
            return "API key 可能无效，检查一下 .env 或环境变量。"
        if "nodename nor servname" in text or "name or service not known" in text:
            return "网络连接似乎有问题，暂时连不上翻译服务。"
        return "翻译请求失败了，我先回到待机。你可以稍后再试。"

    def _set_pet_state(self, state: str) -> None:
        if state == "loading":
            self.cv.itemconfig(self.body, fill="#f59e0b")
            self.cv.coords(self.mouth, 32, 34, 40, 46)
            self.cv.itemconfig(self.mouth, start=0, extent=359)
        elif state == "error":
            self.cv.itemconfig(self.body, fill="#6b7280")
            self.cv.coords(self.mouth, 32, 34, 40, 42)
            self.cv.itemconfig(self.mouth, start=0, extent=-180)
        else:
            self.cv.itemconfig(self.body, fill="#8b8cfc")
            self.cv.coords(self.mouth, 32, 34, 40, 42)
            self.cv.itemconfig(self.mouth, start=0, extent=-180)

    def _show_message(self, text: str) -> None:
        self._show_bubble(TranslationResult(mode="system", text=text))

    def _show_error_message(self, text: str, recover: bool = True) -> None:
        self._show_bubble(TranslationResult(mode="error", text=text))
        if recover:
            self.win.after(5000, lambda: self._set_pet_state("idle"))

    def _show_startup_hint(self) -> None:
        self._show_bubble(
            TranslationResult(
                mode="system",
                text=STARTUP_HINT,
            )
        )

    def _show_demo_result(self, _event: tk.Event | None = None) -> None:
        logging.info("show_demo_result")
        demo = TranslationResult(
            mode="quick",
            text="1. 有趣的是，香料甚至赋予地方菜肴个性。\n2. 香料塑造地方菜特色。",
        )
        self.current_text = "demo"
        self._show_bubble(demo)

    def _notify_result(self, result: TranslationResult) -> None:
        if sys.platform != "darwin" or result.mode == "system":
            return

        title = "英语助手"
        subtitle = "速读翻译完成" if result.mode == "quick" else "解释结果"
        body = result.text.replace('"', "'")[:180]
        script = (
            f'display notification "{body}" '
            f'with title "{title}" subtitle "{subtitle}"'
        )
        try:
            subprocess.run(["osascript", "-e", script], check=False)
        except Exception:
            logging.exception("mac_notification_failed")

    def _show_bubble(self, result: TranslationResult) -> None:
        if self.bubble_win:
            try:
                self.bubble_win.destroy()
            except Exception:
                pass

        bubble = tk.Toplevel(self.win)
        bubble.overrideredirect(True)
        bubble.attributes("-topmost", True)
        bubble.configure(bg="#111827")
        try:
            bubble.attributes("-alpha", 0.98)
        except tk.TclError:
            pass

        x = max(24, self.win.winfo_x() - 240)
        y = max(24, self.win.winfo_y() - 124)
        bubble.geometry("+%d+%d" % (x, y))
        bubble.lift()

        frame = tk.Frame(bubble, bg="#1e1f2b", padx=12, pady=10)
        frame.pack()

        title = {
            "quick": "速读模式",
            "explain": "解释模式",
            "system": "系统提示",
            "error": "需要处理一下",
        }.get(result.mode, "桌宠助手")

        subtitle = {
            "quick": "翻译完成，可以继续阅读",
            "explain": "按需多看一层",
            "system": "当前状态",
            "error": "我先暂停这次请求",
        }.get(result.mode, "")

        tk.Label(
            frame,
            text=title,
            bg="#1e1f2b",
            fg="#8b8cfc",
            font=("Microsoft YaHei", 9, "bold"),
            anchor="w",
        ).pack(fill="x")

        if subtitle:
            tk.Label(
                frame,
                text=subtitle,
                bg="#1e1f2b",
                fg="#8c93a8",
                font=("Microsoft YaHei", 8),
                anchor="w",
            ).pack(fill="x", pady=(2, 0))

        tk.Label(
            frame,
            text=result.text,
            bg="#1e1f2b",
            fg="#c1c2c5",
            font=("Microsoft YaHei", 10),
            wraplength=300,
            justify=tk.LEFT,
            anchor="w",
        ).pack(fill="x", pady=(8, 0))

        if result.mode == "quick" and self.current_text:
            tk.Label(
                frame,
                text="复制新的英文会再次触发",
                bg="#1e1f2b",
                fg="#6f768a",
                font=("Microsoft YaHei", 8),
                anchor="e",
            ).pack(fill="x", pady=(10, 0))

        if result.mode == "error":
            tk.Label(
                frame,
                text="可检查网络、API key 或稍后重试",
                bg="#1e1f2b",
                fg="#6f768a",
                font=("Microsoft YaHei", 8),
                anchor="e",
            ).pack(fill="x", pady=(10, 0))

        if result.mode == "explain":
            tk.Label(
                frame,
                text="结果会停留 8 秒",
                bg="#1e1f2b",
                fg="#6f768a",
                font=("Microsoft YaHei", 8),
                anchor="e",
            ).pack(fill="x", pady=(10, 0))

        self.bubble_win = bubble
        bubble.after(8000, lambda: self._dismiss_bubble(bubble))

    def _dismiss_bubble(self, bubble: tk.Toplevel) -> None:
        try:
            bubble.destroy()
        except Exception:
            pass
        if self.bubble_win is bubble:
            self.bubble_win = None


def main() -> None:
    try:
        DeskPet()
    except MissingAPIKeyError:
        show_startup_error(
            "没有检测到 DEEPSEEK_API_KEY。\n\n"
            "先配置环境变量，再启动桌宠。"
        )


if __name__ == "__main__":
    main()
