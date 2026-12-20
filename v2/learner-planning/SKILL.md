---
name: learner-planning
description: >
  Turn a converged learner profile into an executable plan: compute the goal gap, order
  knowledge points by their dependency graph, cut them into stages with verifiable goals,
  schedule practice with acceptance criteria, and retrieve or pick learning materials that
  actually cover the missing points. Use when a profile has been confirmed and the learner
  asks what to learn next, how long it takes, in what order, or which course/book/page to
  use — and when a plan exists but no longer matches the profile. Also fires when the learner
  asks "我该学什么" "这个值得学吗" "有没有资料/哪门课" "还要多久", or reports that what they
  are studying is not what they needed.
metadata:
  version: "1.0.0"
---

# Planning · 从画像到可执行的计划


**职责单一**：读**已确认**的画像 + 目标，产出 `plan.json` / `plan.md` 与一屏「当前任务」。
不评估（不产生档案、不改 `mastery`）、不讲课。

画像格式与写权限见 **`learning-profile`**；知识点字段（`deps` / `level` / `material_ref`）是这里唯一的输入结构。

## 0. 入场检查（五条，缺一条就走 §6）

| 检查 | 通过条件 | 不通过 |
|---|---|---|
| **状态词** | 不是 `empty` / `decomposed`（判据见 `learning-profile` §7.5） | 只有知识地图、没有数字 → 去 probe，**不许排** |
| 画像新鲜 | `meta.updated_at` ≥ 最后一次会话记录 | 先让 assessment 跑 intake |
| **承诺等级** | `probing` → 只许出**临时计划**（≤3 个任务，逐条标注依据与不确定项）；`converged` → 完整阶段计划 | 别把临时计划说成"三周计划" |
| 覆盖够 | **当前阶段那 2–3 个点** `coverage = measured`（不是全图） | 先补 probe（≤6 题） |
| 无矛盾 | `contradictions` 为空，或已在 note 里解释 | 先追一轮 |
| 否决窗口 | 出计划时把 `profile.md` 的三句话一起贴出；用户否决的格子进 `unresolved` | 用户没否决 → 记 `silent-pass`，继续 |

**为什么改成"临时计划"**：旧规则要求 `confirmed` 才许排，而确认对象是机器字段，
学习者看不懂 → 永远不确认 → 永远只拿"小实验"（2026-12-20 实测死锁）。
现在改为：证据到哪一步，就给到哪一步的计划，**并把不确定的格子写在计划里**，而不是不排。

## 0.5 先选模式：整排、重排、还是只算下一步

| 模式 | 触发 | 做 | 入场检查要求 | **不做** |
|---|---|---|---|---|
| **plan**（首次排） | 没有 `plan.json`，或目标刚定 | §1–§5 全跑 | 四条全绿 | 不边排边改画像 |
| **replan**（重排） | 目标变了 / 阶段目标达成 / 材料换了 | 重算 gap + 重切阶段；**保留**已通过的阶段 | 四条全绿 | 不打补丁式微调（目标变了就是重算） |
| **next**（只算下一步） | 用户问"现在做什么" | 只读当前阶段的第一个未完成任务 | 新鲜即可（已确认） | 不重排整份计划、不改阶段 |
| **material**（只找材料） | 某个点 `material_ref = "gap"` | 只跑 §4 检索 + 写回 `goal.materials[]` | 不要求画像确认 | 不动阶段与任务 |
| **adjust**（档位调整） | teaching 报"太难/太简单" | 只改该阶段任务的粒度/时长/难度 | 需要那条信号 + 证据 | 不改阶段目标本身，那是 replan |

**最小充分原则**：一次会话里默认用 `next`；`plan`/`replan` 是"要谈一次"的动作，不是日常动作。
`adjust` 只动参数，不动结构——结构要改就是 `replan`。

## 1. 算目标差距（gap）

```text
target = 画像里 required = true 且 state ≠ solid 的点（"必须学会"的集合）
gap    = target 中还不能独立用的点（state ∈ {unknown, exposed, learning}）
```

**别用 `target_level` 反推点集**——那是给人看的档位（A/B/C），不是可计算的集合。
`required` 才是机器可判的字段。

按 `level` 排序，得到**主路径**；`deps` 会决定谁必须在前。**不许**按"章节顺序"直接排——
章节顺序是材料的顺序，不是他的顺序（材料可能先讲数组再讲循环，而他的缺口在循环）。

## 2. 依赖排序 + 阶段切分

```text
1) gap 内做拓扑排序（deps 全部满足才可排）
2) 按 level 分块，每块 = 一个阶段
3) 阶段目标写成可验证的一句话：进入下一阶段的那一刻，profile 里应满足什么
```

阶段目标的两种合法写法：

```markdown
✅ 阶段 A 完成条件：ts.loop / ts.cond / ts.array 三点 mastery ≥ 0.75 且 instruments 含 code
❌ 阶段 A 完成条件：掌握控制流
```

**切分预算**（可按周工时缩放，默认每周 10 小时）：

| 画像 | 单阶段时长 | 单次任务 |
|---|---|---|
| C（未接触） | 3–5 天 | ≤40 分钟，必须有可见产物 |
| B（能读懂） | 1–2 周 | ≤90 分钟 |
| A（能独立用） | 2 周+ | 可跨天 |

## 3. 练习安排（每条都要有验收判据）

练习不是"做几道题"，而是**给某点补指定 instrument 的证据**：

```json
{"id":"A-1-b","points":["ts.loop"],"instrument":"code",
 "task":"用 for 求 1..5 的和","criteria":{"pass":"跑出 15","partial":"结构对结果错","fail":"写不出循环"},
 "minutes":40,"output":"stage-a/01-basics.ts"}
```

规则：

- 一个练习**最多一个新概念**；超了拆开。
- **必经点安排两种 `instrument`，其余点一种即可**（15 点全要两种 = 30 题，超过预算，做不到）。
- 练习的产物必须落地成文件/可观察结果——`output` 字段必填。
- 判据直接抄 assessment 的判据模板，**两边不许各写一套**。

## 4. 材料检索与挑选

目标：给每个 `material_ref == "gap"` 的点找材料，并验证它真的覆盖那个点。

```text
1) 先看 goal.materials：已有材料能覆盖的点 → 直接用，标页码/集数
2) 剩下的点 → 检索（web_search / web_fetch / 本地文档）
3) 每条候选材料必须回答四个问题：
   - 覆盖哪几个 point_id？（写出来）
   - 时长/篇幅？（能不能塞进阶段预算）
   - 语言与深度匹配画像？（C 级不给纯文档）
   - 是线性课还是可跳读？（线性课要考虑"跳着看会缺前置"）
```

**硬规矩**

1. **不许编造章节/集数/页码**——拿不到目录就要目录，别猜（这条来自一次真实翻车：按错集数白学一周）。
2. 材料存进 `goal.materials[]`，带 `id`，后续 `material_ref` 一律引用 `M1:P43-P47` 这种形式。
3. 覆盖不全的材料要写 `note`（"这套没讲 let/const"），Planning 负责补缺口，别让 Teaching 现场发现。

## 5. 输出：`plan.json` + `plan.md` + 一屏当前任务

```json
{
  "version": 1, "profile_revision": 7,
  "stages": [
    {"id":"A","goal":"ts.loop/ts.cond/ts.array mastery≥0.75 且含 code",
     "deadline":null,"minutes":600,
     "tasks":[
       {"id":"A-1","points":["ts.cond"],"instrument":"choice+code",
        "material":"M1:P36-P42","minutes":50,"output":"stage-a/01-cond.ts","criteria_ref":"A-1"},
       {"id":"A-2","points":["ts.loop"],"instrument":"code",
        "material":"M1:P43-P47","minutes":54,"output":"stage-a/02-loop.ts","criteria_ref":"A-2"}
     ]}
  ],
  "materials_gap": [{"point":"js.module","why":"现有课程未覆盖","plan":"补课 1：MDN 模块"}]
}
```

`plan.md` 是给人看的一页：**阶段目标 / 现在做什么 / 怎么验 / 汇报哪几行**。
「当前任务」单独一屏（≤1 屏），只放**下一步**，历史留在 `sessions/`。

## 6. 证据不足时怎么降级（别把降级做成"无限小实验"）

| 情况 | 允许做什么 | 禁止做什么 |
|---|---|---|
| `probing`（有部分证据） | **临时计划**：≤3 个任务，逐条标注"依据 eXX / 这一点是猜的" | 说成"三周计划"、说"稳妥" |
| `decomposed` / 空画像 | 一次 probe（≤6 题），说明测哪几点 | 任何计划 |
| 有矛盾证据 | 一个**验证型任务**（正好能判定矛盾的那个 `instrument`） | 排依赖该点的新内容 |
| 覆盖不足但时间紧 | 排"补覆盖"的 probe 小题 | 假装用旧画像覆盖 |

**每个"微步 / 试探步"必须写明它在证明什么**，格式固定：

```markdown
这一步：<具体动作，≤20 分钟>
在验证：<point_id> 的 <instrument> 证据（为什么现在缺这一条）
做完要交：<代码/输出/一句话>，我会落成 evidence
```

**没写"在验证什么"的微步，不许给。** 这是"学习者做了一堆实验却不知道跟画像有什么关系"的直接原因
（2026-12-20 实测：连续几轮微步都不带 `point_id`，状态一点没动）。

## 7. 什么时候必须重排

- 阶段目标达成（profile 里那几点的 `mastery/confidence` 到了）→ 下一阶段
- 连续两次"太难"（练习 `fail`/`idk` 集中在同一簇）→ 降一档、拆半步
- 材料换了/更好了 → 只改 `material_ref`，不动结构
- 目标变了（`goal.statement` 改）→ **重算 gap**，不是打补丁

## 8. 反模式

| 反模式 | 后果 | 正解 |
|---|---|---|
| 拿材料目录当学习顺序 | 学到"材料顺序"而不是"他的顺序" | 先拓扑排序（模块二） |
| 计划里排了材料没到的点，还不标注 | Teaching 现场越界（用了没讲过的东西） | 标"提前引入"并交 Teaching 走三件套 |
| 阶段目标写"掌握 X" | 无法验收，永远不算完成 | 写成 profile 可判的条件 |
| 练习没有 `output` | 没有产物，无法判、也留不下证据 | `output` 必填 |
| 编造集数/页码 | 白学一周 | 拿不到目录就停下要 |
| 画像未确认就排三周计划 | 偏差被放大几周 | 只给试探步（§6） |

## 附

| 路径 | 内容 |
|---|---|
| `learning-profile` | 画像 schema、`deps/level/material_ref` 语义、写权限 |
| `learner-teaching` | 计划落地时的讲法、练习批改、证据产出 |
| `learning-orchestrator` | 什么时候该重排、汇报触发器的调度 |