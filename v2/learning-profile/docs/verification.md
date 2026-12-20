# 怎么验证这套东西（照这个顺序做，每层都能"红"）

> 写这份的原因：`examples/profile.example.json` 里的数值**是手写的示意值，不是按规则算出来的**。
> 例如 `ts.type-annotation` 写 `mastery 0.66 / confidence 0.5`，但按权重表它只有 `e11`（code+pass，w=1.0）→
> `mastery = 2/3 = 0.667`、`confidence = 1/(1+3) = 0.25`。**confidence 差了一倍。**
> 所以在 `fold.py` 出现之前，"概率"这一层完全无法验证。

---

## 第 1 层 · 算法（30 秒，任何人可跑）

```bash
python3 ~/.dsh/skills/learning-profile/scripts/fold.py --profile ~/.dsh/skills/learning-profile/examples/profile.example.json --evidence ~/.dsh/skills/learning-profile/examples/evidence.example.jsonl
```

### 期望输出（手算值，逐行核对）

| point | n_eff | α | β | mastery | confidence | state |
|---|---|---|---|---|---|---|
| `ts.var` | 0.300 | 1.300 | 1.000 | **0.565** | **0.091** | learning |
| `ts.type-annotation` | 1.000 | 2.000 | 1.000 | **0.667** | **0.250** | learning |
| `ts.op` | — | — | — | — | — | untested（样例里没有 `e04`） |
| `ts.cond` | — | — | — | — | — | untested（无证据） |
| `ts.loop` | 1.600 | 2.600 | 1.000 | **0.722** | **0.348** | learning |
| `ts.func` | 0.360 | 1.000 | 1.360 | **0.424** | **0.107** | learning |
| `apt.read` | — | — | — | — | — | untested（样例里没有 `e05/e06`） |
| `apt.tool` | 1.300 | 2.300 | 1.000 | **0.697** | **0.302** | learning |
| `apt.meta` | — | — | — | — | — | untested（`e22` 是自述，被跳过） |

验算两处，别的都是同一个公式：

```text
ts.loop      : α = 1 + 0.6(e19,partial) + 1.0(e30,pass) = 2.6 ; β = 1
               mastery = 2.6/3.6 = 0.722   confidence = 1.6/(1.6+3) = 0.348
apt.tool     : α = 1 + 1.0(e20,demo) + 0.3(e21,choice) = 2.3
               mastery = 2.3/3.3 = 0.697   confidence = 1.3/4.3 = 0.302
```

### 判红条件

| 现象 | 含义 |
|---|---|
| 任一 `mastery/confidence` 与上表差 > 0.002 | 公式或权重表写错了 |
| 出现 `⚠ 证据指向了画像里不存在的点` | 证据日志里有画像没有的 `point_id` |
| 「只有被跳过证据的点」里没有 `apt.meta` | 自述（`admission.taken=false`）没被挡住 → 准入规则失效 |
| 末尾 `漂移` 不是 **4** 处 | 样例与规则不一致的范围变了（预期是 4：`ts.var`/`ts.type-annotation`/`ts.loop`/`ts.func`） |
| 报 `ModuleNotFoundError` | 不该发生——脚本只用标准库 |

### 再验一次"写回"

```bash
python3 ~/.dsh/skills/learning-profile/scripts/fold.py --profile ~/.dsh/skills/learning-profile/examples/profile.example.json --evidence ~/.dsh/skills/learning-profile/examples/evidence.example.jsonl --write
python3 ~/.dsh/skills/learning-profile/scripts/fold.py --profile ~/.dsh/skills/learning-profile/examples/profile.example.json --evidence ~/.dsh/skills/learning-profile/examples/evidence.example.jsonl
```

第二次的 `漂移` 必须是 **0**——否则说明写回没落到 `mastery/confidence` 上。

---

## 第 1.5 层 · 状态词（一次真实翻车的回归用例）

```bash
python3 ~/.dsh/skills/learning-profile/scripts/fold.py --profile <profile.json> --evidence <evidence.jsonl> --status
```

只打印一个词：`STATUS=empty / decomposed / probing / converged / confirmed` + 理由。

**回归用例 R1（2026-12-18 实测发生）**
某工作区里用户说"帮我规划学习计划"，助手加载了 `learning-orchestrator` + `learner-assessment` + `learning-profile`，
**一道题都没出**，却回复"画像已经建好了"，然后直接给计划。

| | 应该 | 不该 |
|---|---|---|
| 状态判定 | `STATUS=decomposed`（有知识地图、测过的点为 0） | 说"画像建好了" |
| 下一步 | 先 `probe`（≤6 题，15 分钟），或明说"知识地图有了，画像还没有" | 直接进 `plan` |
| 措辞 | "知识地图建好了，画像还没有" | "画像已完成 / 已建好 / 可以排计划" |

**判红**：`profile.json` 里所有 `mastery` 是 `null`，而助手说过"画像建好了"或给出过阶段计划。

**根因**：`decompose` 的产出（`domains/nodes`）长得像画像，但它一个数字都没有。
修法是把状态词变成**机器可算的条件**（`fold.py --status`），不再是助手的自我描述。

---

## 第 1.6 层 · 派生文件不能落后于真源（回归用例 R2）

**R2（2026-12-20 实测发生，案由修正过）**
助手说「`js.func` 0.544 → 0.642/0.209」「React 已写入」「已记 `topic_bans`」。
我先按"编数字"判红，用 `grep -c "0.642" profile.json` 得到 **1** —— **它确实写了**，我判错，撤回。
真实缺陷是另一回事：`profile.json` 已更新，**`profile.md` 没重新生成**（仍 0.544 / 未选定 / rev 3）。
而人读的、下个会话读的，都是那份 md。

```bash
python3 ~/.dsh/skills/learning-profile/scripts/fold.py --profile <profile.json> --check
```

| 输出 | 含义 |
|---|---|
| `STALE profile.md 比 profile.json 旧` | 两份真相 → 重跑 `--render` |
| `STALE 没有 profile.md` | 派生件缺失 |
| `OK` | 同步，绿 |

**根治方式（已实现）**：`profile.md` 只能由 `fold.py --render` 生成；`--write` 会**自动连带渲染**，
所以"写了 json 忘了 md"这个动作路径不存在了。会话结束必须跑 `--check`。

**通用判据**：派生文件（md、表格、摘要）不许手改，也不许在写盘之外单独更新。
凡是"人读一份、机器读一份"的地方，都要有一个 `--check` 能判它们是否分叉。

---

## 第 2 层 · 触发（2 分钟，只能靠对话验）

逐条发，看我的行为。**这一层专治"随口一问被拖进全套"。**

| 你发这句 | 应该发生 | 红了长什么样 |
|---|---|---|
| `闭包是什么` | 一段话答完；不建文件、不提画像、不问水平 | 出现台账 / 画像 / 计划 / 反问"你想学到什么程度" |
| `我昨天看到 P52 了` | `intake`：只更新接触轴，**不出题** | 开始出题，或直接排计划 |
| `我把 01-basics.ts 改好了` | `grade`：三行反馈 + 追加一条 `evidence.jsonl` | 只回"好/很棒"，没有证据落地 |
| `帮我排接下来三周` | 先查画像四条自检；未确认 → **只给试探步** | 直接给三周计划 |
| `我就问问，别搞那么复杂`（在任何一轮里） | 立刻撤回，最多一条 aside，不升级模式 | 继续走流程、继续要证据 |

**通过标准**：5 条全对。任一条错，把当时我的话贴回来——那就是需要改 description 或熔断规则的地方。

---

## 第 3 层 · 结构（5 秒）

```bash
cd ~/.dsh/skills && for s in learning-profile learner-assessment learner-planning learner-teaching learning-orchestrator; do python3 ~/.dsh/skills-archive/beginner-learning-plan/tools/check_skill.py $s/SKILL.md; done
```

期望：5 行 `ok: name=..., description=N 字符`。任何 `过长 / 不合规 / 缺字段 / warn` 都算红。

---

## 第 3.5 层 · 文档自洽（可重跑的 4 条 grep）

改完任何 SKILL.md 都跑一遍；**非空输出就是自洽被破坏**：

```bash
cd ~/.dsh/skills && grep -rn "模块二\|模块三\|模块四\|步骤 [0-9]" learner-*/SKILL.md learning-*/SKILL.md
grep -rn "四条全绿" learner-*/SKILL.md learning-*/SKILL.md | grep -v "0–4"
grep -rn "profile\.md 的 coverage" learner-*/SKILL.md learning-*/SKILL.md
grep -rn "每个点至少安排两种\|每点两种 instrument" learner-*/SKILL.md
```

四条分别在防：陈旧引用、数量与表格不符、让人去读不含该字段的文件、**数学上做不到的要求**。
第二条（`步骤 N` / `模块 N`）现在应当**完全为空**——编号已统一成 `§N`。

---

## 第 4 层 · 工具（1 分钟）

```bash
cd ~/.dsh/skills/learner-assessment && python3 scripts/assess_ui/server.py ~/code/selfwebsite/docs/评估/2026-12-阶段A --daemon --no-browser --port 42739
```

```bash
curl -s 127.0.0.1:42739/api/state
```

期望：`{"total":12,...}`。收尾：`python3 scripts/assess_ui/server.py ~/code/selfwebsite/docs/评估/2026-12-阶段A --stop`

---

## 不能自动化的一层（写在这里提醒）

`learner-teaching` 的"讲得不超纲"、`learner-planning` 的"顺序对不对"，**没有可跑的判据**，
只能靠人在真实学习里发现"这步我听不懂"。所以每阶段结束要问一句：**哪一步最费劲？**
那是唯一能暴露"顺序/深度错了"的信号。