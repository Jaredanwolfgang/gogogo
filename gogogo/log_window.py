"""独立后端日志窗口，只订阅记录器，不执行棋局动作。"""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


LAYER_NAMES = {"CLIENT": "前端", "CALL": "请求", "BACKEND": "后端", "RULES": "规则",
               "STORAGE": "存档", "RESULT": "响应", "STATE": "状态"}
BG, PANEL, INK, MUTED = "#101923", "#182534", "#e4edf3", "#91a5b6"


class BackendLogWindow:
    def __init__(self, root, recorder, on_arrange):
        self.root, self.recorder = root, recorder
        self.window = tk.Toplevel(root)
        self.window.title("GOGOGO · 后端交互日志")
        self.window.configure(bg=BG)
        self.window.protocol("WM_DELETE_WINDOW", self.window.withdraw)
        self.last_revision = -1
        self.follow = tk.BooleanVar(value=True)
        self.errors_only = tk.BooleanVar(value=False)
        style = ttk.Style(root)
        style.configure("Log.TButton", font=("Helvetica", 11), padding=(10, 7),
                        background=PANEL, foreground=INK, borderwidth=0)
        style.map("Log.TButton", background=[("active", "#294357")])
        outer = tk.Frame(self.window, bg=BG, padx=20, pady=20)
        outer.pack(fill="both", expand=True)
        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x", pady=(0, 8))
        tk.Label(header, text="后端判定台", font=("Helvetica", 22, "bold"),
                 bg=BG, fg=INK).pack(side="left")
        ttk.Button(header, text="并排排列", style="Log.TButton", command=on_arrange).pack(side="right")
        subtitle = tk.Label(outer, text="前端请求 → 规则校验 → 后端响应 → 棋局状态", bg=BG,
                            fg=MUTED, font=("Helvetica", 11), anchor="w", justify="left")
        subtitle.pack(fill="x", pady=(0, 16))
        self.summary = tk.Label(outer, text="等待第一条指令", bg=PANEL, fg="#9bd9b1",
                                font=("Helvetica", 12, "bold"), anchor="w", padx=12, pady=12)
        self.summary.pack(fill="x", pady=(0, 12))
        controls = tk.Frame(outer, bg=BG)
        controls.pack(fill="x", pady=(0, 12))
        for label, variable in (("自动跟随", self.follow), ("仅异常请求", self.errors_only)):
            tk.Checkbutton(controls, text=label, variable=variable, command=self.redraw,
                           bg=BG, fg=MUTED, activebackground=BG, activeforeground=INK,
                           selectcolor=PANEL, highlightthickness=0, font=("Helvetica", 10)).pack(side="left")
        ttk.Button(controls, text="导出", width=4, style="Log.TButton", command=self.export).pack(side="right")
        ttk.Button(controls, text="清空", width=4, style="Log.TButton", command=self.clear).pack(side="right", padx=6)
        footer = tk.Label(outer, text="只读监视 · 保留最近 1200 条事件 · 关闭此窗不影响对局",
                          bg=BG, fg=MUTED, font=("Helvetica", 10), anchor="w", wraplength=500)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        def resize_labels(event):
            if event.widget is self.window:
                for label in (subtitle, self.summary, footer):
                    label.configure(wraplength=max(180, event.width - 64), justify="left")
        self.window.bind("<Configure>", resize_labels)
        body = tk.Frame(outer, bg=PANEL)
        body.pack(fill="both", expand=True)
        scrollbar = ttk.Scrollbar(body, orient="vertical")
        scrollbar.pack(side="right", fill="y")
        self.text = tk.Text(body, bg=BG, fg=INK, insertbackground=INK, selectbackground="#3b5870",
                            relief="flat", borderwidth=0, highlightthickness=1,
                            highlightbackground="#263b4b", wrap="word", padx=14, pady=10,
                            font=("Menlo", 11), spacing3=7, yscrollcommand=scrollbar.set,
                            state="disabled", width=1)
        self.text.pack(fill="both", expand=True)
        scrollbar.configure(command=self.text.yview)
        self.text.tag_configure("request", foreground="#8dc7ff", font=("Menlo", 12, "bold"), spacing1=16, spacing3=8)
        self.text.tag_configure("muted", foreground=MUTED)
        self.text.tag_configure("rule", foreground="#cbb6eb")
        self.text.tag_configure("success", foreground="#9bd9b1")
        self.text.tag_configure("error", foreground="#ffb18f")
        self.text.tag_configure("empty", foreground=MUTED, spacing1=25)
        self._after = self.window.after(120, self.poll)
        self.redraw()

    def show(self):
        self.window.deiconify()
        self.window.lift()
        self.redraw()

    def poll(self):
        if self.window.state() != "withdrawn" and self.recorder.revision != self.last_revision:
            self.redraw()
        self._after = self.window.after(120, self.poll)

    def redraw(self):
        events = self.recorder.events
        if self.errors_only.get():
            failed = {event.request for event in events if event.level == "error"}
            events = tuple(event for event in events if event.request in failed)
        position = self.text.yview()[0]
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        last_request = None
        for event in events:
            if event.request != last_request:
                self.text.insert("end", f"#{event.request:04d}  ·  {event.time}\n", "request")
                last_request = event.request
            tag = event.level if event.level in ("success", "error") else "rule" if event.layer == "RULES" else "muted" if event.layer == "STATE" else None
            self.text.insert("end", f"{LAYER_NAMES.get(event.layer, event.layer)}  ", "muted")
            self.text.insert("end", event.message + "\n", tag or ())
        if not events:
            self.text.insert("end", "这里会显示实际执行过程。\n\n在对弈窗口开始一局，或输入一条指令。" if not self.errors_only.get()
                             else "暂时没有异常请求。", "empty")
        self.text.configure(state="disabled")
        if self.follow.get():
            self.text.see("end")
        else:
            self.text.yview_moveto(position)
        total = self.recorder.request_count
        self.summary.configure(text=f"已处理 {total} 条请求  ·  当前显示 {len(events)} 条事件")
        self.last_revision = self.recorder.revision

    def clear(self):
        self.recorder.clear()
        self.redraw()

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.window, title="导出交互日志",
                                           initialfile="gogogo-interactions.txt", defaultextension=".txt",
                                           filetypes=[("文本日志", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(self.recorder.text())
            self.summary.configure(text="日志已导出")
        except OSError as error:
            messagebox.showerror("日志导出失败", str(error), parent=self.window)
