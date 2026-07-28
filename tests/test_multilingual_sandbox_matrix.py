import json
import unittest
from unittest.mock import patch

from src.desk_pet_v2 import DeepSeekClient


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


class MultilingualSandboxMatrixTests(unittest.TestCase):
    def run_translation(self, mode: str, source: str, response: str):
        payloads: list[dict] = []

        def fake_urlopen(request, timeout):
            del timeout
            payloads.append(json.loads(request.data))
            return FakeResponse(response)

        with patch("src.desk_pet_v2.urllib.request.urlopen", fake_urlopen):
            result = DeepSeekClient("sandbox-key").translate(source, mode)
        return result, payloads

    def test_five_language_quick_matrix_uses_one_structured_request_each(self) -> None:
        cases = (
            (
                "quick_en_zh_aux_ko",
                "A good tool protects reading momentum.",
                "好用的工具能维持阅读节奏。",
                '"protects reading momentum"은 독서의 흐름을 지킨다는 뜻입니다.',
            ),
            (
                "quick_zh_en_aux_fr",
                "好工具能减少阅读过程中的中断。",
                "A good tool can reduce interruptions while reading.",
                '[[AUX_FR]] « 减少中断 » signifie préserver la continuité de la lecture.',
            ),
            (
                "quick_ja_ko_aux_zh",
                "良い道具は読書の流れを守ります。",
                "좋은 도구는 독서의 흐름을 지켜 줍니다.",
                "“読書の流れ”表示阅读过程的连续性。",
            ),
            (
                "quick_ko_fr_aux_en",
                "좋은 도구는 독서의 흐름을 지켜 줍니다.",
                "Un bon outil préserve la continuité de la lecture.",
                '[[AUX_EN]] "독서의 흐름" means the continuity of reading.',
            ),
            (
                "quick_fr_ja_aux_ko",
                "Un bon outil protège la continuité de la lecture.",
                "良い道具は読書の流れを守ります。",
                "« continuité »는 흐름이 끊기지 않는다는 뜻입니다.",
            ),
        )

        for mode, source, translation, support in cases:
            with self.subTest(mode=mode):
                response = json.dumps(
                    {"translation": translation, "support": support},
                    ensure_ascii=False,
                )
                result, payloads = self.run_translation(mode, source, response)
                self.assertEqual(len(payloads), 1)
                self.assertEqual(
                    payloads[0]["response_format"],
                    {"type": "json_object"},
                )
                self.assertEqual(payloads[0]["temperature"], 0.0)
                self.assertTrue(result.cacheable)
                self.assertIn(translation, result.text)

    def test_five_language_detail_matrix_uses_one_plain_request_each(self) -> None:
        cases = (
            (
                "paragraph_en_zh_aux_ko",
                "A good tool protects reading momentum and reduces interruptions.",
                (
                    "概览：这段说明工具如何保护阅读节奏。\n"
                    "结构：先提出作用，再说明结果。\n"
                    '关键句："protects reading momentum" 强调维持连续性。\n'
                    '语言辅助："reading momentum" — 독서의 흐름을 이어 가는 힘이라는 뜻입니다.'
                ),
            ),
            (
                "paragraph_zh_en_aux_fr",
                "好工具不会代替阅读，而是在理解受阻时提供及时帮助。",
                (
                    "Overview: The paragraph explains when a reading tool should help.\n"
                    "Structure: It contrasts replacement with timely assistance.\n"
                    'Key sentence: "及时帮助" means help at the moment it is needed.\n'
                    "Language support: [[AUX_FR]]\n"
                    "及时帮助 — Cette expression signifie une aide fournie au bon moment."
                ),
            ),
            (
                "paragraph_ja_ko_aux_zh",
                "良い道具は作業を邪魔せず、必要な時だけ支援します。",
                (
                    "개요：좋은 도구가 필요한 순간에만 돕는다는 내용입니다.\n"
                    "구조：방해하지 않는 원칙과 지원 시점을 설명합니다.\n"
                    "핵심 문장：「必要な時だけ」는 지원의 경계를 보여 줍니다.\n"
                    "언어 도움：「作業を邪魔せず」 — 表示工具不应打断正在进行的任务。"
                ),
            ),
            (
                "paragraph_ko_fr_aux_en",
                "좋은 도구는 사용자의 흐름을 방해하지 않고 필요한 순간에만 도움을 줍니다.",
                (
                    "Aperçu : Le passage décrit une aide discrète et ponctuelle.\n"
                    "Structure : Il présente d’abord la continuité, puis le moment d’intervention.\n"
                    "Phrase clé : « 필요한 순간에만 » limite clairement l’assistance.\n"
                    "Aide linguistique : [[AUX_EN]]\n"
                    '"필요한 순간" — This expression means the moment when help is actually needed.'
                ),
            ),
            (
                "paragraph_fr_ja_aux_ko",
                "Un bon outil intervient seulement lorsque la lecture devient difficile.",
                (
                    "概要：読書が難しくなった時だけ支援する道具を説明しています。\n"
                    "構成：支援の条件を示し、その範囲を限定しています。\n"
                    "重要文：「seulement lorsque」は条件を限定する表現です。\n"
                    "言語サポート：「devient difficile」 — 읽기가 어려워지는 상황을 뜻합니다."
                ),
            ),
        )

        for mode, source, response in cases:
            with self.subTest(mode=mode):
                result, payloads = self.run_translation(mode, source, response)
                self.assertEqual(len(payloads), 1)
                self.assertNotIn("response_format", payloads[0])
                self.assertTrue(result.cacheable)
                self.assertNotIn("[[AUX_", result.text)

    def test_five_language_article_overview_matrix_uses_one_request_each(self) -> None:
        cases = (
            (
                "article_overview_en_zh_aux_ko",
                "A long article explains how a community map became a shared planning tool.",
                (
                    "## 主旨\n文章说明社区地图如何成为共同规划工具。\n\n"
                    "## 结构\n先介绍旧地图，再说明居民如何共同更新。\n\n"
                    "## 重点\n- 地图会随反馈调整。\n- 日期和路线必须保留。\n\n"
                    "## 辅助提示\n"
                    "- shared planning — 주민들이 함께 계획을 세우는 방식입니다."
                ),
            ),
            (
                "article_overview_zh_en_aux_fr",
                "一篇长文说明社区如何共同维护一张会持续更新的地图。",
                (
                    "## Main idea\nThe article explains a map maintained by the community.\n\n"
                    "## Structure\nIt moves from the old process to shared updates.\n\n"
                    "## Key points\n- Residents verify changes.\n- Dates remain visible.\n\n"
                    "## Language note\n[[AUX_FR]]\n"
                    "- 共同维护 — Cela signifie que les habitants assurent ensemble la mise à jour."
                ),
            ),
            (
                "article_overview_ja_ko_aux_zh",
                "長い記事は、地域の地図が共同計画の道具へ変わった経緯を説明します。",
                (
                    "## 주제\n글은 지역 지도가 공동 계획 도구로 바뀐 과정을 설명합니다.\n\n"
                    "## 구조\n기존 방식과 주민 참여를 차례로 보여 줍니다.\n\n"
                    "## 핵심\n- 변경 사항을 검토합니다.\n- 날짜를 유지합니다.\n\n"
                    "## 보조 메모\n"
                    "- 共同計画 — 表示居民一起讨论并调整方案。"
                ),
            ),
            (
                "article_overview_ko_fr_aux_en",
                "긴 글은 지역 지도가 주민들의 공동 계획 도구로 발전한 과정을 설명합니다.",
                (
                    "## Idée principale\nL’article décrit une carte gérée en commun.\n\n"
                    "## Structure\nIl oppose l’ancien système aux mises à jour partagées.\n\n"
                    "## Points clés\n- Les habitants vérifient les changements.\n- Les dates sont conservées.\n\n"
                    "## Note d’aide\n[[AUX_EN]]\n"
                    '- 공동 계획 — It means planning something together as a community.'
                ),
            ),
            (
                "article_overview_fr_ja_aux_ko",
                "Un long article explique comment une carte de quartier est devenue un outil collectif.",
                (
                    "## 主旨\n記事は地域地図が共同の道具になった経緯を説明します。\n\n"
                    "## 構成\n以前の方法と住民による更新を順に示します。\n\n"
                    "## 要点\n- 変更を確認します。\n- 日付を残します。\n\n"
                    "## 補助メモ\n"
                    "- outil collectif — 주민들이 함께 사용하는 도구라는 뜻입니다."
                ),
            ),
        )

        for mode, source, response in cases:
            with self.subTest(mode=mode):
                result, payloads = self.run_translation(mode, source, response)
                self.assertEqual(len(payloads), 1)
                self.assertTrue(result.cacheable)
                self.assertNotIn("[[AUX_", result.text)
                self.assertGreater(len(result.text), 30)

    def test_five_language_article_translation_matrix_is_complete_and_plain(self) -> None:
        cases = (
            ("article_translation_en_zh", "Keep the printed map nearby.", "把纸质地图放在手边。"),
            ("article_translation_zh_en", "请把纸质地图放在手边。", "Keep the printed map nearby."),
            ("article_translation_ja_ko", "印刷した地図を手元に置いてください。", "인쇄한 지도를 가까이에 두세요."),
            ("article_translation_ko_fr", "인쇄한 지도를 가까이에 두세요.", "Gardez la carte imprimée à portée de main."),
            ("article_translation_fr_ja", "Gardez la carte imprimée à portée de main.", "印刷した地図を手元に置いてください。"),
        )

        for mode, source, response in cases:
            with self.subTest(mode=mode):
                result, payloads = self.run_translation(mode, source, response)
                self.assertEqual(len(payloads), 1)
                self.assertEqual(result.text, response)
                self.assertNotIn("response_format", payloads[0])

    def test_article_difficulty_sandbox_keeps_primary_and_support_layers(self) -> None:
        response = (
            "## 핵심 표현\n"
            "- shared planning — 中文：共同规划；한국어：주민들이 함께 계획하는 방식입니다.\n\n"
            "## 핵심 문장\n"
            "- The map changed after review. — 中文：审核后地图发生改变；한국어：검토 뒤 지도가 바뀌었습니다.\n\n"
            "## 논리 단서\n"
            "- however — 中文：表示转折；한국어：앞내용과 반대되는 흐름을 나타냅니다."
        )
        result, payloads = self.run_translation(
            "article_difficulty_en_zh_aux_ko",
            "The map was useful. However, it changed after community review.",
            response,
        )
        self.assertEqual(len(payloads), 1)
        self.assertIn("中文", result.text)
        self.assertIn("한국어", result.text)
        self.assertEqual(payloads[0]["temperature"], 0.3)


if __name__ == "__main__":
    unittest.main()
