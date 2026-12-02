"""传给展示层的不可变数据；不暴露会话动作或规则算法。"""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, Tuple

from .model import GameState


@dataclass(frozen=True)
class RuleInfo:
    key: str
    title: str
    supports_pass: bool


@dataclass(frozen=True)
class SessionSnapshot:
    rules: RuleInfo
    state: GameState
    move_count: int
    undo_remaining: int
    events: Tuple[Mapping[str, Any], ...]


def session_snapshot(session, include_events=True):
    if session is None:
        return None
    rules = session.rules
    return SessionSnapshot(RuleInfo(rules.key, rules.title, rules.supports_pass),
                           session.state, session.move_count, session.undo_remaining,
                           tuple(MappingProxyType(event) for event in session.events) if include_events else ())
