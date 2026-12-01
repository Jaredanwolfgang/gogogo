"""对弈窗口仅负责输入与只读快照展示，判定过程由独立日志窗口呈现。"""
import shlex
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .controller import CommandController
from .gui_theme import NEUTRAL, palette_for
from .gui_view import BoardLayout, game_overview
from .log_window import BackendLogWindow
from .model import Stone
from .window_layout import paired_windows


KINDS = {"五子棋": "gomoku", "围棋": "go"}
WOOD, GRID = "#e7cb99", "#9c8056"


class GuiClient:
    def __init__(self, root, controller=None):
        self.root = root
        self.client = controller if controller is not None else CommandController()
        self.snapshot = self.client.snapshot
        self.overview = game_overview(self.snapshot)
        self.palette, self.painted = NEUTRAL, []
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        root.title("GOGOGO · 五子棋与围棋")
        root.minsize(500, 500)
        self.paint(root, bg="bg")
        root._surface = "bg"
        self.toolbar_design = (("悔棋", "undo"), ("重新开始", "restart"), ("虚着", "pass"), ("认负", "resign"))
        self.build()
        self.log_window = BackendLogWindow(root, self.client.trace, self.arrange_windows)
        self.arrange_windows()
        self.refresh(sync_setup=True)
        root.bind("<Control-Shift-L>", lambda event: self.log_window.show())
        root.bind("<Control-Shift-P>", lambda event: self.arrange_windows())
        root.bind("<Configure>", self.resize_text)
        root.after(100, self.entry.focus_set)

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
        s.configure("Front.TButton", font=("Helvetica", 11), padding=(10, 7),
                    background=p.surface, foreground=p.text, borderwidth=0, focuscolor=p.accent)
        s.map("Front.TButton", background=[("active", p.raised)], foreground=[("disabled", p.muted)])
        s.configure("Front.Primary.TButton", font=("Helvetica", 11, "bold"), padding=(12, 7),
                    background=p.accent, foreground=p.on_accent, borderwidth=0)
        s.map("Front.Primary.TButton", background=[("disabled", p.raised), ("active", p.accent)],
              foreground=[("disabled", p.muted), ("!disabled", p.on_accent)])
        s.configure("Front.TEntry", font=("Helvetica", 12), padding=7, fieldbackground=p.surface,
                    foreground=p.text, insertcolor=p.text, bordercolor=p.border,
                    lightcolor=p.border, darkcolor=p.border)
        for name in ("Front.TCombobox", "Front.TSpinbox"):
            s.configure(name, font=("Helvetica", 11), padding=6, fieldbackground=p.surface,
                        background=p.raised, foreground=p.text, arrowcolor=p.text, bordercolor=p.border,
                        lightcolor=p.border, darkcolor=p.border, arrowsize=12)
            s.map(name, fieldbackground=[("disabled", p.raised), ("readonly", p.surface)],
                  foreground=[("disabled", p.muted), ("readonly", p.text)])
        self.root.option_add('*TCombobox*Listbox.background', p.surface)
        self.root.option_add('*TCombobox*Listbox.foreground', p.text)

    def build(self):
        outer = self.frame(self.root, padx=18, pady=16)
        outer.pack(fill="both", expand=True)
        header = self.frame(outer)
        header.pack(fill="x", pady=(0, 13))
        self.label(header, "GOGOGO", size=22, bold=True).pack(side="left")
        ttk.Button(header, text="后端日志 ↗", style="Front.TButton",
                   command=lambda: self.log_window.show()).pack(side="right")
        ttk.Button(header, text="并排排列", style="Front.TButton", command=self.arrange_windows).pack(side="right", padx=6)

        setup = self.frame(outer)
        setup.pack(fill="x", pady=(0, 12))
        self.kind = ttk.Combobox(setup, values=tuple(KINDS), width=6, state="readonly", style="Front.TCombobox")
        self.kind.set("五子棋")
        self.kind.pack(side="left")
        self.size = ttk.Spinbox(setup, from_=8, to=19, width=3, style="Front.TSpinbox")
        self.size.set("15")
        self.size.pack(side="left", padx=(8, 4))
        self.label(setup, "路", size=10, tone="muted").pack(side="left", padx=(0, 10))
        self.new_button = ttk.Button(setup, text="开始新局", style="Front.Primary.TButton", command=self.new)
        self.new_button.pack(side="left")
        ttk.Button(setup, text="读取", width=4, style="Front.TButton", command=self.load).pack(side="right")
        self.save_button = ttk.Button(setup, text="保存", width=4, style="Front.TButton", command=self.save)
        self.save_button.pack(side="right", padx=5)

        banner = self.frame(outer, "surface", padx=14, pady=12, highlightthickness=1)
        self.paint(banner, highlightbackground="border")
        banner.pack(fill="x", pady=(0, 12))
        self.turn_icon = tk.Canvas(banner, width=32, height=42, highlightthickness=0)
        self.paint(self.turn_icon, bg="surface")
        self.turn_icon.pack(side="left", padx=(0, 10))
        turn = self.frame(banner, "surface")
        turn.pack(side="left", fill="x", expand=True)
        self.headline = self.label(turn, size=23, bold=True)
        self.headline.pack(anchor="w")
        self.detail = self.label(turn, size=10, tone="muted", wraplength=320)
        self.detail.pack(anchor="w", pady=(3, 0))
        self.metrics = self.label(banner, size=11, tone="muted")
        self.metrics.configure(justify="right", anchor="e")
        self.metrics.pack(side="right", padx=(10, 0))

        # 固定保留操作提示与命令输入区，剩余空间交给棋盘。
        command = self.frame(outer)
        command.pack(side="bottom", fill="x", pady=(10, 0))
        self.label(command, "指令", size=10, tone="muted").pack(side="left", padx=(0, 8))
        self.entry = ttk.Entry(command, style="Front.TEntry")
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda event: self.submit())
        ttk.Button(command, text="执行 ↵", style="Front.TButton", command=self.submit).pack(side="left", padx=(8, 0))
        tips = self.frame(outer)
        tips.pack(side="bottom", fill="x", pady=(8, 0))
        self.hint = self.label(tips, size=10, tone="muted", wraplength=600)
        self.hint.pack(side="left", fill="x", expand=True)
        self.help_toggle = ttk.Button(tips, text="收起提示", style="Front.TButton", command=self.toggle_hints)
        self.help_toggle.pack(side="right", padx=(8, 0))
        feedback_box = self.frame(outer, "raised", padx=12, pady=10)
        feedback_box.pack(side="bottom", fill="x", pady=(10, 0))
        self.feedback_title = self.label(feedback_box, "操作提示", size=10, tone="accent", bold=True)
        self.feedback_title.pack(anchor="w")
        self.feedback = self.label(feedback_box, size=12, wraplength=650)
        self.feedback.pack(fill="x", pady=(4, 0))

        board = self.frame(outer, "surface", highlightthickness=1)
        self.paint(board, highlightbackground="border")
        board.pack(fill="both", expand=True)
        board_header = self.frame(board, "surface", padx=13, pady=10)
        board_header.pack(fill="x")
        self.board_title = self.label(board_header, size=11, bold=True)
        self.board_title.pack(side="left")
        self.label(board_header, "圆点标记最后一手", size=10, tone="muted").pack(side="right")
        actions = self.frame(board, "surface", padx=6, pady=7)
        actions.pack(side="bottom", fill="x")
        self.buttons = {}
        for column, (title, cmd) in enumerate(self.toolbar_design):
            actions.grid_columnconfigure(column, weight=1)
            button = ttk.Button(actions, text=title, style="Front.TButton", command=lambda c=cmd: self.dispatch(c))
            button.grid(row=0, column=column, sticky="ew", padx=3)
            self.buttons[cmd] = button
        self.canvas = tk.Canvas(board, width=460, height=420, highlightthickness=0)
        self.paint(self.canvas, bg="surface")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda event: self.draw())
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Motion>", self.hover)
        self.canvas.bind("<Leave>", lambda event: self.canvas.delete("hover"))
        self.apply_palette(self.palette)

    def arrange_windows(self):
        game, log = paired_windows(self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        self.root.minsize(min(500, game.width), min(500, game.height))
        self.root.geometry(game.geometry)
        self.log_window.window.minsize(min(360, log.width), min(500, log.height))
        self.log_window.window.geometry(log.geometry)
        self.log_window.window.deiconify()
        self.log_window.window.lift()
        self.root.lift()

    def resize_text(self, event):
        if event.widget is self.root:
            self.feedback.configure(wraplength=max(240, event.width - 70))
            self.hint.configure(wraplength=max(200, event.width - 150))
            self.detail.configure(wraplength=max(180, event.width - 260))

    def new(self):
        self.dispatch(f"new {KINDS[self.kind.get()]} {self.size.get()}")

    def dispatch(self, command):
        try:
            tokens = shlex.split(command)
        except ValueError:
            tokens = []
        name = tokens[0].lower() if tokens else ""
        if len(tokens) == 1 and name in ("restart", "resign") and self.snapshot is not None:
            prompt = "重新开始会清空当前棋盘和历史。继续吗？" if name == "restart" else "确认当前行棋方认负？"
            if not messagebox.askyesno("确认操作", prompt, parent=self.root):
                self.client.notice("操作已取消。")
                self.refresh()
                return
        self.client.execute(command)
        if not self.client.running:
            self.root.destroy()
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
        return self.snapshot is not None and self.snapshot.state.outcome is None

    def geometry(self):
        size = self.snapshot.state.board.size if self.snapshot else 15
        return BoardLayout.fit(size, self.canvas.winfo_width(), self.canvas.winfo_height())

    def click(self, event):
        if not self.is_active():
            self.client.notice("请选择棋类和尺寸，开始新局。" if self.snapshot is None else "对局已结束，可以开始新局或悔棋。")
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
        if not self.is_active():
            return
        layout = self.geometry()
        point = layout.hit(event.x, event.y)
        if point is None:
            return
        row, col = point
        if self.snapshot.state.board.cells[row * layout.size + col]:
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
        self.canvas.create_rectangle(left-30, top-30, right+30, bottom+30, fill=WOOD, outline="#c5ab7a")
        for index in range(layout.size):
            x, y = layout.point(index, index)
            self.canvas.create_line(left, y, right, y, fill=GRID)
            self.canvas.create_line(x, top, x, bottom, fill=GRID)
            self.canvas.create_text(x, top-17, text=index+1, fill="#725d3d", font=("Helvetica", 9))
            self.canvas.create_text(left-17, y, text=index+1, fill="#725d3d", font=("Helvetica", 9))
        stars = {9: (2, 4, 6), 13: (3, 6, 9), 15: (3, 7, 11), 19: (3, 9, 15)}.get(layout.size, ())
        for row in stars:
            for col in stars:
                x, y = layout.point(row, col)
                self.canvas.create_oval(x-2, y-2, x+2, y+2, fill="#866d46", outline="")
        if self.snapshot is None:
            return
        radius = min(24, layout.step * 0.43)
        for index, value in enumerate(self.snapshot.state.board.cells):
            if not value:
                continue
            row, col = divmod(index, layout.size)
            x, y = layout.point(row, col)
            self.canvas.create_oval(x-radius+1, y-radius+2, x+radius+1, y+radius+2, fill="#bba073", outline="")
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
        self.kind.configure(state="disabled" if active else "readonly")
        self.size.configure(state="disabled" if active else "normal")
        self.new_button.configure(state="disabled" if active else "normal")
        self.save_button.configure(state="normal" if snapshot else "disabled")
        enabled = {"restart": snapshot is not None, "undo": snapshot is not None and view.moves > 0 and view.undos > 0,
                   "pass": active and snapshot.rules.supports_pass, "resign": active}
        for command, button in self.buttons.items():
            button.configure(state="normal" if enabled[command] else "disabled")
        self.board_title.configure(text=view.title if snapshot else "棋盘预览 / 15 × 15")
        self.headline.configure(text=view.headline if not active else "轮到黑方" if view.actor == Stone.BLACK else "轮到白方")
        self.detail.configure(text=view.detail)
        metrics = f"第 {view.moves:02d} 手  ·  悔棋 {view.undos}/3"
        if view.score:
            metrics += "\n" + view.score
        elif view.captures:
            metrics += "\n" + view.captures.replace("     ", "\n")
        self.metrics.configure(text=metrics)
        self.turn_icon.delete("all")
        self.turn_icon.create_oval(2, 7, 29, 34, fill="#1b2a21" if view.actor == Stone.BLACK else "#fffdf1",
                                  outline=self.palette.accent, width=2)
        message = self.client.feedback
        if message.startswith("欢迎"):
            message = "选好棋类与尺寸，开始一局。右侧日志窗口会同步显示判定过程。"
        error = message.startswith("错误：")
        self.feedback_title.configure(text="请检查操作" if error else "执行提示",
                                      fg=self.palette.error if error else self.palette.accent)
        self.feedback.configure(text=message[:140] + ("…" if len(message) > 140 else ""),
                                fg=self.palette.error if error else self.palette.text)
        self.help_toggle.configure(text="收起提示" if self.client.hints else "展开提示")
        if not self.client.hints:
            hint = "操作提示已收起。"
        elif snapshot and snapshot.rules.supports_pass:
            hint = "点击交叉点落子；先提净死子，再双方虚着计分。白贴 7.5。"
        else:
            hint = "黑白交替落子；横、竖、斜线连成五子获胜。"
        self.hint.configure(text=hint)
        self.canvas.configure(cursor="crosshair" if active else "arrow")
        self.draw()


def launch():
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise SystemExit(f"无法打开图形界面：{error}\n请使用 python3 main.py 运行控制台。") from error
    GuiClient(root)
    root.mainloop()
