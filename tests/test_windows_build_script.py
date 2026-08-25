import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WindowsBuildScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.script = (ROOT / "build_windows_exe.bat").read_text(encoding="utf-8")
        cls.lower_script = cls.script.lower()

    def test_build_always_uses_unique_short_temp_root_and_fresh_venv(self) -> None:
        self.assertIn("tempfile.gettempdir()", self.script)
        self.assertIn("'lp-' + secrets.token_hex(4)", self.script)
        self.assertIn('set "BUILD_VENV=%BUILD_ROOT%\\venv"', self.script)
        self.assertIn('-m venv "%BUILD_VENV%"', self.script)
        self.assertNotIn('set "build_venv=.build-venv', self.lower_script)
        self.assertNotIn('-m venv .build-venv', self.lower_script)

    def test_source_copy_is_an_explicit_allowlist(self) -> None:
        copied_sources = set(
            re.findall(r'copy /Y "%ORIGINAL_ROOT%([^\"]+)"', self.script)
        )
        self.assertEqual(
            copied_sources,
            {
                ".env.example",
                "language_pet.spec",
                "LICENSE",
                "README-WINDOWS.md",
                "TESTING-WINDOWS.md",
                "COPY-DIAGNOSTICS.bat",
                "copy-diagnostics.ps1",
                "requirements.txt",
                "requirements-build.txt",
                "src\\desk_pet_v2.py",
                "src\\clipboard_history.py",
                "src\\global_hotkey.py",
                "src\\ocr_backend.py",
                "src\\qt_desk_pet.py",
            },
        )
        for forbidden in ("xcopy", "robocopy"):
            self.assertNotIn(forbidden, self.lower_script)
        for excluded in (
            ".env,",
            "config.env",
            ".git",
            "memory.md",
            ".venv",
            ".build-venv",
            "build,",
            "dist,",
            "__pycache__",
            "*.pyc",
            "*.log",
            "*.pid",
        ):
            self.assertIn(excluded, self.lower_script)

    def test_builds_onedir_and_uses_python_zipfile(self) -> None:
        self.assertIn("%LP_PACKAGE_DIR%\\_internal", self.script)
        self.assertIn("import os,zipfile", self.script)
        self.assertNotIn("compress-archive", self.lower_script)
        self.assertIn("README-WINDOWS.md", self.script)
        self.assertIn("TESTING-WINDOWS.md", self.script)
        self.assertIn("COPY-DIAGNOSTICS.bat", self.script)

    def test_zip_and_full_log_return_to_original_dist_before_cleanup(self) -> None:
        zip_copy = self.script.index(
            'copy /Y "%LP_ZIP_PATH%" "%ORIGINAL_DIST%\\%ZIP_NAME%"'
        )
        log_copy = self.script.index(
            'copy /Y "%BUILD_LOG%" "%ORIGINAL_DIST%\\%LOG_NAME%"'
        )
        cleanup = self.script.index("shutil.rmtree(p)")
        self.assertLess(zip_copy, cleanup)
        self.assertLess(log_copy, cleanup)
        self.assertIn("Temporary files kept for diagnosis", self.script)


if __name__ == "__main__":
    unittest.main()
