import socket
import tempfile
import time
from pathlib import Path
import unittest
import subprocess
import sys

from gogogo.accounts import AccountRepository
from gogogo.model import GameError, Stone
from gogogo.network import LanConnection, LanHost
from gogogo.service import GameService


class NetworkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.one = GameService(accounts=AccountRepository(Path(temp.name) / "a.json"))
        self.two = GameService(accounts=AccountRepository(Path(temp.name) / "b.json"))
        self.addCleanup(self.one.leave_room)
        self.addCleanup(self.two.leave_room)
        self.one.authenticate("register", "white", "房主", "secret123")
        self.two.authenticate("register", "black", "访客", "secret456")
        self.one.host_room("reversi", 8, "white", port=0)
        host = self.one.lan_host
        self.two.join_room("127.0.0.1", host.port, host.code, "black")
        self.wait_sync()

    def wait_sync(self):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            self.one.poll_network()
            self.two.poll_network()
            if (self.one.network_revision == self.two.network_revision
                    and self.one.session.players == self.two.session.players
                    and len(self.one.network_connected) == len(self.two.network_connected) == 2):
                return
            time.sleep(0.01)
        self.fail("双端未在期限内同步")

    def test_seat_choice_turn_guard_moves_undo_and_accounts(self):
        self.assertEqual(self.one.connection.color, Stone.WHITE)
        self.assertEqual(self.two.connection.color, Stone.BLACK)
        with self.assertRaisesRegex(GameError, "轮到"):
            self.one.play(2, 3)
        self.two.play(2, 3)
        self.wait_sync()
        self.assertEqual(self.one.session.summary(), self.two.session.summary())
        self.assertIn("翻转 1", self.one.network_feedback)
        self.one.undo()
        self.wait_sync()
        self.assertEqual(self.one.session.move_count, 0)
        self.two.resign()
        self.wait_sync()
        self.assertEqual(self.one.accounts.stats("房主"), (1, 1))
        self.assertEqual(self.two.accounts.stats("访客"), (1, 0))
        self.one.undo()
        self.wait_sync()
        self.assertEqual(self.one.accounts.stats("房主"), (0, 0))

    def test_host_only_new_stale_revision_and_invalid_move(self):
        with self.assertRaisesRegex(GameError, "房主"):
            self.two.new("go", 9)
        before = self.one.session.summary()
        with self.assertRaises(GameError):
            self.two.play(0, 0)
        self.assertEqual(self.two.session.summary(), before)
        response = self.two.connection.call("play", (2, 3), -1)
        self.assertFalse(response["ok"])
        self.one.new("go", 9)
        self.wait_sync()
        self.two.pass_turn()
        self.wait_sync()
        self.one.pass_turn()
        self.wait_sync()
        self.assertEqual(self.one.session.summary(), self.two.session.summary())
        self.assertIsNotNone(self.two.session.state.outcome)

    def test_disconnect_pauses_until_rejoin(self):
        host = self.one.lan_host
        self.two.leave_room()
        deadline = time.monotonic() + 2
        while len(host.peers) == 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        with self.assertRaisesRegex(GameError, "等待"):
            self.one.play(2, 3)
        self.two.join_room("127.0.0.1", host.port, host.code, "black")
        self.wait_sync()
        self.two.play(2, 3)
        self.wait_sync()
        self.assertEqual(self.one.session.summary(), self.two.session.summary())

    def test_wrong_room_code_rejected(self):
        for port in (-1, True, 70000):
            with self.assertRaises(GameError):
                LanConnection("127.0.0.1", port, "invalid")
            with self.assertRaises(GameError):
                LanHost(port=port)
        self.two.leave_room()
        deadline = time.monotonic() + 2
        while len(self.one.lan_host.peers) == 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        with self.assertRaises(GameError):
            LanConnection("127.0.0.1", self.one.lan_host.port, "invalid")

    def test_independent_client_process_submits_and_syncs(self):
        self.two.leave_room()
        host = self.one.lan_host
        deadline = time.monotonic() + 2
        while len(host.peers) == 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        source = (
            "from gogogo.service import GameService\n"
            "import sys\n"
            "s=GameService()\n"
            "s.join_room('127.0.0.1',int(sys.argv[1]),sys.argv[2])\n"
            "s.play(2,3)\n"
            "print(s.session.summary()['move_count'])\n"
            "s.leave_room()\n"
        )
        result = subprocess.run([sys.executable, "-c", source, str(host.port), host.code],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "1")
        self.one.poll_network()
        self.assertEqual(self.one.session.move_count, 1)
