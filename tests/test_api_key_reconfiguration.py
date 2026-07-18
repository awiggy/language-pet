import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.qt_desk_pet import QtDeskPet, SUPPORTED_LANGUAGES, UI_TEXT


class APIKeyReconfigurationTests(unittest.TestCase):
    def make_pet(self):
        return SimpleNamespace(
            pet=object(),
            interface_language="en",
            client=SimpleNamespace(api_key="old-key"),
        )

    def test_all_interface_languages_have_complete_copy(self) -> None:
        required = {
            "menu_reconfigure_key",
            "api_key_title",
            "api_key_prompt",
            "api_key_empty",
            "api_key_success",
            "api_key_failure",
        }
        for language in SUPPORTED_LANGUAGES:
            with self.subTest(language=language):
                self.assertTrue(required <= UI_TEXT[language].keys())
                self.assertTrue(all(UI_TEXT[language][key] for key in required))

    def test_cancel_keeps_existing_key(self) -> None:
        pet = self.make_pet()
        with (
            patch("src.qt_desk_pet.QInputDialog.getText", return_value=("", False)),
            patch("src.qt_desk_pet.save_api_key") as save_key,
        ):
            QtDeskPet._reconfigure_api_key(pet)
        save_key.assert_not_called()
        self.assertEqual(pet.client.api_key, "old-key")

    def test_empty_value_keeps_existing_key(self) -> None:
        pet = self.make_pet()
        with (
            patch("src.qt_desk_pet.QInputDialog.getText", return_value=("   ", True)),
            patch("src.qt_desk_pet.QMessageBox.warning") as warning,
            patch("src.qt_desk_pet.save_api_key") as save_key,
        ):
            QtDeskPet._reconfigure_api_key(pet)
        save_key.assert_not_called()
        warning.assert_called_once()
        self.assertEqual(pet.client.api_key, "old-key")

    def test_success_saves_and_updates_running_client(self) -> None:
        pet = self.make_pet()
        with (
            patch(
                "src.qt_desk_pet.QInputDialog.getText",
                return_value=("  new-key  ", True),
            ),
            patch("src.qt_desk_pet.QMessageBox.information") as information,
            patch("src.qt_desk_pet.save_api_key") as save_key,
        ):
            QtDeskPet._reconfigure_api_key(pet)
        save_key.assert_called_once_with("new-key")
        information.assert_called_once()
        self.assertEqual(pet.client.api_key, "new-key")

    def test_save_failure_keeps_existing_key(self) -> None:
        pet = self.make_pet()
        with (
            patch(
                "src.qt_desk_pet.QInputDialog.getText",
                return_value=("new-key", True),
            ),
            patch("src.qt_desk_pet.QMessageBox.critical") as critical,
            patch("src.qt_desk_pet.save_api_key", side_effect=OSError("disk full")),
        ):
            QtDeskPet._reconfigure_api_key(pet)
        critical.assert_called_once()
        self.assertEqual(pet.client.api_key, "old-key")


if __name__ == "__main__":
    unittest.main()
