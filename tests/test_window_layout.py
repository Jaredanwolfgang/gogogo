import unittest

from gogogo.window_layout import paired_windows


class PairedWindowTests(unittest.TestCase):
    def test_windows_fit_side_by_side_on_common_recording_screens(self):
        for width, height in ((1024, 768), (1280, 800), (1440, 900), (1920, 1080), (2560, 1440)):
            with self.subTest(screen=(width, height)):
                game, log = paired_windows(width, height)
                self.assertEqual(game.y, log.y)
                self.assertEqual(game.height, log.height)
                self.assertGreaterEqual(log.x, game.x + game.width + 12)
                self.assertLessEqual(log.x + log.width, width - 16)
                self.assertLess(game.y + game.height + 32, height)
                self.assertGreaterEqual(game.width, 560)
                self.assertGreaterEqual(log.width, 400)
