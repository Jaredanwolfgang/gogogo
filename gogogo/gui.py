"""同一窗口内展示棋盘与后端日志；界面只发送命令和读取快照。"""
import shlex
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from .controller import CommandController
from .gui_theme import NEUTRAL, palette_for
from .gui_view import BoardLayout, game_overview
from .log_panel import BackendLogPanel
from .model import Stone
from .window_layout import workspace_window, split_position
from .gui_tools import WorkspaceTools


KINDS = {"五子棋": "gomoku", "围棋": "go", "黑白棋": "reversi"}
WOOD, GRID = "#e7cb99", "#9c8056"


class GuiClient:
    def __init__(self, root, controller=None):
        self.root = root
        self.client = controller if controller is not None else CommandController()
        self.snapshot = self.client.snapshot
        self.overview = game_overview(self.snapshot)
        self.legal_visible = False
        self.palette, self.painted = NEUTRAL, []
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        root.title("GOGOGO · 棋类对战平台")
        root.minsize(900, 560)
        self.paint(root, bg="bg")
        root._surface = "bg"
        self.panes = tk.PanedWindow(root, orient="horizontal", sashwidth=7,
                                    sashrelief="flat", borderwidth=0, showhandle=False,
                                    opaqueresize=True, bg="#273b3a")
        self.panes.pack(fill="both", expand=True)
        self.game_panel = self.frame(self.panes)
        self.panes.add(self.game_panel, minsize=520, stretch="always")
        self.build()
        self.tools = WorkspaceTools(self)
        self.log_panel = BackendLogPanel(self.panes, self.client.trace)
        self.panes.add(self.log_panel, minsize=340, stretch="never")
        rect = workspace_window(root.winfo_screenwidth(), root.winfo_screenheight())
        root.geometry(rect.geometry)
        root.after_idle(self.reset_layout)
        self.refresh(sync_setup=True)
        root.bind("<Control-Shift-L>", lambda event: self.log_panel.focus_log())
        root.bind("<Control-Shift-P>", lambda event: self.reset_layout())
        root.bind("<Control-Shift-C>", lambda event: self.toggle_commands())
        root.bind("<Control-Shift-A>", lambda event: self.toggle_legal())
        root.bind("<Configure>", self.resize_text)
        root.after(100, self.canvas.focus_set)

    def paint(self, widget, **roles):
        self.painted.append((widget, roles))
        widget.configure(**{option: getattr(self.palette, role) for option, role in roles.items()})
        return widget

    def frame(self, parent, role="bg", **kwargs):
        frame = tk.Frame(parent, **kwargs)
        frame._surface = role
        return self.paint(frame, bg=role)

    def label(self, parent, text="", size=12, tone="text", bold=False, **kwargs):
        label = tk.Label(parent, text=text, anchor="w", justify="left",
                         font=("Helvetica", size, "bold" if bold else "normal"), **kwargs)
        return self.paint(label, bg=parent._surface, fg=tone)

    def apply_palette(self, palette):
        self.palette = palette
        for widget, roles in self.painted:
            widget.configure(**{option: getattr(palette, role) for option, role in roles.items()})
        p, s = palette, self.style
        s.configure("Front.TButton", font=("Helvetica", 10), padding=(7, 3),
                    background=p.bg, foreground=p.text, borderwidth=0, focuscolor=p.accent)
        s.map("Front.TButton", background=[("active", p.raised)], foreground=[("disabled", p.muted)])
        s.configure("Front.TMenubutton", font=("Helvetica", 10), padding=(7, 3),
                    background=p.bg, foreground=p.text, arrowcolor=p.text, borderwidth=0, arrowsize=8)
        s.map("Front.TMenubutton", background=[("active", p.raised)])
        s.configure("Front.Primary.TButton", font=("Helvetica", 10, "bold"), padding=(9, 4),
                    background=p.accent, foreground=p.on_accent, borderwidth=0)
        s.map("Front.Primary.TButton", background=[("disabled", p.raised), ("active", p.accent)],
              foreground=[("disabled", p.muted), ("!disabled", p.on_accent)])
        s.configure("Front.TCheckbutton", font=("Helvetica", 10), background=p.bg,
                    foreground=p.text, indicatorbackground=p.surface, indicatorforeground=p.accent)
        s.map("Front.TCheckbutton", background=[("active", p.bg)])
        s.configure("Front.Horizontal.TScale", background=p.surface, troughcolor=p.raised, borderwidth=0)
        s.configure("Front.TEntry", font=("Helvetica", 11), padding=4, fieldbackground=p.surface,
                    foreground=p.text, insertcolor=p.text, bordercolor=p.border,
                    lightcolor=p.border, darkcolor=p.border)
        for name in ("Front.TCombobox", "Front.TSpinbox"):
            s.configure(name, font=("Helvetica", 10), padding=3, fieldbackground=p.surface,
                        background=p.raised, foreground=p.text, arrowcolor=p.text, bordercolor=p.border,
                        lightcolor=p.border, darkcolor=p.border, arrowsize=12)
            s.map(name, fieldbackground=[("disabled", p.raised), ("readonly", p.surface)],
                  foreground=[("disabled", p.muted), ("readonly", p.text)])
        self.root.option_add('*TCombobox*Listbox.background', p.surface)
        self.root.option_add('*TCombobox*Listbox.foreground', p.text)

    def build(self):
        outer = self.frame(self.game_panel, padx=14, pady=10)
        outer.pack(fill="both", expand=True)
        header = self.frame(outer)
        header.pack(fill="x", pady=(0, 7))
        self.label(header, "GOGOGO", size=13, bold=True).pack(side="left", padx=(0, 12))
        self.board_title = self.label(header, size=10, tone="muted")
        self.board_title.pack(side="left")
        self.more_button = ttk.Menubutton(header, text="更多", width=4, style="Front.TMenubutton")
        self.more_button.pack(side="right")
        menu = tk.Menu(self.more_button, tearoff=False)
        menu.add_command(label="对战设置 / 账号", command=lambda: self.tools.settings())
        menu.add_command(label="打开棋局回放", command=lambda: self.tools.open_replay())
        menu.add_command(label="局域网对战", command=lambda: self.tools.network())
        menu.add_separator()
        menu.add_command(label="聚焦后端日志", command=lambda: self.log_panel.focus_log(), accelerator="Ctrl+Shift+L")
        menu.add_command(label="恢复左右布局", command=self.reset_layout, accelerator="Ctrl+Shift+P")
        menu.add_separator()
        menu.add_command(label="命令输入（演示 / 调试）", command=self.toggle_commands, accelerator="Ctrl+Shift+C")
        menu.add_command(label="显示 / 隐藏规则提示", command=self.toggle_hints)
        menu.add_separator()
        menu.add_command(label="重新开始当前对局", command=lambda: self.dispatch("restart"))
        self.more_button.configure(menu=menu)
        ttk.Button(header, text="读取", width=4, style="Front.TButton", command=self.load).pack(side="right", padx=2)
        self.save_button = ttk.Button(header, text="保存", width=4, style="Front.TButton", command=self.save)
        self.save_button.pack(side="right", padx=2)
        self.new_button = ttk.Button(header, text="新对局", width=5, style="Front.TButton", command=self.toggle_setup)
        self.new_button.pack(side="right", padx=2)
        ttk.Button(header, text="对战设置", width=7, style="Front.TButton", command=lambda: self.tools.settings()).pack(side="right", padx=2)

        # 新局设置只在准备阶段展开，开始落子后让出棋盘空间。
        self.setup = self.frame(outer, "surface", padx=10, pady=7)
        self.kind = ttk.Combobox(self.setup, values=tuple(KINDS), width=6, state="readonly", style="Front.TCombobox")
        self.kind.set("五子棋")
        self.kind.pack(side="left")
        self.kind.bind("<<ComboboxSelected>>", lambda event: self.size.set("8" if self.kind.get() == "黑白棋" else "9" if self.kind.get() == "围棋" else "15"))
        self.size = ttk.Spinbox(self.setup, from_=8, to=19, width=3, style="Front.TSpinbox")
        self.size.set("15")
        self.size.pack(side="left", padx=(8, 4))
        self.label(self.setup, "路", size=10, tone="muted").pack(side="left", padx=(0, 10))
        self.start_button = ttk.Button(self.setup, text="开始对局", width=7, style="Front.Primary.TButton", command=self.new)
        self.start_button.pack(side="left")
        ttk.Button(self.setup, text="联机房间", style="Front.TButton", command=lambda: self.tools.network()).pack(side="right")
        ttk.Button(self.setup, text="棋局回放", style="Front.TButton", command=lambda: self.tools.open_replay()).pack(side="right", padx=5)

        self.status = self.frame(outer, pady=3)
        self.status.pack(fill="x")
        status_line = self.frame(self.status)
        status_line.pack(fill="x")
        self.turn_icon = tk.Canvas(status_line, width=22, height=24, highlightthickness=0)
        self.paint(self.turn_icon, bg="bg")
        self.turn_icon.pack(side="left", padx=(0, 6))
        self.headline = self.label(status_line, size=14, bold=True)
        self.headline.pack(side="left")
        self.metrics = self.label(status_line, size=10, tone="muted")
        self.metrics.pack(side="right")
        self.detail = self.label(self.status, size=10, tone="muted")

        # 可选面板位于底部；默认不显示命令输入框。
        self.command_panel = self.frame(outer, "surface", padx=10, pady=7)
        description = self.frame(self.command_panel, "surface")
        description.pack(fill="x", pady=(0, 5))
        self.label(description, "命令输入 · 演示 / 调试", size=10, bold=True).pack(side="left")
        ttk.Button(description, text="收起", width=4, style="Front.TButton", command=self.toggle_commands).pack(side="right")
        self.label(self.command_panel, "例如 play 3 4：在第 3 行第 4 列落子。也可直接点击棋盘。", size=9, tone="muted").pack(anchor="w", pady=(0, 5))
        command_row = self.frame(self.command_panel, "surface")
        command_row.pack(fill="x")
        self.entry = ttk.Entry(command_row, style="Front.TEntry")
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda event: self.submit())
        self.entry.bind("<Escape>", lambda event: self.toggle_commands())
        ttk.Button(command_row, text="执行 ↵", width=6, style="Front.Primary.TButton", command=self.submit).pack(side="left", padx=(8, 0))

        self.footer = self.frame(outer)
        self.footer.pack(side="bottom", fill="x", pady=(5, 0))
        self.hint = self.label(self.footer, size=9, tone="muted")
        self.hint.pack(side="bottom", fill="x", pady=(3, 0))
        self.feedback = self.label(self.footer, size=10)
        self.feedback.pack(side="bottom", fill="x", pady=(5, 0))
        self.feedback_font = tkfont.Font(font=self.feedback.cget("font"))
        self.feedback_message = ""
        actions = self.frame(self.footer)
        actions.pack(fill="x")
        self.buttons = {}
        for title, command in (("悔棋", "undo"), ("虚着", "pass"), ("认负", "resign")):
            button = ttk.Button(actions, text=title, width=5, style="Front.TButton",
                                command=lambda c=command: self.dispatch(c))
            button.pack(side="left", padx=(0, 5))
            self.buttons[command] = button
        self.legal_button = ttk.Button(actions, text="可落点", width=10, style="Front.TButton", command=self.toggle_legal)
        self.legal_button.pack(side="left", padx=(3, 0))
        self.help_toggle = ttk.Button(actions, text="规则提示", width=7, style="Front.TButton", command=self.toggle_hints)
        self.help_toggle.pack(side="right")
        self.label(actions, "圆点标记最后一手", size=9, tone="muted").pack(side="right", padx=8)

        # 棋盘直接占据中央全部剩余空间，不再嵌套大标题和按钮卡片。
        self.canvas = tk.Canvas(outer, width=620, height=620, highlightthickness=0, takefocus=True)
        self.paint(self.canvas, bg="bg")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda event: self.draw())
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Motion>", self.hover)
        self.canvas.bind("<Leave>", lambda event: self.canvas.delete("hover"))
        self.apply_palette(self.palette)

    def toggle_setup(self):
        if self.setup.winfo_manager():
            self.setup.pack_forget()
        else:
            self.setup.pack(before=self.status, fill="x", pady=(0, 6))

    def toggle_commands(self):
        if self.command_panel.winfo_manager():
            self.command_panel.pack_forget()
            self.canvas.focus_set()
        else:
            self.command_panel.pack(before=self.footer, side="bottom", fill="x", pady=(8, 0))
            self.entry.focus_set()

    def fit_feedback(self):
        available = max(180, self.game_panel.winfo_width() - 32)
        text = self.feedback_message.replace("\n", " ")
        if self.feedback_font.measure(text) > available:
            lower, upper = 0, len(text)
            while lower < upper:
                middle = (lower + upper + 1) // 2
                if self.feedback_font.measure(text[:middle] + "…") <= available:
                    lower = middle
                else:
                    upper = middle - 1
            text = text[:lower] + "…"
        self.feedback.configure(text=text)

    def toggle_legal(self):
        if not self.is_active():
            return
        if self.legal_visible:
            self.legal_visible = False
            self.client.notice("已隐藏可落点标记；再次点击「可落点」可查看。")
            self.refresh()
        else:
            self.dispatch("legal")


    def reset_layout(self):
        self.panes.sash_place(0, split_position(self.panes.winfo_width()), 0)

    def resize_text(self, event):
        if event.widget is self.game_panel:
            self.fit_feedback()
            self.hint.configure(wraplength=max(200, event.width - 32))
            self.detail.configure(wraplength=max(200, event.width - 32))

    def new(self):
        self.dispatch(f"new {KINDS[self.kind.get()]} {self.size.get()}")

    def dispatch(self, command):
        try:
            tokens = shlex.split(command)
        except ValueError:
            tokens = []
        name = tokens[0].lower() if tokens else ""
        if name == "new" and len(tokens) == 3 and self.is_active() and self.snapshot.move_count > 0:
            if not messagebox.askyesno("开始新对局", "新对局会替换当前棋盘和历史，未保存的进度将丢失。继续吗？", parent=self.root):
                self.client.notice("已取消新对局，当前棋局保持不变。")
                self.refresh()
                return
        if len(tokens) == 1 and name in ("restart", "resign") and self.snapshot is not None:
            prompt = "重新开始会清空当前棋盘和历史。继续吗？" if name == "restart" else "确认当前行棋方认负？"
            if not messagebox.askyesno("确认操作", prompt, parent=self.root):
                self.client.notice("操作已取消。")
                self.refresh()
                return
        self.client.execute(command)
        if name == "legal" and self.client.legal_points is not None:
            self.legal_visible = True
        if not self.client.running:
            self.tools.close()
            return
        self.refresh(sync_setup=name in ("new", "load", "restart") and not self.client.feedback.startswith("错误"))

    def submit(self):
        command = self.entry.get()
        self.entry.delete(0, "end")
        self.dispatch(command)

    def toggle_hints(self):
        self.dispatch("hints off" if self.client.hints else "help")

    def save(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json", filetypes=[("JSON 存档", "*.json")])
        if path:
            self.dispatch("save " + shlex.quote(path))
        else:
            self.client.notice("保存已取消。")
            self.refresh()

    def load(self):
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("JSON 存档", "*.json"), ("所有文件", "*")])
        if path:
            self.dispatch("load " + shlex.quote(path))
        else:
            self.client.notice("读取已取消。")
            self.refresh()

    def is_active(self):
        return (self.snapshot is not None and self.snapshot.state.outcome is None
                and self.client.service.replay is None)

    def geometry(self):
        size = self.snapshot.state.board.size if self.snapshot else 15
        return BoardLayout.fit(size, self.canvas.winfo_width(), self.canvas.winfo_height(),
                               squares=self.snapshot is not None and self.snapshot.rules.key == "reversi")

    def click(self, event):
        if not self.tools.can_play():
            self.client.notice("回放中、AI 思考中或等待网络对方时不能落子。")
            self.refresh()
            return
        if not self.is_active():
            self.client.notice("请选择棋类和尺寸，点击「开始对局」。" if self.snapshot is None else "对局已结束，可以点击「新对局」或悔棋。")
            self.refresh()
            return
        point = self.geometry().hit(event.x, event.y)
        if point is None:
            self.client.notice("请点击棋盘交叉点。")
            self.refresh()
        else:
            row, col = point
            self.dispatch(f"play {row + 1} {col + 1}")

    def hover(self, event):
        self.canvas.delete("hover")
        if not self.is_active() or not self.tools.can_play():
            return
        layout = self.geometry()
        point = layout.hit(event.x, event.y)
        if point is None:
            return
        row, col = point
        if self.snapshot.state.board.cells[row * layout.size + col]:
            return
        if self.legal_visible and point not in (self.client.legal_points or ()):
            return
        x, y = layout.point(row, col)
        r = min(24, layout.step * 0.4)
        self.canvas.create_oval(x-r, y-r, x+r, y+r, outline="#496144", width=2, dash=(3, 3), tags="hover")

    def draw(self):
        self.canvas.delete("all")
        if self.canvas.winfo_width() < 100 or self.canvas.winfo_height() < 100:
            return
        layout = self.geometry()
        left, top = layout.left, layout.top
        right, bottom = layout.point(layout.size - 1, layout.size - 1)
        reversi = self.snapshot and self.snapshot.rules.key == "reversi"
        if reversi:
            half = layout.step / 2
            for row in range(layout.size):
                for col in range(layout.size):
                    x, y = layout.point(row, col)
                    self.canvas.create_rectangle(x-half, y-half, x+half, y+half,
                                                 fill="#3b7561" if (row + col) % 2 else "#346b58", outline="#285746")
            for index in range(layout.size):
                x, y = layout.point(index, index)
                self.canvas.create_text(x, top-half-15, text=index+1, fill=self.palette.muted, font=("Helvetica", 9))
                self.canvas.create_text(left-half-17, y, text=index+1, fill=self.palette.muted, font=("Helvetica", 9))
        else:
            self.canvas.create_rectangle(left-44, top-44, right+44, bottom+44, fill=WOOD, outline="#c5ab7a")
            for index in range(layout.size):
                x, y = layout.point(index, index)
                self.canvas.create_line(left, y, right, y, fill=GRID)
                self.canvas.create_line(x, top, x, bottom, fill=GRID)
                self.canvas.create_text(x, top-34, text=index+1, fill="#725d3d", font=("Helvetica", 9))
                self.canvas.create_text(left-34, y, text=index+1, fill="#725d3d", font=("Helvetica", 9))
        stars = () if reversi else {9: (2, 4, 6), 13: (3, 6, 9), 15: (3, 7, 11), 19: (3, 9, 15)}.get(layout.size, ())
        for row in stars:
            for col in stars:
                x, y = layout.point(row, col)
                self.canvas.create_oval(x-2, y-2, x+2, y+2, fill="#866d46", outline="")
        if self.snapshot is None:
            return
        if self.legal_visible and self.client.legal_points is not None:
            marker = max(2, min(3.5, layout.step * 0.11))
            for row, col in self.client.legal_points:
                x, y = layout.point(row, col)
                self.canvas.create_oval(x-marker, y-marker, x+marker, y+marker,
                                        fill="#c5dfb4" if reversi else WOOD, outline="#d7e6c8" if reversi else "#477156", width=1.4)
        radius = min(24, layout.step * 0.43)
        for index, value in enumerate(self.snapshot.state.board.cells):
            if not value:
                continue
            row, col = divmod(index, layout.size)
            x, y = layout.point(row, col)
            self.canvas.create_oval(x-radius+1, y-radius+2, x+radius+1, y+radius+2, fill="#254e3d" if reversi else "#bba073", outline="")
            self.canvas.create_oval(x-radius, y-radius, x+radius, y+radius,
                                    fill="#25342a" if value == 1 else "#fffdf1",
                                    outline="#14261a" if value == 1 else "#bbaf8c", width=1.2)
            if self.overview.last_move == (row, col):
                dot = max(2.5, radius * 0.19)
                self.canvas.create_oval(x-dot, y-dot, x+dot, y+dot,
                                        fill="#c5dfb4" if value == 1 else "#3c6249", outline="")

    def refresh(self, sync_setup=False):
        self.snapshot = snapshot = self.client.snapshot
        self.overview = view = game_overview(snapshot)
        palette = palette_for(snapshot)
        if palette != self.palette:
            self.apply_palette(palette)
        if snapshot and sync_setup:
            self.kind.set(snapshot.rules.title)
            self.size.set(str(snapshot.state.board.size))
        active = self.is_active()
        can_query = active
        if snapshot and snapshot.rules.key == "reversi" and sync_setup and active:
            self.legal_visible = True
        if not can_query:
            self.legal_visible = False
        elif self.legal_visible and self.client.refresh_legal_moves() is None:
            self.legal_visible = False
        self.legal_button.configure(state="normal" if can_query else "disabled",
                                    text=f"收起 · {len(self.client.legal_points)} 点" if self.legal_visible else "可落点")
        self.kind.configure(state="readonly")
        self.size.configure(state="normal")
        self.new_button.configure(state="normal")
        self.start_button.configure(state="normal")
        if active and sync_setup:
            self.setup.pack_forget()
        elif not active and (snapshot is None or sync_setup):
            self.setup.pack(before=self.status, fill="x", pady=(0, 6))
        self.save_button.configure(state="normal" if snapshot and self.client.service.replay is None else "disabled")
        editable = self.client.service.replay is None
        can_play = self.tools.can_play()
        enabled = {"undo": editable and snapshot is not None and view.moves > 0 and view.undos > 0,
                   "pass": active and can_play and snapshot.rules.supports_pass, "resign": active and can_play}
        for command, button in self.buttons.items():
            button.configure(state="normal" if enabled[command] else "disabled")
        self.board_title.configure(text=view.title if snapshot else "五子棋 / 围棋 / 黑白棋")
        self.headline.configure(text=view.headline if not active else "轮到黑方" if view.actor == Stone.BLACK else "轮到白方")
        metrics = f"第 {view.moves:02d} 手  ·  悔棋 {view.undos}/3"
        self.metrics.configure(text=metrics)
        detail = view.score.replace("\n", " · ") if view.score else view.captures
        if detail:
            self.detail.configure(text=detail)
            self.detail.pack(fill="x", pady=(2, 0))
        else:
            self.detail.pack_forget()
        self.turn_icon.delete("all")
        self.turn_icon.create_oval(2, 3, 19, 20, fill="#1b2a21" if view.actor == Stone.BLACK else "#fffdf1",
                                  outline=self.palette.accent, width=2)
        message = self.client.feedback
        if message.startswith("欢迎"):
            message = "选好棋类与尺寸，点击「开始对局」。"
        if self.legal_visible and message.startswith(("黑方 X可落子", "白方 O可落子")):
            message = f"空心绿点：{snapshot.state.turn.label}可落子 {len(self.client.legal_points)} 处。完整行列清单见右侧日志。"
        error = message.startswith("错误：")
        self.feedback_message = message
        self.feedback.configure(fg=self.palette.error if error else self.palette.text)
        self.fit_feedback()
        self.help_toggle.configure(text="收起提示" if self.client.hints else "规则提示")
        if snapshot and snapshot.rules.key == "reversi":
            hint = "黑棋先行，点击格子落子并翻转夹住的对方棋子；无合法棋步自动跳过，终局子多者胜。"
        elif snapshot and snapshot.rules.supports_pass:
            hint = "「可落点」显示当前方合法位置；先提净死子再双方虚着。白贴 7.5。"
        else:
            hint = "黑棋先走，双方交替落子；自由五子棋，五子或长连获胜。"
        self.hint.configure(text=hint)
        if self.client.hints:
            self.hint.pack(side="bottom", fill="x", pady=(3, 0))
        else:
            self.hint.pack_forget()
        self.canvas.configure(cursor="crosshair" if active else "arrow")
        self.tools.refresh()
        self.draw()


def launch():
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise SystemExit(f"无法打开图形界面：{error}\n请使用 python3 main.py 运行控制台。") from error
    GuiClient(root)
    root.mainloop()
