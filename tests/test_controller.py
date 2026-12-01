import unittest
from dataclasses import FrozenInstanceError

from gogogo.cli import ConsoleClient
from gogogo.controller import CommandController
from gogogo.gui_view import game_overview


class ControllerTests(unittest.TestCase):
    def test_cli_and_shared_controller_use_same_contract(self):
        console, controller = ConsoleClient(), CommandController()
        for line in ('new go 8', 'play 2 3', 'play 2 3', 'undo', 'hints off', 'help', 'quit'):
            self.assertEqual(console.execute(line), controller.execute(line))
            self.assertEqual(console.snapshot, controller.snapshot)
            self.assertEqual(console.hints, controller.hints)
            self.assertEqual(console.running, controller.running)

    def test_snapshot_is_immutable_and_not_a_live_session(self):
        controller = CommandController()
        self.assertIsNone(controller.snapshot)
        controller.execute('new gomoku 8')
        controller.execute('play 2 3')
        before = controller.snapshot
        with self.assertRaises(FrozenInstanceError):
            before.move_count = 90
        with self.assertRaises(TypeError):
            before.events[0]['row'] = 7
        controller.execute('undo')
        self.assertEqual(before.move_count, 1)
        self.assertEqual(before.state.board.cells[10], 1)
        self.assertEqual(controller.snapshot.move_count, 0)
        self.assertFalse(hasattr(before, 'play'))
        self.assertFalse(hasattr(before.rules, 'place'))
        self.assertEqual(game_overview(before).last_move, (1, 2))
