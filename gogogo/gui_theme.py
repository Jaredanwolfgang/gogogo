"""按行棋方或终局胜者选择对弈窗口主题；日志窗口独立配色。"""
from dataclasses import dataclass

from .model import Stone


@dataclass(frozen=True)
class Palette:
    key: str
    bg: str
    surface: str
    raised: str
    text: str
    muted: str
    accent: str
    on_accent: str
    border: str
    error: str


NEUTRAL = Palette('ready', '#edece5', '#fafbf6', '#e2e7dc', '#283b30', '#617165', '#3d6c51', '#ffffff', '#ced8ca', '#a2452d')
BLACK = Palette('black', '#17241f', '#21332b', '#2c4438', '#f0f3e9', '#b4c4b6', '#c5dcae', '#1c3325', '#3d5948', '#ffc29b')
WHITE = Palette('white', '#f0ede4', '#fffdf5', '#e6ecdf', '#29392e', '#626f60', '#48674a', '#ffffff', '#ced6c2', '#a2452d')


def palette_for(snapshot):
    if snapshot is None:
        return NEUTRAL
    outcome = snapshot.state.outcome
    actor = outcome.winner if outcome is not None else snapshot.state.turn
    return BLACK if actor == Stone.BLACK else WHITE if actor == Stone.WHITE else NEUTRAL
