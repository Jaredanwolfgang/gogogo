"""统一参与者抽象：游客、登录用户和 AI 共享对局席位接口。"""
from dataclasses import dataclass
from typing import Optional

from .model import GameError


@dataclass(frozen=True)
class Participant:
    kind: str = "human"
    username: Optional[str] = None

    def __post_init__(self):
        if self.kind not in ("human", "random", "heuristic", "mcts"):
            raise GameError("参与者类型须为 human、random、heuristic 或 mcts。")
        if self.kind != "human" and self.username is not None:
            raise GameError("AI 席位不能绑定用户账号。")

    @property
    def is_ai(self):
        return self.kind != "human"

    @property
    def label(self):
        levels = {"random": "AI · 一级随机", "heuristic": "AI · 二级评分", "mcts": "AI · 三级 MCTS"}
        return levels[self.kind] if self.is_ai else self.username or "游客"

    def metadata(self):
        return {"kind": self.kind, "username": self.username}
