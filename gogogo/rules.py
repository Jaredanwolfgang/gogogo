"""规则策略不读写文件、不接收终端输入，也不改变传入的棋盘。"""
from abc import ABC, abstractmethod

from .model import Board, GameError, Outcome, Stone
from .tracing import ignore_trace


class RuleStrategy(ABC):
    key = ""
    title = ""
    supports_pass = False

    def initial_board(self, size):
        return Board.empty(size)

    def next_turn(self, board, player, seen):
        return player.opponent

    @abstractmethod
    def place(self, board, player, row, col, seen, trace=ignore_trace):
        """返回 (新棋盘, 提子数)，非法操作抛出 GameError。"""

    @abstractmethod
    def outcome(self, board, player, row, col, seen, passes, trace=ignore_trace):
        """返回终局结果，未结束则返回 None。"""

    def legal_moves(self, board, player, seen):
        """按行列枚举合法落点，复用真实落子校验；探测不提交局面或输出日志。"""
        for index, value in enumerate(board.cells):
            if value:
                continue
            row, col = divmod(index, board.size)
            try:
                self.place(board, player, row, col, seen)
            except GameError:
                continue
            yield row, col

    @staticmethod
    def prepare(board, player, row, col, trace=ignore_trace):
        trace("RULES", f"校验坐标类型与范围，棋盘边长 {board.size}")
        index = board.index(row, col)
        trace("RULES", f"坐标合法：{row + 1} 行 {col + 1} 列；检查交叉点是否为空")
        if board.cells[index]:
            raise GameError("该位置已有棋子。")
        cells = list(board.cells)
        cells[index] = int(player)
        return index, cells


class GomokuRules(RuleStrategy):
    key, title = "gomoku", "五子棋"

    def place(self, board, player, row, col, seen, trace=ignore_trace):
        _, cells = self.prepare(board, player, row, col, trace=trace)
        return Board(board.size, tuple(cells)), 0

    def outcome(self, board, player, row, col, seen, passes, trace=ignore_trace):
        counts = []
        # 自由五子棋：四个方向，五子或长连均获胜，无禁手。
        for dr, dc in ((1, 0), (0, 1), (1, 1), (1, -1)):
            count = 1
            for sign in (-1, 1):
                r, c = row + sign * dr, col + sign * dc
                while (0 <= r < board.size and 0 <= c < board.size
                       and board.cells[r * board.size + c] == player):
                    count += 1
                    r, c = r + sign * dr, c + sign * dc
            counts.append(count)
            if count >= 5:
                trace("RULES", f"方向 ({dr},{dc}) 连续 {count} 子，满足连五胜利条件")
                return Outcome(player, "连成五子")
        trace("RULES", f"四方向连续子数 {counts}，尚未连五；检查棋盘是否已满")
        if 0 not in board.cells:
            return Outcome(None, "棋盘已满，平局")
        return None


class GoRules(RuleStrategy):
    key, title, supports_pass = "go", "围棋", True

    def __init__(self, komi=7.5):
        self.komi = komi

    def place(self, board, player, row, col, seen, trace=ignore_trace):
        index, cells = self.prepare(board, player, row, col, trace=trace)
        tentative = Board(board.size, tuple(cells))
        captured, examined = set(), set()
        # 先同时找出邻接的无气敌方棋块，再统一移除，最后判断自杀。
        for neighbor in board.neighbors(index):
            if cells[neighbor] == player.opponent and neighbor not in examined:
                group, liberties = tentative.group(neighbor)
                trace("RULES", f"相邻敌方棋块：{len(group)} 子，{len(liberties)} 口气")
                examined.update(group)
                if not liberties:
                    captured.update(group)
        for point in captured:
            cells[point] = 0
        trace("RULES", f"统一移除无气敌子：{len(captured)} 子")
        result = Board(board.size, tuple(cells))
        liberties = result.group(index)[1]
        trace("RULES", f"提子后己方棋块剩余 {len(liberties)} 口气；检查自杀")
        if not liberties:
            raise GameError("禁止自杀：落子后己方棋块无气。")
        trace("RULES", f"比较 {len(seen)} 个有效历史盘面，检查全局同形")
        if result.cells in seen:
            raise GameError("禁止全局同形：该落子将重复历史局面（劫）。")
        return result, len(captured)

    def has_legal_move(self, board, player, seen):
        return next(self.legal_moves(board, player, seen), None) is not None

    def score(self, board):
        """面积计分：盘上棋子 + 仅与己方相邻的空域，白贴 7.5 点。"""
        scores = [float(board.cells.count(1)), float(board.cells.count(2))]
        visited = set()
        for index, value in enumerate(board.cells):
            if value or index in visited:
                continue
            region, colors, pending = {index}, set(), [index]
            visited.add(index)
            while pending:
                for neighbor in board.neighbors(pending.pop()):
                    color = board.cells[neighbor]
                    if color:
                        colors.add(color)
                    elif neighbor not in visited:
                        visited.add(neighbor)
                        region.add(neighbor)
                        pending.append(neighbor)
            if len(colors) == 1:
                scores[colors.pop() - 1] += len(region)
        scores[1] += self.komi
        return tuple(scores)

    def outcome(self, board, player, row, col, seen, passes, trace=ignore_trace):
        trace("RULES", f"围棋终局检查：连续虚着 {passes}/2；必要时检查双方合法落点")
        reason = None
        if passes >= 2:
            reason = "双方连续虚着，面积计分"
        elif (not self.has_legal_move(board, Stone.BLACK, seen)
              and not self.has_legal_move(board, Stone.WHITE, seen)):
            reason = "双方均无合法落点，面积计分"
        if reason:
            black, white = self.score(board)
            trace("RULES", f"{reason}：黑 {black:g}，白 {white:g}（含贴白 {self.komi:g}）")
            winner = None if black == white else Stone.BLACK if black > white else Stone.WHITE
            return Outcome(winner, reason, (black, white))
        trace("RULES", "未满足终局条件，继续对局")
        return None


class ReversiRules(RuleStrategy):
    """八方向夹子；无棋可下自动跳过，终局按盘上子数判胜。"""
    key, title = "reversi", "黑白棋"
    directions = tuple((r, c) for r in (-1, 0, 1) for c in (-1, 0, 1) if r or c)

    def initial_board(self, size):
        board = Board.empty(size)
        if size % 2:
            raise GameError("黑白棋使用偶数边长（8～18），推荐 8×8。")
        cells = list(board.cells)
        low, high = size // 2 - 1, size // 2
        for r, c, color in ((low, low, 2), (high, high, 2),
                            (low, high, 1), (high, low, 1)):
            cells[r * size + c] = color
        return Board(size, tuple(cells))

    def flips(self, board, player, row, col):
        index = board.index(row, col)
        if board.cells[index]:
            return ()
        flipped = []
        for dr, dc in self.directions:
            line = []
            r, c = row + dr, col + dc
            while 0 <= r < board.size and 0 <= c < board.size:
                value = board.cells[r * board.size + c]
                if value == player.opponent:
                    line.append(r * board.size + c)
                else:
                    if value == player and line:
                        flipped.extend(line)
                    break
                r, c = r + dr, c + dc
        return tuple(flipped)

    def legal_moves(self, board, player, seen):
        for index, value in enumerate(board.cells):
            if not value:
                row, col = divmod(index, board.size)
                if self.flips(board, player, row, col):
                    yield row, col

    def place(self, board, player, row, col, seen, trace=ignore_trace):
        _, cells = self.prepare(board, player, row, col, trace)
        flips = self.flips(board, player, row, col)
        if not flips:
            raise GameError("黑白棋落子必须夹住并翻转至少一枚对方棋子。")
        for index in flips:
            cells[index] = int(player)
        trace("RULES", f"八方向夹子检查通过，共翻转 {len(flips)} 子")
        return Board(board.size, tuple(cells)), len(flips)

    def next_turn(self, board, player, seen):
        if next(self.legal_moves(board, player.opponent, seen), None) is not None:
            return player.opponent
        return player

    def outcome(self, board, player, row, col, seen, passes, trace=ignore_trace):
        if (next(self.legal_moves(board, Stone.BLACK, seen), None) is not None
                or next(self.legal_moves(board, Stone.WHITE, seen), None) is not None):
            return None
        black, white = board.cells.count(1), board.cells.count(2)
        winner = None if black == white else Stone.BLACK if black > white else Stone.WHITE
        reason = "棋盘已满" if 0 not in board.cells else "双方均无合法棋步"
        trace("RULES", f"{reason}；黑 {black} 子，白 {white} 子")
        return Outcome(winner, reason, (black, white))


class GameFactory:
    """注册式简单工厂；每个工厂只创建并复用一份无对局状态的规则策略。"""
    def __init__(self):
        self._rules = {rule.key: rule for rule in (GomokuRules(), GoRules(), ReversiRules())}

    def register(self, rule):
        if not isinstance(rule, RuleStrategy) or not rule.key:
            raise GameError("需要带有名称的规则策略。")
        self._rules[rule.key] = rule

    def rules(self, key):
        try:
            return self._rules[key]
        except (KeyError, TypeError) as error:
            raise GameError("未知游戏类型，请使用 gomoku、go 或 reversi。") from error

    def create(self, key, size, trace=ignore_trace):
        from .session import GameSession
        return GameSession(self.rules(key), size, trace=trace)
