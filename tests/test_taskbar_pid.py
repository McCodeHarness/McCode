import unittest

from mccode.taskbar_pid import match_buttons


def window(hwnd, title, exe="notepad.exe", pid=100):
    return {"hwnd": hwnd, "pid": pid, "title": title, "exe": exe}


class MatchButtonsTests(unittest.TestCase):
    def test_exact_title_match(self):
        buttons = [("one.txt - Notepad", 10, 20, 70, 60)]
        windows = [
            window(101, "one.txt - Notepad"),
            window(102, "two.txt - Notepad"),
        ]

        self.assertEqual(match_buttons(buttons, windows), [((10, 20, 70, 60), [101])])

    def test_exact_title_is_case_and_whitespace_insensitive(self):
        buttons = [("  ONE.TXT   - NOTEPAD  ", 1, 2, 3, 4)]
        windows = [window(101, "one.txt - Notepad")]

        self.assertEqual(match_buttons(buttons, windows), [((1, 2, 3, 4), [101])])

    def test_exe_stem_match_supports_grouped_button(self):
        buttons = [("Notepad", 10, 20, 70, 60)]
        windows = [
            window(101, "one.txt - Notepad", pid=100),
            window(102, "two.txt - Notepad", pid=101),
            window(103, "Browser tab - Google Chrome", exe="chrome.exe", pid=200),
        ]

        self.assertEqual(match_buttons(buttons, windows), [((10, 20, 70, 60), [101, 102])])

    def test_repeated_title_suffix_can_identify_grouped_application(self):
        buttons = [("Google Chrome", 5, 6, 50, 40)]
        windows = [
            window(201, "Example - Google Chrome", exe="chrome.exe", pid=200),
            window(202, "Other - Google Chrome", exe="chrome.exe", pid=201),
        ]

        self.assertEqual(match_buttons(buttons, windows), [((5, 6, 50, 40), [201, 202])])

    def test_exact_title_takes_precedence_over_application_token(self):
        buttons = [("Notepad", 0, 1, 40, 30)]
        windows = [
            window(301, "Notepad", exe="editor.exe", pid=300),
            window(302, "one.txt - Notepad", exe="notepad.exe", pid=301),
        ]

        self.assertEqual(match_buttons(buttons, windows), [((0, 1, 40, 30), [301])])

    def test_identical_titles_remain_candidates_instead_of_guessing(self):
        buttons = [("Untitled", 0, 0, 30, 30)]
        windows = [
            window(401, "Untitled", exe="alpha.exe", pid=400),
            window(402, "Untitled", exe="beta.exe", pid=500),
        ]

        self.assertEqual(match_buttons(buttons, windows), [((0, 0, 30, 30), [401, 402])])

    def test_arbitrary_substrings_do_not_match(self):
        buttons = [("note", 0, 0, 30, 30), ("pad", 30, 0, 60, 30)]
        windows = [window(501, "one.txt - Notepad")]

        self.assertEqual(
            match_buttons(buttons, windows),
            [((0, 0, 30, 30), []), ((30, 0, 60, 30), [])],
        )

    def test_every_button_preserves_order_and_rectangle(self):
        buttons = [("Missing", 9, 8, 7, 6), ("Notepad", 5, 4, 3, 2)]
        windows = [window(601, "one.txt - Notepad")]

        self.assertEqual(
            match_buttons(buttons, windows),
            [((9, 8, 7, 6), []), ((5, 4, 3, 2), [601])],
        )


if __name__ == "__main__":
    unittest.main()
