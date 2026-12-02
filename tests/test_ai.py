import random
import unittest

from gogogo.ai import HeuristicAI, MctsAI, RandomAI, bits, engine
from gogogo.model import Stone
from gogogo.rules import GameFactory


class AiTests(unittest.TestCase):
    def test_bitboard_matches_rule_engine_on_many_positions_and_sizes(self):
        for size in (8, 10, 18):
            game = GameFactory().create("reversi", size)
            rng = random.Random(size)
            e = engine(size)
            for _ in range(45):
                if game.state.outcome:
                    break
                board, player = game.state.board, game.state.turn
                p, o = e.from_board(board, player)
                actual = set(game.legal_moves())
                self.assertEqual(actual, {divmod(m.bit_length() - 1, size) for m in bits(e.moves(p, o))})
                move = rng.choice(sorted(actual))
                pp, oo = e.place(p, o, 1 << (move[0] * size + move[1]))
                game.play(*move)
                self.assertEqual((pp, oo), e.from_board(game.state.board, player))

    def test_strategies_choose_legal_without_mutating(self):
        game = GameFactory().create("reversi", 8)
        before = game.summary()
        for ai in (RandomAI(2), HeuristicAI(2), MctsAI(2, iterations=12)):
            self.assertIn(ai.choose(game), game.legal_moves())
            self.assertEqual(game.summary(), before)
        self.assertEqual(ai.last_search["iterations"], 12)

    def test_level_two_takes_available_corner(self):
        e = engine(8)
        # Differential test above verifies these masks; here check search preferences.
        from gogogo.model import Board, GameState
        game = GameFactory().create("reversi", 8)
        cells = list(game.state.board.cells)
        cells[1], cells[2] = 2, 1
        game._history = [GameState(Board(8, tuple(cells)))]
        self.assertEqual(HeuristicAI(0).choose(game), (0, 0))
