# 棋类对战平台第一阶段设计说明

**姓名：肖翊成　学号：2026214268　专业：计算机技术**

- **代码仓库：** [https://github.com/Jaredanwolfgang/gogogo](https://github.com/Jaredanwolfgang/gogogo)
- **演示视频（清华网盘）：** [https://cloud.tsinghua.edu.cn/f/0d6df039626b41648043/](https://cloud.tsinghua.edu.cn/f/0d6df039626b41648043/)

本项目实现了一个支持五子棋与围棋的本地双人棋类对战平台（GOGOGO），涵盖局面管理、规则校验、终局判定、一步悔棋与 JSON 存档读写等第一阶段全部基本需求，并完成了可选的 Tkinter 图形界面。整体设计将规则计算、会话状态、持久化存储与前端交互解耦，控制台与图形界面共用同一套命令控制器与后端服务，便于后续接入新棋类与扩展功能。

## 1. 需求范围与规则约定

| 功能模块 | 实现概况 |
| --- | --- |
| 双棋类与交替行棋 | 通过 `GameFactory` 创建对应棋类的对局会话，双方执黑白子交替落子 |
| 开局与重开 | 支持 8×8 至 19×19 棋盘；随时可通过 `new` 开启新局，`restart` 按原设置重开 |
| 提子与终局判定 | 围棋支持整块与多块提子、禁自杀、全局同形禁入及虚着计分；五子棋支持连五判胜、满盘平局；两类均支持认负 |
| 悔棋与存档 | 基于不可变状态快照实现一步悔棋（双方合计每局 3 次）；JSON 存档读取时按规则重放校验 |
| 交互与提示 | 控制台由状态、棋盘、反馈、帮助四个组件拼装而成，支持隐藏或重新显示操作提示 |
| 图形界面（可选） | 单窗口左右分栏展示棋盘与后端响应日志，支持鼠标落子、回合配色切换与围棋可落点提示 |

在具体规则上，五子棋采用自由规则：黑方先行，无禁手限制，横、竖及两条斜线方向连成五子或长连均判获胜，判定时优先检查连五，再检查棋盘是否已满（平局）。这一实现对应常规自由五子棋约定，未引入专业赛事中的 Swap2 开局流程。

围棋同样由黑方先行，落子时遵循“先提敌子、再判自杀”的顺序：若落子后能够提走相邻无气的敌方棋块，且己方棋块因此取得气，则该步合法；否则判为自杀并拒绝。为防止打劫陷入无限循环，系统采用全局同形禁入（positional superko），即落子后的盘面不能与当前未撤销历史中的任意盘面完全相同；虚着不改变盘面，因此豁免同形检查。

围棋终局采用现行面积计分法：盘上己方棋子数加上仅与己方接触的连通空域点数，白方贴 7.5 目；被提子数仅作为对局信息展示，不重复计分。当双方连续虚着或双方均无合法落点时自动结算胜负；若仅有一方无处可下，该方仍可通过虚着继续对局。考虑到自动死活判断复杂度较高，本阶段默认双方在连续虚着前自行提净死子，直接双虚着即表示接受当前盘面并结算。

悔棋撤销最近一次成功的落子、虚着或认负动作，双方合计每局 3 次，允许从已结束状态恢复；重开会重置额度，读档重放会保留历史中已消耗的额度。所有坐标在交互层从 1 开始计数，在内部数据结构中从 0 开始。

## 2. 总体架构与设计模式

![核心 UML 类图](architecture.svg)

```mermaid
classDiagram
    CommandController --> GameService
    ConsoleClient --|> CommandController
    GuiClient --> CommandController : 发送命令
    GuiClient --> SessionSnapshot : 只读展示
    CommandController --> TraceRecorder
    GameService --> TraceRecorder : 注入追踪
    BackendLogPanel --> TraceRecorder : 筛选后端事件
    ConsoleClient *-- ConsoleView
    ViewDirector --> ViewBuilder
    ViewBuilder --> ConsoleView : 构建
    ConsoleView *-- Component
    Component <|-- StatusComponent
    Component <|-- BoardComponent
    Component <|-- FeedbackComponent
    Component <|-- HelpComponent
    GameService --> GameFactory
    GameService --> JsonGameRepository
    GameService o-- GameSession
    GameFactory --> RuleStrategy : 复用
    JsonGameRepository --> GameFactory : 重放时创建
    GameSession --> RuleStrategy
    RuleStrategy <|-- GomokuRules
    RuleStrategy <|-- GoRules
    GameSession *-- GameState : 快照历史
    GameState *-- Board
    GameState --> Outcome
    Board --> Stone
    class RuleStrategy {
      <<abstract>>
      +place(board, player, row, col, seen)
      +outcome(board, player, row, col, seen, passes)
    }
    class GameSession {
      -history
      -events
      -undos
      +play(row, col)
      +pass_turn()
      +undo()
      +resign()
    }
    class JsonGameRepository {
      +save(session, filename)
      +load(filename)
      +decode(data)
    }
```

为了让控制台和图形界面以完全一致的方式驱动不同棋类，系统划分为五层：不可变领域模型（`Stone`、`Board`、`Outcome`、`GameState`）、规则策略层（`RuleStrategy`）、会话层（`GameSession`）、应用服务层（`GameService`）以及交互表现层（`CommandController`、`ConsoleClient`、`GuiClient`）。

- **策略模式与注册式简单工厂**：`RuleStrategy` 抽象了落子校验与终局判定接口，`GomokuRules` 与 `GoRules` 各自封装棋类特有逻辑，是否支持虚着也通过策略属性对外声明，避免了客户端和会话层充斥按棋种分叉的条件判断。`GameFactory` 内部维护名称到规则实例的注册表，统一创建对局会话，新增棋类只需编写策略类并完成注册。
- **备忘录模式**：`GameState` 采用冻结数据类，其内部的 `Board` 以不可变元组存储棋盘格点。`GameSession` 将每次成功操作产生的新状态压入历史栈，悔棋时只需弹出栈顶即可一次性还原棋盘、提子数、轮次、连续虚着次数乃至终局状态。为防止悔棋把“已用悔棋次数”一并回滚，悔棋额度单独保存在快照之外。
- **门面模式与依赖注入**：`GameService` 作为后端统一入口，向前端隐藏会话创建、规则调用与文件存取细节，并在构造时支持注入自定义工厂、仓库和追踪回调。`CommandController` 独立于终端与图形库，统一完成词法解析与反馈格式化，控制台继承它、GUI 组合持有它，保证鼠标点击与键盘命令走完全相同的业务路径。
- **建造者与组合模式**：`ViewDirector` 先确定状态栏、棋盘区、反馈区与帮助区的布局顺序，由 `ViewBuilder` 记录组件类型并统一 `build()` 为 `ConsoleView`。四个叶组件与容器实现同一 `Component.render(client)` 接口，局面刷新直接复用已建成的组件对象，隐藏提示只需切换帮助组件的开关。
- **对象复用与无全局状态**：`Stone` 枚举仅包含空、黑、白三个常量；规则策略对象无状态并由 `GameFactory` 复用；虚着与认负生成的新快照直接共享原 `Board` 引用。系统不依赖可变全局变量，也不强行引入单例，以便随时创建独立会话进行测试或存档重放。

## 3. 面向对象原则与关键类说明

- **单一职责（SRP）**：棋盘数据结构、棋类规则、对局状态流转、JSON 持久化、命令解析与界面渲染各自独立，规则类不触碰文件读写或 UI 控件。
- **开闭原则（OCP）**：规则通过 `GameFactory` 注册表扩展，界面通过 `Component` 组合扩展。只要新棋类仍以“选点落子”为基本动作，接入时几乎无需改动现有会话和界面代码；若后续引入需要移动棋子的棋类，再按需扩展命令接口即可。
- **里氏替换（LSP）**：`GomokuRules` 与 `GoRules` 严格遵守 `RuleStrategy` 的签名与返回契约，非法落点统一抛出 `GameError`，使 `GameSession` 可以透明调用。
- **依赖倒置（DIP）**：`GameSession` 依赖抽象基类 `RuleStrategy`，`GameService` 通过构造函数注入工厂与仓库协议，降低模块间耦合。

| 类与函数 | 核心职责 |
| --- | --- |
| `Board.empty/index/group/neighbors` | 负责棋盘尺寸与坐标校验，并以显式栈迭代搜索连通棋块及其气 |
| `GomokuRules.outcome` | 从最后一手出发向四个方向双向延伸计数，依次检查连五与满盘平局 |
| `GoRules.place` | 暂放棋子、移除邻接无气敌块、校验己方气数与全局同形，返回新棋盘与提子数 |
| `GoRules.score/has_legal_move/outcome` | 遍历连通空域完成面积计分，并检查连续虚着及双方是否存在合法落点 |
| `RuleStrategy.legal_moves` | 复用真实 `place` 校验静默枚举当前方合法坐标，同时服务于终局判定与 GUI 可落点展示 |
| `GameSession.play/pass_turn/resign/undo` | 校验并压入新快照、弹出历史恢复局面、维护有效同形集合与悔棋额度 |
| `GameService.new/restart/load` | 管理对局生命周期；新建与读档均在校验成功后一次性替换当前会话 |
| `JsonGameRepository.save/load/decode` | 负责临时文件原子写入、有界读取、严格字段校验及重放验证 |
| `CommandController.execute/snapshot` | 基于 `shlex` 解析指令与参数，统一生成反馈并对外提供只读快照 |
| `ConsoleClient.run` | 继承 `CommandController`，适配命令行循环输入、视图渲染与 EOF/Ctrl-C 退出 |
| `SessionSnapshot` | 冻结局面、规则描述与只读事件，阻断前端直接修改会话状态 |
| `TraceRecorder / BackendLogPanel` | 后端注入式事件记录与前端分栏展示，支持异常筛选、自动跟随与导出 |
| `GuiClient.click/dispatch/draw` | 将画布鼠标坐标映射为行列，派发统一命令，绘制木纹棋盘、棋子与可落点标记 |

### 单窗口图形界面与后端响应追踪

图形客户端（`GuiClient`）采用 `tk.PanedWindow` 左右分栏：左侧是以木纹棋盘为主体的对弈区（默认占约三分之二宽度），右侧嵌入 `BackendLogPanel` 实时展示后端处理与规则判定日志，中间分隔线支持拖动，按 `Ctrl+Shift+P` 可恢复默认比例。开局后顶部新局设置自动收起；命令行输入栏默认折叠，按 `Ctrl+Shift+C` 可随时展开用于快捷演示或调试，按 `Esc` 收起。

`GuiClient` 只能读取冻结的 `SessionSnapshot`，`gui_view.py` 汇总状态文本与坐标映射，`gui_theme.py` 按当前行棋方在深绿（黑方）与暖白（白方）主题间切换，终局沿用胜方配色。右侧日志面板通过修订号轮询后端注入的 `TraceRecorder`（保留最近 1200 条事件），后端不直接引用任何 Tkinter 控件；前端的本地提示与语法错误仅在左侧反馈区显示。围棋「可落点」功能调用 `legal` 指令，在棋盘上以空心绿圈标出全部合法位置，并在右侧日志按行列出完整坐标，查询只读不入历史，局面变化时自动刷新。

## 4. 核心算法、持久化与异常处理

围棋的棋块与气数计算采用基于显式栈的迭代四邻接搜索（DFS）。落子时先在临时盘面上检查并统一移除所有无气邻接敌块，再检查己方新落棋块的气数，从而支持“先提子、后获气”的合法着手。全局同形检查以整个棋盘元组作为集合键，不包含轮次信息，且仅纳入未被悔棋撤销的有效历史分支。面积计分遍历未访问空点并扩展连通空域，仅接触单一颜色的空域归对应一方，接触双方或无棋子接触的空域为中立；自动终局会分别检查黑白双方是否都无合法落点。

设棋盘边长为 $n$，交叉点总数 $B = n^2$，有效历史长度为 $H$。五子棋连五检查复杂度为 $O(n)$，围棋棋块搜索与面积计分均为 $O(B)$，最坏合法落点枚举为 $O(B^2)$；同形集合构造与历史快照空间为 $O(HB)$。由于棋盘最大为 19×19 且单局日志上限为 5000 条，实际开销可控。

存档采用明文 JSON（版本 1），包含 `version`、`game`、`size`、`events` 与 `position`。读档时在独立新会话中从空盘逐步重放 `events`，按正常规则逐条验证动作合法性，并与 `position` 逐项比对；单文件上限 2 MiB，拒绝未知字段、重复键、NaN、深层嵌套及布尔值冒充整数等异常数据，全部通过后才替换当前对局。保存时先写入同目录临时文件并 `flush`/`fsync`，再通过 `os.replace` 原子替换，失败时保留原文件并清理临时文件。

| 处理层级 | 负责拦截的异常及处理方式 |
| --- | --- |
| 客户端 / 命令控制器 | 未知指令、参数数量不匹配、非整数坐标、引号未闭合等语法问题；直接返回格式提示 |
| 会话与规则后端 | 坐标越界、位置已有棋子、围棋自杀、全局同形、五子棋虚着、终局落子、无子可悔及悔棋超限；抛出 `GameError`，状态不变 |
| 应用服务层 | 未开局时操作；新建对局参数非法（边长超出 8–19）时保留旧局，校验成功后再替换 |
| 持久化仓库层 | 路径不可写、文件缺失、JSON 损坏、字段篡改或重放不一致；保存不损毁旧文件，读取不覆盖当前对局 |

## 5. 测试输入与实际输出

项目基于 `unittest` 编写了 56 项自动化测试，在 Python 3.9 与 Python 3.12 环境下均全部通过（完整运行日志见 [tests.txt](../results/tests.txt) 与 [tests-python312.txt](../results/tests-python312.txt)）。下表列出代表性测试用例（坐标从 1 开始）：

| 测试输入 / 场景 | 实际输出与断言结果 |
| --- | --- |
| `new go 7` | 拒绝创建，提示“棋盘边长必须是 8 到 19 的整数” |
| 已落点 `(1,1)` 再次 `play 1 1` | 拒绝落子，提示该位置已有棋子；棋盘、轮次与历史不变 |
| 五子棋黑 `(1,1..5)`，白穿插 `(3,1..4)` | 判定黑方 X 获胜，原因为“连成五子” |
| 四方向连续五子及白棋长连六子 | 各方向均正确返回对应颜色获胜 |
| 无五连的 8×8 满盘测试 | 判定“棋盘已满，平局” |
| 围棋依次 `(1,2),(1,1),(8,8),(7,7),(2,1)` | 黑方提走角部白子 `(1,1)`，黑提子数变为 1 |
| 接上例白方执行 `play 1 1` | 提示“禁止自杀”，盘面与白方轮次保持不变 |
| 接上例执行 `undo` | 白子 `(1,1)` 复原，黑提子数归 0，轮次回到黑方，剩余悔棋 2/3 |
| 劫形黑方提劫后白方立即回提 | 提示“禁止全局同形”；他处应劫后再回提则合法通过 |
| 提子后 `save` → `restart` → `load` | 棋盘、提子数、轮次、历史与剩余悔棋次数完全恢复 |
| 示例提子局面双方连续 `pass` | 结算白方获胜，面积得分黑 4.0、白 8.5（含贴目 7.5） |
| 累计悔棋 3 次后再次执行 `undo` | 提示“悔棋次数超过限制”，当前局面不变 |
| 损坏 JSON、重复键或篡改盘面存档 | 读取失败并报错，原有对局会话不受影响 |
| 模拟 `os.replace` 磁盘替换异常 | 保存失败；原存档内容完好，无残留临时文件 |

测试套件还覆盖了整块提子、同时提多块、先提子后获气、较早历史同形、双方无合法落点自动终局、单方无合法落点继续行棋、虚着与认负后的悔棋恢复、中文与空格路径、命令行子进程完整对局及 GUI 视图/快照/日志筛选测试；另附真实 Tkinter 组件集成检查记录 [gui-check.txt](../results/gui-check.txt)。

## 6. 运行方式与演示

```sh
python3 main.py                           # 启动控制台版本
python3.12 main.py --gui                  # 启动图形界面版本（需 Tk 支持）
python3 -m unittest discover -s tests -v  # 运行全部 56 项自动测试
```

演示视频见本文开头的清华网盘链接；自动化测试输入与实际结果保存在 `tests/` 与 `results/tests.txt` 中。

## 参考来源

- [Gomocup Detail Information](https://gomocup.org/detail-information/)：自由五子棋连五及长连获胜规则。
- [RIF International Rules of Gomoku](https://www.renju.net/gomokurules/)：黑棋先行约定参考。
- [British Go Association – How to Play](https://www.britgo.org/intro/intro2.html)：围棋气、提子、禁自杀、打劫与虚着规则。
- [BGA – AGA Rules Definition](https://media-iframe.britgo.org/rules/agarules.html)：围棋面积计分方法说明。
- [BGA – Comparison of Some Go Rules](https://britgo.org/rules/compare.html)：不同围棋规则体系的全局同形处理对比。
