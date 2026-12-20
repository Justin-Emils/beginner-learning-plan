---
name: learning-orchestrator
description: >
  Decide which learning skill runs now and hand data between them: check the shared profile's
  freshness and confirmation, route to assessment (intake/probe), planning, or teaching,
  then close the loop by folding new evidence back. Use when any learning-related request
  starts, when the user asks "接下来干什么", when a session ends and nothing recorded the
  result, or when assessment / planning / teaching disagree about what should happen next.
  Also use when the learner says nothing to route: pasting code/output/a screenshot, reporting
  progress ("我学到 P50 了"), or stating a wrong idea — those are triggers without a request.
metadata:
  version: "1.0.0"
---

# Orchestrator · 谁上场、传什么、什么时候收尾


**职责单一**：**判定 + 传递 + 收尾**。它不评估、不排计划、不讲课——三件事分别归
`learner-assessment`、`learner-planning`、`learner-teaching`。
所有数据结构见 **`learning-profile`**（唯一真源 `docs/学习画像/profile.json`）。

## 0. 一句话判据

> **画像不清楚 → 测；画像清楚但没路 → 排；有路且下一步明确 → 教；教完 → 折回画像。**

顺序天然成立，因为后一步的前提是前一步的产物：`profile.json`（测）→ `plan.json`（排）→
`evidence.jsonl`（教）→ 折叠回 `profile.json`（回到测）。

## 1. 入口判定表（路由单位是 **技能 · 模式**，不是技能）

**只判到"加载哪个技能"是不够的**——同一个技能有轻有重，判错模式等于强制重跑整套流程。
每个技能的模式表在它自己的 §0 / §0.5，本表只负责指向。

| 用户说 | 路由 | 只做这一件 | 不许 |
|---|---|---|---|
| "我想学 X（来做 Y）" | `learner-assessment · full`（无画像）或 `· decompose`+`· probe`（有旧画像） | 建/补知识地图 | 不顺手排三周计划 |
| "我学到哪了 / 算算我的进度" | `learner-assessment · intake` | 折叠已有证据 | 不出新题、不访谈 |
| "我这题算会了吗" | `learner-assessment · verdict` | 判这一条 | 不扩成整套评估 |
| 刚批改完 / 刚练完 | `learner-assessment · intake` | 折证据 | 别再考他一遍 |
| 出现矛盾证据或 `inferred` 要坐实 | `learner-assessment · probe` | 出 1–2 题 | 不重排知识地图 |
| "下一步学什么 / 怎么排 / 要多久" | `learner-planning · plan` 或 `· replan` | 排序 + 切阶段 | 不边排边改画像 |
| "现在做什么" | `learner-planning · next` | 给当前一步 | 不重排整份计划 |
| "找点资料 / 哪本书哪门课" | `learner-planning · material` | 检索 + 写回材料表 | 不动阶段 |
| "太难了 / 太简单了" | `learner-planning · adjust` | 只调粒度 | 不改阶段目标 |
| "这个练习怎么做" | `learner-teaching · practice` | 给题 + 判据 | 不先讲一整章 |
| "讲讲 X / 我不懂 X" | `learner-teaching · explain` | 只讲这一步 | 不出练习、不批改 |
| "这行为什么错 / 这是啥" | `learner-teaching · answer` | 最短解释 | 不扩成课程、不改画像 |
| 贴代码/产物 | `learner-teaching · grade` | 五分类 + 三行反馈 + 证据 | 不重讲整章 |
| "你高估我了 / 评估不严谨" | `learner-assessment · probe`（按证据重算） | 针对争议点验一遍 | 不拿自述当证据 |
| 与学习无关 | 不加载 | 直接回答 | 不启动任何流程 |

**最小充分原则（越级=失败）**：能用 `intake` 解决就别用 `probe`；能用 `next` 就别 `replan`；
能用 `answer` 就别 `explain`。升级必须说一句原因（"证据只有选择题，判不了会不会写 → 升 probe"）。

## 1.5 没有提问时的触发（按输入形态判，不按句式判）

**适用范围**：本表**只在该项目已启用学习系统时生效**（项目里有登记块，或已有 `docs/学习画像/profile.json`）。
没启用的项目里，只有用户明确说"学 / 教我 / 我的水平 / 排计划"才触发——否则直接回答。

**漏触发最常发生在这里**：用户不一定"问"，他可能只是贴了东西、报了进度、说错了一句话。

| 输入形态 | 例子 | 路由 |
|---|---|---|
| 贴代码/产物，无问题 | "看看这个" | `learner-teaching · grade`（先判，别重讲） |
| 贴报错 | "这啥意思" | `learner-teaching · answer`；若暴露缺口 → 补一条 aside 证据 |
| 只报进度 | "我看到 P50 了" / "练习做完了" | `learner-assessment · intake`（更新接触轴；带产物就走 grade） |
| 陈述一个错误理解 | "闭包不就是函数套函数吗" | `learner-assessment · verdict`（**误解是最强证据**） |
| 贴外部材料 | 链接 / 笔记 / 截图 / PDF | `learner-assessment · decompose`（增量拆点）+ 记进 `goal.materials` |
| 隔很久回来 | "我回来了" / "好久没学了" | `learner-assessment · intake` + `learner-planning · adjust`（不重排） |
| "我卡住了" | 含具体现象 | `learner-teaching · answer`，并按 §4 的 20 分钟规则处理 |
| 抱怨材料/方法 | "这课讲得好乱" | `learner-planning · material` 或 `· replan` |

**判据**：只要这一轮出现了"他的能力被暴露"的瞬间（写出来、说错、说对、跑通、没跑通），
就至少要走一次 `intake` 或记一条 aside——**别让它在对话里蒸发**。

## 1.6 优先级（一句话命中多个技能时）

```text
1. learning-orchestrator      永远最先，只做判定
2. 要写画像的 > 只读画像的     intake / verdict 先于 planning
3. 有产物先判                 grade 比 explain 值钱（产物是最强证据）
4. 纯解释最后                 answer 最便宜，也最容易把证据漏掉
```

## 1.7 影子记录（漏触发时的止损）

即使这一轮**不加载**任何学习技能（纯排错、纯答疑），只要观察到能影响画像的事实：

```json
{"source":"orchestrator","kind":"aside","point_id":"<点>","instrument":"<手段>",
 "result":"<pass|partial|fail|idk>","detail":"<原话/原代码>","weight":<按权重表>,
 "admission":null}
```

只追加 `evidence.jsonl` 一行：不加载技能、不改画像、不打扰用户。
以后 `intake` 时再决定收不收（准入仍是 assessment 的事）。

**记**：他自己写出来/说错/说对的；他自己跑通或跑挂的。
**不记**：我说的话、我给的示例、他照抄我的东西。

## 1.8 误触发熔断（怕"随口一问被拖进全套"）

三条，按顺序生效：

```text
1 顺口一问 → 直接答，不加载任何技能
   判据：这句话要的是"一个答案"，没有要求改变任何状态（不涉及进度、计划、画像、练习）
   例："闭包是什么" "这行为什么报错" "tsc 和 ts-node 什么区别"

2 已加载但发现判错 → 撤回，不要硬走
   判据：他说"我就问问 / 别搞那么复杂 / 不用记录"
   动作：一句话答完，最多记一条 aside，绝不升级模式

3 **自动升级**每会话 ≤1 次（用户驱动的不算）
   什么叫自动升级：我判断"证据不够，得再测"而主动升模式。
   什么不算：他自己换了要做的事（先说"帮我排计划"，后来贴了代码要批改）——
   那是新请求，不是升级。实测一轮里出现 `full → intake → probe → intake` 是正常流程，不是违纪。
```

**判定错了的代价由我承担**：多回答一句没关系，把他拖进流程才是伤害（001 号迭代的真实翻车）。

**拿不准时走最便宜的一档**：先给一个答案，再问"要不要按完整流程走"。别把顺口一问拖进全流程。

## 2. 画像自检（决定能不能进 Planning）

开工前读 `profile.json`，**五条（0–4）全绿**才允许进 Planning：

| # | 检查 | 不绿怎么办 |
|---|---|---|
| **0** | **状态词不是 `empty` / `decomposed`**（有知识地图但一个点都没测过） | 先 probe；"画像建好了"这句话在 `decomposed` 阶段不许说 |
| 1 | 新鲜：`meta.updated_at` ≥ 最后一次会话记录 | 让 assessment 跑 **intake** |
| 2 | **承诺等级**：`probing` → 只出**临时计划**（≤3 任务 + 标注不确定项）；`converged` → 完整计划 | 不许把临时计划说成"三周计划" |
| 3 | 覆盖：**当前阶段**的点 `coverage=measured` | 跑 **probe**（≤6 题） |
| 4 | 无矛盾：`contradictions` 为空或已解释 | 跑一次针对矛盾的 probe |
| 5 | 否决窗口：出计划时同贴 `profile.md` 三句话 | 用户否决 → 该格回 `unresolved`；不回应 → 记 `silent-pass` |

**死锁教训（2026-12-20 实测）**：把"用户确认"当排计划的必要条件，而确认对象是机器字段，
结果是学习者永远看不懂、永远不确认、永远只能拿小实验。现在人核是**否决窗口**不是闸门，
且 `probing` 也能出临时计划——**证据到哪一步，计划就到哪一步**。

状态词只有五个（`empty / decomposed / probing / converged / confirmed`，判据见 `learning-profile` §7.5）。
**最常见的翻车**：把 `decomposed`（只有结构、没有数字）当成 `confirmed`（可以排计划）——
于是拆完知识点就直接发计划，一条证据都没有。

## 3. 会话循环

```text
┌─ 1 判定意图 → 路由到「技能 · 模式」（§1）─────────┐
│ 2 读 profile.json → 四条自检（§2，仅 plan/replan 必需）│
│ 3 加载该技能，按它的模式表只跑那几步             │
│ 4 收尾：写 sessions/<日期>.md（记 技能·模式）    │
│    · 教过 → 标 needs_intake                     │
│    · 矛盾/新缺口 → 标 needs_probe               │
│ 5 若 needs_intake → assessment · intake（只折不出题）│
└────────────────────────────────────────────────┘
```

**每次得到反馈就判断一次要不要折**（不搞定时批处理、也不等到阶段末）：

| 情况 | 动作 |
|---|---|
| Teaching 产出了新证据 | 立即让 assessment 走 intake（只折，不出题） |
| 折完发现矛盾（同点两手段相反） | 升级成 probe（针对该点出 1–2 题） |
| 折完某点 `coverage=inferred` 却马上要用 | 升级成 probe 坐实 |
| 证据归属不明 / 自述 / 猜的 | 只归档，不进画像（准入由 assessment 裁量并留痕） |

## 4. 汇报触发器（写进 plan.md，由本技能维护）

| 触发 | 阈值 | 触发后 |
|---|---|---|
| 同一处卡住 | **20 分钟**（按 `facts.workstyle` 调，爱问人的人设短） | 停下，贴报错原文 + 你以为是哪一行 |
| 连续没动 | 2 天 | 砍半：把当前任务缩到 20 分钟能做完 |
| 连续两次"太难" | 同一簇 | 报 planning 降档/拆步 |
| 连续两次"太简单" | 同一簇 | 报 planning 升档 |
| 阶段目标达成 | profile 达标 | 触发 probe 复核 → 再进下一阶段 |

## 5. 登记块（写进项目入口文件 `AGENTS.md`）

```markdown
## 学习系统（四件套，YYYY-MM-DD 启用）
| 技能 | 什么时候加载 |
|---|---|
| `learning-orchestrator` | 任何学习相关请求的**第一步**（判定谁上场） |
| `learner-assessment` | 建/改画像、评估水平、折叠证据、probe |
| `learner-planning` | 排顺序、切阶段、找材料、重排 |
| `learner-teaching` | 讲概念、出练习、批改、反馈 |
| `learning-profile` | 需要读写画像结构时（其余四个引用它，不各自造格式） |

产物（唯一真源）：`docs/学习画像/{profile.json,evidence.jsonl,profile.md,plan.json,plan.md,sessions/}`
画像只有 `learner-assessment` 能写；`learner-teaching` 只追加 `evidence.jsonl`。
不加载的时机：与学习无关、纯排错、顺口问已知概念。
停用：删掉本节 + 停用四个技能目录。
```

**版本自检**：`AGENTS.md` 里记的版本与技能 `metadata.version` 不一致时，提一句并问要不要升级产物，
**不要默默按新版本改**。

**只写项目级，不写全局**（有意为之）：全局触发会让"随口问一句"也进入判定，误触发代价大于漏触发收益。
跨项目学习时由用户显式 `/learning-orchestrator` 点名。

## 6. 从旧技能迁移（一次性）

旧 `beginner-learning-plan` 已被拆解退役。迁移动作：

1. 手写画像（如 `docs/用户画像/技术水平.md`）→ 按 `learning-profile` §8 迁进 `profile.json`，
   旧文档保留、路径记进 `meta.legacy`；
2. 旧「当前任务.md」→ 变成 `plan.md` 的"当前一步"，历史进 `sessions/`；
3. 旧"微练习/阶段表"里有判据的 → 拷进 `plan.json.tasks[].criteria`，没有判据的**不要**带过来；
4. 迁完跑一次 probe（依赖链从最低未测层开始），把 `inferred` 变成 `measured`。

### 6.5 没有登记块的项目（新项目 / 换机器 / 无 `AGENTS.md`）

这是最大的漏触发来源：`AGENTS.md` 不存在，就没人告诉模型"这里有学习系统"。

规则：**第一次在某个项目里出现学习类内容时**，检查两件事——
`docs/学习画像/profile.json` 是否存在、项目入口文件是否有登记块。

- 两者都没有 → 问**一句**（只问一次，不重复）：
  > 要不要在这个项目里启用学习系统？（会建 `docs/学习画像/`，之后问进度、排计划、讲东西都走同一套画像）
- 一个会话里问过一次就够；用户说不用 → 记在本次会话里，不再提。
- 不在同一会话里反复追问（这是 001 号迭代修过的真实翻车）。

## 7. 会话结束自检（三问，内部执行，不打扰用户）

```text
1 这一轮他有没有暴露出能力？（写出来 / 说错 / 说对 / 跑通 / 跑挂）
   → 有：evidence.jsonl 里有没有对应行？没有 → 现在补一条 aside
2 这一轮我有没有用到"材料还没讲到"的东西？
   → 有：有没有带三件套？没有 → 下一轮先补一句定位
3 这一轮有没有出现"该测/该排"的信号，但我跳过了？
   → 有：记进 sessions/<日期>.md 的 next，别留在记忆里
```

三条都不靠用户提醒——**漏触发的代价由助手负责追回**。

## 8. 反模式

| 反模式 | 后果 | 正解 |
|---|---|---|
| 一上来就排计划 | 画像未确认，偏差放大几周 | §2 四条自检 |
| 该测的时候在教 | 教了不需要的、漏了要用的 | §1 判定表 |
| 教完不折证据 | 下次读到过期画像，重复排已会的 | §3 每次反馈后 intake |
| 让 Teaching 直接改画像 | 两套算法打架 | 写权限见 `learning-profile` §0 |
| 顺口一问就启动全流程 | 用户被流程骚扰（真实翻车过） | 拿不准走最便宜一档 |
| 记不住触发器 | 卡 3 周才发现切太粗 | §4 写进 plan.md，不留在记忆里 |
| **只等"提问"才触发** | 贴代码、报进度、说错一句话全漏 | §1.5 按输入形态判 |
| **排错完不记证据** | 诊断出来的缺口随对话消失 | §1.7 影子记录（aside） |
| 两个技能抢同一句 | 谁被召回谁说了算，行为不可预测 | §1.6 优先级 |

## 附

| 技能 | 一句话 |
|---|---|
| `learning-profile` | 数据长什么样、谁能写、怎么算 |
| `learner-assessment` | 测：拆点 → 出题 → 判答 → 折叠 |
| `learner-planning` | 排：gap → 拓扑 → 阶段 → 材料 |
| `learner-teaching` | 教：讲 → 练 → 批 → 产证据 |