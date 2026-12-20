---
name: learning-profile
description: >
  The single source of truth for a learner profile shared by the assessment, planning,
  teaching, and orchestrator skills: file layout, profile.json schema, append-only
  evidence log, Beta posterior update rules, coverage and convergence fields, and who may
  write what. Use when you need to read a learner's state before planning or teaching,
  when you must record evidence or update mastery/confidence, when a profile looks stale
  or contradictory, or when migrating a hand-written profile into the shared structure. Also
  fires when the learner says "记一下" "我之前说过什么" "我的进度在哪", or before reading/writing
  any learning state at all — including a one-line evidence row produced while debugging.
metadata:
  version: "1.0.0"
---

# 学习者画像 · 共享契约


**一句话**：四个技能（assessment / planning / teaching / orchestrator）共用**一份**画像。
谁都不许各写一套格式，也不许把状态留在对话里。

> **编号约定（全仓通用）**：`§N` 一律指**本文件**第 N 节；跨文件写「技能名 §N」，
> 例如 `learning-profile §7.5`。章节一律用 `N.` / `N.M` 两级，不许再出现"步骤 N""模块 N"。

> 这份文档**不是**教学法，也**不是**流程。它只规定四件事：数据长什么样、谁能写、
> 怎么更新、怎么判断过期。教学与流程分别属于 other 三个技能。

## 0. 角色与写权限（硬规矩）

| 角色 | 能写 | 不能写 |
|---|---|---|
| **Assessment** | `profile.json` 全部字段、`evidence.jsonl` 追加 | —（它是唯一作者） |
| **Teaching** | `evidence.jsonl` 追加（只追加，不改旧行） | `profile.json` 的任何字段 |
| **Planning** | `plan.json` / `plan.md` | 画像 |
| **Orchestrator** | `session.md`（本轮记录）、触发重评 | 画像 |

写画像的人只有一个，所以"这个 0.55 是怎么来的"永远只有一套算法。Teaching 想把状态改掉，
**唯一路径**是追加证据、然后由 Assessment 折叠。

### 0.5 模式 × 可写字段（防止"顺手多写"）

**同一个技能的不同模式，可写的字段也不同。** 越权写入是画像变玄学的主要来源。

| 谁 · 模式 | 可写 | **不可写** |
|---|---|---|
| assessment · `intake` | α/β → `mastery`、`confidence`、`evidence`、`coverage`、`convergence` | `domains` 结构（新增点要显式说明）、`goal` |
| assessment · `probe` | 同上 + 各点 `instruments` | `goal`、`deps`（要改就是 decompose） |
| assessment · `decompose` | `domains` / `nodes` / `deps` / `level` / `material_ref` | `mastery`、`confidence`（保持 `null`） |
| assessment · `verdict` | **该点**的 `mastery` / `confidence` / `evidence` | 其它点、`convergence` |
| assessment · `migrate` | `facts`、`unresolved`、`domains` 结构、`meta.legacy` | `mastery`（除非同时有可引用证据） |
| teaching · `grade` / `check` / `explain` | 只追加 `evidence.jsonl`（`admission: null`） | `profile.json` 全部字段 |
| teaching · `answer` | 默认什么都不写 | 同上 |
| planning · `plan/replan/next/material/adjust` | `plan.json` / `plan.md` | `profile.json`、`evidence.jsonl` |
| orchestrator | `sessions/*.md`、`evidence.jsonl`（**仅** `kind=aside`，`admission: null`）、触发重评 | `profile.json` |

**跨模式是允许的，但必须显式声明**（"这次从 intake 升级到 probe，因为只有选择题判不了动手"），
并写进 `sessions/` 记录——否则事后无法解释"为什么这一轮画像动了这么多"。

## 1. 文件布局（在**项目**里，不在技能目录里）

```text
<项目>/docs/学习画像/
  profile.json        # 机器可读主文件（唯一真源）
  evidence.jsonl      # 只追加，一行一条证据
  profile.md          # **人话版**：给学习者看的（三句话 + 凭据 + 要他核的三条），无 α/β
  profile.detail.md   # **台账版**：数字、权重、证据编号，给要核数字的人或下个会话说
  plan.md / plan.json # Planning 写
  sessions/*.md       # Teaching 每次课的记录（含产物路径）
```

**谁看哪一份（这是最容易被搞混的地方）**：

| 文件 | 读者 | 里面有什么 |
|---|---|---|
| `profile.json` | 只有脚本 | `mastery/α/β/instruments/coverage` —— 人不需要读，也不需要背书 |
| `profile.md` | **学习者本人** | 3–5 条中文结论 + 每条一句凭据 + 要他确认的三条 |
| `profile.detail.md` | 助手 / 下个会话 / 抽查时 | 台账：每格的数字与证据编号 |

**`profile.md` 不是手写件，也不许出现"未学的知识点清单"。** 他只判断三件事：
事实对不对、结论对不对、抽查的一条证据对不对。没测过的点不是"他不会"，不该拿去问他。

**`profile.md` 不是手写件。** 手改它 = 制造两份真相（实测翻车：json 已到 `0.642`，md 还停在 `0.544`、
`框架：未选定`，因为没人真的去重新生成）。

- 写盘必须连渲染：`fold.py --write` 会**自动**重生成 `profile.md`（不允许单独 write 不 render）。
- 会话结束跑一次 `fold.py --check`：`STALE` 就重跑 `--render`，否则下个会话读的是旧结论。

## 2. `profile.json` 结构

```json
{
  "version": 1,
  "goal": {
    "statement": "能不看教程写出带交互的个人站首页",
    "target_level": "B",
    "deadline": null,
    "materials": [
      {"id": "M1", "type": "video-course", "title": "TS 入门（148 集）",
       "progress": "P49", "note": "线性语法课，未覆盖 let/const、箭头函数"}
    ]
  },
  "domains": [
    {
      "id": "ts-syntax",
      "name": "TypeScript 语法",
      "nodes": [
        {
          "id": "ts.loop", "name": "for 循环", "cluster": "控制流",
          "deps": ["ts.var", "ts.op"], "level": 4,
          "mastery": 0.62, "confidence": 0.45,
          "state": "learning", "coverage": "measured",
          "instruments": ["choice", "code"],
          "evidence": ["e12", "e19"],
          "material_ref": "M1:P43-P47",
          "note": "选择题对；动手写出双重 i++，但自己能说出打印 9"
        }
      ]
    }
  ],
  "aptitudes": [
    {"id": "apt.read", "name": "读码/读图", "level": "B",
     "reusable": true, "evidence": ["e03"], "note": "跨目标复用，测一次够"}
  ],
  "facts": {
    "env": ["VSCode", "Node", "tsc"],
    "workstyle": ["先看完再敲", "卡住先问人 → 汇报阈值 20 分钟"]
  },
  "convergence": {
    "coverage_ratio": "9/12",
    "unresolved": ["ts.eqeq: 只有一道选择题"],
    "contradictions": ["ts.loop: 选择对 / 动手错（已追一轮解释）"],
    "confirmed_by": null,
    "confirmed_at": null
  },
  "meta": {"updated_at": "2026-12-17T22:20:00+0800", "updated_by": "assessment", "revision": 7}
}
```

### 2.1 知识点字段

| 字段 | 含义 | 谁写 |
|---|---|---|
| `id` | 稳定标识（`域.点`），**改名不改 id** | assessment（拆解时） |
| `deps` | 前置点 id 列表 —— 排序、选题、判断"能不能学"都靠它 | assessment |
| `level` | 在依赖链上的层号（1 最低），由 `deps` 算出，不手填 | assessment |
| `mastery` | 0–1 后验均值 = α/(α+β)；未测为 `null` | assessment（intake） |
| `confidence` | 0–1 = n_eff/(n_eff+3)；证据越多越高 | assessment（intake） |
| `state` | `unknown` / `exposed` / `learning` / `solid`（由 mastery+confidence 派生，见 §3） | 派生 |
| `coverage` | `untested`（没测）/ `inferred`（由下游失败推断未接触）/ `measured`（有证据） | assessment |
| `instruments` | 已有证据用过的手段集合，用来判断"是否只考过选择题" | assessment |
| `evidence` | 引用的 `evidence.jsonl` 行 id | assessment |
| `material_ref` | 材料里的位置（`M1:P43-P47`），给 planning/teaching 用 | assessment |

### 2.2 `facts` 的常用键（别自创字段名，否则下个会话读不懂）

| 键 | 内容 | 例 |
|---|---|---|
| `env` | 环境事实 | `["VSCode", "Node v22.22.1", "tsc 7.0.2"]` |
| `workstyle` | 学习方式 + 汇报阈值 | `["先看完再敲", "卡住先问人 → 20 分钟汇报"]` |
| `known_analogies` | **可以当解释支点的既有经验**（teaching §1.1 的唯一来源） | `["写过 C（指针、宏）"]` |
| `topic_bans` | 讲过一次失败、以后不再展开的支点 | `["JS 标签语句：他没接触过，负收益"]` |
| `framework_choice` | 路线分叉的已定决定 | `{"value": "React", "decided_at": "2026-12-20"}` |

新键可以加，但**要同时写进这张表**——不写就等于两份真相，下个会话会把 `framework_choice` 当噪音。

## 3. 派生规则（别手填，算出来）

```text
state:
  coverage == untested            → unknown
  mastery is null                 → untested
  mastery >= 0.75 and conf >= 0.6 → solid
  mastery >= 0.35                 → learning
  else                            → exposed

confidence = n_eff / (n_eff + 3)        # n_eff = Σ 证据权重
mastery    = α / (α + β)                # α 起始 1，β 起始 1（均匀先验）
```

`state` 是给人看的四档；`mastery/confidence` 是给机器算的。**不要**用 state 反推 mastery。

## 4. `evidence.jsonl`（只追加）

一行一条，字段固定：

```json
{"id":"e19","ts":"2026-12-17T22:04:50+0800","source":"assessment","kind":"probe",
 "point_id":"ts.loop","instrument":"code","task":"R3 从零写 for 求和",
 "result":"partial","detail":"双重 i++，打印 9；自认输出 9","weight":0.6,
 "admission":{"taken":true,"reason":"他本人写的代码，可复现，非猜的","by":"assessment"}}
```

| 字段 | 取值 | 说明 |
|---|---|---|
| `source` | `assessment` / `teaching` / `orchestrator` | 谁产生的；`orchestrator` 只用于 `aside` 旁证 |
| `kind` | `probe` / `practice` / `explain-check` / `aside` | 探针 / 练习 / 讲完抽查 / **旁证**（排错答疑时顺带观察到的事实） |
| `instrument` | `choice` / `restate` / `code` / `fix` / `demo` / `self-report` | 手段；`self-report` 权重 0，只留线索 |
| `result` | `pass` / `partial` / `fail` / `idk` | `idk` 是有效结论，不是缺数据 |
| `weight` | 见 §5 | 由 instrument × result × confidence 记号算出 |
| `admission` | **必填** | 收不收 + 一句理由。**没有理由的证据不许进画像** |

> `learner-teaching` 写入时 `admission` 置 `null`（pending）；由 `learner-assessment` 折叠时补齐理由。
> **没补齐的行不许参与 folding**——它只是"待判"的原始素材。

## 5. 权重表（唯一算法，别的技能不许自创）

| instrument | 基础权重 | 说明 |
|---|---|---|
| `demo` / `code` / `fix`（动手） | **1.0** | 能抬 `mastery` 到 A 区 |
| `restate`（复述） | 0.6 | 能抬到 B 区 |
| `choice`（选择） | 0.3 | 只证明"认得"，抬不到 A |
| `self-report`（自述） | **0** | 不入画像，只进 `facts` 或 unresolved |

结果修正：`pass` ×1.0 / `partial` ×0.6 / `fail` ×1.0（记入 β）/ `idk` ×0.6（记入 β）。
记号修正：标了"猜的"再 ×0.2。

更新：`pass/partial` → α += weight；`fail/idk` → β += weight。

## 6. 折叠时机（intake / probe）

| 模式 | 触发 | 动作 | 出题？ |
|---|---|---|---|
| **intake** | 每次 `evidence.jsonl` 有新行（每节课后、每次批改后） | 逐条过准入 → 更新对应点的 α/β/confidence/evidence → 重算 state/coverage → 更新 `convergence` | **不出题** |
| **probe** | 阶段末、出现矛盾证据、某点 `coverage=inferred` 但马上要用 | 让 assessment 按依赖链选题补齐 | 出一份小题 |

**准入三条**（Assessment 逐条裁量，结论写进 `admission`）：

1. 是他本人产出的（不是拷贝、不是 AI 生成、归属不明的不收）
2. 可复现（能说清考的什么、结果是什么）
3. 不是"猜的"（标了猜的按 ×0.2，或直接不收）

## 7. 覆盖与收敛字段

```text
coverage_ratio = 已测量的必答点数 / 必答点总数        # 必答点由 assessment 按知识地图定义
unresolved     = 只有单一手段证据、或自述支撑的点
contradictions = 同一手段给对、另一手段给错的点
confirmed_by   = 谁核过这份画像（人）；未核为 null
```

**只有收敛字段齐全且被人核过，Planning 才允许据此排计划。** 缺字段时 Planning 的行为见
`learner-planning` 的"画像不收敛怎么办"。

### 7.1 "人核过"是**否决窗口**，不是前置条件

**实测死锁（2026-12-20）**：把"人确认"设成收敛的必要条件，而确认对象是机器字段
（`mastery 0.44 / instruments`）→ 学习者看不懂 → 永远不确认 → 永远 `probing` → 永远只能拿小实验。
**规则要求用户为他看不懂的东西签字，这就是死锁。**

改成：

| 环节 | 谁主动 | 默认结果 |
|---|---|---|
| 出计划/交画像时，贴**三句人话**（`profile.md`） | 助手 | — |
| 用户**否决**某一句 | 用户 | 该格进 `unresolved`，并退回 `probing` |
| 用户**不回应**或说"行" | 用户 | **默认通过**，继续；`confirmed_by` 记成 `"silent-pass 2026-12-20"` |

`confirmed_by` 的两种合法值：

```text
"user 2026-12-20（核 3 条，抽查 e08）"      # 明确核过
"silent-pass 2026-12-20（贴了 profile.md，用户未否决）"   # 默认通过
```

**三条底线仍然不变**：① 给他看的是人话版，不是 json；② 没测过的点不问他；
③ 他否决的那格不许当"会"用。

### 7.5 画像状态机（只有五个词，别的说法一律不算）

**实测翻车**：某工作区里画像只有知识地图（每个点 `mastery: null`），助手却说"画像已经建好了"。
因为 `decompose` 的产出**长得像画像**——它是结构，不是测量。所以状态必须由**机器可算的条件**定义：

| 状态 | 判据（可用 `scripts/fold.py --status` 算） | **允许产出** | 允许说 | **禁止说** |
|---|---|---|---|---|
| `empty` | 没有 `profile.json` | 无 | "还没有画像" | 任何计划 |
| `decomposed` | 有 `domains/nodes`，但**测过的点为 0** | 一次 probe（≤6 题）+ 说明测哪几点 | "**知识地图**建好了，画像还没有" | ❌ **"画像建好了"**、❌ 任何计划 |
| `probing` | ≥1 个点测过，但**当前阶段**的点还没双证据 | **临时计划**（只排下一阶段 2–3 个任务，逐条标注依据与不确定项） | "先按这些证据排，哪条不对你说" | 三周计划、说"稳妥" |
| `converged` | **当前阶段**的点全部 `measured` 且 `instruments ≥ 2`，无矛盾 | 完整阶段计划 | "证据齐了" | 说"已确认" |
| `confirmed` | `convergence.confirmed_by` 有值 | 完整计划 + 可以承诺 | "已确认" | — |

**关键改动（2026-12-20）**：收敛按**阶段**算，不按全图算；`probing` 也允许出计划（临时计划）。
原因是旧规则造成死锁：全图 16 点 × 2 手段 = 32 条证据，而预算最多 12 条——
**按旧规则永远不可能收敛，学习者只能被无限投喂"小实验"**。

一句话记法：**`decomposed` 是"我知道要学什么"，不是"我知道你会什么"。**

**状态词只用于描述，不构成工作量要求**：`intake` 只折证据、不出题，跑完仍可能是 `decomposed`，
照实报即可。禁止为了"推进状态"而升级模式——那会把轻活做成重活（用户会感到被反复考）。

## 8. 迁移（把旧的手写画像接进来）

旧项目常有 `docs/用户画像/技术水平.md` 这类手写文档。迁进来时：

1. 每条结论带 `provenance: "legacy"` 和原日期；
2. **自述来源的一律入 `facts` 或 `unresolved`**，不进 `mastery`；
3. 旧文档**不要删**，在 `profile.json.meta.legacy` 里记它的路径；
4. 迁移后跑一次 probe（依赖链从最低层往上），把"推断"变成"测量"。

## 9. 读之前先自检（四条，缺一条就别用这份画像）

> 与 §7.5 的分工：**§9 检查"这份画像能不能被采信"，§7.5 决定"你现在能怎么说它"**。
> 前者是使用前置条件，后者是措辞上限——两处都要过，不是二选一。

- [ ] `meta.updated_at` 比最后一次教学记录新？没更新 = 画像过期，先 intake。
- [ ] `convergence.confirmed_by` 有值？（Planning 排计划前必须）
- [ ] 要用的点上 `coverage` 是 `measured` 还是 `inferred`？（`inferred` 不能当"会"）
- [ ] `instruments` 里是不是只有 `choice`？（只有选择 = 最多 B，不许当 A 用）
- [ ] 派生文件同步吗？（`fold.py --check` 必须 `OK`，否则人读的 `profile.md` 是旧的）

## 10. 反模式

| 反模式 | 后果 | 正解 |
|---|---|---|
| Teaching 直接改 `mastery` | 两套算法同时写，`mastery` 变成玄学 | 只追加证据，由 assessment 折叠 |
| 用 `state` 反推 mastery | 数字与档位互相矛盾 | state 永远是派生的 |
| 自述入 `mastery` | 画像系统性偏高 | `self-report` 权重 0 |
| 证据没有 `admission.reason` | 三个月后没人知道为什么这么算 | 必填，一句话 |
| 把"推断"当"测量" | 计划建立在猜测上 | `coverage=inferred` 显式标出 |
| 每个技能各存一份画像 | 两个真相 | 只有 `docs/学习画像/` 这一份 |

## 附

| 路径 | 内容 |
|---|---|
| `examples/profile.example.json` | 填好的画像样例（**数字是手写的示意值**，以 `fold.py` 算出来的为准） |
| `examples/evidence.example.jsonl` | 证据行样例（含 admitted / rejected 两种） |
| `scripts/fold.py` | 唯一裁判：读证据算 α/β/mastery/confidence，可 `--write` 回画像 |
| `docs/verification.md` | 四层验证清单（算法 / 触发 / 结构 / 工具）+ 手算期望值 |
| `tools/check_skill.py` | frontmatter 校验 |