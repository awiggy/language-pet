import unittest

from src.desk_pet_v2 import is_probable_file_path_clipboard


class ClipboardPathFilterTests(unittest.TestCase):
    def test_ignores_windows_paths(self) -> None:
        self.assertTrue(
            is_probable_file_path_clipboard(
                r"C:\Users\reader\Documents\article.txt"
            )
        )
        self.assertTrue(is_probable_file_path_clipboard(r'"D:\项目及待办\英语助手"'))
        self.assertTrue(
            is_probable_file_path_clipboard(r"\\server\share\folder\file.pdf")
        )
        self.assertTrue(
            is_probable_file_path_clipboard("file:///C:/Profiles/reader/article.txt")
        )

    def test_ignores_macos_and_posix_paths(self) -> None:
        self.assertTrue(
            is_probable_file_path_clipboard(
                "/" + "Users/reader/Documents/article.txt"
            )
        )
        self.assertTrue(
            is_probable_file_path_clipboard("/" + "Volumes/shared/project")
        )
        self.assertTrue(is_probable_file_path_clipboard("~/Documents/article.txt"))

    def test_ignores_multiple_paths_only_when_every_line_is_a_path(self) -> None:
        copied_files = '"C:\\Users\\reader\\one.txt"\n"D:\\资料\\two.pdf"'
        self.assertTrue(is_probable_file_path_clipboard(copied_files))
        self.assertFalse(
            is_probable_file_path_clipboard(
                "/home/reader/article.txt\nPlease explain this document."
            )
        )

    def test_keeps_normal_reading_text(self) -> None:
        self.assertFalse(
            is_probable_file_path_clipboard(
                "Vitamin C: supports normal immune function."
            )
        )
        self.assertFalse(
            is_probable_file_path_clipboard(
                "The file is stored at /home/reader/article.txt."
            )
        )
        self.assertFalse(
            is_probable_file_path_clipboard("https://example.com/article")
        )


if __name__ == "__main__":
    unittest.main()
