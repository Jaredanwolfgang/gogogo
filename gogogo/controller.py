"""桌面端与控制台共用的命令控制器，不依赖 Tk 或终端输入输出。"""
import shlex

from .model import GameError
from .service import GameService
from .snapshot import session_snapshot
from .tracing import TraceRecorder


class CommandController:
    def __init__(self, service=None, trace=None):
        self.service = service if service is not None else GameService()
        self.trace = trace if trace is not None else TraceRecorder()
        self.service.set_trace(self.trace)
        self.hints = True
        self.running = True
        self.legal_points = None
        self.feedback = "欢迎。输入 new gomoku 15 或 new go 9 开始对局。"

    def execute(self, line):
        before = self.snapshot
        safe_line = line
        if line.strip().split(" ", 1)[0].lower() in ("login", "register"):
            safe_line = "账号操作（参数已隐藏，请使用账号对话框或控制台隐藏输入）"
        self.trace.begin(safe_line)
        backend_called = False
        try:
            self.service.poll_network()
            tokens = shlex.split(line)
            if not tokens:
                raise GameError("请输入指令；help 可查看帮助。")
            name, *args = tokens
            name = name.lower()
            arities = {"new": 2, "play": 2, "save": 1, "load": 1, "hints": 1,
                       "restart": 0, "pass": 0, "undo": 0, "resign": 0,
                       "show": 0, "help": 0, "quit": 0, "legal": 0,
                       "player": 2, "logout": 1, "step": 0, "replay": 1,
                       "seek": 1, "live": 0, "host": 4, "join": 4, "leave": 0}
            if name not in arities:
                raise GameError(f"未知指令：{name}。输入 help 查看帮助。")
            if len(args) != arities[name]:
                raise GameError(f"{name} 需要 {arities[name]} 个参数。")
            # 参数转换也属于前端解析；只有转换成功才记录后端调用。
            if name == "new":
                size = int(args[1])
            elif name == "play":
                row, col = (int(value) - 1 for value in args)
            self.trace("CLIENT", f"语法通过：{name}，参数 {args}")
            if name in ("new", "play", "restart", "pass", "undo", "resign", "save", "load", "legal",
                        "player", "logout", "step", "replay", "seek", "live", "host", "join", "leave"):
                self.trace("CALL", f"前端 → 后端：{name}")
                backend_called = True
            else:
                self.trace("CLIENT", "界面指令：仅改变提示或客户端状态")
            if name == "new":
                message = self.service.new(args[0].lower(), size)
            elif name == "play":
                message = self.service.play(row, col)
            elif name in ("save", "load"):
                message = getattr(self.service, name)(args[0])
            elif name == "pass":
                message = self.service.pass_turn()
            elif name in ("restart", "undo", "resign"):
                message = getattr(self.service, name)()
            elif name == "player":
                message = self.service.configure_player(*args)
            elif name == "logout":
                message = self.service.logout(args[0])
            elif name == "step":
                message = self.service.ai_step()
            elif name == "replay":
                message = self.service.start_replay(args[0])
            elif name == "seek":
                message = self.service.seek_replay(int(args[0]))
            elif name == "live":
                message = self.service.stop_replay()
            elif name == "host":
                message = self.service.host_room(args[0], int(args[1]), args[2], int(args[3]))
            elif name == "join":
                message = self.service.join_room(args[0], int(args[1]), args[2], args[3])
            elif name == "leave":
                message = self.service.leave_room()
            elif name == "legal":
                self.legal_points = self.service.legal_moves()
                snapshot = self.snapshot
                lines = [f"{snapshot.state.turn.label}可落子 {len(self.legal_points)} 处（行、列均从 1 开始）。"]
                for row in range(snapshot.state.board.size):
                    columns = [str(col + 1) for r, col in self.legal_points if r == row]
                    lines.append(f"第 {row + 1} 行：" + ("、".join(columns) + " 列" if columns else "无"))
                if not self.legal_points and snapshot.rules.supports_pass:
                    lines.append("没有合法落点，可以虚着或认负。")
                message = "\n".join(lines)
            elif name == "hints":
                if args[0] not in ("on", "off"):
                    raise GameError("用法：hints on 或 hints off。")
                self.hints = args[0] == "on"
                message = "操作提示已" + ("显示。" if self.hints else "隐藏。")
            elif name == "help":
                self.hints = True
                message = "操作说明已显示。"
            elif name == "show":
                message = "已刷新当前局面。"
            else:
                self.running = False
                message = "已退出。"
            self.feedback = message
            self.trace("RESULT" if backend_called else "CLIENT", message, "success")
        except GameError as error:
            self.feedback = f"错误：{error}"
            self.trace("RESULT" if backend_called else "CLIENT", str(error), "error")
        except OSError as error:
            self.feedback = f"错误：{error}"
            self.trace("RESULT" if backend_called else "CLIENT", str(error), "error")
        except ValueError:
            self.feedback = "错误：数字参数必须是整数，路径引号必须成对。"
            self.trace("RESULT" if backend_called else "CLIENT", self.feedback, "error")
        finally:
            after = self.snapshot
            if before != after:
                self.legal_points = None
            if after is None:
                summary = "尚无对局"
            else:
                state = after.state
                phase = "已结束" if state.outcome else f"轮到{state.turn.label}"
                summary = (f"{after.rules.title} {state.board.size}×{state.board.size}；"
                           f"第 {after.move_count} 手；{phase}；剩余悔棋 {after.undo_remaining}/3")
            if backend_called:
                self.trace("STATE", ("状态未改变 · " if before == after else "更新棋局 · ") + summary)
            self.trace.end()
        return self.feedback

    def refresh_legal_moves(self):
        """提示开启时刷新失效的查询，同时保留玩家刚刚操作的反馈。"""
        if self.legal_points is None:
            feedback = self.feedback
            self.execute("legal")
            if self.legal_points is not None:
                self.feedback = feedback
        return self.legal_points


    @property
    def snapshot(self):
        """返回只读快照；展示层不持有可修改的后端会话。"""
        return self.service.snapshot

    def perform(self, label, callback):
        """结构化入口，账号密码不经过命令文本、命令历史或日志。"""
        before = self.snapshot
        self.trace.begin(label)
        try:
            self.feedback = callback()
            self.trace("RESULT", self.feedback, "success")
        except (ValueError, OSError) as error:
            self.feedback = f"错误：{error}"
            self.trace("RESULT", str(error), "error")
        finally:
            if before != self.snapshot:
                self.legal_points = None
            self.trace.end()
        return self.feedback

    def notice(self, message):
        """本地取消等操作只记录客户端事件，不伪造后端调用。"""
        self.feedback = message
        self.trace.begin("本地提示")
        self.trace("CLIENT", message)
        self.trace.end()
