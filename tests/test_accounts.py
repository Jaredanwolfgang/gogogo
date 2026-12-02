import json
from pathlib import Path
import tempfile
import unittest

from gogogo.accounts import AccountRepository
from gogogo.model import GameError, Stone


class AccountTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "accounts.json"
        self.repo = AccountRepository(self.path)
        self.repo.register("小明", "secret-123")

    def test_hash_authentication_and_persistence(self):
        self.assertNotIn("secret-123", self.path.read_text())
        self.assertEqual(AccountRepository(self.path).login("小明", "secret-123"), "小明")
        with self.assertRaises(GameError):
            self.repo.login("小明", "wrong")
        with self.assertRaises(GameError):
            self.repo.register("小明", "another")
        self.repo.register("小红", "secret-123")
        users = json.loads(self.path.read_text())["users"]
        self.assertNotEqual(users["小明"]["hash"], users["小红"]["hash"])

    def test_idempotent_results_undo_and_resettle(self):
        seats = {Stone.BLACK: "小明"}
        for _ in range(3):
            self.repo.settle("match1", seats, Stone.BLACK)
        self.assertEqual(self.repo.stats("小明"), (1, 1))
        self.repo.settle("match1", seats, None, finished=False)
        self.assertEqual(self.repo.stats("小明"), (0, 0))
        self.repo.settle("match1", seats, Stone.WHITE)
        self.repo.settle("match2", seats, None)
        self.assertEqual(self.repo.stats("小明"), (2, 0))

    def test_two_repositories_merge_both_seats(self):
        self.repo.register("小红", "secret-456")
        other = AccountRepository(self.path)
        self.repo.settle("same", {Stone.BLACK: "小明"}, Stone.WHITE)
        other.settle("same", {Stone.WHITE: "小红"}, Stone.WHITE)
        self.assertEqual(self.repo.stats("小明"), (1, 0))
        self.assertEqual(self.repo.stats("小红"), (1, 1))
