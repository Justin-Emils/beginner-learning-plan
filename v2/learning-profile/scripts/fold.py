#!/usr/bin/env python3
"""把 evidence.jsonl 折叠进 profile.json（Beta 后验），并生成两份派生文件。只用标准库。

用法：
    fold.py --profile P [--evidence E]              # 只打印台账 + 状态
    fold.py --profile P [--evidence E] --status     # 只打印状态词
    fold.py --profile P [--evidence E] --write      # 写回 json，并自动重生成 md
    fold.py --profile P --render                    # 只重生成 md（人话版 + 明细版）
    fold.py --profile P --check                     # 只查 md 是否落后于 json

产出三个文件（同一个目录）：
    profile.json        机器真源
    profile.md          人话版（给学习者看：三句话 + 凭据 + 要他确认的三条）
    profile.detail.md   台账版（数字、权重、证据编号）

规则（与 SKILL.md §3/§5 一一对应）：
    α 起点 1，β 起点 1；pass/partial → α += w；fail/idk → β += w
    mastery = α/(α+β)      confidence = n_eff/(n_eff+3)      n_eff = Σw
    state = solid(mastery≥0.75 且 conf≥0.6) / learning(≥0.35) / exposed / unknown
只折叠 admission.taken == True 的行；pending(null) 与 rejected(false) 一律跳过。
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

ALPHA0 = 1.0
BETA0 = 1.0
K = 3.0


def state_of(mastery: float | None, conf: float) -> str:
    if mastery is None:
        return "unknown"
    if mastery >= 0.75 and conf >= 0.6:
        return "solid"
    if mastery >= 0.35:
        return "learning"
    return "exposed"


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}:{i} 不是合法 JSON：{exc}")
    return rows


def fold(rows: list[dict]) -> dict[str, dict]:
    buckets: dict[str, dict] = defaultdict(
        lambda: {"a": ALPHA0, "b": BETA0, "n": 0.0, "ids": [], "instruments": set()}
    )
    skipped_only: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        pid = r.get("point_id")
        admission = r.get("admission") or {}
        taken = admission.get("taken")
        if not pid:
            continue
        if taken is not True:
            skipped_only[pid].append(f"{r.get('id')}:{'pending' if taken is None else 'rejected'}")
            continue
        weight = float(r.get("weight") or 0)
        result = r.get("result")
        if weight <= 0:
            skipped_only[pid].append(f"{r.get('id')}:w=0")
            continue
        if result in ("pass", "partial"):
            buckets[pid]["a"] += weight
        elif result in ("fail", "idk"):
            buckets[pid]["b"] += weight
        else:
            skipped_only[pid].append(f"{r.get('id')}:result={result}")
            continue
        buckets[pid]["n"] += weight
        buckets[pid]["ids"].append(r.get("id"))
        if r.get("instrument"):
            buckets[pid]["instruments"].add(r["instrument"])

    out: dict[str, dict] = {}
    for pid, b in buckets.items():
        if b["n"] <= 0:
            continue
        a, beta, n = b["a"], b["b"], b["n"]
        mastery = a / (a + beta)
        conf = n / (n + K)
        out[pid] = {
            "alpha": round(a, 3),
            "beta": round(beta, 3),
            "n_eff": round(n, 3),
            "mastery": round(mastery, 3),
            "confidence": round(conf, 3),
            "state": state_of(mastery, conf),
            "evidence": b["ids"],
            "instruments": sorted(b["instruments"]),
        }
    if skipped_only:
        out["__skipped__"] = {pid: lines for pid, lines in skipped_only.items()}
    return out


def iter_points(profile: dict):
    for domain in profile.get("domains", []):
        for node in domain.get("nodes", []):
            yield "node", node
    for apt in profile.get("aptitudes", []):
        yield "aptitude", apt


def status_of(profile: dict, computed: dict[str, dict]) -> tuple[str, list[str]]:
    """画像状态机的唯一判定处。返回 (状态词, 理由)。词表见 SKILL.md §7.5。"""
    conv = profile.get("convergence") or {}
    if conv.get("confirmed_by"):
        return "confirmed", [f"confirmed_by={conv['confirmed_by']}"]

    points = list(iter_points(profile))
    if not points:
        return "empty", ["没有 domains/nodes"]

    measured = [p.get("id") for _, p in points if computed.get(p.get("id"))]
    if not measured:
        return "decomposed", ["测过的点为 0：只有知识地图，没有任何数字"]

    why: list[str] = []
    unresolved = conv.get("unresolved") or []
    contradictions = conv.get("contradictions") or []
    thin = [pid for pid in measured if len(computed[pid].get("instruments", [])) < 2]
    untested = [p.get("id") for _, p in points if not computed.get(p.get("id"))]
    if unresolved:
        why.append(f"unresolved={len(unresolved)}")
    if contradictions:
        why.append(f"contradictions={len(contradictions)}")
    if thin:
        why.append(f"单手段证据={len(thin)}（{', '.join(thin[:4])}）")
    if untested:
        why.append(f"未测点={len(untested)}（{', '.join(untested[:4])}）")
    if why:
        return "probing", why
    return "converged", [f"{len(measured)} 个点均有 ≥2 手段证据，且无未解决项"]


def report(profile: dict, computed: dict[str, dict]) -> int:
    print(f"{'point':<24}{'n_eff':>7}{'α':>7}{'β':>7}{'mastery':>9}{'conf':>7}  {'state':<9} 旧值")
    drift = 0
    seen = set()
    for _, point in iter_points(profile):
        pid = point.get("id")
        seen.add(pid)
        new = computed.get(pid)
        old_m, old_c = point.get("mastery"), point.get("confidence")
        if not new:
            print(f"{pid:<24}{'—':>7}{'—':>7}{'—':>7}{'—':>9}{'—':>7}  {'untested':<9} {old_m}/{old_c}")
            continue
        flag = ""
        if old_m is not None and (abs(old_m - new["mastery"]) > 0.02 or abs((old_c or 0) - new["confidence"]) > 0.02):
            flag = " ← 漂移"
            drift += 1
        print(f"{pid:<24}{new['n_eff']:>7}{new['alpha']:>7}{new['beta']:>7}"
              f"{new['mastery']:>9}{new['confidence']:>7}  {new['state']:<9} {old_m}/{old_c}{flag}")
    for pid in sorted(set(computed) - seen - {"__skipped__"}):
        print(f"{pid:<24}  ⚠ 证据指向了画像里不存在的点：{computed[pid]['evidence']}")
    skipped = computed.get("__skipped__") or {}
    if skipped:
        print("\n只有被跳过证据的点（仍未测）：")
        for pid, lines in sorted(skipped.items()):
            print(f"  {pid}: {', '.join(lines)}")
    print(f"\n漂移 {drift} 处{'（样例数字是手写的，属预期）' if drift else ''}")
    return drift


def apply(profile_path: Path, profile: dict, computed: dict[str, dict]) -> None:
    touched = 0
    for _, point in iter_points(profile):
        new = computed.get(point.get("id"))
        if not new:
            continue
        point["mastery"] = new["mastery"]
        point["confidence"] = new["confidence"]
        point["state"] = new["state"]
        point["evidence"] = new["evidence"]
        point["instruments"] = new["instruments"]
        point["coverage"] = "measured"
        touched += 1
    meta = profile.setdefault("meta", {})
    meta["updated_by"] = "assessment"
    meta["revision"] = int(meta.get("revision") or 0) + 1
    meta["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    profile_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已写回 {touched} 个点 → {profile_path}")


def _names(profile: dict) -> dict[str, dict]:
    return {p.get("id"): p for _, p in iter_points(profile)}


def render_human(profile: dict, computed: dict[str, dict], status: str, why: list[str]) -> str:
    """人话版：只写他能判断的（事实 / 行为 / 结论 / 一条抽查）。无 α/β、无未学点清单。"""
    goal = profile.get("goal") or {}
    conv = profile.get("convergence") or {}
    facts = profile.get("facts") or {}
    names = _names(profile)
    tested = [(pid, v) for pid, v in computed.items() if pid != "__skipped__"]
    tested.sort(key=lambda kv: kv[1]["mastery"], reverse=True)

    def cn(pid: str) -> str:
        return names.get(pid, {}).get("name") or pid

    L: list[str] = []
    add = L.append
    add("# 你现在的位置\n")
    add("> 这份是**给你看的**，只写你能判断的话。数字、权重、证据编号在 `profile.detail.md`。\n")
    add(f"目标：{goal.get('statement', '—')}（想达到：{goal.get('target_level', '—')} 档）\n")

    add("## 三句话\n")
    good = [pid for pid, v in tested if v["mastery"] >= 0.6][:3]
    weak = [pid for pid, v in tested if v["mastery"] < 0.5][:3]
    add(f"- **你会的**：{'、'.join(cn(p) for p in good) if good else '（还看不出稳定的强项）'}")
    add(f"- **你卡住的**：{'、'.join(cn(p) for p in weak) if weak else '（暂无明确卡点）'}")
    untested = [p.get("id") for _, p in iter_points(profile) if not computed.get(p.get("id"))]
    tail = f"，比如{'、'.join(cn(p) for p in untested[:3])}" if untested else ""
    add(f"- **还没测过的**：{len(untested)} 个知识点。**这不是「你不会」，只是还没问过你**{tail}。\n")

    add("## 每条结论的凭据（一句话）\n")
    if tested:
        for pid, _ in tested[:8]:
            note = (names.get(pid, {}).get("note") or "").strip()
            add(f"- {cn(pid)}：{note or '有证据，但这句判读还没写'}")
    else:
        add("- （无）")

    add("\n## 现在能给你什么\n")
    if status in ("empty", "decomposed") or not tested:
        add("- 只给**试探步**（≤20 分钟一个动作）：还没有任何测试结果，排计划等于猜。")
    elif status == "probing":
        add(f"- 只给**试探步**：{conv.get('coverage_ratio', '—')} 有证据，"
            f"{len(conv.get('unresolved') or [])} 条单手段、{len(conv.get('contradictions') or [])} 条互相矛盾。")
    elif status == "converged":
        add("- 证据够了，**等你点头**就能排阶段计划。")
    else:
        add("- 画像已确认，可以直接排阶段计划。")

    add("\n## 我需要你确认的（就三条）\n")
    env = "；".join(facts.get("env") or []) or "（环境还没记）"
    style = "；".join(facts.get("workstyle") or [])
    add(f"1. **事实**：{env}" + (f"；学习方式：{style}" if style else ""))
    verdict = "；".join(
        f"{cn(p)}（{(names.get(p, {}).get('note') or '').strip()[:28]}）" for p, _ in tested[:2]
    )
    add(f"2. **结论**：{verdict or '（还没有结论可核）'}")
    add("3. **抽查**：随便挑一条核对（编号在 `profile.detail.md`）——对不上就说，那一格我改。")
    add("\n> 没测过的点不用你判断；数字也不用你背书。\n")
    add("---\n*由 `scripts/fold.py --render` 生成。要改内容改 `profile.json` 后重跑，别手改这份。*")
    return "\n".join(L)


def render_detail(profile: dict, computed: dict[str, dict], status: str, why: list[str]) -> str:
    """台账版：给要核数字的人或下个会话说。"""
    goal = profile.get("goal") or {}
    conv = profile.get("convergence") or {}
    meta = profile.get("meta") or {}
    facts = profile.get("facts") or {}
    names = _names(profile)
    L: list[str] = []
    add = L.append

    add("# 学习画像 · 台账（明细）\n")
    add("> 由 `profile.json` 自动生成，**不要手改**。人话版是同目录 `profile.md`。\n")
    add(f"- 目标：{goal.get('statement', '—')} ｜ 档位：{goal.get('target_level', '—')}")
    add(f"- 状态：**`{status}`** —— {('；'.join(why) if why else '—')}")
    add(f"- 更新：{meta.get('updated_at', '—')} · by {meta.get('updated_by', '—')} · rev {meta.get('revision', '?')}")
    conf = conv.get("confirmed_by")
    add(f"- 已确认：`{conf}`" + ("\n" if conf else " → **不许排阶段计划**，只给试探步\n"))

    measured = [(pid, v) for pid, v in computed.items() if pid != "__skipped__"]
    add(f"\n## 已测（{len(measured)} 点，带数字）\n")
    if measured:
        add("| 点 | 名称 | 手段 | mastery | conf | state | 证据 |")
        add("|---|---|---|---|---|---|---|")
        for pid, v in sorted(measured, key=lambda kv: kv[1]["mastery"], reverse=True):
            add(f"| `{pid}` | {names.get(pid, {}).get('name', '')} | {'+'.join(v['instruments'])} | "
                f"{v['mastery']:.3f} | {v['confidence']:.3f} | {v['state']} | {', '.join(v['evidence'])} |")
    else:
        add("（无：一个点都还没测）")

    untested = [p.get("id") for _, p in iter_points(profile) if not computed.get(p.get("id"))]
    inferred = [p.get("id") for _, p in iter_points(profile) if p.get("coverage") == "inferred"]
    add("\n## 未测 / 推断（不得作为计划依据）\n")
    add(f"- `inferred`：{' · '.join(inferred) if inferred else '无'}")
    add(f"- `untested`：{' · '.join(untested) if untested else '无'}")

    add("\n## 覆盖 / 清零 / 互证\n")
    add(f"- `coverage_ratio`：**{conv.get('coverage_ratio', '—')}**")
    add(f"- `unresolved`：{len(conv.get('unresolved') or [])} 条"
        + (f"（{'；'.join(conv['unresolved'])}）" if conv.get("unresolved") else ""))
    add(f"- `contradictions`：{len(conv.get('contradictions') or [])} 条"
        + (f"（{'；'.join(conv['contradictions'])}）" if conv.get("contradictions") else ""))
    skipped = computed.get("__skipped__") or {}
    if skipped:
        add(f"- 被拒/待判证据：{'；'.join(f'{k}={v}' for k, v in sorted(skipped.items()))}")

    add("\n## 事实\n")
    for key, label in (("env", "环境"), ("workstyle", "学习方式"), ("known_analogies", "可当支点的经验"),
                       ("topic_bans", "禁止再讲的支点"), ("framework_choice", "路线决定")):
        value = facts.get(key)
        if value:
            add(f"- {label}：{value if isinstance(value, str) else '；'.join(map(str, value))}")
    add("\n---\n*由 `scripts/fold.py --render` 生成；人话版是同目录 `profile.md`。*")
    return "\n".join(L)


def render_all(profile_path: Path, profile: dict, computed: dict[str, dict],
               status: str, why: list[str]) -> None:
    human = profile_path.with_name("profile.md")
    detail = profile_path.with_name("profile.detail.md")
    human.write_text(render_human(profile, computed, status, why), encoding="utf-8")
    detail.write_text(render_detail(profile, computed, status, why), encoding="utf-8")
    print(f"已渲染 {human} + {detail}")


def check_stale(profile_path: Path) -> bool:
    stale = False
    for name in ("profile.md", "profile.detail.md"):
        target = profile_path.with_name(name)
        if not target.exists():
            print(f"STALE 缺少 {name}")
            stale = True
        elif target.stat().st_mtime < profile_path.stat().st_mtime:
            print(f"STALE {name} 比 profile.json 旧 → 两份真相，重跑 --render")
            stale = True
    if not stale:
        print("OK 两份派生文件都不比 profile.json 旧")
    return stale


def main() -> int:
    ap = argparse.ArgumentParser(description="折叠证据到画像（Beta 后验）+ 渲染派生文件")
    ap.add_argument("--profile", required=True)
    ap.add_argument("--evidence", help="evidence.jsonl；只看状态/渲染时可以省略")
    ap.add_argument("--write", action="store_true", help="写回 profile.json（会自动连带渲染）")
    ap.add_argument("--render", action="store_true", help="只重生成 profile.md + profile.detail.md")
    ap.add_argument("--check", action="store_true", help="只检查派生文件是否落后")
    ap.add_argument("--status", action="store_true", help="只输出状态词")
    args = ap.parse_args()

    profile_path = Path(args.profile).expanduser()
    if args.check:
        return 3 if check_stale(profile_path) else 0

    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    rows = read_jsonl(Path(args.evidence).expanduser()) if args.evidence else []
    computed = fold(rows)
    status, why = status_of(profile, computed)

    if args.status:
        print(f"STATUS={status}")
        for line in why:
            print(f"  - {line}")
        return 0

    if not args.write and not args.render:
        report(profile, computed)
        print(f"\nSTATUS={status}")
        for line in why:
            print(f"  - {line}")
        return 0

    if args.write:
        apply(profile_path, profile, computed)
    render_all(profile_path, profile, computed, status, why)
    print(f"\nSTATUS={status}")
    for line in why:
        print(f"  - {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())