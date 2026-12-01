import tempfile
import unittest
from pathlib import Path

from gogogo.controller import CommandController
from gogogo.model import Board, Stone
from gogogo.rules import GameFactory, GoRules


def position(black=(), white=()):
    cells = [0] * 64
    for color, points in ((1, black), (2, white)):
        for row, col in points:
            cells[row * 8 + col] = color
    return Board(8, tuple(cells))


class LegalMoveTests(unittest.TestCase):
    def test_black_opens_both_games(self):
        for kind in ('gomoku', 'go'):
            game = GameFactory().create(kind, 15)
            self.assertEqual(game.state.turn, Stone.BLACK)
            game.play(7, 7)
            self.assertEqual(game.state.board.cells[7 * 15 + 7], Stone.BLACK)
            self.assertEqual(game.state.turn, Stone.WHITE)

    def test_query_is_read_only_complete_and_one_based_in_output(self):
        controller = CommandController()
        controller.execute('new go 19')
        before = controller.snapshot
        response = controller.execute('legal')
        self.assertEqual(controller.snapshot, before)
        self.assertIsInstance(controller.legal_points, tuple)
        self.assertEqual(len(controller.legal_points), 361)
        self.assertEqual(controller.legal_points[0], (0, 0))
        self.assertEqual(controller.legal_points[-1], (18, 18))
        self.assertIn('第 19 行：1、2、3', response)
        self.assertIn('19 列', response)
        request = controller.trace.events[-1].request
        self.assertLess(len([e for e in controller.trace.events if e.request == request]), 15)
        self.assertIn('状态未改变', controller.trace.events[-1].message)

    def test_capture_is_legal_but_occupied_and_suicide_are_excluded(self):
        controller = CommandController()
        for line in ('new go 8', 'play 1 2', 'play 1 1', 'play 8 8', 'play 7 7', 'legal'):
            controller.execute(line)
        self.assertIn((1, 0), controller.legal_points)  # 提子后取得气。
        self.assertNotIn((0, 0), controller.legal_points)  # 已占用。
        controller.execute('play 2 1')
        self.assertIsNone(controller.legal_points)
        controller.execute('legal')
        self.assertEqual(len(controller.legal_points), 59)
        self.assertNotIn((0, 0), controller.legal_points)  # 空点，但白棋自杀。
        self.assertEqual(controller.snapshot.state.turn, Stone.WHITE)

    def test_ko_and_older_superko_positions_are_excluded(self):
        rules = GoRules()
        board = position(black=((0, 1), (1, 0), (2, 1)),
                         white=((1, 1), (0, 2), (2, 2), (1, 3)))
        captured, _ = rules.place(board, Stone.BLACK, 1, 2, {board.cells})
        self.assertNotIn((1, 1), tuple(rules.legal_moves(captured, Stone.WHITE, {board.cells, captured.cells})))
        empty = Board.empty(8)
        older, _ = rules.place(empty, Stone.BLACK, 3, 3, set())
        self.assertNotIn((3, 3), tuple(rules.legal_moves(empty, Stone.BLACK, {older.cells, (2,) * 64})))

    def test_queries_update_after_undo_pass_restart_and_load(self):
        controller = CommandController()
        controller.execute('new go 8')
        for line in ('play 1 1', 'undo', 'pass', 'restart', 'new gomoku 9', 'new go 8'):
            controller.execute('legal')
            controller.execute(line)
            self.assertIsNone(controller.legal_points)
            feedback = controller.feedback
            controller.refresh_legal_moves()
            self.assertEqual(controller.feedback, feedback)
            self.assertIsNotNone(controller.legal_points)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'game.json'
            controller.execute(f'save "{path}"')
            controller.execute('play 2 2')
            controller.execute('legal')
            self.assertNotIn((1, 1), controller.legal_points)
            controller.execute(f'load "{path}"')
            self.assertIsNone(controller.legal_points)
            self.assertIn((1, 1), controller.refresh_legal_moves())

    def test_invalid_moves_retain_points_and_finished_game_rejects_query(self):
        controller = CommandController()
        controller.execute('new go 8')
        controller.execute('play 1 1')
        controller.execute('legal')
        points = controller.legal_points
        controller.execute('play 1 1')
        self.assertEqual(controller.legal_points, points)
        controller.execute('pass')
        controller.execute('pass')
        self.assertIsNone(controller.legal_points)
        self.assertIn('对局已结束', controller.execute('legal'))

    def test_no_legal_points_and_current_color_are_distinguished(self):
        cells = [1] * 64
        cells[0] = cells[7] = 0
        board = Board(8, tuple(cells))
        rules = GoRules()
        self.assertEqual(tuple(rules.legal_moves(board, Stone.WHITE, {board.cells})), ())
        self.assertEqual(tuple(rules.legal_moves(board, Stone.BLACK, {board.cells})), ((0, 0), (0, 7)))
