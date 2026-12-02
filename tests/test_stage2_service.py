from pathlib import Path
import tempfile
import unittest

from gogogo.accounts import AccountRepository
from gogogo.controller import CommandController
from gogogo.model import GameError
from gogogo.service import GameService


class StageTwoServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.service = GameService(accounts=AccountRepository(self.path / "accounts.json"))
        self.client = CommandController(self.service)

    def test_accounts_new_match_settlement_undo_and_load(self):
        service = self.service
        service.authenticate("register", "black", "小明", "secret123")
        service.authenticate("register", "white", "小红", "secret456")
        service.new("reversi", 8)
        service.resign()
        self.assertEqual(service.accounts.stats("小明"), (1, 0))
        self.assertEqual(service.accounts.stats("小红"), (1, 1))
        service.undo()
        self.assertEqual(service.accounts.stats("小红"), (0, 0))
        service.resign()
        service.save(self.path / "match.json")
        service.load(self.path / "match.json")
        service.undo()
        service.resign()
        self.assertEqual(service.accounts.stats("小红"), (1, 1))

    def test_ai_stale_job_and_human_turn_rejected(self):
        service = self.service
        service.configure_player("black", "random")
        service.new("reversi", 8)
        token, ai, detached = service.ai_job()
        with self.assertRaises(GameError):
            service.play(2, 3)
        service.restart()
        with self.assertRaises(GameError):
            service.apply_ai(token, ai.choose(detached))
        service.ai_step()
        self.assertEqual(service.session.move_count, 1)

    def test_replay_read_only_and_live_session_restored(self):
        service = self.service
        service.new("go", 8)
        service.play(0, 0)
        service.save(self.path / "record.json")
        before = service.session.summary()
        service.start_replay(self.path / "record.json")
        self.assertEqual(service.snapshot.move_count, 0)
        for action in (lambda: service.play(1, 1), service.undo, service.pass_turn):
            with self.assertRaises(GameError):
                action()
        service.seek_replay(1)
        service.stop_replay()
        self.assertEqual(service.session.summary(), before)

    def test_structured_auth_never_logs_password(self):
        self.client.perform("账号注册", lambda: self.service.authenticate("register", "black", "小明", "secret-123"))
        self.assertNotIn("secret-123", self.client.trace.text())
        self.assertIn("小明", self.service.players[0].label)
        self.client.execute("login black 小明 secret-123")
        self.assertNotIn("secret-123", self.client.trace.text())

    def test_cli_password_prompt_and_identity(self):
        from gogogo.cli import ConsoleClient
        commands = iter(("register black 小明", "new reversi 8", "quit"))
        output = []
        client = ConsoleClient(self.service)
        client.run(lambda prompt: next(commands), output.append, lambda prompt: "secret-123")
        self.assertNotIn("secret-123", "".join(output) + client.trace.text())
        self.assertIn("小明", "".join(output))

    def test_invalid_ai_configuration_preserves_game(self):
        self.service.new("go", 8)
        old = self.service.session
        self.service.configure_player("white", "mcts")
        with self.assertRaises(GameError):
            self.service.new("go", 9)
        self.assertIs(self.service.session, old)
