"""嵌入主窗口的后端日志面板，只读取事件，不执行棋局动作。"""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from .tracing import backend_events


LAYER_NAMES = {"BACKEND": "处理", "RULES": "判定",
               "STORAGE": "存档", "RESULT": "响应", "STATE": "状态"}
BG, PANEL, INK, MUTED = "#101923", "#182534", "#e4edf3", "#91a5b6"


class BackendLogPanel(tk.Frame):
    def __init__(self, parent, recorder):
        super().__init__(parent, bg=BG)
        self.recorder = recorder
        self.last_revision = -1
        self.follow = tk.BooleanVar(master=self, value=True)
        self.errors_only = tk.BooleanVar(master=self, value=False)
        style = ttk.Style(self)
        style.configure("Log.TButton", font=("Helvetica", 10), padding=(7, 3),
                        background=PANEL, foreground=INK, borderwidth=0)
        style.map("Log.TButton", background=[("active", "#294357")])
        outer = tk.Frame(self, bg=BG, padx=14, pady=12)
        outer.pack(fill="both", expand=True)
        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x", pady=(0, 8))
        tk.Label(header, text="后端响应", font=("Helvetica", 14, "bold"),
                 bg=BG, fg=INK).pack(side="left")
        subtitle = tk.Label(outer, text="规则判定 · 处理结果 · 棋局状态", bg=BG,
                            fg=MUTED, font=("Helvetica", 10), anchor="w", justify="left")
        subtitle.pack(fill="x", pady=(0, 8))
        self.summary = tk.Label(outer, text="等待后端响应", bg=PANEL, fg="#9bd9b1",
                                font=("Helvetica", 10), anchor="w", padx=8, pady=6)
        self.summary.pack(fill="x", pady=(0, 8))
        controls = tk.Frame(outer, bg=BG)
        controls.pack(fill="x", pady=(0, 8))
        for label, variable in (("自动跟随", self.follow), ("仅异常请求", self.errors_only)):
            tk.Checkbutton(controls, text=label, variable=variable, command=self.redraw,
                           bg=BG, fg=MUTED, activebackground=BG, activeforeground=INK,
                           selectcolor=PANEL, highlightthickness=0, font=("Helvetica", 10)).pack(side="left")
        ttk.Button(controls, text="导出", width=4, style="Log.TButton", command=self.export).pack(side="right")
        ttk.Button(controls, text="清空", width=4, style="Log.TButton", command=self.clear).pack(side="right", padx=6)
        footer = tk.Label(outer, text="只读日志 · 可拖动中间分隔线调整宽度",
                          bg=BG, fg=MUTED, font=("Helvetica", 10), anchor="w", wraplength=500)
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        for label in (subtitle, self.summary, footer):
            label.configure(justify="left")
            label.bind("<Configure>", lambda event, widget=label:
                       widget.configure(wraplength=max(180, event.width - 20)))
        body = tk.Frame(outer, bg=PANEL)
        body.pack(fill="both", expand=True)
        scrollbar = ttk.Scrollbar(body, orient="vertical")
        scrollbar.pack(side="right", fill="y")
        self.text = tk.Text(body, bg=BG, fg=INK, insertbackground=INK, selectbackground="#3b5870",
                            relief="flat", borderwidth=0, highlightthickness=1,
                            highlightbackground="#263b4b", wrap="word", padx=14, pady=10,
                            font=("Menlo", 10), spacing3=5, yscrollcommand=scrollbar.set,
                            state="disabled", width=1)
        self.text.pack(fill="both", expand=True)
        scrollbar.configure(command=self.text.yview)
        self.text.tag_configure("request", foreground="#8dc7ff", font=("Menlo", 10, "bold"), spacing1=12, spacing3=6)
        self.text.tag_configure("muted", foreground=MUTED)
        self.text.tag_configure("rule", foreground="#cbb6eb")
        self.text.tag_configure("success", foreground="#9bd9b1", font=("Menlo", 10, "bold"))
        self.text.tag_configure("error", foreground="#ffb18f", font=("Menlo", 10, "bold"))
        self.text.tag_configure("empty", foreground=MUTED, spacing1=25)
        self._after = self.after(120, self.poll)
        self.redraw()

    def focus_log(self):
        self.text.focus_set()
        self.redraw()

    def poll(self):
        if self.recorder.revision != self.last_revision:
            self.redraw()
        self._after = self.after(120, self.poll)

    def destroy(self):
        self.after_cancel(self._after)
        super().destroy()

    def visible_events(self):
        return backend_events(self.recorder.events, self.errors_only.get())

    def redraw(self):
        events = self.visible_events()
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
            self.text.insert("end", "等待后端响应。\n\n开始对局后，这里会显示规则判定、处理结果和棋局状态。" if not self.errors_only.get()
                             else "暂时没有异常请求。", "empty")
        self.text.configure(state="disabled")
        if self.follow.get():
            self.text.see("end")
        else:
            self.text.yview_moveto(position)
        total = len({event.request for event in events})
        self.summary.configure(text=f"当前显示 {total} 次后端处理 · {len(events)} 条记录")
        self.last_revision = self.recorder.revision

    def clear(self):
        self.recorder.clear()
        self.redraw()

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.winfo_toplevel(), title="导出当前后端日志",
                                           initialfile="gogogo-backend.txt", defaultextension=".txt",
                                           filetypes=[("文本日志", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(self.recorder.text(self.visible_events()))
            self.summary.configure(text="日志已导出")
        except OSError as error:
            messagebox.showerror("日志导出失败", str(error), parent=self.winfo_toplevel())
