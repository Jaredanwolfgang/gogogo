"""可替换的落子策略；搜索只读局面，最终动作仍经正式规则重新校验。"""
from abc import ABC, abstractmethod
from functools import lru_cache
import math
import random

from .model import GameError


popcount = getattr(int, "bit_count", lambda value: bin(value).count("1"))


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit
        mask ^= bit


class ReversiPosition:
    """搜索用位棋盘适配器，方向掩码阻止跨行；与领域规则做差分测试。"""
    def __init__(self, size):
        self.size = size
        self.full = (1 << (size * size)) - 1
        left = sum(1 << (r * size) for r in range(size))
        right = left << (size - 1)
        self.shifts = ((1, self.full ^ right), (-1, self.full ^ left),
                       (size, self.full), (-size, self.full),
                       (size + 1, self.full ^ right), (size - 1, self.full ^ left),
                       (-size + 1, self.full ^ right), (-size - 1, self.full ^ left))
        self.corners = sum(1 << i for i in (0, size - 1, size * (size - 1), size * size - 1))
        self.edges = left | right | ((1 << size) - 1) | (((1 << size) - 1) << (size * (size - 1)))
        self.near_corners = []
        for r, c in ((0, 0), (0, size - 1), (size - 1, 0), (size - 1, size - 1)):
            dr, dc = 1 if r == 0 else -1, 1 if c == 0 else -1
            near = sum(1 << (rr * size + cc) for rr, cc in ((r + dr, c), (r, c + dc), (r + dr, c + dc)))
            self.near_corners.append((1 << (r * size + c), near))

    def shift(self, value, direction, mask):
        value &= mask
        return ((value << direction) & self.full) if direction > 0 else value >> -direction

    def moves(self, player, opponent):
        legal = 0
        for direction, mask in self.shifts:
            frontier = self.shift(player, direction, mask) & opponent
            line = frontier
            while frontier:
                frontier = self.shift(frontier, direction, mask) & opponent & ~line
                line |= frontier
            legal |= self.shift(line, direction, mask)
        return legal & ~(player | opponent) & self.full

    def place(self, player, opponent, move):
        flips = 0
        for direction, mask in self.shifts:
            frontier = self.shift(move, direction, mask)
            line = 0
            while frontier & opponent:
                line |= frontier
                frontier = self.shift(frontier, direction, mask)
            if frontier & player:
                flips |= line
        return player | flips | move, opponent & ~flips

    def evaluate(self, player, opponent):
        pm, om = self.moves(player, opponent), self.moves(opponent, player)
        difference = popcount(player) - popcount(opponent)
        if not pm and not om:
            return 10000 + difference if difference > 0 else -10000 + difference if difference < 0 else 0
        empty = self.full ^ (player | opponent)
        adjacent = 0
        for direction, mask in self.shifts:
            adjacent |= self.shift(empty, direction, mask)
        danger = 0
        for corner, near in self.near_corners:
            if empty & corner:
                danger += popcount(player & near) - popcount(opponent & near)
        # 中盘优先角、行动力和少暴露边界；残局逐渐提高子数权重。
        remaining = popcount(empty)
        weight = 1 if remaining > self.size * 2 else 5
        return (120 * (popcount(player & self.corners) - popcount(opponent & self.corners))
                + 12 * (popcount(pm) - popcount(om))
                + 8 * (popcount(player & self.edges) - popcount(opponent & self.edges))
                - 28 * danger - 8 * (popcount(player & adjacent) - popcount(opponent & adjacent))
                + weight * difference)

    @staticmethod
    def from_board(board, player):
        own = sum(1 << i for i, v in enumerate(board.cells) if v == player)
        other = sum(1 << i for i, v in enumerate(board.cells) if v == player.opponent)
        return own, other


@lru_cache(maxsize=6)
def engine(size):
    return ReversiPosition(size)


class MoveStrategy(ABC):
    @abstractmethod
    def choose(self, session):
        """返回零基坐标，None 表示围棋虚着。不得修改会话。"""


class RandomAI(MoveStrategy):
    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def choose(self, session):
        moves = tuple(session.rules.legal_moves(session.state.board, session.state.turn, session.seen))
        # 围棋随机玩家在足够多手后接受虚着，避免无目的填眼无限拖延。
        if session.rules.supports_pass and (not moves or session.move_count >= session.state.board.size ** 2 * 2):
            return None
        if not moves:
            raise GameError("当前 AI 没有合法动作。")
        return self.rng.choice(moves)


class HeuristicAI(RandomAI):
    def choose(self, session):
        if session.rules.key != "reversi":
            raise GameError("二级和三级 AI 专用于黑白棋；其他棋类可使用一级 AI。")
        e = engine(session.state.board.size)
        p, o = e.from_board(session.state.board, session.state.turn)
        moves = list(bits(e.moves(p, o)))
        self.rng.shuffle(moves)
        move = max(moves, key=lambda m: e.evaluate(*e.place(p, o, m)))
        return divmod(move.bit_length() - 1, e.size)


class SearchNode:
    def __init__(self, e, player, opponent, sign=1, move=None):
        self.player, self.opponent, self.sign, self.move = player, opponent, sign, move
        self.visits, self.total = 0, 0.0
        self.children = []
        self.untried = list(bits(e.moves(player, opponent)))
        if not self.untried and e.moves(opponent, player):
            self.untried = [None]


class MctsAI(HeuristicAI):
    """UCT 选择/扩展/截断模拟/回传；残局少于十个空位时精确求解。"""
    def __init__(self, seed=None, iterations=240):
        super().__init__(seed)
        self.iterations = iterations
        self.last_search = {}

    def choose(self, session):
        if session.rules.key != "reversi":
            return super().choose(session)
        e = engine(session.state.board.size)
        p, o = e.from_board(session.state.board, session.state.turn)
        root = SearchNode(e, p, o)
        if not root.untried:
            raise GameError("当前 AI 没有合法动作。")
        if popcount(e.full ^ (p | o)) <= 9:
            move = max(root.untried, key=lambda m: -self._solve(e, *reversed(e.place(p, o, m)), -1000, 1000))
            self.last_search = {"method": "exact", "iterations": 0}
            return divmod(move.bit_length() - 1, e.size)
        for _ in range(self.iterations):
            node, path = root, [root]
            while not node.untried and node.children:
                log = math.log(node.visits + 1)
                node = max(node.children, key=lambda child:
                           node.sign * child.total / child.visits
                           + 0.85 * math.sqrt(log / child.visits))
                path.append(node)
            if node.untried:
                move = node.untried.pop(self.rng.randrange(len(node.untried)))
                a, b = (node.player, node.opponent) if move is None else e.place(node.player, node.opponent, move)
                child = SearchNode(e, b, a, -node.sign, move)
                node.children.append(child)
                node = child
                path.append(node)
            reward = node.sign * self._rollout(e, node.player, node.opponent)
            for ancestor in path:
                ancestor.visits += 1
                ancestor.total += reward
        best = max(root.children, key=lambda child: child.visits)
        self.last_search = {"method": "UCT", "iterations": self.iterations,
                            "branches": len(root.children), "best_visits": best.visits}
        return divmod(best.move.bit_length() - 1, e.size)

    def _rollout(self, e, player, opponent):
        sign = 1
        # 有限深度随机模拟，主要按评分行动；末端用两层对抗搜索减少噪声。
        for _ in range(4):
            moves = list(bits(e.moves(player, opponent)))
            if not moves:
                if not e.moves(opponent, player):
                    break
                player, opponent, sign = opponent, player, -sign
                continue
            if self.rng.random() < 0.15:
                move = self.rng.choice(moves)
            else:
                move = max(moves, key=lambda m: e.evaluate(*e.place(player, opponent, m)))
            a, b = e.place(player, opponent, move)
            player, opponent, sign = b, a, -sign
        value = self._minimax(e, player, opponent, 2, -20000, 20000)
        return sign * math.tanh(value / 250)

    def _minimax(self, e, p, o, depth, alpha, beta):
        moves = list(bits(e.moves(p, o)))
        if not moves:
            return -self._minimax(e, o, p, depth, -beta, -alpha) if e.moves(o, p) else e.evaluate(p, o)
        if depth == 0:
            return e.evaluate(p, o)
        moves.sort(key=lambda m: e.evaluate(*e.place(p, o, m)), reverse=True)
        best = -20000
        for move in moves:
            a, b = e.place(p, o, move)
            score = -self._minimax(e, b, a, depth - 1, -beta, -alpha)
            best, alpha = max(best, score), max(alpha, score)
            if alpha >= beta:
                break
        return best

    def _solve(self, e, p, o, alpha, beta):
        moves = list(bits(e.moves(p, o)))
        if not moves:
            if not e.moves(o, p):
                return popcount(p) - popcount(o)
            return -self._solve(e, o, p, -beta, -alpha)
        moves.sort(key=lambda m: bool(m & e.corners), reverse=True)
        best = -1000
        for move in moves:
            a, b = e.place(p, o, move)
            value = -self._solve(e, b, a, -beta, -alpha)
            best, alpha = max(best, value), max(alpha, value)
            if alpha >= beta:
                break
        return best


def make_strategy(kind, seed=None):
    classes = {"random": RandomAI, "heuristic": HeuristicAI, "mcts": MctsAI}
    if kind not in classes:
        raise GameError("请选择 AI 等级 random、heuristic 或 mcts。")
    return classes[kind](seed)
