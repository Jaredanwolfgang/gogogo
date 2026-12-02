"""客户端共用的应用门面；业务规则与输入输出设备无关。"""
from .model import GameError
from .rules import GameFactory
from .storage import JsonGameRepository
from .tracing import ignore_trace
from .accounts import AccountRepository
from .players import Participant
from .ai import make_strategy
from .replay import Replay
from .snapshot import session_snapshot
from .model import Stone


class GameService:
    def __init__(self, factory=None, repository=None, trace=ignore_trace, accounts=None):
        self.factory = factory if factory is not None else GameFactory()
        self.repository = repository if repository is not None else JsonGameRepository(self.factory)
        self.session = None
        self.accounts = accounts if accounts is not None else AccountRepository()
        self.players = [Participant(), Participant()]
        self.replay = None
        self._record_players = {}
        self._settled = False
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
        if game != "reversi" and any(p.kind in ("heuristic", "mcts") for p in self.players):
            raise GameError("二级 / 三级 AI 适用于黑白棋；五子棋和围棋请选择真人或一级 AI。")
        session.players = tuple(p.metadata() for p in self.players)
        self.session = session
        self.replay = None
        self._record_players = {Stone(i + 1): p.username for i, p in enumerate(self.players) if p.username}
        self._settled = False
        self.trace("BACKEND", "新会话替换当前对局；初始化棋盘、黑方先行及完整悔棋额度")
        return f"已开始{session.rules.title}，棋盘 {size}×{size}，黑方先行。"

    def restart(self):
        old = self.require_session()
        return self.new(old.rules.key, old.state.board.size)

    def play(self, row, col):
        self._human_turn()
        return self._action("play", row, col)

    def legal_moves(self):
        if self.replay is not None:
            raise GameError("请先退出回放再查询当前棋局。")
        return self.require_session().legal_moves()

    def pass_turn(self):
        self._human_turn()
        return self._action("pass_turn")

    def undo(self):
        return self._action("undo")

    def resign(self):
        self._human_turn()
        return self._action("resign")

    def save(self, filename):
        self.trace("STORAGE", f"请求保存至 {filename}")
        self.repository.save(self.require_session(), filename)
        self._sync_records()
        return f"已保存到 {filename}。"

    def load(self, filename):
        self.trace("STORAGE", f"请求读取 {filename}；校验成功前保留当前局面")
        session = self.repository.load(filename)
        session.trace = self.trace
        self.session = session
        self.replay = None
        self._record_players = {}
        self._settled = False
        self.trace("BACKEND", "存档验证通过，整体替换当前会话")
        return f"已从 {filename} 恢复局面、历史和悔棋次数；续局不计入账号战绩。"

    @staticmethod
    def color(value):
        if value not in ("black", "white", "黑", "白"):
            raise GameError("席位须为 black（黑方）或 white（白方）。")
        return Stone.BLACK if value in ("black", "黑") else Stone.WHITE

    def configure_player(self, color, kind):
        color = self.color(color)
        old = self.players[color - 1]
        self.players[color - 1] = Participant(kind, old.username if kind == "human" else None)
        return f"下一局{color.label}：{self.players[color - 1].label}。"

    def authenticate(self, action, color, username, password):
        color = self.color(color)
        if action not in ("login", "register"):
            raise GameError("账号操作不合法。")
        if self.players[color.opponent - 1].username == username:
            raise GameError("同一账号不能同时占据双方席位。")
        username = getattr(self.accounts, action)(username, password)
        self.players[color - 1] = Participant("human", username)
        return f"{username} 已登录下一局{color.label}；开始新局后生效。"

    def logout(self, color):
        color = self.color(color)
        self.players[color - 1] = Participant()
        return f"下一局{color.label}已设为游客。"

    def _human_turn(self):
        session = self.require_session()
        if session.players[session.state.turn - 1]["kind"] != "human":
            raise GameError("当前轮到 AI，请使用 AI 单步或自动对战。")

    def _action(self, method, *args):
        if self.replay is not None:
            raise GameError("回放模式只读；请先退出回放。")
        message = getattr(self.require_session(), method)(*args)
        try:
            self._sync_records()
        except GameError as error:
            # 棋局已提交，不能因磁盘故障误报落子失败；保存时可重试结算。
            message += f" 战绩暂未同步：{error}；请检查账号路径后保存重试。"
        return message

    def _sync_records(self):
        if self.session is None or not self._record_players:
            return
        outcome = self.session.state.outcome
        if outcome is not None or self._settled:
            self.accounts.settle(self.session.game_id, self._record_players,
                                 None if outcome is None else outcome.winner, finished=outcome is not None)
            self._settled = outcome is not None
            self.trace("BACKEND", "账号战绩已结算" if self._settled else "终局已撤销，账号战绩同步回滚")

    @property
    def ai_pending(self):
        return (self.replay is None and self.session is not None and self.session.state.outcome is None
                and self.session.players[self.session.state.turn - 1]["kind"] != "human")

    def ai_job(self):
        """返回脱离主会话的计算任务；后台线程只能读取这份独立副本。"""
        if not self.ai_pending:
            raise GameError("当前没有等待落子的 AI。")
        session = self.repository.decode(self.repository.encode(self.session))
        token = (session.game_id, len(session.events))
        strategy = make_strategy(session.players[session.state.turn - 1]["kind"])
        return token, strategy, session

    def apply_ai(self, token, move):
        session = self.require_session()
        if not self.ai_pending or token != (session.game_id, len(session.events)):
            raise GameError("AI 计算期间棋局已变化，已丢弃旧结果。")
        self.trace("BACKEND", f"AI 返回动作 {move}；通过正式规则验证后提交")
        return self._action("pass_turn") if move is None else self._action("play", *move)

    def ai_step(self):
        token, strategy, session = self.ai_job()
        return self.apply_ai(token, strategy.choose(session))

    def start_replay(self, filename):
        source = self.repository.load(filename)
        replay = Replay(source, self.factory)
        self.replay = replay
        self.trace("BACKEND", f"已建立 {replay.length + 1} 帧只读快照；保留当前对局")
        return replay.seek(0)

    def seek_replay(self, index):
        if self.replay is None:
            raise GameError("尚未进入回放模式。")
        return self.replay.seek(index)

    def stop_replay(self):
        self.replay = None
        return "已退出回放，返回原对局。"

    @property
    def snapshot(self):
        return self.replay.snapshot if self.replay is not None else session_snapshot(self.session)

    def player_labels(self):
        seats = (self.replay.players if self.replay else self.session.players if self.session
                 else tuple(p.metadata() for p in self.players))
        labels = []
        for metadata in seats:
            player = Participant(**metadata)
            label = player.label
            if player.username:
                try:
                    games, wins = self.accounts.stats(player.username)
                    label += f" · {games} 场 / {wins} 胜"
                except GameError:
                    label += " · 战绩暂不可读"
            labels.append(label)
        return tuple(labels)
