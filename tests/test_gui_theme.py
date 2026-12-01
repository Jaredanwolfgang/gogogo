import unittest

from gogogo.controller import CommandController
from gogogo.gui_theme import palette_for


class TurnThemeTests(unittest.TestCase):
    def test_turn_error_undo_and_result_theme_follow_backend(self):
        c = CommandController()
        self.assertEqual(palette_for(c.snapshot).key, 'ready')
        c.execute('new go 8')
        self.assertEqual(palette_for(c.snapshot).key, 'black')
        c.execute('play 1 1')
        self.assertEqual(palette_for(c.snapshot).key, 'white')
        c.execute('play 1 1')
        self.assertEqual(palette_for(c.snapshot).key, 'white')
        c.execute('undo')
        self.assertEqual(palette_for(c.snapshot).key, 'black')
        c.execute('resign')
        self.assertEqual(palette_for(c.snapshot).key, 'white')
        c.execute('undo')
        self.assertEqual(palette_for(c.snapshot).key, 'black')
