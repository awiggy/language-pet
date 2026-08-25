import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.desk_pet_v2 import (
    TranslationResult,
    is_probable_sensitive_or_non_language_clipboard,
)
from src.qt_desk_pet import QtDeskPet
from src.clipboard_history import ClipboardHistoryStore


class SensitiveClipboardFilterTests(unittest.TestCase):
    def test_high_confidence_sensitive_and_machine_strings_are_blocked(self) -> None:
        blocked = (
            "sk-1234567890abcdefghijklmnop",
            "Bearer eyJhbGciOiJIUzI1NiJ9.abc123456789==",
            "API_KEY=abcDEF1234567890xyz",
            "password=NeverLogThis123",
            "-----BEGIN PRIVATE KEY-----",
            "550e8400-e29b-41d4-a716-446655440000",
            "d2a57dc1d883fd21fb9951699df71cc7eec0d5641b241d6340eb7f8073e3cc9f",
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signature123",
            "QWxhZGRpbjpvcGVuIHNlc2FtZQ==",
            "apiKey1234567890",
            "API_KEY",
            "com.example.internal.package",
            "https://example.com/private/resource?id=123",
            "postgresql://reader:secret@example.internal/data",
            "user@example.com",
            "v3.2.2",
            "asdfghjklqwertyuiopzxcvbnm",
            "A1B2C3D4E5F6G7H8",
            "!!!!!!!!!!!!!!!!",
        )
        for text in blocked:
            with self.subTest(text=text):
                self.assertTrue(
                    is_probable_sensitive_or_non_language_clipboard(text)
                )

    def test_words_acronyms_and_natural_text_are_not_blocked(self) -> None:
        allowed = (
            "API",
            "SDK",
            "cache",
            "DeepSeek",
            "antidisestablishmentarianism",
            "well-being",
            "The API returns a response in two seconds.",
            "Version 2 is easier to use than version 1.",
            "C'est une phrase française naturelle.",
            "これは普通の日本語の文章です。",
            "这是需要翻译的自然中文句子。",
        )
        for text in allowed:
            with self.subTest(text=text):
                self.assertFalse(
                    is_probable_sensitive_or_non_language_clipboard(text)
                )

    def test_sensitive_clipboard_returns_before_language_detection(self) -> None:
        pet = SimpleNamespace(last_clipboard_text="")
        token = "sk-1234567890abcdefghijklmnop"
        with patch("src.qt_desk_pet.detect_text_language") as detect_language:
            QtDeskPet._handle_clipboard_text(pet, token)
        detect_language.assert_not_called()
        self.assertEqual(pet.last_clipboard_text, token)

    def test_success_log_records_length_without_result_body(self) -> None:
        pet = SimpleNamespace(
            _finish_operation=lambda *_args: False,
            _show_bubble=lambda *_args: None,
        )
        private_result = "translated private clipboard content"
        with patch("src.qt_desk_pet.logging.info") as log_info:
            QtDeskPet._translation_succeeded(
                pet,
                TranslationResult("quick_en_zh", private_result),
                "source",
            )
        log_info.assert_called_once_with(
            "qt_translation_success mode=%s chars=%s",
            "quick_en_zh",
            len(private_result),
        )

    def test_auto_translate_off_accepts_natural_text_without_calling_api(self) -> None:
        pet = SimpleNamespace(
            auto_translate_enabled=False,
            last_clipboard_text="",
            latest_ocr_is_most_recent=True,
        )
        text = "This natural sentence should enter history without translation."
        with patch("src.qt_desk_pet.detect_text_language", return_value="en"), patch.object(
            QtDeskPet,
            "_start_translation",
        ) as start_translation:
            QtDeskPet._handle_clipboard_text(pet, text)
        start_translation.assert_not_called()
        self.assertEqual(pet.last_clipboard_text, text)
        self.assertFalse(pet.latest_ocr_is_most_recent)

    def test_history_records_natural_text_and_quarantines_urls_locally(self) -> None:
        pet = SimpleNamespace(
            clipboard_history_recording=True,
            clipboard_history=ClipboardHistoryStore(),
            _refresh_clipboard_history_dialog=lambda: None,
        )
        QtDeskPet._record_clipboard_history(pet, "This is an ordinary copied note.")
        QtDeskPet._record_clipboard_history(pet, "https://example.com/private")
        self.assertEqual(len(pet.clipboard_history.entries), 2)
        self.assertTrue(pet.clipboard_history.entries[0].local_only)
        self.assertFalse(pet.clipboard_history.entries[1].local_only)

    def test_history_rejects_sensitive_token(self) -> None:
        pet = SimpleNamespace(
            clipboard_history_recording=True,
            clipboard_history=ClipboardHistoryStore(),
            _refresh_clipboard_history_dialog=lambda: None,
        )
        QtDeskPet._record_clipboard_history(
            pet,
            "sk-1234567890abcdefghijklmnop",
        )
        self.assertEqual(pet.clipboard_history.entries, ())


if __name__ == "__main__":
    unittest.main()
