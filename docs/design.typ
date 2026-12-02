#set document(title: "棋类对战平台完整设计报告（第二阶段）", author: "肖翊成")
#set page(paper: "a4", margin: (top: 17mm, bottom: 17mm, left: 19mm, right: 19mm), numbering: "1",
  header: align(right, text(size: 8pt, fill: luma(45%))[GOGOGO · 面向对象技术与应用 · 第二阶段]))
#set text(font: ("New Computer Modern", "Songti SC"), size: 10pt, lang: "zh")
#set par(justify: true, leading: 0.5em, spacing: 0.55em)
#set heading(numbering: "1.1")
#show heading.where(level: 1): set text(size: 14pt, weight: "bold")
#show heading.where(level: 2): set text(size: 11pt, weight: "bold")
#show raw: set text(font: ("Menlo", "Songti SC"), size: 8pt)
#let tab(..items) = table(columns: (1.05fr, 2.65fr), inset: 6pt, stroke: 0.4pt + luma(80%),
  fill: (x, y) => if y == 0 { luma(93%) } else { none }, ..items)
#let submission = json("submission.json")
#let second = submission.at("stage2_video_url", default: "")
#let level2 = json("../results/ai-level2.json")
#let level3 = json("../results/ai-level3.json")
#align(center)[
  #text(size: 22pt, weight: "bold")[棋类对战平台]
  #v(1mm)
  #text(size: 16pt)[完整设计报告 · 第二阶段]
  #v(2mm)
  姓名：肖翊成　　学号：2026214268　　专业：计算机技术
]
#v(2mm)
#block(width: 100%, inset: 8pt, stroke: 0.5pt + luma(75%), fill: luma(97%))[
  #set par(justify: false, leading: 0.4em, spacing: 0.4em)
  *代码仓库：* #link(submission.repository_url)

  *第二阶段视频：* #if second == "" {[待录制并上传清华网盘，提交前补充链接。]} else {link(second)}

  *第一阶段视频（参考）：* #link(submission.cloud_video_url)
]

= 需求范围与规则约定
项目在第一阶段的五子棋、围棋基础上扩展黑白棋、棋局录像回放、AI 与本地账号，并实现 MCTS 和局域网对战两项可选功能。Python 3.9+ 标准库实现后端和控制台，Tk 提供可选 GUI。两种界面使用同一服务门面；GUI 为单窗口大棋盘与后端响应分栏，按行棋方切换配色。

#tab([要求], [实现与验证],
  [第一阶段兼容], [连五、围棋提子/禁入/虚着、三次悔棋、随时新局、存档与提示；保留原有回归测试],
  [黑白棋], [中央四子、八方向翻转、合法位置、无步强制弃权、满盘或双方无步时子数判胜],
  [录像与回放], [保存全部成功动作及局面；独立只读回放，可前后步、播放暂停、进度跳转，含悔棋及虚着],
  [AI 与参与者], [真人—真人、真人—AI、AI—AI；游客、注册用户、各级 AI 使用统一席位表示],
  [用户账户], [双账号注册登录、本地持久化、场次与胜场、终局结算及悔棋回滚、录像身份关联],
  [可选 MCTS], [三级黑白棋 AI：UCT、截断模拟、对抗评估和残局精确求解；实测稳定战胜二级],
  [可选局域网], [TCP 房间、房主选色、双端动作与棋局同步、版本检查、断线暂停及重连],
)

三种棋均黑方先行。五子棋、围棋边长 8–19；黑白棋为 8–18 的偶数边长，推荐 8×8。五子棋为自由规则，五子或长连获胜，无禁手或 Swap2，满盘无人连五则平局。

围棋先同时提走相邻无气敌块，再判断己方自杀，禁止重复有效历史盘面；虚着豁免同形。连续两次虚着或双方无合法点时面积计分，白贴 7.5；先实际提净死子再双虚着，不实现赛事死活协商。

黑白棋只允许能夹住敌子的落点，八方向同时翻转，不产生额外链式翻转。对方无合法步时当前方继续，系统提示被迫弃权；双方无步即结束，不必满盘。比较实际子数，相同为平局。悔棋每局双方合计三次，可撤销终局；已撤销的未来棋盘不参与围棋同形判断。

#pagebreak()
= 核心结构与设计模式
#figure(image("architecture.svg", width: 100%), caption: [核心 UML 类图；空心三角为继承，实心菱形为组合，普通箭头为关联。])

*策略与工厂。* `RuleStrategy` 封装落子和终局规则，`GameFactory` 注册并复用无对局状态的策略，统一创建会话。黑白棋通过新增策略和有默认实现的 `initial_board/next_turn` 钩子扩展，五子棋、围棋原算法不变。

*备忘录与门面。* `Board`、`GameState` 为不可变数据，`GameSession` 持有历史栈，悔棋恢复轮次、棋盘、提子、虚着和终局。已使用的悔棋次数独立记录。`GameService` 统筹生命周期、参与者、文件、账号和网络，界面不操作历史栈。

*仓库、适配器、建造者与组合。* 棋局和账号仓库隔离持久化；服务支持注入工厂、仓库和日志回调。GUI/CLI 适配输入输出，`LanConnection` 适配远端请求。`ViewBuilder/ViewDirector` 构造控制台状态、棋盘、反馈、帮助组件。枚举共享棋子值属于对象复用；普通命令分发没有宣称为完整 Command 模式。

#pagebreak()
= 扩展结构与关键接口
#figure(image("stage2-architecture.svg", width: 100%), caption: [第二阶段扩展 UML；网络读线程和 AI 计算线程只通过队列向主线程返回数据。])

#tab([类 / 方法], [职责与输入输出],
  [`Board.group`], [从格点索引遍历四连通棋块，返回棋子集合和气集合],
  [`ReversiRules.flips`], [沿八方向收集可翻转敌子；`next_turn` 根据合法动作决定下一方],
  [`GameSession.play/undo`], [校验生命周期、提交/恢复状态、记录动作，非法动作不改变局面],
  [`JsonGameRepository.decode`], [独立重放校验 v1/v2 存档，对比最终位置；失败不替换原局],
  [`Replay.seek/snapshot`], [以动作编号访问只读帧；0 为初始局面，原对局保留],
  [`Participant / choose`], [统一席位和显示名称；AI 策略只返回动作，不直接修改棋盘],
  [`ai_job / apply_ai`], [独立搜索副本及游戏 ID/动作数令牌；过期计算结果丢弃],
  [`AccountRepository.settle`], [按游戏 ID 和本机认证席位幂等结算；终局悔棋回滚战绩],
  [`LanHost / LanConnection`], [服务器串行裁决并广播；客户端请求编号对应响应队列],
)

*面向对象原则。* 领域对象、规则、会话、仓库和展示层各负单一职责；新增规则遵循开闭原则。规则与 AI 遵守相同输入输出契约，实现里氏替换。界面只读快照，认证和网络拥有独立小接口，体现接口隔离。构造注入使测试能替换存储与追踪器，降低对具体外设的依赖。

#pagebreak()
= 棋局、账号与 AI 实现
== 录像、存档和回放
v2 JSON 含 `version/game/size/events/position/metadata`。身份信息只含随机游戏 ID 与两方角色、用户名，没有密码或哈希；兼容 v1。保存采用同目录临时文件、flush/fsync 和原子替换。读取限制 2 MiB、最多 5000 个动作，拒绝重复键、未知字段、非法数值与类型混淆；独立重放后比对盘面、轮次、计数、结果。

`Replay` 每帧保存不可变状态，所有帧共享动作表，查看时才生成动作前缀，避免平方级内存。录像中的悔棋会实际展示棋盘撤回；黑白棋弃权由正式规则重放确定，显示在该手说明中。回放不能落子或覆盖保存，退出返回原对局。导入存档后可继续下，续局不计战绩，防止反复加载刷分。

== 本地账号与结算
默认文件为 `~/.gogogo/accounts.json`，可用 `GOGOGO_ACCOUNTS` 指定位置。密码使用 16 字节随机盐、260000 次 PBKDF2-HMAC-SHA256，常量时间比较；GUI 密码框隐藏字符，控制台 getpass 隐藏输入，密码不进入日志、录像或网络。文件锁保护两个本地客户端并发读改写，原子替换防止写入半文件。

战绩为逐局账本，按游戏 ID 幂等写入，场次/胜场由账本汇总。终局增加场次，胜者增加胜场；平局不加胜场；终局悔棋回滚记录，再下后重新结算。未完成即换局不计场次。账号与参与者配置对下一局生效，同一账号不能同时占双方。存档的公开用户名不是登录凭据，回放不改变战绩。

== AI 策略
一级 AI 从正式规则提供的合法动作中随机选择。二级、三级专用于黑白棋；另两种棋可用一级。围棋随机玩家在达到棋盘格数两倍的手数后虚着收束，是演示策略，不作围棋强度声明。

二级对每个候选落子后的局面作一步评分：角点差 ×120、行动力差 ×12、边线差 ×8、空角附近危险子差 ×(-28)、暴露边界子差 ×(-8)，子数权重中盘 1、后段 5，终局独立给出胜负大分。这样优先角点和行动力，避免只贪眼前翻子数量。

三级为混合 MCTS：使用 UCT 均值收益加探索项（系数 0.85）选择分支，扩展未访问动作；四步模拟中 15% 概率随机，其余按评分选择，末端两层 minimax 评估并通过 tanh 映射至 [-1,1]。沿路径回传根方收益，240 次迭代后取访问次数最多的动作。无合法步时显式转换回合；空位不超过 9 个时使用完整 alpha-beta 搜索求解。评估与残局搜索增强了有限预算下的效果，并非纯随机终局模拟。

搜索用位棋盘，方向掩码阻止跨行；8/10/18 路随机局面与正式规则差分测试。计算只读会话副本，服务再次校验动作；GUI 后台搜索不阻塞绘制。游戏 ID 与动作数令牌确保新局、悔棋、回放后不会提交过期结果。

#pagebreak()
= 局域网交互与测试
房主创建 TCP 房间并选黑白，加入者执另一色；双方就绪后行棋。每个请求携带请求 ID、局面版本、动作与参数。房主在锁内检查回合、版本和合法性，提交唯一会话后递增版本，响应发起者并向双方广播同一状态；客户端严格重放验证后更新快照。

只有房主可开新局，双方均可保存、悔棋。过期操作、非法坐标和未知指令拒绝且不改局。断线暂停，房主在线时可重连同步；房主退出即关闭房间。每方只结算本机已登录账号，网络不传密码。单条消息上限 2 MiB，握手限时 5 秒，响应等待 3 秒，限制同时处理的连接数。范围为可信局域网，无 TLS、公网匹配或云账号认证。

#tab([测试场景 / 输入], [实际结果与断言],
  [初始黑白棋 `legal`], [(3,4)、(4,3)、(5,6)、(6,5) 四个合法点；坐标从 1 开始],
  [`play 3 4` / 空角落子], [首手后黑 4 白 1；不能夹子的空角落子被拒，状态不变],
  [八方向构造夹子], [中心落子同时翻转 8 子；不进行额外链式翻转],
  [两空角、其余近乎全黑], [首手白无步被迫弃权，黑连续下；终局黑 64、白 0],
  [围棋原有回归输入], [整块/多块提子、自杀、提子获气、劫、双虚着、终局悔棋断言全部通过],
  [落子、虚着、悔棋、再落子、认负], [5 个动作帧可任意跳转，原局保持不变],
  [v1/v2 与破损存档], [正常存档恢复；错误版本、坐标、最终位置及重复键被拒],
  [重复结算 / 终局悔棋 / 读档], [场次 1 → 仍 1 → 0 → 重新完成为 1；读档不重复计数],
  [同密码双账号 / 错误密码], [随机盐及哈希不同；错误密码拒绝；日志没有密码],
  [AI 思考期间开始新局], [旧任务结果失效，新局不被修改],
  [房主执白，双客户端与独立进程], [落子、悔棋、双虚着后盘面、轮次、计数、结果一致],
  [越权 / 旧版本 / 错码 / 断线], [非法请求拒绝；断线暂停；重新加入可继续对弈],
  [实际 Tk，1000×650 窗口], [棋盘区域高度大于 300px；回放禁用动作正确；后台 AI 与设置对话框正常],
)

共 *81 项测试*。Python 3.9 通过 79 项，按条件跳过 2 项 Tk 测试；Python 3.12 开启 Tk 后 81 项全部通过。原始逐项结果位于 `results/tests.txt`、`results/tests-python312.txt`，测试输入与断言在 `tests/`。本机真实 socket 和独立客户端进程已验证，尚未进行两台实体机器跨设备测试。

#pagebreak()
= AI 实验、运行与提交
== 强度实验
使用 8×8 黑白棋，每组两局交换黑白，并使用相同的六手随机开局，降低固定开局与先后手偏差。二级测试种子为 20261201；三级使用独立种子 20261202。算法参数与 GUI 默认一致。

#table(columns: (1.8fr, 0.7fr, 1.4fr, 0.7fr), inset: 8pt, stroke: 0.5pt + luma(80%),
  [对战], [局数], [胜 / 平 / 负], [胜率],
  [二级评分 vs 一级随机], [#level2.games], [#level2.wins / #level2.draws / #level2.losses], [97%],
  [三级 MCTS vs 二级评分], [#level3.games], [#level3.wins / #level3.draws / #level3.losses], [100%],
)

二级执黑 48 胜 2 负，执白 49 胜 1 负；三级执黑与执白各 30 胜。结果支持当前测试设置下二级稳定战胜一级、三级稳定战胜二级，不代表所有局面或对人类棋手的胜率。实验 JSON 含种子、双方、颜色统计与耗时，分别保存在 `results/ai-level2.json`、`results/ai-level3.json`。

== 运行与复现
在本地课程目录的 `project` 或单独克隆后的仓库根目录运行：
```sh
python3 main.py
python3.12 main.py --gui
python3 -m unittest discover -s tests -v
GOGOGO_GUI_TESTS=1 python3.12 -m unittest discover -s tests -v
python3.12 scripts/benchmark_ai.py --games 100 --seed 20261201
python3.12 scripts/benchmark_ai.py --stronger mcts --games 60 --seed 20261202
python3 scripts/render_uml.py
typst compile --root . docs/design.typ docs/design.pdf
```

GUI 在「对战设置」选择双方角色、注册或登录账号，再点「新对局」；回放与联机在「更多」菜单。AI 可自动或单步，自动关闭时正在计算的一手会完成。回放具有前后步、播放/暂停、进度条和退出按钮。黑白棋默认标记合法位置，右侧显示后端响应。

联机时房主选定棋类和尺寸，创建房间并分享 IP、端口和房间码；加入者自动执另一色。本机双开使用 `127.0.0.1`，跨设备填写房主局域网地址，系统须允许对应 TCP 端口。控制台支持 `player`、`register/login`、`replay/seek/live`、`host/join/leave` 等命令，完整参数见仓库 README。

== 提交状态与实现边界
Git 保留第一阶段代码历史，第二阶段按规则、回放、账号、AI、服务整合、网络、界面、修复和文档细粒度提交。第二阶段仍需重新录制不超过 5 分钟的视频，展示新增主要功能，上传清华网盘，将链接填入 `docs/submission.json` 的 `stage2_video_url` 并重新编译报告，通过网络学堂提交。当前首页明确区分阶段，旧视频不能代替第二阶段演示。

读取存档与离开网络后的本地续局不计战绩；未完成的对局不计场次。围棋未实现死活协商。局域网协议仅适用于可信网络，没有互联网服务、跨设备账号同步或房主退出后的自动恢复；不应将端口转发至公网。

== 参考
1. #link("https://worldothello.org/about/about-othello/othello-rules/official-rules/english")[World Othello Federation · Official Rules]：夹子、弃权与终局规则。
2. #link("https://ai.dmi.unibas.ch/research/reading_group/kocsis-szepesvari-2006.pdf")[Kocsis & Szepesvári, Bandit Based Monte-Carlo Planning (2006)]：UCT 思想；代码与评估函数由本项目实现。
3. #link("https://www.renju.net/gomokurules/")[RIF Gomoku Rules]、#link("https://gomocup.org/detail-information/")[Gomocup]；#link("https://www.britgo.org/intro/intro2.html")[BGA How to Play]、#link("https://media-iframe.britgo.org/rules/agarules.html")[AGA Rules Definition]：第一阶段规则参考。
