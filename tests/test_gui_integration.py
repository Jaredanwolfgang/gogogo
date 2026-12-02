"""需要图形桌面的实际 Tk 组件集成检查：GOGOGO_GUI_TESTS=1 开启。"""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch


@unittest.skipUnless(os.environ.get("GOGOGO_GUI_TESTS") == "1", "需显式开启桌面 Tk 集成测试")
class DesktopIntegrationTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from gogogo.accounts import AccountRepository
        from gogogo.controller import CommandController
        from gogogo.gui import GuiClient
        from gogogo.service import GameService
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = tk.Tk()
        self.root.title("GOGOGO 测试窗口")
        self.service = GameService(accounts=AccountRepository(Path(self.temp.name) / "accounts.json"))
        self.gui = GuiClient(self.root, CommandController(self.service))
        self.addCleanup(self.gui.tools.close)
        self.gui.tools.auto.set(False)
        self.root.update()

    def test_reversi_drawing_replay_controls_and_dialogs(self):
        self.gui.dispatch("new reversi 8")
        self.root.update()
        self.assertTrue(self.gui.legal_visible)
        self.assertEqual(len(self.gui.client.legal_points), 4)
        self.assertTrue(self.gui.geometry().squares)
        self.assertGreater(self.gui.canvas.winfo_height(), 300)
        self.gui.dispatch("play 3 4")
        path = Path(self.temp.name) / "record.json"
        self.service.save(path)
        self.gui.tools.invoke("回放", lambda: self.service.start_replay(path))
        self.root.update()
        self.assertEqual(str(self.gui.buttons["undo"].cget("state")), "disabled")
        self.assertTrue(self.gui.tools.replay_bar.winfo_manager())
        self.gui.tools.move(1)
        self.assertEqual(self.gui.snapshot.move_count, 1)
        self.gui.dispatch("live")
        self.gui.tools.settings()
        self.root.update()
        import tkinter as tk
        dialogs = [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)]
        self.assertEqual(len(dialogs), 1)
        dialogs[0].destroy()

    def test_ai_background_step_and_small_window(self):
        self.service.configure_player("black", "random")
        self.gui.dispatch("new reversi 8")
        self.gui.tools.ai_step()
        deadline = time.monotonic() + 3
        while self.service.session.move_count == 0 and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertEqual(self.service.session.move_count, 1)
        self.root.geometry("1000x650")
        self.root.update()
        self.assertGreater(self.gui.canvas.winfo_height(), 300)
        for i in range(8):
            point = self.gui.geometry().point(i, i)
            self.assertEqual(self.gui.geometry().hit(*point), (i, i))
