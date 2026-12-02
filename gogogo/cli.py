"""终端输入输出适配器，复用不依赖界面的命令控制器。"""
from .controller import CommandController
from .view import ViewDirector
from getpass import getpass
import shlex


class ConsoleClient(CommandController):
    def __init__(self, service=None):
        super().__init__(service)
        self.view = ViewDirector.construct()

    def run(self, input_fn=input, output_fn=print, password_fn=getpass):
        output_fn(self.view.render(self))
        while self.running:
            try:
                line = input_fn("gogogo> ")
            except (EOFError, KeyboardInterrupt):
                output_fn("\n输入结束，已退出。")
                break
            try:
                tokens = shlex.split(line)
            except ValueError:
                tokens = []
            if tokens and tokens[0] in ("login", "register"):
                if len(tokens) != 3:
                    self.notice("用法：login/register black|white 用户名；密码在隐藏提示中输入。")
                else:
                    try:
                        password = password_fn("密码（不显示）：")
                        self.perform("本地账号认证", lambda: self.service.authenticate(*tokens, password))
                        password = None
                    except (EOFError, KeyboardInterrupt):
                        self.notice("已取消账号认证。")
            else:
                self.execute(line)
            output_fn(self.view.render(self))
            try:
                while self.service.ai_pending and not self.feedback.startswith("错误："):
                    self.execute("step")
                    output_fn(self.view.render(self))
            except KeyboardInterrupt:
                output_fn("AI 已暂停；step 继续单步，或 new 开始新局。")
        self.service.leave_room()
