# -*- coding: utf-8 -*-
"""FinMetric Agent 本地服务（仅标准库）：对话、运行历史、记忆链回放、配置管理。

仅监听 127.0.0.1，不对外网暴露。路由：
  GET  /                         前端页面
  GET  /api/config               读取配置（API Key 脱敏）
  POST /api/config               保存配置
  GET  /api/dirs?path=           浏览文件夹
  GET  /api/models               列出本地 Ollama 模型
  POST /api/chat                 同步执行一次 Agent 运行
  POST /api/chat/start           异步启动（返回 run_id，供前端轮询）
  GET  /api/runs                 运行历史列表
  GET  /api/runs/<id>            某次运行的完整链条（事件流/记忆/结果）
  GET  /api/runs/<id>/artifact   读取该次运行产生的文件（限制在 workspace / runs 内）
  GET  /api/health               健康检查
"""
import base64
import json
import mimetypes
import os
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

# 1x1 透明 PNG：供 /favicon.ico 与 /api/ping.png 用于快速探活（img onload 判定，不依赖 CORS/PNA）
_PING_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent.config import (PROVIDER_DEFAULTS, load_config, public_config,  # noqa: E402
                          resolve_api_key, save_config, ensure_workspace, ROOT as AGENT_ROOT)
from agent.trace import load_trace_events, read_json  # noqa: E402
from agent.utils import now_iso  # noqa: E402

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
RUNS_DIR = os.path.join(AGENT_ROOT, "runs")
ACTIVE_RUNS = {}
_LOCK = threading.Lock()


def _run_agent(question, **kw):
    """延迟导入编排器（pandas/statsmodels/linearmodels 等较重），让服务秒级就绪、页面快速打开。"""
    from agent.orchestrator import run_agent
    return run_agent(question, **kw)


def _new_run_id():
    from agent.orchestrator import new_run_id
    return new_run_id()


def _list_runs(limit=100):
    if not os.path.isdir(RUNS_DIR):
        return []
    items = []
    for name in os.listdir(RUNS_DIR):
        d = os.path.join(RUNS_DIR, name)
        if not os.path.isdir(d):
            continue
        info = read_json(os.path.join(d, "run.json"), {}) or {}
        if not info:
            continue
        v = info.get("verification") or {}
        items.append({
            "run_id": info.get("run_id", name),
            "question": (info.get("question") or "")[:160],
            "status": info.get("status", "unknown"),
            "started_at": info.get("started_at"),
            "duration_ms": info.get("duration_ms"),
            "provider": info.get("provider"),
            "model": info.get("model"),
            "verification_status": v.get("status"),
            "verification_score": v.get("score"),
            "tokens": (info.get("tokens") or {}).get("total_tokens", 0),
            "mtime": os.path.getmtime(d),
        })
    items.sort(key=lambda x: x.get("mtime", 0), reverse=True)
    return items[:limit]


def _run_detail(run_id):
    if not run_id or "/" in run_id or "\\" in run_id or ".." in run_id:
        return None
    d = os.path.join(RUNS_DIR, run_id)
    if not os.path.isdir(d):
        return None
    info = read_json(os.path.join(d, "run.json"), {}) or {}
    memory = read_json(os.path.join(d, "memory.json"), {}) or {}
    result = read_json(os.path.join(d, "result.json"), None)
    events = load_trace_events(d)
    out = {
        "ok": True, "run_id": run_id, "status": info.get("status", "unknown"),
        "info": info, "memory": memory, "events": events,
    }
    if result:
        result["events"] = events
        out.update({k: result.get(k) for k in ("answer", "key_results", "assumptions", "limitations",
                                               "verification", "reflection", "usage", "cost_estimate", "duration_ms")})
        out["result"] = result
    return out


def _resolve_artifact(run_id, rel):
    rel = (rel or "").replace("\\", "/").lstrip("/")
    candidates = [
        os.path.join(RUNS_DIR, run_id, rel),
        os.path.join(ensure_workspace(), rel),
        os.path.join(AGENT_ROOT, "workspace", rel),
    ]
    allowed = [os.path.realpath(RUNS_DIR), os.path.realpath(ensure_workspace()), os.path.realpath(AGENT_ROOT)]
    for c in candidates:
        rp = os.path.realpath(c)
        if os.path.isfile(rp) and any(rp == a or rp.startswith(a + os.sep) for a in allowed):
            return rp
    return None


def _list_dirs(path):
    if not path:
        drives = [f"{c}:\\" for c in "CDEFGH" if os.path.exists(f"{c}:\\")]
        return {"path": "", "parent": "", "dirs": drives}
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        path = os.path.dirname(path) or ROOT
    parent = os.path.dirname(path.rstrip("\\/")) or ""
    if parent == path:
        parent = ""
    try:
        dirs = sorted(d for d in os.listdir(path) if os.path.isdir(os.path.join(path, d)))
    except PermissionError:
        dirs = []
    return {"path": path, "parent": parent, "dirs": dirs}


def _write_run_error(run_id, question, error_text, workspace="", cfg=None):
    """工作线程在 run_agent 落盘前异常退出时的兜底：补齐 run.json / result.json，
    让前端看到真实错误信息而不是「run 不存在」。"""
    d = os.path.join(RUNS_DIR, run_id)
    os.makedirs(d, exist_ok=True)
    info = read_json(os.path.join(d, "run.json"), {}) or {}
    cfg = cfg or {}
    info.setdefault("run_id", run_id)
    info.setdefault("question", question)
    info.setdefault("workspace", workspace or "")
    info.setdefault("provider", cfg.get("provider"))
    info.setdefault("model", cfg.get("model"))
    info["status"] = "error"
    info["ended_at"] = now_iso()
    info["error"] = error_text
    try:
        with open(os.path.join(d, "run.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    verification = {"status": "fail", "score": 0,
                    "checks": [{"id": "E0", "name": "运行执行", "status": "fail", "detail": error_text}],
                    "errors": [{"id": "E0", "name": "运行执行", "detail": error_text}],
                    "warnings": [], "evidence": {}}
    result = {
        "ok": False, "run_id": run_id, "status": "error", "question": question,
        "answer": f"运行出错：{error_text}", "reply": f"运行出错：{error_text}",
        "key_results": [], "assumptions": [], "limitations": ["Agent 运行异常，未完成分析"],
        "verification": verification, "memory": {}, "events": [],
        "info": info, "usage": info.get("tokens"), "cost_estimate": info.get("cost_estimate"),
        "model": info.get("model"), "provider": info.get("provider"),
        "duration_ms": info.get("duration_ms"),
    }
    try:
        with open(os.path.join(d, "result.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _recover_stale_runs():
    """服务启动时：把上一个进程异常终止遗留的 running 运行标记为中断，避免前端一直等待。"""
    try:
        if not os.path.isdir(RUNS_DIR):
            return
        for name in os.listdir(RUNS_DIR):
            d = os.path.join(RUNS_DIR, name)
            if not os.path.isdir(d):
                continue
            info = read_json(os.path.join(d, "run.json"), {}) or {}
            if info.get("status") == "running":
                _write_run_error(name, info.get("question", ""),
                                 "本地服务曾中断或重启，本次运行未完成；请重新提交问题。",
                                 info.get("workspace", ""), info)
    except Exception:  # noqa: BLE001
        traceback.print_exc()


def _extract_question(body):
    q = body.get("question")
    if isinstance(q, str) and q.strip():
        return q.strip()
    msgs = body.get("messages") or []
    for m in reversed(msgs):
        if isinstance(m, dict) and m.get("role") == "user":
            c = str(m.get("content") or "").strip()
            if c.startswith("【问题】"):
                c = c.replace("【问题】", "", 1).strip()
            return c
    return ""


class ServiceHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    block_on_close = False
    request_queue_size = 64


def _existing_service(port, timeout=1.5):
    """检测端口上是否已运行 FinMetric Agent 服务。"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=timeout) as r:
            obj = json.loads(r.read().decode("utf-8", "ignore"))
            return isinstance(obj, dict) and obj.get("service") == "finmetric-agent"
    except Exception:
        return False


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=STATIC_DIR, **kw)

    def log_message(self, fmt, *args):
        # 精简访问日志
        try:
            line = fmt % args
            if "/api/" in line:
                sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), line))
        except Exception:
            pass

    def end_headers(self):
        # 页面与接口都禁用缓存：避免服务重启/升级后浏览器仍显示旧页面或旧数据
        p = str(getattr(self, "path", "") or "").split("?")[0].lower()
        if p in ("/", "/index.html") or p.endswith(".html"):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Pragma", "no-cache")
        else:
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    # ---------- helpers ----------
    def send_json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def read_body(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(n) if n else b"{}"
            return json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return None

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        path = u.path
        try:
            if path == "/api/config":
                return self.send_json(public_config())
            if path == "/api/health":
                return self.send_json({"ok": True, "service": "finmetric-agent",
                                       "pid": os.getpid(), "time": time.strftime("%Y-%m-%d %H:%M:%S")})
            if path in ("/api/ping.png", "/favicon.ico"):
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(_PING_PNG)))
                self.end_headers()
                self.wfile.write(_PING_PNG)
                return
            if path == "/api/dirs":
                p = urllib.parse.parse_qs(u.query).get("path", [""])[0]
                return self.send_json(_list_dirs(p))
            if path == "/api/models":
                cfg = load_config()
                if cfg.get("provider") == "ollama":
                    try:
                        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=4) as r:
                            return self.send_json([m.get("name") for m in json.load(r).get("models", [])])
                    except Exception:
                        return self.send_json([])
                return self.send_json(cfg.get("models") or [])
            if path == "/api/runs":
                return self.send_json({"ok": True, "runs": _list_runs()})
            if path.startswith("/api/runs/"):
                rest = path[len("/api/runs/"):]
                if rest.endswith("/artifact"):
                    run_id = rest[:-len("/artifact")].strip("/")
                    rel = urllib.parse.parse_qs(u.query).get("path", [""])[0]
                    fp = _resolve_artifact(run_id, rel)
                    if not fp:
                        return self.send_json({"error": "文件不存在或不在允许目录内"}, 404)
                    ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
                    if fp.endswith(".csv"):
                        ctype = "text/plain; charset=utf-8"
                    with open(fp, "rb") as f:
                        data = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                run_id = rest.strip("/")
                detail = _run_detail(run_id)
                if detail is None:
                    return self.send_json({"error": "run 不存在"}, 404)
                return self.send_json(detail)
            return super().do_GET()
        except BrokenPipeError:
            pass
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        path = u.path
        body = self.read_body()
        if body is None:
            return self.send_json({"error": "请求体不是合法 JSON"}, 400)
        try:
            if path == "/api/config":
                patch = {}
                for k in ("provider", "model", "api_base", "api_key", "temperature", "max_tokens",
                          "max_steps", "max_repair_rounds", "workspace", "pricing", "api_key_env"):
                    if k in body:
                        patch[k] = body[k]
                # provider 切换时若未显式给 api_base/model，用默认值补齐
                if "provider" in patch:
                    pd = PROVIDER_DEFAULTS.get(patch["provider"])
                    if pd:
                        if not patch.get("api_base") and "api_base" not in body:
                            patch["api_base"] = pd["api_base"]
                        if not patch.get("model") and "model" not in body:
                            patch["model"] = pd["model"]
                # 空 api_key 且未要求清空：保留原有 Key
                if patch.get("api_key") == "" and not body.get("clear_key"):
                    patch.pop("api_key", None)
                save_config(patch)
                return self.send_json({"ok": True, "config": public_config()})

            if path in ("/api/chat", "/api/chat/start"):
                q = _extract_question(body)
                if not q:
                    return self.send_json({"error": "问题为空"}, 400)
                cfg = load_config()
                ws = body.get("dir") or None
                if ws and not os.path.isdir(ws):
                    default_ws = ensure_workspace(cfg)
                    if os.path.isdir(os.path.join(default_ws, ws)):
                        ws = os.path.join(default_ws, ws)
                    else:
                        return self.send_json({"error": f"工作目录不存在：{ws}"}, 400)
                if path == "/api/chat":
                    res = _run_agent(q, workspace=ws, cfg=cfg)
                    return self.send_json(res)
                # 异步启动：先同步创建运行目录与占位 run.json，再起工作线程，
                # 确保返回 run_id 后前端首次轮询一定能查到该运行（避免竞态 404「run 不存在」）。
                rid = _new_run_id()
                run_dir = os.path.join(RUNS_DIR, rid)
                try:
                    os.makedirs(run_dir, exist_ok=True)
                    placeholder = {
                        "run_id": rid, "question": q, "workspace": ws or "",
                        "provider": cfg.get("provider"), "model": cfg.get("model"),
                        "started_at": now_iso(), "status": "running",
                    }
                    with open(os.path.join(run_dir, "run.json"), "w", encoding="utf-8") as f:
                        json.dump(placeholder, f, ensure_ascii=False, indent=2)
                except Exception as e:  # noqa: BLE001
                    traceback.print_exc()
                    return self.send_json({"error": f"无法创建运行目录：{type(e).__name__}: {e}"}, 500)

                def worker():
                    try:
                        _run_agent(q, workspace=ws, cfg=cfg, run_id=rid)
                    except Exception as e:  # noqa: BLE001
                        traceback.print_exc()
                        # 启动/执行阶段异常：补写错误结果，前端会展示真实错误而不是「run 不存在」
                        _write_run_error(rid, q, f"{type(e).__name__}: {e}", ws, cfg)

                with _LOCK:
                    t = threading.Thread(target=worker, daemon=True, name=f"run-{rid}")
                    ACTIVE_RUNS[rid] = t
                    t.start()
                return self.send_json({"ok": True, "run_id": rid})
            return self.send_json({"error": "not found"}, 404)
        except BrokenPipeError:
            pass
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)


def main():
    port = 8765
    if "--port" in sys.argv:
        try:
            port = int(sys.argv[sys.argv.index("--port") + 1])
        except Exception:
            pass
    if "--log" in sys.argv:
        try:
            log_path = os.path.join(ROOT, "server.log")
            f = open(log_path, "a", encoding="utf-8", buffering=1)
            sys.stdout = f
            sys.stderr = f
        except Exception:
            pass
    ensure_workspace()
    os.makedirs(RUNS_DIR, exist_ok=True)
    _recover_stale_runs()

    def _say(msg):
        try:
            print(msg, flush=True)
        except Exception:
            pass

    # 单实例：端口已被本服务占用时不再报错退出，直接提示并正常结束
    if _existing_service(port, timeout=0.8):
        _say(f"FinMetric Agent 服务已在运行：http://127.0.0.1:{port}/（无需重复启动）")
        return 0
    try:
        server = ServiceHTTPServer(("127.0.0.1", port), Handler)
    except OSError as e:
        if _existing_service(port, timeout=1.5):
            _say(f"FinMetric Agent 服务已在运行：http://127.0.0.1:{port}/（无需重复启动）")
            return 0
        _say(f"启动失败：端口 {port} 无法监听（{type(e).__name__}: {e}）。")
        _say("请关闭占用该端口的程序，或换端口启动：python run.py --port 8766")
        return 1
    _say("=" * 64)
    _say("  FinMetric Agent 已启动")
    _say(f"  浏览器打开：http://127.0.0.1:{port}/")
    _say(f"  工作目录：{ensure_workspace()}")
    _say(f"  运行记录：{RUNS_DIR}")
    try:
        cfg = load_config()
        key_ok = bool(resolve_api_key(cfg))
        _say(f"  当前模型：{cfg.get('provider')}/{cfg.get('model')}  API Key: {'已配置' if key_ok else '未配置（可先在页面右上角设置，或切换为 Mock 演示模式）'}")
    except Exception as e:  # noqa: BLE001
        _say(f"  配置读取异常（不影响服务启动）：{e}")
    _say("  Ctrl+C 停止服务")
    _say("=" * 64)
    # 后台预热：服务端口先就绪（页面秒开），再在后台把重型分析模块加载完
    def _prewarm():
        try:
            import agent.orchestrator  # noqa: F401
            _say(f"[{time.strftime('%H:%M:%S')}] 分析模块预热完成")
        except Exception as e:  # noqa: BLE001
            _say(f"[prewarm] 分析模块加载失败：{type(e).__name__}: {e}")
    threading.Thread(target=_prewarm, daemon=True, name="prewarm").start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _say("\n已停止")
    except OSError as e:
        _say(f"服务异常退出：{type(e).__name__}: {e}")
        return 1
    finally:
        try:
            server.server_close()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    main()
