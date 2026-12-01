"""实例级、容量受限的执行日志；通过依赖注入传递，不依赖界面。"""
from collections import deque
from dataclasses import dataclass
from datetime import datetime


def ignore_trace(layer, message, level="info"):
    """无日志需求时使用的空接收器，规则探测和存档重放默认静默。"""


@dataclass(frozen=True)
class TraceEvent:
    sequence: int
    request: int
    time: str
    layer: str
    message: str
    level: str


class TraceRecorder:
    def __init__(self, capacity=1200):
        if capacity < 1:
            raise ValueError("日志容量必须大于零。")
        self._events = deque(maxlen=capacity)
        self.request_count = 0
        self.sequence = 0
        self.revision = 0
        self._request = 0

    @property
    def events(self):
        return tuple(self._events)

    def begin(self, command):
        self.request_count += 1
        self._request = self.request_count
        self("CLIENT", f"指令 → {command}")

    def end(self):
        self._request = 0

    def __call__(self, layer, message, level="info"):
        self.sequence += 1
        now = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self._events.append(TraceEvent(self.sequence, self._request, now, layer, str(message)[:1500], level))
        self.revision += 1

    def clear(self):
        self._events.clear()
        self.revision += 1

    def text(self):
        return "\n".join(f"{e.time}  #{e.request:04d}  {e.layer:<8} {e.level.upper():<5} {e.message}"
                         for e in self.events) + "\n"
