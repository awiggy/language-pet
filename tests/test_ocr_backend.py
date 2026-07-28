from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.ocr_backend import MacVisionOcrBackend, OcrError


class MacVisionOcrBackendTests(unittest.TestCase):
    def test_language_codes_are_ordered_and_deduplicated(self) -> None:
        self.assertEqual(
            MacVisionOcrBackend._language_codes(["ja", "zh", "ja", "unknown"]),
            ["ja-JP", "zh-Hans"],
        )

    def test_parse_payload_clamps_confidence(self) -> None:
        result = MacVisionOcrBackend._parse_payload(
            '{"text":" hello ","confidence":1.4,"line_count":2}'
        )
        self.assertEqual(result.text, "hello")
        self.assertEqual(result.confidence, 1.0)
        self.assertEqual(result.line_count, 2)
        self.assertEqual(result.backend, "macos-vision")

    def test_invalid_payload_is_rejected(self) -> None:
        with self.assertRaises(OcrError):
            MacVisionOcrBackend._parse_payload("not json")

    def test_recognize_uses_ephemeral_png_and_parses_helper_result(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            helper = Path(temp_dir) / "vision-helper"
            helper.write_text("placeholder", encoding="utf-8")
            helper.chmod(0o700)
            observed_image: list[Path] = []

            def fake_run(arguments, **_kwargs):
                image_path = Path(arguments[1])
                self.assertTrue(image_path.is_file())
                self.assertEqual(image_path.read_bytes(), b"png-data")
                self.assertEqual(arguments[2], "en-US,zh-Hans")
                observed_image.append(image_path)
                return SimpleNamespace(
                    returncode=0,
                    stdout='{"text":"Hello","confidence":0.8,"line_count":1}',
                    stderr="",
                )

            backend = MacVisionOcrBackend(helper_path=helper)
            with patch("src.ocr_backend.sys.platform", "darwin"), patch(
                "src.ocr_backend.subprocess.run",
                side_effect=fake_run,
            ):
                result = backend.recognize_png(b"png-data", ["en", "zh"])

            self.assertEqual(result.text, "Hello")
            self.assertEqual(result.confidence, 0.8)
            self.assertTrue(observed_image)
            self.assertFalse(observed_image[0].exists())

    def test_low_confidence_short_multilingual_result_uses_best_single_language(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            helper = Path(temp_dir) / "vision-helper"
            helper.write_text("placeholder", encoding="utf-8")
            helper.chmod(0o700)
            observed_languages: list[str] = []

            def fake_run(arguments, **_kwargs):
                languages = arguments[2]
                observed_languages.append(languages)
                if languages == "ko-KR":
                    payload = (
                        '{"text":"저녁 안내 투어는 19시 10분에 시작합니다.",'
                        '"confidence":0.92,"line_count":1}'
                    )
                else:
                    payload = '{"text":"한","confidence":0.3,"line_count":1}'
                return SimpleNamespace(returncode=0, stdout=payload, stderr="")

            backend = MacVisionOcrBackend(helper_path=helper)
            with patch("src.ocr_backend.sys.platform", "darwin"), patch(
                "src.ocr_backend.subprocess.run",
                side_effect=fake_run,
            ):
                result = backend.recognize_png(
                    b"png-data",
                    ["zh", "en", "ja", "ko", "fr"],
                )

            self.assertIn("저녁 안내 투어", result.text)
            self.assertEqual(result.confidence, 0.92)
            self.assertEqual(observed_languages[0], "zh-Hans,en-US,ja-JP,ko-KR,fr-FR")
            self.assertIn("ko-KR", observed_languages[1:])
            self.assertEqual(len(observed_languages), 6)


if __name__ == "__main__":
    unittest.main()
