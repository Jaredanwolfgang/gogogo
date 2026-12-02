import tempfile
import unittest
from pathlib import Path

from gogogo.model import GameError
from gogogo.replay import Replay
from gogogo.rules import GameFactory
from gogogo.storage import JsonGameRepository


class ReplayTests(unittest.TestCase):
    def test_each_action_and_backwards_preserve_source(self):
        factory = GameFactory()
        game = factory.create("go", 8)
        expected = [game.summary()]
        for action in (lambda: game.play(0, 0), game.pass_turn, game.undo,
                       lambda: game.play(1, 1), game.resign):
            action()
            expected.append(game.summary())
        before = game.summary()
        replay = Replay(game, factory)
        self.assertEqual(replay.length, 5)
        for step in (5, 0, 1, 3, 2, 4):
            replay.seek(step)
            self.assertEqual(list(replay.snapshot.state.board.cells), expected[step]["cells"])
            self.assertEqual(replay.snapshot.move_count, expected[step]["move_count"])
        self.assertEqual(game.summary(), before)
        with self.assertRaises(GameError):
            replay.seek(6)

    def test_v2_metadata_and_v1_compatibility(self):
        factory = GameFactory()
        repo = JsonGameRepository(factory)
        game = factory.create("reversi", 8)
        game.players = ({"kind": "human", "username": "小明"},
                        {"kind": "mcts", "username": None})
        game.play(2, 3)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "replay.json"
            repo.save(game, path)
            loaded = repo.load(path)
            self.assertEqual(loaded.players, game.players)
            self.assertEqual(loaded.game_id, game.game_id)
        data = repo.encode(game)
        data.pop("metadata")
        data["version"] = 1
        self.assertEqual(repo.decode(data).summary(), game.summary())
        data = repo.encode(game)
        data["metadata"]["players"] = [{"kind": "hacker"}]
        with self.assertRaises(GameError):
            repo.decode(data)
