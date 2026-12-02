"""对局聚合根：验证生命周期，以不可变快照实现一步悔棋。"""
from .model import Board, GameError, GameState, Outcome
from .tracing import ignore_trace
from uuid import uuid4


class GameSession:
    undo_limit = 3
    event_limit = 5000

    def __init__(self, rules, size, trace=ignore_trace):
        self.trace = trace
        self.rules = rules
        self._history = [GameState(rules.initial_board(size))]
        self._events = []
        self._undos = 0
        self.game_id = uuid4().hex
        self.players = ({"kind": "human", "username": None}, {"kind": "human", "username": None})

    @property
    def state(self):
        return self._history[-1]

    @property
    def events(self):
        return tuple(dict(event) for event in self._events)

    @property
    def undo_remaining(self):
        return self.undo_limit - self._undos

    @property
    def move_count(self):
        return len(self._history) - 1

    @property
    def seen(self):
        return frozenset(state.board.cells for state in self._history)

    def _check_capacity(self):
        if len(self._events) >= self.event_limit:
            raise GameError("单局操作记录已达 5000 次上限，请重新开始。")

    def _check_active(self):
        self.trace("BACKEND", "检查对局未结束及动作记录容量")
        self._check_capacity()
        if self.state.outcome is not None:
            raise GameError("对局已结束，请开始新局、重新开始或悔棋。")

    def play(self, row, col):
        self._check_active()
        previous = self.state
        board, captured = self.rules.place(previous.board, previous.turn, row, col, self.seen, trace=self.trace)
        action = "翻转" if self.rules.key == "reversi" else "提子"
        self.trace("BACKEND", f"落子合法；本手{action} {captured}，开始终局判断")
        captures = list(previous.captures)
        captures[previous.turn - 1] += captured
        seen = self.seen | {board.cells}
        outcome = self.rules.outcome(board, previous.turn, row, col, seen, 0, trace=self.trace)
        turn = self.rules.next_turn(board, previous.turn, seen)
        self._history.append(GameState(board, turn, 0, tuple(captures), outcome))
        self._events.append({"action": "play", "row": row, "col": col})
        self.trace("BACKEND", f"提交不可变棋局快照；终局={outcome is not None}")
        action = "翻转" if self.rules.key == "reversi" else "提子"
        message = f"{previous.turn.label} 落子 ({row + 1}, {col + 1})；{action} {captured}。"
        if outcome is None and turn == previous.turn:
            message += f"{turn.opponent.label}无合法棋步，被迫弃权；仍由{turn.label}落子。"
            self.trace("RULES", "对方无合法棋步，自动跳过该回合")
        return message

    def legal_moves(self):
        self._check_active()
        state = self.state
        self.trace("RULES", f"为{state.turn.label}逐点复用落子校验；占点及规则禁止的位置均排除")
        points = tuple(self.rules.legal_moves(state.board, state.turn, self.seen))
        self.trace("RULES", f"检查完成：{len(points)} 个合法落点；查询未提交落子或改变历史")
        return points

    def pass_turn(self):
        self._check_active()
        if not self.rules.supports_pass:
            raise GameError(f"{self.rules.title}不允许主动虚着。")
        previous = self.state
        passes = previous.passes + 1
        self.trace("BACKEND", f"围棋允许虚着；连续次数 {previous.passes} → {passes}")
        outcome = self.rules.outcome(previous.board, previous.turn, None, None, self.seen, passes, trace=self.trace)
        self._history.append(GameState(previous.board, previous.turn.opponent, passes,
                                       previous.captures, outcome))
        self._events.append({"action": "pass"})
        return f"{previous.turn.label} 虚着；连续虚着 {passes} 次。"

    def resign(self):
        self._check_active()
        previous = self.state
        self.trace("BACKEND", f"{previous.turn.label} 认负，立即判定对方获胜")
        outcome = Outcome(previous.turn.opponent, f"{previous.turn.label} 认负")
        self._history.append(GameState(previous.board, previous.turn, previous.passes,
                                       previous.captures, outcome))
        self._events.append({"action": "resign"})
        return f"{previous.turn.label} 已认负。"

    def undo(self):
        self.trace("BACKEND", f"校验悔棋：已有 {self.move_count} 手，剩余 {self.undo_remaining} 次")
        self._check_capacity()
        if len(self._history) == 1:
            raise GameError("无棋子可悔：当前没有可撤销的行棋。")
        if self.undo_remaining <= 0:
            raise GameError("悔棋次数超过限制：每局双方合计最多 3 次。")
        self.trace("BACKEND", "移除最后一份快照，同时恢复棋盘、轮次、提子数和终局状态")
        self._history.pop()
        self._undos += 1
        self._events.append({"action": "undo"})
        return f"已悔棋一步；剩余悔棋 {self.undo_remaining} 次。"

    def summary(self):
        state = self.state
        outcome = state.outcome
        return {
            "cells": list(state.board.cells), "turn": int(state.turn),
            "passes": state.passes, "captures": list(state.captures),
            "move_count": self.move_count, "undo_remaining": self.undo_remaining,
            "outcome": None if outcome is None else {
                "winner": None if outcome.winner is None else int(outcome.winner),
                "reason": outcome.reason,
                "score": None if outcome.score is None else list(outcome.score),
            },
        }
