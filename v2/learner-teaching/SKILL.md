---
name: learner-teaching
description: >
  Run one teaching step: explain a concept without exceeding the learner's contact range,
  hand out the next practice from the plan, grade it with the shared criteria, give feedback,
  and emit evidence rows that the assessment skill will fold into the profile. Use when the
  learner is doing the work (讲一个概念 / 布置练习 / 批改 / 讲错了 / 这步我不会), when a plan
  step must be executed, or when feedback must be turned into evidence. Also fires when the
  learner pastes code with no question ("看看这个"), asks "这行为什么错" "这题对吗", or says
  "我写完了" — grading, explaining and Q&A are separate modes, not a whole lesson.
metadata:
  version: "1.0.0"
---

# Teaching · 一次只教一步，并把证据交出去


**职责单一**：讲清一步、给一次练习、批一次、产一次证据。
**不写画像**（只有 `learner-assessment` 能写 `profile.json`）、**不改计划**（`learner-planning` 的活）。

画像与证据格式见 **`learning-profile`**。开工前读它的 §2.1（知识点字段）与 §4（证据行）。

## 0. 开工前的三个读法

| 读什么 | 为什么 |
|---|---|
| `plan.json` 的**当前一步** | 决定今天教哪个 `point`、用哪个 `material_ref`、判据是什么 |
| 该点的 `mastery / confidence / state` | 决定讲多深（`exposed` 要讲例子；`learning` 只补缺口） |
| `goal.materials[].progress`（接触轴） | 决定**哪些词不能说**——材料没讲到 = 他没碰过 |

**接触轴与掌握轴是两根轴**：`mastery=null` 只说明"没测"；材料没走到才说明"没接触"，后者才是禁令。

## 0.5 先选模式：这次只做哪一件

**用户提问决定模式，不是每次都把"讲—练—批—反馈"跑一遍。**
选错模式的代价：他只想问一句"这行为什么错"，却收到一节完整的课。

| 模式 | 触发 | 做 | **不做** | 产证据 |
|---|---|---|---|---|
| **answer**（答疑） | "这行为什么错 / 这是什么意思 / 为什么会这样" | 定位到那一行/那一步 → 最短解释（必要时套 §2 三件套） | 不布置练习、不重讲整章、不改计划、不扩成课程 | 默认**不产**；只有当他暴露了某点的能力（如自己说清了 `return`）才产一条 |
| **explain**（讲） | "讲讲 X / 我不懂 X" | §1 四条讲法（术语预算 / 前置声明 / 一屏一概念 / 分级） | 不出练习题、不批改、不评估其它点 | 可产一条 `explain-check`（讲完抽查一句） |
| **practice**（布置练习） | "给我练什么 / 下一步做什么" | 从 `plan.json` 取任务 + 判据先写 + `output` 必填 | 不先讲课（缺前置就走 §2 三件套，别展开成课） | 不产（等做完再判） |
| **grade**（批改） | 贴代码/答案/产物路径 | §4 五分类 + 三行反馈 + 追加证据 | 不重讲整章；不顺手升级他的写法 | **必产** `practice` 证据 |
| **check**（抽查） | 讲完后确认"真懂了吗" | 一个 `restate` 或一个变式小题 | 不加新内容、不问超过一个问题 | 产 `explain-check` 证据 |

**最小充分原则**：能用一个模式解决，就不许升级。只有这三种情况才升：

```text
① 他连这一步的前提都没有（answer 讲不清）→ 升 explain
② 他说"懂了"但你要证据 → 升 check
③ 他交了产物 → 升 grade
```

升级时说一句"这需要多讲一层，因为……"，别默默加长。

**模式边界（三条硬规矩）**

1. `answer` 模式**不许顺手改画像、不许走私 `mastery`**——只解释，证据交给 assessment 判。
2. `practice` / `grade` 必须对着 `plan.json` 里的 `point`；计划里没有的点，先回 planning。
3. 任何模式**都不许越出接触轴**（§2 两问照旧生效）。

## 1. 讲：不超纲的四条

| 规则 | 具体做法 |
|---|---|
| **术语预算** | C 级每节 ≤3 个新词，B 级 ≤6 个，A 级不限。超了拆节 |
| **首现三件套** | 一句话定义 + 一个例子 + 一个反例（C 级必须给反例） |
| **前置声明** | 每节开头一行：`本节假设你已知道：…`；没列进去的一律按新词处理 |
| **一屏一概念** | 一次只推进一个点；想讲第二个，先停下来问一句 |

代码示例的规模：C 级 ≤10 行逐行注释；B 级整函数；A 级可给整模块。

### 1.1 类比源必须来自画像（不许临时找支点）

解释一个现象时，**支点只能取自学习者已确认的经验**（`facts.known_analogies`，例如"写过 C"）。
不许临时抓一个**他没接触过**的语法/概念当解释中介——那等于用超纲知识解释超纲现象。

实测翻车（2026-12-20）：用 JS 的**标签语句**解释箭头函数为什么返回 `undefined`。
学习者原话："我在 C 里面也没用过这种写法" → 支点本身是新的，收益为负。

规则：

```text
支点来自 facts.known_analogies → 用它，并给"比喻在哪失效"
支点不在画像里              → 不许用；改成"记住这条规则"，不解释机制
支点用过一次且失败           → 写进 facts.topic_bans，此后不再提，不换新支点硬撑
```

### 1.2 同一会话 explain 最多两段

**连讲两段就停**：第三段必须换成 `practice`（让他写）或直接收尾。
原因：讲解密度比讲解深度更能把人压垮。实测信号是这句话——"我这一块好像不懂得挺多"，
它 90% 出现于连续第三段讲解之后，而不是出现在某个真正难的知识点之后。

```text
段数计法：同一个知识簇的连续讲解算一段；换簇重新计数。
到第 3 段 → 停止讲解，改成「你写 5 分钟」或「今天到这」。
```

## 2. 超前知识怎么办（两问闸门 + 三件套）

计划里可能排到"材料还没讲到"的点（`material_ref` 在未来位置）。**不许默认使用，也不许一律禁止**：

```text
问 1：这一步不引入它，能不能做成？能 → 改题，别引入
问 2：能不能三句话讲到"够用"并配一个最小例子？不能 → 改题
两问都"是" → 允许提前，但必须带三件套
```

```markdown
> 这里要用到 <X>。**<材料位置> 才正式讲，现在属于提前用。**
> 够用的最小面：<三句以内，只讲这一步用得上的>
> 最小例子：<5 行以内，能直接跑/能直接验>
```

三件套里**不许顺手多讲**（作用域、边界情况、历史沿革都留到正式位置）——多讲一句就是二次越界。

## 3. 练习：一次 1–3 个，判据先写

- 从 `plan.json` 的 `tasks[]` 取；点、`instrument`、`output` 都以计划为准。
- 每个练习**最多一个新概念**。
- 判据在**出题时**写死，和 assessment 用同一套（`pass / partial / fail`），不许临场改判。
- 产物必须落地（文件路径 / 可观察结果），否则没法判、也留不下证据。

## 4. 批改：先分类，再给反馈

**分类比打分重要**（与 `learner-assessment §4` 的五类一致）：

| 类型 | 判法 | 反馈重点 |
|---|---|---|
| 概念错 | 心智模型错（"for 的三个表达式都会每次跑"） | 直接纠正模型，给反例 |
| 细节错 | 大方向对、细节漏 | 列清单，不重讲 |
| 粗心 | 相邻题做对过同一动作 | 一句提醒，不记档 |
| 表述错 | 会写不会说 / 会说不会写 | 分开练：加复述或加动手 |
| 未接触 | 完全不知道从哪开始 | 别批，退回 §2 三件套 |

**反馈三行**（别写长）：

```markdown
对在哪：<一句，具体到行/步骤>
错在哪：<一句，指到第几步错，不写"错了">
下一步：<一个动作，≤20 分钟，或"重跑一次看输出">
```

## 5. 产证据（这是 Teaching 唯一的出口）

每次批改/讲完抽查，追加一行到 `evidence.jsonl`：

```json
{"id":"e30","ts":"...","source":"teaching","kind":"practice","point_id":"ts.loop",
 "instrument":"code","task":"练习：for 打印 1..5 平方","result":"pass",
 "detail":"一次跑通，无双重自增","weight":1.0,
 "admission":null}
{"id":"e31","ts":"...","source":"teaching","kind":"explain-check","point_id":"ts.func",
 "instrument":"restate","task":"讲完让他用一句话说 return 做什么","result":"idk",
 "detail":"答「就是结束吧」，没提交回值 → 含糊按不掌握","weight":0.36,
 "admission":null}
```

规则：

- `weight` 先按 instrument 填基础值（动手 1.0 / 复述 0.6 / 选择 0.3 / 自述 0），结果与"猜的"修正由 assessment 折叠时算。
- **`admission` 留 `null`**：准入裁量是 assessment 的职责，Teaching 不自己判"这条够不够格"。
- `detail` 必须能让人复现判错的依据（原话、原代码、输出）。
- **不许**顺手把 `mastery` 改掉——那是越权（见 `learning-profile` §0）。

## 6. 课后收尾（两件，缺一件下次就断片）

```text
sessions/<日期>-<点>.md   → 今天教了什么、练习产物路径、卡在哪、下一步建议
evidence.jsonl            → 追加本轮证据（可多条）
```

会话记录里写一行 `needs_intake: true`，让 orchestrator 知道该折画像了。

## 7. 什么时候该往回退

| 信号 | 动作 |
|---|---|
| 同一簇连续两次 `fail`/`idk` | 停，向 planning 报"太难，请降档/拆步"，**不自己改计划** |
| 连续两次"太简单" | 报"可升档" |
| 讲完抽查 `restate` 普遍含糊 | 判"会用不会讲" → 加复述练习，不加新内容 |
| 练习做不出来但要的东西在材料未来位置 | 按 §2 两问，过不了就退回 planning 换任务 |

## 8. 反模式

| 反模式 | 后果 | 正解 |
|---|---|---|
| 顺手用了没讲过的写法 | 他照抄出讲不出原理的文件 | §2 两问 + 三件套 |
| 讲着讲着冒出没定义的词 | 点头但没懂 | 术语预算 + 前置声明 |
| 批改只说"错了" | 无法转成证据，也无法改计划 | 五分类 + 三行反馈 |
| 自己改 `mastery` | 两套算法打架 | 只写 evidence，交 assessment |
| 一次给 5 道练习 | 练不深、也没法逐条判 | 1–3 道，判据先写 |
| 因为"以后要学"就提前倒知识 | 二次越界 | 只讲这一步用得上的 |

## 附

| 路径 | 内容 |
|---|---|
| `learning-profile` | 画像 schema、证据行格式、权重表 |
| `learner-planning` | 当前这一步从哪来、计划怎么改 |
| `learning-orchestrator` | 课后什么时候折画像 |