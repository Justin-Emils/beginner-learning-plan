#!/usr/bin/env python3
"""
beginner-learning-plan · Assessment Surface (摸底卷本地答题页)

Serves a one-question-per-screen quiz page on 127.0.0.1 and writes the learner's
answers to ``answers.json`` inside the assessment pack, so the agent reads a file
instead of asking the learner to retype everything into chat.

Pack layout (the agent authors ``questions.json``; the server writes the rest)::

    <pack_dir>/
      questions.json     # authored: meta + questions (see docs/assess_ui.md)
      answers.json       # written:  {"version":1,"submitted_at":"...","answers":[...]}
      receipt.json       # written:  {"status":"ok","answered":N,"total":M,...}
      .assess_ui.lock    # runtime: {"pid":..,"port":..,"started_at":..}
      .assess_ui.log     # runtime: request log

Usage::

    python3 scripts/assess_ui/server.py <pack_dir> --daemon          # start + open browser
    python3 scripts/assess_ui/server.py <pack_dir> --wait-only       # block until submitted
    python3 scripts/assess_ui/server.py <pack_dir> --stop            # stop the daemon
    python3 scripts/assess_ui/server.py <pack_dir>                   # foreground serve

Exit codes: 0 submitted · 2 timeout · 3 bad pack · 4 port/lock problem

Dependencies: flask>=3.0 (falls back to the chat/paper route when missing).
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

try:
    from flask import Flask, jsonify, request, send_from_directory
except ImportError:  # pragma: no cover - environment guard
    sys.exit("flask 未安装：请走对话/纸质卷路线（SKILL.md §2.6 载体 2）")

SERVICE = "assess_ui"
HOST = "127.0.0.1"
IDK = "__idk__"
VALID_CONFIDENCE = {"sure", "guess"}
VALID_KINDS = {"choice", "multi", "short", "code", "restate", "scale"}
ALLOW_HOSTS: set[str] = set()   # --allow-host 填的额外允许域名（走了反代/隧道时用）

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"


# ---------------------------------------------------------------- pack helpers


class PackError(Exception):
    pass


def read_pack(pack: Path) -> dict:
    path = pack / "questions.json"
    if not path.exists():
        raise PackError(f"找不到 {path}（先按 docs/assess_ui.md 生成题目）")
    data = json.loads(path.read_text(encoding="utf-8"))
    questions = data.get("questions") or []
    if not questions:
        raise PackError("questions.json 里没有 questions")
    seen: set[str] = set()
    for i, q in enumerate(questions, 1):
        qid = q.get("id") or f"Q{i}"
        if qid in seen:
            raise PackError(f"题号重复：{qid}")
        seen.add(qid)
        kind = q.get("kind")
        if kind not in VALID_KINDS:
            raise PackError(f"{qid}: kind 必须是 {sorted(VALID_KINDS)}")
        if not q.get("prompt"):
            raise PackError(f"{qid}: 缺 prompt")
        if kind in {"choice", "multi"} and not q.get("options"):
            raise PackError(f"{qid}: {kind} 必须给 options")
        if not q.get("dim"):
            raise PackError(f"{qid}: 缺 dim（画像维度）")
        q["id"] = qid
        q.setdefault("required", True)
    data["questions"] = questions
    return data


def answers_path(pack: Path) -> Path:
    return pack / "answers.json"


def submitted_at(pack: Path):
    path = answers_path(pack)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("submitted_at")
    except (json.JSONDecodeError, OSError):
        return None


def validate_answers(pack_data: dict, payload: dict) -> list[dict]:
    by_id = {q["id"]: q for q in pack_data["questions"]}
    got: dict[str, dict] = {}
    for item in payload.get("answers") or []:
        qid = item.get("id")
        if qid not in by_id:
            raise PackError(f"未知题号：{qid}")
        got[qid] = item

    missing = [qid for qid, q in by_id.items() if q.get("required") and qid not in got]
    if missing:
        raise PackError("还有必答题没答：" + "、".join(missing))

    cleaned = []
    for qid, item in got.items():
        q = by_id[qid]
        value = item.get("value")
        if isinstance(value, list):
            value = [str(v) for v in value]
        elif value is not None:
            value = str(value)
        if value in (None, "", []):
            raise PackError(f"{qid}: 空白不算答案——不会就选「不会 / 没接触」")
        if value != IDK and q["kind"] == "choice" and value not in q["options"]:
            raise PackError(f"{qid}: 选项不存在 {value!r}")
        if value != IDK and q["kind"] == "multi":
            bad = [v for v in value if v not in q["options"]]
            if bad:
                raise PackError(f"{qid}: 选项不存在 {bad}")
        confidence = str(item.get("confidence") or "sure")
        if q.get("confidence") and confidence not in VALID_CONFIDENCE:
            confidence = "sure"
        cleaned.append(
            {
                "id": qid,
                "dim": q["dim"],
                "point": q.get("point", ""),
                "kind": q["kind"],
                "value": value,
                "confidence": confidence,
                "idk": value == IDK,
                "seconds": item.get("seconds"),
            }
        )
    return cleaned


def write_json_atomic(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- flask app


def create_app(pack: Path) -> Flask:
    app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024

    LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
    token = secrets.token_urlsafe(18)   # 页面启动时自取；POST 必须带它，Origin 不参与判断

    @app.before_request
    def local_only():
        # Host：本地别名，或显式允许的代理域名（--allow-host）
        host = (request.host or "").split(":")[0]
        if host not in LOCAL_HOSTS and host not in ALLOW_HOSTS:
            app.logger.warning("reject host=%r origin=%r", request.host, request.headers.get("Origin"))
            return jsonify(error=f"forbidden host: {request.host}"), 403
        # 写操作要 token：它只发给同源页面，跨站页面读不到（无 CORS），因此天然防 CSRF；
        # 走隧道/反代时 Origin 是公网域名，这里只记录、不据此拦截。
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if request.headers.get("X-Assess-Token") != token:
                app.logger.warning("reject token origin=%r host=%r", request.headers.get("Origin"), request.host)
                return jsonify(error="token 不对（页面要重新加载一次）"), 403

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/api/health")
    def health():
        return jsonify(status="ok", service=SERVICE, pid=os.getpid())

    @app.get("/api/questions")
    def questions():
        try:
            data = read_pack(pack)
        except PackError as exc:
            return jsonify(error=str(exc)), 500
        data["token"] = token
        return jsonify(data)

    @app.get("/api/state")
    def state():
        try:
            data = read_pack(pack)
        except PackError as exc:
            return jsonify(error=str(exc)), 500
        saved = {}
        if answers_path(pack).exists():
            try:
                saved = {
                    a["id"]: a for a in json.loads(answers_path(pack).read_text(encoding="utf-8"))["answers"]
                }
            except (json.JSONDecodeError, KeyError, OSError):
                saved = {}
        return jsonify(
            total=len(data["questions"]),
            answered=len(saved),
            submitted=bool(submitted_at(pack)),
            submitted_at=submitted_at(pack),
            saved=saved,
        )

    @app.post("/api/answers")
    def submit():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="要 JSON"), 400
        try:
            data = read_pack(pack)
            cleaned = validate_answers(data, payload)
        except PackError as exc:
            return jsonify(error=str(exc)), 400
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        write_json_atomic(
            answers_path(pack),
            {
                "version": 1,
                "pack": data.get("meta", {}).get("title", pack.name),
                "submitted_at": stamp,
                "answers": cleaned,
            },
        )
        write_json_atomic(
            pack / "receipt.json",
            {"status": "ok", "answered": len(cleaned), "total": len(data["questions"]), "submitted_at": stamp},
        )
        app.logger.info("submitted %s answers", len(cleaned))
        return jsonify(status="ok", answers=len(cleaned), path=str(answers_path(pack)))

    return app


# ---------------------------------------------------------------- daemon plumbing


def lock_path(pack: Path) -> Path:
    return pack / ".assess_ui.lock"


def read_lock(pack: Path) -> dict | None:
    path = lock_path(pack)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def free_port(preferred: int = 0) -> int:
    """优先用指定端口（保住隧道映射与 localStorage 的同源身份），探测时允许 TIME_WAIT 复用。"""
    if preferred:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((HOST, preferred))
                return preferred
            except OSError:
                pass
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def start_daemon(pack: Path, port: int, open_browser: bool, idle_timeout: int) -> dict:
    existing = read_lock(pack)
    if existing and pid_alive(int(existing.get("pid", 0))) and not existing.get("stopped"):
        return existing
    port = free_port(port)
    log = open(pack / ".assess_ui.log", "ab")
    extra: list[str] = []
    for host in sorted(ALLOW_HOSTS):
        extra += ["--allow-host", host]
    proc = subprocess.Popen(
        [sys.executable, str(Path(__file__)), str(pack), "--serve", "--port", str(port),
         "--idle-timeout", str(idle_timeout), *extra],
        stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        start_new_session=True, close_fds=True,
    )
    lock = {"pid": proc.pid, "port": port, "started_at": time.time(), "url": f"http://{HOST}:{port}/"}
    write_json_atomic(lock_path(pack), lock)
    for _ in range(60):
        try:
            with urllib.request.urlopen(f"http://{HOST}:{port}/api/health", timeout=0.3) as resp:
                if resp.status == 200:
                    break
        except Exception:
            time.sleep(0.1)
    else:
        raise SystemExit(f"页面没起来，看日志：{pack / '.assess_ui.log'}")
    if open_browser:
        try:
            webbrowser.open(lock["url"])
        except Exception:
            pass
    return lock


def stop_daemon(pack: Path) -> bool:
    lock = read_lock(pack)
    if not lock:
        return False
    pid = int(lock.get("pid", 0))
    if pid and pid_alive(pid):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    lock_path(pack).unlink(missing_ok=True)
    return True


def wait_only(pack: Path, timeout: float) -> int:
    lock = read_lock(pack)
    started = float(lock.get("started_at", 0)) if lock else 0.0
    deadline = time.time() + timeout
    while time.time() < deadline:
        stamp = submitted_at(pack)
        if stamp:
            mtime = answers_path(pack).stat().st_mtime
            if mtime >= started:
                print(f"READY {answers_path(pack)}")
                return 0
        time.sleep(0.4)
    print("TIMEOUT 还没有提交（可以让学习者先做别的，或改走对话路线）", file=sys.stderr)
    return 2


# ---------------------------------------------------------------- entrypoint


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="beginner-learning-plan 摸底卷答题页")
    ap.add_argument("pack", help="题目目录（含 questions.json）")
    ap.add_argument("--serve", action="store_true", help="前台起服务（daemon 内部用）")
    ap.add_argument("--daemon", action="store_true", help="后台起服务并打开浏览器")
    ap.add_argument("--wait-only", action="store_true", help="等答案落盘，不启服务")
    ap.add_argument("--stop", action="store_true", help="停掉后台服务")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--timeout", type=float, default=3600.0, help="--wait-only 的上限秒数")
    ap.add_argument("--idle-timeout", type=int, default=7200, help="服务空闲自动退出秒数")
    ap.add_argument("--allow-host", action="append", default=[],
                    help="额外允许的 Host 主机名（反代/隧道把 Host 透传过来时用；可重复）")
    args = ap.parse_args(argv)

    ALLOW_HOSTS.update(h.strip() for h in args.allow_host if h.strip())
    pack = Path(args.pack).expanduser().resolve()
    pack.mkdir(parents=True, exist_ok=True)

    if args.stop:
        print("stopped" if stop_daemon(pack) else "没有在跑")
        return 0
    if args.wait_only:
        return wait_only(pack, args.timeout)

    try:
        data = read_pack(pack)
    except PackError as exc:
        print(f"题库有问题：{exc}", file=sys.stderr)
        return 3

    if args.daemon:
        lock = start_daemon(pack, args.port, not args.no_browser, args.idle_timeout)
        print(f"URL {lock['url']}")
        print(f"题目 {len(data['questions'])} 道 · 答案将写入 {answers_path(pack)}")
        return 0

    port = free_port(args.port)
    app = create_app(pack)
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://{HOST}:{port}/")).start()
    print(f"serving http://{HOST}:{port}/  (Ctrl-C 结束)")
    app.run(host=HOST, port=port, debug=False, use_reloader=False, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())