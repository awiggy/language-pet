import sys
import unittest

from src.global_hotkey import (
    MAC_CONTROL_KEY,
    MAC_HISTORY_HOTKEY_LABEL,
    MAC_HISTORY_KEY_CODE,
    MAC_OPTION_KEY,
    MAC_SCREENSHOT_HOTKEY_LABEL,
    MAC_SCREENSHOT_KEY_CODE,
    GlobalScreenshotHotkey,
    GlobalClipboardHistoryHotkey,
)


class GlobalHotkeyDefinitionTests(unittest.TestCase):
    def test_macos_shortcut_definition_is_control_option_o(self) -> None:
        self.assertEqual(MAC_SCREENSHOT_HOTKEY_LABEL, "⌃⌥O")
        self.assertEqual(MAC_SCREENSHOT_KEY_CODE, 31)
        self.assertEqual(MAC_CONTROL_KEY, 1 << 12)
        self.assertEqual(MAC_OPTION_KEY, 1 << 11)

    def test_macos_history_shortcut_definition_is_control_option_k(self) -> None:
        self.assertEqual(MAC_HISTORY_HOTKEY_LABEL, "⌃⌥K")
        self.assertEqual(MAC_HISTORY_KEY_CODE, 40)

    @unittest.skipIf(sys.platform == "darwin", "Avoid registering a real macOS hotkey in tests")
    def test_non_macos_backend_does_not_claim_global_support(self) -> None:
        hotkey = GlobalScreenshotHotkey()
        self.assertFalse(hotkey.available)
        hotkey.close()

        history_hotkey = GlobalClipboardHistoryHotkey()
        self.assertFalse(history_hotkey.available)
        history_hotkey.close()


if __name__ == "__main__":
    unittest.main()
