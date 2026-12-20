# Assess UI — 摸底卷的本地答题页

> 给 `SKILL.md` §2.6 提供"载体 1"。目的只有一个：**让学习者的答案落到文件里**，
> 而不是让他把十道题的答案复述回对话——复述必丢信息，而且没人愿意干。

- 服务代码：`scripts/assess_ui/server.py`（Flask，仅监听 `127.0.0.1`）
- 前端：`scripts/assess_ui/static/{index.html,app.js,style.css}`（一屏一题）
- 依赖：`flask>=3.0`。没有 flask 就走 §2.6 载体 2（纸质卷），**不要因此卡住评估**

## 1. 目录契约

题目目录（下称 pack）由助手创建，通常放在项目的 `assessment/` 下：

```text
assessment/
  questions.json     # 助手写
  answers.json       # 页面提交后写
  receipt.json       # 页面提交后写
  .assess_ui.lock    # 运行时：pid / port / started_at
  .assess_ui.log     # 运行时：请求日志
```

### 1.1 `questions.json`（助手写）

```json
{
  "meta": { "title": "阶段 A 摸底", "subtitle": "9 题 · 25 分钟 · 不会就点不会" },
  "questions": [
    {
      "id": "Q1",
      "dim": "术语",
      "point": "闭包",
      "kind": "choice",
      "prompt": "闭包是什么？",
      "hint": "选最接近的一个，不用精确",
      "options": ["函数带着它定义时的变量环境", "一种循环写法", "一个 npm 包"],
      "required": true
    }
  ]
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 唯一；报告与证据里用它引用（`依据: [Q3, Q7]`） |
| `dim` | 是 | 画像维度：术语 / 读码 / 工具 / 时序 / 元技能（或自定维度） |
| `point` | 建议 | 必答点名字，用于 §2.3 覆盖统计 |
| `kind` | 是 | `choice` / `multi` / `short` / `code` / `restate` / `scale` |
| `prompt` | 是 | 题面。**人话**，不带没定义的词 |
| `hint` | 否 | 一句"怎么答都行"的减压话 |
| `options` | choice/multi/scale 必填 | 2–5 个**具体**选项，不要"是/否/其他" |
| `required` | 否 | 默认 `true`；服务端会拦未答 |
| `confidence` | 否 | `true` 时前端显示"确定 / 猜的"，服务端记录 |
| `placeholder` | 否 | short/code/restate 的占位提示 |

### 1.2 `answers.json`（服务端写）

```json
{
  "version": 1,
  "pack": "阶段 A 摸底",
  "submitted_at": "2026-12-17T21:00:02+0800",
  "answers": [
    { "id": "Q1", "dim": "术语", "point": "闭包", "kind": "choice",
      "value": "__idk__", "confidence": "sure", "idk": true, "seconds": null }
  ]
}
```

- `value === "__idk__"` 表示"不会 / 没接触"——**这不是空白，是证据**，画像里记 C 档或"未接触"。
- `confidence === "guess"` 时，**答对也按不会处理**（沿用 §2.6 的校准规则）。
- 写盘是原子的（临时文件 + `os.replace`），不会出现半截 JSON。

### 1.3 服务端校验（会被拒的提交）

| 情况 | 返回 |
|---|---|
| 有 `required` 题没答 | 400 `还有必答题没答：Q2、Q3` |
| 答案为空串 / 空数组 | 400 `空白不算答案——不会就选「不会 / 没接触」` |
| 选项不在 `options` 里 | 400 `Q1: 选项不存在` |
| 题号不存在 / kind 非法 / 缺 prompt | 400 或 500（带具体原因） |

## 2. 命令

```bash
PK=assessment                                  # 题目目录

python3 scripts/assess_ui/server.py $PK --daemon          # 后台起服务 + 打开浏览器，打印 URL
python3 scripts/assess_ui/server.py $PK --wait-only       # 阻塞等答案落盘（默认 3600s，超时 exit 2）
python3 scripts/assess_ui/server.py $PK --stop            # 停掉后台服务
python3 scripts/assess_ui/server.py $PK                   # 前台起服务（调试用）
```

| 参数 | 作用 |
|---|---|
| `--port N` | 指定端口。**想保住浏览器草稿与隧道映射时必须固定端口**（`localStorage` 按 origin 隔离，端口一变草稿就没了） |
| `--allow-host H` | 额外允许的 Host（反代/隧道把公网域名透传过来时用；可重复） |
| `--no-browser` | 不起浏览器（远程/无桌面环境） |
| `--timeout S` | `--wait-only` 的上限 |
| `--idle-timeout S` | 服务空闲自动退出（默认 7200） |

退出码：`0` 已提交 / `2` 等待超时 / `3` 题库有问题 / `4` 端口或锁问题。

## 3. 助手的工作流（照着做）

```markdown
1. 写题目：把 §2.3 列出的必答点变成 ≤12 道题 → assessment/questions.json
   （题型只用五类；每题都能点「不会」；不含没定义过的词）
2. 起页面：python3 scripts/assess_ui/server.py assessment --daemon
3. 告诉学习者一句话：URL + "不会就点不会，别硬猜，25 分钟够了"
4. 等结果：python3 ... --wait-only  ← 作为后台任务跑，别阻塞对话
5. 读 assessment/answers.json，按 §2.4 回填：
   - 覆盖：每个必答点是否都有答案（idk 也算有）
   - 清零：confidence=guess 或答错的项 → 进「未验证清单」或再追一轮
   - 稳定：和上一轮比，哪些维度动了
6. 输出评估台账（题号 → 维度 → 档位）+ 收敛行 → 交给 Gate A
7. 收尾：--stop
```

**不要做的事**：不要在页面里塞"正确答案"给人看；不要用它做考试排名；
不要把 `answers.json` 之外的推断（比如"他选了 A 所以应该会 B"）当证据。

## 4. 失败回退（必须写清，否则评估会卡住）

| 失败 | 回退 |
|---|---|
| 没有 python / 没有 flask | 走 §2.6 载体 2：`assessment/questions.md` 纸质卷，写完贴回对话 |
| 没有浏览器 / 远程终端 | `--no-browser` 起服务，把 URL 通过隧道给用户；或直接走纸质卷 |
| 起不来 / 端口冲突 / 锁残留 | `--stop` 清锁重试；仍然不行就走纸质卷，**别把评估卡在工具上** |
| 提交报 `token 不对` | 服务重启过 → **刷新页面**（重新取 token）；草稿在 localStorage 里，不会丢 |
| 提交报 `forbidden host` | 走了反代/隧道 → 重启时加 `--allow-host <公网域名>` |
| 端口被迫换掉 | 前端草稿按 origin 隔离，换端口=换 origin=草稿丢。**固定 `--port`**，并在重启前等旧进程放掉端口 |
| 用户不想开页面 | 明确允许，走 A 访谈（轮数上限翻倍，并标注"估计而非测量"） |

## 5. 安全（v1.4.1 起改为 **Host 白名单 + token**，不再依赖 Origin）

- 只绑定 `127.0.0.1`，不监听 `0.0.0.0`。
- **Host 白名单**：`127.0.0.1` / `localhost` / `::1`，加上 `--allow-host` 给的反代域名；其余 403（DNS rebinding 防护）。
- **写操作 token**：`GET /api/questions` 会把一次性 token 交给页面，提交时前端带 `X-Assess-Token`。
  跨站页面读不到它（服务端不发 CORS 头），所以这就是 CSRF 防护本身。
- **`Origin` 只记录、不参与判断**。原因：走隧道/反代时 `Origin` 是公网域名而 `Host` 被改写成 `127.0.0.1`，
  按 Origin 拦截会把正常使用全挡住（v1.4.0 的实测翻车，见 `docs/iterations/004-*.md`）。
- 不联网、不外发任何答案；`answers.json` 只写进 pack 目录。
- 限流靠 `MAX_CONTENT_LENGTH`（2 MB）+ 空闲自动退出；不做多用户、不做登录——**它是量尺，不是系统**。

### 5.1 通过隧道 / 反向代理访问（实测踩过）

页面在 `https://<公网域名>:<port>` 打开、而服务只监听 `127.0.0.1` 时：

```bash
python3 scripts/assess_ui/server.py assessment --daemon --no-browser \
  --port 42739 --allow-host <公网域名>
```

要点三条：**固定 `--port`**（保住隧道映射与草稿）、**加 `--allow-host`**（Host 透传时不 403）、
**不要在 `--stop` 后立刻重启同一端口**（旧连接 TIME_WAIT 会让探测失败自动换端口；
`free_port` 已设 `SO_REUSEADDR`，但仍建议 `--stop` 后等 1 秒）。