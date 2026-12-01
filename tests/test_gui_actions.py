"""不创建桌面窗口，核验新对局确认边界是否保留原棋局。"""
import unittest
from unittest.mock import Mock, patch

from gogogo.controller import CommandController
from gogogo.model import Board, Stone

try:
    from gogogo.gui import GuiClient
except ImportError:
    GuiClient = None


@unittest.skipIf(GuiClient is None, "此 Python 未安装可选的 Tk 模块")
class NewGameConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.controller = CommandController()
        for command in ('new go 8', 'play 1 1', 'undo', 'play 2 2', 'legal'):
            self.controller.execute(command)
        self.controller.trace.clear()
        self.gui = GuiClient.__new__(GuiClient)
        self.gui.client = self.controller
        self.gui.snapshot = self.controller.snapshot
        self.gui.root = object()
        self.gui.refresh = Mock()

    def test_cancel_replacement_preserves_game_and_does_not_call_backend(self):
        before, points = self.controller.snapshot, self.controller.legal_points
        with patch('gogogo.gui.messagebox.askyesno', return_value=False) as confirm:
            self.gui.dispatch('new gomoku 9')
        confirm.assert_called_once()
        self.assertEqual(self.controller.snapshot, before)
        self.assertEqual(self.controller.legal_points, points)
        self.assertTrue(all(event.layer == 'CLIENT' for event in self.controller.trace.events))

    def test_confirm_replacement_starts_another_game_without_resigning(self):
        self.assertIsNone(self.controller.snapshot.state.outcome)
        with patch('gogogo.gui.messagebox.askyesno', return_value=True) as confirm:
            self.gui.dispatch('new gomoku 9')
        confirm.assert_called_once()
        result = self.controller.snapshot
        self.assertEqual(result.rules.key, 'gomoku')
        self.assertEqual(result.state.board, Board.empty(9))
        self.assertEqual(result.state.turn, Stone.BLACK)
        self.assertEqual(result.undo_remaining, 3)
        self.assertEqual(result.events, ())
        self.assertIsNone(self.controller.legal_points)
