---
name: learner-assessment
description: >
  Build and maintain a learner profile: decompose the target skill into knowledge domains
  and points, design probe tasks with explicit criteria, pick the next question from
  existing evidence, classify the answer into error type plus capability evidence, and fold
  it into mastery/confidence/coverage under the shared profile contract. Use when starting
  to learn something new, when a profile is stale or unconfirmed, when the learner says
  "评估不严谨" or "你高估我了", or when new evidence must be turned into profile updates.
  Also fires with **no question asked**: pasted code/output/screenshot, "我做完了" "我不会"
  "我学到 P50 了", a stated wrong mental model ("闭包不就是函数套函数吗"), or any material that
  could change mastery — including turned up while debugging something unrelated.
metadata:
  version: "1.0.0"
---

# Assessment · 建立与维护学习者画像


**职责单一**：把"他知道什么"变成**带证据的数字**，写进 `docs/学习画像/profile.json`。
不排计划、不讲课——那两件事分别是 `learner-planning` 与 `learner-teaching`。

数据格式、写权限、权重表、Beta 更新全部由 **`learning-profile`** 规定，本技能只**使用**它，
不另立算法。开工前先读它的 §2、§3、§5、§6。

## 0. 先选模式：不是每次都跑全套

**调用本技能 ≠ 跑完整评估。** 先按触发条件选一个模式，只跑它允许的步骤；
跑多了就是浪费用户时间（他会觉得"又被考了一遍"）。

| 模式 | 触发条件 | 跑哪些步骤 | **禁止** |
|---|---|---|---|
| **intake**（收料） | Teaching 刚追加了证据 / 用户说"把进度算一下" | 步骤 4（只判已有证据）+ 步骤 5（折叠） | 不出题、不访谈、不重新拆解、不改 `domains`（除非发现新知识点，那要显式说明） |
| **probe**（探针） | 覆盖不足 / 出现矛盾 / 要把 `inferred` 坐实 | 步骤 3 + 4 + 5 | 不重做完整拆解；一轮 ≤6 题 |
| **decompose**（拆解） | 新目标 / 新材料 / 发现知识地图不全 | 步骤 1（+ 2 若马上要出题） | 不出题、不判档 |
| **verdict**（单点判） | 用户问"我这题算会了吗 / 这次练习做得怎么样" | 步骤 4（单条证据）+ 5（只更新该点） | 不扩成整套、不顺带评估别的点 |
| **migrate**（迁移） | 把旧的手写画像接进来 | 步骤 1（读旧）+ 5（只写 `facts` / `unresolved`） | 不伪造 `mastery`；自述一律不进数字 |
| **full**（首次评估） | 第一次建画像（没有任何 `profile.json`） | 1 → 2 → 3 → 4 → 5，按依赖链收敛 | 不跳过 §5 的收敛四判据；**不许拆完地图就宣布画像完成** |

**最小充分原则**：能用一个模式解决，就不许升级到更重的模式。
只有在这两种情况下才**自动**升级（每会话 ≤1 次，且必须说一句为什么）：
① 证据不够判（比如只有选择题）→ 升到 probe；② 发现知识地图本身缺块 → 升到 decompose。
**用户自己换了要做的事不算升级**（先要计划、后来贴代码要批改，是两个请求）。

## 0.1 评估的目标：消掉"下一个决定"的不确定性（不是把全图测完）

**评估不是体检，是决策支持。** 判据一句话：**这轮答案会不会改变下一步的安排？不会 → 不问。**

| 下一个决定 | 需要的证据 | 题量 |
|---|---|---|
| 从哪个点开始学 | 依赖链**最低层**那 2–3 点会不会 | 3–5 |
| L1 整层能不能跳过 | L1 各点中位数（不必逐点双证据） | 2 |
| 用哪份材料 / 要不要补材料 | **不用测**，看 `material_ref` 有没有 `gap` | 0 |
| 能不能直接上 React / 更后面的一层 | 函数、对象、类型注解三点 | 4–6 |
| 计划里哪个任务该拆细 | 该点 `contradictions` 是否已解释 | 1–2 |

**三条由此推出的硬规矩**

1. **题量由"要做的决定"决定，不由点的总数决定**——先写下这轮要支持哪个决定，再选题。
2. **测完就停**：决定所需证据到手即收尾，不许"顺便多测两点"（多测的那两点通常三个月后才有用）。
3. **估不出的就别估**：某点对当前决定无影响 → 留 `untested`，在画像里如实标着，等它进入决策视野再测。

**"尽快"的两种失败模式**（都实测过）：
把全图当目标 → 30 题考试；把"用户确认全图"当前置 → 死锁，只能无限投喂小实验。
正确姿势：**先问"这一轮要定什么"，再问"最少测几题能定"**。

## 0.2 步骤库（按模式取用，不是固定流水线）

| # | 步骤 | 产出 | 谁能触发 |
|---|---|---|---|
| 1 | 拆解目标技能 | `domains[].nodes[]`：知识点 + `deps` + `level` + `material_ref` | full / decompose / migrate |
| 2 | 设计评估任务与判据 | 每点的 `instrument` 组合 + 判据（写死在出题前） | full / probe |
| 3 | 根据已有证据选题 | 下一题的 id（或"停止，进入判答"） | full / probe |
| 4 | 分析回答 | 错误类型 + `evidence` 行（含 detail） | intake / probe / verdict / full |
| 5 | 更新画像 | `mastery/confidence/coverage/evidence/convergence` | 除 decompose 外都可 |

---

## 1. 拆解目标技能 → 知识域 × 知识点

**粒度判据**：一个知识点 = **能独立出题、能独立判对错、学它需要 10–40 分钟**。
太粗（"JavaScript"）无法出题；太细（"`let` 关键字的拼写"）不值得单独记。

拆法（任一可用，优先用材料自己的目录）：

| 来源 | 怎么拆 | 例 |
|---|---|---|
| 材料的目录/章节 | 一节 → 一簇；节内小节 → 知识点 | P43–P47 → `ts.loop` |
| 官方文档的章节树 | 一章 → 一簇 | MDN "Array" → `js.array` |
| 技能本身的依赖链 | 从"最小可运行"往上推 | 变量 → 类型 → 运算符 → 条件 → 循环 → 函数 → 对象 → DOM |

每个点必须写：

```json
{"id":"ts.loop","name":"for 循环","cluster":"控制流",
 "deps":["ts.var","ts.op"],"level":3,
 "mastery":null,"confidence":0,"state":"unknown","coverage":"untested",
 "instruments":[],"evidence":[],"material_ref":"M1:P43-P47","note":""}
```

**硬规矩**

1. `deps` 只填**真正的前置**（不写"所有更简单的点"），否则依赖链退化成一根直线。
2. `level` = `max(deps.level)+1`，由脚本或手算，不许拍脑袋。
3. `material_ref` 必填（`材料id:位置`）——Planning 用它排顺序，Teaching 用它防越界。
4. 材料没覆盖但目标需要的点，`material_ref` 写 `"gap"`，后面 Planning 会补资料。
5. 拆完先给人看一眼清单（**不超过 30 行**），别直接开始出题。
6. **规模上限：必答点 ≤16 个、簇 ≤6 个**。`probe` 一轮最多 6 题，25 个点意味着要测 4–5 轮——
   那不是评估，是考试。超了就合并同簇相近的点，或把次要簇标 `required: false`（只在目标路径经过时才测）。

## 2. 设计评估任务与判据

**instrument 的最低要求（分两种点，别一刀切）**：

| 点 | 要求 | 理由 |
|---|---|---|
| **必经点 / 前沿点**（目标路径上、这轮要测的） | **两种**手段（选择+动手，或复述+动手） | 否则永远单证，判不了"会用" |
| 其余点（远未来、`required=false`） | **一种**即可 | 15 点 × 2 = 30 题，超过 12 题预算，数学上做不到 |

只靠一种手段的点，必须在 `convergence.unresolved` 里挂上——那是它的正确去处，不是缺陷。

| instrument | 能证明什么 | 上限档 |
|---|---|---|
| `choice` 选择 | 认得、能分辨 | B |
| `restate` 复述 | 能用自己的话讲清 | B |
| `fix` 改错 | 能定位错误 | A |
| `code` 从零做 | 能独立写出 | A |
| `demo` 现场演示 | 能做出来 | A |

**判据必须在出题前写死**，形如：

```markdown
ts.loop / code：写出 3–6 行用 for 求 1..5 的和
  通过：能跑出 15
  部分：结构对但结果错（例如双重自增）
  失败：写不出循环结构
```

**三种"不算判据"的写法**：`"能理解"`、`"基本掌握"`、`"看起来会了"`。判据必须能落到一个可观察结果上。

**判据要落盘，且出题后不许改**：与 `questions.json` 同目录写 `criteria.md`（每题 pass / partial / fail 三档）。
改了判据 = 该轮证据作废（否则就是"照着结果改标准"）。

题型与判据的模板见 `learning-profile` 的权重表；出题载体见本文 §7。

## 3. 根据已有证据选下一题

选题**不是**从题库随机抽，而是三步：

```text
1) 算 frontier：**`deps` 全部已测且 `mastery ≥ 0.5`**，且自己 `coverage = untested` 的点
   （门槛统一用 0.5；`state=learning` 从 0.35 起，不能当门槛用，否则会跳过没打牢的前置）
2) frontier 里按优先级挑：
   a. 目标路径上必经的点（在 goal 的最短依赖路径里）优先
   b. 同一层里，mastery=null 且信息量最大（confidence 最低）优先
3) 层内出题顺序：同一点先 choice（便宜），答对再 code（贵但能给 A）
```

**碰壁即停**（作者明确要求，别让他一路点"不知道"）：

- 某点 `fail` 或 `idk` → 它的所有下游点标 `coverage=inferred`（**推断，非测量**），本轮不再出。
- 连续两点 `pass` → 允许**跳层**，直接探更后面的 frontier，别把题浪费在他早会的东西上。
- 题量预算（**三档，别混**）：
  - `full` 首轮：≤12 题 / ≤25 分钟
  - 之后每轮 `probe`：≤6 题 / ≤12 分钟
  - **同一会话最多 2 轮**（合计 ≤12 题）。到顶就收尾、交人核证据，**不许开第 3 轮**——
    "再测一轮"最典型的后果是学习者从"被评估"变成"被考试"。
- 一轮结束条件（任一）：题量到上限 / frontier 空 / 已能判收敛 / 用户喊停。

**选题输出**长这样（每次只出一题，一屏一题）：

```markdown
下一题：ts.loop / code（第 1 次）
理由：frontier 中它必经且 confidence=0（无证据）；先 choice 再 code 会更便宜，但 ts.loop 已有 e12 选择题 → 直接上 code
判据：见 §2 写死的三条
```

## 4. 分析回答 → 错误类型 + 证据

**分类比打分重要**。一个"错"至少有五种，处理完全不同：

| 错误类型 | 症状 | 处理 |
|---|---|---|
| **概念错** | 用了错误的心智模型（"for 的三个表达式都会每次执行"） | 该点降档 + 记 `note`，Teaching 要重讲该概念 |
| **细节错** | 大方向对，细节漏（少分号、边界差一） | 不降 mastery，进 `note`；Teaching 补细节清单 |
| **粗心** | 同一人在相邻题上做对过同一动作 | 不进画像，只记 `facts` |
| **表述错** | 会说不会写，或会写不会说 | 分别记：`restate` 失败但 `code` 通过 → "会用不会讲" |
| **未接触** | 完全不知道从哪开始 | `idk` + 下游标 `inferred`；不降档，本来就没档 |

**证据抽取的三条要求**：`detail` 要写"错在哪一步"，不写"错了"；能引用原话/原代码；
标了"猜的"要写进 `detail`（后面要乘 0.2）。

## 5. 更新概率、置信度、覆盖

严格按 `learning-profile` §5 的权重与 Beta 公式。本技能只多做两件事：

1. **逐条写 `admission`**：收不收 + 一句理由（这是你选的"逐条裁量"，理由必须留痕）。
2. **重算派生字段**：`state`（由 mastery+confidence 派生）、`coverage`、`convergence`。

```text
intake（有 teaching 产生的新证据）  → 只折叠，不出题
probe（本期评估）                   → 出题 + 折叠 + 更新 convergence
```

**收敛四判据（**阶段级**，不是全图级）**：

| 判据 | 算法 |
|---|---|
| 覆盖 | **当前阶段**的点是否全部 `measured`（不是全图 16 点） |
| 清零 | 当前阶段点无 `contradictions`；`unresolved` 里的点不得被写进计划任务 |
| 互证 | 当前阶段点 `instruments ≥ 2` |
| 否决窗口 | 把 `profile.md` 三句话贴给用户：否决 → 该格进 `unresolved`；不回应 → 记 `silent-pass` |

**为什么按阶段算**：全图 16 点 × 2 手段 = **32 条证据**，而一轮 ≤6 题、同会话 ≤2 轮 = **最多 12 条**。
按全图收敛在数学上永远达不到——这正是"一直不收敛、一直在做小实验"的根源（2026-12-20 实测）。

**禁止**输出"画像已收敛，可以排计划了"。只输出台账 + 缺证据清单 + 建议（或"不建议排计划"）。

**结束语只能报状态词**（见 `learning-profile` §7.5）：`empty` / `decomposed` / `probing` / `converged` / `confirmed`。

- 刚拆完知识地图就说"画像建好了" = **错**，那时是 `decomposed`（一个数字都没有）。
- 判一下自己跑到了哪一步：`python3 scripts/fold.py --profile ... --evidence ... --status`，
  它输出的词就是你能说的词。

**说任何关于"画像完成度"的话之前，先引用文件里的原值**：

```text
❌ 画像已经建好了
✅ 知识地图建好了（25 个点），但画像还没测：coverage_ratio 0/25，evidence 0 条
```

判据一句话：**先读 `profile.detail.md`（或 `profile.json`）的 `coverage_ratio` 与 `confirmed_by`，把原值引出来再说**。
`0/x` 或 `confirmed_by: 未确认` 时，任何"建好了/完成了/可以排计划"都是错话。
（**不要去读 `profile.md`**——那份是给人看的三句话，故意不含这些字段。）

**状态词只描述现状，不要求状态前进。** `intake` 跑完状态还是 `decomposed` / `probing`，
照实报即可——**为了"让状态好看"而升级模式（decomposed → probing → converged 连跳）是禁止的**。
模式由用户在要什么决定（§0），不由"想让画像更好看"决定。

## 6. 输出格式（每次评估结束时）

```markdown
## 台账（数字在 profile.detail.md，这里只列给不出口头结论的部分）
| 知识点 | 证据① | 证据② | 互证 | state | 判读 |

## 未验证（不得作为计划依据）
- ts.op：只有一道选择题

## 矛盾（需追一轮）
- ts.loop：选择对 / 动手错 → 已追问解释（他自认打印 9）

## 状态
STATUS=probing ｜ coverage 5/16 ｜ 建议：交人核证据（`profile.md` 的三句话），核过之前不排计划
```

## 7. 载体（出题页面）

```bash
python3 scripts/assess_ui/server.py <pack> --daemon --no-browser --port <固定端口>
python3 scripts/assess_ui/server.py <pack> --wait-only      # 后台等，收到就继续
python3 scripts/assess_ui/server.py <pack> --stop
```

- `pack/questions.json` 由**本技能**按 §2 生成；`answers.json` 由页面落盘。
- 走隧道/反代时：**固定 `--port`** + `--allow-host <域名>`。契约见 `docs/assess_ui.md`。
- 没有 flask / 没有浏览器 → 退化成"隔离目录考卷 + 对话批改"，判档精度降一档。
- **答案丢了就等于白评估**：页面自带 `localStorage` 草稿，别绕开它自己写页面。

## 8. 反模式

| 反模式 | 后果 | 正解 |
|---|---|---|
| 一次丢 8–12 行自评表让他改 | 改不完、改不准、也不代表收敛 | 一屏一题 + §3 选题 |
| 只用选择题 | 最多 B，且"会选不会写"被抓不到 | 每点两种 instrument |
| 判据出题后再补 | 事后合理化 | 判据写死在出题前 |
| 拿工作区文件当证据 | 可能是 AI 写的/抄的 | 归属不明只算线索；本人产出才算 |
| 自述入 mastery | 画像系统性偏高 | `self-report` 权重 0 |
| 只报"收敛了" | 变成模型自我宣布 | 只报台账与缺证据，由人核 |
| 把 `inferred` 当测量 | 计划建立在猜测上 | 标出来，并安排 probe 坐实 |

## 附

| 路径 | 内容 |
|---|---|
| `docs/assess_ui.md` | 答题页的启动/数据契约/回退 |
| `scripts/assess_ui/` | 一屏一题页面 + 落盘服务 |
| `learning-profile` 技能 | 画像 schema、权重表、Beta 公式、写权限 |