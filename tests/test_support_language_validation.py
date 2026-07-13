import json
import unittest
from unittest.mock import patch

from src.desk_pet_v2 import (
    DeepSeekClient,
    build_multilingual_article_overview_prompt,
    build_multilingual_paragraph_prompt,
    build_multilingual_quick_prompt,
    strip_support_validation_markers,
    support_language_payload_matches,
    support_note_explanation,
    support_section_explanations,
)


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


class SupportLanguageValidationTests(unittest.TestCase):
    def run_translation(self, mode: str, source: str, responses: list[str]):
        payloads: list[dict] = []

        def fake_urlopen(request, timeout):
            del timeout
            payloads.append(json.loads(request.data))
            return FakeResponse(responses[len(payloads) - 1])

        with patch("src.desk_pet_v2.urllib.request.urlopen", fake_urlopen):
            result = DeepSeekClient("test").translate(source, mode)
        return result, payloads

    def test_latin_language_matrix(self) -> None:
        cases = (
            (
                '[[AUX_EN]] "progressive disclosure" means information is revealed gradually.',
                "en",
                True,
            ),
            (
                "[[AUX_FR]] « progressive disclosure » signifie que les informations sont révélées progressivement.",
                "fr",
                True,
            ),
            (
                '[[AUX_FR]] "progressive disclosure" means information is revealed gradually.',
                "fr",
                False,
            ),
            (
                "[[AUX_EN]] « progressive disclosure » signifie que les informations sont révélées progressivement.",
                "en",
                False,
            ),
        )
        for raw, language, expected in cases:
            with self.subTest(raw=raw, language=language):
                self.assertEqual(
                    support_language_payload_matches(
                        raw,
                        support_note_explanation(raw),
                        language,
                    ),
                    expected,
                )

    def test_section_markers_and_actual_language_must_both_match(self) -> None:
        english = (
            "[[AUX_EN]]\n"
            "- friction — It means a point where the task becomes harder.\n"
            "- momentum — It refers to continued progress."
        )
        french = (
            "[[AUX_FR]]\n"
            "- friction — Cela désigne un moment où la tâche devient plus difficile.\n"
            "- momentum — Cela signifie la continuité du progrès."
        )
        self.assertTrue(
            support_language_payload_matches(
                english,
                support_section_explanations(english),
                "en",
            )
        )
        self.assertFalse(
            support_language_payload_matches(
                english,
                support_section_explanations(english),
                "fr",
            )
        )
        self.assertTrue(
            support_language_payload_matches(
                french,
                support_section_explanations(french),
                "fr",
            )
        )
        self.assertNotIn("[[AUX_", strip_support_validation_markers(french))

    def test_all_support_prompt_layers_request_markers(self) -> None:
        builders = (
            build_multilingual_quick_prompt,
            build_multilingual_paragraph_prompt,
            build_multilingual_article_overview_prompt,
        )
        for builder in builders:
            with self.subTest(builder=builder.__name__, language="en"):
                self.assertIn("[[AUX_EN]]", builder("ja", "zh", "en"))
            with self.subTest(builder=builder.__name__, language="fr"):
                self.assertIn("[[AUX_FR]]", builder("ja", "zh", "fr"))

    def test_article_wrong_french_body_is_repaired_once(self) -> None:
        initial = (
            "## 主旨\n概要です。\n\n"
            "## 構成\n構造です。\n\n"
            "## 要点\n要点です。\n\n"
            "## 補助メモ\n[[AUX_FR]]\n"
            "friction — It means a point where the task becomes harder."
        )
        repaired = (
            "[[AUX_FR]]\n"
            "friction — Cela désigne un moment où la tâche devient plus difficile.\n"
            "momentum — Cela signifie la continuité du progrès."
        )
        result, payloads = self.run_translation(
            "article_overview_en_ja_aux_fr",
            "Good tools protect reading momentum.",
            [initial, repaired],
        )
        self.assertEqual(len(payloads), 2)
        self.assertTrue(result.cacheable)
        self.assertIn("Cela désigne", result.text)
        self.assertNotIn("It means", result.text)
        self.assertNotIn("[[AUX_", result.text)

    def test_quick_wrong_english_body_is_repaired_once(self) -> None:
        initial = (
            "翻译：便利な道具は読書の流れを守ります。\n"
            "要点：[[AUX_EN]] Cela signifie que le lecteur continue sans interruption."
        )
        repaired = (
            '[[AUX_EN]] "reading flow" means the reader can continue '
            "without interruption."
        )
        result, payloads = self.run_translation(
            "quick_fr_ja_aux_en",
            "Un bon outil protège le rythme de lecture.",
            [initial, repaired],
        )
        self.assertEqual(len(payloads), 2)
        self.assertTrue(result.cacheable)
        self.assertIn("means the reader can continue", result.text)
        self.assertNotIn("Cela signifie", result.text)
        self.assertNotIn("[[AUX_", result.text)


if __name__ == "__main__":
    unittest.main()
