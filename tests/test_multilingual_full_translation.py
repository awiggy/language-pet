import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from src.desk_pet_v2 import DeepSeekClient, TranslationResult
from src.qt_desk_pet import BubbleWidget, QtDeskPet, UI_TEXT


class FakeResponse:
    def __init__(self, content: str) -> None:
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> bool:
        return False

    def read(self) -> bytes:
        return json.dumps(
            {"choices": [{"message": {"content": self.content}}]}
        ).encode()


class FakeTimer:
    def __init__(self) -> None:
        self.stopped = False
        self.started_with: list[int] = []

    def stop(self) -> None:
        self.stopped = True

    def start(self, duration_ms: int) -> None:
        self.started_with.append(duration_ms)


class MultilingualFullTranslationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_all_multilingual_paragraphs_show_full_button(self) -> None:
        modes = (
            "paragraph_ja_zh_aux_en",
            "paragraph_ko_en_aux_fr",
            "paragraph_fr_ja_aux_en",
        )
        for mode in modes:
            with self.subTest(mode=mode):
                bubble = BubbleWidget(
                    TranslationResult(mode, "概览：测试"),
                    has_source=True,
                    interface_language="zh",
                )
                button_texts = [
                    button.text() for button in bubble.findChildren(QPushButton)
                ]
                self.assertIn("查看完整翻译", button_texts)
                bubble.close()

    def test_dynamic_full_result_uses_full_translation_ui(self) -> None:
        result = TranslationResult("full_ja_zh", "这是完整译文。")
        for language in ("zh", "en", "ja", "ko", "fr"):
            with self.subTest(interface_language=language):
                bubble = BubbleWidget(
                    result,
                    has_source=True,
                    interface_language=language,
                )
                label_texts = [label.text() for label in bubble.findChildren(QLabel)]
                self.assertIn(UI_TEXT[language]["title_full"], label_texts)
                self.assertIn(UI_TEXT[language]["subtitle_full"], label_texts)
                bubble.close()
        self.assertEqual(QtDeskPet._bubble_duration_ms(result), 25000)

    def test_quick_bubble_uses_original_short_and_long_durations(self) -> None:
        self.assertEqual(
            QtDeskPet._bubble_duration_ms(TranslationResult("quick", "short result")),
            3000,
        )
        self.assertEqual(
            QtDeskPet._bubble_duration_ms(TranslationResult("quick", "x" * 61)),
            5000,
        )

    def test_reading_bubble_hover_pauses_then_restarts_three_second_timeout(self) -> None:
        for mode in ("quick", "explain", "paragraph_ja_zh_aux_en", "full_ko_fr"):
            with self.subTest(mode=mode):
                bubble = BubbleWidget(
                    TranslationResult(mode, "阅读结果"),
                    has_source=True,
                    interface_language="zh",
                )
                timer = FakeTimer()
                controller = SimpleNamespace(
                    bubble=bubble,
                    bubble_timer=timer,
                    _bubble_supports_hover_hold=QtDeskPet._bubble_supports_hover_hold,
                )

                QtDeskPet._pause_reading_bubble_timeout(controller, bubble)
                self.assertTrue(timer.stopped)

                QtDeskPet._resume_reading_bubble_timeout(controller, bubble)
                self.assertEqual(timer.started_with, [3000])
                bubble.close()

    def test_hover_does_not_change_system_or_stale_bubble_timeout(self) -> None:
        active = BubbleWidget(
            TranslationResult("quick", "翻译：当前"),
            has_source=True,
            interface_language="zh",
        )
        stale = BubbleWidget(
            TranslationResult("quick", "翻译：旧结果"),
            has_source=True,
            interface_language="zh",
        )
        system = BubbleWidget(
            TranslationResult("system", "系统提示"),
            has_source=True,
            interface_language="zh",
        )
        timer = FakeTimer()
        controller = SimpleNamespace(
            bubble=active,
            bubble_timer=timer,
            _bubble_supports_hover_hold=QtDeskPet._bubble_supports_hover_hold,
        )

        QtDeskPet._pause_reading_bubble_timeout(controller, stale)
        QtDeskPet._resume_reading_bubble_timeout(controller, stale)
        controller.bubble = system
        QtDeskPet._pause_reading_bubble_timeout(controller, system)
        QtDeskPet._resume_reading_bubble_timeout(controller, system)

        self.assertFalse(timer.stopped)
        self.assertEqual(timer.started_with, [])
        active.close()
        stale.close()
        system.close()

    def test_dynamic_full_result_uses_mode_specific_cache(self) -> None:
        source = "原文です。"
        result = TranslationResult("full_ja_zh", "这是完整译文。")
        shown: list[TranslationResult] = []
        notified: list[TranslationResult] = []
        controller = SimpleNamespace(
            result_cache={("full_ja_zh", source): result},
            _show_cached_success=lambda: None,
            _show_bubble=shown.append,
            _notify_result=notified.append,
            _begin_operation=lambda _mode, _text: self.fail(
                "cached result should not start an operation"
            ),
        )
        QtDeskPet._start_translation(controller, source, "full_ja_zh")
        self.assertEqual(shown, [result])
        self.assertEqual(notified, [result])
        self.assertNotIn(("full_ja_en", source), controller.result_cache)

    def test_request_uses_source_and_target_in_mode(self) -> None:
        calls: list[tuple[str, str]] = []
        controller = SimpleNamespace(
            current_text="原文です。",
            current_source_language="ja",
            current_target_language="zh",
            current_word_count=6,
            interface_language="zh",
            bubble_timer=FakeTimer(),
            _block_stale_profile=lambda: False,
            _show_bubble=lambda _result: self.fail("unexpected validation bubble"),
            _start_translation=lambda text, mode: calls.append((text, mode)),
        )
        QtDeskPet._request_full_translation(controller)
        self.assertEqual(calls, [("原文です。", "full_ja_zh")])
        self.assertTrue(controller.bubble_timer.stopped)

    def test_stale_profile_blocks_full_request(self) -> None:
        calls: list[tuple[str, str]] = []
        controller = SimpleNamespace(
            current_text="원문입니다.",
            current_source_language="ko",
            current_target_language="en",
            current_word_count=8,
            interface_language="en",
            bubble_timer=FakeTimer(),
            _block_stale_profile=lambda: True,
            _show_bubble=lambda _result: None,
            _start_translation=lambda text, mode: calls.append((text, mode)),
        )
        QtDeskPet._request_full_translation(controller)
        self.assertEqual(calls, [])
        self.assertFalse(controller.bubble_timer.stopped)

    def test_dynamic_full_prompt_uses_primary_only(self) -> None:
        payloads: list[dict] = []

        def fake_urlopen(request, timeout):
            del timeout
            payloads.append(json.loads(request.data))
            return FakeResponse("这是保留全部信息的完整中文译文。")

        with patch("src.desk_pet_v2.urllib.request.urlopen", fake_urlopen):
            result = DeepSeekClient("test").translate(
                "必要な情報をすべて残したまま翻訳します。",
                "full_ja_zh",
            )

        self.assertEqual(len(payloads), 1)
        prompt = payloads[0]["messages"][0]["content"]
        self.assertIn("日文转中文", prompt)
        self.assertIn("只输出完整中文译文", prompt)
        self.assertIn("不加入第二语言提示", prompt)
        self.assertEqual(result.mode, "full_ja_zh")
        self.assertEqual(result.text, "这是保留全部信息的完整中文译文。")


if __name__ == "__main__":
    unittest.main()
