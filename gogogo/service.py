"""客户端共用的应用门面；业务规则与输入输出设备无关。"""
from .model import GameError
from .rules import GameFactory
from .storage import JsonGameRepository
from .tracing import ignore_trace


class GameService:
    def __init__(self, factory=None, repository=None, trace=ignore_trace):
        self.factory = factory if factory is not None else GameFactory()
        self.repository = repository if repository is not None else JsonGameRepository(self.factory)
        self.session = None
        self.set_trace(trace)

    def set_trace(self, trace):
        self.trace = trace
        if hasattr(self.repository, "trace"):
            self.repository.trace = trace
        if self.session is not None:
            self.session.trace = trace

    def require_session(self):
        self.trace("BACKEND", "检查是否已有对局")
        if self.session is None:
            raise GameError("游戏尚未开始，请先使用 new gomoku 15 或 new go 9。")
        return self.session

    def new(self, game, size):
        self.trace("BACKEND", f"创建请求：类型 {game}，边长 {size}；先验证参数并创建新会话")
        # 允许随时开新局；创建成功后才替换，参数错误不能丢掉旧对局。
        session = self.factory.create(game, size, trace=self.trace)
        self.session = session
        self.trace("BACKEND", "新会话替换当前对局；初始化空棋盘、黑方先行及完整悔棋额度")
        return f"已开始{session.rules.title}，棋盘 {size}×{size}，黑方先行。"

    def restart(self):
        old = self.require_session()
        self.session = self.factory.create(old.rules.key, old.state.board.size, trace=self.trace)
        self.trace("BACKEND", "新空棋盘替换旧会话；历史和悔棋额度重置")
        return "已重新开始；棋盘、历史和悔棋次数已重置。"

    def play(self, row, col):
        return self.require_session().play(row, col)

    def legal_moves(self):
        return self.require_session().legal_moves()

    def pass_turn(self):
        return self.require_session().pass_turn()

    def undo(self):
        return self.require_session().undo()

    def resign(self):
        return self.require_session().resign()

    def save(self, filename):
        self.trace("STORAGE", f"请求保存至 {filename}")
        self.repository.save(self.require_session(), filename)
        return f"已保存到 {filename}。"

    def load(self, filename):
        self.trace("STORAGE", f"请求读取 {filename}；校验成功前保留当前局面")
        session = self.repository.load(filename)
        session.trace = self.trace
        self.session = session
        self.trace("BACKEND", "存档验证通过，整体替换当前会话")
        return f"已从 {filename} 恢复局面、历史和悔棋次数。"
