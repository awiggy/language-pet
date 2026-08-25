import unittest

from src.clipboard_history import ClipboardHistoryStore, is_probable_url_clipboard


class ClipboardHistoryStoreTests(unittest.TestCase):
    def test_newest_first_deduplicates_and_caps_entries(self) -> None:
        store = ClipboardHistoryStore(max_items=3)
        store.add("one", "en", captured_at=1)
        store.add("two", "en", captured_at=2)
        store.add("three", "en", captured_at=3)
        refreshed = store.add("one", "en", captured_at=4)
        self.assertIsNotNone(refreshed)
        self.assertEqual([entry.text for entry in store.entries], ["one", "three", "two"])
        store.add("four", "en", captured_at=5)
        self.assertEqual([entry.text for entry in store.entries], ["four", "one", "three"])

    def test_search_delete_and_clear(self) -> None:
        store = ClipboardHistoryStore()
        chinese = store.add("普通中文内容", "zh")
        store.add("English note", "en")
        self.assertEqual([entry.language for entry in store.search("note")], ["en"])
        self.assertTrue(store.delete(chinese.entry_id))
        self.assertFalse(store.delete(chinese.entry_id))
        store.clear()
        self.assertEqual(store.entries, ())

    def test_urls_are_recognized_for_local_only_history(self) -> None:
        self.assertTrue(is_probable_url_clipboard("https://example.com/page?id=2"))
        self.assertTrue(is_probable_url_clipboard("www.example.com/path"))
        self.assertFalse(is_probable_url_clipboard("Read https://example.com today."))

    def test_ocr_source_kind_is_preserved_and_replaces_duplicate_copy(self) -> None:
        store = ClipboardHistoryStore()
        store.add("Recognized screenshot text", "en")
        entry = store.add(
            "Recognized screenshot text",
            "en",
            source_kind="ocr",
        )
        self.assertIsNotNone(entry)
        self.assertEqual(len(store.entries), 1)
        self.assertEqual(store.entries[0].source_kind, "ocr")


if __name__ == "__main__":
    unittest.main()
