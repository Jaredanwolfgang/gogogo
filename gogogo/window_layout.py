"""根据屏幕尺寸计算两个互不重叠的窗口位置，便于一起录制。"""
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


def paired_windows(screen_width, screen_height):
    margin, gap, top = 16, 12, 48
    available = max(1, screen_width - margin * 2 - gap)
    game_width = min(int(available * 0.62), max(1, available - 400))
    log_width = available - game_width
    height = min(960, max(300, screen_height - 110))
    return (WindowRect(margin, top, game_width, height),
            WindowRect(margin + game_width + gap, top, log_width, height))
