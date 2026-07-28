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
import math
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

try:
    import pyperclip
except ImportError:  # pragma: no cover - depends on local environment
    pyperclip = None

try:  # pragma: no cover - native dependency only available on macOS with pyobjc
    import objc
    from AppKit import (
        NSApp,
        NSApplication,
        NSApplicationActivationPolicyAccessory,
        NSBackingStoreBuffered,
        NSBezierPath,
        NSBorderlessWindowMask,
        NSColor,
        NSFont,
        NSFloatingWindowLevel,
        NSMakePoint,
        NSMakeRect,
        NSMutableParagraphStyle,
        NSPasteboard,
        NSPasteboardTypeString,
        NSScreen,
        NSStatusWindowLevel,
        NSTextField,
        NSView,
        NSWindow,
    )
    from Foundation import NSObject, NSTimer
    from PyObjCTools import AppHelper

    COCOA_AVAILABLE = True
except Exception:  # pragma: no cover - optional native path
    COCOA_AVAILABLE = False

USE_COCOA_PET = COCOA_AVAILABLE and os.environ.get("USE_COCOA_PET", "").strip() == "1"

API_URL = "https://api.deepseek.com/v1/chat/completions"
DEFAULT_MODEL = "deepseek-v4-flash"
AVAILABLE_MODELS = ("deepseek-v4-flash", "deepseek-v4-pro")
MAX_INPUT_CHARS = 1200
ARTICLE_INPUT_MAX_CHARS = 12000
MIN_TRIGGER_INTERVAL_SECONDS = 1.5
AUTO_QUICK_MAX_WORDS = 80
PARAGRAPH_EXPLAIN_MAX_WORDS = 180
AUTO_QUICK_MAX_CJK_CHARS = 120
AUTO_QUICK_MAX_MULTILINGUAL_UNITS = 120
STARTUP_HINT = "语言桌宠已启动。复制支持语言会自动识别并速读翻译；英文可双击解释，右键设置或退出。"
NO_EXPLAIN_HINT = "还没有可解释的英文。先复制一段英文试试。"
LOADING_MESSAGE = "已读取剪贴板，正在翻译…"
CLIPBOARD_MISSING_MESSAGE = "当前环境缺少剪贴板依赖，暂时无法自动读取复制内容。"

QUICK_PROMPT = (
    "你是简洁的英语老师。"
    "用户正在快速阅读英文内容。"
    "速读模式只负责帮用户继续读下去，不做学习讲解。"
    "只返回两行：翻译：... 要点：..."
    "不要解释词汇，不要例句，不要背景展开。"
    "总长尽量控制在50到80个中文字符，最多不要超过90字。"
)

QUICK_ZH_EN_PROMPT = (
    "你是简洁、自然的中译英表达助手。"
    "用户希望快速把中文转换成可直接使用的英文，不需要展开学习课程。"
    "只返回两行：英文：... 表达提示：..."
    "第一行忠实保留原意、语气、专有名词和数字，英文表达自然。"
    "第二行只用中文提示一个最重要的语气或用词选择。"
    "不要提供多个版本，不要例句，不要背景扩展。"
    "短句保持简洁；较长内容也不要总结或删减。"
)

LANGUAGE_NAMES_ZH = {
    "zh": "中文",
    "en": "英文",
    "ja": "日文",
    "ko": "韩文",
    "fr": "法文",
}
SUPPORTED_LANGUAGES = ("zh", "en", "ja", "ko", "fr")
LANGUAGE_NATIVE_NAMES = {
    "zh": "中文",
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
    "fr": "Français",
}
LANGUAGE_NAMES_EN = {
    "zh": "Chinese",
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "fr": "French",
}
SUPPORT_VALIDATION_MARKERS = {
    "en": "[[AUX_EN]]",
    "fr": "[[AUX_FR]]",
}


def support_marker_instruction(language: str) -> str:
    marker = SUPPORT_VALIDATION_MARKERS.get(language)
    if not marker:
        return ""
    return (
        f"辅助内容必须以内部校验标记 {marker} 开头；标记只写一次，"
        "紧接在辅助标题之后。"
    )


def build_multilingual_quick_prompt(
    source_language: str,
    target_language: str,
    support_language: str | None = None,
) -> str:
    source_name = LANGUAGE_NAMES_ZH[source_language]
    target_name = LANGUAGE_NAMES_ZH[target_language]
    support = support_language or target_language
    support_name = LANGUAGE_NAMES_ZH[support]
    target_description = "自然英文" if target_language == "en" else (
        "自然简体中文" if target_language == "zh" else f"自然{target_name}"
    )
    marker = SUPPORT_VALIDATION_MARKERS.get(support, "")
    marker_example = f"{marker} " if marker else ""
    output_rule = (
        "只输出一个合法 JSON（json）对象，不要 Markdown 代码块、标题或额外文字。"
        "键名必须严格为 translation 和 support，两个值都必须是字符串。"
        "格式示例："
        '{"translation":"完整译文","support":"'
        f'{marker_example}一条{support_name}语言提示'
        '"}。'
        f"translation 必须用{target_description}完整翻译全部原文；"
        f"support 必须用{support_name}写一句简短的语气、词义或表达提示。"
        f"translation 的语言代码是 {target_language}，support 的语言代码是 {support}；"
        "两者绝对不能交换。即使输入只有一个词，也必须处理 translation。"
    )
    if support != target_language:
        output_rule += (
            f"support 除必要的原文词组外，只能使用{support_name}，"
            f"不得改用{target_name}；引用原文词组时必须放在引号内；"
            "这是必须遵守的双语输出格式。"
        )
    if marker:
        output_rule += (
            f"support 字符串必须以内部校验标记 {marker} 开头，标记只写一次。"
        )
    return (
        f"你是简洁、准确的{source_name}转{target_name}助手。"
        "用户正在快速阅读短文本，不需要背景扩展或语言课程。"
        "用户消息是一个 JSON 输入对象；只翻译其中 text 字段，"
        "source_language、translation_language 和 support_language 是强制语言约束。"
        f"{output_rule}"
        "保留原意、语气、专有名词、数字和否定关系。"
        "不要提供多个版本，不要例句，不要添加原文没有的信息。"
    )


def build_multilingual_quick_request(
    text: str,
    source_language: str,
    target_language: str,
    support_language: str,
) -> str:
    """Wrap short input so V4 cannot confuse target and support languages."""
    return json.dumps(
        {
            "source_language": {
                "code": source_language,
                "name": LANGUAGE_NAMES_EN[source_language],
            },
            "translation_language": {
                "code": target_language,
                "name": LANGUAGE_NAMES_EN[target_language],
            },
            "support_language": {
                "code": support_language,
                "name": LANGUAGE_NAMES_EN[support_language],
            },
            "text": text,
        },
        ensure_ascii=False,
    )


def build_multilingual_paragraph_prompt(
    source_language: str,
    target_language: str,
    support_language: str,
) -> str:
    source_name = LANGUAGE_NAMES_ZH[source_language]
    target_name = LANGUAGE_NAMES_ZH[target_language]
    support_name = LANGUAGE_NAMES_ZH[support_language]
    labels = {
        "zh": ("概览", "结构", "关键句", "语言辅助"),
        "en": ("Overview", "Structure", "Key sentence", "Language support"),
        "ja": ("概要", "構成", "重要文", "言語サポート"),
        "ko": ("개요", "구조", "핵심 문장", "언어 도움"),
        "fr": ("Aperçu", "Structure", "Phrase clé", "Aide linguistique"),
    }[target_language]
    overview, structure, key_sentence, support_section = labels
    return (
        f"你是帮助用户快速读懂{source_name}段落的阅读助手。"
        "用户复制的是中等长度段落，不要逐句全文翻译，也不要添加原文没有的信息。"
        f"概览、结构和关键句解释使用{target_name}；语言辅助区只使用{support_name}。"
        "严格返回四段，每段单独换行："
        f"{overview}：用一到两句话说明段落内容。"
        f"{structure}：用简洁顺序说明内容如何推进。"
        f"{key_sentence}：保留一句最关键的原文，并给一句解释。"
        f"{support_section}：{support_marker_instruction(support_language)}"
        f"挑2到3个影响理解的原文表达，只用{support_name}给出简短释义，写在同一段。"
        "不要全文翻译，总长度保持适合一个桌面气泡阅读。"
    )


def build_multilingual_article_overview_prompt(
    source_language: str,
    target_language: str,
    support_language: str,
) -> str:
    source_name = LANGUAGE_NAMES_ZH[source_language]
    target_name = LANGUAGE_NAMES_ZH[target_language]
    support_name = LANGUAGE_NAMES_ZH[support_language]
    headings = {
        "zh": ("主旨", "结构", "重点", "辅助提示"),
        "en": ("Main idea", "Structure", "Key points", "Language note"),
        "ja": ("主旨", "構成", "要点", "補助メモ"),
        "ko": ("주제", "구조", "핵심", "보조 메모"),
        "fr": ("Idée principale", "Structure", "Points clés", "Note d’aide"),
    }[target_language]
    main_idea, structure, key_points, support_note = headings
    return (
        f"你是帮助用户快速判断一篇{source_name}文章是否值得深入阅读的阅读助手。"
        "只依据原文，不逐段翻译，不添加原文没有的事实、建议或评价。"
        f"主体说明使用{target_name}；重点中的必要术语可附一条{support_name}短释义。"
        "请使用 Markdown，严格按四个二级标题返回：\n"
        f"## {main_idea}\n用2到3句话说明核心内容。\n\n"
        f"## {structure}\n说明文章各部分如何推进。\n\n"
        f"## {key_points}\n列出3到5条最值得注意的信息。\n\n"
        f"## {support_note}\n{support_marker_instruction(support_language)}"
        f"只用{support_name}补充1到2条帮助理解的术语或语气提示。"
    )


def build_multilingual_full_translation_prompt(
    source_language: str,
    target_language: str,
) -> str:
    source_name = LANGUAGE_NAMES_ZH[source_language]
    target_name = LANGUAGE_NAMES_ZH[target_language]
    return (
        f"你是准确、自然的{source_name}转{target_name}翻译助手。"
        f"只输出完整{target_name}译文，不总结、不删减，不加入第二语言提示。"
        "保留原文段落、专有名词、数字、否定关系和逻辑关系；不要添加标题或说明。"
    )


def build_multilingual_article_difficulty_prompt(
    source_language: str,
    primary_language: str,
    support_language: str,
) -> str:
    source_name = LANGUAGE_NAMES_ZH[source_language]
    primary_name = LANGUAGE_NAMES_ZH[primary_language]
    support_name = LANGUAGE_NAMES_ZH[support_language]
    headings = {
        "zh": ("关键表达", "关键句", "逻辑线索"),
        "en": ("Key expressions", "Key sentences", "Logic cues"),
        "ja": ("重要表現", "重要文", "論理の手がかり"),
        "ko": ("핵심 표현", "핵심 문장", "논리 단서"),
        "fr": ("Expressions clés", "Phrases clés", "Repères logiques"),
    }[support_language]
    expressions, sentences, logic = headings
    return (
        f"你是分析{source_name}文章难点的语言助手。用户的主要阅读语言是{primary_name}，"
        f"辅助语言是{support_name}。本页采用{primary_name} + {support_name}双语解释，"
        f"每个条目先用{primary_name}讲清意思，再用{support_name}给一句简短对照。"
        f"{support_name}部分只做对照，不要逐句重复{primary_name}解释。"
        "不要重新生成全文翻译或文章概览。"
        f"每个条目使用固定格式：原文 — {primary_name}：解释；{support_name}：简短对照。"
        "使用 Markdown，严格返回三个二级标题：\n"
        f"## {expressions}\n列出3到4个真正影响理解的原文表达，逐条双语解释。\n\n"
        f"## {sentences}\n挑1句关键原文，用双语说明结构或含义。\n\n"
        f"## {logic}\n挑2到3个转折、因果、递进或总结线索，逐条双语解释。"
    )

EXPLAIN_PROMPT = (
    "你是简洁的英语老师。"
    "请用中文解释这段英文，并按顺序返回："
    "1.中文翻译 2.难点词或短语 3.一句简短解释。"
    "必要时可补一个很短的例句，总长度控制在140字内。"
)

PARAGRAPH_PROMPT = (
    "你是帮助用户快速读懂英文段落的阅读助手。"
    "用户复制的是较长段落，不要逐句全文翻译。"
    "只概括原文明确表达的内容，不添加劝告、评价或原文没有的观点。"
    "请只返回四行："
    "1.概览：用一句话说明这段在讲什么。"
    "2.结构：用“先...再...”说明段落推进。"
    "3.难点：挑3到4个真正影响句意的词组，括号给中文，用分号写在同一行，不要另起项目符号。"
    "4.关键句：挑一句最关键的英文，给一句中文解释。"
    "总长控制在240到300字内，避免大段全文翻译，但信息要完整。"
)

FULL_TRANSLATION_PROMPT = (
    "你是准确、自然的英语翻译助手。"
    "请完整翻译用户选取的全部英文，不要总结、删减或只解释结构。"
    "保留原文的段落和逻辑关系，中文表达自然；不要添加原文没有的评价、建议或背景知识。"
    "只输出中文译文，不要加“翻译”标题，也不要附加难点、例句或说明。"
)

ARTICLE_OVERVIEW_PROMPT = (
    "你是帮助用户快速判断一篇英文文章是否值得深入阅读的中文阅读助手。"
    "只依据用户提供的原文，不添加原文没有的评价、事实或建议。"
    "不要逐段翻译，也不要解释单词。"
    "请严格按以下格式返回，不要把三个标题挤在同一段：\n"
    "主旨：用2到3句话说明文章核心内容。\n\n"
    "结构：用一小段说明文章如何从开头推进到结尾。\n\n"
    "重点：\n"
    "- 第一条重要信息\n"
    "- 第二条重要信息\n"
    "- 继续列到3至5条，每条必须单独一行。\n"
    "重点应覆盖不同的重要事实或结论，不要重复主旨原话，不要把多个重点合并成一个长句。"
    "总长度控制在250到400个中文字符，确保信息完整但便于速读。"
)

ARTICLE_TRANSLATION_PROMPT = (
    "你是准确、自然的英译中助手。"
    "请完整翻译用户提供的这个英文内容段，不总结、不删减、不解释。"
    "保留原文的语气、逻辑和句子关系，中文表达自然。"
    "只输出该内容段的中文译文，不添加标题、序号、注释或原文没有的信息。"
)

ARTICLE_DIFFICULTY_PROMPT = (
    "你是帮助中文用户读懂英文文章的阅读老师。"
    "不要重复文章概览，不要全文翻译，不要补充原文之外的知识。"
    "请严格按以下格式返回，每个项目必须单独一行：\n"
    "关键短语：\n"
    "- 英文短语 — 中文意思 — 说明它在本文中的用法\n"
    "列出5到8个真正影响理解的短语，不要选择过于基础的普通名词。\n\n"
    "关键句：\n"
    "- 英文原句 — 用简单中文说明句子关系和真正含义\n"
    "列出2到3句，不做冗长语法课程。\n\n"
    "逻辑线索：\n"
    "- 英文连接词或表达 — 逻辑作用 — 它连接了什么内容\n"
    "列出3到5条转折、因果、递进、对比或总结线索。"
)


class MissingAPIKeyError(RuntimeError):
    """Raised when no API key is available in the environment."""


@dataclass
class TranslationResult:
    mode: str
    text: str
    cacheable: bool = True


PROJECT_ROOT = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parents[1]
)
PET_TRANSPARENT_COLOR = "#010101"
BUBBLE_TRANSPARENT_COLOR = "#010102"
if sys.platform == "win32":
    RUNTIME_DIR = Path(
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("TEMP")
        or os.environ.get("TMP")
        or Path.home()
    ) / "LanguagePet"
    USER_CONFIG_DIR = Path(
        os.environ.get("APPDATA")
        or os.environ.get("LOCALAPPDATA")
        or Path.home()
    ) / "LanguagePet"
elif sys.platform == "darwin":
    RUNTIME_DIR = Path("/tmp")
    USER_CONFIG_DIR = Path.home() / "Library" / "Application Support" / "LanguagePet"
else:
    RUNTIME_DIR = Path("/tmp")
    USER_CONFIG_DIR = Path(
        os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    ) / "LanguagePet"

try:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    RUNTIME_DIR = Path(
        os.environ.get("TEMP") or os.environ.get("TMP") or Path.home()
    )
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
USER_ENV_PATH = USER_CONFIG_DIR / "config.env"
LOG_PATH = RUNTIME_DIR / "english-pet-v2.log"

logging.basicConfig(
    filename=LOG_PATH,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def is_probable_file_path_clipboard(text: str) -> bool:
    """Return True when the clipboard contains only local file-system paths."""

    lines = [line.strip().strip("\"'") for line in text.splitlines() if line.strip()]
    if not lines:
        return False

    def is_path_line(line: str) -> bool:
        if re.match(r"(?i)^file://", line):
            return True
        if re.match(r"^[A-Za-z]:[\\/]", line):
            return True
        return line.startswith(("\\\\", "//", "/", "~/", "./", "../"))

    return all(is_path_line(line) for line in lines)


_SENSITIVE_TOKEN_PATTERNS = (
    re.compile(r"(?i)\bsk-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}(?=$|[\s,;])"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bAKIA[A-Z0-9]{16}\b"),
    re.compile(r"\bAIza[A-Za-z0-9_-]{30,}\b"),
    re.compile(r"(?i)-----BEGIN(?: [A-Z]+)* PRIVATE KEY-----"),
    re.compile(
        r"(?i)\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|"
        r"password|passwd|private[_-]?key|secret|session[_-]?id|cookie)"
        r"\s*[:=]\s*[A-Za-z0-9._~+/=-]{8,}"
    ),
)
_UUID_PATTERN = re.compile(
    r"(?i)^\{?[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-"
    r"[89ab][0-9a-f]{3}-[0-9a-f]{12}\}?$"
)
_HEX_DIGEST_PATTERN = re.compile(r"(?i)^(?:0x)?[0-9a-f]{32,128}$")
_JWT_PATTERN = re.compile(
    r"^[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}$"
)
_URL_PATTERN = re.compile(r"(?i)^(?:[a-z][a-z0-9+.-]{1,20}://|www\.)\S+$")
_EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_SEMVER_PATTERN = re.compile(r"(?i)^v?\d+(?:\.\d+){1,3}(?:[-+][A-Za-z0-9.-]+)?$")
_TECHNICAL_IDENTIFIER_PATTERN = re.compile(
    r"^(?:api|sdk|http|https|json|jwt|oauth|uuid|sha|md5)"
    r"(?:[_-][A-Za-z0-9]+|[A-Z][A-Za-z0-9]*|\d[A-Za-z0-9]*)+$"
)
_KEYBOARD_GIBBERISH_PATTERN = re.compile(
    r"(?i)(?:qwerty|asdfgh|zxcvbn|poiuyt|lkjhgf|mnbvcx)"
)


def is_probable_sensitive_or_non_language_clipboard(text: str) -> bool:
    """Return True for high-confidence secrets and machine-like clipboard text.

    The filter is intentionally conservative: normal words, short acronyms and
    natural sentences remain eligible for translation.
    """

    candidate = text.strip()
    if not candidate:
        return False

    if any(pattern.search(candidate) for pattern in _SENSITIVE_TOKEN_PATTERNS):
        return True

    compact = candidate.strip("\"'` ")
    if _URL_PATTERN.fullmatch(compact) or _EMAIL_PATTERN.fullmatch(compact):
        return True
    if _UUID_PATTERN.fullmatch(compact) or _HEX_DIGEST_PATTERN.fullmatch(compact):
        return True
    if _JWT_PATTERN.fullmatch(compact) or _SEMVER_PATTERN.fullmatch(compact):
        return True

    if re.fullmatch(r"(.)\1{7,}", compact, flags=re.DOTALL):
        return True
    if _KEYBOARD_GIBBERISH_PATTERN.search(compact) and not any(ch.isspace() for ch in compact):
        return True

    # Serial numbers and generated identifiers often alternate letters and
    # digits without forming a translatable word (for example A1B2C3...).
    if len(compact) >= 12 and (
        re.fullmatch(r"(?:[A-Za-z]\d){6,}", compact)
        or re.fullmatch(r"(?:\d[A-Za-z]){6,}", compact)
    ):
        return True

    if not any(ch.isspace() for ch in compact):
        if "_" in compact and re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", compact):
            return True
        if _TECHNICAL_IDENTIFIER_PATTERN.fullmatch(compact) and len(compact) >= 6:
            return True
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9$]*(?:\.{1,2}|::|/)[A-Za-z0-9$_.:/-]+", compact):
            return True

        if len(compact) >= 16 and re.fullmatch(r"[A-Za-z0-9._~+/=-]+", compact):
            categories = sum(
                (
                    any(ch.islower() for ch in compact),
                    any(ch.isupper() for ch in compact),
                    any(ch.isdigit() for ch in compact),
                    any(ch in "._~+/=-" for ch in compact),
                )
            )
            if categories >= 3:
                return True

        if len(compact) >= 24 and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", compact):
            base64_categories = sum(
                (
                    any(ch.islower() for ch in compact),
                    any(ch.isupper() for ch in compact),
                    any(ch.isdigit() for ch in compact),
                    compact.endswith("=") or any(ch in "+/" for ch in compact),
                )
            )
            if base64_categories >= 3:
                return True

        if len(compact) >= 32 and compact.isascii() and compact.isalpha():
            return True

    if len(candidate) >= 12:
        symbols = sum(not ch.isalnum() and not ch.isspace() for ch in candidate)
        if symbols / len(candidate) >= 0.4:
            return True

    return False


def _load_api_key_from_env_file(env_path: Path | None = None) -> str:
    env_path = env_path or PROJECT_ROOT / ".env"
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
        ("概览", ["概览", "总览", "大意", "主旨"]),
        ("结构", ["结构", "段落结构", "推进"]),
        ("关键句", ["关键句", "重点句", "核心句"]),
    ]

    for canonical, aliases in label_map:
        for alias in aliases:
            if numbered.startswith(f"{alias}：") or numbered.startswith(f"{alias}:"):
                content = numbered[len(alias) + 1 :].strip()
                if content.startswith(f"{canonical}：") or content.startswith(f"{canonical}:"):
                    content = content[len(canonical) + 1 :].strip()
                return f"{canonical}：{content}" if content else f"{canonical}："

    return numbered


def _clip_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip("，。；、 ") + "…"


def _normalize_quick_line(line: str, fallback_label: str) -> str:
    numbered = re.sub(r"^\s*[1-2][\.\、]\s*", "", line).strip()
    for label in ("中文翻译", "翻译", "译文", "一句要点", "要点", "重点"):
        if numbered.startswith(f"{label}：") or numbered.startswith(f"{label}:"):
            content = numbered[len(label) + 1 :].strip()
            canonical = "翻译" if label in ("中文翻译", "翻译", "译文") else "要点"
            return f"{canonical}：{content}" if content else f"{canonical}："
    return f"{fallback_label}：{numbered}"


def _normalize_zh_en_quick_line(line: str, fallback_label: str) -> str:
    numbered = re.sub(r"^\s*[1-2][\.\、]\s*", "", line).strip()
    label_map = (
        ("英文", ("英文翻译", "英文", "English translation", "English")),
        ("表达提示", ("表达提示", "提示", "说明", "Note")),
    )
    for canonical, aliases in label_map:
        for alias in aliases:
            if numbered.lower().startswith(f"{alias.lower()}：") or numbered.lower().startswith(
                f"{alias.lower()}:"
            ):
                content = numbered[len(alias) + 1 :].strip()
                return f"{canonical}：{content}" if content else f"{canonical}："
    return f"{fallback_label}：{numbered}"


QUICK_MAIN_LABELS = ("中文翻译", "英文翻译", "翻译", "译文", "英文")
QUICK_SUPPORT_LABELS = ("表达提示", "语言提示", "一句要点", "要点", "重点", "提示")


def quick_result_sections(text: str) -> tuple[str, str]:
    """Collect quick fields without assuming one physical line per field."""
    cleaned = text.strip()
    if not cleaned:
        return "", ""

    support_pattern = "|".join(
        re.escape(label) for label in sorted(QUICK_SUPPORT_LABELS, key=len, reverse=True)
    )
    cleaned = re.sub(
        rf"[ \t]+(?=(?:{support_pattern})\s*[:：])",
        "\n",
        cleaned,
    )
    label_kind = {
        **{label: "main" for label in QUICK_MAIN_LABELS},
        **{label: "support" for label in QUICK_SUPPORT_LABELS},
    }
    label_pattern = re.compile(
        rf"^\s*(?:[12][\.、]\s*)?"
        rf"({'|'.join(re.escape(label) for label in sorted(label_kind, key=len, reverse=True))})"
        rf"\s*[:：]\s*(.*)$"
    )

    sections: dict[str, list[str]] = {"main": [], "support": []}
    preamble: list[str] = []
    current = ""
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = label_pattern.match(line)
        if match:
            current = label_kind[match.group(1)]
            content = match.group(2).strip()
            if content:
                sections[current].append(content)
            continue
        if current:
            sections[current].append(line)
        elif not re.fullmatch(r"\[\[AUX_(?:EN|FR)\]\]", line):
            preamble.append(line)

    if not sections["main"] and preamble:
        sections["main"] = preamble
    return "\n".join(sections["main"]).strip(), "\n".join(sections["support"]).strip()


def normalize_quick_json_content(text: str, target_language: str) -> str:
    """Convert V4 JSON quick output into the existing visible field format."""
    cleaned = text.strip()
    if cleaned.startswith("```") and cleaned.endswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        payload = json.loads(cleaned)
    except (TypeError, ValueError, json.JSONDecodeError):
        return text
    if not isinstance(payload, dict):
        return text
    translation = payload.get("translation", "")
    support = payload.get("support", "")
    if not isinstance(translation, str) or not translation.strip():
        return text
    main_label = "英文" if target_language == "en" else "翻译"
    support_label = "表达提示" if target_language == "en" else "要点"
    lines = [f"{main_label}：{translation.strip()}"]
    if isinstance(support, str) and support.strip():
        lines.append(f"{support_label}：{support.strip()}")
    return "\n".join(lines)


def quick_main_translation_is_usable(
    main_text: str,
    source_text: str,
    source_language: str,
    target_language: str,
) -> bool:
    """Reject label-only or implausibly short translations before caching."""
    visible_main = strip_support_validation_markers(main_text).strip()
    if not visible_main:
        return False
    target_units = count_source_units(visible_main, target_language)
    source_units = count_source_units(source_text, source_language)
    if target_units <= 0:
        return False
    if source_units < 20:
        return True
    minimum_units = min(12, max(5, source_units // 3))
    return target_units >= minimum_units


def _format_quick_sections(mode: str, text: str) -> str:
    profile = quick_mode_profile(mode)
    if not profile:
        return text.strip()
    _source_language, target_language, _support_language = profile
    main, support = quick_result_sections(text)
    main = strip_support_validation_markers(main).strip()
    support = strip_support_validation_markers(support).strip()
    if not main:
        return ""
    main_label = "英文" if target_language == "en" else "翻译"
    support_label = "表达提示" if target_language == "en" else "要点"
    main_result = _clip_text(f"{main_label}：{main}", 700)
    if not support:
        return main_result
    return "\n".join(
        [
            main_result,
            _clip_text(f"{support_label}：{support}", 120),
        ]
    )


def _format_paragraph_sections(lines: list[str]) -> str:
    """Collect paragraph output by section, including wrapped bullet lines."""
    expected_labels = ("概览", "结构", "难点", "关键句")
    sections: dict[str, list[str]] = {label: [] for label in expected_labels}
    current_label = ""

    for line in lines:
        normalized = _normalize_explain_line(line)
        matched_label = next(
            (label for label in expected_labels if normalized.startswith(f"{label}：")),
            "",
        )
        if matched_label:
            current_label = matched_label
            content = normalized[len(matched_label) + 1 :].strip()
            if content:
                sections[matched_label].append(content)
            continue

        if current_label:
            continuation = re.sub(r"^[-•·]\s*", "", normalized).strip()
            if continuation:
                sections[current_label].append(continuation)

    formatted: list[str] = []
    for label in expected_labels:
        parts = sections[label]
        if not parts:
            continue
        separator = "；" if label == "难点" else " "
        formatted.append(_clip_text(f"{label}：{separator.join(parts)}", 220))

    if formatted:
        return "\n\n".join(formatted)

    # Defensive fallback for an unexpected model format.
    return "\n\n".join(_clip_text(_normalize_explain_line(line), 220) for line in lines[:4])


def count_english_words(text: str) -> int:
    return len(re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)?", text))


def count_latin_words(text: str) -> int:
    letter = r"A-Za-zÀ-ÖØ-öø-ÿŒœÆæ"
    return len(re.findall(rf"[{letter}]+(?:[-'][{letter}]+)?", text))


def count_cjk_characters(text: str) -> int:
    return len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]", text))


def detect_text_language(text: str) -> str:
    """Detect the supported v3.2 source language without an API request."""
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if re.search(r"[\uac00-\ud7af]", text):
        return "ko"
    cjk_count = count_cjk_characters(text)
    latin_word_count = count_latin_words(text)
    if cjk_count and cjk_count >= latin_word_count:
        return "zh"
    if latin_word_count:
        lowered = text.lower()
        french_tokens = set(
            re.findall(r"[a-zà-öø-ÿœæ]+(?:[-'][a-zà-öø-ÿœæ]+)?", lowered)
        )
        distinctive = {
            "bonjour",
            "merci",
            "français",
            "française",
            "voudrais",
            "aujourd'hui",
            "beaucoup",
            "parce",
            "avec",
        }
        common = {
            "je",
            "tu",
            "nous",
            "vous",
            "le",
            "la",
            "un",
            "une",
            "de",
            "du",
            "des",
            "et",
            "que",
            "qui",
            "dans",
            "pour",
            "mais",
            "pas",
            "est",
            "sont",
            "suis",
            "allons",
            "cette",
            "les",
        }
        has_french_accent = bool(re.search(r"[àâçéèêëîïôûùüÿœæ]", lowered))
        if has_french_accent or french_tokens & distinctive or len(french_tokens & common) >= 2:
            return "fr"
        return "en"
    return "unknown"


def count_source_units(text: str, source_language: str) -> int:
    if source_language == "zh":
        return count_cjk_characters(text)
    if source_language == "ja":
        return len(re.findall(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]", text))
    if source_language == "ko":
        return len(re.findall(r"[\uac00-\ud7af\u3400-\u4dbf\u4e00-\u9fff]", text))
    return count_latin_words(text)


def choose_target_language(
    source_language: str,
    primary_language: str,
    secondary_language: str = "en",
) -> str:
    primary = primary_language if primary_language in SUPPORTED_LANGUAGES else "zh"
    secondary = secondary_language if secondary_language in SUPPORTED_LANGUAGES else "en"
    if secondary == primary:
        secondary = "en" if primary != "en" else "zh"
    return secondary if source_language == primary else primary


def choose_support_language(
    source_language: str,
    primary_language: str,
    secondary_language: str,
    target_language: str,
) -> str:
    """Use the other configured reading language for the visible helper note."""
    return (
        secondary_language if target_language == primary_language else primary_language
    )


def translation_mode_for(
    source_language: str,
    target_language: str,
    support_language: str | None = None,
) -> str:
    if support_language:
        return f"quick_{source_language}_{target_language}_aux_{support_language}"
    if (source_language, target_language) == ("en", "zh"):
        return "quick"
    if (source_language, target_language) == ("zh", "en"):
        return "quick_zh_en"
    return f"quick_{source_language}_{target_language}"


def quick_mode_profile(mode: str) -> tuple[str, str, str] | None:
    if mode == "quick":
        return "en", "zh", "zh"
    if mode == "quick_zh_en":
        return "zh", "en", "zh"
    match = re.fullmatch(
        r"quick_(zh|en|ja|ko|fr)_(zh|en|ja|ko|fr)(?:_aux_(zh|en|ja|ko|fr))?",
        mode,
    )
    if not match or match.group(1) == match.group(2):
        return None
    return match.group(1), match.group(2), match.group(3) or match.group(2)


def quick_mode_languages(mode: str) -> tuple[str, str] | None:
    profile = quick_mode_profile(mode)
    return profile[:2] if profile else None


def multilingual_mode_profile(mode: str, prefix: str) -> tuple[str, str, str] | None:
    match = re.fullmatch(
        rf"{re.escape(prefix)}_(zh|en|ja|ko|fr)_(zh|en|ja|ko|fr)_aux_(zh|en|ja|ko|fr)",
        mode,
    )
    if not match or match.group(1) == match.group(2):
        return None
    return match.group(1), match.group(2), match.group(3)


def multilingual_pair_profile(mode: str, prefix: str) -> tuple[str, str] | None:
    match = re.fullmatch(
        rf"{re.escape(prefix)}_(zh|en|ja|ko|fr)_(zh|en|ja|ko|fr)",
        mode,
    )
    if not match or match.group(1) == match.group(2):
        return None
    return match.group(1), match.group(2)


def strip_result_label(text: str) -> str:
    return re.sub(r"^[^:：\n]{1,32}[:：]\s*", "", text, count=1).strip()


ENGLISH_LANGUAGE_SIGNALS = {
    "a", "an", "and", "are", "as", "because", "but", "can", "describes",
    "expresses", "for", "from", "in", "indicates", "is", "it", "means",
    "not", "of", "or", "refers", "that", "the", "this", "to", "used",
    "when", "which", "with", "without",
}
FRENCH_LANGUAGE_SIGNALS = {
    "au", "aux", "avec", "car", "ce", "cela", "ces", "cette", "comme",
    "dans", "de", "des", "désigne", "du", "elle", "en", "est", "et",
    "exprime", "il", "indique", "la", "le", "les", "mais", "ne", "ou",
    "par", "pas", "pour", "que", "qui", "sans", "signifie", "sur", "un",
    "une",
}


def strip_support_validation_markers(text: str) -> str:
    for marker in SUPPORT_VALIDATION_MARKERS.values():
        text = text.replace(marker, "")
    return re.sub(r"[ \t]+\n", "\n", text).strip()


def latin_language_scores(text: str) -> tuple[int, int]:
    words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿŒœÆæ]+", text.lower())
    english_score = sum(word in ENGLISH_LANGUAGE_SIGNALS for word in words)
    french_score = sum(word in FRENCH_LANGUAGE_SIGNALS for word in words)
    french_score += 2 * len(re.findall(r"[àâçéèêëîïôùûüÿœæ]", text.lower()))
    return english_score, french_score


def support_language_text_matches(note: str, support_language: str) -> bool:
    """Reject clear script mismatches while allowing short quoted source phrases."""
    note = strip_result_label(note)
    if not note:
        return False
    hangul = len(re.findall(r"[\uac00-\ud7af]", note))
    kana = len(re.findall(r"[\u3040-\u30ff]", note))
    han = len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]", note))
    latin = len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿŒœÆæ]", note))
    if support_language == "ko":
        return hangul >= 2 and kana <= max(8, hangul // 2)
    if support_language == "ja":
        return kana >= 1 and hangul <= max(8, kana // 2)
    if support_language == "zh":
        # Chinese and Japanese share Han characters, so a generous CJK ratio
        # can incorrectly accept a Japanese explanation as Chinese. Source
        # expressions before a dash are removed by support_section_explanations;
        # the remaining definition may contain at most a tiny quoted fragment.
        return han >= 2 and hangul <= 1 and kana <= 3
    if support_language in ("en", "fr"):
        cjk = hangul + kana + han
        if latin < 3 or cjk > max(4, latin // 4):
            return False
        english_score, french_score = latin_language_scores(note)
        if support_language == "en":
            return english_score >= 1 and english_score > french_score
        return french_score >= 1 and french_score > english_score
    return True


def support_language_payload_matches(
    raw_text: str,
    explanation_text: str,
    support_language: str,
) -> bool:
    marker = SUPPORT_VALIDATION_MARKERS.get(support_language)
    if marker and marker not in raw_text:
        return False
    return support_language_text_matches(
        strip_support_validation_markers(explanation_text),
        support_language,
    )


def support_note_explanation(note: str) -> str:
    """Ignore short quoted source phrases when validating a quick helper note."""
    explanation = strip_support_validation_markers(strip_result_label(note))
    quote_patterns = (
        r'“[^”\n]{1,80}”',
        r'"[^"\n]{1,80}"',
        r"'[^'\n]{1,80}'",
        r'「[^」\n]{1,80}」',
        r'『[^』\n]{1,80}』',
    )
    for pattern in quote_patterns:
        explanation = re.sub(pattern, " ", explanation)
    return re.sub(r"\s+", " ", explanation).strip()


def quick_support_language_matches(text: str, support_language: str) -> bool:
    """Validate the actual helper content rather than its localized label."""
    _main, support = quick_result_sections(text)
    return bool(support) and support_language_payload_matches(
        support,
        support_note_explanation(support),
        support_language,
    )


SUPPORT_NOTE_PROMPTS = {
    "zh": (
        "你只负责生成一条简短的语言提示。只输出一句简体中文，不要标题，不要翻译全文。"
        "指出一个最影响理解的语气、词义或表达选择；如需引用原文词组，必须放在引号内。"
    ),
    "en": (
        "Begin the same line with [[AUX_EN]], then generate exactly one concise language note in English. "
        "Do not add a heading or translate the full text. "
        "Point out one important nuance, tone, or wording choice; put any quoted source phrase inside quotation marks."
    ),
    "ja": (
        "日本語で簡潔な言語メモを一文だけ出力してください。見出しや全文翻訳は不要です。"
        "理解に重要な語感・語句・表現を一つだけ説明し、原文を引用する場合は必ず引用符で囲んでください。"
    ),
    "ko": (
        "한국어로 짧은 언어 메모 한 문장만 출력하세요. 제목이나 전체 번역은 쓰지 마세요. "
        "이해에 중요한 뉘앙스, 어휘 또는 표현 하나만 설명하고 원문을 인용할 때는 반드시 따옴표로 묶으세요."
    ),
    "fr": (
        "Commencez la même ligne par [[AUX_FR]], puis répondez par une seule note linguistique concise en français, "
        "sans titre ni traduction complète. "
        "Expliquez une nuance, un ton ou un choix de formulation important ; placez toute citation du texte source entre guillemets."
    ),
}

PARAGRAPH_SUPPORT_LABELS = {
    "zh": "语言辅助",
    "en": "Language support",
    "ja": "言語サポート",
    "ko": "언어 도움",
    "fr": "Aide linguistique",
}

ARTICLE_SUPPORT_LABELS = {
    "zh": "辅助提示",
    "en": "Language note",
    "ja": "補助メモ",
    "ko": "보조 메모",
    "fr": "Note d’aide",
}

SUPPORT_SECTION_PROMPTS = {
    "zh": (
        "你只负责生成一个简短的语言辅助区。只用简体中文解释2到3个最影响理解的原文表达。"
        "每项格式为“原文表达 — 中文释义”，不要标题，不要概括全文。"
    ),
    "en": (
        "Begin with [[AUX_EN]], then create a compact language-support section in English only. "
        "Explain 2–3 source expressions that most affect comprehension. "
        "Use the format 'source expression — English meaning'; do not add a heading or summarize the full text."
    ),
    "ja": (
        "日本語だけで簡潔な言語サポートを作成してください。理解に重要な原文表現を2〜3個選び、"
        "「原文表現 — 日本語の意味」の形式で示してください。見出しや全文要約は不要です。"
    ),
    "ko": (
        "한국어로만 간단한 언어 도움 영역을 작성하세요. 이해에 중요한 원문 표현 2~3개를 골라 "
        "'원문 표현 — 한국어 뜻' 형식으로 쓰고, 제목이나 전체 요약은 추가하지 마세요."
    ),
    "fr": (
        "Commencez par [[AUX_FR]], puis créez uniquement en français une courte aide linguistique "
        "portant sur 2 ou 3 expressions essentielles du texte source. "
        "Utilisez le format « expression source — sens en français », sans titre ni résumé global."
    ),
}

SUPPORT_FALLBACK_NOTES = {
    "zh": "未能可靠生成第二语言提示，请重新复制一次。",
    "en": "The secondary-language note could not be generated reliably. Please copy the text again.",
    "ja": "第二言語のメモを正しく生成できませんでした。もう一度コピーしてください。",
    "ko": "보조 언어 메모를 올바르게 생성하지 못했습니다. 다시 복사해 주세요.",
    "fr": "La note dans la langue secondaire n’a pas pu être générée correctement. Veuillez recopier le texte.",
}


def support_section_span(
    text: str,
    mode_kind: str,
    target_language: str,
) -> tuple[int, str] | None:
    labels = PARAGRAPH_SUPPORT_LABELS if mode_kind == "paragraph" else ARTICLE_SUPPORT_LABELS
    label = labels[target_language]
    if mode_kind == "paragraph":
        match = re.search(
            rf"(?mi)^[ \t]*(?:#{{1,4}}[ \t]*)?{re.escape(label)}[ \t]*[：:][ \t]*(.*)$",
            text,
        )
        if not match:
            return None
        return match.start(), text[match.start(1) :].strip()
    match = re.search(
        rf"(?mi)^[ \t]*#{{1,4}}[ \t]*{re.escape(label)}[ \t]*$",
        text,
    )
    if not match:
        return None
    return match.start(), text[match.end() :].strip()


def replace_support_section(
    text: str,
    mode_kind: str,
    target_language: str,
    support_text: str,
) -> str:
    existing = support_section_span(text, mode_kind, target_language)
    prefix = text[: existing[0]].rstrip() if existing else text.rstrip()
    label = (
        PARAGRAPH_SUPPORT_LABELS[target_language]
        if mode_kind == "paragraph"
        else ARTICLE_SUPPORT_LABELS[target_language]
    )
    rendered = (
        f"{label}：{support_text.strip()}"
        if mode_kind == "paragraph"
        else f"## {label}\n{support_text.strip()}"
    )
    return f"{prefix}\n\n{rendered}".strip()


def support_section_explanations(text: str) -> str:
    """Validate definitions while ignoring quoted source expressions before a dash."""
    items = [item.strip(" \t-•") for item in text.splitlines() if item.strip(" \t-•")]
    explanations: list[str] = []
    for item in items:
        parts = re.split(r"\s+[—–-]\s+", item, maxsplit=1)
        explanations.append(parts[1].strip() if len(parts) == 2 else item)
    return " ".join(explanations).strip()


def is_quick_translation_mode(mode: str) -> bool:
    return quick_mode_languages(mode) is not None


def translation_direction_label(mode: str) -> str:
    languages = quick_mode_languages(mode)
    if not languages:
        return "速读模式"
    source_language, target_language = languages
    short_names = {"zh": "中", "en": "英", "ja": "日", "ko": "韩", "fr": "法"}
    return f"{short_names[source_language]}译{short_names[target_language]}速读"


def _split_long_article_block(block: str, max_chars: int) -> list[str]:
    sentences = re.split(r"(?<=[.!?。！？])(?:\s+|(?=[^\s]))", block.strip())
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        if len(sentence) <= max_chars:
            current = sentence
            continue

        words = sentence.split()
        piece = ""
        for word in words:
            if len(word) > max_chars:
                if piece:
                    chunks.append(piece)
                    piece = ""
                chunks.extend(
                    word[index : index + max_chars]
                    for index in range(0, len(word), max_chars)
                )
                continue
            candidate = f"{piece} {word}".strip() if piece else word
            if len(candidate) > max_chars and piece:
                chunks.append(piece)
                piece = word
            else:
                piece = candidate
        if piece:
            current = piece

    if current:
        chunks.append(current)
    return chunks


def split_article_paragraphs(text: str, max_chars: int = 1500) -> list[str]:
    """Split copied article text while preserving paragraphs and sentence boundaries."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []

    blocks = [
        re.sub(r"[ \t]*\n[ \t]*", " ", block).strip()
        for block in re.split(r"\n\s*\n+", normalized)
        if block.strip()
    ]
    paragraphs: list[str] = []
    for block in blocks:
        if len(block) <= max_chars:
            paragraphs.append(block)
        else:
            paragraphs.extend(_split_long_article_block(block, max_chars))
    return paragraphs


def prepare_article_overview_text(text: str) -> str:
    paragraphs = split_article_paragraphs(text)
    return "\n\n".join(
        f"[内容段 {index}]\n{paragraph}"
        for index, paragraph in enumerate(paragraphs, start=1)
    )


def format_article_overview_text(text: str) -> str:
    """Normalize inline or multiline model output into readable Markdown sections."""
    cleaned = re.sub(r"(?m)^\s*#{1,6}\s*", "", text.strip())
    aliases = {
        "文章主旨": "主旨",
        "核心内容": "主旨",
        "概览": "主旨",
        "主旨": "主旨",
        "文章结构": "结构",
        "行文结构": "结构",
        "结构": "结构",
        "重点信息": "重点",
        "关键点": "重点",
        "重点": "重点",
    }
    alias_pattern = "|".join(
        re.escape(alias) for alias in sorted(aliases, key=len, reverse=True)
    )
    label_pattern = re.compile(
        rf"(?:^|[ \t\n])(?:\d+[\.、][ \t]*)?({alias_pattern})"
        rf"(?:[ \t]*[：:][ \t]*|[ \t]*\n+)"
    )
    matches = list(label_pattern.finditer(cleaned))
    if not matches:
        return f"### 文章概览\n\n{cleaned}"

    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        label = aliases[match.group(1)]
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(cleaned)
        content = cleaned[start:end].strip()
        if content:
            sections[label] = content

    rendered: list[str] = []
    for label in ("主旨", "结构"):
        content = sections.get(label, "").strip()
        if content:
            rendered.append(f"### {label}\n\n{content}")

    points_content = sections.get("重点", "").strip()
    if points_content:
        raw_points = re.split(
            r"(?:^|\n|\s)[-•·]\s+|(?:^|\n)\s*\d+[\.、]\s+",
            points_content,
        )
        points = [point.strip(" \n-•·") for point in raw_points if point.strip(" \n-•·")]
        if len(points) <= 1 and points_content.count("；") >= 2:
            points = [point.strip() for point in points_content.split("；") if point.strip()]
        if points:
            rendered.append(
                "### 重点\n\n" + "\n".join(f"- {point}" for point in points[:5])
            )

    return "\n\n".join(rendered) if rendered else f"### 文章概览\n\n{cleaned}"


def format_article_difficulty_text(text: str) -> str:
    """Normalize difficulty analysis into three stable Markdown lists."""
    cleaned = re.sub(r"(?m)^\s*#{1,6}\s*", "", text.strip())
    aliases = {
        "难点短语": "关键短语",
        "重点短语": "关键短语",
        "短语": "关键短语",
        "关键短语": "关键短语",
        "重点句": "关键句",
        "复杂句": "关键句",
        "关键句": "关键句",
        "逻辑词": "逻辑线索",
        "连接词": "逻辑线索",
        "篇章逻辑": "逻辑线索",
        "逻辑线索": "逻辑线索",
    }
    alias_pattern = "|".join(
        re.escape(alias) for alias in sorted(aliases, key=len, reverse=True)
    )
    label_pattern = re.compile(
        rf"(?:^|[ \t\n])(?:\d+[\.、][ \t]*)?({alias_pattern})"
        rf"(?:[ \t]*[：:][ \t]*|[ \t]*\n+)"
    )
    matches = list(label_pattern.finditer(cleaned))
    if not matches:
        return f"### 文章难点\n\n{cleaned}"

    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        label = aliases[match.group(1)]
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(cleaned)
        content = cleaned[start:end].strip()
        if content:
            sections[label] = content

    limits = {"关键短语": 8, "关键句": 3, "逻辑线索": 5}
    rendered: list[str] = []
    for label in ("关键短语", "关键句", "逻辑线索"):
        content = sections.get(label, "").strip()
        if not content:
            continue
        raw_items = re.split(
            r"(?:^|\n|\s)[-•·]\s+|(?:^|\n|\s)\d+[\.、]\s+",
            content,
        )
        items = [item.strip(" \n-•·") for item in raw_items if item.strip(" \n-•·")]
        if len(items) <= 1 and content.count("；") >= 1:
            items = [item.strip() for item in content.split("；") if item.strip()]
        if items:
            rendered.append(
                f"### {label}\n\n"
                + "\n".join(f"- {item}" for item in items[: limits[label]])
            )

    return "\n\n".join(rendered) if rendered else f"### 文章难点\n\n{cleaned}"


def format_result_text(mode: str, text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        return "这次没有拿到有效结果。"

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    if not lines:
        return cleaned

    quick_languages = quick_mode_languages(mode)
    if quick_languages:
        return _format_quick_sections(mode, cleaned)

    if mode == "explain":
        normalized: list[str] = []
        for line in lines:
            normalized_line = _normalize_explain_line(line)
            if normalized_line:
                normalized.append(normalized_line)
        return "\n\n".join(normalized[:4])

    if mode == "paragraph":
        return _format_paragraph_sections(lines)

    if mode == "article_overview":
        return format_article_overview_text(cleaned)

    if mode == "article_difficulty":
        return format_article_difficulty_text(cleaned)

    if mode == "full":
        return cleaned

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
        prompts = {
            "quick": QUICK_PROMPT,
            "quick_zh_en": QUICK_ZH_EN_PROMPT,
            "explain": EXPLAIN_PROMPT,
            "paragraph": PARAGRAPH_PROMPT,
            "full": FULL_TRANSLATION_PROMPT,
            "article_overview": ARTICLE_OVERVIEW_PROMPT,
            "article_translation": ARTICLE_TRANSLATION_PROMPT,
            "article_difficulty": ARTICLE_DIFFICULTY_PROMPT,
        }
        prompt = prompts.get(mode)
        quick_profile = quick_mode_profile(mode)
        paragraph_profile = multilingual_mode_profile(mode, "paragraph")
        article_overview_profile = multilingual_mode_profile(mode, "article_overview")
        full_profile = multilingual_pair_profile(mode, "full")
        article_translation_profile = multilingual_pair_profile(mode, "article_translation")
        article_difficulty_profile = multilingual_mode_profile(mode, "article_difficulty")
        if prompt is None and quick_profile:
            prompt = build_multilingual_quick_prompt(*quick_profile)
        elif prompt is None and paragraph_profile:
            prompt = build_multilingual_paragraph_prompt(*paragraph_profile)
        elif prompt is None and article_overview_profile:
            prompt = build_multilingual_article_overview_prompt(*article_overview_profile)
        elif prompt is None and (full_profile or article_translation_profile):
            prompt = build_multilingual_full_translation_prompt(
                *(full_profile or article_translation_profile)
            )
        elif prompt is None and article_difficulty_profile:
            prompt = build_multilingual_article_difficulty_prompt(*article_difficulty_profile)
        if prompt is None:
            prompt = QUICK_PROMPT
        if mode in ("article_overview", "article_difficulty") or article_overview_profile or article_difficulty_profile:
            input_limit = ARTICLE_INPUT_MAX_CHARS + 2000
        elif mode == "article_translation" or article_translation_profile:
            input_limit = 2400
        else:
            input_limit = 2000
        if mode in ("article_overview", "article_difficulty") or article_overview_profile or article_difficulty_profile:
            user_content = prepare_article_overview_text(text)[:input_limit]
        else:
            user_content = text[:input_limit]
        max_tokens = {
            "quick": 90,
            "quick_zh_en": 220,
            "explain": 220,
            "paragraph": 340,
            "full": 700,
            "article_overview": 500,
            "article_translation": 1200,
            "article_difficulty": 1000,
        }.get(
            mode,
            500
            if article_overview_profile
            else (
                1200
                if article_translation_profile
                else (
                    1000
                    if article_difficulty_profile
                    else (700 if full_profile else (340 if paragraph_profile else (220 if quick_profile else 90)))
                )
            ),
        )
        timeout_seconds = 25 if mode in ("article_overview", "article_translation", "article_difficulty") or article_overview_profile or article_translation_profile or article_difficulty_profile else 12

        def request_content(
            system_prompt: str,
            request_text: str,
            token_limit: int,
            temperature: float,
            json_output: bool = False,
        ) -> str:
            request_payload = {
                "model": self.model,
                # Preserve the old deepseek-chat behavior: translation is
                # latency-sensitive and does not need a reasoning trace.
                "thinking": {"type": "disabled"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": request_text},
                ],
                "max_tokens": token_limit,
                "temperature": temperature,
            }
            if json_output:
                request_payload["response_format"] = {"type": "json_object"}
            payload = json.dumps(request_payload).encode()
            request = urllib.request.Request(API_URL, data=payload)
            request.add_header("Content-Type", "application/json")
            request.add_header("Authorization", f"Bearer {self.api_key}")
            try:
                with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                    body = json.loads(response.read())
                    return body["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    error_body = json.loads(exc.read(4096))
                    if isinstance(error_body, dict):
                        error_value = error_body.get("error", error_body)
                        if isinstance(error_value, dict):
                            detail = str(
                                error_value.get("message")
                                or error_value.get("type")
                                or ""
                            ).strip()
                        elif isinstance(error_value, str):
                            detail = error_value.strip()
                except (OSError, ValueError, TypeError, json.JSONDecodeError):
                    detail = ""
                safe_detail = re.sub(r"\s+", " ", detail)[:240]
                suffix = f": {safe_detail}" if safe_detail else ""
                raise RuntimeError(
                    f"DeepSeek API HTTP {exc.code}{suffix}"
                ) from exc

        if mode == "article_difficulty" or article_difficulty_profile:
            temperature = 0.3
        elif quick_profile:
            temperature = 0.0
        elif (
            is_quick_translation_mode(mode)
            or mode in ("full", "article_translation")
            or full_profile
            or article_translation_profile
        ):
            temperature = 0.2
        elif mode == "article_overview" or article_overview_profile:
            temperature = 0.35
        else:
            temperature = 0.6
        request_input = user_content
        if quick_profile:
            request_input = build_multilingual_quick_request(
                user_content,
                quick_profile[0],
                quick_profile[1],
                quick_profile[2],
            )
        content = request_content(
            prompt,
            request_input,
            max_tokens,
            temperature,
            json_output=bool(quick_profile),
        )
        if quick_profile:
            content = normalize_quick_json_content(content, quick_profile[1])
        support_profile = paragraph_profile or article_overview_profile
        if support_profile:
            mode_kind = "paragraph" if paragraph_profile else "article_overview"
            _source_language, target_language, support_language = support_profile
            existing_section = support_section_span(content, mode_kind, target_language)
            existing_explanations = (
                support_section_explanations(existing_section[1])
                if existing_section
                else ""
            )
            if existing_section and support_language_payload_matches(
                existing_section[1],
                existing_explanations,
                support_language,
            ):
                visible_content = strip_support_validation_markers(content)
                return TranslationResult(
                    mode=mode,
                    text=format_result_text(mode, visible_content),
                )

            logging.warning(
                "support_section_language_mismatch mode=%s expected=%s stage=initial",
                mode,
                support_language,
            )
            repair_input = (
                f"Source text:\n{text[:input_limit]}\n\n"
                "Return only the requested language-support items. "
                "Do not imitate or continue the language of any earlier overview."
            )
            repaired_section_raw = request_content(
                SUPPORT_SECTION_PROMPTS[support_language],
                repair_input,
                120,
                0.1,
            )
            repaired_section = repaired_section_raw.strip()
            repaired_explanations = support_section_explanations(repaired_section)
            if support_language_payload_matches(
                repaired_section,
                repaired_explanations,
                support_language,
            ):
                visible_repaired_section = strip_support_validation_markers(
                    repaired_section
                )
                repaired_content = replace_support_section(
                    content,
                    mode_kind,
                    target_language,
                    visible_repaired_section,
                )
                repaired_content = strip_support_validation_markers(repaired_content)
                logging.info(
                    "support_section_repaired mode=%s language=%s",
                    mode,
                    support_language,
                )
                return TranslationResult(
                    mode=mode,
                    text=format_result_text(mode, repaired_content),
                )

            logging.warning(
                "support_section_language_mismatch mode=%s expected=%s stage=repair",
                mode,
                support_language,
            )
            fallback_content = replace_support_section(
                content,
                mode_kind,
                target_language,
                SUPPORT_FALLBACK_NOTES[support_language],
            )
            fallback_content = strip_support_validation_markers(fallback_content)
            return TranslationResult(
                mode=mode,
                text=format_result_text(mode, fallback_content),
                cacheable=False,
            )

        if not quick_profile:
            return TranslationResult(mode=mode, text=format_result_text(mode, content))
        main_translation, _support_note = quick_result_sections(content)
        if not quick_main_translation_is_usable(
            main_translation,
            text,
            quick_profile[0],
            quick_profile[1],
        ):
            logging.warning(
                "quick_main_translation_incomplete mode=%s source_units=%s target_units=%s",
                mode,
                count_source_units(text, quick_profile[0]),
                count_source_units(main_translation, quick_profile[1]),
            )
            raise RuntimeError("incomplete translation response")
        if quick_support_language_matches(content, quick_profile[2]):
            visible_content = strip_support_validation_markers(content)
            return TranslationResult(
                mode=mode,
                text=format_result_text(mode, visible_content),
            )

        logging.warning(
            "quick_support_language_mismatch mode=%s expected=%s stage=initial",
            mode,
            quick_profile[2],
        )
        visible_content = strip_support_validation_markers(content)
        main_translation, _support_note = quick_result_sections(visible_content)
        return TranslationResult(
            mode=mode,
            text=_format_quick_sections(
                mode,
                (
                    f"{'英文' if quick_profile[1] == 'en' else '翻译'}："
                    f"{main_translation}"
                ),
            ),
            cacheable=False,
        )


def load_api_key() -> str:
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        api_key = _load_api_key_from_env_file()
    if not api_key:
        api_key = _load_api_key_from_env_file(USER_ENV_PATH)
    if not api_key:
        raise MissingAPIKeyError("Missing DEEPSEEK_API_KEY")
    return api_key


def save_api_key(api_key: str) -> Path:
    cleaned = api_key.strip()
    if not cleaned:
        raise MissingAPIKeyError("Missing DEEPSEEK_API_KEY")
    if "\n" in cleaned or "\r" in cleaned:
        raise ValueError("API key must be a single line")
    USER_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    USER_ENV_PATH.write_text(
        f"DEEPSEEK_API_KEY={cleaned}\n",
        encoding="utf-8",
    )
    if sys.platform != "win32":
        USER_ENV_PATH.chmod(0o600)
    return USER_ENV_PATH


def show_startup_error(message: str) -> None:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror("桌宠式英语助手 v2", message)
    root.destroy()


if COCOA_AVAILABLE:
    class CocoaBubbleView(NSView):
        def initWithFrame_(self, frame):
            self = objc.super(CocoaBubbleView, self).initWithFrame_(frame)
            if self is None:
                return None
            self.payload = {
                "title": "系统提示",
                "subtitle": "当前状态",
                "body": "",
                "foot": "",
            }
            return self

        def isOpaque(self):
            return False

        def updatePayload_(self, payload):
            self.payload = payload
            self.setNeedsDisplay_(True)

        def drawRect_(self, _rect):
            bounds = self.bounds()
            bg = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.12, 0.13, 0.19, 0.94)
            stroke = NSColor.colorWithCalibratedRed_green_blue_alpha_(0.34, 0.36, 0.45, 0.95)
            bg.set()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(bounds, 16, 16).fill()
            stroke.set()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(bounds, 16, 16).stroke()

            title_attrs = {
                "NSFont": NSFont.boldSystemFontOfSize_(16),
                "NSColor": NSColor.colorWithCalibratedRed_green_blue_alpha_(0.61, 0.58, 0.99, 1.0),
            }
            sub_attrs = {
                "NSFont": NSFont.systemFontOfSize_(12),
                "NSColor": NSColor.colorWithCalibratedWhite_alpha_(0.66, 1.0),
            }
            body_style = NSMutableParagraphStyle.alloc().init()
            body_style.setLineSpacing_(4)
            body_attrs = {
                "NSFont": NSFont.systemFontOfSize_(15),
                "NSColor": NSColor.colorWithCalibratedWhite_alpha_(0.92, 1.0),
                "NSParagraphStyle": body_style,
            }
            foot_attrs = {
                "NSFont": NSFont.systemFontOfSize_(11),
                "NSColor": NSColor.colorWithCalibratedWhite_alpha_(0.53, 1.0),
            }

            self.payload["title"].drawInRect_withAttributes_(NSMakeRect(16, bounds.size.height - 34, bounds.size.width - 32, 20), title_attrs)
            self.payload["subtitle"].drawInRect_withAttributes_(NSMakeRect(16, bounds.size.height - 56, bounds.size.width - 32, 18), sub_attrs)
            self.payload["body"].drawInRect_withAttributes_(NSMakeRect(16, 38, bounds.size.width - 32, bounds.size.height - 98), body_attrs)
            if self.payload.get("foot"):
                self.payload["foot"].drawInRect_withAttributes_(NSMakeRect(16, 14, bounds.size.width - 32, 16), foot_attrs)


    class CocoaPetView(NSView):
        def initWithController_(self, controller):
            self = objc.super(CocoaPetView, self).initWithFrame_(NSMakeRect(0, 0, 78, 78))
            if self is None:
                return None
            self.controller = controller
            self.drag_origin = None
            return self

        def isOpaque(self):
            return False

        def mouseDown_(self, event):
            if event.clickCount() == 2:
                self.controller.show_demo_result()
                return
            self.drag_origin = (event.locationInWindow().x, event.locationInWindow().y)

        def mouseDragged_(self, event):
            if self.drag_origin is None:
                return
            window = self.window()
            frame = window.frame()
            current = event.locationInWindow()
            dx = current.x - self.drag_origin[0]
            dy = current.y - self.drag_origin[1]
            window.setFrameOrigin_(NSMakePoint(frame.origin.x + dx, frame.origin.y + dy))

        def mouseUp_(self, _event):
            self.drag_origin = None

        def rightMouseDown_(self, _event):
            NSApp.terminate_(None)

        def drawRect_(self, _rect):
            state = self.controller.pet_state
            body_color = {
                "idle": NSColor.colorWithCalibratedRed_green_blue_alpha_(0.55, 0.55, 0.99, 1.0),
                "loading": NSColor.colorWithCalibratedRed_green_blue_alpha_(0.96, 0.62, 0.04, 1.0),
                "error": NSColor.colorWithCalibratedRed_green_blue_alpha_(0.42, 0.45, 0.50, 1.0),
            }[state]
            highlight_color = {
                "idle": NSColor.colorWithCalibratedRed_green_blue_alpha_(0.66, 0.64, 1.0, 0.95),
                "loading": NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 0.78, 0.34, 0.95),
                "error": NSColor.colorWithCalibratedRed_green_blue_alpha_(0.62, 0.65, 0.73, 0.95),
            }[state]

            body_color.set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(8, 8, 62, 62)).fill()
            highlight_color.set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(18, 48, 16, 12)).fill()

            NSColor.whiteColor().set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(24, 34, 10, 10)).fill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(44, 34, 10, 10)).fill()
            NSColor.colorWithCalibratedWhite_alpha_(0.12, 1.0).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(27, 37, 4, 4)).fill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(47, 37, 4, 4)).fill()

            smile = NSBezierPath.bezierPath()
            if state == "loading":
                smile.appendBezierPathWithOvalInRect_(NSMakeRect(34, 18, 10, 18))
            else:
                smile.moveToPoint_(NSMakePoint(31, 24))
                smile.curveToPoint_controlPoint1_controlPoint2_(
                    NSMakePoint(47, 24),
                    NSMakePoint(35, 14),
                    NSMakePoint(43, 14),
                )
            smile.setLineWidth_(3)
            NSColor.whiteColor().set()
            smile.stroke()


    class CocoaDeskPet(NSObject):
        def init(self):
            self = objc.super(CocoaDeskPet, self).init()
            if self is None:
                return None
            logging.info("cocoa_desk_pet_start pid=%s", os.getpid())
            self.client = DeepSeekClient(load_api_key())
            self.last_clipboard_text = ""
            self.current_text = ""
            self.last_trigger_at = 0.0
            self.pet_state = "idle"
            self.bubble_window = None
            self.pet_window = None
            self.pet_view = None
            return self

        def start(self):
            app = NSApplication.sharedApplication()
            app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
            self._create_pet_window()
            self._show_startup_hint()
            self.clipboard_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                2.0, self, "pollClipboard:", None, True
            )
            self.top_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1.5, self, "refreshWindowLevel:", None, True
            )
            AppHelper.runEventLoop()

        def _create_pet_window(self):
            screen = NSScreen.mainScreen().frame()
            x = screen.size.width - 110
            y = 90
            self.pet_window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(x, y, 78, 78),
                NSBorderlessWindowMask,
                NSBackingStoreBuffered,
                False,
            )
            self.pet_window.setOpaque_(False)
            self.pet_window.setHasShadow_(False)
            self.pet_window.setBackgroundColor_(NSColor.clearColor())
            self.pet_window.setLevel_(NSStatusWindowLevel)
            self.pet_window.setIgnoresMouseEvents_(False)
            self.pet_view = CocoaPetView.alloc().initWithController_(self)
            self.pet_window.setContentView_(self.pet_view)
            self.pet_window.orderFrontRegardless()

        def refreshWindowLevel_(self, _timer):
            try:
                self.pet_window.setLevel_(NSStatusWindowLevel)
                self.pet_window.orderFrontRegardless()
                if self.bubble_window is not None:
                    self.bubble_window.setLevel_(NSFloatingWindowLevel)
                    self.bubble_window.orderFrontRegardless()
            except Exception:
                logging.exception("refresh_window_level_failed")

        def set_pet_state(self, state):
            self.pet_state = state
            if self.pet_view is not None:
                self.pet_view.setNeedsDisplay_(True)

        def pollClipboard_(self, _timer):
            try:
                if pyperclip is None:
                    self.set_pet_state("error")
                    self.show_error_message(CLIPBOARD_MISSING_MESSAGE, recover=False)
                    return
                text = pyperclip.paste()
                candidate = text.strip()
                if is_probable_file_path_clipboard(candidate):
                    self.last_clipboard_text = candidate
                    logging.info("clipboard_ignored reason=file_path chars=%s", len(candidate))
                    return
                if is_probable_sensitive_or_non_language_clipboard(candidate):
                    self.last_clipboard_text = candidate
                    logging.info(
                        "clipboard_ignored reason=non_language_or_sensitive chars=%s",
                        len(candidate),
                    )
                    return
                if (
                    candidate
                    and candidate != self.last_clipboard_text
                    and len(candidate) > 3
                    and any("a" <= ch.lower() <= "z" for ch in candidate)
                ):
                    now = time.monotonic()
                    if now - self.last_trigger_at < MIN_TRIGGER_INTERVAL_SECONDS:
                        return
                    self.last_clipboard_text = candidate
                    self.last_trigger_at = now
                    self.current_text = candidate[:MAX_INPUT_CHARS]
                    self._start_translation_request(self.current_text, "quick")
            except Exception:
                logging.exception("clipboard_poll_failed")

        def _start_translation_request(self, text, mode):
            self.set_pet_state("loading")
            logging.info("start_translation mode=%s chars=%s", mode, len(text))
            if mode == "quick":
                self._show_message(LOADING_MESSAGE)
            threading.Thread(
                target=self._perform_translation,
                args=(text, mode),
                daemon=True,
            ).start()

        def _perform_translation(self, text, mode):
            try:
                result = self.client.translate(text, mode)
                payload = {
                    "mode": result.mode,
                    "text": result.text,
                }
                self.performSelectorOnMainThread_withObject_waitUntilDone_("showBubblePayload:", payload, False)
                self.performSelectorOnMainThread_withObject_waitUntilDone_("setIdleState:", None, False)
            except MissingAPIKeyError:
                logging.exception("translation_missing_key")
                self.performSelectorOnMainThread_withObject_waitUntilDone_("showMissingKey:", None, False)
            except Exception as exc:
                logging.exception("translation_failed mode=%s", mode)
                self.performSelectorOnMainThread_withObject_waitUntilDone_("showFriendlyError:", str(exc), False)

        def setIdleState_(self, _payload):
            self.set_pet_state("idle")

        def showMissingKey_(self, _payload):
            self.set_pet_state("error")
            self.show_error_message("缺少 DEEPSEEK_API_KEY，暂时无法调用翻译。", recover=False)

        def showFriendlyError_(self, text):
            self.set_pet_state("error")
            self.show_error_message(self._friendly_error_text(RuntimeError(text)))

        def _friendly_error_text(self, exc):
            text = str(exc).lower()
            if "timed out" in text or "timeout" in text:
                return "这次响应有点慢，我先回到待机。你可以稍后重新复制一次。"
            if "401" in text or "403" in text:
                return "API key 可能无效，检查一下 .env 或环境变量。"
            if "nodename nor servname" in text or "name or service not known" in text:
                return "网络连接似乎有问题，暂时连不上翻译服务。"
            return "翻译请求失败了，我先回到待机。你可以稍后再试。"

        def _bubble_payload(self, result):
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
            foot = ""
            if result.mode == "quick" and self.current_text:
                foot = "复制新的英文会再次触发"
            elif result.mode == "error":
                foot = "可检查网络、API key 或稍后重试"
            elif result.mode == "explain":
                foot = "结果会停留 8 秒"
            return {
                "title": title,
                "subtitle": subtitle,
                "body": result.text,
                "foot": foot,
            }

        def _estimated_bubble_height(self, payload):
            body_lines = payload["body"].count("\n") + max(2, math.ceil(len(payload["body"]) / 18))
            return min(260, 92 + body_lines * 24 + (18 if payload.get("foot") else 0))

        def showBubblePayload_(self, payload):
            result = TranslationResult(mode=payload["mode"], text=payload["text"])
            content = self._bubble_payload(result)
            width = 340
            height = self._estimated_bubble_height(content)
            frame = self.pet_window.frame()
            x = max(24, frame.origin.x - width + 120)
            y = frame.origin.y + 70

            if self.bubble_window is None:
                self.bubble_window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                    NSMakeRect(x, y, width, height),
                    NSBorderlessWindowMask,
                    NSBackingStoreBuffered,
                    False,
                )
                self.bubble_window.setOpaque_(False)
                self.bubble_window.setHasShadow_(True)
                self.bubble_window.setBackgroundColor_(NSColor.clearColor())
                self.bubble_window.setLevel_(NSFloatingWindowLevel)
                self.bubble_window.setIgnoresMouseEvents_(True)
                bubble_view = CocoaBubbleView.alloc().initWithFrame_(NSMakeRect(0, 0, width, height))
                self.bubble_window.setContentView_(bubble_view)
            else:
                self.bubble_window.setFrame_display_(NSMakeRect(x, y, width, height), True)

            self.bubble_window.contentView().setFrame_(NSMakeRect(0, 0, width, height))
            self.bubble_window.contentView().updatePayload_(content)
            self.bubble_window.orderFrontRegardless()
            self.performSelector_withObject_afterDelay_("hideBubble:", None, 8.0)

        def hideBubble_(self, _payload):
            if self.bubble_window is not None:
                self.bubble_window.orderOut_(None)

        def _show_message(self, text):
            self.showBubblePayload_({"mode": "system", "text": text})

        def show_error_message(self, text, recover=True):
            self.showBubblePayload_({"mode": "error", "text": text})
            if recover:
                self.performSelector_withObject_afterDelay_("setIdleState:", None, 5.0)

        def _show_startup_hint(self):
            self._show_message(STARTUP_HINT)

        def show_demo_result(self):
            self._show_message(NO_EXPLAIN_HINT)


class TkDeskPet:
    def __init__(self) -> None:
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
            width=78,
            height=78,
            bg=self.window_bg,
            highlightthickness=0,
            bd=0,
        )
        self.cv.pack()

        pet_fill = "#8b8cfc"
        self.pet_parts = [
            self.cv.create_oval(8, 2, 28, 22, fill=pet_fill, outline=""),
            self.cv.create_oval(50, 2, 70, 22, fill=pet_fill, outline=""),
            self.cv.create_oval(0, 24, 18, 46, fill=pet_fill, outline=""),
            self.cv.create_oval(60, 24, 78, 46, fill=pet_fill, outline=""),
            self.cv.create_oval(14, 58, 30, 78, fill=pet_fill, outline=""),
            self.cv.create_oval(48, 58, 64, 78, fill=pet_fill, outline=""),
        ]
        self.body = self.cv.create_oval(8, 8, 70, 70, fill=pet_fill, outline="")
        self.highlight = self.cv.create_oval(18, 16, 34, 30, fill="#a7a3ff", outline="")
        self.pet_parts.extend([self.body, self.highlight])
        self.eye_l = self.cv.create_oval(24, 26, 34, 36, fill="white", outline="")
        self.eye_r = self.cv.create_oval(44, 26, 54, 36, fill="white", outline="")
        self.cv.create_oval(27, 29, 31, 33, fill="#1a1b1e", outline="")
        self.cv.create_oval(47, 29, 51, 33, fill="#1a1b1e", outline="")
        self.mouth = self.cv.create_arc(
            33,
            41,
            45,
            51,
            start=0,
            extent=-180,
            style=tk.ARC,
            outline="white",
            width=3,
        )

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
            if is_probable_file_path_clipboard(candidate):
                self.last_clipboard_text = candidate
                logging.info("clipboard_ignored reason=file_path chars=%s", len(candidate))
                self.win.after(2000, self._poll_clipboard)
                return
            if is_probable_sensitive_or_non_language_clipboard(candidate):
                self.last_clipboard_text = candidate
                logging.info(
                    "clipboard_ignored reason=non_language_or_sensitive chars=%s",
                    len(candidate),
                )
                self.win.after(2000, self._poll_clipboard)
                return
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
            logging.info(
                "translation_success mode=%s chars=%s",
                mode,
                len(result.text),
            )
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
            for shape in self.pet_parts:
                self.cv.itemconfig(shape, fill="#f59e0b")
            self.cv.itemconfig(self.highlight, fill="#ffc65c")
            self.cv.coords(self.mouth, 32, 40, 46, 58)
            self.cv.itemconfig(self.mouth, start=0, extent=359)
        elif state == "error":
            for shape in self.pet_parts:
                self.cv.itemconfig(shape, fill="#6b7280")
            self.cv.itemconfig(self.highlight, fill="#8a90a0")
            self.cv.coords(self.mouth, 33, 45, 45, 53)
            self.cv.itemconfig(self.mouth, start=0, extent=-180)
        else:
            for shape in self.pet_parts:
                self.cv.itemconfig(shape, fill="#8b8cfc")
            self.cv.itemconfig(self.highlight, fill="#a7a3ff")
            self.cv.coords(self.mouth, 33, 41, 45, 51)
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
        self._show_message(NO_EXPLAIN_HINT)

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
        if USE_COCOA_PET and sys.platform == "darwin":
            CocoaDeskPet.alloc().init().start()
        else:
            TkDeskPet()
    except MissingAPIKeyError:
        show_startup_error(
            "没有检测到 DEEPSEEK_API_KEY。\n\n"
            "先配置环境变量，再启动桌宠。"
        )


if __name__ == "__main__":
    main()
