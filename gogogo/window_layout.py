"""单窗口的初始尺寸和左右分栏比例，不依赖 Tk。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class WindowRect:
    x: int
    y: int
    width: int
    height: int

    @property
    def geometry(self):
        return f"{self.width}x{self.height}+{self.x}+{self.y}"


def workspace_window(screen_width, screen_height):
    width = min(1600, max(1, screen_width - 32))
    height = min(960, max(1, screen_height - 110))
    return WindowRect(max(0, (screen_width - width) // 2), 48, width, height)


def split_position(width):
    """默认给棋盘约三分之二宽度，同时保留日志的最小阅读空间。"""
    return max(520, min(round(width * 0.64), width - 347))
