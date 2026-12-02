"""局域网请求/响应适配器。房主串行裁决，版本号拒绝过期操作，双方接收同一快照。"""
import json
import queue
import secrets
import socket
import threading

from .accounts import AccountRepository
from .model import GameError, Stone
from .rules import GameFactory
from .storage import JsonGameRepository


MAX_FRAME = 2 * 1024 * 1024


def receive(stream):
    raw = stream.readline(MAX_FRAME + 1)
    if not raw:
        raise GameError("对方已断开连接。")
    if len(raw) > MAX_FRAME or not raw.endswith(b"\n"):
        raise GameError("网络消息过大或格式不完整。")
    try:
        message = json.loads(raw.decode("utf-8"), object_pairs_hook=JsonGameRepository._object,
                             parse_constant=JsonGameRepository._invalid_constant)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise GameError("网络 JSON 无效。") from error
    if type(message) is not dict:
        raise GameError("网络消息必须是对象。")
    return message


def send(connection, message):
    raw = json.dumps(message, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
    if len(raw) > MAX_FRAME:
        raise GameError("网络消息超过大小上限。")
    connection.sendall(raw)


def close_socket(connection):
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    connection.close()


class LanHost:
    """服务器拥有唯一可修改会话；不接收或传输任何账号密码。"""
    def __init__(self, game="reversi", size=8, host="0.0.0.0", port=0):
        if type(port) is not int or not 0 <= port <= 65535:
            raise GameError("房主端口须为 0～65535 的整数（0 表示自动分配）。")
        self.factory = GameFactory()
        self.repository = JsonGameRepository(self.factory)
        self.session = self.factory.create(game, size)
        self.revision = 0
        self.message = "等待双方进入房间。"
        self.code = secrets.token_hex(4)
        self.host_secret = secrets.token_hex(24)
        self.peers = {}
        self.lock = threading.RLock()
        self.closed = False
        self.handlers = threading.BoundedSemaphore(4)
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.listener.bind((host, port))
            self.listener.listen(4)
            self.listener.settimeout(0.3)
            self.port = self.listener.getsockname()[1]
        except OSError:
            self.listener.close()
            raise
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self.closed:
            try:
                connection, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            # 未认证连接不占用席位；握手有期限，限制同时等待握手的连接数。
            with self.lock:
                if len(self.peers) >= 2 or not self.handlers.acquire(blocking=False):
                    connection.close()
                    continue
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _state(self):
        return {"game": self.repository.encode(self.session), "revision": self.revision,
                "connected": sorted(self.peers), "event_message": self.message}

    def _publish(self):
        packet = {"type": "state", **self._state()}
        for peer in list(self.peers.values()):
            try:
                send(peer["socket"], packet)
            except (OSError, GameError):
                close_socket(peer["socket"])

    def _serve(self, connection):
        color = None
        try:
            connection.settimeout(5)
            with connection.makefile("rb") as stream:
                hello = receive(stream)
                with self.lock:
                    if hello.get("type") != "join" or hello.get("code") != self.code:
                        raise GameError("房间码不正确。")
                    is_host = hello.get("host_secret") == self.host_secret
                    requested = hello.get("color")
                    if is_host:
                        if requested not in (1, 2) or type(requested) is not int:
                            raise GameError("请选择黑方或白方。")
                        assigned = Stone(requested)
                    else:
                        host_peer = next((c for c, peer in self.peers.items() if peer["host"]), None)
                        if host_peer is None:
                            raise GameError("请等待房主进入房间。")
                        assigned = Stone(host_peer).opponent
                    if assigned in self.peers:
                        raise GameError("该席位已被占用。")
                    username = hello.get("username")
                    if username is not None:
                        AccountRepository.username(username)
                    if username and any(peer["username"] == username for peer in self.peers.values()):
                        raise GameError("双方不能使用相同用户名。")
                    color = assigned
                    self.peers[color] = {"socket": connection, "host": is_host, "username": username}
                    if self.session.move_count == 0:
                        self._assign_players()
                    send(connection, {"type": "joined", "color": int(color), "is_host": is_host, **self._state()})
                    self._publish()
                connection.settimeout(None)
                while not self.closed:
                    request = receive(stream)
                    with self.lock:
                        try:
                            message = self._execute(color, request)
                            response = {"type": "response", "id": request.get("id"), "ok": True,
                                        "message": message, **self._state()}
                        except (GameError, TypeError, KeyError, ValueError) as error:
                            response = {"type": "response", "id": request.get("id"), "ok": False,
                                        "message": str(error), **self._state()}
                        send(connection, response)
                        if response["ok"]:
                            self._publish()
        except (OSError, GameError, ValueError) as error:
            try:
                send(connection, {"type": "error", "message": str(error)})
            except (OSError, GameError):
                pass
        finally:
            with self.lock:
                if color is not None and self.peers.get(color, {}).get("socket") is connection:
                    del self.peers[color]
                    self._publish()
            close_socket(connection)
            self.handlers.release()

    def _assign_players(self):
        self.session.players = tuple({"kind": "human", "username": self.peers.get(Stone(c), {}).get("username")}
                                     for c in (1, 2))

    def _execute(self, color, request):
        if request.get("type") != "command" or type(request.get("id")) is not int:
            raise GameError("请求类型或编号无效。")
        revision = request.get("revision")
        if type(revision) is not int or revision != self.revision:
            raise GameError("棋局版本已变化，请等待同步后重试。")
        action, args = request.get("action"), request.get("args")
        arity = {"play": 2, "pass_turn": 0, "resign": 0, "undo": 0, "new": 2, "restart": 0}
        if type(action) is not str or action not in arity or type(args) is not list or len(args) != arity[action]:
            raise GameError("不支持的网络指令或参数。")
        if action in ("new", "restart"):
            if not self.peers[color]["host"]:
                raise GameError("只有房主可以开始新局。")
            game, size = args if action == "new" else (self.session.rules.key, self.session.state.board.size)
            session = self.factory.create(game, size)
            self.session = session
            self._assign_players()
            message = "房主已开始新局，双方状态已同步。"
        else:
            if len(self.peers) != 2:
                raise GameError("正在等待另一位玩家连接，棋局已暂停。")
            if action != "undo" and self.session.state.turn != color:
                raise GameError("尚未轮到你落子。")
            message = getattr(self.session, action)(*args)
        self.revision += 1
        self.message = message
        return message

    def close(self):
        self.closed = True
        self.listener.close()
        with self.lock:
            for peer in list(self.peers.values()):
                close_socket(peer["socket"])


class LanConnection:
    """读取线程只收包；主线程取更新后才改变界面及本地镜像。"""
    def __init__(self, address, port, code, color=Stone.BLACK, username=None, host_secret=None):
        if type(port) is not int or not 1 <= port <= 65535:
            raise GameError("连接端口须为 1～65535 的整数。")
        self.updates = queue.Queue()
        self.pending = {}
        self.lock = threading.Lock()
        self.sequence = 0
        self.closed = False
        self.socket = socket.create_connection((address, port), timeout=3)
        try:
            send(self.socket, {"type": "join", "code": code, "color": int(color),
                               "username": username, "host_secret": host_secret})
            self.stream = self.socket.makefile("rb")
            joined = receive(self.stream)
            if joined.get("type") != "joined":
                raise GameError(joined.get("message", "加入房间失败。"))
            if (type(joined.get("color")) is not int or joined["color"] not in (1, 2)
                    or type(joined.get("is_host")) is not bool):
                raise GameError("服务器返回的席位信息无效。")
            self.color = Stone(joined["color"])
            self.is_host = joined["is_host"]
            self.initial = joined
            self.socket.settimeout(None)
            threading.Thread(target=self._read, daemon=True).start()
        except Exception:
            close_socket(self.socket)
            if hasattr(self, "stream"):
                self.stream.close()
            raise

    def _read(self):
        try:
            while not self.closed:
                packet = receive(self.stream)
                if packet.get("type") == "response":
                    with self.lock:
                        waiter = self.pending.get(packet.get("id"))
                    if waiter is not None:
                        waiter.put(packet)
                elif packet.get("type") == "state":
                    self.updates.put(packet)
                elif packet.get("type") == "error":
                    raise GameError(packet.get("message", "网络错误。"))
        except (OSError, GameError, ValueError, TypeError) as error:
            if not self.closed:
                self.updates.put({"type": "disconnected", "message": str(error)})
            with self.lock:
                for waiter in self.pending.values():
                    waiter.put({"ok": False, "message": "连接已断开。"})
        finally:
            self.closed = True
            close_socket(self.socket)
            self.stream.close()

    def call(self, action, args, revision):
        if self.closed:
            raise GameError("连接已断开，请离开房间后重新连接。")
        waiter = queue.Queue()
        with self.lock:
            self.sequence += 1
            request_id = self.sequence
            self.pending[request_id] = waiter
        try:
            send(self.socket, {"type": "command", "id": request_id, "action": action,
                               "args": list(args), "revision": revision})
            packet = waiter.get(timeout=3)
            return packet
        except queue.Empty as error:
            self.close()
            raise GameError("网络响应超时；已断开以避免重复提交，请重新连接检查局面。") from error
        except OSError as error:
            raise GameError(f"网络发送失败：{error}") from error
        finally:
            with self.lock:
                self.pending.pop(request_id, None)

    def close(self):
        self.closed = True
        close_socket(self.socket)
