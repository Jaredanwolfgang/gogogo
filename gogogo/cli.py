"""终端输入输出适配器，复用不依赖界面的命令控制器。"""
from .controller import CommandController
from .view import ViewDirector


class ConsoleClient(CommandController):
    def __init__(self, service=None):
        super().__init__(service)
        self.view = ViewDirector.construct()

    def run(self, input_fn=input, output_fn=print):
        output_fn(self.view.render(self))
        while self.running:
            try:
                line = input_fn("gogogo> ")
            except (EOFError, KeyboardInterrupt):
                output_fn("\n输入结束，已退出。")
                break
            self.execute(line)
            output_fn(self.view.render(self))
