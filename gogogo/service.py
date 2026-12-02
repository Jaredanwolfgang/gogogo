"""客户端共用的应用门面；业务规则与输入输出设备无关。"""
import queue

from .model import GameError, Stone
from .rules import GameFactory
from .storage import JsonGameRepository
from .tracing import ignore_trace
from .accounts import AccountRepository
from .players import Participant
from .ai import make_strategy
from .replay import Replay
from .snapshot import session_snapshot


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
        self.connection = None
        self.lan_host = None
        self.network_revision = -1
        self.network_connected = ()
        self.network_username = None
        self.network_feedback = ""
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
        if self.connection is not None:
            return self._network_command("new", game, size)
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
        if self.connection is not None:
            return self._network_command("restart")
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
        if self.replay is not None:
            raise GameError("回放模式只读；原录像文件已保存，请退出回放后保存当前对局。")
        self.trace("STORAGE", f"请求保存至 {filename}")
        self.repository.save(self.require_session(), filename)
        self._sync_records()
        return f"已保存到 {filename}。"

    def load(self, filename):
        if self.connection is not None:
            raise GameError("请先离开联机房间再读取本地存档。")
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
        if self.connection is not None:
            return self._network_command(method, *args)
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
        return (self.connection is None and self.replay is None and self.session is not None and self.session.state.outcome is None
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
        if self.connection is not None:
            raise GameError("请先离开联机房间再观看回放。")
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

    def host_room(self, game, size, color="black", port=8765):
        from .network import LanHost, LanConnection
        if self.connection is not None:
            raise GameError("请先离开当前房间。")
        side = self.color(color)
        username = self.players[side - 1].username
        host = LanHost(game, size, port=port)
        try:
            connection = LanConnection("127.0.0.1", host.port, host.code, side, username, host.host_secret)
            self._attach_network(connection, username)
        except Exception:
            host.close()
            raise
        self.lan_host = host
        return f"房间已创建：端口 {host.port}，房间码 {host.code}；你执{side.label}，等待对方加入。"

    def join_room(self, address, port, code, account_side="white"):
        from .network import LanConnection
        if self.connection is not None:
            raise GameError("请先离开当前房间。")
        username = self.players[self.color(account_side) - 1].username
        connection = LanConnection(address, port, code, username=username)
        self._attach_network(connection, username)
        return f"已加入房间，你执{connection.color.label}。双方状态由房主统一裁决。"

    def _attach_network(self, connection, username):
        try:
            self.repository.decode(connection.initial["game"])
        except Exception:
            connection.close()
            raise
        self.connection = connection
        self.network_username = username
        self.network_revision = -1
        self.replay = None
        self._record_players = {}
        self._settled = False
        self._network_update(connection.initial)

    def _network_update(self, packet):
        if (type(packet.get("revision")) is not int or packet["revision"] < 0
                or type(packet.get("connected")) is not list
                or any(type(c) is not int or c not in (1, 2) for c in packet["connected"])
                or len(set(packet["connected"])) != len(packet["connected"])
                or "game" not in packet):
            raise GameError("网络状态数据格式无效。")
        if packet["revision"] < self.network_revision:
            return
        if (self.session is not None and packet["revision"] == self.network_revision
                and packet["game"] == self.repository.encode(self.session)
                and tuple(packet["connected"]) == self.network_connected):
            return
        session = self.repository.decode(packet["game"])
        fresh = self.session is None or self.session.game_id != session.game_id
        self.session = session
        self.session.trace = self.trace
        self.network_revision = packet["revision"]
        self.network_connected = tuple(packet["connected"])
        self.network_feedback = str(packet.get("event_message", "双方局面已同步。"))[:1500]
        if fresh:
            self._record_players = {}
            self._settled = False
        color = self.connection.color
        if self.network_username and session.players[color - 1]["username"] == self.network_username:
            self._record_players = {color: self.network_username}
        try:
            self._sync_records()
        except GameError as error:
            self.trace("BACKEND", f"棋局已同步，战绩暂未写入：{error}；保存时重试。", "error")

    def _network_command(self, action, *args):
        self.poll_network()
        response = self.connection.call(action, args, self.network_revision)
        if "game" in response:
            self._network_update(response)
        if not response["ok"]:
            raise GameError(response["message"])
        self.trace("BACKEND", f"房主确认版本 {self.network_revision}；双方接收同一局面")
        return response["message"]

    def poll_network(self):
        if self.connection is None:
            return False
        changed = False
        while True:
            try:
                packet = self.connection.updates.get_nowait()
            except queue.Empty:
                break
            if packet["type"] == "disconnected":
                self.network_connected = ()
                self.network_feedback = "网络已断开，请离开房间后重新连接。"
                self.trace("BACKEND", "网络已断开：" + packet["message"], "error")
                changed = True
            elif packet["revision"] >= self.network_revision:
                before = (self.snapshot, self.network_connected, self.session.players)
                self._network_update(packet)
                if before != (self.snapshot, self.network_connected, self.session.players):
                    self.trace("BACKEND", f"接收房主局面，版本 {self.network_revision}，已连接 {len(self.network_connected)}/2")
                    self.trace("RESULT", self.network_feedback, "success")
                    changed = True
        return changed

    def leave_room(self):
        if self.connection is not None:
            self.connection.close()
        if self.lan_host is not None:
            self.lan_host.close()
        self.connection, self.lan_host = None, None
        self.network_connected = ()
        self._record_players = {}
        self._settled = False
        return "已离开房间；保留棋盘供保存，继续操作不计战绩。"
