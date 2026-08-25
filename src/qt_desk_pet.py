"""Qt display layer for the English desktop pet.

This keeps the existing translation behavior while replacing Tk's window layer
with a genuinely translucent, frameless, always-on-top Qt window.
"""

from __future__ import annotations

import logging
import math
import os
import re
import subprocess
import sys
import threading
import time

try:
    from AppKit import (
        NSApplication,
        NSPasteboard,
        NSPasteboardTypeString,
    )
except ImportError:  # pragma: no cover - non-macOS fallback
    NSApplication = None
    NSPasteboard = None
    NSPasteboardTypeString = None

from PySide6.QtCore import QByteArray, QBuffer, QEasingCurve, QIODevice, QLockFile, QObject, QPoint, QPropertyAnimation, QRect, QRectF, QSettings, QSize, Qt, QTimer, Property, Signal
from PySide6.QtGui import QActionGroup, QColor, QCursor, QFont, QMouseEvent, QPainter, QPainterPath, QPen, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)


OCR_LIST_BULLETS = "•●▪◦‣⁃"


def normalize_ocr_list_spacing(text: str) -> str:
    """Give OCR bullet-list lines one consistent text inset."""
    return re.sub(
        rf"(?m)^([ \t]*[{re.escape(OCR_LIST_BULLETS)}])[ \t]*",
        r"\1 ",
        text,
    )

try:
    from .clipboard_history import (
        ClipboardHistoryEntry,
        ClipboardHistoryStore,
        is_probable_url_clipboard,
    )
except ImportError:  # direct launch: python src/qt_desk_pet.py
    from clipboard_history import (
        ClipboardHistoryEntry,
        ClipboardHistoryStore,
        is_probable_url_clipboard,
    )

try:
    from .desk_pet_v2 import (
        ARTICLE_INPUT_MAX_CHARS,
        AUTO_QUICK_MAX_MULTILINGUAL_UNITS,
        AUTO_QUICK_MAX_WORDS,
        MAX_INPUT_CHARS,
        MIN_TRIGGER_INTERVAL_SECONDS,
        PARAGRAPH_EXPLAIN_MAX_WORDS,
        LOG_PATH,
        AVAILABLE_MODELS,
        DEFAULT_MODEL,
        DeepSeekClient,
        LANGUAGE_NAMES_EN,
        LANGUAGE_NATIVE_NAMES,
        MissingAPIKeyError,
        SUPPORTED_LANGUAGES,
        TranslationResult,
        choose_support_language,
        choose_target_language,
        count_english_words,
        count_source_units,
        detect_text_language,
        is_quick_translation_mode,
        is_probable_file_path_clipboard,
        is_probable_sensitive_or_non_language_clipboard,
        load_api_key,
        save_api_key,
        multilingual_mode_profile,
        multilingual_pair_profile,
        quick_mode_profile,
        quick_mode_languages,
        split_article_paragraphs,
        translation_direction_label,
        translation_mode_for,
    )
except ImportError:  # direct launch: python src/qt_desk_pet.py
    from desk_pet_v2 import (
        ARTICLE_INPUT_MAX_CHARS,
        AUTO_QUICK_MAX_MULTILINGUAL_UNITS,
        AUTO_QUICK_MAX_WORDS,
        MAX_INPUT_CHARS,
        MIN_TRIGGER_INTERVAL_SECONDS,
        PARAGRAPH_EXPLAIN_MAX_WORDS,
        LOG_PATH,
        AVAILABLE_MODELS,
        DEFAULT_MODEL,
        DeepSeekClient,
        LANGUAGE_NAMES_EN,
        LANGUAGE_NATIVE_NAMES,
        MissingAPIKeyError,
        SUPPORTED_LANGUAGES,
        TranslationResult,
        choose_support_language,
        choose_target_language,
        count_english_words,
        count_source_units,
        detect_text_language,
        is_quick_translation_mode,
        is_probable_file_path_clipboard,
        is_probable_sensitive_or_non_language_clipboard,
        load_api_key,
        save_api_key,
        multilingual_mode_profile,
        multilingual_pair_profile,
        quick_mode_profile,
        quick_mode_languages,
        split_article_paragraphs,
        translation_direction_label,
        translation_mode_for,
    )

try:
    from .ocr_backend import OcrResult, create_default_ocr_backend
except ImportError:  # direct launch: python src/qt_desk_pet.py
    from ocr_backend import OcrResult, create_default_ocr_backend

try:
    from .global_hotkey import (
        GlobalClipboardHistoryHotkey,
        GlobalScreenshotHotkey,
    )
except ImportError:  # direct launch: python src/qt_desk_pet.py
    from global_hotkey import GlobalClipboardHistoryHotkey, GlobalScreenshotHotkey


UI_TEXT = {
    "zh": {
        "menu_screenshot": "截图翻译",
        "menu_primary": "主要阅读语言",
        "menu_secondary": "第二语言",
        "menu_interface": "界面语言",
        "menu_model": "翻译模型",
        "menu_auto_translate": "启动翻译",
        "auto_translate_on": "复制后自动翻译已开启。\n符合安全和语言条件的内容会继续生成翻译。",
        "auto_translate_off": "复制后自动翻译已关闭。\n后续复制不会调用翻译 API；你仍可在剪贴板历史中手动处理。",
        "model_flash": "快速 · DeepSeek V4 Flash",
        "model_pro": "高质量 · DeepSeek V4 Pro（成本较高）",
        "model_changed": "翻译模型已切换为 {model}。\n旧缓存已经隔离；请重新复制或截图生成新结果。",
        "model_busy": "当前翻译尚未完成。请等待本次请求结束后再切换模型。",
        "menu_follow": "跟随主要阅读语言",
        "menu_reconfigure_key": "重新配置 API Key",
        "api_key_title": "重新配置 API Key",
        "api_key_prompt": "请输入新的 DeepSeek API Key：",
        "api_key_empty": "API Key 不能为空，原有配置未更改。",
        "api_key_success": "API Key 已保存并立即生效。",
        "api_key_failure": "API Key 保存失败，原有配置保持不变。",
        "screenshot_hint": "拖动框选需要识别的区域 · Esc 取消",
        "screenshot_preview_title": "截图翻译 · 交互预览",
        "screenshot_preview_summary": "已框选 {width} × {height} 像素",
        "screenshot_preview_note": "本阶段只在本地识别文字，不会调用翻译 API。识别结果可以手动修改。",
        "ocr_title": "识别文字（可编辑）",
        "ocr_loading": "正在使用系统 OCR 识别…",
        "ocr_result": "已识别 {lines} 行 · 平均置信度 {confidence}%",
        "ocr_empty": "没有识别到文字。可以重新截图，或在这里手动输入。",
        "ocr_failed": "本地 OCR 暂时失败：{message}\n\n截图仍然保留，可以重新截图。",
        "screenshot_retry": "重新截图",
        "screenshot_done": "完成验收",
        "ocr_workspace_long_title": "长文 OCR 核对",
        "ocr_workspace_long_banner": "普通长文 · 仅在确认后进入文章模式",
        "ocr_workspace_long_note": "识别与修改都只在本地进行。确认后会打开文章模式，并开始生成概览；翻译与难点仍由你在文章窗口中分别触发。",
        "ocr_workspace_open_article": "确认并打开文章模式",
        "ocr_workspace_risk_title": "风险文本隔离核对",
        "ocr_workspace_risk_banner": "检测到网址、路径、密钥形态或无法确认的机器文本",
        "ocr_workspace_risk_note": "这段内容只保留在本地供核对，不会发送给翻译 API，也不提供文章处理入口。若它其实是自然语言，请重新框选更完整的上下文。",
        "ocr_workspace_close": "关闭",
        "screenshot_capture_error": "暂时无法读取所选屏幕区域。请检查屏幕录制权限后重试。",
        "ocr_quick_title": "OCR 速读",
        "ocr_detail_title": "OCR 详细解释",
        "ocr_source_label": "OCR 识别原文",
        "ocr_expand_review": "展开核对",
        "ocr_collapse_review": "收起核对",
        "ocr_save_review": "保存核对",
        "ocr_translation_pending": "翻译将在下一阶段接入；本轮不会调用 API。",
        "ocr_quick_translation_loading": "正在生成速读译文…",
        "ocr_quick_translation_failed": "速读翻译失败：{message}",
        "ocr_quick_translation_retry": "重试翻译",
        "ocr_detail_open": "详细解释",
        "ocr_detail_review_note": "请先核对识别原文；确认前只进行本地 OCR。",
        "ocr_detail_confirm": "确认并详细解释",
        "ocr_detail_result_title": "段落详解",
        "ocr_detail_loading": "正在生成段落概览、结构、关键句与语言辅助…",
        "ocr_detail_failed": "详细解释失败：{message}",
        "ocr_detail_retry": "重试详解",
        "ocr_back_review": "返回核对",
        "ocr_route_count": "{count} 个识别单位",
        "ocr_route_count_quick": "{count} {unit} · 速读≤{limit}",
        "ocr_route_count_detail": "{count} {unit} · 详解≤{limit}",
        "ocr_unit_words": "词",
        "ocr_unit_hanzi": "个汉字",
        "ocr_unit_chars": "个字符",
        "ocr_hover_close": "移开后 5 秒关闭",
        "ocr_hover_hold": "悬停中 · 保持显示",
        "menu_exit": "退出桌宠",
        "title_quick": "速读模式",
        "title_explain": "解释模式",
        "title_paragraph": "段落解释",
        "title_full": "完整翻译",
        "title_article_offer": "文章模式",
        "title_system": "系统提示",
        "title_error": "需要处理一下",
        "subtitle_quick": "翻译完成，可以继续阅读",
        "subtitle_english": "英文表达已经生成",
        "subtitle_explain": "按需多看一层",
        "subtitle_paragraph": "先看结构，不全文翻译",
        "subtitle_full": "所选原文的完整译文",
        "subtitle_article_offer": "长内容由你决定是否展开",
        "subtitle_system": "当前状态",
        "subtitle_error": "我先暂停这次请求",
        "footer_new_english": "复制新的英文会再次触发",
        "footer_compressed": "结果已压缩；双击我看段落解释",
        "footer_new_bilingual": "复制新的中文或英文会再次触发",
        "footer_target": "右键桌宠可调整语言设置",
        "footer_full_primary": "完整翻译只使用主要语言；需要其他语言时，请右键切换主要语言后重新生成",
        "footer_error": "可检查网络、API key 或稍后重试",
        "button_explain": "再解释一下",
        "button_full": "查看完整翻译",
        "button_article": "打开文章模式",
        "startup": "语言桌宠已启动。复制支持语言会自动识别并速读翻译；英文可双击解释，右键设置或退出。",
        "startup_auto_off": "语言桌宠已启动。复制后自动翻译当前关闭，不会自动调用翻译 API；可在右键菜单重新开启。",
        "loading": "已读取剪贴板，正在翻译…",
        "settings_changed": "语言设置已更新。\n主要阅读语言：{primary}\n第二语言：{secondary}\n界面语言：{interface}",
        "settings_recopy": "主要或第二语言已经变化。当前内容仍保留旧结果，不会自动重新调用。\n请重新复制原文，以按新语言设置生成。",
        "same_language": "主要阅读语言和第二语言不能相同。",
        "quick_over_limit": "这段约 {count} 个{source}{unit}，超过当前多语言速读范围。\n段落和文章模式将在 v3.2-C / D 接入。",
        "clipboard_missing": "当前环境暂时无法读取剪贴板内容。",
        "error_timeout": "这次响应有点慢，我先回到待机。你可以稍后重新复制一次。",
        "error_key": "API key 可能无效，请检查 .env 或环境变量。",
        "error_network": "网络连接似乎有问题，暂时连不上翻译服务。",
        "error_incomplete": "翻译服务返回了不完整内容，请手动重试一次。",
        "error_generic": "翻译请求失败了，我先回到待机。你可以稍后再试。",
        "no_explain": "还没有可解释的英文。先复制一段英文试试。",
        "ocr_workspace_history_pending": "最近一次操作是长文 OCR。当前截图已经释放；文字历史将在长文 OCR 工作台阶段接入。",
        "ocr_risk_history_blocked": "最近一次 OCR 内容已被风险隔离。它不会恢复到翻译或文章模式；需要时请重新截图并包含更完整的自然语言上下文。",
        "quick_only": "当前多语言第一版先提供速读结果。深入解释和改写会在后续小版本补充。",
        "no_full": "还没有可以翻译的原文。先复制一段文字试试。",
        "short_only": "当前多语言第一版只处理短文本，较长内容请先分段复制。",
    },
    "en": {
        "menu_screenshot": "Screenshot translation",
        "menu_primary": "Primary reading language",
        "menu_secondary": "Secondary language",
        "menu_interface": "Interface language",
        "menu_model": "Translation model",
        "menu_auto_translate": "Translation",
        "auto_translate_on": "Automatic translation after copying is on.\nEligible safe-language text will continue to be translated.",
        "auto_translate_off": "Automatic translation after copying is off.\nNew clipboard text will not call the translation API; you can still process it manually from clipboard history.",
        "model_flash": "Fast · DeepSeek V4 Flash",
        "model_pro": "Higher quality · DeepSeek V4 Pro (higher cost)",
        "model_changed": "Translation model changed to {model}.\nPrevious cache is isolated; copy or capture again for a new result.",
        "model_busy": "A translation is still running. Change the model after it finishes.",
        "menu_follow": "Follow primary language",
        "menu_reconfigure_key": "Reconfigure API Key",
        "api_key_title": "Reconfigure API Key",
        "api_key_prompt": "Enter a new DeepSeek API Key:",
        "api_key_empty": "The API Key cannot be empty. The existing configuration was not changed.",
        "api_key_success": "The API Key was saved and is now active.",
        "api_key_failure": "The API Key could not be saved. The existing configuration was kept.",
        "screenshot_hint": "Drag to select an area · Esc to cancel",
        "screenshot_preview_title": "Screenshot translation · Interaction preview",
        "screenshot_preview_summary": "Selected {width} × {height} pixels",
        "screenshot_preview_note": "This stage recognizes text locally and does not call the translation API. You can edit the result.",
        "ocr_title": "Recognized text (editable)",
        "ocr_loading": "Recognizing with the system OCR…",
        "ocr_result": "Recognized {lines} lines · average confidence {confidence}%",
        "ocr_empty": "No text was recognized. Capture again or type here manually.",
        "ocr_failed": "Local OCR failed: {message}\n\nThe screenshot is still available; you can capture again.",
        "screenshot_retry": "Capture again",
        "screenshot_done": "Finish review",
        "ocr_workspace_long_title": "Long OCR Review",
        "ocr_workspace_long_banner": "Long-form text · Article Mode starts only after confirmation",
        "ocr_workspace_long_note": "Recognition and edits stay local. Confirming opens Article Mode and starts its overview; translation and difficulty analysis remain separate actions in that window.",
        "ocr_workspace_open_article": "Confirm and open Article Mode",
        "ocr_workspace_risk_title": "Risk-text quarantine",
        "ocr_workspace_risk_banner": "A URL, path, key-like string, or unverified machine text was detected",
        "ocr_workspace_risk_note": "This content remains local for review. It will not be sent to the translation API and has no article-processing action. If it is natural language, capture a more complete surrounding passage.",
        "ocr_workspace_close": "Close",
        "screenshot_capture_error": "The selected screen area could not be read. Check screen-recording permission and try again.",
        "ocr_quick_title": "OCR Quick Read",
        "ocr_detail_title": "OCR Detailed Explanation",
        "ocr_source_label": "OCR source text",
        "ocr_expand_review": "Review source",
        "ocr_collapse_review": "Collapse review",
        "ocr_save_review": "Save review",
        "ocr_translation_pending": "Translation will be added in the next stage; no API is called now.",
        "ocr_quick_translation_loading": "Generating the quick translation…",
        "ocr_quick_translation_failed": "Quick translation failed: {message}",
        "ocr_quick_translation_retry": "Retry translation",
        "ocr_detail_open": "Detailed explanation",
        "ocr_detail_review_note": "Review the OCR text first; only local OCR runs before confirmation.",
        "ocr_detail_confirm": "Confirm and explain",
        "ocr_detail_result_title": "Paragraph explanation",
        "ocr_detail_loading": "Generating the overview, structure, key sentence, and language support…",
        "ocr_detail_failed": "Detailed explanation failed: {message}",
        "ocr_detail_retry": "Retry explanation",
        "ocr_back_review": "Back to review",
        "ocr_route_count": "{count} recognized units",
        "ocr_route_count_quick": "{count} {unit} · quick≤{limit}",
        "ocr_route_count_detail": "{count} {unit} · detail≤{limit}",
        "ocr_unit_words": "words",
        "ocr_unit_hanzi": "Han characters",
        "ocr_unit_chars": "characters",
        "ocr_hover_close": "Closes 5 seconds after leaving",
        "ocr_hover_hold": "Hovering · kept open",
        "menu_exit": "Quit Language Pet",
        "title_quick": "Quick Read",
        "title_explain": "Explanation",
        "title_paragraph": "Paragraph Guide",
        "title_full": "Full Translation",
        "title_article_offer": "Article Mode",
        "title_system": "System",
        "title_error": "Something needs attention",
        "subtitle_quick": "Translation complete — keep reading",
        "subtitle_english": "English version generated",
        "subtitle_explain": "Open another layer only when needed",
        "subtitle_paragraph": "See the structure before the full translation",
        "subtitle_full": "Complete translation of the selected text",
        "subtitle_article_offer": "You decide whether to open long content",
        "subtitle_system": "Current status",
        "subtitle_error": "This request has been paused",
        "footer_new_english": "Copy new English text to trigger again",
        "footer_compressed": "Result shortened; double-click the pet for a paragraph guide",
        "footer_new_bilingual": "Copy new Chinese or English text to trigger again",
        "footer_target": "Right-click the pet to change language settings",
        "footer_full_primary": "Full translation uses the primary language only; right-click to change it and regenerate",
        "footer_error": "Check the network or API key, then try again",
        "button_explain": "Explain more",
        "button_full": "View full translation",
        "button_article": "Open article mode",
        "startup": "Language Pet is running. Copy supported text to translate automatically; double-click for English explanations, or right-click for settings and quit.",
        "startup_auto_off": "Language Pet is running with automatic translation off. New clipboard text will not call the translation API; use the right-click menu to turn it back on.",
        "loading": "Clipboard text received. Translating…",
        "settings_changed": "Language settings updated.\nPrimary: {primary}\nSecondary: {secondary}\nInterface: {interface}",
        "settings_recopy": "The primary or secondary language changed. The current content keeps its previous result and will not be regenerated automatically.\nCopy the source text again to use the new settings.",
        "same_language": "Primary and secondary languages must be different.",
        "quick_over_limit": "This {source} text contains about {count} {unit}, beyond the current quick-translation limit.\nParagraph and article support will be added in v3.2-C / D.",
        "clipboard_missing": "Clipboard content is not available in the current environment.",
        "error_timeout": "The response took too long. The pet has returned to idle; copy the text again later.",
        "error_key": "The API key may be invalid. Check .env or the environment variable.",
        "error_network": "The translation service cannot be reached. Check the network connection.",
        "error_incomplete": "The translation service returned incomplete content. Please retry manually.",
        "error_generic": "The translation request failed. The pet has returned to idle; try again later.",
        "no_explain": "There is no English text to explain yet. Copy some English text first.",
        "ocr_workspace_history_pending": "The latest action was long-form OCR. Its screenshot has been released; text history will be added with the long-form OCR workspace.",
        "ocr_risk_history_blocked": "The latest OCR content was quarantined as risk text. It will not reopen in translation or Article Mode; capture again with more complete natural-language context if needed.",
        "quick_only": "This multilingual version currently provides quick translation only. Deeper explanations and rewriting will be added later.",
        "no_full": "There is no source text to translate yet. Copy some English text first.",
        "short_only": "This multilingual version currently handles short text only. Copy a shorter section for now.",
    },
    "ja": {
        "menu_screenshot": "スクリーンショット翻訳",
        "menu_primary": "主な読書言語",
        "menu_secondary": "第二言語",
        "menu_interface": "表示言語",
        "menu_model": "翻訳モデル",
        "menu_auto_translate": "翻訳を開始",
        "auto_translate_on": "コピー後の自動翻訳をオンにしました。\n安全と言語の条件を満たすテキストは引き続き翻訳されます。",
        "auto_translate_off": "コピー後の自動翻訳をオフにしました。\n今後のコピーでは翻訳 API を呼び出しません。履歴から手動で処理できます。",
        "model_flash": "高速 · DeepSeek V4 Flash",
        "model_pro": "高品質 · DeepSeek V4 Pro（高コスト）",
        "model_changed": "翻訳モデルを {model} に変更しました。\n以前のキャッシュは分離されました。もう一度コピーまたは撮影してください。",
        "model_busy": "翻訳を処理中です。完了してからモデルを変更してください。",
        "menu_follow": "主な読書言語に合わせる",
        "menu_reconfigure_key": "API Keyを再設定",
        "api_key_title": "API Keyを再設定",
        "api_key_prompt": "新しいDeepSeek API Keyを入力してください：",
        "api_key_empty": "API Keyは空にできません。以前の設定は変更されていません。",
        "api_key_success": "API Keyを保存し、すぐに反映しました。",
        "api_key_failure": "API Keyを保存できませんでした。以前の設定を維持します。",
        "screenshot_hint": "ドラッグして範囲を選択 · Escでキャンセル",
        "screenshot_preview_title": "スクリーンショット翻訳・操作プレビュー",
        "screenshot_preview_summary": "{width} × {height} ピクセルを選択しました",
        "screenshot_preview_note": "この段階では端末内で文字を認識し、翻訳APIは呼び出しません。結果は編集できます。",
        "ocr_title": "認識したテキスト（編集可能）",
        "ocr_loading": "システムOCRで認識しています…",
        "ocr_result": "{lines}行を認識・平均信頼度 {confidence}%",
        "ocr_empty": "文字を認識できませんでした。再撮影するか、ここに入力してください。",
        "ocr_failed": "ローカルOCRに失敗しました：{message}\n\n画像は保持されています。再撮影できます。",
        "screenshot_retry": "もう一度撮る",
        "screenshot_done": "確認完了",
        "ocr_workspace_long_title": "長文OCRの確認",
        "ocr_workspace_long_banner": "通常の長文・確認後にのみ記事モードへ進みます",
        "ocr_workspace_long_note": "認識と修正はローカルだけで行います。確認すると記事モードが開き、概要生成が始まります。翻訳と難点分析は記事画面で個別に実行します。",
        "ocr_workspace_open_article": "確認して記事モードを開く",
        "ocr_workspace_risk_title": "リスク文字列の隔離確認",
        "ocr_workspace_risk_banner": "URL、パス、キー形式、または未確認の機械文字列を検出しました",
        "ocr_workspace_risk_note": "この内容は確認用にローカルだけで保持し、翻訳APIへ送信しません。記事処理の入口も表示しません。自然文の場合は、周囲を含めてもう一度撮影してください。",
        "ocr_workspace_close": "閉じる",
        "screenshot_capture_error": "選択した画面領域を読み取れません。画面収録の権限を確認して再試行してください。",
        "ocr_quick_title": "OCRクイック読解",
        "ocr_detail_title": "OCR詳しい説明",
        "ocr_source_label": "OCR認識原文",
        "ocr_expand_review": "原文を確認",
        "ocr_collapse_review": "確認を閉じる",
        "ocr_save_review": "確認を保存",
        "ocr_translation_pending": "翻訳は次の段階で追加します。今回はAPIを呼び出しません。",
        "ocr_quick_translation_loading": "速読翻訳を生成しています…",
        "ocr_quick_translation_failed": "速読翻訳に失敗しました：{message}",
        "ocr_quick_translation_retry": "翻訳を再試行",
        "ocr_detail_open": "詳しく説明",
        "ocr_detail_review_note": "先に認識原文を確認してください。確定前はローカルOCRのみ実行します。",
        "ocr_detail_confirm": "確認して詳しく説明",
        "ocr_detail_result_title": "段落の詳しい説明",
        "ocr_detail_loading": "概要・構成・重要文・言語サポートを生成しています…",
        "ocr_detail_failed": "詳しい説明に失敗しました：{message}",
        "ocr_detail_retry": "説明を再試行",
        "ocr_back_review": "確認に戻る",
        "ocr_route_count": "認識単位 {count}",
        "ocr_route_count_quick": "{count}{unit}・速読≤{limit}",
        "ocr_route_count_detail": "{count}{unit}・詳解≤{limit}",
        "ocr_unit_words": "語",
        "ocr_unit_hanzi": "漢字",
        "ocr_unit_chars": "文字",
        "ocr_hover_close": "離れてから5秒で閉じます",
        "ocr_hover_hold": "ホバー中・表示を維持",
        "menu_exit": "Language Petを終了",
        "title_quick": "クイック翻訳",
        "title_explain": "詳しい説明",
        "title_paragraph": "段落ガイド",
        "title_full": "全文翻訳",
        "title_article_offer": "記事モード",
        "title_system": "システム",
        "title_error": "確認が必要です",
        "subtitle_quick": "翻訳が完了しました",
        "subtitle_english": "英語表現を作成しました",
        "subtitle_explain": "必要なときだけ詳しく確認",
        "subtitle_paragraph": "全文翻訳の前に構成を確認",
        "subtitle_full": "選択した文章の完全な翻訳",
        "subtitle_article_offer": "長文を開くか選べます",
        "subtitle_system": "現在の状態",
        "subtitle_error": "このリクエストを一時停止しました",
        "footer_new_english": "新しい英語をコピーすると再実行します",
        "footer_compressed": "結果を短縮しました。ダブルクリックで段落ガイドを表示",
        "footer_new_bilingual": "新しい中国語または英語をコピーすると再実行します",
        "footer_target": "右クリックで言語設定を変更できます",
        "footer_full_primary": "全文翻訳は主な言語のみを使用します。別の言語が必要な場合は右クリックで変更して再生成してください",
        "footer_error": "ネットワークまたはAPIキーを確認してください",
        "button_explain": "詳しく説明",
        "button_full": "全文翻訳を見る",
        "button_article": "記事モードを開く",
        "startup": "Language Petを起動しました。対応言語のテキストをコピーすると自動翻訳します。右クリックで設定または終了できます。",
        "startup_auto_off": "Language Petを起動しました。コピー後の自動翻訳はオフです。翻訳 API は自動で呼び出されません。右クリックで再度オンにできます。",
        "loading": "クリップボードのテキストを受け取りました。翻訳中…",
        "settings_changed": "言語設定を更新しました。\n主な言語：{primary}\n第二言語：{secondary}\n表示言語：{interface}",
        "settings_recopy": "主な言語または第二言語が変更されました。現在の内容は以前の結果を保持し、自動では再生成しません。\n新しい設定を使うには原文をもう一度コピーしてください。",
        "same_language": "主な読書言語と第二言語は別の言語にしてください。",
        "quick_over_limit": "この{source}テキストは約{count}{unit}あり、現在のクイック翻訳の上限を超えています。\n段落・記事モードはv3.2-C / Dで対応します。",
        "clipboard_missing": "現在の環境ではクリップボードを読み取れません。",
        "error_timeout": "応答に時間がかかりすぎました。しばらくしてからもう一度コピーしてください。",
        "error_key": "APIキーが無効な可能性があります。.envまたは環境変数を確認してください。",
        "error_network": "翻訳サービスに接続できません。ネットワークを確認してください。",
        "error_incomplete": "翻訳サービスから不完全な内容が返されました。手動で再試行してください。",
        "error_generic": "翻訳に失敗しました。しばらくしてからもう一度お試しください。",
        "no_explain": "説明する英語テキストがありません。先に英語をコピーしてください。",
        "ocr_workspace_history_pending": "直前の操作は長文OCRです。画像はすでに解放されました。文字履歴は長文OCRワークスペースで追加します。",
        "ocr_risk_history_blocked": "直前のOCR内容はリスク文字列として隔離されました。翻訳や記事モードには復元しません。必要な場合は、自然文の前後を含めてもう一度撮影してください。",
        "quick_only": "現在の多言語版はクイック翻訳のみ対応しています。詳しい説明と書き換えは後で追加します。",
        "no_full": "翻訳する原文がありません。先にテキストをコピーしてください。",
        "short_only": "現在の多言語版は短文のみ対応しています。短く分けてコピーしてください。",
    },
    "ko": {
        "menu_screenshot": "스크린샷 번역",
        "menu_primary": "주요 읽기 언어",
        "menu_secondary": "보조 언어",
        "menu_interface": "인터페이스 언어",
        "menu_model": "번역 모델",
        "menu_auto_translate": "번역 시작",
        "auto_translate_on": "복사 후 자동 번역을 켰습니다.\n안전 및 언어 조건을 충족하는 텍스트는 계속 번역됩니다.",
        "auto_translate_off": "복사 후 자동 번역을 껐습니다.\n이후 복사 내용은 번역 API를 호출하지 않으며 기록에서 수동으로 처리할 수 있습니다.",
        "model_flash": "빠른 모델 · DeepSeek V4 Flash",
        "model_pro": "고품질 · DeepSeek V4 Pro (비용 높음)",
        "model_changed": "번역 모델을 {model}(으)로 변경했습니다.\n이전 캐시는 분리되었습니다. 다시 복사하거나 캡처하세요.",
        "model_busy": "번역이 진행 중입니다. 완료된 후 모델을 변경하세요.",
        "menu_follow": "주요 읽기 언어 따르기",
        "menu_reconfigure_key": "API Key 재설정",
        "api_key_title": "API Key 재설정",
        "api_key_prompt": "새 DeepSeek API Key를 입력하세요:",
        "api_key_empty": "API Key는 비워 둘 수 없습니다. 기존 설정은 변경되지 않았습니다.",
        "api_key_success": "API Key가 저장되어 즉시 적용되었습니다.",
        "api_key_failure": "API Key를 저장하지 못했습니다. 기존 설정을 유지합니다.",
        "screenshot_hint": "드래그하여 영역 선택 · Esc로 취소",
        "screenshot_preview_title": "스크린샷 번역 · 상호작용 미리보기",
        "screenshot_preview_summary": "{width} × {height} 픽셀을 선택했습니다",
        "screenshot_preview_note": "이 단계에서는 기기에서만 문자를 인식하며 번역 API를 호출하지 않습니다. 결과를 편집할 수 있습니다.",
        "ocr_title": "인식된 텍스트 (편집 가능)",
        "ocr_loading": "시스템 OCR로 인식 중…",
        "ocr_result": "{lines}줄 인식 · 평균 신뢰도 {confidence}%",
        "ocr_empty": "문자를 인식하지 못했습니다. 다시 캡처하거나 직접 입력하세요.",
        "ocr_failed": "로컬 OCR 실패: {message}\n\n스크린샷은 유지됩니다. 다시 캡처할 수 있습니다.",
        "screenshot_retry": "다시 캡처",
        "screenshot_done": "검수 완료",
        "ocr_workspace_long_title": "장문 OCR 검수",
        "ocr_workspace_long_banner": "일반 장문 · 확인 후에만 글 모드로 이동",
        "ocr_workspace_long_note": "인식과 수정은 로컬에서만 이루어집니다. 확인하면 글 모드가 열리고 개요 생성이 시작됩니다. 번역과 난점 분석은 글 창에서 각각 실행합니다.",
        "ocr_workspace_open_article": "확인하고 글 모드 열기",
        "ocr_workspace_risk_title": "위험 문자열 격리 검수",
        "ocr_workspace_risk_banner": "URL, 경로, 키 형태 또는 확인되지 않은 기계 문자열이 감지되었습니다",
        "ocr_workspace_risk_note": "이 내용은 검수용으로 로컬에만 남으며 번역 API로 전송되지 않습니다. 글 처리 기능도 제공하지 않습니다. 자연어라면 주변 문맥을 더 포함해 다시 캡처하세요.",
        "ocr_workspace_close": "닫기",
        "screenshot_capture_error": "선택한 화면 영역을 읽을 수 없습니다. 화면 기록 권한을 확인한 후 다시 시도하세요.",
        "ocr_quick_title": "OCR 빠른 읽기",
        "ocr_detail_title": "OCR 자세한 설명",
        "ocr_source_label": "OCR 인식 원문",
        "ocr_expand_review": "원문 확인",
        "ocr_collapse_review": "확인 접기",
        "ocr_save_review": "확인 저장",
        "ocr_translation_pending": "번역은 다음 단계에서 추가합니다. 이번에는 API를 호출하지 않습니다.",
        "ocr_quick_translation_loading": "빠른 번역을 생성하는 중…",
        "ocr_quick_translation_failed": "빠른 번역 실패: {message}",
        "ocr_quick_translation_retry": "번역 다시 시도",
        "ocr_detail_open": "자세한 설명",
        "ocr_detail_review_note": "먼저 인식 원문을 확인하세요. 확정 전에는 로컬 OCR만 실행합니다.",
        "ocr_detail_confirm": "확인 후 자세히 설명",
        "ocr_detail_result_title": "문단 자세한 설명",
        "ocr_detail_loading": "개요, 구조, 핵심 문장과 언어 도움을 생성하는 중…",
        "ocr_detail_failed": "자세한 설명 실패: {message}",
        "ocr_detail_retry": "설명 다시 시도",
        "ocr_back_review": "확인으로 돌아가기",
        "ocr_route_count": "인식 단위 {count}개",
        "ocr_route_count_quick": "{count}{unit} · 빠른 읽기≤{limit}",
        "ocr_route_count_detail": "{count}{unit} · 상세≤{limit}",
        "ocr_unit_words": "단어",
        "ocr_unit_hanzi": "한자",
        "ocr_unit_chars": "문자",
        "ocr_hover_close": "벗어난 뒤 5초 후 닫힘",
        "ocr_hover_hold": "가리키는 중 · 계속 표시",
        "menu_exit": "Language Pet 종료",
        "title_quick": "빠른 번역",
        "title_explain": "자세한 설명",
        "title_paragraph": "문단 가이드",
        "title_full": "전체 번역",
        "title_article_offer": "글 모드",
        "title_system": "시스템",
        "title_error": "확인이 필요합니다",
        "subtitle_quick": "번역이 완료되었습니다",
        "subtitle_english": "영어 표현을 만들었습니다",
        "subtitle_explain": "필요할 때만 자세히 보기",
        "subtitle_paragraph": "전체 번역 전에 구조 확인",
        "subtitle_full": "선택한 원문의 전체 번역",
        "subtitle_article_offer": "긴 글을 열지 선택할 수 있습니다",
        "subtitle_system": "현재 상태",
        "subtitle_error": "이번 요청을 잠시 중단했습니다",
        "footer_new_english": "새 영어를 복사하면 다시 실행됩니다",
        "footer_compressed": "결과를 줄였습니다. 더블클릭하면 문단 가이드를 봅니다",
        "footer_new_bilingual": "새 중국어나 영어를 복사하면 다시 실행됩니다",
        "footer_target": "오른쪽 클릭으로 언어 설정을 변경할 수 있습니다",
        "footer_full_primary": "전체 번역은 주요 언어만 사용합니다. 다른 언어가 필요하면 오른쪽 클릭으로 변경한 뒤 다시 생성하세요",
        "footer_error": "네트워크 또는 API 키를 확인하세요",
        "button_explain": "더 자세히",
        "button_full": "전체 번역 보기",
        "button_article": "글 모드 열기",
        "startup": "Language Pet이 실행 중입니다. 지원 언어를 복사하면 자동 번역합니다. 오른쪽 클릭으로 설정하거나 종료할 수 있습니다.",
        "startup_auto_off": "Language Pet이 실행 중이며 복사 후 자동 번역은 꺼져 있습니다. 번역 API를 자동 호출하지 않으며 오른쪽 클릭으로 다시 켤 수 있습니다.",
        "loading": "클립보드 텍스트를 받았습니다. 번역 중…",
        "settings_changed": "언어 설정을 업데이트했습니다.\n주요 언어: {primary}\n보조 언어: {secondary}\n인터페이스: {interface}",
        "settings_recopy": "주요 언어 또는 보조 언어가 변경되었습니다. 현재 내용은 이전 결과를 유지하며 자동으로 다시 생성하지 않습니다.\n새 설정을 사용하려면 원문을 다시 복사하세요.",
        "same_language": "주요 읽기 언어와 보조 언어는 달라야 합니다.",
        "quick_over_limit": "이 {source} 텍스트는 약 {count}{unit}이며 현재 빠른 번역 범위를 넘습니다.\n문단 및 글 모드는 v3.2-C / D에서 지원합니다.",
        "clipboard_missing": "현재 환경에서 클립보드 내용을 읽을 수 없습니다.",
        "error_timeout": "응답 시간이 너무 길었습니다. 잠시 후 다시 복사해 주세요.",
        "error_key": "API 키가 올바르지 않을 수 있습니다. .env 또는 환경 변수를 확인하세요.",
        "error_network": "번역 서비스에 연결할 수 없습니다. 네트워크를 확인하세요.",
        "error_incomplete": "번역 서비스가 불완전한 내용을 반환했습니다. 수동으로 다시 시도하세요.",
        "error_generic": "번역 요청에 실패했습니다. 잠시 후 다시 시도하세요.",
        "no_explain": "설명할 영어 텍스트가 없습니다. 먼저 영어를 복사하세요.",
        "ocr_workspace_history_pending": "최근 작업은 장문 OCR입니다. 스크린샷은 이미 해제되었으며, 텍스트 기록은 장문 OCR 작업 공간 단계에서 추가됩니다.",
        "ocr_risk_history_blocked": "최근 OCR 내용은 위험 문자열로 격리되었습니다. 번역이나 글 모드로 복원하지 않습니다. 필요하면 자연어 문맥을 더 포함해 다시 캡처하세요.",
        "quick_only": "현재 다국어 버전은 빠른 번역만 지원합니다. 자세한 설명과 다시 쓰기는 나중에 추가됩니다.",
        "no_full": "번역할 원문이 없습니다. 먼저 텍스트를 복사하세요.",
        "short_only": "현재 다국어 버전은 짧은 텍스트만 지원합니다. 더 짧게 나누어 복사하세요.",
    },
    "fr": {
        "menu_screenshot": "Traduction par capture",
        "menu_primary": "Langue de lecture principale",
        "menu_secondary": "Langue secondaire",
        "menu_interface": "Langue de l’interface",
        "menu_model": "Modèle de traduction",
        "menu_auto_translate": "Traduction",
        "auto_translate_on": "La traduction automatique après copie est activée.\nLes textes sûrs et compatibles continueront à être traduits.",
        "auto_translate_off": "La traduction automatique après copie est désactivée.\nLes nouvelles copies n’appelleront pas l’API ; elles pourront être traitées manuellement depuis l’historique.",
        "model_flash": "Rapide · DeepSeek V4 Flash",
        "model_pro": "Qualité supérieure · DeepSeek V4 Pro (plus coûteux)",
        "model_changed": "Le modèle a été remplacé par {model}.\nL’ancien cache est isolé ; recopiez ou recapturez le texte.",
        "model_busy": "Une traduction est en cours. Changez de modèle après sa fin.",
        "menu_follow": "Suivre la langue principale",
        "menu_reconfigure_key": "Reconfigurer la clé API",
        "api_key_title": "Reconfigurer la clé API",
        "api_key_prompt": "Saisissez une nouvelle clé API DeepSeek :",
        "api_key_empty": "La clé API ne peut pas être vide. La configuration actuelle n’a pas été modifiée.",
        "api_key_success": "La clé API a été enregistrée et est active immédiatement.",
        "api_key_failure": "Impossible d’enregistrer la clé API. La configuration actuelle a été conservée.",
        "screenshot_hint": "Faites glisser pour sélectionner une zone · Échap pour annuler",
        "screenshot_preview_title": "Traduction par capture · Aperçu de l’interaction",
        "screenshot_preview_summary": "Zone sélectionnée : {width} × {height} pixels",
        "screenshot_preview_note": "Cette étape reconnaît le texte localement et n’appelle pas l’API de traduction. Le résultat reste modifiable.",
        "ocr_title": "Texte reconnu (modifiable)",
        "ocr_loading": "Reconnaissance avec l’OCR du système…",
        "ocr_result": "{lines} lignes reconnues · confiance moyenne {confidence}%",
        "ocr_empty": "Aucun texte reconnu. Reprenez la capture ou saisissez le texte ici.",
        "ocr_failed": "Échec de l’OCR local : {message}\n\nLa capture reste disponible ; vous pouvez recommencer.",
        "screenshot_retry": "Recommencer",
        "screenshot_done": "Terminer la vérification",
        "ocr_workspace_long_title": "Vérification OCR longue",
        "ocr_workspace_long_banner": "Texte long · le mode Article ne démarre qu’après confirmation",
        "ocr_workspace_long_note": "La reconnaissance et les corrections restent locales. La confirmation ouvre le mode Article et lance son aperçu ; la traduction et les difficultés restent des actions séparées.",
        "ocr_workspace_open_article": "Confirmer et ouvrir le mode Article",
        "ocr_workspace_risk_title": "Quarantaine du texte à risque",
        "ocr_workspace_risk_banner": "URL, chemin, chaîne semblable à une clé ou texte machine non vérifié détecté",
        "ocr_workspace_risk_note": "Ce contenu reste local pour vérification. Il ne sera pas envoyé à l’API de traduction et aucun traitement d’article n’est proposé. S’il s’agit d’un texte naturel, recadrez avec davantage de contexte.",
        "ocr_workspace_close": "Fermer",
        "screenshot_capture_error": "Impossible de lire la zone sélectionnée. Vérifiez l’autorisation d’enregistrement de l’écran puis réessayez.",
        "ocr_quick_title": "Lecture rapide OCR",
        "ocr_detail_title": "Explication OCR détaillée",
        "ocr_source_label": "Texte source reconnu par OCR",
        "ocr_expand_review": "Vérifier le texte",
        "ocr_collapse_review": "Réduire la vérification",
        "ocr_save_review": "Enregistrer la vérification",
        "ocr_translation_pending": "La traduction sera ajoutée à l’étape suivante ; aucun appel API maintenant.",
        "ocr_quick_translation_loading": "Génération de la traduction rapide…",
        "ocr_quick_translation_failed": "Échec de la traduction rapide : {message}",
        "ocr_quick_translation_retry": "Réessayer la traduction",
        "ocr_detail_open": "Explication détaillée",
        "ocr_detail_review_note": "Vérifiez d’abord le texte OCR ; seule la reconnaissance locale s’exécute avant confirmation.",
        "ocr_detail_confirm": "Confirmer et expliquer",
        "ocr_detail_result_title": "Explication du paragraphe",
        "ocr_detail_loading": "Génération de l’aperçu, de la structure, de la phrase clé et de l’aide linguistique…",
        "ocr_detail_failed": "Échec de l’explication détaillée : {message}",
        "ocr_detail_retry": "Réessayer l’explication",
        "ocr_back_review": "Retour à la vérification",
        "ocr_route_count": "{count} unités reconnues",
        "ocr_route_count_quick": "{count} {unit} · rapide≤{limit}",
        "ocr_route_count_detail": "{count} {unit} · détaillé≤{limit}",
        "ocr_unit_words": "mots",
        "ocr_unit_hanzi": "caractères han",
        "ocr_unit_chars": "caractères",
        "ocr_hover_close": "Fermeture 5 secondes après le départ",
        "ocr_hover_hold": "Survol · affichage maintenu",
        "menu_exit": "Quitter Language Pet",
        "title_quick": "Traduction rapide",
        "title_explain": "Explication détaillée",
        "title_paragraph": "Guide du paragraphe",
        "title_full": "Traduction complète",
        "title_article_offer": "Mode article",
        "title_system": "Système",
        "title_error": "Une vérification est nécessaire",
        "subtitle_quick": "Traduction terminée",
        "subtitle_english": "Version anglaise générée",
        "subtitle_explain": "Approfondir uniquement si nécessaire",
        "subtitle_paragraph": "Voir la structure avant la traduction complète",
        "subtitle_full": "Traduction complète du texte sélectionné",
        "subtitle_article_offer": "Vous choisissez d’ouvrir ou non le texte long",
        "subtitle_system": "État actuel",
        "subtitle_error": "Cette demande a été mise en pause",
        "footer_new_english": "Copiez un nouveau texte anglais pour relancer",
        "footer_compressed": "Résultat raccourci ; double-cliquez pour le guide du paragraphe",
        "footer_new_bilingual": "Copiez un nouveau texte chinois ou anglais pour relancer",
        "footer_target": "Cliquez avec le bouton droit pour modifier les langues",
        "footer_full_primary": "La traduction complète utilise uniquement la langue principale ; changez-la par clic droit puis régénérez",
        "footer_error": "Vérifiez le réseau ou la clé API, puis réessayez",
        "button_explain": "Expliquer davantage",
        "button_full": "Voir la traduction complète",
        "button_article": "Ouvrir le mode article",
        "startup": "Language Pet est actif. Copiez un texte pris en charge pour le traduire automatiquement ; cliquez avec le bouton droit pour les réglages ou pour quitter.",
        "startup_auto_off": "Language Pet est actif avec la traduction automatique désactivée. Les nouvelles copies n’appelleront pas l’API ; réactivez-la par le menu contextuel.",
        "loading": "Texte du presse-papiers reçu. Traduction en cours…",
        "settings_changed": "Paramètres de langue mis à jour.\nLangue principale : {primary}\nLangue secondaire : {secondary}\nInterface : {interface}",
        "settings_recopy": "La langue principale ou secondaire a changé. Le contenu actuel conserve son ancien résultat et ne sera pas régénéré automatiquement.\nRecopiez le texte source pour utiliser les nouveaux réglages.",
        "same_language": "Les langues principale et secondaire doivent être différentes.",
        "quick_over_limit": "Ce texte {source} contient environ {count} {unit}, au-delà de la limite de traduction rapide.\nLes modes paragraphe et article seront ajoutés dans v3.2-C / D.",
        "clipboard_missing": "Le presse-papiers n’est pas accessible dans cet environnement.",
        "error_timeout": "La réponse a pris trop de temps. Réessayez de copier le texte plus tard.",
        "error_key": "La clé API est peut-être invalide. Vérifiez .env ou la variable d’environnement.",
        "error_network": "Impossible de joindre le service de traduction. Vérifiez la connexion réseau.",
        "error_incomplete": "Le service de traduction a renvoyé un contenu incomplet. Réessayez manuellement.",
        "error_generic": "La traduction a échoué. Réessayez plus tard.",
        "no_explain": "Aucun texte anglais à expliquer. Copiez d’abord un texte anglais.",
        "ocr_workspace_history_pending": "La dernière action était un OCR long. La capture a été libérée ; l’historique du texte sera ajouté à l’espace de travail OCR long.",
        "ocr_risk_history_blocked": "Le dernier contenu OCR a été placé en quarantaine. Il ne sera pas rouvert dans la traduction ni dans le mode Article ; recadrez avec davantage de contexte naturel si nécessaire.",
        "quick_only": "Cette version multilingue ne prend actuellement en charge que la traduction rapide. Les explications et reformulations seront ajoutées plus tard.",
        "no_full": "Aucun texte source à traduire. Copiez d’abord un texte.",
        "short_only": "Cette version multilingue ne traite actuellement que les textes courts. Copiez une section plus courte.",
    },
}

HISTORY_TEXT = {
    "zh": {
        "menu": "历史粘贴板",
        "title": "历史粘贴板",
        "recent": "最近复制",
        "subtitle": "仅保留本次运行中的普通复制文本，最多 30 条",
        "summary": "本次运行中的 {count} 条内容 · 关闭后自动清空",
        "search": "搜索复制内容…",
        "empty": "还没有可用的复制记录",
        "preview": "选择左侧记录以预览",
        "auto": "启动翻译",
        "pause": "暂停记录",
        "local": "仅本地 · 不翻译",
        "selected": "已选中",
        "plain": "纯文本",
        "today": "今天",
        "memory": "只存于内存",
        "characters": "{count} 个字符",
        "clear_short": "清空",
        "copy": "复制选中内容",
        "translate": "翻译选中内容",
        "delete": "删除",
        "clear": "清空全部",
        "copied": "已复制。现在可切换到其他会话或软件粘贴。",
        "ocr_copied_paused": "OCR 文字已复制。当前暂停记录，因此没有加入历史粘贴板。",
        "ocr_copied_too_large": "OCR 文字已复制，但内容过长，没有加入历史粘贴板。",
        "local_blocked": "网址或路径仅保存在本地历史中，不会发送给翻译 API。",
    },
    "en": {
        "menu": "Clipboard history",
        "title": "Clipboard history",
        "recent": "Recent copies",
        "subtitle": "Ordinary copied text from this session only · up to 30 items",
        "summary": "{count} items in this session · cleared on exit",
        "search": "Search copied text…",
        "empty": "No clipboard entries yet",
        "preview": "Select an item on the left to preview it",
        "auto": "Translation",
        "pause": "Pause recording",
        "local": "Local only · never translated",
        "selected": "Selected",
        "plain": "Plain text",
        "today": "Today",
        "memory": "Memory only",
        "characters": "{count} characters",
        "clear_short": "Clear",
        "copy": "Copy selected",
        "translate": "Translate selected",
        "delete": "Delete",
        "clear": "Clear all",
        "copied": "Copied. Switch to another chat or app and paste it there.",
        "ocr_copied_paused": "OCR text was copied. Recording is paused, so it was not added to clipboard history.",
        "ocr_copied_too_large": "OCR text was copied, but it was too long to add to clipboard history.",
        "local_blocked": "URLs and paths stay in local history and are never sent to the translation API.",
    },
    "ja": {
        "menu": "クリップボード履歴",
        "title": "クリップボード履歴",
        "recent": "最近のコピー",
        "subtitle": "今回の起動中の通常テキストのみ・最大30件",
        "summary": "今回の起動中に {count} 件 · 終了時に消去",
        "search": "コピー内容を検索…",
        "empty": "コピー履歴はまだありません",
        "preview": "左の項目を選択してプレビュー",
        "auto": "翻訳",
        "pause": "記録を一時停止",
        "local": "ローカルのみ・翻訳しない",
        "selected": "選択中",
        "plain": "プレーンテキスト",
        "today": "今日",
        "memory": "メモリ内のみ",
        "characters": "{count} 文字",
        "clear_short": "消去",
        "copy": "選択内容をコピー",
        "translate": "選択内容を翻訳",
        "delete": "削除",
        "clear": "すべて消去",
        "copied": "コピーしました。別の会話やアプリに貼り付けられます。",
        "ocr_copied_paused": "OCRテキストをコピーしました。記録が一時停止中のため、履歴には追加していません。",
        "ocr_copied_too_large": "OCRテキストをコピーしましたが、長すぎるため履歴には追加していません。",
        "local_blocked": "URLとパスはローカル履歴だけに保存され、翻訳APIには送信されません。",
    },
    "ko": {
        "menu": "클립보드 기록",
        "title": "클립보드 기록",
        "recent": "최근 복사",
        "subtitle": "이번 실행의 일반 복사 텍스트만 · 최대 30개",
        "summary": "이번 실행의 {count}개 항목 · 종료 시 자동 삭제",
        "search": "복사 내용 검색…",
        "empty": "아직 클립보드 기록이 없습니다",
        "preview": "왼쪽 항목을 선택해 미리 보기",
        "auto": "번역",
        "pause": "기록 일시 중지",
        "local": "로컬 전용 · 번역 안 함",
        "selected": "선택됨",
        "plain": "일반 텍스트",
        "today": "오늘",
        "memory": "메모리에만 저장",
        "characters": "{count}자",
        "clear_short": "지우기",
        "copy": "선택 내용 복사",
        "translate": "선택 내용 번역",
        "delete": "삭제",
        "clear": "모두 지우기",
        "copied": "복사했습니다. 다른 대화나 앱에 붙여넣을 수 있습니다.",
        "ocr_copied_paused": "OCR 텍스트를 복사했습니다. 기록이 일시 중지되어 기록에는 추가하지 않았습니다.",
        "ocr_copied_too_large": "OCR 텍스트를 복사했지만 너무 길어 기록에는 추가하지 않았습니다.",
        "local_blocked": "URL과 경로는 로컬 기록에만 저장되며 번역 API로 전송되지 않습니다.",
    },
    "fr": {
        "menu": "Historique du presse-papiers",
        "title": "Historique du presse-papiers",
        "recent": "Copies récentes",
        "subtitle": "Textes copiés pendant cette session uniquement · 30 éléments max.",
        "summary": "{count} éléments dans cette session · effacés à la fermeture",
        "search": "Rechercher dans les copies…",
        "empty": "Aucun élément copié pour le moment",
        "preview": "Sélectionnez un élément à gauche pour l’aperçu",
        "auto": "Traduction",
        "pause": "Suspendre l’enregistrement",
        "local": "Local uniquement · jamais traduit",
        "selected": "Sélectionné",
        "plain": "Texte brut",
        "today": "Aujourd’hui",
        "memory": "En mémoire uniquement",
        "characters": "{count} caractères",
        "clear_short": "Effacer",
        "copy": "Copier la sélection",
        "translate": "Traduire la sélection",
        "delete": "Supprimer",
        "clear": "Tout effacer",
        "copied": "Copié. Vous pouvez le coller dans une autre conversation ou application.",
        "ocr_copied_paused": "Le texte OCR a été copié. L’enregistrement est suspendu, il n’a donc pas été ajouté à l’historique.",
        "ocr_copied_too_large": "Le texte OCR a été copié, mais il est trop long pour être ajouté à l’historique.",
        "local_blocked": "Les URL et chemins restent dans l’historique local et ne sont jamais envoyés à l’API.",
    },
}


def history_text(language: str, key: str) -> str:
    selected = language if language in HISTORY_TEXT else "en"
    return HISTORY_TEXT[selected].get(key, HISTORY_TEXT["en"].get(key, key))

MODEL_UI_KEYS = {
    "deepseek-v4-flash": "model_flash",
    "deepseek-v4-pro": "model_pro",
}


def localized_model_name(model: str, interface_language: str) -> str:
    return ui_text(
        interface_language,
        MODEL_UI_KEYS.get(model, "model_flash"),
    )


INSTANCE_LOCK_PATH = LOG_PATH.with_name("language-pet.lock")


class InstanceLockError(RuntimeError):
    pass


def acquire_instance_lock(
    lock_path=INSTANCE_LOCK_PATH,
    lock_factory=QLockFile,
):
    lock = lock_factory(str(lock_path))
    # Process liveness, not file age, determines whether a valid lock is stale.
    lock.setStaleLockTime(0)
    if lock.tryLock(250):
        logging.info("qt_instance_lock_acquired")
        return lock

    error = lock.error()
    if error == QLockFile.LockError.LockFailedError:
        lock_info = lock.getLockInfo()
        lock_pid = lock_info[0] if lock_info else 0
        if lock_pid <= 0 and lock.removeStaleLockFile() and lock.tryLock(250):
            logging.warning("qt_instance_corrupt_lock_removed")
            return lock
        if lock.error() == QLockFile.LockError.LockFailedError:
            logging.info("qt_instance_already_running")
            return None
        error = lock.error()

    raise InstanceLockError(f"QLockFile failed: {error}")

LANGUAGE_NAMES_UI = {
    "zh": {"zh": "中文", "en": "英文", "ja": "日文", "ko": "韩文", "fr": "法文"},
    "en": LANGUAGE_NAMES_EN,
    "ja": {"zh": "中国語", "en": "英語", "ja": "日本語", "ko": "韓国語", "fr": "フランス語"},
    "ko": {"zh": "중국어", "en": "영어", "ja": "일본어", "ko": "한국어", "fr": "프랑스어"},
    "fr": {"zh": "chinois", "en": "anglais", "ja": "japonais", "ko": "coréen", "fr": "français"},
}

ARTICLE_UI = {
    "zh": {
        "window": "语言桌宠 · 文章模式", "title": "文章模式", "close": "关闭",
        "overview": "概览", "source": "原文", "translation": "翻译", "difficulty": "难点",
        "preparing": "正在准备文章概览…", "retry": "重新生成概览",
        "loading": "正在生成文章概览…\n\n这次只请求主旨、结构和重点，不会同时生成完整翻译或难点分析。",
        "error": "概览生成失败。\n\n{message}\n\n原文仍然保留，你可以查看原文或稍后重新生成。",
        "meta_words": "约 {count} 个{source}词 · {paragraphs} 个内容段",
        "meta_chars": "约 {count} 个{source}字符 · {paragraphs} 个内容段",
        "overview_only": "本轮先开放概览与原文；完整翻译和难点将在后续验收后接入。",
        "full_primary_hint": "完整翻译只使用主要语言；需要其他语言时，请右键切换主要语言后重新生成。",
        "translation_idle": "完整翻译尚未开始。\n\n文章已整理为 {total} 个内容段；点击后逐段翻译。",
        "translation_start": "开始完整翻译（{total} 段）", "translation_loading": "正在准备逐段翻译… 0/{total}",
        "translation_progress": "正在逐段翻译… {completed}/{total}", "translation_done": "翻译完成 · {total} 个内容段",
        "translation_paused": "翻译在第 {next}/{total} 个内容段暂停。\n\n{message}\n\n已完成内容仍保留。{partial}", "translation_continue": "继续翻译",
        "difficulty_idle": "文章难点尚未分析。\n\n点击后将用主要语言讲清难点，再用第二语言给简短对照。",
        "difficulty_start": "分析文章难点", "difficulty_loading": "正在生成主要语言 + 第二语言的双语难点分析…",
        "difficulty_error": "难点分析失败。\n\n{message}\n\n原文和其他结果仍然保留。", "difficulty_retry": "重新分析难点",
    },
    "en": {
        "window": "Language Pet · Article Mode", "title": "Article Mode", "close": "Close",
        "overview": "Overview", "source": "Original", "translation": "Translation", "difficulty": "Difficulties",
        "preparing": "Preparing the article overview…", "retry": "Generate overview again",
        "loading": "Generating the article overview…\n\nThis request only creates the main idea, structure, and key points—not a full translation or difficulty analysis.",
        "error": "Overview generation failed.\n\n{message}\n\nThe original text is still available. You can read it or retry later.",
        "meta_words": "About {count} {source} words · {paragraphs} sections",
        "meta_chars": "About {count} {source} characters · {paragraphs} sections",
        "overview_only": "This test round includes Overview and Original only. Full translation and difficulties come after acceptance.",
        "full_primary_hint": "Full translation uses the primary language only. Right-click to change it, then regenerate.",
        "translation_idle": "Full translation has not started.\n\nThe article contains {total} sections; click to translate them in order.",
        "translation_start": "Start full translation ({total} sections)", "translation_loading": "Preparing translation… 0/{total}",
        "translation_progress": "Translating section by section… {completed}/{total}", "translation_done": "Translation complete · {total} sections",
        "translation_paused": "Translation paused at section {next}/{total}.\n\n{message}\n\nCompleted content is preserved.{partial}", "translation_continue": "Continue translation",
        "difficulty_idle": "Difficulty analysis has not started.\n\nThe primary language will explain each difficulty, followed by a brief secondary-language comparison.",
        "difficulty_start": "Analyze difficulties", "difficulty_loading": "Generating bilingual difficulty analysis in the primary and secondary languages…",
        "difficulty_error": "Difficulty analysis failed.\n\n{message}\n\nThe original and other results remain available.", "difficulty_retry": "Analyze again",
    },
    "ja": {
        "window": "Language Pet・記事モード", "title": "記事モード", "close": "閉じる",
        "overview": "概要", "source": "原文", "translation": "翻訳", "difficulty": "難点",
        "preparing": "記事の概要を準備しています…", "retry": "概要を再生成",
        "loading": "記事の概要を生成しています…\n\n今回は主旨・構成・要点のみを生成し、全文翻訳や難点分析は同時に行いません。",
        "error": "概要の生成に失敗しました。\n\n{message}\n\n原文は保持されています。原文を読むか、後でもう一度お試しください。",
        "meta_words": "約{count}語（{source}）・{paragraphs}段落",
        "meta_chars": "約{count}文字（{source}）・{paragraphs}段落",
        "overview_only": "今回のテストは概要と原文のみです。全文翻訳と難点は確認後に追加します。",
        "full_primary_hint": "全文翻訳は主な言語のみを使用します。別の言語が必要な場合は右クリックで変更して再生成してください。",
        "translation_idle": "全文翻訳はまだ開始されていません。\n\n記事は{total}段落に整理されています。クリックすると順番に翻訳します。",
        "translation_start": "全文翻訳を開始（{total}段落）", "translation_loading": "翻訳を準備しています… 0/{total}",
        "translation_progress": "段落ごとに翻訳中… {completed}/{total}", "translation_done": "翻訳完了・{total}段落",
        "translation_paused": "{next}/{total}段落で翻訳を停止しました。\n\n{message}\n\n完了済みの内容は保持されています。{partial}", "translation_continue": "翻訳を続ける",
        "difficulty_idle": "難点分析はまだ開始されていません。\n\n主要言語で難点を説明し、第二言語で短い対訳を添えます。",
        "difficulty_start": "難点を分析", "difficulty_loading": "主要言語と第二言語で難点を分析しています…",
        "difficulty_error": "難点分析に失敗しました。\n\n{message}\n\n原文と他の結果は保持されています。", "difficulty_retry": "難点を再分析",
    },
    "ko": {
        "window": "Language Pet · 글 모드", "title": "글 모드", "close": "닫기",
        "overview": "개요", "source": "원문", "translation": "번역", "difficulty": "난점",
        "preparing": "글 개요를 준비하고 있습니다…", "retry": "개요 다시 생성",
        "loading": "글 개요를 생성하고 있습니다…\n\n이번 요청은 주제, 구조와 핵심만 만들며 전체 번역이나 난점 분석은 동시에 진행하지 않습니다.",
        "error": "개요 생성에 실패했습니다.\n\n{message}\n\n원문은 그대로 남아 있습니다. 원문을 보거나 나중에 다시 시도할 수 있습니다.",
        "meta_words": "약 {count}개 {source} 단어 · {paragraphs}개 문단",
        "meta_chars": "약 {count}개 {source} 문자 · {paragraphs}개 문단",
        "overview_only": "이번 테스트는 개요와 원문만 제공합니다. 전체 번역과 난점은 확인 후 추가합니다.",
        "full_primary_hint": "전체 번역은 주요 언어만 사용합니다. 다른 언어가 필요하면 오른쪽 클릭으로 변경한 뒤 다시 생성하세요.",
        "translation_idle": "전체 번역을 아직 시작하지 않았습니다.\n\n글은 {total}개 문단으로 정리되었습니다. 클릭하면 순서대로 번역합니다.",
        "translation_start": "전체 번역 시작 ({total}개 문단)", "translation_loading": "번역 준비 중… 0/{total}",
        "translation_progress": "문단별 번역 중… {completed}/{total}", "translation_done": "번역 완료 · {total}개 문단",
        "translation_paused": "{next}/{total}번째 문단에서 번역이 중단되었습니다.\n\n{message}\n\n완료된 내용은 유지됩니다.{partial}", "translation_continue": "번역 계속",
        "difficulty_idle": "난점 분석을 아직 시작하지 않았습니다.\n\n주요 언어로 난점을 설명하고 보조 언어로 짧은 대조 설명을 덧붙입니다.",
        "difficulty_start": "난점 분석", "difficulty_loading": "주요 언어와 보조 언어로 이중 언어 난점 분석을 생성 중입니다…",
        "difficulty_error": "난점 분석에 실패했습니다.\n\n{message}\n\n원문과 다른 결과는 유지됩니다.", "difficulty_retry": "다시 분석",
    },
    "fr": {
        "window": "Language Pet · Mode article", "title": "Mode article", "close": "Fermer",
        "overview": "Aperçu", "source": "Original", "translation": "Traduction", "difficulty": "Difficultés",
        "preparing": "Préparation de l’aperçu…", "retry": "Regénérer l’aperçu",
        "loading": "Génération de l’aperçu…\n\nCette demande produit uniquement le sujet, la structure et les points clés, sans traduction complète ni analyse des difficultés.",
        "error": "La génération de l’aperçu a échoué.\n\n{message}\n\nLe texte original reste disponible. Vous pouvez le lire ou réessayer plus tard.",
        "meta_words": "Environ {count} mots en {source} · {paragraphs} sections",
        "meta_chars": "Environ {count} caractères en {source} · {paragraphs} sections",
        "overview_only": "Ce test comprend uniquement l’aperçu et l’original. La traduction complète et les difficultés viendront après validation.",
        "full_primary_hint": "La traduction complète utilise uniquement la langue principale. Changez-la par clic droit, puis régénérez.",
        "translation_idle": "La traduction complète n’a pas commencé.\n\nL’article comporte {total} sections ; cliquez pour les traduire dans l’ordre.",
        "translation_start": "Commencer la traduction ({total} sections)", "translation_loading": "Préparation de la traduction… 0/{total}",
        "translation_progress": "Traduction section par section… {completed}/{total}", "translation_done": "Traduction terminée · {total} sections",
        "translation_paused": "Traduction interrompue à la section {next}/{total}.\n\n{message}\n\nLe contenu terminé est conservé.{partial}", "translation_continue": "Continuer la traduction",
        "difficulty_idle": "L’analyse des difficultés n’a pas commencé.\n\nLa langue principale expliquera chaque difficulté, avec une brève comparaison dans la langue secondaire.",
        "difficulty_start": "Analyser les difficultés", "difficulty_loading": "Génération d’une analyse bilingue dans les langues principale et secondaire…",
        "difficulty_error": "Échec de l’analyse.\n\n{message}\n\nLe texte original et les autres résultats restent disponibles.", "difficulty_retry": "Analyser à nouveau",
    },
}


def article_text(language: str, key: str, **values) -> str:
    selected = language if language in ARTICLE_UI else "zh"
    return ARTICLE_UI[selected][key].format(**values)


def localized_profile_footer(mode: str, interface_language: str) -> str:
    profile = quick_mode_profile(mode)
    if not profile:
        return ui_text(interface_language, "footer_target")
    _source, target, support = profile
    names = LANGUAGE_NAMES_UI.get(interface_language, LANGUAGE_NAMES_EN)
    templates = {
        "zh": "译文：{target} · 提示：{support}",
        "en": "Translation: {target} · Note: {support}",
        "ja": "翻訳：{target}・補助：{support}",
        "ko": "번역: {target} · 도움말: {support}",
        "fr": "Traduction : {target} · Aide : {support}",
    }
    return templates.get(interface_language, templates["en"]).format(
        target=names[target], support=names[support]
    )


def ui_text(language: str, key: str, **values) -> str:
    selected = language if language in UI_TEXT else "zh"
    template = UI_TEXT[selected].get(key, UI_TEXT["zh"].get(key, key))
    return template.format(**values)


OCR_QUICK_LIMITS = {
    "en": 50,
    "fr": 50,
    "zh": 80,
    "ja": 100,
    "ko": 100,
}
OCR_DETAIL_LIMITS = {
    "en": 160,
    "fr": 160,
    "zh": 300,
    "ja": 300,
    "ko": 300,
}


def is_probable_ocr_risk_text(text: str) -> bool:
    """Catch machine text whose separators were slightly altered by OCR."""
    candidate = text.strip()
    if not candidate:
        return False
    if (
        is_probable_file_path_clipboard(candidate)
        or is_probable_sensitive_or_non_language_clipboard(candidate)
    ):
        return True

    # Vision may insert spaces or line breaks around URL/path separators and
    # inside serial-like strings. Collapse only for high-confidence machine
    # shapes; never run the general natural-text filter on whitespace-stripped
    # prose because that would create false positives.
    compact = re.sub(r"\s+", "", candidate).strip("\"'` ")
    normalized = compact.replace("：", ":")
    if re.match(r"(?i)^[a-z][a-z0-9+.-]{1,20}://", normalized):
        return True
    if re.match(r"^[A-Za-z]:[\\/|]", normalized):
        return True
    if normalized.startswith(("\\\\", "//", "file://", "~/", "./", "../")):
        return True
    if re.fullmatch(r"(?:[A-Za-z]\d){6,}", normalized):
        return True
    if re.fullmatch(r"(?:\d[A-Za-z]){6,}", normalized):
        return True
    if (
        len(normalized) >= 20
        and re.fullmatch(r"[A-Z0-9_-]+", normalized)
        and sum(ch.isalpha() for ch in normalized) >= 4
        and sum(ch.isdigit() for ch in normalized) >= 4
    ):
        return True
    return False


def classify_ocr_route(text: str) -> tuple[str, str, int]:
    """Return quick/detail/workspace without performing any API operation."""
    candidate = text.strip()
    source_language = detect_text_language(candidate) if candidate else "unknown"
    if (
        not candidate
        or source_language not in OCR_QUICK_LIMITS
        or is_probable_ocr_risk_text(candidate)
    ):
        return "workspace", source_language, 0

    unit_count = count_source_units(candidate, source_language)
    if unit_count <= 0:
        return "workspace", source_language, unit_count
    if unit_count <= OCR_QUICK_LIMITS[source_language]:
        return "quick", source_language, unit_count
    if unit_count <= OCR_DETAIL_LIMITS[source_language]:
        return "detail", source_language, unit_count
    return "workspace", source_language, unit_count


def ocr_workspace_kind(text: str) -> str:
    """Separate normal long prose from content that must remain quarantined."""
    candidate = text.strip()
    source_language = detect_text_language(candidate) if candidate else "unknown"
    if (
        not candidate
        or source_language not in OCR_QUICK_LIMITS
        or is_probable_ocr_risk_text(candidate)
    ):
        return "risk"
    return "article"


def ocr_route_count_text(
    interface_language: str,
    source_language: str,
    unit_count: int,
    route: str,
) -> str:
    """Describe OCR counts with their real language-specific boundary."""
    if source_language in ("en", "fr"):
        unit_key = "ocr_unit_words"
    elif source_language == "zh":
        unit_key = "ocr_unit_hanzi"
    else:
        unit_key = "ocr_unit_chars"
    limits = OCR_QUICK_LIMITS if route == "quick" else OCR_DETAIL_LIMITS
    limit = limits.get(source_language)
    if limit is None:
        return ui_text(interface_language, "ocr_route_count", count=unit_count)
    return ui_text(
        interface_language,
        "ocr_route_count_quick" if route == "quick" else "ocr_route_count_detail",
        count=unit_count,
        unit=ui_text(interface_language, unit_key),
        limit=limit,
    )


def effective_interface_language(mode: str, primary_language: str) -> str:
    if mode in UI_TEXT:
        return mode
    return primary_language if primary_language in UI_TEXT else "en"


def setting_bool(value: object, default: bool = True) -> bool:
    """Read QSettings booleans consistently across macOS and Windows."""
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default


def localized_direction_label(mode: str, interface_language: str) -> str:
    languages = quick_mode_languages(mode)
    if not languages or interface_language == "zh":
        return translation_direction_label(mode)
    source_language, target_language = languages
    names = LANGUAGE_NAMES_UI.get(interface_language, LANGUAGE_NAMES_EN)
    return f"{names[source_language]} → {names[target_language]}"


def localized_result_labels(text: str, interface_language: str) -> str:
    if interface_language == "zh":
        return text
    labels = {
        "en": ("Translation: ", "Note: ", "English: ", "Note: "),
        "ja": ("翻訳：", "ポイント：", "英語：", "表現のヒント："),
        "ko": ("번역: ", "포인트: ", "영어: ", "표현 팁: "),
        "fr": ("Traduction : ", "Point clé : ", "Anglais : ", "Conseil : "),
    }
    translation, note, english, expression = labels.get(interface_language, labels["en"])
    replacements = {
        "翻译：": translation,
        "译文：": translation,
        "要点：": note,
        "英文：": english,
        "表达提示：": expression,
    }
    localized_lines: list[str] = []
    for line in text.splitlines():
        localized = line
        for source, target in replacements.items():
            if localized.startswith(source):
                localized = target + localized[len(source) :]
                break
        localized_lines.append(localized)
    return "\n".join(localized_lines)


class TranslationBridge(QObject):
    succeeded = Signal(object, str)
    failed = Signal(str, str, str)


class ArticleOverviewBridge(QObject):
    succeeded = Signal(str, str, str)
    failed = Signal(str, str, str)


class ArticleTranslationBridge(QObject):
    progress = Signal(str, int, int, str)
    succeeded = Signal(str, str)
    failed = Signal(str, str, str, int, int)


class ArticleDifficultyBridge(QObject):
    succeeded = Signal(str, str)
    failed = Signal(str, str)


class OcrBridge(QObject):
    succeeded = Signal(object, object)
    failed = Signal(object, str)


class OcrQuickTranslationBridge(QObject):
    succeeded = Signal(str, str, object)
    failed = Signal(str, str, str)


class OcrDetailTranslationBridge(QObject):
    succeeded = Signal(str, str, object)
    failed = Signal(str, str, str)


class MenuToggleSwitch(QAbstractButton):
    """Compact animated ON/OFF switch for the desktop pet menu."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(44, 22)
        self._knob_position = 0.0
        self._animation = QPropertyAnimation(self, b"knobPosition", self)
        self._animation.setDuration(150)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate_toggle)

    def setCheckedInstantly(self, checked: bool) -> None:
        self._animation.stop()
        self.blockSignals(True)
        super().setChecked(bool(checked))
        self.blockSignals(False)
        self._knob_position = 1.0 if checked else 0.0
        self.update()

    def _get_knob_position(self) -> float:
        return self._knob_position

    def _set_knob_position(self, value: float) -> None:
        self._knob_position = max(0.0, min(1.0, float(value)))
        self.update()

    knobPosition = Property(
        float,
        _get_knob_position,
        _set_knob_position,
    )

    def _animate_toggle(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._knob_position)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        track = QRectF(0.5, 1.0, self.width() - 1.0, self.height() - 2.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#686bd8") if self.isChecked() else QColor("#8b92a6"))
        painter.drawRoundedRect(track, 10.0, 10.0)

        font = painter.font()
        font.setPointSizeF(6.0)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        if self.isChecked():
            painter.drawText(
                QRectF(4.0, 0.0, 22.0, self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                "ON",
            )
        else:
            painter.drawText(
                QRectF(19.0, 0.0, 21.0, self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                "OFF",
            )

        knob_size = 16.0
        knob_x = 3.0 + (self.width() - knob_size - 6.0) * self._knob_position
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(knob_x, 3.0, knob_size, knob_size))


class HistoryToggleSwitch(QAbstractButton):
    """Quiet switch used by the lightweight clipboard history workspace."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(40, 22)

    def setCheckedInstantly(self, checked: bool) -> None:
        self.blockSignals(True)
        super().setChecked(bool(checked))
        self.blockSignals(False)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#6668e8") if self.isChecked() else QColor("#b8bac5"))
        painter.drawRoundedRect(QRectF(0.5, 1.0, 39.0, 20.0), 10.0, 10.0)
        painter.setBrush(QColor("#ffffff"))
        knob_x = 20.0 if self.isChecked() else 3.0
        painter.drawEllipse(QRectF(knob_x, 3.0, 16.0, 16.0))


class ClipboardHistoryListItemWidget(QWidget):
    """Language badge plus two-line clipboard summary."""

    def __init__(
        self,
        badge: str,
        preview: str,
        metadata: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(11)

        badge_label = QLabel(badge)
        badge_label.setObjectName("historyLanguageBadge")
        badge_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge_label.setFixedSize(36, 36)
        layout.addWidget(badge_label, 0, Qt.AlignmentFlag.AlignVCenter)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(3)
        preview_label = TwoLineElidedLabel(preview, vertical_padding=0)
        preview_label.setObjectName("historyItemText")
        metadata_label = QLabel(metadata)
        metadata_label.setObjectName("historyItemMeta")
        copy.addWidget(preview_label)
        copy.addWidget(metadata_label)
        layout.addLayout(copy, 1)


class PetWidget(QWidget):
    double_clicked = Signal()
    history_requested = Signal()
    screenshot_requested = Signal()
    primary_language_changed = Signal(str)
    secondary_language_changed = Signal(str)
    interface_language_mode_changed = Signal(str)
    translation_model_changed = Signal(str)
    automatic_translation_changed = Signal(bool)
    api_key_reconfigure_requested = Signal()

    COLORS = {
        "idle": (QColor("#8587f8"), QColor("#aaa7ff")),
        "loading": (QColor("#f59e0b"), QColor("#ffc65c")),
        "success": (QColor("#55c98a"), QColor("#a8efc0")),
        "error": (QColor("#737887"), QColor("#979cab")),
        "sleeping": (QColor("#7476d8"), QColor("#9999ec")),
    }

    def __init__(self) -> None:
        super().__init__()
        self.state = "idle"
        self.drag_offset: QPoint | None = None
        self.hovered = False
        self.dragging = False
        self.ambient_state = "idle"
        self.last_activity_at = time.monotonic()
        self.last_cursor_position = QCursor.pos()
        self.sleep_after_seconds = 60.0
        self.waking_started_at = 0.0
        self.waking_duration_seconds = 0.8
        self.success_started_at = 0.0
        self.success_duration_seconds = 1.6
        self.primary_language = "zh"
        self.secondary_language = "en"
        self.interface_language_mode = "follow"
        self.interface_language = "zh"
        self.translation_model = DEFAULT_MODEL
        self.auto_translate_enabled = True
        self.history_shortcut_label = ""
        self.screenshot_shortcut_label = ""
        self.setFixedSize(92, 92)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(50)
        self.animation_timer.timeout.connect(self._tick_animation)
        # macOS may keep an always-on-top window visible while withholding
        # enter/leave events until its application is activated. Polling the
        # global cursor keeps hover feedback working over inactive apps.
        self.hover_poll_timer = QTimer(self)
        self.hover_poll_timer.setInterval(80)
        self.hover_poll_timer.timeout.connect(self._poll_global_hover)
        self.hover_poll_timer.start()

    def set_state(self, state: str) -> None:
        self.state = state if state in ("idle", "loading", "success", "error") else "idle"
        if self.state != "success":
            self.success_started_at = 0.0
        if self.state != "idle":
            self.note_activity(f"state:{self.state}")
        if self._display_state() in ("hover", "loading", "success", "sleeping", "waking"):
            self._ensure_animation()
        self.update()

    def set_language_settings(
        self,
        primary_language: str,
        secondary_language: str,
        interface_language_mode: str,
    ) -> None:
        self.primary_language = primary_language
        self.secondary_language = secondary_language
        self.interface_language_mode = interface_language_mode
        self.interface_language = effective_interface_language(
            interface_language_mode,
            primary_language,
        )

    def set_translation_model(self, model: str) -> None:
        self.translation_model = model if model in AVAILABLE_MODELS else DEFAULT_MODEL

    def set_auto_translate_enabled(self, enabled: bool) -> None:
        self.auto_translate_enabled = bool(enabled)

    def _build_context_menu(self) -> QMenu:
        menu = QMenu(self)

        history_label = history_text(self.interface_language, "menu")
        if self.history_shortcut_label:
            history_label = f"{history_label}\t{self.history_shortcut_label}"
        history_action = menu.addAction(history_label)
        history_action.triggered.connect(self.history_requested.emit)
        screenshot_label = ui_text(self.interface_language, "menu_screenshot")
        if self.screenshot_shortcut_label:
            screenshot_label = f"{screenshot_label}\t{self.screenshot_shortcut_label}"
        screenshot_action = menu.addAction(screenshot_label)
        screenshot_action.triggered.connect(self.screenshot_requested.emit)
        auto_translate_action = QWidgetAction(menu)
        auto_translate_action.setText(
            ui_text(self.interface_language, "menu_auto_translate")
        )
        auto_translate_action.setCheckable(True)
        auto_translate_action.setChecked(self.auto_translate_enabled)
        auto_translate_row = QWidget(menu)
        auto_translate_row.setMinimumWidth(270)
        auto_translate_row.setFixedHeight(32)
        auto_translate_layout = QHBoxLayout(auto_translate_row)
        auto_translate_layout.setContentsMargins(19, 1, 10, 1)
        auto_translate_layout.setSpacing(12)
        auto_translate_label = QLabel(
            ui_text(self.interface_language, "menu_auto_translate"),
            auto_translate_row,
        )
        auto_translate_switch = MenuToggleSwitch(auto_translate_row)
        auto_translate_switch.setAccessibleName(
            ui_text(self.interface_language, "menu_auto_translate")
        )
        auto_translate_switch.setCheckedInstantly(self.auto_translate_enabled)
        auto_translate_layout.addWidget(auto_translate_label)
        auto_translate_layout.addStretch(1)
        auto_translate_layout.addWidget(auto_translate_switch)
        auto_translate_action.setDefaultWidget(auto_translate_row)
        menu.addAction(auto_translate_action)

        def apply_auto_translate(checked: bool) -> None:
            auto_translate_action.setChecked(bool(checked))
            self.automatic_translation_changed.emit(bool(checked))
            QTimer.singleShot(180, menu.close)

        auto_translate_switch.toggled.connect(apply_auto_translate)
        menu.addSeparator()

        primary_menu = menu.addMenu(ui_text(self.interface_language, "menu_primary"))
        primary_group = QActionGroup(menu)
        primary_group.setExclusive(True)
        primary_actions = []
        for language in SUPPORTED_LANGUAGES:
            action = primary_menu.addAction(LANGUAGE_NATIVE_NAMES[language])
            action.setCheckable(True)
            action.setChecked(self.primary_language == language)
            action.triggered.connect(
                lambda _checked=False, selected=language: self.primary_language_changed.emit(selected)
            )
            primary_group.addAction(action)
            primary_actions.append(action)

        secondary_menu = menu.addMenu(ui_text(self.interface_language, "menu_secondary"))
        secondary_group = QActionGroup(menu)
        secondary_group.setExclusive(True)
        secondary_actions = []
        for language in SUPPORTED_LANGUAGES:
            action = secondary_menu.addAction(LANGUAGE_NATIVE_NAMES[language])
            action.setCheckable(True)
            action.setChecked(self.secondary_language == language)
            action.setEnabled(language != self.primary_language)
            action.triggered.connect(
                lambda _checked=False, selected=language: self.secondary_language_changed.emit(selected)
            )
            secondary_group.addAction(action)
            secondary_actions.append(action)

        interface_menu = menu.addMenu(ui_text(self.interface_language, "menu_interface"))
        interface_group = QActionGroup(menu)
        interface_group.setExclusive(True)
        interface_options = (("follow", ui_text(self.interface_language, "menu_follow")),) + tuple(
            (language, LANGUAGE_NATIVE_NAMES[language]) for language in SUPPORTED_LANGUAGES
        )
        interface_actions = []
        for mode, label in interface_options:
            action = interface_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.interface_language_mode == mode)
            action.triggered.connect(
                lambda _checked=False, selected=mode: self.interface_language_mode_changed.emit(selected)
            )
            interface_group.addAction(action)
            interface_actions.append(action)

        model_menu = menu.addMenu(ui_text(self.interface_language, "menu_model"))
        model_group = QActionGroup(menu)
        model_group.setExclusive(True)
        model_actions = []
        for model in AVAILABLE_MODELS:
            action = model_menu.addAction(
                localized_model_name(model, self.interface_language)
            )
            action.setCheckable(True)
            action.setChecked(self.translation_model == model)
            action.triggered.connect(
                lambda _checked=False, selected=model: self.translation_model_changed.emit(selected)
            )
            model_group.addAction(action)
            model_actions.append(action)

        menu.addSeparator()
        key_action = menu.addAction(
            ui_text(self.interface_language, "menu_reconfigure_key")
        )
        key_action.triggered.connect(self.api_key_reconfigure_requested.emit)
        menu.addSeparator()
        quit_action = menu.addAction(ui_text(self.interface_language, "menu_exit"))
        quit_action.triggered.connect(QApplication.quit)
        # Keep Python wrappers alive for the lifetime of the native menu.
        menu._language_menus = (
            primary_menu,
            secondary_menu,
            interface_menu,
            model_menu,
        )
        menu._action_groups = (
            primary_group,
            secondary_group,
            interface_group,
            model_group,
        )
        menu._language_actions = (
            tuple(primary_actions),
            tuple(secondary_actions),
            tuple(interface_actions),
            tuple(model_actions),
        )
        menu._screenshot_action = screenshot_action
        menu._history_action = history_action
        menu._auto_translate_action = auto_translate_action
        menu._auto_translate_switch = auto_translate_switch
        menu._auto_translate_row = auto_translate_row
        return menu

    def _show_context_menu(self, global_position: QPoint) -> None:
        self._build_context_menu().exec(global_position)

    def play_success(self) -> None:
        self.note_activity("success")
        self.state = "success"
        self.success_started_at = time.monotonic()
        self._ensure_animation()
        self.update()

    def _display_state(self) -> str:
        if self.state in ("error", "loading", "success"):
            return self.state
        if self.dragging:
            return "dragging"
        if self.ambient_state == "waking":
            return "waking"
        if self.hovered:
            return "hover"
        if self.ambient_state == "sleeping":
            return "sleeping"
        return "idle"

    def note_activity(self, source: str = "interaction") -> None:
        now = time.monotonic()
        self.last_activity_at = now
        if self.ambient_state == "sleeping":
            self.ambient_state = "waking"
            self.waking_started_at = now
            logging.info("qt_pet_waking source=%s", source)
            self._ensure_animation()
        self.update()

    def _update_ambient_state(self, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        if self.ambient_state == "waking":
            if now - self.waking_started_at >= self.waking_duration_seconds:
                self.ambient_state = "idle"
                self.waking_started_at = 0.0
            return
        if (
            self.ambient_state == "idle"
            and self.state == "idle"
            and not self.hovered
            and not self.dragging
            and now - self.last_activity_at >= self.sleep_after_seconds
        ):
            self.ambient_state = "sleeping"
            logging.info("qt_pet_sleeping idle_seconds=%.1f", now - self.last_activity_at)
            self._ensure_animation()

    def _ensure_animation(self) -> None:
        if not self.animation_timer.isActive():
            self.animation_timer.start()

    def _tick_animation(self) -> None:
        now = time.monotonic()
        if self.state == "success":
            elapsed = now - self.success_started_at
            if elapsed >= self.success_duration_seconds:
                self.state = "idle"
                self.success_started_at = 0.0
        self._update_ambient_state(now)
        self.update()
        if self._display_state() not in ("hover", "loading", "success", "sleeping", "waking"):
            self.animation_timer.stop()

    def _poll_global_hover(self) -> None:
        global_cursor = QCursor.pos()
        cursor_moved = global_cursor != self.last_cursor_position
        self.last_cursor_position = global_cursor
        cursor = self.mapFromGlobal(global_cursor)
        dx = cursor.x() - self.width() / 2
        dy = cursor.y() - self.height() / 2
        inside_pet = self.rect().contains(cursor) and dx * dx + dy * dy <= 42 * 42
        entered_pet = inside_pet and not self.hovered
        if inside_pet and (entered_pet or cursor_moved):
            self.note_activity("hover")
        if inside_pet != self.hovered:
            self.hovered = inside_pet
        if entered_pet:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if self.state == "idle":
                self._ensure_animation()
        self._update_ambient_state()
        self.update()

    def _animation_transform(self, display_state: str) -> tuple[float, float, float]:
        now = time.monotonic()
        if display_state == "hover":
            pulse = math.sin(now * 5.0)
            return -2.0 - pulse * 0.8, 1.035 + pulse * 0.008, 1.035 + pulse * 0.008
        if display_state == "loading":
            pulse = math.sin(now * 4.2)
            return -1.6 - pulse * 1.1, 1.0 + pulse * 0.018, 1.0 - pulse * 0.012
        if display_state == "success":
            elapsed = max(0.0, now - self.success_started_at)
            progress = min(1.0, elapsed / self.success_duration_seconds)
            bounce = abs(math.sin(progress * math.pi * 2.5))
            lift = -8.0 * bounce * (1.0 - progress * 0.25)
            squash = math.sin(progress * math.pi)
            return lift, 1.0 + squash * 0.07, 1.0 - squash * 0.035
        if display_state == "sleeping":
            pulse = math.sin(now * 1.7)
            return 1.0 - pulse * 0.45, 1.0 + pulse * 0.008, 0.985 - pulse * 0.006
        if display_state == "waking":
            elapsed = max(0.0, now - self.waking_started_at)
            progress = min(1.0, elapsed / self.waking_duration_seconds)
            lift = -5.0 * math.sin(progress * math.pi)
            return lift, 1.0 + math.sin(progress * math.pi) * 0.045, 1.0
        if display_state == "dragging":
            return 2.0, 1.08, 0.92
        return 0.0, 1.0, 1.0

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        display_state = self._display_state()
        color_state = display_state if display_state in self.COLORS else "idle"
        body, highlight = self.COLORS[color_state]
        painter.setPen(Qt.PenStyle.NoPen)

        offset_y, scale_x, scale_y = self._animation_transform(display_state)
        painter.translate(46, 46 + offset_y)
        painter.scale(scale_x, scale_y)
        painter.translate(-46, -46)

        # Only the pet is painted. The rest of this frameless window stays clear.
        painter.setBrush(body)
        painter.drawEllipse(QRectF(12, 12, 68, 68))

        painter.setBrush(highlight)
        painter.drawEllipse(QRectF(23, 20, 18, 15))

        if display_state == "sleeping":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(
                QPen(QColor("#ffffff"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            )
            left_eye = QPainterPath()
            left_eye.moveTo(28, 41)
            left_eye.quadTo(34.5, 46, 41, 41)
            right_eye = QPainterPath()
            right_eye.moveTo(51, 41)
            right_eye.quadTo(57.5, 46, 64, 41)
            painter.drawPath(left_eye)
            painter.drawPath(right_eye)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#ffffff"))
            painter.drawEllipse(QRectF(28, 34, 13, 13))
            painter.drawEllipse(QRectF(51, 34, 13, 13))
            painter.setBrush(QColor("#20212a"))
            painter.drawEllipse(QRectF(32, 38, 5, 5))
            painter.drawEllipse(QRectF(55, 38, 5, 5))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#ffffff"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        mouth = QPainterPath()
        if display_state == "loading":
            painter.drawEllipse(QRectF(39, 52, 14, 21))
        elif display_state == "error":
            mouth.moveTo(40, 65)
            mouth.quadTo(46, 57, 52, 65)
            painter.drawPath(mouth)
        elif display_state == "success":
            mouth.moveTo(36, 56)
            mouth.quadTo(46, 72, 56, 56)
            painter.drawPath(mouth)
        else:
            mouth.moveTo(39, 57)
            mouth.quadTo(46, 68, 53, 57)
            painter.drawPath(mouth)

    def enterEvent(self, event) -> None:
        self.note_activity("enter")
        self.hovered = True
        if self.state == "idle":
            self._ensure_animation()
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.note_activity("press")
            self.drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            # A click or double-click is not a drag. Delay the closed-hand
            # cursor and squash animation until the pointer actually moves.
            self.dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            self.note_activity("context_menu")
            self._show_context_menu(event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.note_activity("drag")
            if not self.dragging:
                self.dragging = True
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.update()
            self.move(event.globalPosition().toPoint() - self.drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self.note_activity("release")
        self.drag_offset = None
        self.dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self.hovered and self.state == "idle":
            self._ensure_animation()
        self.update()
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.note_activity("double_click")
            self.double_clicked.emit()
            event.accept()


class ScreenshotSelectionOverlay(QWidget):
    selection_completed = Signal(object)
    selection_cancelled = Signal()

    def __init__(
        self,
        virtual_geometry: QRect,
        screen_geometries: list[QRect],
        hint_text: str,
    ) -> None:
        super().__init__()
        self.virtual_geometry = QRect(virtual_geometry)
        self.screen_geometries = [QRect(rect) for rect in screen_geometries]
        self.hint_text = hint_text
        self.drag_origin: QPoint | None = None
        self.drag_position: QPoint | None = None
        self.active_screen_rect: QRect | None = None
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setGeometry(self.virtual_geometry)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

    def _local_screen_rect(self, local_point: QPoint) -> QRect:
        global_point = local_point + self.virtual_geometry.topLeft()
        for screen_rect in self.screen_geometries:
            if screen_rect.contains(global_point):
                return QRect(screen_rect).translated(-self.virtual_geometry.topLeft())
        return self.rect()

    @staticmethod
    def _clamp_point(point: QPoint, limit: QRect) -> QPoint:
        return QPoint(
            min(max(point.x(), limit.left()), limit.right()),
            min(max(point.y(), limit.top()), limit.bottom()),
        )

    def selection_rect(self) -> QRect:
        if self.drag_origin is None or self.drag_position is None:
            return QRect()
        left = min(self.drag_origin.x(), self.drag_position.x())
        top = min(self.drag_origin.y(), self.drag_position.y())
        rect = QRect(
            left,
            top,
            abs(self.drag_position.x() - self.drag_origin.x()),
            abs(self.drag_position.y() - self.drag_origin.y()),
        )
        if self.active_screen_rect is not None:
            rect = rect.intersected(self.active_screen_rect)
        return rect

    def _cancel(self) -> None:
        self.selection_cancelled.emit()
        self.close()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self._cancel()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            self._cancel()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        origin = event.position().toPoint()
        self.active_screen_rect = self._local_screen_rect(origin)
        self.drag_origin = self._clamp_point(origin, self.active_screen_rect)
        self.drag_position = QPoint(self.drag_origin)
        self.update()
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.drag_origin is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return
        limit = self.active_screen_rect or self.rect()
        self.drag_position = self._clamp_point(event.position().toPoint(), limit)
        self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.drag_origin is None:
            return
        limit = self.active_screen_rect or self.rect()
        self.drag_position = self._clamp_point(event.position().toPoint(), limit)
        selection = self.selection_rect()
        if selection.width() < 12 or selection.height() < 12:
            self.drag_origin = None
            self.drag_position = None
            self.active_screen_rect = None
            self.update()
            event.accept()
            return
        global_selection = QRect(selection).translated(self.virtual_geometry.topLeft())
        self.selection_completed.emit(global_selection)
        self.close()
        event.accept()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(10, 12, 18, 168))

        hint_font = QFont()
        hint_font.setPointSize(14)
        hint_font.setBold(True)
        painter.setFont(hint_font)
        hint_rect = QRect(max(16, self.width() // 2 - 240), 26, min(480, self.width() - 32), 44)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(27, 28, 39, 232))
        painter.drawRoundedRect(QRectF(hint_rect), 14, 14)
        painter.setPen(QColor("#f3f4ff"))
        painter.drawText(hint_rect, Qt.AlignmentFlag.AlignCenter, self.hint_text)

        selection = self.selection_rect()
        if selection.isEmpty():
            return

        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(selection, Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#9294ff"), 2))
        painter.drawRect(selection.adjusted(1, 1, -1, -1))

        size_text = f"{selection.width()} × {selection.height()}"
        size_rect = QRect(selection.left(), max(8, selection.bottom() + 8), 150, 30)
        if size_rect.bottom() > self.height() - 8:
            size_rect.moveTop(max(8, selection.top() - 38))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(27, 28, 39, 224))
        painter.drawRoundedRect(QRectF(size_rect), 9, 9)
        painter.setPen(QColor("#f3f4ff"))
        painter.drawText(size_rect, Qt.AlignmentFlag.AlignCenter, size_text)


class TwoLineElidedLabel(QLabel):
    """A word-wrapped label that ends cleanly with an ellipsis after two lines."""

    def __init__(self, text: str = "", *, vertical_padding: int = 24) -> None:
        super().__init__()
        self._full_text = ""
        self._vertical_padding = vertical_padding
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFullText(text)

    def setFullText(self, text: str) -> None:
        self._full_text = " ".join(text.split())
        self._refresh_elision()

    def fullText(self) -> str:
        return self._full_text

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh_elision()

    def _fits_two_lines(self, text: str, width: int) -> bool:
        flags = int(Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextExpandTabs)
        bounds = self.fontMetrics().boundingRect(QRect(0, 0, width, 10000), flags, text)
        # Qt's wrapped bounding rect includes a few pixels of leading beyond
        # exactly two lineSpacing values. Keep that allowance so a real second
        # line is not mistaken for a third and collapsed into one line.
        return bounds.height() <= self.fontMetrics().lineSpacing() * 2 + 6

    def _refresh_elision(self) -> None:
        # QLabel's styled padding and platform word-wrapping can consume a few
        # extra pixels beyond contentsRect(). Use a conservative width so the
        # elided preview never paints a clipped third line on macOS.
        width = max(1, self.contentsRect().width() - 34)
        line_height = self.fontMetrics().lineSpacing()
        self.setFixedHeight(line_height * 2 + self._vertical_padding)
        if not self._full_text or width <= 24 or self._fits_two_lines(self._full_text, width):
            QLabel.setText(self, self._full_text)
            return

        low, high = 0, len(self._full_text)
        while low < high:
            middle = (low + high + 1) // 2
            candidate = self._full_text[:middle].rstrip() + "…"
            if self._fits_two_lines(candidate, width):
                low = middle
            else:
                high = middle - 1
        QLabel.setText(self, self._full_text[:low].rstrip() + "…")


class OcrThemedDialog(QDialog):
    def __init__(self, *, frameless: bool = False, always_on_top: bool = False) -> None:
        super().__init__()
        self._ocr_frameless = frameless
        flags = Qt.WindowType.Tool if frameless else Qt.WindowType.Window
        if frameless:
            flags |= Qt.WindowType.FramelessWindowHint
        if always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if frameless:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._apply_system_theme()
        QApplication.styleHints().colorSchemeChanged.connect(self._theme_changed)

    def _theme_changed(self, _scheme) -> None:
        self._apply_system_theme()

    def _apply_system_theme(self, dark: bool | None = None) -> None:
        if dark is None:
            scheme = QApplication.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                dark = True
            elif scheme == Qt.ColorScheme.Light:
                dark = False
            else:
                dark = self.palette().window().color().lightness() < 128
        self.ocr_theme_dark = bool(dark)
        if dark:
            colors = {
                "window": "#15161f",
                "card": "#1b1c27",
                "pane": "#11121a",
                "text": "#d8dae4",
                "title": "#f2f3ff",
                "muted": "#8b92a6",
                "accent": "#9294ff",
                "border": "rgba(146, 148, 255, 0.42)",
                "soft": "rgba(146, 148, 255, 0.12)",
                "button": "rgba(255, 255, 255, 0.07)",
                "button_hover": "rgba(255, 255, 255, 0.12)",
            }
        else:
            colors = {
                "window": "#f6f6fa",
                "card": "#ffffff",
                "pane": "#f2f2f7",
                "text": "#30313b",
                "title": "#20212a",
                "muted": "#74798a",
                "accent": "#686bd8",
                "border": "rgba(103, 104, 205, 0.34)",
                "soft": "rgba(103, 104, 205, 0.10)",
                "button": "rgba(40, 42, 58, 0.05)",
                "button_hover": "rgba(40, 42, 58, 0.10)",
            }
        dialog_background = "transparent" if self._ocr_frameless else colors["window"]
        self.setStyleSheet(
            f"""
            QDialog {{
                background: {dialog_background};
                color: {colors['text']};
            }}
            QFrame#ocrCard {{
                background: {colors['card']};
                border: 1px solid {colors['border']};
                border-radius: 17px;
            }}
            QLabel {{
                background: transparent;
                color: {colors['text']};
            }}
            QLabel#ocrTitle {{
                color: {colors['accent']};
                font-size: 15px;
                font-weight: 600;
            }}
            QLabel#ocrMuted {{ color: {colors['muted']}; }}
            QLabel#ocrTranslationResult {{ color: {colors['text']}; }}
            QLabel#ocrCount {{
                color: {colors['title']};
                background: {colors['soft']};
                border-radius: 10px;
                padding: 4px 8px;
            }}
            QLabel#ocrSourcePreview {{
                color: {colors['text']};
                background: {colors['pane']};
                border: 1px solid {colors['border']};
                border-radius: 10px;
                padding: 9px;
            }}
            QLabel#ocrImagePreview {{
                background: {colors['pane']};
                border: 1px solid {colors['border']};
                border-radius: 10px;
            }}
            QTextEdit {{
                color: {colors['text']};
                background: {colors['pane']};
                border: 1px solid {colors['border']};
                border-radius: 10px;
                padding: 8px;
                selection-background-color: {colors['accent']};
            }}
            QLineEdit, QListWidget {{
                color: {colors['text']};
                background: {colors['pane']};
                border: 1px solid {colors['border']};
                border-radius: 8px;
                padding: 6px;
                selection-background-color: {colors['accent']};
            }}
            QListWidget::item {{ padding: 6px; }}
            QListWidget::item:selected {{
                color: #ffffff;
                background: {colors['accent']};
                border-radius: 5px;
            }}
            QCheckBox {{
                color: {colors['text']};
                background: transparent;
            }}
            QPushButton {{
                color: {colors['text']};
                background: {colors['button']};
                border: 1px solid {colors['border']};
                border-radius: 10px;
                padding: 7px 11px;
            }}
            QPushButton:hover {{ background: {colors['button_hover']}; }}
            QPushButton#ocrPrimaryButton {{
                color: #ffffff;
                background: {colors['accent']};
                border-color: {colors['accent']};
            }}
            """
        )


class ClipboardHistoryDialog(OcrThemedDialog):
    copy_requested = Signal(int)
    translate_requested = Signal(int)
    delete_requested = Signal(int)
    clear_requested = Signal()
    auto_translate_changed = Signal(bool)
    recording_changed = Signal(bool)

    def _apply_system_theme(self, dark: bool | None = None) -> None:
        if dark is None:
            scheme = QApplication.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                dark = True
            elif scheme == Qt.ColorScheme.Light:
                dark = False
            else:
                dark = self.palette().window().color().lightness() < 128
        self.ocr_theme_dark = bool(dark)
        if dark:
            colors = {
                "window": "#15161c",
                "surface": "#202127",
                "soft": "#292a32",
                "text": "#f4f4f7",
                "muted": "#989aa7",
                "line": "rgba(255, 255, 255, 0.09)",
                "accent": "#8587f8",
                "accent_soft": "#2c2d55",
                "danger": "#ff8d93",
                "danger_soft": "rgba(232, 93, 102, 0.12)",
            }
        else:
            colors = {
                "window": "#f5f5f8",
                "surface": "#ffffff",
                "soft": "#f0f0f5",
                "text": "#1d1d22",
                "muted": "#777986",
                "line": "rgba(29, 29, 34, 0.09)",
                "accent": "#6668e8",
                "accent_soft": "#ededff",
                "danger": "#c34e55",
                "danger_soft": "rgba(232, 93, 102, 0.09)",
            }
        self._history_colors = colors
        self.setStyleSheet(
            f"""
            QDialog#historyDialog {{
                color: {colors['text']};
                background: {colors['window']};
            }}
            QLabel {{
                color: {colors['text']};
                background: transparent;
            }}
            QLabel#historyTitle {{
                font-size: 28px;
                font-weight: 700;
            }}
            QLabel#historyMuted,
            QLabel#historyMeta,
            QLabel#historyCount,
            QLabel#historyEmpty {{
                color: {colors['muted']};
            }}
            QLabel#historyEmpty {{
                padding: 24px;
                font-size: 13px;
            }}
            QLabel#historyLanguageBadge {{
                color: {colors['accent']};
                background: {colors['surface']};
                border: 1px solid {colors['line']};
                border-radius: 10px;
                font-size: 11px;
                font-weight: 700;
            }}
            QLabel#historyItemText {{
                font-size: 13px;
                font-weight: 500;
            }}
            QLabel#historyItemMeta {{
                color: {colors['muted']};
                font-size: 10px;
            }}
            QLabel#historySelectionBadge {{
                color: {colors['accent']};
                background: {colors['accent_soft']};
                border-radius: 11px;
                padding: 5px 9px;
                font-size: 11px;
                font-weight: 600;
            }}
            QLabel#historyPreviewTitle {{
                color: {colors['text']};
                background: transparent;
            }}
            QLabel#historyPreviewBody {{
                color: {colors['text']};
                background: transparent;
                font-size: 16px;
            }}
            QLabel#historyPreviewDetails {{
                color: {colors['muted']};
                background: transparent;
                font-size: 11px;
            }}
            QLabel#historyMemoryDot {{
                color: #49a66d;
                font-size: 13px;
            }}
            QLabel#historyShortcut {{
                color: {colors['muted']};
                background: {colors['soft']};
                border-radius: 8px;
                padding: 5px 8px;
                font-size: 11px;
            }}
            QFrame#historyControl,
            QFrame#historyPanel {{
                background: {colors['surface']};
                border: 1px solid {colors['line']};
            }}
            QFrame#historyControl {{ border-radius: 12px; }}
            QFrame#historyPanel {{ border-radius: 18px; }}
            QFrame#historySearchFrame {{
                background: {colors['soft']};
                border: 0;
                border-radius: 11px;
            }}
            QLabel#historySearchIcon {{
                color: {colors['muted']};
                font-size: 17px;
                font-weight: 500;
            }}
            QLineEdit#historySearch {{
                min-height: 36px;
                padding: 0;
                color: {colors['text']};
                background: transparent;
                border: 0;
                selection-background-color: {colors['accent']};
            }}
            QListWidget#historyList {{
                color: {colors['text']};
                background: transparent;
                border: 0;
                outline: 0;
                padding: 0 7px;
                selection-background-color: transparent;
            }}
            QListWidget#historyList::item {{
                padding: 5px 7px;
                margin: 2px 0;
                border-radius: 12px;
            }}
            QListWidget#historyList::item:hover {{
                background: {colors['soft']};
            }}
            QListWidget#historyList::item:selected {{
                color: {colors['text']};
                background: {colors['accent_soft']};
            }}
            QScrollArea#historyPreviewScroll,
            QScrollArea#historyPreviewScroll > QWidget > QWidget {{
                background: transparent;
                border: 0;
            }}
            QFrame#historyDivider {{
                min-height: 1px;
                max-height: 1px;
                background: {colors['line']};
                border: 0;
            }}
            QPushButton {{
                min-height: 38px;
                padding: 0 15px;
                color: {colors['text']};
                background: {colors['soft']};
                border: 0;
                border-radius: 11px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background: {colors['accent_soft']};
            }}
            QPushButton:disabled {{
                color: {colors['muted']};
                background: {colors['soft']};
            }}
            QPushButton#historyPrimary {{
                color: #ffffff;
                background: {colors['accent']};
            }}
            QPushButton#historyPrimary:hover {{
                background: #7779ef;
            }}
            QPushButton#historyDanger {{
                color: {colors['danger']};
                background: {colors['danger_soft']};
            }}
            QPushButton#historyIconButton {{
                min-width: 34px;
                max-width: 34px;
                min-height: 34px;
                max-height: 34px;
                padding: 0;
                color: {colors['muted']};
                background: {colors['soft']};
                border-radius: 10px;
                font-size: 15px;
            }}
            QPushButton#historyClear {{
                min-height: 28px;
                padding: 0 6px;
                color: {colors['muted']};
                background: transparent;
                font-weight: 500;
            }}
            QScrollBar:vertical {{
                width: 8px;
                margin: 4px 2px;
                background: transparent;
            }}
            QScrollBar::handle:vertical {{
                min-height: 28px;
                border-radius: 4px;
                background: {colors['muted']};
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {{ height: 0; }}
            """
        )
        if hasattr(self, "preview_title_label"):
            self._selection_changed(self.entry_list.currentItem(), None)

    def __init__(self, interface_language: str) -> None:
        super().__init__(frameless=False, always_on_top=False)
        self.interface_language = interface_language
        self._entries: dict[int, ClipboardHistoryEntry] = {}
        self.setObjectName("historyDialog")
        self.setWindowTitle(history_text(interface_language, "title"))
        self.resize(1200, 680)
        self.setMinimumSize(800, 520)
        self._apply_system_theme(self.ocr_theme_dark)

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 24, 26, 24)
        root.setSpacing(18)

        header = QHBoxLayout()
        header.setSpacing(18)
        heading = QVBoxLayout()
        heading.setSpacing(5)
        title = QLabel(history_text(interface_language, "recent"))
        title.setObjectName("historyTitle")
        self.subtitle_label = QLabel(
            history_text(interface_language, "summary").format(count=0)
        )
        self.subtitle_label.setObjectName("historyMuted")
        heading.addWidget(title)
        heading.addWidget(self.subtitle_label)
        header.addLayout(heading, 1)

        self.auto_checkbox = HistoryToggleSwitch()
        self.pause_checkbox = HistoryToggleSwitch()
        self.auto_checkbox.toggled.connect(self.auto_translate_changed.emit)
        self.pause_checkbox.toggled.connect(
            lambda paused: self.recording_changed.emit(not paused)
        )
        header.addWidget(
            self._control_pill(
                history_text(interface_language, "auto"), self.auto_checkbox
            )
        )
        header.addWidget(
            self._control_pill(
                history_text(interface_language, "pause"), self.pause_checkbox
            )
        )
        shortcut_label = QLabel("⌃⌥K")
        shortcut_label.setObjectName("historyShortcut")
        header.addWidget(shortcut_label)
        root.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(14)

        list_panel = QFrame()
        list_panel.setObjectName("historyPanel")
        list_layout = QVBoxLayout(list_panel)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.setSpacing(0)

        search_row = QWidget()
        search_layout = QVBoxLayout(search_row)
        search_layout.setContentsMargins(13, 13, 13, 10)
        search_frame = QFrame()
        search_frame.setObjectName("historySearchFrame")
        search_frame_layout = QHBoxLayout(search_frame)
        search_frame_layout.setContentsMargins(12, 2, 10, 2)
        search_frame_layout.setSpacing(8)
        search_icon = QLabel("⌕")
        search_icon.setObjectName("historySearchIcon")
        search_icon.setFixedWidth(18)
        search_frame_layout.addWidget(search_icon)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("historySearch")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setPlaceholderText(history_text(interface_language, "search"))
        self.search_input.textChanged.connect(self._apply_search)
        search_frame_layout.addWidget(self.search_input, 1)
        search_layout.addWidget(search_frame)
        list_layout.addWidget(search_row)

        self.entry_list = QListWidget()
        self.entry_list.setObjectName("historyList")
        self.entry_list.setMinimumWidth(320)
        self.entry_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.entry_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.entry_list.currentItemChanged.connect(self._selection_changed)
        self.entry_list.itemDoubleClicked.connect(
            lambda _item: self._request_copy()
        )
        list_layout.addWidget(self.entry_list, 1)
        self.empty_label = QLabel(history_text(interface_language, "empty"))
        self.empty_label.setObjectName("historyEmpty")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.empty_label.hide()
        list_layout.addWidget(self.empty_label, 1)

        list_footer = QWidget()
        list_footer_layout = QHBoxLayout(list_footer)
        list_footer_layout.setContentsMargins(16, 11, 12, 12)
        memory_dot = QLabel("●")
        memory_dot.setObjectName("historyMemoryDot")
        self.count_label = QLabel(
            f"{history_text(interface_language, 'memory')} · 0 / 30"
        )
        self.count_label.setObjectName("historyCount")
        self.clear_button = QPushButton(
            history_text(interface_language, "clear_short")
        )
        self.clear_button.setObjectName("historyClear")
        self.clear_button.setFlat(True)
        self.clear_button.clicked.connect(self.clear_requested.emit)
        list_footer_layout.addWidget(memory_dot)
        list_footer_layout.addWidget(self.count_label)
        list_footer_layout.addStretch(1)
        list_footer_layout.addWidget(self.clear_button)
        list_layout.addWidget(list_footer)
        body.addWidget(list_panel, 1)

        preview_panel = QFrame()
        preview_panel.setObjectName("historyPanel")
        preview_column = QVBoxLayout(preview_panel)
        preview_column.setContentsMargins(0, 0, 0, 0)
        preview_column.setSpacing(0)

        preview_header = QWidget()
        preview_header_layout = QHBoxLayout(preview_header)
        preview_header_layout.setContentsMargins(21, 13, 15, 12)
        self.preview_meta_label = QLabel(history_text(interface_language, "preview"))
        self.preview_meta_label.setObjectName("historyMeta")
        preview_header_layout.addWidget(self.preview_meta_label, 1)
        self.local_only_label = QLabel(history_text(interface_language, "local"))
        self.local_only_label.setObjectName("historyMeta")
        self.local_only_label.hide()
        preview_header_layout.addWidget(self.local_only_label)
        self.header_copy_button = QPushButton("⧉")
        self.header_copy_button.setObjectName("historyIconButton")
        self.header_copy_button.setToolTip(history_text(interface_language, "copy"))
        self.header_copy_button.clicked.connect(self._request_copy)
        self.header_delete_button = QPushButton("⌫")
        self.header_delete_button.setObjectName("historyIconButton")
        self.header_delete_button.setToolTip(history_text(interface_language, "delete"))
        self.header_delete_button.clicked.connect(self._request_delete)
        preview_header_layout.addWidget(self.header_copy_button)
        preview_header_layout.addWidget(self.header_delete_button)
        preview_column.addWidget(preview_header)
        preview_column.addWidget(self._divider())

        self.preview_scroll = QScrollArea()
        self.preview_scroll.setObjectName("historyPreviewScroll")
        self.preview_scroll.setWidgetResizable(True)
        self.preview_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        preview_canvas = QWidget()
        preview_canvas_layout = QVBoxLayout(preview_canvas)
        preview_canvas_layout.setContentsMargins(30, 30, 30, 30)
        preview_canvas_layout.addStretch(1)

        preview_center_row = QHBoxLayout()
        preview_center_row.addStretch(1)
        preview_content = QWidget()
        preview_content.setMaximumWidth(740)
        preview_content_layout = QVBoxLayout(preview_content)
        preview_content_layout.setContentsMargins(0, 0, 0, 0)
        preview_content_layout.setSpacing(15)
        self.selection_badge_label = QLabel()
        self.selection_badge_label.setObjectName("historySelectionBadge")
        self.selection_badge_label.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        self.preview_title_label = QLabel()
        self.preview_title_label.setObjectName("historyPreviewTitle")
        self.preview_title_label.setWordWrap(True)
        self.preview_title_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.preview_body_label = QLabel()
        self.preview_body_label.setObjectName("historyPreviewBody")
        self.preview_body_label.setWordWrap(True)
        self.preview_body_label.setTextFormat(Qt.TextFormat.PlainText)
        self.preview_body_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.preview_details_label = QLabel()
        self.preview_details_label.setObjectName("historyPreviewDetails")
        preview_content_layout.addWidget(
            self.selection_badge_label, 0, Qt.AlignmentFlag.AlignLeft
        )
        preview_content_layout.addWidget(self.preview_title_label)
        preview_content_layout.addWidget(self.preview_body_label)
        preview_content_layout.addWidget(self.preview_details_label)
        preview_center_row.addWidget(preview_content, 8)
        preview_center_row.addStretch(1)
        preview_canvas_layout.addLayout(preview_center_row)
        preview_canvas_layout.addStretch(1)
        self.preview_scroll.setWidget(preview_canvas)
        preview_column.addWidget(self.preview_scroll, 1)
        preview_column.addWidget(self._divider())

        action_row = QWidget()
        actions = QHBoxLayout(action_row)
        actions.setContentsMargins(16, 13, 16, 14)
        actions.setSpacing(8)
        self.delete_button = QPushButton(history_text(interface_language, "delete"))
        self.delete_button.setObjectName("historyDanger")
        self.translate_button = QPushButton(history_text(interface_language, "translate"))
        self.translate_button.setObjectName("historyPrimary")
        self.copy_button = QPushButton(history_text(interface_language, "copy"))
        self.delete_button.clicked.connect(self._request_delete)
        self.translate_button.clicked.connect(self._request_translate)
        self.copy_button.clicked.connect(self._request_copy)
        actions.addWidget(self.delete_button)
        actions.addStretch(1)
        actions.addWidget(self.copy_button)
        actions.addWidget(self.translate_button)
        preview_column.addWidget(action_row)
        body.addWidget(preview_panel, 3)
        root.addLayout(body, 1)
        self._selection_changed(None, None)

    @staticmethod
    def _divider() -> QFrame:
        divider = QFrame()
        divider.setObjectName("historyDivider")
        return divider

    @staticmethod
    def _control_pill(label_text: str, toggle: HistoryToggleSwitch) -> QFrame:
        frame = QFrame()
        frame.setObjectName("historyControl")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(10, 6, 8, 6)
        layout.setSpacing(8)
        label = QLabel(label_text)
        label.setObjectName("historyControlLabel")
        layout.addWidget(label)
        layout.addWidget(toggle)
        return frame

    def set_switches(self, auto_translate: bool, recording: bool) -> None:
        self.auto_checkbox.setCheckedInstantly(bool(auto_translate))
        self.pause_checkbox.setCheckedInstantly(not bool(recording))

    def set_entries(self, entries: tuple[ClipboardHistoryEntry, ...]) -> None:
        selected_id = self._selected_id()
        self._entries = {entry.entry_id: entry for entry in entries}
        self._populate(entries, selected_id)

    def select_entry(self, entry_id: int) -> None:
        for row in range(self.entry_list.count()):
            item = self.entry_list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == entry_id:
                self.entry_list.setCurrentRow(row)
                self.entry_list.scrollToItem(item)
                return

    def _apply_search(self, query: str) -> None:
        needle = query.strip().casefold()
        entries = tuple(
            entry
            for entry in self._entries.values()
            if not needle or needle in entry.text.casefold()
        )
        self._populate(entries, self._selected_id())

    def _populate(
        self,
        entries: tuple[ClipboardHistoryEntry, ...],
        selected_id: int | None,
    ) -> None:
        self.entry_list.blockSignals(True)
        self.entry_list.clear()
        total_count = len(self._entries)
        self.subtitle_label.setText(
            history_text(self.interface_language, "summary").format(
                count=total_count
            )
        )
        self.count_label.setText(
            f"{history_text(self.interface_language, 'memory')} · "
            f"{total_count} / 30"
        )
        selected_row = -1
        for row, entry in enumerate(entries):
            compact = " ".join(entry.text.split())
            preview = compact if len(compact) <= 70 else compact[:67].rstrip() + "…"
            prefix = entry.language.upper() if entry.language != "unknown" else "LOCAL"
            captured = time.strftime("%H:%M", time.localtime(entry.captured_at))
            source_marker = "  ·  OCR" if entry.source_kind == "ocr" else ""
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 74))
            item.setData(Qt.ItemDataRole.UserRole, entry.entry_id)
            self.entry_list.addItem(item)
            self.entry_list.setItemWidget(
                item,
                ClipboardHistoryListItemWidget(
                    self._entry_badge(entry),
                    preview,
                    f"{captured}{source_marker}  ·  {prefix}  ·  {len(entry.text)}",
                ),
            )
            if entry.entry_id == selected_id:
                selected_row = row
        self.entry_list.blockSignals(False)
        has_entries = self.entry_list.count() > 0
        self.entry_list.setVisible(has_entries)
        self.empty_label.setVisible(not has_entries)
        if selected_row >= 0:
            self.entry_list.setCurrentRow(selected_row)
        elif self.entry_list.count():
            self.entry_list.setCurrentRow(0)
        else:
            self._selection_changed(None, None)

    def _selected_id(self) -> int | None:
        item = self.entry_list.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    def _selection_changed(self, current, _previous) -> None:
        entry_id = self._selected_id() if current is not None else None
        entry = self._entries.get(entry_id) if entry_id is not None else None
        self.local_only_label.setVisible(bool(entry and entry.local_only))
        if entry is not None:
            captured = time.strftime("%H:%M", time.localtime(entry.captured_at))
            prefix = entry.language.upper() if entry.language != "unknown" else "LOCAL"
            self.preview_meta_label.setText(
                f"{history_text(self.interface_language, 'today')} {captured}"
                f"  ·  {history_text(self.interface_language, 'plain')}"
            )
            title_text, body_text = self._preview_parts(entry.text)
            language_name = LANGUAGE_NAMES_UI.get(
                self.interface_language, LANGUAGE_NAMES_UI["en"]
            ).get(entry.language, prefix)
            self.selection_badge_label.setText(
                f"●  {language_name}"
                f"{' · OCR' if entry.source_kind == 'ocr' else ''} · "
                f"{history_text(self.interface_language, 'selected')}"
            )
            self.selection_badge_label.show()
            if entry.source_kind == "ocr":
                self.preview_title_label.clear()
                self.preview_title_label.hide()
                self.preview_body_label.setText(
                    normalize_ocr_list_spacing(entry.text)
                )
                font_family = self._ocr_preview_font_family(entry.language)
                self.preview_body_label.setStyleSheet(
                    f"font-family: '{font_family}'; font-size: 17px; "
                    "font-weight: 400; line-height: 1.55;"
                )
                self.preview_body_label.show()
            else:
                self.preview_title_label.show()
                self.preview_title_label.setText(title_text)
                title_size = 26 if len(title_text) <= 120 else 22
                if len(entry.text) > 650:
                    title_size = 18
                self.preview_title_label.setStyleSheet(
                    f"font-size: {title_size}px; font-weight: 700; line-height: 1.25;"
                )
                self.preview_body_label.setStyleSheet("")
                self.preview_body_label.setText(body_text)
                self.preview_body_label.setVisible(bool(body_text))
            self.preview_details_label.setText(
                history_text(self.interface_language, "characters").format(
                    count=len(entry.text)
                )
                + ("  ·  OCR" if entry.source_kind == "ocr" else "")
                + "  ·  "
                + history_text(self.interface_language, "memory")
            )
        else:
            self.preview_meta_label.setText(
                history_text(self.interface_language, "preview")
            )
            self.selection_badge_label.hide()
            self.preview_title_label.setText(
                history_text(self.interface_language, "preview")
            )
            self.preview_title_label.show()
            self.preview_title_label.setStyleSheet(
                "font-size: 16px; font-weight: 500;"
            )
            self.preview_body_label.clear()
            self.preview_body_label.setStyleSheet("")
            self.preview_body_label.hide()
            self.preview_details_label.clear()
        enabled = entry is not None
        self.copy_button.setEnabled(enabled)
        self.delete_button.setEnabled(enabled)
        self.translate_button.setEnabled(enabled and not entry.local_only)
        self.header_copy_button.setEnabled(enabled)
        self.header_delete_button.setEnabled(enabled)
        self.clear_button.setEnabled(bool(self._entries))

    @staticmethod
    def _entry_badge(entry: ClipboardHistoryEntry) -> str:
        if entry.local_only:
            return "↗"
        return {
            "en": "EN",
            "zh": "中",
            "ja": "日",
            "ko": "한",
            "fr": "FR",
        }.get(entry.language, "•")

    @staticmethod
    def _ocr_preview_font_family(language: str) -> str:
        """Use one real family for Latin and the detected CJK script.

        Leaving Qt to combine the platform UI font with a fallback CJK font can
        make Latin fragments look larger and heavier than adjacent OCR text.
        These families include matching Latin glyphs, so one OCR entry keeps a
        consistent visual weight.
        """
        if sys.platform == "darwin":
            return {
                "zh": "PingFang SC",
                "ja": "Hiragino Sans",
                "ko": "Apple SD Gothic Neo",
            }.get(language, ".AppleSystemUIFont")
        if sys.platform == "win32":
            return {
                "zh": "Microsoft YaHei UI",
                "ja": "Yu Gothic UI",
                "ko": "Malgun Gothic",
            }.get(language, "Segoe UI")
        return {
            "zh": "Noto Sans CJK SC",
            "ja": "Noto Sans CJK JP",
            "ko": "Noto Sans CJK KR",
        }.get(language, "Noto Sans")

    @staticmethod
    def _preview_parts(text: str) -> tuple[str, str]:
        normalized = "\n".join(line.strip() for line in text.splitlines()).strip()
        if not normalized:
            return "", ""
        paragraphs = [part.strip() for part in normalized.split("\n") if part.strip()]
        if len(paragraphs) > 1:
            return paragraphs[0], "\n\n".join(paragraphs[1:])
        sentence = re.match(r"^(.+?[.!?。！？])(?:\s+|$)(.*)$", normalized, re.S)
        if sentence and sentence.group(2).strip():
            return sentence.group(1).strip(), sentence.group(2).strip()
        return normalized, ""

    def _request_copy(self) -> None:
        entry_id = self._selected_id()
        if entry_id is not None:
            self.copy_requested.emit(entry_id)

    def _request_translate(self) -> None:
        entry_id = self._selected_id()
        if entry_id is not None:
            self.translate_requested.emit(entry_id)

    def _request_delete(self) -> None:
        entry_id = self._selected_id()
        if entry_id is not None:
            self.delete_requested.emit(entry_id)


class OcrQuickDialog(OcrThemedDialog):
    detail_requested = Signal(str)
    text_saved = Signal(str)
    retry_requested = Signal()
    translation_retry_requested = Signal(str)
    content_size_changed = Signal()

    def __init__(
        self,
        source_text: str,
        unit_count: int,
        interface_language: str,
    ) -> None:
        super().__init__(frameless=True, always_on_top=True)
        self.interface_language = interface_language
        self.source_text = source_text.strip()
        self.source_language = detect_text_language(self.source_text)
        self.expanded = False
        self.hovered = False
        self.translation_loading = False
        self.translation_text = ""
        self.setFixedWidth(420)
        self.resize(420, 268)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        card = QFrame()
        card.setObjectName("ocrCard")
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(9)

        header = QHBoxLayout()
        title = QLabel(ui_text(interface_language, "ocr_quick_title"))
        title.setObjectName("ocrTitle")
        count = QLabel(
            ocr_route_count_text(
                interface_language,
                self.source_language,
                unit_count,
                "quick",
            )
        )
        count.setObjectName("ocrCount")
        header.addWidget(title, 1)
        header.addWidget(count, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.translation_status = QLabel(
            ui_text(interface_language, "ocr_translation_pending")
        )
        self.translation_status.setWordWrap(True)
        self.translation_status.setTextFormat(Qt.TextFormat.PlainText)
        self.translation_status.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        self.translation_status.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Minimum,
        )
        self.translation_status.setObjectName("ocrTranslationResult")
        layout.addWidget(self.translation_status)

        source_header = QHBoxLayout()
        source_label = QLabel(ui_text(interface_language, "ocr_source_label"))
        source_label.setObjectName("ocrMuted")
        self.retry_button = QPushButton(ui_text(interface_language, "screenshot_retry"))
        self.retry_button.clicked.connect(self.retry_requested.emit)
        self.toggle_button = QPushButton(ui_text(interface_language, "ocr_expand_review"))
        self.toggle_button.clicked.connect(self._toggle_review)
        source_header.addWidget(source_label)
        source_header.addStretch(1)
        source_header.addWidget(self.retry_button)
        source_header.addWidget(self.toggle_button)
        layout.addLayout(source_header)

        self.source_preview = TwoLineElidedLabel(self.source_text)
        self.source_preview.setObjectName("ocrSourcePreview")
        layout.addWidget(self.source_preview)

        self.source_editor = QTextEdit()
        self.source_editor.setPlainText(self.source_text)
        self.source_editor.setMinimumHeight(120)
        self.source_editor.hide()
        layout.addWidget(self.source_editor)

        footer = QHBoxLayout()
        self.hover_label = QLabel(ui_text(interface_language, "ocr_hover_close"))
        self.hover_label.setObjectName("ocrMuted")
        detail = QPushButton(ui_text(interface_language, "ocr_detail_open"))
        detail.clicked.connect(self._request_detail)
        self.translation_retry_button = QPushButton(
            ui_text(interface_language, "ocr_quick_translation_retry")
        )
        self.translation_retry_button.clicked.connect(
            lambda: self.translation_retry_requested.emit(self.source_text)
        )
        self.translation_retry_button.hide()
        self.save_button = QPushButton(ui_text(interface_language, "ocr_save_review"))
        self.save_button.setObjectName("ocrPrimaryButton")
        self.save_button.clicked.connect(self._save_review)
        self.save_button.hide()
        footer.addWidget(self.hover_label)
        footer.addStretch(1)
        footer.addWidget(detail)
        footer.addWidget(self.translation_retry_button)
        footer.addWidget(self.save_button)
        layout.addLayout(footer)

        self.dismiss_timer = QTimer(self)
        self.dismiss_timer.setSingleShot(True)
        self.dismiss_timer.timeout.connect(self.close)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self.expanded and not self.translation_loading:
            self.dismiss_timer.start(5000)

    def enterEvent(self, event) -> None:
        self.hovered = True
        self.dismiss_timer.stop()
        self.hover_label.setText(ui_text(self.interface_language, "ocr_hover_hold"))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hovered = False
        if not self.expanded and not self.translation_loading:
            self.dismiss_timer.start(5000)
            self.hover_label.setText(ui_text(self.interface_language, "ocr_hover_close"))
        super().leaveEvent(event)

    def _toggle_review(self) -> None:
        self.expanded = not self.expanded
        self.source_preview.setVisible(not self.expanded)
        self.source_editor.setVisible(self.expanded)
        self.save_button.setVisible(self.expanded)
        self.toggle_button.setText(
            ui_text(
                self.interface_language,
                "ocr_collapse_review" if self.expanded else "ocr_expand_review",
            )
        )
        self._refresh_dialog_height()
        if self.expanded:
            self.dismiss_timer.stop()
            self.source_editor.setFocus()
        elif not self.translation_loading and not self.hovered:
            self.dismiss_timer.start(5000)

    def _refresh_dialog_height(self) -> None:
        """Show the full quick translation while keeping only source compact."""
        if self.layout() is not None:
            self.layout().activate()
        self._apply_content_height()
        # Wrapped QLabel height can settle after the current layout pass.
        QTimer.singleShot(0, self._apply_content_height)

    def _apply_content_height(self) -> None:
        base_height = 340 if self.expanded else 268
        preferred_height = max(
            self.minimumSizeHint().height(),
            self.sizeHint().height(),
        )
        self.resize(420, max(base_height, preferred_height))
        self.content_size_changed.emit()

    def _save_review(self) -> None:
        self.source_text = self.source_editor.toPlainText().strip()
        self.source_preview.setFullText(self.source_text)
        self.text_saved.emit(self.source_text)
        if self.isVisible() and self.expanded:
            self._toggle_review()

    def _request_detail(self) -> None:
        text = self.source_editor.toPlainText().strip() if self.expanded else self.source_text
        self.detail_requested.emit(text)

    def set_translation_loading(self) -> None:
        self.translation_loading = True
        self.dismiss_timer.stop()
        self.translation_retry_button.hide()
        self.translation_status.setText(
            ui_text(self.interface_language, "ocr_quick_translation_loading")
        )
        self._refresh_dialog_height()

    def set_translation_result(self, text: str) -> None:
        self.translation_loading = False
        self.translation_text = localized_result_labels(text, self.interface_language)
        self.translation_status.setText(self.translation_text)
        self.translation_status.setToolTip("")
        self.translation_retry_button.hide()
        self._refresh_dialog_height()
        if not self.expanded and not self.hovered:
            self.dismiss_timer.start(5000)

    def set_translation_error(self, message: str) -> None:
        self.translation_loading = False
        error_text = ui_text(
            self.interface_language,
            "ocr_quick_translation_failed",
            message=message,
        )
        self.translation_status.setText(error_text)
        self.translation_status.setToolTip("")
        self.translation_retry_button.show()
        self._refresh_dialog_height()
        if not self.expanded and not self.hovered:
            self.dismiss_timer.start(5000)


class OcrDetailDialog(OcrThemedDialog):
    retry_requested = Signal()
    translation_requested = Signal(str)
    translation_retry_requested = Signal(str)

    def __init__(
        self,
        source_text: str,
        unit_count: int,
        interface_language: str,
    ) -> None:
        super().__init__(frameless=True, always_on_top=False)
        self.interface_language = interface_language
        self.source_text = source_text.strip()
        self.source_language = detect_text_language(self.source_text)
        self.translation_loading = False
        self.setFixedWidth(480)
        self.resize(480, 360)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        card = QFrame()
        card.setObjectName("ocrCard")
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title_column = QVBoxLayout()
        title = QLabel(ui_text(interface_language, "ocr_detail_title"))
        title.setObjectName("ocrTitle")
        self.subtitle = QLabel(ui_text(interface_language, "ocr_detail_review_note"))
        self.subtitle.setObjectName("ocrMuted")
        self.subtitle.setWordWrap(True)
        title_column.addWidget(title)
        title_column.addWidget(self.subtitle)
        count = QLabel(
            ocr_route_count_text(
                interface_language,
                self.source_language,
                unit_count,
                "detail",
            )
        )
        count.setObjectName("ocrCount")
        close_button = QPushButton("×")
        close_button.clicked.connect(self.close)
        header.addLayout(title_column, 1)
        header.addWidget(count, alignment=Qt.AlignmentFlag.AlignTop)
        header.addWidget(close_button, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.review_page = QWidget()
        review_layout = QVBoxLayout(self.review_page)
        review_layout.setContentsMargins(0, 0, 0, 0)
        source_label = QLabel(ui_text(interface_language, "ocr_source_label"))
        source_label.setObjectName("ocrMuted")
        self.source_editor = QTextEdit()
        self.source_editor.setPlainText(self.source_text)
        self.source_editor.setMinimumHeight(190)
        buttons = QHBoxLayout()
        retry = QPushButton(ui_text(interface_language, "screenshot_retry"))
        retry.clicked.connect(self.retry_requested.emit)
        self.confirm_button = QPushButton(
            ui_text(interface_language, "ocr_detail_confirm")
        )
        self.confirm_button.setObjectName("ocrPrimaryButton")
        self.confirm_button.clicked.connect(self._request_translation)
        buttons.addWidget(retry)
        buttons.addStretch(1)
        buttons.addWidget(self.confirm_button)
        review_layout.addWidget(source_label)
        review_layout.addWidget(self.source_editor, 1)
        review_layout.addLayout(buttons)
        layout.addWidget(self.review_page, 1)

        self.result_page = QWidget()
        result_layout = QVBoxLayout(self.result_page)
        result_layout.setContentsMargins(0, 0, 0, 0)
        self.result_title = QLabel(
            ui_text(interface_language, "ocr_detail_result_title")
        )
        self.result_title.setObjectName("ocrTitle")
        self.result_body = QTextEdit()
        self.result_body.setReadOnly(True)
        self.result_body.setMinimumHeight(290)
        result_buttons = QHBoxLayout()
        self.back_button = QPushButton(
            ui_text(interface_language, "ocr_back_review")
        )
        self.back_button.clicked.connect(self._show_review)
        self.translation_retry_button = QPushButton(
            ui_text(interface_language, "ocr_detail_retry")
        )
        self.translation_retry_button.clicked.connect(
            lambda: self.translation_retry_requested.emit(self.source_text)
        )
        self.translation_retry_button.hide()
        result_buttons.addWidget(self.back_button)
        result_buttons.addStretch(1)
        result_buttons.addWidget(self.translation_retry_button)
        result_layout.addWidget(self.result_title)
        result_layout.addWidget(self.result_body, 1)
        result_layout.addLayout(result_buttons)
        self.result_page.hide()
        layout.addWidget(self.result_page, 1)

    def _show_result_page(self) -> None:
        self.review_page.hide()
        self.result_page.show()
        self.resize(480, 460)

    def _request_translation(self) -> None:
        self.source_text = self.recognized_text()
        self.translation_requested.emit(self.source_text)

    def _show_review(self) -> None:
        self.result_page.hide()
        self.review_page.show()
        self.resize(480, 360)
        self.source_editor.setFocus()

    def set_translation_loading(self) -> None:
        self.translation_loading = True
        self.translation_retry_button.hide()
        self.result_body.setPlainText(
            ui_text(self.interface_language, "ocr_detail_loading")
        )
        self._show_result_page()

    def set_translation_result(self, text: str) -> None:
        self.translation_loading = False
        self.translation_retry_button.hide()
        self.result_body.setPlainText(
            localized_result_labels(text, self.interface_language)
        )
        self.result_body.moveCursor(QTextCursor.MoveOperation.Start)
        self._show_result_page()

    def set_translation_error(self, message: str) -> None:
        self.translation_loading = False
        self.result_body.setPlainText(
            ui_text(
                self.interface_language,
                "ocr_detail_failed",
                message=message,
            )
        )
        self.translation_retry_button.show()
        self._show_result_page()

    def recognized_text(self) -> str:
        return self.source_editor.toPlainText().strip()


class ScreenshotPreviewDialog(OcrThemedDialog):
    retry_requested = Signal()
    article_requested = Signal(str)

    def _apply_system_theme(self, dark: bool | None = None) -> None:
        super()._apply_system_theme(dark)
        if self.ocr_theme_dark:
            colors = {
                "surface": "#202127", "soft": "#292a32",
                "text": "#f4f4f7", "muted": "#989aa7",
                "line": "rgba(255, 255, 255, 0.09)",
                "accent": "#8587f8", "accent_soft": "#2c2d55",
            }
        else:
            colors = {
                "surface": "#ffffff", "soft": "#f0f0f5",
                "text": "#1d1d22", "muted": "#777986",
                "line": "rgba(29, 29, 34, 0.09)",
                "accent": "#6668e8", "accent_soft": "#ededff",
            }
        self.setStyleSheet(
            self.styleSheet()
            + f"""
            QLabel#ocrWorkspaceHeading {{
                color: {colors['text']}; font-size: 22px; font-weight: 700;
            }}
            QLabel#ocrWorkspaceBadge {{
                color: {colors['accent']}; background: {colors['accent_soft']};
                border-radius: 11px; padding: 5px 9px;
                font-size: 12px; font-weight: 600;
            }}
            QFrame#ocrWorkspacePanel {{
                background: {colors['surface']};
                border: 1px solid {colors['line']}; border-radius: 18px;
            }}
            QLabel#ocrSectionTitle {{
                color: {colors['text']}; font-size: 15px; font-weight: 650;
            }}
            QLabel#ocrWorkspaceStatus {{
                color: {colors['muted']}; font-size: 12px;
            }}
            QLabel#ocrImagePreview {{
                background: {colors['soft']}; border: 0; border-radius: 13px;
            }}
            QTextEdit#ocrWorkspaceText {{
                color: {colors['text']}; background: {colors['soft']};
                border: 0; border-radius: 13px; padding: 12px; font-size: 14px;
            }}
            QLabel#ocrWorkspaceNote {{
                color: {colors['muted']}; font-size: 12px;
            }}
            QPushButton#ocrWorkspaceSecondary {{
                min-height: 40px; padding: 0 16px;
                color: {colors['text']}; background: {colors['soft']};
                border: 0; border-radius: 12px; font-weight: 600;
            }}
            QPushButton#ocrPrimaryButton {{
                min-height: 40px; padding: 0 18px; color: #ffffff;
                background: {colors['accent']}; border: 0;
                border-radius: 12px; font-weight: 600;
            }}
            """
        )

    def __init__(
        self,
        pixmap: QPixmap,
        selection_size: QSize,
        interface_language: str,
    ) -> None:
        super().__init__(frameless=False, always_on_top=False)
        self.interface_language = interface_language
        self.workspace_kind = "review"
        self.setWindowTitle(ui_text(interface_language, "screenshot_preview_title"))
        self.setMinimumSize(560, 620)
        self.resize(700, 760)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        self.summary_label = QLabel(
            ui_text(
                interface_language,
                "screenshot_preview_summary",
                width=selection_size.width(),
                height=selection_size.height(),
            )
        )
        self.summary_label.setObjectName("ocrWorkspaceHeading")
        layout.addWidget(self.summary_label)

        self.workspace_banner = QLabel()
        self.workspace_banner.setObjectName("ocrWorkspaceBadge")
        self.workspace_banner.setWordWrap(False)
        self.workspace_banner.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        self.workspace_banner.hide()
        layout.addWidget(self.workspace_banner)

        image_panel = QFrame()
        image_panel.setObjectName("ocrWorkspacePanel")
        image_layout = QVBoxLayout(image_panel)
        image_layout.setContentsMargins(14, 14, 14, 14)
        self.image_preview = QLabel()
        self.image_preview.setObjectName("ocrImagePreview")
        self.image_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_preview.setMinimumSize(500, 220)
        self.image_preview.setPixmap(
            pixmap.scaled(
                QSize(590, 300),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        image_layout.addWidget(self.image_preview, 1)
        layout.addWidget(image_panel, 5)

        text_panel = QFrame()
        text_panel.setObjectName("ocrWorkspacePanel")
        text_layout = QVBoxLayout(text_panel)
        text_layout.setContentsMargins(16, 14, 16, 16)
        text_layout.setSpacing(10)
        text_header = QHBoxLayout()
        self.ocr_title_label = QLabel(ui_text(interface_language, "ocr_title"))
        self.ocr_title_label.setObjectName("ocrSectionTitle")
        text_header.addWidget(self.ocr_title_label)
        text_header.addStretch(1)

        self.ocr_status = QLabel(ui_text(interface_language, "ocr_loading"))
        self.ocr_status.setObjectName("ocrWorkspaceStatus")
        self.ocr_status.setWordWrap(False)
        text_header.addWidget(self.ocr_status)
        text_layout.addLayout(text_header)

        self.ocr_text = QTextEdit()
        self.ocr_text.setObjectName("ocrWorkspaceText")
        self.ocr_text.setMinimumHeight(150)
        self.ocr_text.setReadOnly(True)
        self.ocr_text.setPlainText(ui_text(interface_language, "ocr_loading"))
        text_layout.addWidget(self.ocr_text, 1)
        layout.addWidget(text_panel, 4)

        self.note = QLabel(ui_text(interface_language, "screenshot_preview_note"))
        self.note.setObjectName("ocrWorkspaceNote")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.retry_button = QPushButton(ui_text(interface_language, "screenshot_retry"))
        self.retry_button.setObjectName("ocrWorkspaceSecondary")
        self.done_button = QPushButton(ui_text(interface_language, "screenshot_done"))
        self.done_button.setObjectName("ocrPrimaryButton")
        self.retry_button.clicked.connect(self._retry)
        self.done_button.clicked.connect(self._complete)
        buttons.addWidget(self.retry_button)
        buttons.addWidget(self.done_button)
        layout.addLayout(buttons)

    def _retry(self) -> None:
        self.retry_requested.emit()
        self.reject()

    def _complete(self) -> None:
        if self.workspace_kind == "article":
            text = self.recognized_text()
            if text:
                self.article_requested.emit(text)
            return
        self.accept()

    def configure_workspace(self, kind: str) -> None:
        self.workspace_kind = "risk" if kind == "risk" else "article"
        if self.workspace_kind == "risk":
            self.setWindowTitle(
                ui_text(self.interface_language, "ocr_workspace_risk_title")
            )
            self.workspace_banner.setText(
                ui_text(self.interface_language, "ocr_workspace_risk_banner")
            )
            self.note.setText(
                ui_text(self.interface_language, "ocr_workspace_risk_note")
            )
            self.done_button.setText(
                ui_text(self.interface_language, "ocr_workspace_close")
            )
        else:
            self.setWindowTitle(
                ui_text(self.interface_language, "ocr_workspace_long_title")
            )
            self.workspace_banner.setText(
                ui_text(self.interface_language, "ocr_workspace_long_banner")
            )
            self.note.setText(
                ui_text(self.interface_language, "ocr_workspace_long_note")
            )
            self.done_button.setText(
                ui_text(self.interface_language, "ocr_workspace_open_article")
            )
        self.workspace_banner.show()

    def set_ocr_loading(self) -> None:
        loading = ui_text(self.interface_language, "ocr_loading")
        self.ocr_status.setText(loading)
        self.ocr_text.setReadOnly(True)
        self.ocr_text.setPlainText(loading)

    def set_ocr_result(self, result: OcrResult) -> None:
        if result.text:
            self.ocr_status.setText(
                ui_text(
                    self.interface_language,
                    "ocr_result",
                    lines=result.line_count,
                    confidence=round(result.confidence * 100),
                )
            )
            self.ocr_text.setPlainText(result.text)
        else:
            empty = ui_text(self.interface_language, "ocr_empty")
            self.ocr_status.setText(empty)
            self.ocr_text.clear()
            self.ocr_text.setPlaceholderText(empty)
        self.ocr_text.setReadOnly(False)
        self.ocr_text.moveCursor(QTextCursor.MoveOperation.Start)

    def set_ocr_error(self, message: str) -> None:
        error = ui_text(self.interface_language, "ocr_failed", message=message)
        self.ocr_status.setText(error)
        self.ocr_text.clear()
        self.ocr_text.setPlaceholderText(ui_text(self.interface_language, "ocr_empty"))
        self.ocr_text.setReadOnly(False)

    def recognized_text(self) -> str:
        return self.ocr_text.toPlainText().strip()


class BubbleWidget(QFrame):
    explain_requested = Signal()
    full_translation_requested = Signal()
    article_requested = Signal()
    hover_entered = Signal(object)
    hover_left = Signal(object)

    def __init__(
        self,
        result: TranslationResult,
        has_source: bool,
        source_word_count: int = 0,
        interface_language: str = "zh",
    ) -> None:
        super().__init__()
        self.result = result
        self.has_source = has_source
        self.source_word_count = source_word_count
        self.interface_language = interface_language if interface_language in UI_TEXT else "zh"
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setStyleSheet(
            """
            QLabel { background: transparent; }
            """
        )
        quick_languages = quick_mode_languages(result.mode)
        quick_profile = quick_mode_profile(result.mode)
        paragraph_profile = multilingual_mode_profile(result.mode, "paragraph")
        full_profile = multilingual_pair_profile(result.mode, "full")
        english_result = bool(quick_languages and quick_languages[1] == "en")
        self.setMaximumWidth(
            560
            if result.mode == "full" or full_profile
            else (520 if result.mode == "paragraph" or paragraph_profile else (470 if english_result else 370))
        )

        titles = {
            "explain": (
                ui_text(self.interface_language, "title_explain"),
                ui_text(self.interface_language, "subtitle_explain"),
            ),
            "paragraph": (
                ui_text(self.interface_language, "title_paragraph"),
                ui_text(self.interface_language, "subtitle_paragraph"),
            ),
            "full": (
                ui_text(self.interface_language, "title_full"),
                ui_text(self.interface_language, "subtitle_full"),
            ),
            "article_offer": (
                ui_text(self.interface_language, "title_article_offer"),
                ui_text(self.interface_language, "subtitle_article_offer"),
            ),
            "system": (
                ui_text(self.interface_language, "title_system"),
                ui_text(self.interface_language, "subtitle_system"),
            ),
            "error": (
                ui_text(self.interface_language, "title_error"),
                ui_text(self.interface_language, "subtitle_error"),
            ),
        }
        title, subtitle = titles.get(result.mode, ("桌宠助手", ""))
        if quick_languages:
            title = (
                ui_text(self.interface_language, "title_quick")
                if result.mode == "quick"
                else localized_direction_label(result.mode, self.interface_language)
            )
            subtitle = ui_text(
                self.interface_language,
                "subtitle_english" if quick_languages[1] == "en" else "subtitle_quick",
            )
        elif paragraph_profile:
            title = ui_text(self.interface_language, "title_paragraph")
            subtitle = ui_text(self.interface_language, "subtitle_paragraph")
        elif full_profile:
            title = ui_text(self.interface_language, "title_full")
            subtitle = ui_text(self.interface_language, "subtitle_full")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(5)
        layout.addWidget(self._label(title, "#9294ff", 14, True))
        if subtitle:
            layout.addWidget(self._label(subtitle, "#8c93a8", 12))

        body = self._label(
            localized_result_labels(result.text, self.interface_language),
            "#d2d4dd",
            14,
        )
        body.setWordWrap(True)
        body.setMinimumWidth(
            420
            if result.mode == "full" or full_profile
            else (390 if result.mode == "paragraph" or paragraph_profile else (350 if english_result else 270))
        )
        layout.addSpacing(5)
        layout.addWidget(body)

        footer = ""
        if (
            quick_languages == ("en", "zh")
            and quick_profile
            and quick_profile[2] == "zh"
            and has_source
        ):
            footer = (
                ui_text(self.interface_language, "footer_compressed")
                if source_word_count >= 50
                else ui_text(self.interface_language, "footer_new_english")
            )
        elif (
            quick_languages == ("zh", "en")
            and quick_profile
            and quick_profile[2] == "en"
            and has_source
        ):
            footer = ui_text(self.interface_language, "footer_new_bilingual")
        elif quick_languages and has_source:
            footer = localized_profile_footer(result.mode, self.interface_language)
        elif result.mode == "full" or full_profile:
            footer = ui_text(self.interface_language, "footer_full_primary")
        elif result.mode == "error":
            footer = ui_text(self.interface_language, "footer_error")
        if quick_languages == ("en", "zh") and has_source:
            explain_button = QPushButton(ui_text(self.interface_language, "button_explain"))
            explain_button.setCursor(Qt.CursorShape.PointingHandCursor)
            explain_button.setStyleSheet(
                """
                QPushButton {
                    color: #f3f4ff;
                    background: rgba(146, 148, 255, 0.2);
                    border: 1px solid rgba(146, 148, 255, 0.42);
                    border-radius: 12px;
                    padding: 7px 12px;
                    font-size: 12px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background: rgba(146, 148, 255, 0.32);
                    border-color: rgba(146, 148, 255, 0.68);
                }
                QPushButton:pressed {
                    background: rgba(146, 148, 255, 0.46);
                }
                """
            )
            explain_button.clicked.connect(self.explain_requested.emit)
            layout.addSpacing(5)
            layout.addWidget(explain_button, alignment=Qt.AlignmentFlag.AlignRight)
        elif (
            result.mode == "paragraph"
            or paragraph_profile
        ) and has_source:
            full_button = QPushButton(ui_text(self.interface_language, "button_full"))
            full_button.setCursor(Qt.CursorShape.PointingHandCursor)
            full_button.setStyleSheet(
                """
                QPushButton {
                    color: #f3f4ff;
                    background: rgba(146, 148, 255, 0.2);
                    border: 1px solid rgba(146, 148, 255, 0.42);
                    border-radius: 12px;
                    padding: 7px 12px;
                    font-size: 12px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background: rgba(146, 148, 255, 0.32);
                    border-color: rgba(146, 148, 255, 0.68);
                }
                QPushButton:pressed {
                    background: rgba(146, 148, 255, 0.46);
                }
                """
            )
            full_button.clicked.connect(self.full_translation_requested.emit)
            layout.addSpacing(5)
            layout.addWidget(full_button, alignment=Qt.AlignmentFlag.AlignRight)
        elif result.mode == "article_offer":
            article_button = QPushButton(ui_text(self.interface_language, "button_article"))
            article_button.setCursor(Qt.CursorShape.PointingHandCursor)
            article_button.setStyleSheet(
                """
                QPushButton {
                    color: #f3f4ff;
                    background: rgba(146, 148, 255, 0.2);
                    border: 1px solid rgba(146, 148, 255, 0.42);
                    border-radius: 12px;
                    padding: 7px 12px;
                    font-size: 12px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background: rgba(146, 148, 255, 0.32);
                    border-color: rgba(146, 148, 255, 0.68);
                }
                QPushButton:pressed {
                    background: rgba(146, 148, 255, 0.46);
                }
                """
            )
            article_button.clicked.connect(self.article_requested.emit)
            layout.addSpacing(5)
            layout.addWidget(article_button, alignment=Qt.AlignmentFlag.AlignRight)
        if footer:
            label = self._label(footer, "#747b90", 11)
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignRight)
            layout.addSpacing(4)
            layout.addWidget(label)

    def paintEvent(self, event) -> None:
        # Paint the card explicitly. A top-level translucent Qt widget cannot
        # reliably depend on a stylesheet background on every macOS setup.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setBrush(QColor(27, 28, 39, 248))
        painter.setPen(QPen(QColor(139, 140, 252, 115), 1.25))
        painter.drawRoundedRect(card, 16, 16)
        super().paintEvent(event)

    def enterEvent(self, event) -> None:
        self.hover_entered.emit(self)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hover_left.emit(self)
        super().leaveEvent(event)

    @staticmethod
    def _label(text: str, color: str, size: int, bold: bool = False) -> QLabel:
        label = QLabel(text)
        font = QFont()
        font.setPointSize(size)
        font.setBold(bold)
        label.setFont(font)
        label.setStyleSheet(f"color: {color};")
        return label


class ArticlePanel(QWidget):
    closed = Signal()
    overview_requested = Signal()
    translation_requested = Signal()
    difficulty_requested = Signal()

    def __init__(
        self,
        source_text: str,
        unit_count: int,
        source_language: str = "en",
        target_language: str = "zh",
        interface_language: str = "zh",
        overview_only: bool = False,
    ) -> None:
        super().__init__()
        self.setObjectName("articlePanel")
        self.source_text = source_text
        self.word_count = unit_count
        self.source_language = source_language
        self.target_language = target_language
        self.interface_language = interface_language
        self.overview_only = overview_only
        self.setWindowTitle(article_text(interface_language, "window"))
        self.setWindowFlags(Qt.WindowType.Window)
        self.setMinimumSize(480, 420)
        self.resize(620, 650)

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 24)
        root.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(18)
        heading = QVBoxLayout()
        heading.setSpacing(4)
        title = QLabel(article_text(interface_language, "title"))
        title.setObjectName("articleTitle")
        paragraph_count = len(split_article_paragraphs(source_text))
        self.article_paragraph_count = max(1, paragraph_count)
        source_name = LANGUAGE_NAMES_UI[interface_language][source_language]
        meta_key = "meta_words" if source_language in ("en", "fr") else "meta_chars"
        meta = QLabel(
            article_text(
                interface_language,
                meta_key,
                count=unit_count,
                source=source_name,
                paragraphs=self.article_paragraph_count,
            )
        )
        meta.setObjectName("articleMeta")
        close_button = QPushButton(article_text(interface_language, "close"))
        close_button.setObjectName("articleCloseButton")
        close_button.clicked.connect(self.close)
        heading.addWidget(title)
        heading.addWidget(meta)
        header.addLayout(heading)
        header.addStretch(1)
        header.addWidget(close_button)
        root.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("articleTabs")
        self.tabs.setDocumentMode(False)
        self.tabs.tabBar().setDrawBase(False)

        overview_page = QWidget()
        overview_page.setObjectName("articleTabPage")
        overview_layout = QVBoxLayout(overview_page)
        overview_layout.setContentsMargins(0, 0, 0, 0)
        overview_layout.setSpacing(8)
        self.overview_text = self._page(article_text(interface_language, "preparing"))
        self.overview_retry_button = QPushButton(article_text(interface_language, "retry"))
        self.overview_retry_button.setObjectName("articleSecondaryButton")
        self.overview_retry_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.overview_retry_button.clicked.connect(self.overview_requested.emit)
        self.overview_retry_button.hide()
        overview_layout.addWidget(self.overview_text, 1)
        overview_layout.addWidget(
            self.overview_retry_button,
            alignment=Qt.AlignmentFlag.AlignRight,
        )
        self.tabs.addTab(overview_page, article_text(interface_language, "overview"))
        self.tabs.addTab(self._page(source_text), article_text(interface_language, "source"))
        if overview_only:
            scope_note = QLabel(article_text(interface_language, "overview_only"))
            scope_note.setWordWrap(True)
            scope_note.setObjectName("articleMeta")
            root.addWidget(self.tabs, 1)
            root.addWidget(scope_note)
            self._apply_system_theme()
            style_hints = QApplication.styleHints()
            style_hints.colorSchemeChanged.connect(self._theme_changed)
            return
        translation_page = QWidget()
        translation_page.setObjectName("articleTabPage")
        translation_layout = QVBoxLayout(translation_page)
        translation_layout.setContentsMargins(0, 0, 0, 0)
        translation_layout.setSpacing(8)
        self.translation_text = self._page(
            article_text(
                interface_language,
                "translation_idle",
                total=self.article_paragraph_count,
            )
        )
        self.translation_button = QPushButton(
            article_text(
                interface_language,
                "translation_start",
                total=self.article_paragraph_count,
            )
        )
        self.translation_button.setObjectName("articlePrimaryButton")
        self.translation_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.translation_button.clicked.connect(self.translation_requested.emit)
        translation_layout.addWidget(self.translation_text, 1)
        translation_layout.addWidget(
            self.translation_button,
            alignment=Qt.AlignmentFlag.AlignRight,
        )
        translation_hint = QLabel(article_text(interface_language, "full_primary_hint"))
        translation_hint.setWordWrap(True)
        translation_hint.setObjectName("articleMeta")
        translation_layout.addWidget(translation_hint)
        self.tabs.addTab(translation_page, article_text(interface_language, "translation"))
        difficulty_page = QWidget()
        difficulty_page.setObjectName("articleTabPage")
        difficulty_layout = QVBoxLayout(difficulty_page)
        difficulty_layout.setContentsMargins(0, 0, 0, 0)
        difficulty_layout.setSpacing(8)
        self.difficulty_text = self._page(
            article_text(interface_language, "difficulty_idle")
        )
        self.difficulty_button = QPushButton(
            article_text(interface_language, "difficulty_start")
        )
        self.difficulty_button.setObjectName("articlePrimaryButton")
        self.difficulty_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.difficulty_button.clicked.connect(self.difficulty_requested.emit)
        difficulty_layout.addWidget(self.difficulty_text, 1)
        difficulty_layout.addWidget(
            self.difficulty_button,
            alignment=Qt.AlignmentFlag.AlignRight,
        )
        self.tabs.addTab(difficulty_page, article_text(interface_language, "difficulty"))
        root.addWidget(self.tabs, 1)
        self._apply_system_theme()
        style_hints = QApplication.styleHints()
        style_hints.colorSchemeChanged.connect(self._theme_changed)

    def _theme_changed(self, _scheme) -> None:
        self._apply_system_theme()

    def _apply_system_theme(self, dark: bool | None = None) -> None:
        if dark is None:
            scheme = QApplication.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                dark = True
            elif scheme == Qt.ColorScheme.Light:
                dark = False
            else:
                dark = self.palette().window().color().lightness() < 128

        if dark:
            colors = {
                "window": "#15161f",
                "surface": "#202127",
                "soft": "#292a32",
                "text": "#d8dae4",
                "title": "#f2f3ff",
                "muted": "#858ca1",
                "border": "rgba(255, 255, 255, 0.09)",
                "accent": "#8587f8",
                "tab": "#9299ad",
                "tab_selected": "#f2f3ff",
                "tab_bg": "#2c2d55",
                "tab_hover": "#d6d8ff",
            }
        else:
            colors = {
                "window": "#f5f5f8",
                "surface": "#ffffff",
                "soft": "#f0f0f5",
                "text": "#2d2e38",
                "title": "#20212a",
                "muted": "#74798a",
                "border": "rgba(29, 29, 34, 0.09)",
                "accent": "#6668e8",
                "tab": "#6f7485",
                "tab_selected": "#5557c8",
                "tab_bg": "#ededff",
                "tab_hover": "#5659a6",
            }

        self.setStyleSheet(
            f"""
            QWidget#articlePanel {{
                background: {colors['window']};
                color: {colors['text']};
            }}
            QWidget#articleTabPage {{ background: transparent; }}
            QLabel#articleTitle {{
                color: {colors['title']};
                font-size: 28px;
                font-weight: 700;
            }}
            QLabel#articleMeta {{
                color: {colors['muted']};
                font-size: 12px;
            }}
            QTabWidget#articleTabs::pane {{
                border: 0;
                background: transparent;
                top: 10px;
            }}
            QTabWidget#articleTabs QTabBar {{ background: transparent; }}
            QTabBar::tab {{
                color: {colors['tab']};
                background: transparent;
                border: none;
                padding: 9px 17px;
                margin-right: 5px;
                font-size: 13px;
                font-weight: 550;
            }}
            QTabBar::tab:selected {{
                color: {colors['tab_selected']};
                background: {colors['tab_bg']};
                border-radius: 11px;
                font-weight: 650;
            }}
            QTabBar::tab:hover {{
                color: {colors['tab_hover']};
            }}
            QTextEdit {{
                color: {colors['text']};
                background: {colors['surface']};
                border: 1px solid {colors['border']};
                border-radius: 18px;
                padding: 24px 26px;
                font-size: 15px;
                selection-background-color: {colors['accent']};
            }}
            QPushButton {{
                min-height: 38px;
                color: {colors['text']};
                background: {colors['soft']};
                border: 0;
                border-radius: 11px;
                padding: 0 15px;
                font-size: 12px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background: {colors['tab_bg']};
            }}
            QPushButton#articlePrimaryButton {{
                color: #ffffff;
                background: {colors['accent']};
            }}
            QPushButton#articleCloseButton {{
                min-width: 58px;
            }}
            """
        )

    @staticmethod
    def _page(text: str) -> QTextEdit:
        page = QTextEdit()
        page.setReadOnly(True)
        page.setFrameStyle(QFrame.Shape.NoFrame)
        page.document().setDefaultStyleSheet(
            "body { margin: 0; line-height: 1.55; } "
            "h1, h2, h3 { margin-top: 10px; margin-bottom: 5px; } "
            "p { margin-top: 0; margin-bottom: 9px; } "
            "ol, ul { margin-top: 4px; margin-bottom: 8px; }"
        )
        page.setPlainText(text)
        return page

    def set_overview_loading(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.overview_text.setPlainText(article_text(self.interface_language, "loading"))
        self.overview_retry_button.hide()

    def set_overview_result(self, text: str) -> None:
        self.overview_text.setMarkdown(text)
        self.overview_text.moveCursor(QTextCursor.MoveOperation.Start)
        self.overview_retry_button.hide()

    def set_overview_error(self, message: str) -> None:
        self.overview_text.setPlainText(
            article_text(self.interface_language, "error", message=message)
        )
        self.overview_retry_button.show()

    def set_translation_loading(self, total: int) -> None:
        self.tabs.setCurrentIndex(2)
        self.translation_text.setPlainText(
            article_text(self.interface_language, "translation_loading", total=total)
        )
        self.translation_button.hide()

    def set_translation_progress(self, completed: int, total: int, text: str) -> None:
        self.translation_text.setPlainText(
            f"{article_text(self.interface_language, 'translation_progress', completed=completed, total=total)}\n\n{text}"
        )
        self.translation_text.moveCursor(QTextCursor.MoveOperation.Start)
        self.translation_button.hide()

    def set_translation_result(self, text: str, total: int) -> None:
        self.translation_text.setPlainText(
            f"{article_text(self.interface_language, 'translation_done', total=total)}\n\n{text}"
        )
        self.translation_text.moveCursor(QTextCursor.MoveOperation.Start)
        self.translation_button.hide()

    def set_translation_error(
        self,
        message: str,
        partial_text: str,
        completed: int,
        total: int,
    ) -> None:
        translated = f"\n\n{partial_text}" if partial_text else ""
        self.translation_text.setPlainText(
            article_text(
                self.interface_language,
                "translation_paused",
                next=completed + 1,
                total=total,
                message=message,
                partial=translated,
            )
        )
        self.translation_text.moveCursor(QTextCursor.MoveOperation.Start)
        self.translation_button.setText(
            article_text(self.interface_language, "translation_continue")
        )
        self.translation_button.show()

    def set_difficulty_loading(self) -> None:
        self.tabs.setCurrentIndex(3)
        self.difficulty_text.setPlainText(
            article_text(self.interface_language, "difficulty_loading")
        )
        self.difficulty_button.hide()

    def set_difficulty_result(self, text: str) -> None:
        self.difficulty_text.setMarkdown(text)
        self.difficulty_text.moveCursor(QTextCursor.MoveOperation.Start)
        self.difficulty_button.hide()

    def set_difficulty_error(self, message: str) -> None:
        self.difficulty_text.setPlainText(
            article_text(
                self.interface_language,
                "difficulty_error",
                message=message,
            )
        )
        self.difficulty_button.setText(
            article_text(self.interface_language, "difficulty_retry")
        )
        self.difficulty_button.show()

    def closeEvent(self, event) -> None:
        self.closed.emit()
        super().closeEvent(event)


class QtDeskPet(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        try:
            api_key = load_api_key()
        except MissingAPIKeyError:
            api_key = ""
            logging.info("qt_start_without_api_key clipboard_only_available=true")
        self.client = DeepSeekClient(api_key)
        self.bridge = TranslationBridge()
        self.bridge.succeeded.connect(self._translation_succeeded)
        self.bridge.failed.connect(self._translation_failed)
        self.article_bridge = ArticleOverviewBridge()
        self.article_bridge.succeeded.connect(self._article_overview_succeeded)
        self.article_bridge.failed.connect(self._article_overview_failed)
        self.article_translation_bridge = ArticleTranslationBridge()
        self.article_translation_bridge.progress.connect(self._article_translation_progress)
        self.article_translation_bridge.succeeded.connect(self._article_translation_succeeded)
        self.article_translation_bridge.failed.connect(self._article_translation_failed)
        self.article_difficulty_bridge = ArticleDifficultyBridge()
        self.article_difficulty_bridge.succeeded.connect(self._article_difficulty_succeeded)
        self.article_difficulty_bridge.failed.connect(self._article_difficulty_failed)
        self.ocr_backend = create_default_ocr_backend()
        self.ocr_bridge = OcrBridge()
        self.ocr_bridge.succeeded.connect(self._screenshot_ocr_succeeded)
        self.ocr_bridge.failed.connect(self._screenshot_ocr_failed)
        self.ocr_quick_translation_bridge = OcrQuickTranslationBridge()
        self.ocr_quick_translation_bridge.succeeded.connect(
            self._ocr_quick_translation_succeeded
        )
        self.ocr_quick_translation_bridge.failed.connect(
            self._ocr_quick_translation_failed
        )
        self.ocr_detail_translation_bridge = OcrDetailTranslationBridge()
        self.ocr_detail_translation_bridge.succeeded.connect(
            self._ocr_detail_translation_succeeded
        )
        self.ocr_detail_translation_bridge.failed.connect(
            self._ocr_detail_translation_failed
        )

        self.last_clipboard_text = ""
        self.suppressed_clipboard_text = ""
        self.clipboard_history = ClipboardHistoryStore(max_items=30)
        self.clipboard_history_dialog: ClipboardHistoryDialog | None = None
        self.current_text = ""
        self.current_source_language = ""
        self.current_target_language = ""
        self.current_support_language = ""
        self.current_word_count = 0
        self.current_article_text = ""
        self.current_article_word_count = 0
        self.current_article_source_language = ""
        self.current_article_target_language = ""
        self.current_article_support_language = ""
        self.current_article_overview_mode = "article_overview"
        self.current_article_translation_mode = "article_translation"
        self.current_article_difficulty_mode = "article_difficulty"
        self.current_profile_stale = False
        self.last_trigger_at = 0.0
        self.active_operations: set[tuple[str, str]] = set()
        self.pending_standard_translations: set[tuple[str, str]] = set()
        self.result_cache: dict[tuple[str, str], TranslationResult] = {}
        self.bubble: BubbleWidget | None = None
        self.article_panel: ArticlePanel | None = None
        self.screenshot_overlay: ScreenshotSelectionOverlay | None = None
        self.screenshot_preview: ScreenshotPreviewDialog | None = None
        self.ocr_quick_dialog: OcrQuickDialog | None = None
        self.ocr_detail_dialog: OcrDetailDialog | None = None
        self.current_ocr_quick_request: tuple[str, str] | None = None
        self.current_ocr_detail_request: tuple[str, str] | None = None
        self.current_ocr_pixmap = QPixmap()
        self.current_ocr_selection = QRect()
        self.latest_ocr_text = ""
        self.latest_ocr_route = ""
        self.latest_ocr_unit_count = 0
        self.latest_ocr_result: TranslationResult | None = None
        self.latest_ocr_error = ""
        self.latest_ocr_selection = QRect()
        self.latest_ocr_is_most_recent = False
        self.settings = QSettings("LanguagePet", "EnglishPet")
        stored_model = str(
            self.settings.value("translation_model", DEFAULT_MODEL)
        )
        self.translation_model = (
            stored_model if stored_model in AVAILABLE_MODELS else DEFAULT_MODEL
        )
        self.client.model = self.translation_model
        legacy_target = str(self.settings.value("preferred_target_language", "zh"))
        stored_primary = str(self.settings.value("primary_language", legacy_target))
        self.primary_language = stored_primary if stored_primary in SUPPORTED_LANGUAGES else "zh"
        default_secondary = "en" if self.primary_language != "en" else "zh"
        stored_secondary = str(self.settings.value("secondary_language", default_secondary))
        self.secondary_language = (
            stored_secondary
            if stored_secondary in SUPPORTED_LANGUAGES and stored_secondary != self.primary_language
            else default_secondary
        )
        stored_interface = str(self.settings.value("interface_language_mode", "follow"))
        self.interface_language_mode = (
            stored_interface
            if stored_interface in ("follow",) + SUPPORTED_LANGUAGES
            else "follow"
        )
        self.interface_language = effective_interface_language(
            self.interface_language_mode,
            self.primary_language,
        )
        self.auto_translate_enabled = setting_bool(
            self.settings.value("auto_translate_enabled", bool(api_key)),
            bool(api_key),
        )
        if not api_key:
            self.auto_translate_enabled = False
        self.clipboard_history_recording = setting_bool(
            self.settings.value("clipboard_history_recording", True),
            True,
        )
        self.bubble_timer = QTimer(self)
        self.bubble_timer.setSingleShot(True)
        self.bubble_timer.timeout.connect(self._dismiss_bubble)

        self.pet = PetWidget()
        self.pet.set_language_settings(
            self.primary_language,
            self.secondary_language,
            self.interface_language_mode,
        )
        self.pet.set_translation_model(self.translation_model)
        self.pet.set_auto_translate_enabled(self.auto_translate_enabled)
        self.pet.primary_language_changed.connect(self._set_primary_language)
        self.pet.secondary_language_changed.connect(self._set_secondary_language)
        self.pet.interface_language_mode_changed.connect(self._set_interface_language_mode)
        self.pet.translation_model_changed.connect(self._set_translation_model)
        self.pet.automatic_translation_changed.connect(
            self._set_auto_translate_enabled
        )
        self.pet.history_requested.connect(self._open_clipboard_history)
        self.pet.api_key_reconfigure_requested.connect(self._reconfigure_api_key)
        self.pet.screenshot_requested.connect(self._start_screenshot_selection)
        self.global_screenshot_hotkey = GlobalScreenshotHotkey(self)
        self.global_screenshot_hotkey.triggered.connect(self._start_screenshot_selection)
        if self.global_screenshot_hotkey.available:
            self.pet.screenshot_shortcut_label = self.global_screenshot_hotkey.label
        app.aboutToQuit.connect(self.global_screenshot_hotkey.close)
        self.global_history_hotkey = GlobalClipboardHistoryHotkey(self)
        self.global_history_hotkey.triggered.connect(self._toggle_clipboard_history)
        if self.global_history_hotkey.available:
            self.pet.history_shortcut_label = self.global_history_hotkey.label
        app.aboutToQuit.connect(self.global_history_hotkey.close)
        screen = app.primaryScreen().availableGeometry()
        self.pet.move(screen.right() - self.pet.width() - 24, screen.bottom() - self.pet.height() - 24)
        self.pet.double_clicked.connect(self._show_demo)
        self.pet.show()
        self.pet.raise_()

        self.clipboard = app.clipboard()
        self.native_pasteboard = NSPasteboard.generalPasteboard() if NSPasteboard else None
        if self.native_pasteboard is not None:
            self.last_pasteboard_change = int(self.native_pasteboard.changeCount())
            self.clipboard_timer = QTimer(self)
            self.clipboard_timer.timeout.connect(self._poll_native_clipboard)
            self.clipboard_timer.start(400)
            logging.info("qt_clipboard_backend native_pasteboard")
        else:
            self.clipboard.dataChanged.connect(self._on_clipboard_changed)
            logging.info("qt_clipboard_backend qt_data_changed")
        self._persist_language_settings()
        QTimer.singleShot(
            250,
            lambda: self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(
                        self.interface_language,
                        "startup"
                        if self.auto_translate_enabled
                        else "startup_auto_off",
                    ),
                )
            ),
        )
        logging.info("qt_desk_pet_start pid=%s", os.getpid())

    def _persist_language_settings(self) -> None:
        self.settings.setValue("primary_language", self.primary_language)
        self.settings.setValue("secondary_language", self.secondary_language)
        self.settings.setValue("interface_language_mode", self.interface_language_mode)
        self.settings.setValue("translation_model", self.translation_model)
        self.settings.setValue(
            "auto_translate_enabled",
            self.auto_translate_enabled,
        )
        self.settings.setValue(
            "clipboard_history_recording",
            self.clipboard_history_recording,
        )
        self.settings.sync()

    def _set_auto_translate_enabled(self, enabled: bool) -> None:
        requested = bool(enabled)
        if requested and not self.client.api_key and not self._reconfigure_api_key():
            self.auto_translate_enabled = False
            self.pet.set_auto_translate_enabled(False)
            self._persist_language_settings()
            self._refresh_clipboard_history_dialog()
            return
        self.auto_translate_enabled = requested
        self.pet.set_auto_translate_enabled(self.auto_translate_enabled)
        self._persist_language_settings()
        self._refresh_clipboard_history_dialog()
        self.pet.note_activity("auto_translate")
        logging.info(
            "qt_auto_translate_changed enabled=%s",
            self.auto_translate_enabled,
        )
        self._show_bubble(
            TranslationResult(
                "system",
                ui_text(
                    self.interface_language,
                    "auto_translate_on"
                    if self.auto_translate_enabled
                    else "auto_translate_off",
                ),
            )
        )

    def _open_clipboard_history(self) -> None:
        if (
            self.clipboard_history_dialog is None
            or self.clipboard_history_dialog.interface_language
            != self.interface_language
        ):
            if self.clipboard_history_dialog is not None:
                self.clipboard_history_dialog.close()
            dialog = ClipboardHistoryDialog(self.interface_language)
            dialog.copy_requested.connect(self._copy_clipboard_history_entry)
            dialog.translate_requested.connect(
                self._translate_clipboard_history_entry
            )
            dialog.delete_requested.connect(self._delete_clipboard_history_entry)
            dialog.clear_requested.connect(self._clear_clipboard_history)
            dialog.auto_translate_changed.connect(
                self._set_auto_translate_enabled
            )
            dialog.recording_changed.connect(
                self._set_clipboard_history_recording
            )
            self.clipboard_history_dialog = dialog
        self._refresh_clipboard_history_dialog()
        if NSApplication is not None:
            try:
                NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
                logging.info("qt_macos_foreground_activation reason=clipboard_history")
            except Exception:
                logging.exception("qt_macos_foreground_activation_failed")
        self.pet.show()
        self.pet.raise_()
        self.clipboard_history_dialog.show()
        self.clipboard_history_dialog.raise_()
        self.clipboard_history_dialog.activateWindow()
        self.pet.note_activity("clipboard_history")
        logging.info("qt_clipboard_history_opened activation=one_shot topmost=false")

    def _toggle_clipboard_history(self) -> None:
        if (
            self.clipboard_history_dialog is not None
            and self.clipboard_history_dialog.isVisible()
        ):
            self.clipboard_history_dialog.hide()
            logging.info("qt_clipboard_history_hidden shortcut_toggle=true")
            return
        self._open_clipboard_history()

    def _refresh_clipboard_history_dialog(self) -> None:
        if self.clipboard_history_dialog is None:
            return
        self.clipboard_history_dialog.set_switches(
            self.auto_translate_enabled,
            self.clipboard_history_recording,
        )
        self.clipboard_history_dialog.set_entries(self.clipboard_history.entries)

    def _set_clipboard_history_recording(self, enabled: bool) -> None:
        self.clipboard_history_recording = bool(enabled)
        self._persist_language_settings()
        self._refresh_clipboard_history_dialog()
        logging.info(
            "qt_clipboard_history_recording_changed enabled=%s",
            self.clipboard_history_recording,
        )

    def _record_clipboard_history(self, candidate: str) -> None:
        if not self.clipboard_history_recording:
            return
        if len(candidate) > ARTICLE_INPUT_MAX_CHARS:
            logging.info(
                "qt_clipboard_history_ignored reason=too_large chars=%s",
                len(candidate),
            )
            return
        local_only = is_probable_file_path_clipboard(
            candidate
        ) or is_probable_url_clipboard(candidate)
        if local_only:
            language = "unknown"
        else:
            if is_probable_sensitive_or_non_language_clipboard(candidate):
                logging.info(
                    "qt_clipboard_history_ignored reason=sensitive_or_machine chars=%s",
                    len(candidate),
                )
                return
            language = detect_text_language(candidate)
            if language == "unknown":
                return
        entry = self.clipboard_history.add(
            candidate,
            language,
            local_only=local_only,
        )
        if entry is None:
            return
        logging.info(
            "qt_clipboard_history_recorded id=%s chars=%s local_only=%s count=%s",
            entry.entry_id,
            len(entry.text),
            entry.local_only,
            len(self.clipboard_history.entries),
        )
        self._refresh_clipboard_history_dialog()

    def _save_ocr_copy_result(
        self,
        text: str,
        *,
        confidence: float,
    ) -> ClipboardHistoryEntry | None:
        candidate = normalize_ocr_list_spacing(text.strip())
        if not candidate:
            return None

        self.suppressed_clipboard_text = candidate
        self.last_clipboard_text = candidate
        self.clipboard.setText(candidate)
        self.latest_ocr_is_most_recent = False

        if not self.clipboard_history_recording:
            logging.info(
                "qt_ocr_copy_saved history=false reason=recording_paused chars=%s confidence=%.3f",
                len(candidate),
                confidence,
            )
            self._show_bubble(
                TranslationResult(
                    "system",
                    history_text(self.interface_language, "ocr_copied_paused"),
                )
            )
            return None
        if len(candidate) > ARTICLE_INPUT_MAX_CHARS:
            logging.info(
                "qt_ocr_copy_saved history=false reason=too_large chars=%s confidence=%.3f",
                len(candidate),
                confidence,
            )
            self._show_bubble(
                TranslationResult(
                    "system",
                    history_text(self.interface_language, "ocr_copied_too_large"),
                )
            )
            return None

        local_only = bool(
            is_probable_file_path_clipboard(candidate)
            or is_probable_url_clipboard(candidate)
            or is_probable_sensitive_or_non_language_clipboard(candidate)
        )
        language = "unknown" if local_only else detect_text_language(candidate)
        if language == "unknown":
            local_only = True
        entry = self.clipboard_history.add(
            candidate,
            language,
            local_only=local_only,
            source_kind="ocr",
        )
        if entry is None:
            return None
        logging.info(
            "qt_ocr_copy_saved history=true history_window_opened=false id=%s chars=%s language=%s local_only=%s confidence=%.3f count=%s",
            entry.entry_id,
            len(entry.text),
            entry.language,
            entry.local_only,
            confidence,
            len(self.clipboard_history.entries),
        )
        self._refresh_clipboard_history_dialog()
        if self.clipboard_history_dialog is not None:
            self.clipboard_history_dialog.select_entry(entry.entry_id)
        return entry

    def _copy_clipboard_history_entry(self, entry_id: int) -> None:
        entry = self.clipboard_history.get(entry_id)
        if entry is None:
            return
        self.suppressed_clipboard_text = entry.text
        self.clipboard.setText(entry.text)
        logging.info(
            "qt_clipboard_history_copied id=%s chars=%s",
            entry.entry_id,
            len(entry.text),
        )
        self._show_bubble(
            TranslationResult(
                "system",
                history_text(self.interface_language, "copied"),
            )
        )

    def _translate_clipboard_history_entry(self, entry_id: int) -> None:
        entry = self.clipboard_history.get(entry_id)
        if entry is None:
            return
        if entry.local_only:
            self._show_bubble(
                TranslationResult(
                    "system",
                    history_text(self.interface_language, "local_blocked"),
                )
            )
            return
        self._handle_clipboard_text(
            entry.text,
            force_translation=True,
            record_history=False,
        )

    def _delete_clipboard_history_entry(self, entry_id: int) -> None:
        if self.clipboard_history.delete(entry_id):
            logging.info("qt_clipboard_history_deleted id=%s", entry_id)
            self._refresh_clipboard_history_dialog()

    def _clear_clipboard_history(self) -> None:
        count = len(self.clipboard_history.entries)
        self.clipboard_history.clear()
        logging.info("qt_clipboard_history_cleared count=%s", count)
        self._refresh_clipboard_history_dialog()

    def _reconfigure_api_key(self) -> bool:
        api_key, accepted = QInputDialog.getText(
            self.pet,
            ui_text(self.interface_language, "api_key_title"),
            ui_text(self.interface_language, "api_key_prompt"),
            QLineEdit.Password,
        )
        if not accepted:
            return False

        cleaned = api_key.strip()
        if not cleaned:
            QMessageBox.warning(
                self.pet,
                ui_text(self.interface_language, "api_key_title"),
                ui_text(self.interface_language, "api_key_empty"),
            )
            return False

        try:
            save_api_key(cleaned)
        except Exception:
            logging.exception("qt_api_key_reconfigure_save_failed")
            QMessageBox.critical(
                self.pet,
                ui_text(self.interface_language, "api_key_title"),
                ui_text(self.interface_language, "api_key_failure"),
            )
            return False

        self.client.api_key = cleaned
        logging.info("qt_api_key_reconfigured")
        QMessageBox.information(
            self.pet,
            ui_text(self.interface_language, "api_key_title"),
            ui_text(self.interface_language, "api_key_success"),
        )
        return True

    def _translation_api_ready(self) -> bool:
        client = getattr(self, "client", None)
        if client is None or client.api_key:
            return True
        return bool(self._reconfigure_api_key())

    @staticmethod
    def _united_screen_geometry(screen_rects: list[QRect]) -> QRect:
        if not screen_rects:
            return QRect(0, 0, 1, 1)
        united = QRect(screen_rects[0])
        for rect in screen_rects[1:]:
            united = united.united(rect)
        return united

    def _start_screenshot_selection(self) -> None:
        self.pet.note_activity("screenshot_select")
        self.bubble_timer.stop()
        self._dismiss_bubble()
        if self.ocr_quick_dialog is not None:
            self.ocr_quick_dialog.close()
            self.ocr_quick_dialog = None
            self.current_ocr_quick_request = None
        if self.ocr_detail_dialog is not None:
            self.ocr_detail_dialog.close()
            self.ocr_detail_dialog = None
            self.current_ocr_detail_request = None
        if self.screenshot_preview is not None:
            self.screenshot_preview.close()
            self.screenshot_preview = None
        self._clear_ocr_context()
        if self.screenshot_overlay is not None:
            self.screenshot_overlay.raise_()
            self.screenshot_overlay.activateWindow()
            return

        screen_rects = [QRect(screen.geometry()) for screen in self.app.screens()]
        virtual_geometry = self._united_screen_geometry(screen_rects)
        overlay = ScreenshotSelectionOverlay(
            virtual_geometry,
            screen_rects,
            ui_text(self.interface_language, "screenshot_hint"),
        )
        self.screenshot_overlay = overlay
        overlay.selection_completed.connect(self._screenshot_selection_completed)
        overlay.selection_cancelled.connect(self._screenshot_selection_cancelled)
        overlay.destroyed.connect(
            lambda _obj=None, current=overlay: self._clear_screenshot_overlay(current)
        )
        overlay.show()
        overlay.raise_()
        logging.info("qt_screenshot_selection_started screens=%s", len(screen_rects))

    def _clear_screenshot_overlay(self, overlay: ScreenshotSelectionOverlay) -> None:
        if self.screenshot_overlay is overlay:
            self.screenshot_overlay = None

    def _screenshot_selection_cancelled(self) -> None:
        logging.info("qt_screenshot_selection_cancelled")
        self.screenshot_overlay = None
        self.pet.set_state("idle")

    def _screenshot_selection_completed(self, selection) -> None:
        self.screenshot_overlay = None
        if not isinstance(selection, QRect) or selection.isEmpty():
            self.pet.set_state("idle")
            return
        selected_rect = QRect(selection)
        logging.info(
            "qt_screenshot_selection_completed width=%s height=%s",
            selected_rect.width(),
            selected_rect.height(),
        )
        self.pet.set_state("loading")
        self.pet.hide()
        QTimer.singleShot(
            180,
            lambda rect=selected_rect: self._capture_screenshot_preview(rect),
        )

    def _capture_screenshot_preview(self, selection: QRect) -> None:
        screen = self.app.screenAt(selection.center()) or self.app.primaryScreen()
        pixmap = QPixmap()
        try:
            if screen is not None:
                screen_geometry = screen.geometry()
                local_selection = QRect(selection).translated(-screen_geometry.topLeft())
                local_selection = local_selection.intersected(
                    QRect(QPoint(0, 0), screen_geometry.size())
                )
                if not local_selection.isEmpty():
                    pixmap = screen.grabWindow(
                        0,
                        local_selection.x(),
                        local_selection.y(),
                        local_selection.width(),
                        local_selection.height(),
                    )
        except Exception:
            logging.exception("qt_screenshot_capture_failed")
        finally:
            self.pet.show()
            self.pet.raise_()

        if pixmap.isNull():
            self.pet.set_state("idle")
            logging.warning("qt_screenshot_capture_empty")
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(self.interface_language, "screenshot_capture_error"),
                )
            )
            return

        preview = ScreenshotPreviewDialog(
            pixmap,
            selection.size(),
            self.interface_language,
        )
        preview.selection_rect = QRect(selection)
        self.screenshot_preview = preview
        self.current_ocr_pixmap = QPixmap(pixmap)
        self.current_ocr_selection = QRect(selection)
        preview.retry_requested.connect(self._retry_screenshot_selection)
        preview.article_requested.connect(
            lambda text, current=preview: self._ocr_workspace_article_requested(
                current,
                text,
            )
        )
        preview.finished.connect(
            lambda _result, current=preview: self._clear_screenshot_preview(current)
        )
        self._start_screenshot_ocr(preview, pixmap)
        logging.info(
            "qt_screenshot_ocr_pending width=%s height=%s",
            selection.width(),
            selection.height(),
        )

    @staticmethod
    def _pixmap_png_bytes(pixmap: QPixmap) -> bytes:
        data = QByteArray()
        buffer = QBuffer(data)
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
            return b""
        try:
            if not pixmap.save(buffer, "PNG"):
                return b""
        finally:
            buffer.close()
        return bytes(data)

    def _start_screenshot_ocr(
        self,
        preview: ScreenshotPreviewDialog,
        pixmap: QPixmap,
    ) -> None:
        preview.set_ocr_loading()
        png_bytes = self._pixmap_png_bytes(pixmap)
        if not png_bytes:
            preview.set_ocr_error("The screenshot could not be encoded for local OCR.")
            return
        languages = [self.primary_language, self.secondary_language]
        languages.extend(
            language for language in SUPPORTED_LANGUAGES if language not in languages
        )
        logging.info(
            "qt_screenshot_ocr_started backend=%s bytes=%s",
            self.ocr_backend.name,
            len(png_bytes),
        )

        def worker() -> None:
            try:
                result = self.ocr_backend.recognize_png(png_bytes, languages)
                self.ocr_bridge.succeeded.emit(preview, result)
            except Exception as exc:
                logging.exception("qt_screenshot_ocr_failed backend=%s", self.ocr_backend.name)
                self.ocr_bridge.failed.emit(preview, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _screenshot_ocr_succeeded(
        self,
        preview: ScreenshotPreviewDialog,
        result: OcrResult,
    ) -> None:
        if self.screenshot_preview is not preview:
            logging.info("qt_screenshot_ocr_stale_result_ignored")
            return
        if not self.auto_translate_enabled:
            recognized = result.text.strip()
            logging.info(
                "qt_screenshot_ocr_copy_only backend=%s chars=%s lines=%s confidence=%.3f",
                result.backend,
                len(recognized),
                result.line_count,
                result.confidence,
            )
            if recognized:
                self.pet.play_success()
                self._save_ocr_copy_result(
                    recognized,
                    confidence=result.confidence,
                )
            else:
                self.pet.set_state("error")
                self._show_bubble(
                    TranslationResult(
                        "system",
                        ui_text(self.interface_language, "ocr_empty"),
                    )
                )
            if self.screenshot_preview is preview:
                self.screenshot_preview = None
            preview.close()
            preview.deleteLater()
            self._clear_ocr_context()
            return
        preview.set_ocr_result(result)
        route, source_language, unit_count = classify_ocr_route(result.text)
        workspace_kind = (
            ocr_workspace_kind(result.text)
            if route == "workspace"
            else ""
        )
        history_route = "risk" if workspace_kind == "risk" else route
        self._remember_latest_ocr_recognition(
            result.text,
            history_route,
            unit_count,
        )
        logging.info(
            "qt_screenshot_ocr_success backend=%s chars=%s lines=%s confidence=%.3f route=%s language=%s units=%s",
            result.backend,
            len(result.text),
            result.line_count,
            result.confidence,
            route,
            source_language,
            unit_count,
        )
        self.pet.play_success()
        if route == "workspace":
            preview.configure_workspace(workspace_kind)
            logging.info(
                "qt_screenshot_workspace_classified kind=%s chars=%s language=%s units=%s api_allowed=%s",
                workspace_kind,
                len(result.text),
                source_language,
                unit_count,
                workspace_kind == "article",
            )
            self._show_screenshot_preview(preview)
            return

        if self.screenshot_preview is preview:
            self.screenshot_preview = None
        if route == "quick":
            self._open_ocr_quick(result.text, unit_count)
        else:
            self._open_ocr_detail(result.text, unit_count)
        # Keep the captured image context alive while the routed window opens.
        # The hidden review dialog's finished handler only clears that context
        # when no quick/detail window exists.
        preview.close()
        preview.deleteLater()

    def _screenshot_ocr_failed(
        self,
        preview: ScreenshotPreviewDialog,
        message: str,
    ) -> None:
        if self.screenshot_preview is not preview:
            logging.info("qt_screenshot_ocr_stale_error_ignored")
            return
        if not self.auto_translate_enabled:
            logging.info("qt_screenshot_ocr_copy_only_failed message=%s", message)
            self.pet.set_state("error")
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(
                        self.interface_language,
                        "ocr_failed",
                        message=message,
                    ),
                )
            )
            if self.screenshot_preview is preview:
                self.screenshot_preview = None
            preview.close()
            preview.deleteLater()
            self._clear_ocr_context()
            return
        preview.set_ocr_error(message)
        self.pet.set_state("error")
        self._show_screenshot_preview(preview)

    def _show_screenshot_preview(self, preview: ScreenshotPreviewDialog) -> None:
        preview.show()
        self._position_ocr_dialog(preview, self.current_ocr_selection)
        preview.raise_()
        preview.activateWindow()
        logging.info(
            "qt_screenshot_workspace_shown kind=%s",
            preview.workspace_kind,
        )

    def _position_ocr_dialog(self, dialog: QWidget, selection: QRect) -> None:
        screen = self.app.screenAt(selection.center()) or self.app.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()
        dialog.adjustSize()
        width = max(dialog.width(), dialog.sizeHint().width())
        height = max(dialog.height(), dialog.sizeHint().height())
        gap = 14
        x = selection.right() + gap
        if x + width > available.right():
            x = selection.left() - width - gap
        if x < available.left():
            x = available.right() - width
        y = selection.bottom() + gap
        if y + height > available.bottom():
            y = selection.top() - height - gap
        x = min(max(x, available.left()), max(available.left(), available.right() - width))
        y = min(max(y, available.top()), max(available.top(), available.bottom() - height))
        dialog.move(x, y)

    def _open_ocr_quick(
        self,
        text: str,
        unit_count: int,
        restored_result: TranslationResult | None = None,
        restored_error: str = "",
    ) -> None:
        previous = self.ocr_quick_dialog
        dialog = OcrQuickDialog(text, unit_count, self.interface_language)
        self.ocr_quick_dialog = dialog
        dialog.detail_requested.connect(
            lambda source, current=dialog: self._ocr_quick_detail_requested(current, source)
        )
        dialog.text_saved.connect(
            lambda source, current=dialog: self._ocr_quick_text_saved(current, source)
        )
        dialog.retry_requested.connect(self._retry_screenshot_selection)
        dialog.translation_retry_requested.connect(
            lambda source, current=dialog: self._retry_ocr_quick_translation(
                current,
                source,
            )
        )
        dialog.content_size_changed.connect(
            lambda current=dialog: self._reposition_ocr_quick(current)
        )
        dialog.finished.connect(
            lambda _result, current=dialog: self._clear_ocr_quick_dialog(current)
        )
        if previous is not None:
            previous.close()
        dialog.show()
        self._position_ocr_dialog(dialog, self.current_ocr_selection)
        dialog.raise_()
        logging.info("qt_ocr_quick_window_shown units=%s", unit_count)
        if restored_result is not None:
            dialog.set_translation_result(restored_result.text)
        elif restored_error:
            dialog.set_translation_error(restored_error)
        else:
            self._start_ocr_quick_translation(dialog, text)

    def _reposition_ocr_quick(self, dialog: OcrQuickDialog) -> None:
        if self.ocr_quick_dialog is dialog and dialog.isVisible():
            self._position_ocr_dialog(dialog, self.current_ocr_selection)

    def _start_ocr_quick_translation(
        self,
        dialog: OcrQuickDialog,
        text: str,
    ) -> None:
        if self.ocr_quick_dialog is not dialog:
            return
        if not QtDeskPet._translation_api_ready(self):
            return
        route, source_language, _unit_count = classify_ocr_route(text)
        if route != "quick":
            return
        target_language = choose_target_language(
            source_language,
            self.primary_language,
            self.secondary_language,
        )
        support_language = choose_support_language(
            source_language,
            self.primary_language,
            self.secondary_language,
            target_language,
        )
        mode = translation_mode_for(
            source_language,
            target_language,
            support_language,
        )
        request_key = (mode, text)
        self.current_ocr_quick_request = request_key
        cached_result = self.result_cache.get(request_key)
        if cached_result is not None:
            logging.info("qt_ocr_quick_cache_hit mode=%s chars=%s", mode, len(text))
            self._show_cached_success()
            dialog.set_translation_result(cached_result.text)
            self._remember_latest_ocr_translation(
                text,
                "quick",
                cached_result,
            )
            return

        dialog.set_translation_loading()
        if not self._begin_operation(mode, text):
            logging.info("qt_ocr_quick_joined_active mode=%s chars=%s", mode, len(text))
            return
        logging.info(
            "qt_ocr_quick_translation_requested mode=%s model=%s chars=%s",
            mode,
            self.client.model,
            len(text),
        )
        threading.Thread(
            target=self._perform_ocr_quick_translation,
            args=(mode, text),
            daemon=True,
        ).start()

    def _perform_ocr_quick_translation(self, mode: str, source_text: str) -> None:
        try:
            result = self.client.translate(source_text, mode)
            if result.cacheable:
                self.result_cache[(mode, source_text)] = result
            else:
                logging.warning(
                    "qt_ocr_quick_result_not_cached mode=%s chars=%s",
                    mode,
                    len(source_text),
                )
            self.ocr_quick_translation_bridge.succeeded.emit(
                mode,
                source_text,
                result,
            )
        except Exception as exc:
            logging.exception("qt_ocr_quick_translation_failed mode=%s", mode)
            self.ocr_quick_translation_bridge.failed.emit(
                mode,
                source_text,
                self._friendly_error_text(exc),
            )

    def _ocr_quick_translation_succeeded(
        self,
        mode: str,
        source_text: str,
        result: TranslationResult,
    ) -> None:
        if not self._finish_operation(mode, source_text, "success"):
            return
        request_key = (mode, source_text)
        if (
            self.current_ocr_quick_request == request_key
            and self.ocr_quick_dialog is not None
        ):
            self.ocr_quick_dialog.set_translation_result(result.text)
        self._remember_latest_ocr_translation(
            source_text,
            "quick",
            result,
        )
        if (
            self.current_ocr_detail_request == request_key
            and self.ocr_detail_dialog is not None
        ):
            self.ocr_detail_dialog.set_translation_result(result.text)
        if request_key in self.pending_standard_translations:
            self.pending_standard_translations.discard(request_key)
            self._show_bubble(result)
            self._notify_result(result)
        logging.info(
            "qt_ocr_quick_translation_success mode=%s chars=%s",
            mode,
            len(result.text),
        )

    def _ocr_quick_translation_failed(
        self,
        mode: str,
        source_text: str,
        message: str,
    ) -> None:
        if not self._finish_operation(mode, source_text, "error"):
            return
        request_key = (mode, source_text)
        if (
            self.current_ocr_quick_request == request_key
            and self.ocr_quick_dialog is not None
        ):
            self.ocr_quick_dialog.set_translation_error(message)
        self._remember_latest_ocr_error(source_text, "quick", message)
        if (
            self.current_ocr_detail_request == request_key
            and self.ocr_detail_dialog is not None
        ):
            self.ocr_detail_dialog.set_translation_error(message)
        if request_key in self.pending_standard_translations:
            self.pending_standard_translations.discard(request_key)
            self._show_bubble(TranslationResult("error", message))
        QTimer.singleShot(5000, self._restore_pet_after_error)

    def _retry_ocr_quick_translation(
        self,
        dialog: OcrQuickDialog,
        source_text: str,
    ) -> None:
        if self.ocr_quick_dialog is dialog:
            self._start_ocr_quick_translation(dialog, source_text)

    def _open_ocr_detail(
        self,
        text: str,
        unit_count: int,
        restored_result: TranslationResult | None = None,
        restored_error: str = "",
    ) -> None:
        if self.ocr_detail_dialog is not None:
            self.ocr_detail_dialog.close()
        self.current_ocr_detail_request = None
        dialog = OcrDetailDialog(text, unit_count, self.interface_language)
        self.ocr_detail_dialog = dialog
        dialog.retry_requested.connect(self._retry_screenshot_selection)
        dialog.translation_requested.connect(
            lambda source, current=dialog: self._start_ocr_detail_translation(
                current,
                source,
            )
        )
        dialog.translation_retry_requested.connect(
            lambda source, current=dialog: self._start_ocr_detail_translation(
                current,
                source,
            )
        )
        dialog.finished.connect(
            lambda _result, current=dialog: self._clear_ocr_detail_dialog(current)
        )
        dialog.show()
        self._position_ocr_dialog(dialog, self.current_ocr_selection)
        dialog.raise_()
        dialog.activateWindow()
        if restored_result is not None:
            dialog.set_translation_result(restored_result.text)
        elif restored_error:
            dialog.set_translation_error(restored_error)
        if self.ocr_quick_dialog is not None:
            quick = self.ocr_quick_dialog
            self.ocr_quick_dialog = None
            self.current_ocr_quick_request = None
            quick.close()
        logging.info("qt_ocr_detail_window_shown units=%s", unit_count)

    def _start_ocr_detail_translation(
        self,
        dialog: OcrDetailDialog,
        text: str,
    ) -> None:
        if self.ocr_detail_dialog is not dialog:
            return
        if not QtDeskPet._translation_api_ready(self):
            return
        route, source_language, unit_count = classify_ocr_route(text)
        self._remember_latest_ocr_recognition(text, route, unit_count)
        if route == "workspace":
            logging.info(
                "qt_ocr_detail_review_rerouted route=workspace units=%s",
                unit_count,
            )
            self._open_ocr_workspace_for_text(text)
            if self.ocr_detail_dialog is dialog:
                dialog.set_translation_error(
                    ui_text(self.interface_language, "error_generic")
                )
            return

        target_language = choose_target_language(
            source_language,
            self.primary_language,
            self.secondary_language,
        )
        support_language = choose_support_language(
            source_language,
            self.primary_language,
            self.secondary_language,
            target_language,
        )
        mode = (
            f"paragraph_{source_language}_{target_language}"
            f"_aux_{support_language}"
        )
        request_key = (mode, text)
        self.current_ocr_detail_request = request_key
        cached_result = self.result_cache.get(request_key)
        if cached_result is not None:
            logging.info("qt_ocr_detail_cache_hit mode=%s chars=%s", mode, len(text))
            self._show_cached_success()
            dialog.set_translation_result(cached_result.text)
            self._remember_latest_ocr_translation(
                text,
                "detail",
                cached_result,
            )
            return

        dialog.set_translation_loading()
        if not self._begin_operation(mode, text):
            logging.info("qt_ocr_detail_joined_active mode=%s chars=%s", mode, len(text))
            return
        logging.info(
            "qt_ocr_detail_translation_requested mode=%s model=%s chars=%s units=%s",
            mode,
            self.client.model,
            len(text),
            unit_count,
        )
        threading.Thread(
            target=self._perform_ocr_detail_translation,
            args=(mode, text),
            daemon=True,
        ).start()

    def _perform_ocr_detail_translation(self, mode: str, source_text: str) -> None:
        try:
            result = self.client.translate(source_text, mode)
            if result.cacheable:
                self.result_cache[(mode, source_text)] = result
            else:
                logging.warning(
                    "qt_ocr_detail_result_not_cached mode=%s chars=%s",
                    mode,
                    len(source_text),
                )
            self.ocr_detail_translation_bridge.succeeded.emit(
                mode,
                source_text,
                result,
            )
        except Exception as exc:
            logging.exception("qt_ocr_detail_translation_failed mode=%s", mode)
            self.ocr_detail_translation_bridge.failed.emit(
                mode,
                source_text,
                self._friendly_error_text(exc),
            )

    def _ocr_detail_translation_succeeded(
        self,
        mode: str,
        source_text: str,
        result: TranslationResult,
    ) -> None:
        if not self._finish_operation(mode, source_text, "success"):
            return
        request_key = (mode, source_text)
        if (
            self.current_ocr_detail_request == request_key
            and self.ocr_detail_dialog is not None
        ):
            self.ocr_detail_dialog.set_translation_result(result.text)
        self._remember_latest_ocr_translation(
            source_text,
            "detail",
            result,
        )
        if request_key in self.pending_standard_translations:
            self.pending_standard_translations.discard(request_key)
            self._show_bubble(result)
            self._notify_result(result)
        logging.info(
            "qt_ocr_detail_translation_success mode=%s chars=%s",
            mode,
            len(result.text),
        )

    def _ocr_detail_translation_failed(
        self,
        mode: str,
        source_text: str,
        message: str,
    ) -> None:
        if not self._finish_operation(mode, source_text, "error"):
            return
        request_key = (mode, source_text)
        if (
            self.current_ocr_detail_request == request_key
            and self.ocr_detail_dialog is not None
        ):
            self.ocr_detail_dialog.set_translation_error(message)
        self._remember_latest_ocr_error(source_text, "detail", message)
        if request_key in self.pending_standard_translations:
            self.pending_standard_translations.discard(request_key)
            self._show_bubble(TranslationResult("error", message))
        QTimer.singleShot(5000, self._restore_pet_after_error)

    def _ocr_quick_detail_requested(
        self,
        dialog: OcrQuickDialog,
        text: str,
    ) -> None:
        if self.ocr_quick_dialog is not dialog:
            return
        source_language = detect_text_language(text)
        unit_count = (
            count_source_units(text, source_language)
            if source_language in SUPPORTED_LANGUAGES
            else 0
        )
        self._remember_latest_ocr_recognition(text, "detail", unit_count)
        self._open_ocr_detail(text, unit_count)

    def _ocr_quick_text_saved(
        self,
        dialog: OcrQuickDialog,
        text: str,
    ) -> None:
        if self.ocr_quick_dialog is not dialog:
            return
        route, _language, unit_count = classify_ocr_route(text)
        self._remember_latest_ocr_recognition(text, route, unit_count)
        logging.info("qt_ocr_review_rerouted route=%s units=%s", route, unit_count)
        if route == "detail":
            self._open_ocr_detail(text, unit_count)
        elif route == "workspace":
            self._open_ocr_workspace_for_text(text)
        else:
            self._open_ocr_quick(text, unit_count)

    def _open_ocr_workspace_for_text(self, text: str) -> None:
        if self.current_ocr_pixmap.isNull():
            return
        preview = ScreenshotPreviewDialog(
            self.current_ocr_pixmap,
            self.current_ocr_selection.size(),
            self.interface_language,
        )
        preview.selection_rect = QRect(self.current_ocr_selection)
        line_count = len([line for line in text.splitlines() if line.strip()])
        preview.set_ocr_result(
            OcrResult(
                text=text,
                confidence=0.0,
                line_count=line_count,
                backend="manual-review",
            )
        )
        preview.configure_workspace(ocr_workspace_kind(text))
        preview.retry_requested.connect(self._retry_screenshot_selection)
        preview.article_requested.connect(
            lambda source, current=preview: self._ocr_workspace_article_requested(
                current,
                source,
            )
        )
        preview.finished.connect(
            lambda _result, current=preview: self._clear_screenshot_preview(current)
        )
        self.screenshot_preview = preview
        if self.ocr_quick_dialog is not None:
            quick = self.ocr_quick_dialog
            self.ocr_quick_dialog = None
            self.current_ocr_quick_request = None
            quick.close()
        if self.ocr_detail_dialog is not None:
            detail = self.ocr_detail_dialog
            self.ocr_detail_dialog = None
            self.current_ocr_detail_request = None
            detail.close()
        self._show_screenshot_preview(preview)

    def _prepare_article_context(self, source_text: str, source_language: str) -> None:
        target_language = choose_target_language(
            source_language,
            self.primary_language,
            self.secondary_language,
        )
        support_language = choose_support_language(
            source_language,
            self.primary_language,
            self.secondary_language,
            target_language,
        )
        if self.article_panel is not None:
            self.article_panel.close()
        self.current_text = ""
        self.current_word_count = 0
        self.current_source_language = source_language
        self.current_target_language = target_language
        self.current_support_language = support_language
        self.current_article_text = source_text[:ARTICLE_INPUT_MAX_CHARS]
        self.current_article_word_count = count_source_units(
            self.current_article_text,
            source_language,
        )
        self.current_article_source_language = source_language
        self.current_article_target_language = target_language
        self.current_article_support_language = support_language
        self.current_article_overview_mode = (
            f"article_overview_{source_language}_{target_language}_aux_{support_language}"
        )
        self.current_article_translation_mode = (
            f"article_translation_{source_language}_{target_language}"
        )
        self.current_article_difficulty_mode = (
            f"article_difficulty_{source_language}_{target_language}_aux_{support_language}"
        )
        self.current_profile_stale = False

    def _ocr_workspace_article_requested(
        self,
        preview: ScreenshotPreviewDialog,
        text: str,
    ) -> None:
        if self.screenshot_preview is not preview:
            return
        route, source_language, unit_count = classify_ocr_route(text)
        kind = ocr_workspace_kind(text)
        if kind == "risk":
            preview.configure_workspace("risk")
            self._remember_latest_ocr_recognition(text, "risk", 0)
            logging.warning(
                "qt_ocr_workspace_article_blocked reason=risk chars=%s api_called=false",
                len(text),
            )
            return
        if route != "workspace":
            self._remember_latest_ocr_recognition(text, route, unit_count)
            logging.info(
                "qt_ocr_workspace_rerouted route=%s chars=%s units=%s",
                route,
                len(text),
                unit_count,
            )
            preview.accept()
            if route == "quick":
                self._open_ocr_quick(text, unit_count)
            else:
                self._open_ocr_detail(text, unit_count)
            return

        self._prepare_article_context(text, source_language)
        self._remember_latest_ocr_recognition(text, "article", unit_count)
        logging.info(
            "qt_ocr_article_confirmed language=%s target=%s support=%s chars=%s units=%s",
            source_language,
            self.current_article_target_language,
            self.current_article_support_language,
            len(text),
            unit_count,
        )
        preview.accept()
        QTimer.singleShot(0, self._open_article_panel)

    def _clear_ocr_quick_dialog(self, dialog: OcrQuickDialog) -> None:
        if self.ocr_quick_dialog is dialog:
            self.ocr_quick_dialog = None
            self.current_ocr_quick_request = None
        if (
            self.ocr_quick_dialog is None
            and self.ocr_detail_dialog is None
            and self.screenshot_preview is None
        ):
            self._clear_ocr_context()

    def _clear_ocr_detail_dialog(self, dialog: OcrDetailDialog) -> None:
        if self.ocr_detail_dialog is dialog:
            self.ocr_detail_dialog = None
            self.current_ocr_detail_request = None
        if self.ocr_quick_dialog is None and self.screenshot_preview is None:
            self._clear_ocr_context()

    def _clear_ocr_context(self) -> None:
        self.current_ocr_pixmap = QPixmap()
        self.current_ocr_selection = QRect()

    def _retry_screenshot_selection(self) -> None:
        QTimer.singleShot(0, self._start_screenshot_selection)

    def _clear_screenshot_preview(self, preview: ScreenshotPreviewDialog) -> None:
        if self.screenshot_preview is preview:
            self.screenshot_preview = None
        if self.ocr_quick_dialog is None and self.ocr_detail_dialog is None:
            self._clear_ocr_context()

    def _refresh_language_settings(self, show_message: bool = True) -> None:
        self.interface_language = effective_interface_language(
            self.interface_language_mode,
            self.primary_language,
        )
        self.pet.set_language_settings(
            self.primary_language,
            self.secondary_language,
            self.interface_language_mode,
        )
        self.pet.note_activity("language_settings")
        self._persist_language_settings()
        logging.info(
            "qt_language_settings primary=%s secondary=%s interface_mode=%s interface=%s",
            self.primary_language,
            self.secondary_language,
            self.interface_language_mode,
            self.interface_language,
        )
        if not show_message:
            return
        interface_label = (
            LANGUAGE_NATIVE_NAMES[self.interface_language_mode]
            if self.interface_language_mode in SUPPORTED_LANGUAGES
            else f"{ui_text(self.interface_language, 'menu_follow')} ({LANGUAGE_NATIVE_NAMES[self.interface_language]})"
        )
        self._show_bubble(
            TranslationResult(
                "system",
                ui_text(
                    self.interface_language,
                    "settings_changed",
                    primary=LANGUAGE_NATIVE_NAMES[self.primary_language],
                    secondary=LANGUAGE_NATIVE_NAMES[self.secondary_language],
                    interface=interface_label,
                ),
            )
        )

    def _set_primary_language(self, language: str) -> None:
        if language not in SUPPORTED_LANGUAGES or language == self.primary_language:
            return
        previous_primary = self.primary_language
        self.primary_language = language
        if self.secondary_language == language:
            self.secondary_language = (
                previous_primary
                if previous_primary != language
                else ("en" if language != "en" else "zh")
            )
        if self.current_text or self.current_article_text:
            self.current_profile_stale = True
        self._refresh_language_settings()

    def _set_secondary_language(self, language: str) -> None:
        if language not in SUPPORTED_LANGUAGES:
            return
        if language == self.primary_language:
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(self.interface_language, "same_language"),
                )
            )
            return
        if language == self.secondary_language:
            return
        self.secondary_language = language
        if self.current_text or self.current_article_text:
            self.current_profile_stale = True
        self._refresh_language_settings()

    def _set_interface_language_mode(self, mode: str) -> None:
        if mode not in ("follow",) + SUPPORTED_LANGUAGES or mode == self.interface_language_mode:
            return
        self.interface_language_mode = mode
        self._refresh_language_settings()

    def _set_translation_model(self, model: str) -> None:
        if model not in AVAILABLE_MODELS or model == self.translation_model:
            return
        if self.active_operations:
            self.pet.set_translation_model(self.translation_model)
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(self.interface_language, "model_busy"),
                )
            )
            return

        self.translation_model = model
        self.client.model = model
        self.pet.set_translation_model(model)
        self.result_cache.clear()
        self.latest_ocr_is_most_recent = False
        if self.current_text or self.current_article_text:
            self.current_profile_stale = True
        self._persist_language_settings()
        self.pet.note_activity("translation_model")
        logging.info("qt_translation_model_changed model=%s cache_cleared", model)
        self._show_bubble(
            TranslationResult(
                "system",
                ui_text(
                    self.interface_language,
                    "model_changed",
                    model=localized_model_name(model, self.interface_language),
                ),
            )
        )

    def _poll_native_clipboard(self) -> None:
        try:
            change_count = int(self.native_pasteboard.changeCount())
            if change_count == self.last_pasteboard_change:
                return
            self.last_pasteboard_change = change_count
            candidate = self.native_pasteboard.stringForType_(NSPasteboardTypeString) or ""
            self._handle_clipboard_text(str(candidate))
        except Exception:
            logging.exception("native_clipboard_poll_failed")

    def _on_clipboard_changed(self) -> None:
        try:
            candidate = (self.clipboard.text() or "").strip()
        except Exception:
            logging.exception("qt_clipboard_read_failed")
            self.pet.set_state("error")
            self._show_bubble(
                TranslationResult(
                    "error",
                    ui_text(self.interface_language, "clipboard_missing"),
                )
            )
            return

        self._handle_clipboard_text(candidate)

    def _handle_clipboard_text(
        self,
        candidate: str,
        *,
        force_translation: bool = False,
        record_history: bool = True,
    ) -> None:
        candidate = candidate.strip()

        if not candidate:
            return
        if candidate == getattr(self, "suppressed_clipboard_text", ""):
            self.suppressed_clipboard_text = ""
            self.last_clipboard_text = candidate
            logging.info(
                "qt_clipboard_ignored reason=history_internal_copy chars=%s",
                len(candidate),
            )
            return
        if record_history and hasattr(self, "_record_clipboard_history"):
            self._record_clipboard_history(candidate)
        if is_probable_file_path_clipboard(candidate):
            self.last_clipboard_text = candidate
            logging.info("qt_clipboard_ignored reason=file_path chars=%s", len(candidate))
            return
        if is_probable_sensitive_or_non_language_clipboard(candidate):
            self.last_clipboard_text = candidate
            logging.info(
                "qt_clipboard_ignored reason=non_language_or_sensitive chars=%s",
                len(candidate),
            )
            return
        source_language = detect_text_language(candidate)
        if source_language == "unknown":
            return

        if not self.auto_translate_enabled and not force_translation:
            self.last_clipboard_text = candidate
            self.latest_ocr_is_most_recent = False
            logging.info(
                "qt_clipboard_translation_skipped reason=auto_translate_off chars=%s",
                len(candidate),
            )
            return

        self.pet.note_activity("clipboard")
        now = time.monotonic()
        if (
            not force_translation
            and now - self.last_trigger_at < MIN_TRIGGER_INTERVAL_SECONDS
        ):
            return
        self.last_clipboard_text = candidate
        self.last_trigger_at = now
        self.latest_ocr_is_most_recent = False
        target_language = choose_target_language(
            source_language,
            self.primary_language,
            self.secondary_language,
        )
        support_language = choose_support_language(
            source_language,
            self.primary_language,
            self.secondary_language,
            target_language,
        )
        self.current_target_language = target_language
        self.current_support_language = support_language
        self.current_profile_stale = False

        unit_count = count_source_units(candidate, source_language)
        quick_limit = AUTO_QUICK_MAX_WORDS if source_language in ("en", "fr") else AUTO_QUICK_MAX_MULTILINGUAL_UNITS
        paragraph_limit = PARAGRAPH_EXPLAIN_MAX_WORDS if source_language in ("en", "fr") else 300
        quick_mode = translation_mode_for(
            source_language,
            target_language,
            support_language,
        )
        self.current_source_language = source_language
        self.current_word_count = unit_count
        logging.info(
            "qt_clipboard_trigger language=%s target=%s support=%s chars=%s units=%s",
            source_language,
            target_language,
            support_language,
            len(candidate),
            unit_count,
        )

        if unit_count > paragraph_limit:
            self._prepare_article_context(candidate, source_language)
            self.pet.set_state("loading" if self.active_operations else "idle")
            self._show_bubble(
                TranslationResult(
                    "article_offer",
                    self._localized_article_offer(unit_count, source_language),
                )
            )
            return

        if self.article_panel is None:
            self.current_article_text = ""
            self.current_article_word_count = 0
        self.current_text = candidate[:MAX_INPUT_CHARS]
        if unit_count > quick_limit:
            self.pet.set_state("loading" if self.active_operations else "idle")
            self._show_bubble(
                TranslationResult(
                    "system",
                    self._localized_paragraph_offer(unit_count, source_language),
                )
            )
            return
        self._start_translation(self.current_text, quick_mode)
        return

    def _begin_operation(self, mode: str, source_text: str) -> bool:
        key = (mode, source_text)
        if key in self.active_operations:
            return False
        self.active_operations.add(key)
        self.pet.set_state("loading")
        return True

    def _finish_operation(self, mode: str, source_text: str, outcome: str) -> bool:
        key = (mode, source_text)
        if key not in self.active_operations:
            return False
        self.active_operations.remove(key)
        if outcome == "error":
            self.pet.set_state("error")
        elif self.pet.state != "error":
            if self.active_operations:
                self.pet.set_state("loading")
            else:
                self.pet.play_success()
        return True

    def _show_cached_success(self) -> None:
        if self.active_operations:
            self.pet.set_state("loading")
        else:
            self.pet.play_success()

    def _start_translation(self, text: str, mode: str) -> None:
        if not QtDeskPet._translation_api_ready(self):
            logging.info(
                "qt_translation_cancelled reason=missing_api_key mode=%s chars=%s",
                mode,
                len(text),
            )
            return
        cached_result = self.result_cache.get((mode, text))
        if cached_result is not None:
            logging.info("qt_cache_hit mode=%s chars=%s", mode, len(text))
            self._show_cached_success()
            self._show_bubble(cached_result)
            self._notify_result(cached_result)
            return

        if not self._begin_operation(mode, text):
            self.pending_standard_translations.add((mode, text))
            return
        if is_quick_translation_mode(mode):
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(self.interface_language, "loading"),
                )
            )
        elif mode == "explain":
            self._show_bubble(TranslationResult("system", "正在解释这段英文…"))
        elif mode == "paragraph" or multilingual_mode_profile(mode, "paragraph"):
            paragraph_loading = {
                "zh": "正在整理段落结构…",
                "en": "Preparing the paragraph structure…",
                "ja": "段落の構成を整理しています…",
                "ko": "문단 구조를 정리하고 있습니다…",
                "fr": "Préparation de la structure du paragraphe…",
            }
            self._show_bubble(
                TranslationResult("system", paragraph_loading[self.interface_language])
            )
        elif mode == "full" or multilingual_pair_profile(mode, "full"):
            full_loading = {
                "zh": "正在翻译完整原文…",
                "en": "Translating the complete source text…",
                "ja": "原文全体を翻訳しています…",
                "ko": "전체 원문을 번역하고 있습니다…",
                "fr": "Traduction complète du texte source…",
            }
            self._show_bubble(
                TranslationResult("system", full_loading[self.interface_language])
            )
        logging.info(
            "qt_translation_requested mode=%s model=%s chars=%s",
            mode,
            self.client.model,
            len(text),
        )
        threading.Thread(target=self._perform_translation, args=(text, mode), daemon=True).start()

    def _perform_translation(self, text: str, mode: str) -> None:
        try:
            result = self.client.translate(text, mode)
            if result.cacheable:
                self.result_cache[(mode, text)] = result
            else:
                logging.warning(
                    "qt_result_not_cached mode=%s chars=%s",
                    mode,
                    len(text),
                )
            self.bridge.succeeded.emit(result, text)
        except Exception as exc:
            logging.exception("qt_translation_failed mode=%s", mode)
            self.bridge.failed.emit(mode, text, self._friendly_error_text(exc))

    def _start_article_overview(self) -> None:
        if self.article_panel is None or not self.current_article_text:
            return
        if not QtDeskPet._translation_api_ready(self):
            return

        source_text = self.current_article_text
        mode = self.current_article_overview_mode
        cached_result = self.result_cache.get((mode, source_text))
        if cached_result is not None:
            logging.info("qt_cache_hit mode=article_overview chars=%s", len(source_text))
            self._show_cached_success()
            self.article_panel.set_overview_result(cached_result.text)
            return

        self.article_panel.set_overview_loading()
        if not self._begin_operation(mode, source_text):
            return
        logging.info(
            "qt_article_overview_requested chars=%s words=%s",
            len(source_text),
            self.current_article_word_count,
        )
        threading.Thread(
            target=self._perform_article_overview,
            args=(source_text, mode),
            daemon=True,
        ).start()

    def _perform_article_overview(self, source_text: str, mode: str) -> None:
        try:
            result = self.client.translate(source_text, mode)
            if result.cacheable:
                self.result_cache[(mode, source_text)] = result
            else:
                logging.warning(
                    "qt_result_not_cached mode=%s chars=%s",
                    mode,
                    len(source_text),
                )
            self.article_bridge.succeeded.emit(source_text, mode, result.text)
        except Exception as exc:
            logging.exception("qt_translation_failed mode=article_overview")
            self.article_bridge.failed.emit(
                source_text,
                mode,
                self._friendly_error_text(exc),
            )

    def _article_overview_succeeded(self, source_text: str, mode: str, result_text: str) -> None:
        self._finish_operation(mode, source_text, "success")
        if source_text != self.current_article_text or self.article_panel is None:
            logging.info("qt_article_overview_stale_result_ignored chars=%s", len(source_text))
            return
        self.article_panel.set_overview_result(result_text)
        logging.info("qt_article_overview_success chars=%s", len(result_text))

    def _article_overview_failed(self, source_text: str, mode: str, message: str) -> None:
        self._finish_operation(mode, source_text, "error")
        if source_text != self.current_article_text or self.article_panel is None:
            logging.info("qt_article_overview_stale_error_ignored chars=%s", len(source_text))
            return
        self.article_panel.set_overview_error(message)
        QTimer.singleShot(
            5000,
            lambda: self._restore_article_pet_after_error(source_text),
        )

    def _restore_article_pet_after_error(self, source_text: str) -> None:
        if (
            source_text == self.current_article_text
            and self.article_panel is not None
            and self.pet.state == "error"
        ):
            self.pet.set_state("loading" if self.active_operations else "idle")

    def _start_article_translation(self) -> None:
        if self.article_panel is None or not self.current_article_text:
            return
        if not QtDeskPet._translation_api_ready(self):
            return

        source_text = self.current_article_text
        mode = self.current_article_translation_mode
        paragraphs = split_article_paragraphs(source_text)
        if not paragraphs:
            self.article_panel.set_translation_error(
                "没有识别到可翻译的英文内容。",
                "",
                0,
                1,
            )
            return

        cached_result = self.result_cache.get((mode, source_text))
        if cached_result is not None:
            logging.info("qt_cache_hit mode=article_translation chars=%s", len(source_text))
            self._show_cached_success()
            self.article_panel.set_translation_result(cached_result.text, len(paragraphs))
            return

        self.article_panel.set_translation_loading(len(paragraphs))
        if not self._begin_operation(mode, source_text):
            return
        logging.info(
            "qt_article_translation_requested chars=%s paragraphs=%s",
            len(source_text),
            len(paragraphs),
        )
        threading.Thread(
            target=self._perform_article_translation,
            args=(source_text, paragraphs, mode),
            daemon=True,
        ).start()

    def _perform_article_translation(
        self,
        source_text: str,
        paragraphs: list[str],
        mode: str,
    ) -> None:
        translated_paragraphs: list[str] = []
        total = len(paragraphs)

        for index, paragraph in enumerate(paragraphs, start=1):
            if source_text != self.current_article_text:
                logging.info(
                    "qt_article_translation_cancelled chars=%s completed=%s",
                    len(source_text),
                    len(translated_paragraphs),
                )
                return
            try:
                cache_key = (f"{mode}_chunk", paragraph)
                cached_chunk = self.result_cache.get(cache_key)
                if cached_chunk is not None:
                    result = cached_chunk
                    logging.info(
                        "qt_cache_hit mode=article_translation_chunk chars=%s",
                        len(paragraph),
                    )
                else:
                    result = self.client.translate(paragraph, mode)
                    self.result_cache[cache_key] = result
                translated_paragraphs.append(result.text)
                partial_text = "\n\n".join(translated_paragraphs)
                self.article_translation_bridge.progress.emit(
                    source_text,
                    index,
                    total,
                    partial_text,
                )
            except Exception as exc:
                logging.exception(
                    "qt_translation_failed mode=article_translation paragraph=%s/%s",
                    index,
                    total,
                )
                self.article_translation_bridge.failed.emit(
                    source_text,
                    self._friendly_error_text(exc),
                    "\n\n".join(translated_paragraphs),
                    len(translated_paragraphs),
                    total,
                )
                return

        completed_text = "\n\n".join(translated_paragraphs)
        self.result_cache[(mode, source_text)] = TranslationResult(
            mode,
            completed_text,
        )
        self.article_translation_bridge.succeeded.emit(source_text, completed_text)

    def _article_translation_progress(
        self,
        source_text: str,
        completed: int,
        total: int,
        partial_text: str,
    ) -> None:
        if source_text != self.current_article_text or self.article_panel is None:
            return
        if self.pet.state != "error":
            self.pet.set_state("loading")
        self.article_panel.set_translation_progress(completed, total, partial_text)

    def _article_translation_succeeded(self, source_text: str, result_text: str) -> None:
        self._finish_operation(self.current_article_translation_mode, source_text, "success")
        if source_text != self.current_article_text or self.article_panel is None:
            logging.info("qt_article_translation_stale_result_ignored chars=%s", len(source_text))
            return
        total = len(split_article_paragraphs(source_text))
        self.article_panel.set_translation_result(result_text, total)
        logging.info("qt_article_translation_success chars=%s paragraphs=%s", len(result_text), total)

    def _article_translation_failed(
        self,
        source_text: str,
        message: str,
        partial_text: str,
        completed: int,
        total: int,
    ) -> None:
        self._finish_operation(self.current_article_translation_mode, source_text, "error")
        if source_text != self.current_article_text or self.article_panel is None:
            logging.info("qt_article_translation_stale_error_ignored chars=%s", len(source_text))
            return
        self.article_panel.set_translation_error(
            message,
            partial_text,
            completed,
            total,
        )
        QTimer.singleShot(
            5000,
            lambda: self._restore_article_pet_after_error(source_text),
        )

    def _start_article_difficulty(self) -> None:
        if self.article_panel is None or not self.current_article_text:
            return
        if not QtDeskPet._translation_api_ready(self):
            return

        source_text = self.current_article_text
        mode = self.current_article_difficulty_mode
        cached_result = self.result_cache.get((mode, source_text))
        if cached_result is not None:
            logging.info("qt_cache_hit mode=article_difficulty chars=%s", len(source_text))
            self._show_cached_success()
            self.article_panel.set_difficulty_result(cached_result.text)
            return

        self.article_panel.set_difficulty_loading()
        if not self._begin_operation(mode, source_text):
            return
        logging.info(
            "qt_article_difficulty_requested chars=%s words=%s",
            len(source_text),
            self.current_article_word_count,
        )
        threading.Thread(
            target=self._perform_article_difficulty,
            args=(source_text, mode),
            daemon=True,
        ).start()

    def _perform_article_difficulty(self, source_text: str, mode: str) -> None:
        try:
            result = self.client.translate(source_text, mode)
            self.result_cache[(mode, source_text)] = result
            self.article_difficulty_bridge.succeeded.emit(source_text, result.text)
        except Exception as exc:
            logging.exception("qt_translation_failed mode=article_difficulty")
            self.article_difficulty_bridge.failed.emit(
                source_text,
                self._friendly_error_text(exc),
            )

    def _article_difficulty_succeeded(self, source_text: str, result_text: str) -> None:
        self._finish_operation(self.current_article_difficulty_mode, source_text, "success")
        if source_text != self.current_article_text or self.article_panel is None:
            logging.info("qt_article_difficulty_stale_result_ignored chars=%s", len(source_text))
            return
        self.article_panel.set_difficulty_result(result_text)
        logging.info("qt_article_difficulty_success chars=%s", len(result_text))

    def _article_difficulty_failed(self, source_text: str, message: str) -> None:
        self._finish_operation(self.current_article_difficulty_mode, source_text, "error")
        if source_text != self.current_article_text or self.article_panel is None:
            logging.info("qt_article_difficulty_stale_error_ignored chars=%s", len(source_text))
            return
        self.article_panel.set_difficulty_error(message)
        QTimer.singleShot(
            5000,
            lambda: self._restore_article_pet_after_error(source_text),
        )

    def _translation_succeeded(self, result: TranslationResult, source_text: str) -> None:
        logging.info(
            "qt_translation_success mode=%s chars=%s",
            result.mode,
            len(result.text),
        )
        if not self._finish_operation(result.mode, source_text, "success"):
            return
        request_key = (result.mode, source_text)
        self.pending_standard_translations.discard(request_key)
        if (
            self.current_ocr_quick_request == request_key
            and self.ocr_quick_dialog is not None
        ):
            self.ocr_quick_dialog.set_translation_result(result.text)
            self._remember_latest_ocr_translation(
                source_text,
                "quick",
                result,
            )
        if (
            self.current_ocr_detail_request == request_key
            and self.ocr_detail_dialog is not None
        ):
            self.ocr_detail_dialog.set_translation_result(result.text)
            self._remember_latest_ocr_translation(
                source_text,
                "detail",
                result,
            )
        self._show_bubble(result)
        self._notify_result(result)

    def _translation_failed(self, mode: str, source_text: str, message: str) -> None:
        if not self._finish_operation(mode, source_text, "error"):
            return
        request_key = (mode, source_text)
        self.pending_standard_translations.discard(request_key)
        if (
            self.current_ocr_quick_request == request_key
            and self.ocr_quick_dialog is not None
        ):
            self.ocr_quick_dialog.set_translation_error(message)
            self._remember_latest_ocr_error(source_text, "quick", message)
        if (
            self.current_ocr_detail_request == request_key
            and self.ocr_detail_dialog is not None
        ):
            self.ocr_detail_dialog.set_translation_error(message)
            self._remember_latest_ocr_error(source_text, "detail", message)
        self._show_bubble(TranslationResult("error", message))
        QTimer.singleShot(5000, self._restore_pet_after_error)

    def _restore_pet_after_error(self) -> None:
        if self.pet.state == "error":
            self.pet.set_state("loading" if self.active_operations else "idle")

    def _friendly_error_text(self, exc: Exception) -> str:
        text = str(exc).lower()
        if "timed out" in text or "timeout" in text:
            return ui_text(self.interface_language, "error_timeout")
        if "401" in text or "403" in text:
            return ui_text(self.interface_language, "error_key")
        if "nodename nor servname" in text or "name or service not known" in text:
            return ui_text(self.interface_language, "error_network")
        if "incomplete translation response" in text:
            return ui_text(self.interface_language, "error_incomplete")
        return ui_text(self.interface_language, "error_generic")

    def _localized_paragraph_offer(self, count: int, source_language: str) -> str:
        source = LANGUAGE_NAMES_UI[self.interface_language][source_language]
        unit = {
            "zh": "词" if source_language in ("en", "fr") else "字符",
            "en": "words" if source_language in ("en", "fr") else "characters",
            "ja": "語" if source_language in ("en", "fr") else "文字",
            "ko": "단어" if source_language in ("en", "fr") else "문자",
            "fr": "mots" if source_language in ("en", "fr") else "caractères",
        }[self.interface_language]
        templates = {
            "zh": "这段约 {count} 个{source}{unit}，超过速读范围。\n我不会自动调用；双击桌宠可查看段落概览。",
            "en": "This section has about {count} {source} {unit}, beyond Quick mode.\nIt will not be sent automatically; double-click the pet for a paragraph overview.",
            "ja": "この段落は約{count}{unit}（{source}）で、クイック翻訳の範囲を超えています。\n自動送信はしません。ペットをダブルクリックすると段落概要を確認できます。",
            "ko": "이 문단은 약 {count}개 {source} {unit}로 빠른 번역 범위를 넘습니다.\n자동 전송하지 않습니다. 펫을 더블클릭하면 문단 개요를 볼 수 있습니다.",
            "fr": "Ce passage contient environ {count} {unit} en {source}, au-delà du mode rapide.\nIl ne sera pas envoyé automatiquement ; double-cliquez sur le compagnon pour voir l’aperçu du paragraphe.",
        }
        return templates[self.interface_language].format(count=count, source=source, unit=unit)

    def _localized_article_offer(self, count: int, source_language: str) -> str:
        source = LANGUAGE_NAMES_UI[self.interface_language][source_language]
        unit = {
            "zh": "词" if source_language in ("en", "fr") else "字符",
            "en": "words" if source_language in ("en", "fr") else "characters",
            "ja": "語" if source_language in ("en", "fr") else "文字",
            "ko": "단어" if source_language in ("en", "fr") else "문자",
            "fr": "mots" if source_language in ("en", "fr") else "caractères",
        }[self.interface_language]
        templates = {
            "zh": "这次复制了约 {count} 个{source}{unit}。\n不会自动处理整篇内容；需要时可以打开文章模式查看概览。",
            "en": "You copied about {count} {source} {unit}.\nThe full text will not be processed automatically; open Article Mode when you want an overview.",
            "ja": "約{count}{unit}（{source}）をコピーしました。\n全文は自動処理しません。必要なときに記事モードを開いて概要を確認できます。",
            "ko": "약 {count}개 {source} {unit}를 복사했습니다.\n전체 글은 자동 처리하지 않습니다. 필요할 때 글 모드를 열어 개요를 확인할 수 있습니다.",
            "fr": "Vous avez copié environ {count} {unit} en {source}.\nLe texte complet ne sera pas traité automatiquement ; ouvrez le mode article pour obtenir un aperçu.",
        }
        return templates[self.interface_language].format(count=count, source=source, unit=unit)

    def _block_stale_profile(self) -> bool:
        if not self.current_profile_stale or not (self.current_text or self.current_article_text):
            return False
        self._show_bubble(
            TranslationResult(
                "system",
                ui_text(self.interface_language, "settings_recopy"),
            )
        )
        return True

    def _remember_latest_ocr_recognition(
        self,
        source_text: str,
        route: str,
        unit_count: int,
    ) -> None:
        self.latest_ocr_text = source_text
        self.latest_ocr_route = route
        self.latest_ocr_unit_count = unit_count
        self.latest_ocr_result = None
        self.latest_ocr_error = ""
        self.latest_ocr_selection = QRect(self.current_ocr_selection)
        self.latest_ocr_is_most_recent = True
        logging.info(
            "qt_ocr_history_source_updated route=%s chars=%s units=%s",
            route,
            len(source_text),
            unit_count,
        )

    def _remember_latest_ocr_translation(
        self,
        source_text: str,
        route: str,
        result: TranslationResult,
    ) -> None:
        if self.latest_ocr_text != source_text:
            return
        self.latest_ocr_route = route
        self.latest_ocr_result = result
        self.latest_ocr_error = ""
        logging.info(
            "qt_ocr_history_updated route=%s source_chars=%s result_chars=%s",
            route,
            len(source_text),
            len(result.text),
        )

    def _remember_latest_ocr_error(
        self,
        source_text: str,
        route: str,
        message: str,
    ) -> None:
        if self.latest_ocr_text != source_text:
            return
        self.latest_ocr_route = route
        self.latest_ocr_result = None
        self.latest_ocr_error = message
        logging.info(
            "qt_ocr_history_error_updated route=%s source_chars=%s",
            route,
            len(source_text),
        )

    def _restore_latest_ocr_result(self) -> bool:
        if not self.latest_ocr_is_most_recent or not self.latest_ocr_text:
            return False

        if self.latest_ocr_route == "quick":
            if self.ocr_quick_dialog is not None:
                self.ocr_quick_dialog.show()
                self.ocr_quick_dialog.raise_()
                self.ocr_quick_dialog.activateWindow()
            else:
                self.current_ocr_selection = QRect(self.latest_ocr_selection)
                self._open_ocr_quick(
                    self.latest_ocr_text,
                    self.latest_ocr_unit_count,
                    restored_result=self.latest_ocr_result,
                    restored_error=self.latest_ocr_error,
                )
            logging.info(
                "qt_ocr_history_restored route=quick chars=%s has_result=%s",
                len(self.latest_ocr_text),
                self.latest_ocr_result is not None,
            )
            return True

        if self.latest_ocr_route == "detail":
            if self.ocr_detail_dialog is not None:
                self.ocr_detail_dialog.show()
                self.ocr_detail_dialog.raise_()
                self.ocr_detail_dialog.activateWindow()
            else:
                self.current_ocr_selection = QRect(self.latest_ocr_selection)
                self._open_ocr_detail(
                    self.latest_ocr_text,
                    self.latest_ocr_unit_count,
                    restored_result=self.latest_ocr_result,
                    restored_error=self.latest_ocr_error,
                )
            logging.info(
                "qt_ocr_history_restored route=detail chars=%s has_result=%s",
                len(self.latest_ocr_text),
                self.latest_ocr_result is not None,
            )
            return True

        if self.latest_ocr_route == "article":
            if self.article_panel is not None:
                self.article_panel.show()
                self.article_panel.raise_()
                self.article_panel.activateWindow()
            else:
                source_language = detect_text_language(self.latest_ocr_text)
                if source_language in SUPPORTED_LANGUAGES:
                    self._prepare_article_context(
                        self.latest_ocr_text,
                        source_language,
                    )
                    self._open_article_panel()
            logging.info(
                "qt_ocr_history_restored route=article chars=%s",
                len(self.latest_ocr_text),
            )
            return True

        if self.latest_ocr_route == "workspace":
            if self.screenshot_preview is not None:
                self.screenshot_preview.show()
                self.screenshot_preview.raise_()
                self.screenshot_preview.activateWindow()
            else:
                self._show_bubble(
                    TranslationResult(
                        "system",
                        ui_text(
                            self.interface_language,
                            "ocr_workspace_history_pending",
                        ),
                    )
                )
            logging.info(
                "qt_ocr_history_restore_deferred route=workspace chars=%s",
                len(self.latest_ocr_text),
            )
            return True

        if self.latest_ocr_route == "risk":
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(
                        self.interface_language,
                        "ocr_risk_history_blocked",
                    ),
                )
            )
            logging.info(
                "qt_ocr_history_restore_blocked route=risk chars=%s",
                len(self.latest_ocr_text),
            )
            return True

        return False

    def _show_demo(self) -> None:
        if self._block_stale_profile():
            return
        restore_ocr = getattr(self, "_restore_latest_ocr_result", None)
        if callable(restore_ocr) and restore_ocr():
            return
        if self.current_article_text:
            self._open_article_panel()
            return
        if self.current_text:
            self._request_explain()
            return
        self._show_bubble(
            TranslationResult(
                "system",
                ui_text(self.interface_language, "no_explain"),
            )
        )

    def _show_bubble(self, result: TranslationResult) -> None:
        self.bubble_timer.stop()
        if self.bubble is not None:
            previous_bubble = self.bubble
            self.bubble = None
            previous_bubble.close()
        has_source = bool(self.current_text or self.current_article_text)
        source_word_count = self.current_word_count or self.current_article_word_count
        self.bubble = BubbleWidget(
            result,
            has_source,
            source_word_count,
            self.interface_language,
        )
        self.bubble.explain_requested.connect(self._request_explain)
        self.bubble.full_translation_requested.connect(self._request_full_translation)
        self.bubble.article_requested.connect(self._open_article_panel)
        self.bubble.hover_entered.connect(self._pause_reading_bubble_timeout)
        self.bubble.hover_left.connect(self._resume_reading_bubble_timeout)
        self.bubble.adjustSize()

        screen = self.app.primaryScreen().availableGeometry()
        x = max(screen.left() + 16, self.pet.x() - self.bubble.width() + self.pet.width())
        y = max(screen.top() + 16, self.pet.y() - self.bubble.height() - 10)
        self.bubble.move(x, y)
        self.bubble.show()
        self.bubble.raise_()
        duration_ms = self._bubble_duration_ms(result)
        logging.info(
            "qt_bubble_duration mode=%s chars=%s duration_ms=%s",
            result.mode,
            len(result.text),
            duration_ms,
        )
        self.bubble_timer.start(duration_ms)

    @staticmethod
    def _bubble_supports_hover_hold(result: TranslationResult) -> bool:
        return bool(
            is_quick_translation_mode(result.mode)
            or result.mode == "explain"
            or result.mode == "paragraph"
            or multilingual_mode_profile(result.mode, "paragraph")
            or result.mode == "full"
            or multilingual_pair_profile(result.mode, "full")
        )

    def _pause_reading_bubble_timeout(self, bubble: BubbleWidget) -> None:
        if bubble is not self.bubble or not self._bubble_supports_hover_hold(bubble.result):
            return
        self.bubble_timer.stop()
        logging.info(
            "qt_reading_bubble_hover_enter mode=%s timeout_paused",
            bubble.result.mode,
        )

    def _resume_reading_bubble_timeout(self, bubble: BubbleWidget) -> None:
        if bubble is not self.bubble or not self._bubble_supports_hover_hold(bubble.result):
            return
        self.bubble_timer.start(3000)
        logging.info(
            "qt_reading_bubble_hover_leave mode=%s duration_ms=3000",
            bubble.result.mode,
        )

    def _request_explain(self) -> None:
        if self._block_stale_profile():
            return
        if not self.current_text:
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(self.interface_language, "no_explain"),
                )
            )
            return
        pair = (self.current_source_language, self.current_target_language)
        quick_limit = (
            AUTO_QUICK_MAX_WORDS
            if self.current_source_language in ("en", "fr")
            else AUTO_QUICK_MAX_MULTILINGUAL_UNITS
        )
        if pair != ("en", "zh") and self.current_word_count <= quick_limit:
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(self.interface_language, "quick_only"),
                )
            )
            return
        if pair == ("en", "zh") and self.current_word_count <= AUTO_QUICK_MAX_WORDS:
            mode = "explain"
        else:
            mode = (
                f"paragraph_{self.current_source_language}_{self.current_target_language}"
                f"_aux_{self.current_support_language or self.current_target_language}"
            )
        logging.info(
            "qt_explain_requested mode=%s chars=%s words=%s",
            mode,
            len(self.current_text),
            self.current_word_count,
        )
        self.bubble_timer.stop()
        self._start_translation(self.current_text, mode)

    def _request_full_translation(self) -> None:
        if self._block_stale_profile():
            return
        if not self.current_text:
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(self.interface_language, "no_full"),
                )
            )
            return
        if (
            self.current_source_language not in SUPPORTED_LANGUAGES
            or self.current_target_language not in SUPPORTED_LANGUAGES
            or self.current_source_language == self.current_target_language
        ):
            self._show_bubble(
                TranslationResult(
                    "system",
                    ui_text(self.interface_language, "no_full"),
                )
            )
            return
        mode = f"full_{self.current_source_language}_{self.current_target_language}"
        logging.info(
            "qt_full_translation_requested mode=%s chars=%s words=%s",
            mode,
            len(self.current_text),
            self.current_word_count,
        )
        self.bubble_timer.stop()
        self._start_translation(self.current_text, mode)

    def _open_article_panel(self) -> None:
        if self._block_stale_profile():
            return
        self.pet.note_activity("article_open")
        if not self.current_article_text:
            self._show_bubble(TranslationResult("system", "还没有可以打开的长文章。先复制一篇较长的英文。"))
            return

        source_text = self.current_article_text
        word_count = self.current_article_word_count
        if self.article_panel is not None:
            self.article_panel.show()
            self.article_panel.activateWindow()
            return

        overview_only = False
        self.article_panel = ArticlePanel(
            source_text,
            word_count,
            self.current_article_source_language or "en",
            self.current_article_target_language or "zh",
            self.interface_language,
            overview_only=overview_only,
        )
        self.article_panel.closed.connect(self._article_panel_closed)
        self.article_panel.overview_requested.connect(self._start_article_overview)
        self.article_panel.translation_requested.connect(self._start_article_translation)
        self.article_panel.difficulty_requested.connect(self._start_article_difficulty)
        screen = self.app.primaryScreen().availableGeometry()
        x = max(screen.left() + 24, screen.right() - self.article_panel.width() - 24)
        y = screen.top() + 48
        self.article_panel.move(x, y)
        self.article_panel.show()
        self.article_panel.activateWindow()
        self.bubble_timer.stop()
        self._dismiss_bubble()
        logging.info(
            "qt_article_panel_open chars=%s words=%s",
            len(source_text),
            word_count,
        )
        self._start_article_overview()

    def _article_panel_closed(self) -> None:
        self.pet.note_activity("article_close")
        closed_source = self.current_article_text
        self.active_operations = {
            operation
            for operation in self.active_operations
            if operation[1] != closed_source
        }
        self.article_panel = None
        self.current_article_text = ""
        self.current_article_word_count = 0
        self.current_article_source_language = ""
        self.current_article_target_language = ""
        self.current_article_support_language = ""
        self.current_article_overview_mode = "article_overview"
        self.current_article_translation_mode = "article_translation"
        self.current_article_difficulty_mode = "article_difficulty"
        self.pet.set_state("loading" if self.active_operations else "idle")
        logging.info("qt_article_panel_closed")

    @staticmethod
    def _bubble_duration_ms(result: TranslationResult) -> int:
        if result.mode == "error":
            return 12000
        if result.mode == "system":
            loading_messages = {ui_text(language, "loading") for language in SUPPORTED_LANGUAGES}
            return 15000 if result.text in loading_messages else 8000
        if result.mode == "explain":
            return 8000
        if result.mode == "paragraph" or multilingual_mode_profile(result.mode, "paragraph"):
            return 18000
        if result.mode == "full" or multilingual_pair_profile(result.mode, "full"):
            return 25000
        if result.mode == "article_offer":
            return 15000
        if is_quick_translation_mode(result.mode) and result.mode != "quick":
            if len(result.text) <= 120:
                return 6000
            if len(result.text) <= 300:
                return 10000
            return 15000
        return 3000 if len(result.text) <= 60 else 5000

    def _dismiss_bubble(self) -> None:
        self.bubble_timer.stop()
        if self.bubble is not None:
            bubble = self.bubble
            self.bubble = None
            bubble.close()

    def _notify_result(self, result: TranslationResult) -> None:
        if sys.platform != "darwin" or result.mode == "system":
            return
        body = localized_result_labels(result.text, self.interface_language).replace('"', "'")[:180]
        if is_quick_translation_mode(result.mode):
            subtitle = localized_direction_label(result.mode, self.interface_language)
        elif result.mode == "paragraph" or multilingual_mode_profile(result.mode, "paragraph"):
            subtitle = ui_text(self.interface_language, "title_paragraph")
        elif result.mode == "full" or multilingual_pair_profile(result.mode, "full"):
            subtitle = ui_text(self.interface_language, "title_full")
        else:
            subtitle = {
                "paragraph": ui_text(self.interface_language, "title_paragraph"),
                "full": ui_text(self.interface_language, "title_full"),
            }.get(result.mode, ui_text(self.interface_language, "title_explain"))
        notification_title = "语言桌宠" if self.interface_language == "zh" else "Language Pet"
        script = (
            f'display notification "{body}" with title "{notification_title}" '
            f'subtitle "{subtitle}"'
        )
        try:
            subprocess.run(["osascript", "-e", script], check=False)
        except Exception:
            logging.exception("qt_mac_notification_failed")


def _ensure_api_key() -> bool:
    try:
        load_api_key()
        return True
    except MissingAPIKeyError:
        pass
    except Exception as exc:
        logging.exception("qt_api_key_read_failed")
        QMessageBox.critical(
            None,
            "Language Pet 配置读取失败",
            f"无法读取 API key 配置：{exc}\n\n日志位置：{LOG_PATH}",
        )
        return False

    api_key, accepted = QInputDialog.getText(
        None,
        "Language Pet · 首次配置",
        "请输入你自己的 DeepSeek API key。\n"
        "它只保存在当前系统用户的配置目录，不会写入程序或上传。",
        QLineEdit.Password,
    )
    if not accepted:
        QMessageBox.information(
            None,
            "Language Pet 未配置",
            "尚未保存 API key，程序没有启动。\n"
            "下次启动 Language Pet 可以重新配置。",
        )
        return False

    try:
        save_api_key(api_key)
        return True
    except Exception as exc:
        logging.exception("qt_api_key_save_failed")
        QMessageBox.critical(
            None,
            "Language Pet 配置失败",
            f"无法保存 API key：{exc}\n\n日志位置：{LOG_PATH}",
        )
        return False


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("EnglishPet")
    app.setQuitOnLastWindowClosed(False)
    try:
        instance_lock = acquire_instance_lock()
    except InstanceLockError as exc:
        logging.error("qt_instance_lock_error error=%s", exc)
        QMessageBox.critical(
            None,
            "Language Pet 启动失败",
            f"无法创建单实例锁。\n\n日志位置：{LOG_PATH}",
        )
        return 1
    if instance_lock is None:
        return 0
    app._english_pet_instance_lock = instance_lock
    try:
        controller = QtDeskPet(app)
        app._english_pet_controller = controller  # keep the QObject alive
    except MissingAPIKeyError:
        logging.exception("qt_missing_api_key")
        QMessageBox.critical(
            None,
            "Language Pet 无法启动",
            f"没有读取到 API key。\n\n日志位置：{LOG_PATH}",
        )
        return 2
    except Exception as exc:
        logging.exception("qt_startup_failed")
        QMessageBox.critical(
            None,
            "Language Pet 启动失败",
            f"程序未能启动：{type(exc).__name__}: {exc}\n\n"
            f"日志位置：{LOG_PATH}",
        )
        return 1
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
