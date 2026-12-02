import random
import unittest

from gogogo.model import Board, GameError, GameState, Stone
from gogogo.rules import GameFactory, ReversiRules


class ReversiTests(unittest.TestCase):
    def setUp(self):
        self.rules = ReversiRules()
        self.game = GameFactory().create("reversi", 8)

    def test_opening_and_illegal_move(self):
        self.assertEqual(self.game.state.board.cells.count(1), 2)
        self.assertEqual(set(self.game.legal_moves()), {(2, 3), (3, 2), (4, 5), (5, 4)})
        before = self.game.summary()
        with self.assertRaises(GameError):
            self.game.play(0, 0)
        self.assertEqual(self.game.summary(), before)
        self.game.play(2, 3)
        self.assertEqual(self.game.state.board.cells.count(1), 4)
        self.game.undo()
        self.assertEqual(self.game.state.board, self.rules.initial_board(8))
        with self.assertRaises(GameError):
            GameFactory().create("reversi", 9)
        with self.assertRaises(GameError):
            self.game.pass_turn()

    def test_all_eight_directions_flip_without_chain_reaction(self):
        cells = [0] * 64
        for dr, dc in self.rules.directions:
            cells[(3 + dr) * 8 + 3 + dc] = 2
            cells[(3 + 2 * dr) * 8 + 3 + 2 * dc] = 1
        cells[0] = 2
        board, count = self.rules.place(Board(8, tuple(cells)), Stone.BLACK, 3, 3, ())
        self.assertEqual(count, 8)
        self.assertEqual(board.cells[0], 2)

    def test_forced_skip_then_end_before_full(self):
        cells = [1] * 64
        cells[0], cells[1], cells[7], cells[6] = 0, 2, 0, 2
        self.game._history = [GameState(Board(8, tuple(cells)))]
        self.assertIn("被迫弃权", self.game.play(0, 0))
        self.assertEqual(self.game.state.turn, Stone.BLACK)
        self.assertIsNone(self.game.state.outcome)
        self.game.play(0, 7)
        self.assertEqual(self.game.state.outcome.score, (64, 0))
        sparse = Board(8, (1,) * 63 + (0,))
        result = self.rules.outcome(sparse, Stone.BLACK, 0, 0, (), 0)
        self.assertEqual(result.winner, Stone.BLACK)
        self.assertIn("均无", result.reason)

    def test_complete_random_games_terminate_with_correct_counts(self):
        for seed in range(6):
            game = GameFactory().create("reversi", 8)
            rng = random.Random(seed)
            while game.state.outcome is None:
                game.play(*rng.choice(game.legal_moves()))
                self.assertLessEqual(game.move_count, 60)
            self.assertEqual(game.state.outcome.score,
                             (game.state.board.cells.count(1), game.state.board.cells.count(2)))
