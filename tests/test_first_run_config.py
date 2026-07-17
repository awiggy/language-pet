import unittest
from unittest.mock import patch

from src.desk_pet_v2 import MissingAPIKeyError
from src.qt_desk_pet import _ensure_api_key


class FirstRunConfigTests(unittest.TestCase):
    def test_missing_key_is_saved_from_dialog(self) -> None:
        with (
            patch(
                "src.qt_desk_pet.load_api_key",
                side_effect=MissingAPIKeyError("missing"),
            ),
            patch(
                "src.qt_desk_pet.QInputDialog.getText",
                return_value=("new-user-key", True),
            ),
            patch("src.qt_desk_pet.save_api_key") as save_key,
        ):
            self.assertTrue(_ensure_api_key())
            save_key.assert_called_once_with("new-user-key")

    def test_cancelled_dialog_does_not_save(self) -> None:
        with (
            patch(
                "src.qt_desk_pet.load_api_key",
                side_effect=MissingAPIKeyError("missing"),
            ),
            patch(
                "src.qt_desk_pet.QInputDialog.getText",
                return_value=("", False),
            ),
            patch("src.qt_desk_pet.QMessageBox.information"),
            patch("src.qt_desk_pet.save_api_key") as save_key,
        ):
            self.assertFalse(_ensure_api_key())
            save_key.assert_not_called()

    def test_unreadable_config_shows_visible_error(self) -> None:
        with (
            patch(
                "src.qt_desk_pet.load_api_key",
                side_effect=OSError("config unavailable"),
            ),
            patch("src.qt_desk_pet.QMessageBox.critical") as show_error,
            patch("src.qt_desk_pet.QInputDialog.getText") as show_input,
        ):
            self.assertFalse(_ensure_api_key())
            show_error.assert_called_once()
            show_input.assert_not_called()


if __name__ == "__main__":
    unittest.main()
