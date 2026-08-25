import os
import unittest
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

from src.qt_desk_pet import (
    ArticlePanel,
    ClipboardHistoryDialog,
    HISTORY_TEXT,
    OcrDetailDialog,
    OcrQuickDialog,
    PetWidget,
    ScreenshotPreviewDialog,
    ScreenshotSelectionOverlay,
    QtDeskPet,
    UI_TEXT,
    classify_ocr_route,
    ocr_route_count_text,
    ocr_workspace_kind,
    setting_bool,
)
from src.ocr_backend import OcrResult
from src.desk_pet_v2 import TranslationResult, translation_mode_for
from src.clipboard_history import ClipboardHistoryEntry, ClipboardHistoryStore


class ScreenshotInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_all_interface_languages_have_screenshot_copy(self) -> None:
        required = {
            "menu_screenshot",
            "menu_auto_translate",
            "auto_translate_on",
            "auto_translate_off",
            "startup_auto_off",
            "menu_model",
            "model_flash",
            "model_pro",
            "model_changed",
            "model_busy",
            "screenshot_hint",
            "screenshot_preview_title",
            "screenshot_preview_summary",
            "screenshot_preview_note",
            "screenshot_retry",
            "screenshot_done",
            "ocr_workspace_long_title",
            "ocr_workspace_long_banner",
            "ocr_workspace_long_note",
            "ocr_workspace_open_article",
            "ocr_workspace_risk_title",
            "ocr_workspace_risk_banner",
            "ocr_workspace_risk_note",
            "ocr_workspace_close",
            "screenshot_capture_error",
            "ocr_title",
            "ocr_loading",
            "ocr_result",
            "ocr_empty",
            "ocr_failed",
            "ocr_quick_title",
            "ocr_detail_title",
            "ocr_source_label",
            "ocr_expand_review",
            "ocr_collapse_review",
            "ocr_save_review",
            "ocr_translation_pending",
            "ocr_quick_translation_loading",
            "ocr_quick_translation_failed",
            "ocr_quick_translation_retry",
            "ocr_detail_open",
            "ocr_detail_review_note",
            "ocr_detail_confirm",
            "ocr_detail_result_title",
            "ocr_detail_loading",
            "ocr_detail_failed",
            "ocr_detail_retry",
            "ocr_back_review",
            "ocr_route_count",
            "ocr_route_count_quick",
            "ocr_route_count_detail",
            "ocr_unit_words",
            "ocr_unit_hanzi",
            "ocr_unit_chars",
            "ocr_hover_close",
            "ocr_hover_hold",
        }
        for language, copy in UI_TEXT.items():
            with self.subTest(language=language):
                self.assertTrue(required.issubset(copy))
                self.assertTrue(all(copy[key].strip() for key in required))

    def test_context_menu_places_history_and_screenshot_actions_first(self) -> None:
        pet = PetWidget()
        self.assertTrue(pet.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        pet.set_language_settings("zh", "en", "zh")
        menu = pet._build_context_menu()
        self.assertEqual(menu.actions()[0].text(), HISTORY_TEXT["zh"]["menu"])
        self.assertEqual(menu.actions()[1].text(), UI_TEXT["zh"]["menu_screenshot"])
        self.assertEqual(
            menu.actions()[2].text(),
            UI_TEXT["zh"]["menu_auto_translate"],
        )
        self.assertTrue(menu._auto_translate_action.isChecked())
        model_menu = menu._language_menus[-1]
        self.assertEqual(model_menu.title(), UI_TEXT["zh"]["menu_model"])
        self.assertEqual(len(model_menu.actions()), 2)
        self.assertTrue(model_menu.actions()[0].isChecked())
        self.assertFalse(model_menu.actions()[1].isChecked())
        menu.close()
        pet.close()

    def test_clipboard_history_window_is_resizable_and_not_always_on_top(self) -> None:
        dialog = ClipboardHistoryDialog("zh")
        self.assertFalse(dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        self.assertEqual(dialog.windowTitle(), HISTORY_TEXT["zh"]["title"])
        self.assertLessEqual(dialog.minimumWidth(), dialog.width())
        dialog.close()

    def test_ocr_copy_only_saves_to_clipboard_history_with_source_marker(self) -> None:
        clipboard_values = []
        selected = []
        refreshed = []
        opened = []
        history = ClipboardHistoryStore()
        controller = SimpleNamespace(
            suppressed_clipboard_text="",
            last_clipboard_text="",
            clipboard=SimpleNamespace(setText=clipboard_values.append),
            latest_ocr_is_most_recent=True,
            clipboard_history_recording=True,
            clipboard_history=history,
            interface_language="zh",
            _refresh_clipboard_history_dialog=lambda: refreshed.append(True),
            _open_clipboard_history=lambda: opened.append(True),
            clipboard_history_dialog=SimpleNamespace(
                select_entry=selected.append,
            ),
        )

        entry = QtDeskPet._save_ocr_copy_result(
            controller,
            "Recognized screenshot text.",
            confidence=0.93,
        )

        self.assertIsNotNone(entry)
        self.assertEqual(entry.source_kind, "ocr")
        self.assertEqual(clipboard_values, [entry.text])
        self.assertEqual(refreshed, [True])
        self.assertEqual(opened, [])
        self.assertEqual(selected, [entry.entry_id])

    def test_ocr_success_skips_review_when_translation_is_off(self) -> None:
        pixmap = QPixmap(240, 120)
        pixmap.fill(QColor("white"))
        preview = ScreenshotPreviewDialog(pixmap, QSize(240, 120), "zh")
        saved = []
        cleared = []
        successes = []
        controller = SimpleNamespace(
            screenshot_preview=preview,
            auto_translate_enabled=False,
            interface_language="zh",
            pet=SimpleNamespace(
                play_success=lambda: successes.append(True),
                set_state=lambda _state: None,
            ),
            _save_ocr_copy_result=lambda text, **kwargs: saved.append(
                (text, kwargs)
            ),
            _show_bubble=lambda _result: None,
            _clear_ocr_context=lambda: cleared.append(True),
        )
        result = OcrResult(
            text="Recognized screenshot text.",
            confidence=0.94,
            line_count=1,
            backend="test",
        )

        QtDeskPet._screenshot_ocr_succeeded(controller, preview, result)

        self.assertEqual(saved, [(result.text, {"confidence": 0.94})])
        self.assertEqual(successes, [True])
        self.assertEqual(cleared, [True])
        self.assertIsNone(controller.screenshot_preview)

    def test_ocr_history_preview_uses_one_uniform_text_level(self) -> None:
        dialog = ClipboardHistoryDialog("zh")
        source = "•First OCR line\n• Second OCR line\n•Third OCR line"
        normalized = "• First OCR line\n• Second OCR line\n• Third OCR line"
        dialog.show()
        dialog.set_entries(
            (
                ClipboardHistoryEntry(
                    1,
                    source,
                    "zh",
                    False,
                    1.0,
                    "ocr",
                ),
            )
        )
        self.app.processEvents()

        self.assertFalse(dialog.preview_title_label.isVisible())
        self.assertTrue(dialog.preview_body_label.isVisible())
        self.assertEqual(dialog.preview_body_label.text(), normalized)
        self.assertIn("font-size: 17px", dialog.preview_body_label.styleSheet())
        self.assertIn("font-weight: 400", dialog.preview_body_label.styleSheet())
        self.assertIn("PingFang SC", dialog.preview_body_label.styleSheet())
        self.assertEqual(
            dialog.preview_body_label.textFormat(), Qt.TextFormat.PlainText
        )
        self.assertIn("OCR", dialog.selection_badge_label.text())
        dialog.close()

    def test_ocr_copy_normalizes_bullet_spacing_before_storage(self) -> None:
        source = "•First line\n•  Second line\n  ▪Third line"
        expected = "• First line\n• Second line\n  ▪ Third line"
        clipboard_values: list[str] = []
        controller = SimpleNamespace(
            suppressed_clipboard_text="",
            last_clipboard_text="",
            clipboard=SimpleNamespace(setText=clipboard_values.append),
            latest_ocr_is_most_recent=True,
            clipboard_history_recording=True,
            clipboard_history=ClipboardHistoryStore(),
            interface_language="zh",
            _refresh_clipboard_history_dialog=lambda: None,
            clipboard_history_dialog=None,
        )

        entry = QtDeskPet._save_ocr_copy_result(
            controller,
            source,
            confidence=0.91,
        )

        self.assertIsNotNone(entry)
        self.assertEqual(entry.text, expected)
        self.assertEqual(clipboard_values, [expected])

    def test_auto_translate_context_action_emits_and_reflects_state(self) -> None:
        pet = PetWidget()
        states = []
        pet.automatic_translation_changed.connect(states.append)
        pet.set_auto_translate_enabled(False)
        menu = pet._build_context_menu()
        self.assertFalse(menu._auto_translate_action.isChecked())
        self.assertFalse(menu._auto_translate_switch.isChecked())
        self.assertEqual(menu._auto_translate_switch.size(), QSize(44, 22))
        self.assertEqual(
            menu._auto_translate_row.layout().contentsMargins().left(),
            19,
        )
        menu._auto_translate_switch.click()
        self.assertEqual(states, [True])
        self.assertTrue(menu._auto_translate_action.isChecked())
        menu.close()
        pet.close()

    def test_qsettings_boolean_values_are_coerced(self) -> None:
        self.assertTrue(setting_bool(True))
        self.assertTrue(setting_bool("true"))
        self.assertFalse(setting_bool(False))
        self.assertFalse(setting_bool("0"))
        self.assertTrue(setting_bool("unexpected", True))

    def test_model_switch_clears_old_cache_and_marks_visible_result_stale(self) -> None:
        pet_models = []
        activity = []
        bubbles = []
        persisted = []
        controller = SimpleNamespace(
            translation_model="deepseek-v4-flash",
            client=SimpleNamespace(model="deepseek-v4-flash"),
            pet=SimpleNamespace(
                set_translation_model=pet_models.append,
                note_activity=activity.append,
            ),
            active_operations=set(),
            result_cache={("quick", "old"): TranslationResult("quick", "旧结果")},
            latest_ocr_is_most_recent=True,
            current_text="Visible text",
            current_article_text="",
            current_profile_stale=False,
            interface_language="zh",
            _persist_language_settings=lambda: persisted.append(True),
            _show_bubble=bubbles.append,
        )

        QtDeskPet._set_translation_model(controller, "deepseek-v4-pro")

        self.assertEqual(controller.translation_model, "deepseek-v4-pro")
        self.assertEqual(controller.client.model, "deepseek-v4-pro")
        self.assertEqual(pet_models, ["deepseek-v4-pro"])
        self.assertEqual(controller.result_cache, {})
        self.assertFalse(controller.latest_ocr_is_most_recent)
        self.assertTrue(controller.current_profile_stale)
        self.assertEqual(activity, ["translation_model"])
        self.assertEqual(persisted, [True])
        self.assertIn("V4 Pro", bubbles[0].text)

    def test_model_switch_is_rejected_while_translation_is_running(self) -> None:
        pet_models = []
        bubbles = []
        controller = SimpleNamespace(
            translation_model="deepseek-v4-flash",
            client=SimpleNamespace(model="deepseek-v4-flash"),
            pet=SimpleNamespace(
                set_translation_model=pet_models.append,
            ),
            active_operations={("quick", "running")},
            result_cache={("quick", "old"): TranslationResult("quick", "旧结果")},
            interface_language="zh",
            _show_bubble=bubbles.append,
        )

        QtDeskPet._set_translation_model(controller, "deepseek-v4-pro")

        self.assertEqual(controller.translation_model, "deepseek-v4-flash")
        self.assertEqual(controller.client.model, "deepseek-v4-flash")
        self.assertEqual(pet_models, ["deepseek-v4-flash"])
        self.assertTrue(controller.result_cache)
        self.assertIn("等待", bubbles[0].text)

    def test_virtual_geometry_unites_negative_and_positive_screens(self) -> None:
        united = QtDeskPet._united_screen_geometry(
            [QRect(-1280, 0, 1280, 720), QRect(0, -200, 1920, 1080)]
        )
        self.assertEqual(united, QRect(-1280, -200, 3200, 1080))

    def test_selection_is_clamped_to_the_screen_where_drag_started(self) -> None:
        overlay = ScreenshotSelectionOverlay(
            QRect(-800, 0, 2000, 900),
            [QRect(-800, 0, 800, 900), QRect(0, 0, 1200, 900)],
            "hint",
        )
        overlay.drag_origin = QPoint(850, 100)
        overlay.active_screen_rect = overlay._local_screen_rect(overlay.drag_origin)
        overlay.drag_position = overlay._clamp_point(
            QPoint(100, 700),
            overlay.active_screen_rect,
        )
        selection = overlay.selection_rect()
        self.assertEqual(overlay.active_screen_rect, QRect(800, 0, 1200, 900))
        self.assertEqual(selection.left(), 800)
        self.assertEqual(selection.width(), 50)
        overlay.close()

    def test_tiny_selection_is_not_considered_ready(self) -> None:
        overlay = ScreenshotSelectionOverlay(
            QRect(0, 0, 800, 600),
            [QRect(0, 0, 800, 600)],
            "hint",
        )
        overlay.drag_origin = QPoint(100, 100)
        overlay.drag_position = QPoint(105, 106)
        overlay.active_screen_rect = QRect(0, 0, 800, 600)
        selection = overlay.selection_rect()
        self.assertLess(selection.width(), 12)
        self.assertLess(selection.height(), 12)
        overlay.close()

    def test_preview_changes_from_loading_to_editable_ocr_result(self) -> None:
        pixmap = QPixmap(320, 180)
        pixmap.fill(QColor("white"))
        dialog = ScreenshotPreviewDialog(pixmap, QSize(320, 180), "zh")
        self.assertTrue(dialog.ocr_text.isReadOnly())

        result = OcrResult(
            text="Hello OCR",
            confidence=0.91,
            line_count=1,
            backend="test",
        )
        dialog.set_ocr_result(result)

        self.assertFalse(dialog.ocr_text.isReadOnly())
        self.assertEqual(dialog.recognized_text(), "Hello OCR")
        self.assertIn("91%", dialog.ocr_status.text())
        dialog.close()

    def test_ocr_route_thresholds_cover_all_supported_scripts(self) -> None:
        cases = {
            "en_50": (" ".join(["hello"] * 50), "quick", "en", 50),
            "en_51": (" ".join(["hello"] * 51), "detail", "en", 51),
            "en_160": (" ".join(["hello"] * 160), "detail", "en", 160),
            "en_161": (" ".join(["hello"] * 161), "workspace", "en", 161),
            "fr_51": (" ".join(["bonjour"] * 51), "detail", "fr", 51),
            "zh_80": ("中文" * 40, "quick", "zh", 80),
            "zh_81": ("中文" * 40 + "文", "detail", "zh", 81),
            "ja_100": ("日本語を" * 25, "quick", "ja", 100),
            "ja_101": ("日本語を" * 25 + "日", "detail", "ja", 101),
            "ko_100": ("한국어를" * 25, "quick", "ko", 100),
            "ko_101": ("한국어를" * 25 + "한", "detail", "ko", 101),
        }
        for name, (text, route, language, units) in cases.items():
            with self.subTest(name=name):
                self.assertEqual(classify_ocr_route(text), (route, language, units))

    def test_unsafe_or_non_language_ocr_uses_workspace(self) -> None:
        for text in (
            "",
            "/Users/demo/Documents/example.txt",
            "https://example.com/private",
            "https: //example.invalid/language-pet/acceptance",
            "C: \\Demo\\LanguagePet\\reports\\sample.txt",
            "A1B2 C3D4 E5F6 G7H8 I9J0 K1L2",
            "sk-abcdefghijklmnopqrstuvwxyz0123456789",
            "@@@@@@@@@@@@@@@@@@@@",
        ):
            with self.subTest(text=text):
                self.assertEqual(classify_ocr_route(text)[0], "workspace")

    def test_natural_short_ocr_is_not_blocked_by_machine_text_repair(self) -> None:
        samples = (
            "Keep the printed map nearby.",
            "A good tool protects reading momentum.",
            "Version 2 is easier to use than version 1.",
        )
        for text in samples:
            with self.subTest(text=text):
                self.assertEqual(classify_ocr_route(text)[0], "quick")

    def test_quick_dialog_has_compact_and_review_states(self) -> None:
        dialog = OcrQuickDialog("A short OCR sentence.", 4, "zh")
        retry_events = []
        dialog.retry_requested.connect(lambda: retry_events.append(True))
        dialog.show()
        self.app.processEvents()
        self.assertEqual(dialog.width(), 420)
        self.assertFalse(dialog.expanded)
        self.assertFalse(dialog.source_editor.isVisible())
        self.assertEqual(dialog.dismiss_timer.interval(), 5000)
        self.assertTrue(dialog.dismiss_timer.isActive())
        dialog.retry_button.click()
        self.assertEqual(retry_events, [True])

        dialog._toggle_review()
        self.app.processEvents()
        self.assertTrue(dialog.expanded)
        self.assertTrue(dialog.source_editor.isVisible())
        self.assertFalse(dialog.dismiss_timer.isActive())
        self.assertGreaterEqual(dialog.height(), 340)

        dialog._apply_system_theme(True)
        self.assertTrue(dialog.ocr_theme_dark)
        dialog._apply_system_theme(False)
        self.assertFalse(dialog.ocr_theme_dark)
        dialog.close()

    def test_quick_source_preview_elides_instead_of_clipping(self) -> None:
        source = (
            "三层 OCR 框架已经搭建完成，短文本进入速读卡片，中等文本进入详解窗口，"
            "长文本进入工作台，同时保留截图上下文并跟随系统主题。"
        )
        dialog = OcrQuickDialog(source, 55, "zh")
        dialog.show()
        self.app.processEvents()
        self.assertEqual(dialog.source_preview.fullText(), source)
        self.assertTrue(dialog.source_preview.text().endswith("…"))
        self.assertLessEqual(
            dialog.source_preview.height(),
            dialog.source_preview.fontMetrics().lineSpacing() * 2 + 24,
        )
        dialog.close()

    def test_quick_translation_states_pause_and_resume_timeout(self) -> None:
        dialog = OcrQuickDialog("A short OCR sentence.", 4, "zh")
        retry_events = []
        dialog.translation_retry_requested.connect(retry_events.append)
        dialog.show()
        self.app.processEvents()

        dialog.set_translation_loading()
        self.assertTrue(dialog.translation_loading)
        self.assertFalse(dialog.dismiss_timer.isActive())

        dialog.set_translation_result("翻译：一段简短的 OCR 句子。\n提示：OCR 表示文字识别。")
        self.assertFalse(dialog.translation_loading)
        self.assertIn("一段简短", dialog.translation_text)
        self.assertEqual(dialog.translation_status.toolTip(), "")
        self.assertTrue(dialog.dismiss_timer.isActive())
        self.assertFalse(dialog.translation_retry_button.isVisible())

        dialog.set_translation_error("网络暂时不可用")
        self.assertTrue(dialog.translation_retry_button.isVisible())
        dialog.translation_retry_button.click()
        self.assertEqual(retry_events, ["A short OCR sentence."])
        dialog.close()

    def test_quick_translation_shows_full_wrapped_result(self) -> None:
        dialog = OcrQuickDialog(
            "Before the session begins, complete all three numbered steps.",
            10,
            "zh",
        )
        dialog.show()
        self.app.processEvents()
        initial_height = dialog.height()
        size_events = []
        dialog.content_size_changed.connect(lambda: size_events.append(dialog.height()))
        full_result = (
            "翻译：在社区阅读活动开始前：1. 开启飞行模式。"
            "2. 下载词汇表。3. 将纸质地图放在手边。"
            "不要删除笔记，并确认会议日期为8月12日。\n"
            "要点：原文使用命令式步骤，并特别保留否定要求。"
        )

        dialog.set_translation_result(full_result)
        self.app.processEvents()

        self.assertEqual(dialog.translation_status.text(), full_result)
        self.assertNotIn("…", dialog.translation_status.text())
        self.assertTrue(dialog.translation_status.wordWrap())
        self.assertGreater(dialog.height(), initial_height)
        self.assertTrue(size_events)
        dialog.close()

    def test_ocr_quick_uses_shared_cache_without_api_call(self) -> None:
        source = "A short OCR sentence."
        mode = translation_mode_for("en", "zh", "en")
        cached = TranslationResult(mode, "翻译：一段简短的 OCR 句子。")
        dialog = OcrQuickDialog(source, 4, "zh")

        class CacheOnlyController:
            ocr_quick_dialog = dialog
            primary_language = "zh"
            secondary_language = "en"
            result_cache = {(mode, source): cached}
            current_ocr_quick_request = None
            cached_successes = 0

            def _show_cached_success(self):
                self.cached_successes += 1

            def _remember_latest_ocr_translation(self, *_args):
                pass

        controller = CacheOnlyController()
        QtDeskPet._start_ocr_quick_translation(controller, dialog, source)
        self.assertEqual(controller.current_ocr_quick_request, (mode, source))
        self.assertEqual(controller.cached_successes, 1)
        self.assertIn("一段简短", dialog.translation_text)
        dialog.close()

    def test_ocr_quick_joins_existing_translation_without_second_call(self) -> None:
        source = "A short OCR sentence."
        dialog = OcrQuickDialog(source, 4, "zh")

        class JoinedController:
            ocr_quick_dialog = dialog
            primary_language = "zh"
            secondary_language = "en"
            result_cache = {}
            current_ocr_quick_request = None
            begin_calls = 0

            def _begin_operation(self, _mode, _text):
                self.begin_calls += 1
                return False

        controller = JoinedController()
        QtDeskPet._start_ocr_quick_translation(controller, dialog, source)
        self.assertEqual(controller.begin_calls, 1)
        self.assertTrue(dialog.translation_loading)
        self.assertFalse(dialog.dismiss_timer.isActive())
        dialog.close()

    def test_ocr_quick_worker_caches_one_api_result(self) -> None:
        source = "A short OCR sentence."
        mode = translation_mode_for("en", "zh", "en")
        result = TranslationResult(mode, "翻译：一段简短的 OCR 句子。")

        class Emitter:
            def __init__(self):
                self.calls = []

            def emit(self, *values):
                self.calls.append(values)

        class Bridge:
            succeeded = Emitter()
            failed = Emitter()

        class Client:
            calls = []

            def translate(self, text, requested_mode):
                self.calls.append((text, requested_mode))
                return result

        class WorkerController:
            client = Client()
            result_cache = {}
            ocr_quick_translation_bridge = Bridge()

            def _friendly_error_text(self, exc):
                return str(exc)

        controller = WorkerController()
        QtDeskPet._perform_ocr_quick_translation(controller, mode, source)
        self.assertEqual(controller.client.calls, [(source, mode)])
        self.assertIs(controller.result_cache[(mode, source)], result)
        self.assertEqual(
            controller.ocr_quick_translation_bridge.succeeded.calls,
            [(mode, source, result)],
        )
        self.assertEqual(controller.ocr_quick_translation_bridge.failed.calls, [])

    def test_ocr_count_label_explains_language_specific_limit(self) -> None:
        self.assertEqual(
            ocr_route_count_text("zh", "en", 152, "detail"),
            "152 词 · 详解≤160",
        )
        self.assertEqual(
            ocr_route_count_text("zh", "zh", 227, "detail"),
            "227 个汉字 · 详解≤300",
        )

    def test_detail_dialog_stays_separate_from_quick_card(self) -> None:
        source = "This medium OCR passage remains editable before translation."
        dialog = OcrDetailDialog(source, 9, "zh")
        requests = []
        dialog.translation_requested.connect(requests.append)
        dialog.show()
        self.app.processEvents()
        self.assertEqual(dialog.width(), 480)
        self.assertTrue(dialog.review_page.isVisible())
        self.assertFalse(dialog.result_page.isVisible())
        self.assertEqual(dialog.recognized_text(), source)

        dialog.confirm_button.click()
        self.assertEqual(requests, [source])
        self.assertTrue(dialog.review_page.isVisible())
        self.assertFalse(dialog.result_page.isVisible())

        dialog.set_translation_loading()
        self.app.processEvents()
        self.assertFalse(dialog.review_page.isVisible())
        self.assertTrue(dialog.result_page.isVisible())
        self.assertGreaterEqual(dialog.height(), 460)
        self.assertIn("正在生成", dialog.result_body.toPlainText())

        result = "概览：这段说明如何保护阅读节奏。\n\n结构：先提出问题，再说明方法。"
        dialog.set_translation_result(result)
        self.assertIn("保护阅读节奏", dialog.result_body.toPlainText())
        self.assertEqual(dialog.recognized_text(), source)
        dialog.close()

    def test_ocr_detail_uses_shared_paragraph_cache_after_confirmation(self) -> None:
        source = " ".join(["reading"] * 55)
        mode = "paragraph_en_zh_aux_en"
        cached = TranslationResult(
            mode,
            "概览：这是一段中等长度内容。\n\n结构：先说明问题，再给出方法。",
        )
        dialog = OcrDetailDialog(source, 55, "zh")

        class CacheOnlyController:
            ocr_detail_dialog = dialog
            primary_language = "zh"
            secondary_language = "en"
            result_cache = {(mode, source): cached}
            current_ocr_detail_request = None
            cached_successes = 0

            def _show_cached_success(self):
                self.cached_successes += 1

            def _remember_latest_ocr_recognition(self, *_args):
                pass

            def _remember_latest_ocr_translation(self, *_args):
                pass

        controller = CacheOnlyController()
        QtDeskPet._start_ocr_detail_translation(controller, dialog, source)
        self.assertEqual(controller.current_ocr_detail_request, (mode, source))
        self.assertEqual(controller.cached_successes, 1)
        self.assertIn("中等长度", dialog.result_body.toPlainText())
        dialog.close()

    def test_ocr_detail_worker_caches_one_api_result(self) -> None:
        source = " ".join(["reading"] * 55)
        mode = "paragraph_en_zh_aux_en"
        result = TranslationResult(mode, "概览：缓存测试。")

        class Emitter:
            def __init__(self):
                self.calls = []

            def emit(self, *values):
                self.calls.append(values)

        class Bridge:
            succeeded = Emitter()
            failed = Emitter()

        class Client:
            calls = []

            def translate(self, text, requested_mode):
                self.calls.append((text, requested_mode))
                return result

        class WorkerController:
            client = Client()
            result_cache = {}
            ocr_detail_translation_bridge = Bridge()

            def _friendly_error_text(self, exc):
                return str(exc)

        controller = WorkerController()
        QtDeskPet._perform_ocr_detail_translation(controller, mode, source)
        self.assertEqual(controller.client.calls, [(source, mode)])
        self.assertIs(controller.result_cache[(mode, source)], result)
        self.assertEqual(
            controller.ocr_detail_translation_bridge.succeeded.calls,
            [(mode, source, result)],
        )
        self.assertEqual(controller.ocr_detail_translation_bridge.failed.calls, [])

    def test_ocr_detail_failure_stays_in_window_and_can_retry(self) -> None:
        source = " ".join(["reading"] * 55)
        dialog = OcrDetailDialog(source, 55, "zh")
        retries = []
        dialog.translation_retry_requested.connect(retries.append)
        dialog.show()
        self.app.processEvents()

        dialog.set_translation_loading()
        self.assertTrue(dialog.translation_loading)
        self.assertFalse(dialog.translation_retry_button.isVisible())

        dialog.set_translation_error("网络暂时不可用")
        self.app.processEvents()
        self.assertFalse(dialog.translation_loading)
        self.assertTrue(dialog.result_page.isVisible())
        self.assertTrue(dialog.translation_retry_button.isVisible())
        self.assertIn("网络暂时不可用", dialog.result_body.toPlainText())
        dialog.translation_retry_button.click()
        self.assertEqual(retries, [source])
        dialog.close()

    def test_ocr_detail_joins_active_paragraph_without_second_call(self) -> None:
        source = " ".join(["reading"] * 55)
        dialog = OcrDetailDialog(source, 55, "zh")

        class JoinedController:
            ocr_detail_dialog = dialog
            primary_language = "zh"
            secondary_language = "en"
            result_cache = {}
            current_ocr_detail_request = None
            begin_calls = 0

            def _begin_operation(self, _mode, _text):
                self.begin_calls += 1
                return False

            def _remember_latest_ocr_recognition(self, *_args):
                pass

        controller = JoinedController()
        QtDeskPet._start_ocr_detail_translation(controller, dialog, source)
        self.assertEqual(controller.begin_calls, 1)
        self.assertTrue(dialog.translation_loading)
        self.assertIn("正在生成", dialog.result_body.toPlainText())
        dialog.close()

    def test_double_click_restores_latest_ocr_quick_result_without_api(self) -> None:
        source = "A short OCR sentence."
        result = TranslationResult("quick_en_zh_aux_en", "翻译：OCR 历史结果。")
        restored = []
        controller = SimpleNamespace(
            latest_ocr_is_most_recent=True,
            latest_ocr_text=source,
            latest_ocr_route="quick",
            latest_ocr_unit_count=5,
            latest_ocr_result=result,
            latest_ocr_error="",
            latest_ocr_selection=QRect(100, 100, 220, 90),
            current_ocr_selection=QRect(),
            ocr_quick_dialog=None,
            _open_ocr_quick=lambda text, units, **kwargs: restored.append(
                (text, units, kwargs)
            ),
        )

        self.assertTrue(QtDeskPet._restore_latest_ocr_result(controller))
        self.assertEqual(controller.current_ocr_selection, controller.latest_ocr_selection)
        self.assertEqual(restored[0][0:2], (source, 5))
        self.assertIs(restored[0][2]["restored_result"], result)

    def test_screenshot_workspace_follows_system_theme(self) -> None:
        pixmap = QPixmap(320, 180)
        pixmap.fill(QColor("white"))
        dialog = ScreenshotPreviewDialog(pixmap, QSize(320, 180), "zh")
        self.assertEqual(dialog.summary_label.objectName(), "ocrWorkspaceHeading")
        self.assertEqual(dialog.image_preview.objectName(), "ocrImagePreview")
        self.assertEqual(dialog.ocr_text.objectName(), "ocrWorkspaceText")
        dialog._apply_system_theme(True)
        self.assertTrue(dialog.ocr_theme_dark)
        dialog._apply_system_theme(False)
        self.assertFalse(dialog.ocr_theme_dark)
        dialog.close()

    def test_workspace_kind_separates_long_prose_from_risk_text(self) -> None:
        long_prose = " ".join(["reading"] * 161)
        self.assertEqual(classify_ocr_route(long_prose)[0], "workspace")
        self.assertEqual(ocr_workspace_kind(long_prose), "article")
        for risk_text in (
            "https://example.test/private",
            r"C:\Users\demo\secret.txt",
            "AB12CD34EF56GH78IJ90",
        ):
            with self.subTest(risk_text=risk_text):
                self.assertEqual(classify_ocr_route(risk_text)[0], "workspace")
                self.assertEqual(ocr_workspace_kind(risk_text), "risk")

    def test_long_workspace_has_explicit_article_confirmation(self) -> None:
        pixmap = QPixmap(320, 180)
        pixmap.fill(QColor("white"))
        dialog = ScreenshotPreviewDialog(pixmap, QSize(320, 180), "zh")
        source = " ".join(["reading"] * 161)
        requested = []
        dialog.set_ocr_result(OcrResult(source, 0.95, 5, "sandbox"))
        dialog.configure_workspace("article")
        dialog.article_requested.connect(requested.append)

        self.assertEqual(dialog.workspace_kind, "article")
        self.assertIn("确认后", dialog.workspace_banner.text())
        self.assertIn("文章模式", dialog.done_button.text())
        dialog._complete()
        self.assertEqual(requested, [source])
        dialog.close()

    def test_risk_workspace_has_no_article_action(self) -> None:
        pixmap = QPixmap(320, 180)
        pixmap.fill(QColor("white"))
        dialog = ScreenshotPreviewDialog(pixmap, QSize(320, 180), "zh")
        requested = []
        dialog.set_ocr_result(
            OcrResult("https://example.test/private", 0.95, 1, "sandbox")
        )
        dialog.configure_workspace("risk")
        dialog.article_requested.connect(requested.append)

        self.assertEqual(dialog.workspace_kind, "risk")
        self.assertIn("不会发送", dialog.note.text())
        self.assertEqual(dialog.done_button.text(), UI_TEXT["zh"]["ocr_workspace_close"])
        dialog._complete()
        self.assertEqual(requested, [])
        dialog.close()

    def test_double_click_after_risk_ocr_only_shows_quarantine_notice(self) -> None:
        shown = []
        controller = SimpleNamespace(
            latest_ocr_is_most_recent=True,
            latest_ocr_text="https://example.test/private",
            latest_ocr_route="risk",
            latest_ocr_unit_count=0,
            latest_ocr_result=None,
            latest_ocr_error="",
            interface_language="zh",
            _show_bubble=shown.append,
        )
        self.assertTrue(QtDeskPet._restore_latest_ocr_result(controller))
        self.assertEqual(len(shown), 1)
        self.assertIn("风险隔离", shown[0].text)

    def test_long_ocr_article_context_and_four_stage_panel(self) -> None:
        source = " ".join(["reading"] * 161)
        controller = SimpleNamespace(
            primary_language="zh",
            secondary_language="en",
            article_panel=None,
            current_text="old clipboard text",
            current_word_count=3,
            current_source_language="en",
            current_target_language="zh",
            current_support_language="en",
            current_article_text="",
            current_article_word_count=0,
            current_article_source_language="",
            current_article_target_language="",
            current_article_support_language="",
            current_article_overview_mode="",
            current_article_translation_mode="",
            current_article_difficulty_mode="",
            current_profile_stale=True,
        )
        QtDeskPet._prepare_article_context(controller, source, "en")
        self.assertEqual(controller.current_article_text, source)
        self.assertEqual(controller.current_article_word_count, 161)
        self.assertEqual(
            controller.current_article_overview_mode,
            "article_overview_en_zh_aux_en",
        )
        self.assertEqual(
            controller.current_article_translation_mode,
            "article_translation_en_zh",
        )
        self.assertEqual(
            controller.current_article_difficulty_mode,
            "article_difficulty_en_zh_aux_en",
        )
        self.assertFalse(controller.current_profile_stale)

        panel = ArticlePanel(
            source,
            161,
            source_language="en",
            target_language="zh",
            interface_language="zh",
        )
        self.assertEqual(panel.objectName(), "articlePanel")
        self.assertEqual(panel.tabs.objectName(), "articleTabs")
        self.assertFalse(panel.tabs.documentMode())
        self.assertFalse(panel.tabs.tabBar().drawBase())
        self.assertEqual(panel.tabs.count(), 4)
        self.assertEqual(
            [panel.tabs.tabText(index) for index in range(panel.tabs.count())],
            ["概览", "原文", "翻译", "难点"],
        )
        panel.close()


if __name__ == "__main__":
    unittest.main()
