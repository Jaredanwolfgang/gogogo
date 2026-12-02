"""只读回放游标：保留每个动作后的快照，包括悔棋、虚着和认负。"""
from .model import GameError
from .snapshot import session_snapshot
from dataclasses import replace
from types import MappingProxyType


class Replay:
    def __init__(self, source, factory):
        session = factory.create(source.rules.key, source.state.board.size)
        session.players = source.players
        self.players = source.players
        self.frames = [session_snapshot(session, include_events=False)]
        self.events = tuple(MappingProxyType(event) for event in source.events)
        self.descriptions = ["初始局面"]
        for event in source.events:
            action = event["action"]
            if action == "play":
                message = session.play(event["row"], event["col"])
            else:
                message = {"pass": session.pass_turn, "undo": session.undo,
                           "resign": session.resign}[action]()
            self.frames.append(session_snapshot(session, include_events=False))
            self.descriptions.append(message)
        self.index = 0

    @property
    def snapshot(self):
        # 每帧不复制整个历史；只在展示时构造当前动作前缀，避免平方级内存。
        return replace(self.frames[self.index], events=self.events[:self.index])

    @property
    def length(self):
        return len(self.frames) - 1

    def seek(self, index):
        if type(index) is not int or not 0 <= index <= self.length:
            raise GameError(f"回放步数须在 0～{self.length} 之间。")
        self.index = index
        return f"回放 {index}/{self.length} · {self.descriptions[index]}"
