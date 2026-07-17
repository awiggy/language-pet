import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src import desk_pet_v2


class RuntimeConfigTests(unittest.TestCase):
    def test_saved_user_key_is_loaded_without_project_env(self) -> None:
        with TemporaryDirectory() as project_dir, TemporaryDirectory() as config_dir:
            project_root = Path(project_dir)
            user_config = Path(config_dir)
            user_env = user_config / "config.env"
            with (
                patch.object(desk_pet_v2, "PROJECT_ROOT", project_root),
                patch.object(desk_pet_v2, "USER_CONFIG_DIR", user_config),
                patch.object(desk_pet_v2, "USER_ENV_PATH", user_env),
                patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}),
            ):
                saved_path = desk_pet_v2.save_api_key("test-key-value")
                self.assertEqual(saved_path, user_env)
                self.assertEqual(desk_pet_v2.load_api_key(), "test-key-value")
                self.assertNotIn("test-key-value", str(project_root))

    def test_project_env_still_precedes_user_config(self) -> None:
        with TemporaryDirectory() as project_dir, TemporaryDirectory() as config_dir:
            project_root = Path(project_dir)
            user_env = Path(config_dir) / "config.env"
            (project_root / ".env").write_text(
                "DEEPSEEK_API_KEY=project-key\n",
                encoding="utf-8",
            )
            user_env.write_text("DEEPSEEK_API_KEY=user-key\n", encoding="utf-8")
            with (
                patch.object(desk_pet_v2, "PROJECT_ROOT", project_root),
                patch.object(desk_pet_v2, "USER_ENV_PATH", user_env),
                patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}),
            ):
                self.assertEqual(desk_pet_v2.load_api_key(), "project-key")

    def test_empty_key_is_rejected(self) -> None:
        with self.assertRaises(desk_pet_v2.MissingAPIKeyError):
            desk_pet_v2.save_api_key("   ")

    def test_multiline_key_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            desk_pet_v2.save_api_key("first-line\nsecond-line")


if __name__ == "__main__":
    unittest.main()
