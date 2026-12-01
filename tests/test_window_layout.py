import unittest

from gogogo.window_layout import workspace_window, split_position


class WorkspaceWindowTests(unittest.TestCase):
    def test_single_window_fits_screen_and_keeps_board_larger_than_log(self):
        for width, height in ((1024, 768), (1280, 800), (1440, 900), (1920, 1080), (2560, 1440)):
            with self.subTest(screen=(width, height)):
                window = workspace_window(width, height)
                self.assertGreaterEqual(window.x, 0)
                self.assertLessEqual(window.x + window.width, width - 16)
                self.assertLess(window.y + window.height + 32, height)
                board = split_position(window.width)
                log = window.width - board - 7
                self.assertGreaterEqual(board, 520)
                self.assertGreaterEqual(log, 340)
                self.assertGreater(board, log)
