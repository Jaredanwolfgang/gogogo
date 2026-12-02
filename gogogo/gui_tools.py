"""桌面扩展控件：账号设置、后台 AI、回放及联机房间。"""
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .model import GameError


PLAYER_KINDS = {"真人": "human", "AI 一级 · 随机": "random",
                "AI 二级 · 评分": "heuristic", "AI 三级 · MCTS": "mcts"}


class WorkspaceTools:
    def __init__(self, gui):
        self.gui = gui
        self.root, self.client = gui.root, gui.client
        self.auto = tk.BooleanVar(value=True)
        self.results = queue.Queue()
        self.busy = False
        self.replay_playing = False
        self.next_frame = 0
        self.closed = False
        self.bar = gui.frame(gui.canvas.master)
        self.identity = gui.label(self.bar, size=10, tone="muted")
        self.identity.pack(side="left", fill="x", expand=True)
        self.ai_step_button = ttk.Button(self.bar, text="AI 单步", width=7, style="Front.TButton", command=self.ai_step)
        self.auto_button = ttk.Checkbutton(self.bar, text="AI 自动", variable=self.auto, style="Front.TCheckbutton")
        self.bar.pack(before=gui.canvas, fill="x", pady=(2, 1))
        self.replay_bar = gui.frame(gui.canvas.master, "surface", padx=5, pady=4)
        for title, command in (("|◀", lambda: self.seek(0)), ("◀", lambda: self.move(-1)),
                               ("▶", lambda: self.move(1))):
            ttk.Button(self.replay_bar, text=title, width=3, style="Front.TButton", command=command).pack(side="left")
        self.play_button = ttk.Button(self.replay_bar, text="播放", width=5, style="Front.TButton", command=self.toggle_play)
        self.play_button.pack(side="left")
        self.position = tk.DoubleVar(value=0)
        self.slider = ttk.Scale(self.replay_bar, from_=0, to=1, variable=self.position, style="Front.Horizontal.TScale")
        self.slider.pack(side="left", fill="x", expand=True, padx=8)
        self.slider.bind("<ButtonRelease-1>", lambda event: self.seek(round(self.position.get())))
        self.slider.bind("<KeyRelease>", lambda event: self.seek(round(self.position.get())))
        self.frame_label = gui.label(self.replay_bar, size=9)
        self.frame_label.pack(side="left")
        ttk.Button(self.replay_bar, text="退出回放", style="Front.TButton", command=lambda: gui.dispatch("live")).pack(side="left", padx=5)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(100, self.tick)

    def refresh(self):
        service = self.client.service
        black, white = service.player_labels()
        self.identity.configure(text=f"黑 · {black}     白 · {white}",
                                wraplength=max(180, self.gui.game_panel.winfo_width() - 210))
        has_ai = service.session and any(p["kind"] != "human" for p in service.session.players)
        if has_ai and service.replay is None and service.connection is None:
            self.ai_step_button.pack(side="right", padx=3)
            self.auto_button.pack(side="right")
            self.ai_step_button.configure(state="normal" if service.ai_pending and not self.busy else "disabled")
        else:
            self.ai_step_button.pack_forget()
            self.auto_button.pack_forget()
        if service.replay:
            replay = service.replay
            self.replay_bar.pack(before=self.gui.footer, side="bottom", fill="x", pady=4)
            self.position.set(replay.index)
            self.slider.configure(to=max(1, replay.length))
            self.frame_label.configure(text=f"{replay.index}/{replay.length}")
            self.gui.headline.configure(text="棋局回放 · " + self.gui.overview.headline)
        else:
            self.replay_bar.pack_forget()
            self.replay_playing = False
        self.play_button.configure(text="暂停" if self.replay_playing else "播放")
        if service.connection is not None:
            connected = len(service.network_connected)
            phase = "等待对手 / 已暂停" if connected < 2 else "你的回合" if self.can_play() else "等待对方落子"
            self.gui.board_title.configure(text=f"{self.gui.overview.title} · 联机 {connected}/2")
            if self.gui.is_active():
                self.gui.headline.configure(text=f"你执{service.connection.color.label} · {phase}")

    def can_play(self):
        service = self.client.service
        if service.replay is not None or service.ai_pending:
            return False
        if service.connection is not None:
            return (not service.connection.closed and len(service.network_connected) == 2
                    and service.session.state.turn == service.connection.color)
        return True

    def invoke(self, label, action):
        result = self.client.perform(label, action)
        self.gui.refresh()
        return not result.startswith("错误：")

    def ai_step(self):
        if self.busy:
            return
        try:
            token, strategy, session = self.client.service.ai_job()
        except GameError as error:
            self.client.notice(str(error))
            self.gui.refresh()
            return
        self.busy = True
        self.client.notice("AI 正在思考… 可暂停自动对战或开始新局。")
        self.gui.refresh()

        def compute():
            try:
                self.results.put((token, strategy.choose(session), None))
            except Exception as error:
                self.results.put((token, None, str(error)))
        threading.Thread(target=compute, daemon=True).start()

    def tick(self):
        if self.closed:
            return
        service = self.client.service
        try:
            if service.poll_network():
                self.client.legal_points = None
                self.client.feedback = service.network_feedback
                self.gui.refresh(sync_setup=True)
            try:
                token, move, error = self.results.get_nowait()
            except queue.Empty:
                pass
            else:
                self.busy = False
                # 旧计算结果只丢弃，不污染新局的反馈或回放画面。
                if (service.ai_pending and service.session
                        and token == (service.session.game_id, len(service.session.events))):
                    if error:
                        self.auto.set(False)
                        self.client.notice("AI 计算失败：" + error)
                        self.gui.refresh()
                    else:
                        self.invoke("AI 后台计算完成", lambda: service.apply_ai(token, move))
            if service.replay and self.replay_playing and time.monotonic() >= self.next_frame:
                self.next_frame = time.monotonic() + 0.8
                if service.replay.index < service.replay.length:
                    self.seek(service.replay.index + 1, pause=False)
                else:
                    self.replay_playing = False
                    self.refresh()
            if self.auto.get() and service.ai_pending and not self.busy:
                self.ai_step()
        except (GameError, OSError) as error:
            self.client.notice("同步失败：" + str(error))
            self.gui.refresh()
        finally:
            self.root.after(100, self.tick)

    def open_replay(self):
        path = filedialog.askopenfilename(parent=self.root, title="选择棋局录像", filetypes=[("JSON 录像", "*.json")])
        if path:
            self.invoke("打开棋局回放", lambda: self.client.service.start_replay(path))

    def seek(self, index, pause=True):
        if pause:
            self.replay_playing = False
        self.invoke("回放跳转", lambda: self.client.service.seek_replay(index))

    def move(self, delta):
        replay = self.client.service.replay
        if replay:
            self.seek(max(0, min(replay.length, replay.index + delta)))

    def toggle_play(self):
        replay = self.client.service.replay
        if replay is None:
            return
        if replay.index == replay.length:
            self.seek(0)
        self.replay_playing = not self.replay_playing
        self.next_frame = time.monotonic() + 0.8
        self.refresh()

    def dialog(self, title):
        window = tk.Toplevel(self.root)
        window.title(title)
        window.transient(self.root)
        window.resizable(False, False)
        content = ttk.Frame(window, padding=18)
        content.pack(fill="both", expand=True)
        window.grab_set()
        return window, content

    def settings(self):
        window, content = self.dialog("下一局 · 参与者与账号")
        ttk.Label(content, text="分别设置黑白双方；关闭后点击「新对局」开始。", font=("Helvetica", 12, "bold")).grid(row=0, column=0, columnspan=4, pady=(0, 12), sticky="w")
        ttk.Label(content, text="支持真人—真人、真人—AI、AI—AI。二级与三级 AI 专用于黑白棋。") .grid(row=1, column=0, columnspan=4, pady=(0, 12), sticky="w")
        message = tk.StringVar(value="密码只用于本地认证，不写入日志或棋局存档。")
        for i, color in enumerate(("black", "white")):
            base = 2 + i * 4
            player = self.client.service.players[i]
            ttk.Label(content, text="黑方" if i == 0 else "白方").grid(row=base, column=0, sticky="w", padx=(0, 12))
            kind = ttk.Combobox(content, values=tuple(PLAYER_KINDS), state="readonly", width=18)
            kind.set(next(label for label, key in PLAYER_KINDS.items() if key == player.kind))
            kind.grid(row=base, column=1, sticky="w", pady=4)
            account = ttk.Label(content, text=player.label)
            account.grid(row=base, column=2, columnspan=2, sticky="w", padx=10)
            kind.bind("<<ComboboxSelected>>", lambda event, c=color, k=kind:
                      self.invoke("配置参与者", lambda: self.client.service.configure_player(c, PLAYER_KINDS[k.get()])))
            username, password = ttk.Entry(content, width=18), ttk.Entry(content, width=18, show="●")
            ttk.Label(content, text="用户名").grid(row=base + 1, column=0, sticky="w")
            username.grid(row=base + 1, column=1, pady=4)
            ttk.Label(content, text="密码").grid(row=base + 1, column=2, sticky="e", padx=10)
            password.grid(row=base + 1, column=3)

            def authenticate(action, c=color, u=username, p=password, k=kind, a=account):
                ok = self.invoke("本地账号认证", lambda: self.client.service.authenticate(action, c, u.get(), p.get()))
                p.delete(0, "end")
                message.set(self.client.feedback)
                if ok:
                    k.set("真人")
                    a.configure(text=u.get())
            buttons = ttk.Frame(content)
            buttons.grid(row=base + 2, column=1, columnspan=3, sticky="w", pady=(3, 14))
            ttk.Button(buttons, text="登录", command=lambda f=authenticate: f("login")).pack(side="left", padx=(0, 6))
            ttk.Button(buttons, text="注册并登录", command=lambda f=authenticate: f("register")).pack(side="left", padx=6)

            def logout(c=color, k=kind, a=account):
                self.invoke("退出账号", lambda: self.client.service.logout(c))
                k.set("真人")
                a.configure(text="游客")
                message.set(self.client.feedback)
            ttk.Button(buttons, text="使用游客", command=logout).pack(side="left", padx=6)
        ttk.Label(content, textvariable=message, wraplength=520).grid(row=10, column=0, columnspan=4, sticky="w", pady=8)
        ttk.Button(content, text="完成设置", command=window.destroy).grid(row=11, column=3, sticky="e")

    def network(self):
        service = self.client.service
        window, content = self.dialog("局域网对战")
        if service.connection is not None:
            text = (f"你执{service.connection.color.label} · 已连接 {len(service.network_connected)}/2\n"
                    "房主可开始新局；双方均可保存棋局或悔棋。")
            if service.lan_host:
                text += f"\n端口：{service.lan_host.port}    房间码：{service.lan_host.code}"
            ttk.Label(content, text=text).pack(anchor="w", pady=10)
            def leave():
                self.invoke("离开联机房间", service.leave_room)
                window.destroy()
            ttk.Button(content, text="离开房间", command=leave).pack(anchor="e")
            return
        ttk.Label(content, text="同一局域网：填写房主 IP；本机双开使用 127.0.0.1。\n账号先在「对战设置」登录；联机只使用真人席位。", wraplength=450).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        fields = {}
        for row, (key, label, default) in enumerate((("address", "房主 IP", "127.0.0.1"),
                                                    ("port", "端口", "8765"),
                                                    ("code", "房间码（加入时）", "")), start=1):
            ttk.Label(content, text=label).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=5)
            entry = ttk.Entry(content, width=26)
            entry.insert(0, default)
            entry.grid(row=row, column=1)
            fields[key] = entry
        side = ttk.Combobox(content, values=("黑方", "白方"), state="readonly", width=23)
        side.set("黑方")
        ttk.Label(content, text="房主执子 / 登录账号席位").grid(row=4, column=0, sticky="w", pady=6)
        side.grid(row=4, column=1)
        ttk.Label(content, text="房主选择先后手，加入者自动分配另一方。\n建房使用主界面所选棋类和尺寸。", wraplength=450).grid(row=5, column=0, columnspan=2, sticky="w", pady=8)
        status = tk.StringVar()
        ttk.Label(content, textvariable=status, wraplength=450).grid(row=6, column=0, columnspan=2, sticky="w", pady=8)

        def connect(host):
            if service.session and service.session.move_count and not messagebox.askyesno("进入联机房间", "将替换当前棋局，未保存的进度会丢失。继续吗？", parent=window):
                return
            try:
                port = int(fields["port"].get())
                if not 1 <= port <= 65535:
                    raise ValueError
            except ValueError:
                status.set("端口须为 1～65535。")
                return
            color = "black" if side.get() == "黑方" else "white"
            if host:
                from .gui import KINDS
                action = lambda: service.host_room(KINDS[self.gui.kind.get()], int(self.gui.size.get()), color, port)
            else:
                action = lambda: service.join_room(fields["address"].get(), port, fields["code"].get(), color)
            ok = self.invoke("创建房间" if host else "加入房间", action)
            status.set(self.client.feedback)
            if ok:
                window.destroy()
                self.gui.refresh(sync_setup=True)
                if host:
                    self.network()
        buttons = ttk.Frame(content)
        buttons.grid(row=7, column=0, columnspan=2, sticky="e")
        ttk.Button(buttons, text="创建房间", command=lambda: connect(True)).pack(side="left", padx=5)
        ttk.Button(buttons, text="加入房间", command=lambda: connect(False)).pack(side="left")

    def close(self):
        self.closed = True
        self.client.service.leave_room()
        self.root.destroy()
