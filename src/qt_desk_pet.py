"""Qt display layer for the English desktop pet.

This keeps the existing translation behavior while replacing Tk's window layer
with a genuinely translucent, frameless, always-on-top Qt window.
"""

from __future__ import annotations

import logging
import math
import os
import subprocess
import sys
import threading
import time

try:
    from AppKit import NSPasteboard, NSPasteboardTypeString
except ImportError:  # pragma: no cover - non-macOS fallback
    NSPasteboard = None
    NSPasteboardTypeString = None

from PySide6.QtCore import QLockFile, QObject, QPoint, QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QActionGroup, QColor, QCursor, QFont, QMouseEvent, QPainter, QPainterPath, QPen, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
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


UI_TEXT = {
    "zh": {
        "menu_primary": "主要阅读语言",
        "menu_secondary": "第二语言",
        "menu_interface": "界面语言",
        "menu_follow": "跟随主要阅读语言",
        "menu_reconfigure_key": "重新配置 API Key",
        "api_key_title": "重新配置 API Key",
        "api_key_prompt": "请输入新的 DeepSeek API Key：",
        "api_key_empty": "API Key 不能为空，原有配置未更改。",
        "api_key_success": "API Key 已保存并立即生效。",
        "api_key_failure": "API Key 保存失败，原有配置保持不变。",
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
        "loading": "已读取剪贴板，正在翻译…",
        "settings_changed": "语言设置已更新。\n主要阅读语言：{primary}\n第二语言：{secondary}\n界面语言：{interface}",
        "settings_recopy": "主要或第二语言已经变化。当前内容仍保留旧结果，不会自动重新调用。\n请重新复制原文，以按新语言设置生成。",
        "same_language": "主要阅读语言和第二语言不能相同。",
        "quick_over_limit": "这段约 {count} 个{source}{unit}，超过当前多语言速读范围。\n段落和文章模式将在 v3.2-C / D 接入。",
        "clipboard_missing": "当前环境暂时无法读取剪贴板内容。",
        "error_timeout": "这次响应有点慢，我先回到待机。你可以稍后重新复制一次。",
        "error_key": "API key 可能无效，请检查 .env 或环境变量。",
        "error_network": "网络连接似乎有问题，暂时连不上翻译服务。",
        "error_generic": "翻译请求失败了，我先回到待机。你可以稍后再试。",
        "no_explain": "还没有可解释的英文。先复制一段英文试试。",
        "quick_only": "当前多语言第一版先提供速读结果。深入解释和改写会在后续小版本补充。",
        "no_full": "还没有可以翻译的原文。先复制一段文字试试。",
        "short_only": "当前多语言第一版只处理短文本，较长内容请先分段复制。",
    },
    "en": {
        "menu_primary": "Primary reading language",
        "menu_secondary": "Secondary language",
        "menu_interface": "Interface language",
        "menu_follow": "Follow primary language",
        "menu_reconfigure_key": "Reconfigure API Key",
        "api_key_title": "Reconfigure API Key",
        "api_key_prompt": "Enter a new DeepSeek API Key:",
        "api_key_empty": "The API Key cannot be empty. The existing configuration was not changed.",
        "api_key_success": "The API Key was saved and is now active.",
        "api_key_failure": "The API Key could not be saved. The existing configuration was kept.",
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
        "loading": "Clipboard text received. Translating…",
        "settings_changed": "Language settings updated.\nPrimary: {primary}\nSecondary: {secondary}\nInterface: {interface}",
        "settings_recopy": "The primary or secondary language changed. The current content keeps its previous result and will not be regenerated automatically.\nCopy the source text again to use the new settings.",
        "same_language": "Primary and secondary languages must be different.",
        "quick_over_limit": "This {source} text contains about {count} {unit}, beyond the current quick-translation limit.\nParagraph and article support will be added in v3.2-C / D.",
        "clipboard_missing": "Clipboard content is not available in the current environment.",
        "error_timeout": "The response took too long. The pet has returned to idle; copy the text again later.",
        "error_key": "The API key may be invalid. Check .env or the environment variable.",
        "error_network": "The translation service cannot be reached. Check the network connection.",
        "error_generic": "The translation request failed. The pet has returned to idle; try again later.",
        "no_explain": "There is no English text to explain yet. Copy some English text first.",
        "quick_only": "This multilingual version currently provides quick translation only. Deeper explanations and rewriting will be added later.",
        "no_full": "There is no source text to translate yet. Copy some English text first.",
        "short_only": "This multilingual version currently handles short text only. Copy a shorter section for now.",
    },
    "ja": {
        "menu_primary": "主な読書言語",
        "menu_secondary": "第二言語",
        "menu_interface": "表示言語",
        "menu_follow": "主な読書言語に合わせる",
        "menu_reconfigure_key": "API Keyを再設定",
        "api_key_title": "API Keyを再設定",
        "api_key_prompt": "新しいDeepSeek API Keyを入力してください：",
        "api_key_empty": "API Keyは空にできません。以前の設定は変更されていません。",
        "api_key_success": "API Keyを保存し、すぐに反映しました。",
        "api_key_failure": "API Keyを保存できませんでした。以前の設定を維持します。",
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
        "loading": "クリップボードのテキストを受け取りました。翻訳中…",
        "settings_changed": "言語設定を更新しました。\n主な言語：{primary}\n第二言語：{secondary}\n表示言語：{interface}",
        "settings_recopy": "主な言語または第二言語が変更されました。現在の内容は以前の結果を保持し、自動では再生成しません。\n新しい設定を使うには原文をもう一度コピーしてください。",
        "same_language": "主な読書言語と第二言語は別の言語にしてください。",
        "quick_over_limit": "この{source}テキストは約{count}{unit}あり、現在のクイック翻訳の上限を超えています。\n段落・記事モードはv3.2-C / Dで対応します。",
        "clipboard_missing": "現在の環境ではクリップボードを読み取れません。",
        "error_timeout": "応答に時間がかかりすぎました。しばらくしてからもう一度コピーしてください。",
        "error_key": "APIキーが無効な可能性があります。.envまたは環境変数を確認してください。",
        "error_network": "翻訳サービスに接続できません。ネットワークを確認してください。",
        "error_generic": "翻訳に失敗しました。しばらくしてからもう一度お試しください。",
        "no_explain": "説明する英語テキストがありません。先に英語をコピーしてください。",
        "quick_only": "現在の多言語版はクイック翻訳のみ対応しています。詳しい説明と書き換えは後で追加します。",
        "no_full": "翻訳する原文がありません。先にテキストをコピーしてください。",
        "short_only": "現在の多言語版は短文のみ対応しています。短く分けてコピーしてください。",
    },
    "ko": {
        "menu_primary": "주요 읽기 언어",
        "menu_secondary": "보조 언어",
        "menu_interface": "인터페이스 언어",
        "menu_follow": "주요 읽기 언어 따르기",
        "menu_reconfigure_key": "API Key 재설정",
        "api_key_title": "API Key 재설정",
        "api_key_prompt": "새 DeepSeek API Key를 입력하세요:",
        "api_key_empty": "API Key는 비워 둘 수 없습니다. 기존 설정은 변경되지 않았습니다.",
        "api_key_success": "API Key가 저장되어 즉시 적용되었습니다.",
        "api_key_failure": "API Key를 저장하지 못했습니다. 기존 설정을 유지합니다.",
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
        "loading": "클립보드 텍스트를 받았습니다. 번역 중…",
        "settings_changed": "언어 설정을 업데이트했습니다.\n주요 언어: {primary}\n보조 언어: {secondary}\n인터페이스: {interface}",
        "settings_recopy": "주요 언어 또는 보조 언어가 변경되었습니다. 현재 내용은 이전 결과를 유지하며 자동으로 다시 생성하지 않습니다.\n새 설정을 사용하려면 원문을 다시 복사하세요.",
        "same_language": "주요 읽기 언어와 보조 언어는 달라야 합니다.",
        "quick_over_limit": "이 {source} 텍스트는 약 {count}{unit}이며 현재 빠른 번역 범위를 넘습니다.\n문단 및 글 모드는 v3.2-C / D에서 지원합니다.",
        "clipboard_missing": "현재 환경에서 클립보드 내용을 읽을 수 없습니다.",
        "error_timeout": "응답 시간이 너무 길었습니다. 잠시 후 다시 복사해 주세요.",
        "error_key": "API 키가 올바르지 않을 수 있습니다. .env 또는 환경 변수를 확인하세요.",
        "error_network": "번역 서비스에 연결할 수 없습니다. 네트워크를 확인하세요.",
        "error_generic": "번역 요청에 실패했습니다. 잠시 후 다시 시도하세요.",
        "no_explain": "설명할 영어 텍스트가 없습니다. 먼저 영어를 복사하세요.",
        "quick_only": "현재 다국어 버전은 빠른 번역만 지원합니다. 자세한 설명과 다시 쓰기는 나중에 추가됩니다.",
        "no_full": "번역할 원문이 없습니다. 먼저 텍스트를 복사하세요.",
        "short_only": "현재 다국어 버전은 짧은 텍스트만 지원합니다. 더 짧게 나누어 복사하세요.",
    },
    "fr": {
        "menu_primary": "Langue de lecture principale",
        "menu_secondary": "Langue secondaire",
        "menu_interface": "Langue de l’interface",
        "menu_follow": "Suivre la langue principale",
        "menu_reconfigure_key": "Reconfigurer la clé API",
        "api_key_title": "Reconfigurer la clé API",
        "api_key_prompt": "Saisissez une nouvelle clé API DeepSeek :",
        "api_key_empty": "La clé API ne peut pas être vide. La configuration actuelle n’a pas été modifiée.",
        "api_key_success": "La clé API a été enregistrée et est active immédiatement.",
        "api_key_failure": "Impossible d’enregistrer la clé API. La configuration actuelle a été conservée.",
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
        "loading": "Texte du presse-papiers reçu. Traduction en cours…",
        "settings_changed": "Paramètres de langue mis à jour.\nLangue principale : {primary}\nLangue secondaire : {secondary}\nInterface : {interface}",
        "settings_recopy": "La langue principale ou secondaire a changé. Le contenu actuel conserve son ancien résultat et ne sera pas régénéré automatiquement.\nRecopiez le texte source pour utiliser les nouveaux réglages.",
        "same_language": "Les langues principale et secondaire doivent être différentes.",
        "quick_over_limit": "Ce texte {source} contient environ {count} {unit}, au-delà de la limite de traduction rapide.\nLes modes paragraphe et article seront ajoutés dans v3.2-C / D.",
        "clipboard_missing": "Le presse-papiers n’est pas accessible dans cet environnement.",
        "error_timeout": "La réponse a pris trop de temps. Réessayez de copier le texte plus tard.",
        "error_key": "La clé API est peut-être invalide. Vérifiez .env ou la variable d’environnement.",
        "error_network": "Impossible de joindre le service de traduction. Vérifiez la connexion réseau.",
        "error_generic": "La traduction a échoué. Réessayez plus tard.",
        "no_explain": "Aucun texte anglais à expliquer. Copiez d’abord un texte anglais.",
        "quick_only": "Cette version multilingue ne prend actuellement en charge que la traduction rapide. Les explications et reformulations seront ajoutées plus tard.",
        "no_full": "Aucun texte source à traduire. Copiez d’abord un texte.",
        "short_only": "Cette version multilingue ne traite actuellement que les textes courts. Copiez une section plus courte.",
    },
}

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


def effective_interface_language(mode: str, primary_language: str) -> str:
    if mode in UI_TEXT:
        return mode
    return primary_language if primary_language in UI_TEXT else "en"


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


class PetWidget(QWidget):
    double_clicked = Signal()
    primary_language_changed = Signal(str)
    secondary_language_changed = Signal(str)
    interface_language_mode_changed = Signal(str)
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

    def _build_context_menu(self) -> QMenu:
        menu = QMenu(self)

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

        menu.addSeparator()
        key_action = menu.addAction(
            ui_text(self.interface_language, "menu_reconfigure_key")
        )
        key_action.triggered.connect(self.api_key_reconfigure_requested.emit)
        menu.addSeparator()
        quit_action = menu.addAction(ui_text(self.interface_language, "menu_exit"))
        quit_action.triggered.connect(QApplication.quit)
        # Keep Python wrappers alive for the lifetime of the native menu.
        menu._language_menus = (primary_menu, secondary_menu, interface_menu)
        menu._action_groups = (primary_group, secondary_group, interface_group)
        menu._language_actions = (
            tuple(primary_actions),
            tuple(secondary_actions),
            tuple(interface_actions),
        )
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
        root.setContentsMargins(18, 16, 18, 18)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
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
        close_button.clicked.connect(self.close)
        header.addWidget(title)
        header.addWidget(meta)
        header.addStretch(1)
        header.addWidget(close_button)
        root.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)

        overview_page = QWidget()
        overview_layout = QVBoxLayout(overview_page)
        overview_layout.setContentsMargins(0, 0, 0, 0)
        overview_layout.setSpacing(8)
        self.overview_text = self._page(article_text(interface_language, "preparing"))
        self.overview_retry_button = QPushButton(article_text(interface_language, "retry"))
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
        difficulty_layout = QVBoxLayout(difficulty_page)
        difficulty_layout.setContentsMargins(0, 0, 0, 0)
        difficulty_layout.setSpacing(8)
        self.difficulty_text = self._page(
            article_text(interface_language, "difficulty_idle")
        )
        self.difficulty_button = QPushButton(
            article_text(interface_language, "difficulty_start")
        )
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
                "text": "#d8dae4",
                "title": "#f2f3ff",
                "muted": "#858ca1",
                "pane": "#1b1c27",
                "border": "rgba(146, 148, 255, 0.28)",
                "tab": "#9299ad",
                "tab_selected": "#f2f3ff",
                "tab_bg": "rgba(146, 148, 255, 0.2)",
                "tab_hover": "#d6d8ff",
                "button": "#c9ccda",
                "button_bg": "rgba(255, 255, 255, 0.06)",
                "button_border": "rgba(255, 255, 255, 0.1)",
                "button_hover": "rgba(255, 255, 255, 0.11)",
            }
        else:
            colors = {
                "window": "#f6f6fa",
                "text": "#2d2e38",
                "title": "#20212a",
                "muted": "#74798a",
                "pane": "#ffffff",
                "border": "rgba(103, 104, 205, 0.24)",
                "tab": "#6f7485",
                "tab_selected": "#343650",
                "tab_bg": "rgba(103, 104, 205, 0.14)",
                "tab_hover": "#5659a6",
                "button": "#454857",
                "button_bg": "rgba(40, 42, 58, 0.05)",
                "button_border": "rgba(40, 42, 58, 0.12)",
                "button_hover": "rgba(40, 42, 58, 0.1)",
            }

        self.setStyleSheet(
            f"""
            QWidget {{
                background: {colors['window']};
                color: {colors['text']};
            }}
            QLabel#articleTitle {{
                color: {colors['title']};
                font-size: 20px;
                font-weight: 700;
            }}
            QLabel#articleMeta {{
                color: {colors['muted']};
                font-size: 12px;
            }}
            QTabWidget::pane {{
                border: 1px solid {colors['border']};
                border-radius: 12px;
                background: {colors['pane']};
                top: -1px;
            }}
            QTabBar::tab {{
                color: {colors['tab']};
                background: transparent;
                border: none;
                padding: 9px 15px;
                margin-right: 3px;
                font-size: 13px;
            }}
            QTabBar::tab:selected {{
                color: {colors['tab_selected']};
                background: {colors['tab_bg']};
                border-radius: 9px;
            }}
            QTabBar::tab:hover {{
                color: {colors['tab_hover']};
            }}
            QTextEdit {{
                color: {colors['text']};
                background: transparent;
                border: none;
                padding: 14px;
                font-size: 14px;
                selection-background-color: rgba(96, 135, 200, 0.72);
            }}
            QPushButton {{
                color: {colors['button']};
                background: {colors['button_bg']};
                border: 1px solid {colors['button_border']};
                border-radius: 9px;
                padding: 7px 12px;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background: {colors['button_hover']};
            }}
            """
        )

    @staticmethod
    def _page(text: str) -> QTextEdit:
        page = QTextEdit()
        page.setReadOnly(True)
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
        self.client = DeepSeekClient(load_api_key())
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

        self.last_clipboard_text = ""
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
        self.result_cache: dict[tuple[str, str], TranslationResult] = {}
        self.bubble: BubbleWidget | None = None
        self.article_panel: ArticlePanel | None = None
        self.settings = QSettings("LanguagePet", "EnglishPet")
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
        self.bubble_timer = QTimer(self)
        self.bubble_timer.setSingleShot(True)
        self.bubble_timer.timeout.connect(self._dismiss_bubble)

        self.pet = PetWidget()
        self.pet.set_language_settings(
            self.primary_language,
            self.secondary_language,
            self.interface_language_mode,
        )
        self.pet.primary_language_changed.connect(self._set_primary_language)
        self.pet.secondary_language_changed.connect(self._set_secondary_language)
        self.pet.interface_language_mode_changed.connect(self._set_interface_language_mode)
        self.pet.api_key_reconfigure_requested.connect(self._reconfigure_api_key)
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
                TranslationResult("system", ui_text(self.interface_language, "startup"))
            ),
        )
        logging.info("qt_desk_pet_start pid=%s", os.getpid())

    def _persist_language_settings(self) -> None:
        self.settings.setValue("primary_language", self.primary_language)
        self.settings.setValue("secondary_language", self.secondary_language)
        self.settings.setValue("interface_language_mode", self.interface_language_mode)
        self.settings.sync()

    def _reconfigure_api_key(self) -> None:
        api_key, accepted = QInputDialog.getText(
            self.pet,
            ui_text(self.interface_language, "api_key_title"),
            ui_text(self.interface_language, "api_key_prompt"),
            QLineEdit.Password,
        )
        if not accepted:
            return

        cleaned = api_key.strip()
        if not cleaned:
            QMessageBox.warning(
                self.pet,
                ui_text(self.interface_language, "api_key_title"),
                ui_text(self.interface_language, "api_key_empty"),
            )
            return

        try:
            save_api_key(cleaned)
        except Exception:
            logging.exception("qt_api_key_reconfigure_save_failed")
            QMessageBox.critical(
                self.pet,
                ui_text(self.interface_language, "api_key_title"),
                ui_text(self.interface_language, "api_key_failure"),
            )
            return

        self.client.api_key = cleaned
        logging.info("qt_api_key_reconfigured")
        QMessageBox.information(
            self.pet,
            ui_text(self.interface_language, "api_key_title"),
            ui_text(self.interface_language, "api_key_success"),
        )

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

    def _handle_clipboard_text(self, candidate: str) -> None:
        candidate = candidate.strip()

        if not candidate:
            return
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

        self.pet.note_activity("clipboard")
        now = time.monotonic()
        if now - self.last_trigger_at < MIN_TRIGGER_INTERVAL_SECONDS:
            return
        self.last_clipboard_text = candidate
        self.last_trigger_at = now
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
            if self.article_panel is not None:
                self.article_panel.close()
            self.current_text = ""
            self.current_word_count = 0
            self.current_article_text = candidate[:ARTICLE_INPUT_MAX_CHARS]
            self.current_article_word_count = count_source_units(
                self.current_article_text, source_language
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
        cached_result = self.result_cache.get((mode, text))
        if cached_result is not None:
            logging.info("qt_cache_hit mode=%s chars=%s", mode, len(text))
            self._show_cached_success()
            self._show_bubble(cached_result)
            self._notify_result(cached_result)
            return

        if not self._begin_operation(mode, text):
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
        self._show_bubble(result)
        self._notify_result(result)

    def _translation_failed(self, mode: str, source_text: str, message: str) -> None:
        if not self._finish_operation(mode, source_text, "error"):
            return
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

    def _show_demo(self) -> None:
        if self._block_stale_profile():
            return
        if self.current_article_text:
            self._open_article_panel()
            return
        if self.current_text:
            self._request_explain()
            return
        self.current_text = "demo"
        self.current_source_language = "en"
        self._show_bubble(
            TranslationResult(
                "quick",
                "1. 有趣的是，香料甚至赋予地方菜肴个性。\n2. 香料塑造地方菜特色。\n\n提示：复制英文后，可点“再解释一下”或双击桌宠。",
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
    if not _ensure_api_key():
        return 2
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
