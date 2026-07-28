"""Local OCR backends used by the screenshot translation flow.

V3.3-B deliberately stops after editable OCR preview.  This module never calls
the translation API and never persists the screenshot.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Iterable


VISION_LANGUAGE_CODES = {
    "zh": "zh-Hans",
    "en": "en-US",
    "ja": "ja-JP",
    "ko": "ko-KR",
    "fr": "fr-FR",
}


class OcrError(RuntimeError):
    """Raised when local OCR cannot produce a usable result."""


@dataclass(frozen=True)
class OcrResult:
    text: str
    confidence: float
    line_count: int
    backend: str


class OcrBackend:
    name = "unavailable"

    def recognize_png(
        self,
        png_bytes: bytes,
        languages: Iterable[str],
    ) -> OcrResult:
        raise OcrError("Local OCR is not available on this system yet.")


class MacVisionOcrBackend(OcrBackend):
    name = "macos-vision"

    def __init__(
        self,
        helper_path: Path | None = None,
        source_path: Path | None = None,
    ) -> None:
        project_root = Path(__file__).resolve().parents[1]
        self.source_path = source_path or project_root / "tools" / "macos_vision_ocr.m"
        self.helper_path = helper_path or (
            Path(tempfile.gettempdir()) / "language-pet-tools" / "macos_vision_ocr"
        )
        self._build_allowed = helper_path is None

    @staticmethod
    def _language_codes(languages: Iterable[str]) -> list[str]:
        codes: list[str] = []
        for language in languages:
            code = VISION_LANGUAGE_CODES.get(language)
            if code and code not in codes:
                codes.append(code)
        return codes

    @staticmethod
    def _parse_payload(payload: str) -> OcrResult:
        try:
            data = json.loads(payload)
            text = str(data.get("text", "")).strip()
            confidence = float(data.get("confidence", 0.0))
            line_count = int(data.get("line_count", 0))
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise OcrError("The local OCR helper returned an invalid result.") from exc
        return OcrResult(
            text=text,
            confidence=max(0.0, min(1.0, confidence)),
            line_count=max(0, line_count),
            backend=MacVisionOcrBackend.name,
        )

    @staticmethod
    def _recognized_units(text: str) -> int:
        return len(
            re.findall(
                r"[A-Za-zÀ-ÖØ-öø-ÿŒœÆæ0-9"
                r"\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff"
                r"\uac00-\ud7af]",
                text,
            )
        )

    @classmethod
    def _needs_single_language_fallback(cls, result: OcrResult) -> bool:
        # A short but clearly recognized word (for example, "Hello") is valid.
        # Retry only when the multilingual pass is both short and uncertain.
        return (
            result.confidence <= 0.4
            and cls._recognized_units(result.text) <= 12
        )

    @classmethod
    def _candidate_score(cls, result: OcrResult) -> tuple[float, int, int]:
        units = cls._recognized_units(result.text)
        return (
            units * max(result.confidence, 0.1),
            units,
            result.line_count,
        )

    def _ensure_helper(self) -> None:
        if self.helper_path.is_file() and os.access(self.helper_path, os.X_OK):
            if not self._build_allowed or self.helper_path.stat().st_mtime >= self.source_path.stat().st_mtime:
                return
        if not self._build_allowed:
            raise OcrError("The macOS local OCR helper is unavailable.")
        if not self.source_path.is_file():
            raise OcrError("The macOS local OCR source file is missing.")

        self.helper_path.parent.mkdir(parents=True, exist_ok=True)
        environment = os.environ.copy()
        environment["CLANG_MODULE_CACHE_PATH"] = str(
            Path(tempfile.gettempdir()) / "language-pet-clang-cache"
        )
        try:
            completed = subprocess.run(
                [
                    "clang",
                    "-fobjc-arc",
                    "-framework",
                    "Foundation",
                    "-framework",
                    "Vision",
                    "-framework",
                    "ImageIO",
                    "-framework",
                    "CoreGraphics",
                    str(self.source_path),
                    "-o",
                    str(self.helper_path),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
                env=environment,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise OcrError(f"Unable to build the macOS OCR helper: {exc}") from exc
        if completed.returncode != 0:
            detail = completed.stderr.strip() or "unknown compiler error"
            raise OcrError(f"Unable to build the macOS OCR helper: {detail}")

    def recognize_png(
        self,
        png_bytes: bytes,
        languages: Iterable[str],
    ) -> OcrResult:
        if sys.platform != "darwin":
            raise OcrError("macOS Vision OCR can only run on macOS.")
        self._ensure_helper()
        if not png_bytes:
            raise OcrError("The screenshot is empty.")

        language_codes = self._language_codes(languages)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                prefix="language-pet-ocr-",
                suffix=".png",
                delete=False,
            ) as temp_file:
                temp_file.write(png_bytes)
                temp_path = Path(temp_file.name)

            def run_helper(codes: list[str]) -> OcrResult:
                completed = subprocess.run(
                    [
                        str(self.helper_path),
                        str(temp_path),
                        ",".join(codes),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                if completed.returncode != 0:
                    detail = completed.stderr.strip() or "unknown Vision error"
                    raise OcrError(f"Local OCR failed: {detail}")
                return self._parse_payload(completed.stdout)

            result = run_helper(language_codes)
            if (
                len(language_codes) > 1
                and self._needs_single_language_fallback(result)
            ):
                candidates: list[tuple[str, OcrResult]] = [("multi", result)]
                for language_code in language_codes:
                    try:
                        candidates.append(
                            (language_code, run_helper([language_code]))
                        )
                    except OcrError:
                        logging.warning(
                            "ocr_single_language_candidate_failed language=%s",
                            language_code,
                        )
                selected_language, result = max(
                    candidates,
                    key=lambda item: self._candidate_score(item[1]),
                )
                logging.info(
                    "ocr_single_language_fallback selected=%s chars=%s confidence=%.3f candidates=%s",
                    selected_language,
                    len(result.text),
                    result.confidence,
                    len(candidates),
                )
        except subprocess.TimeoutExpired as exc:
            raise OcrError("Local OCR timed out.") from exc
        except OSError as exc:
            raise OcrError(f"Unable to start local OCR: {exc}") from exc
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
        return result


def create_default_ocr_backend() -> OcrBackend:
    if sys.platform == "darwin":
        return MacVisionOcrBackend()
    return OcrBackend()
