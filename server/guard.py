# -*- coding: utf-8 -*-
"""本地服务看护进程（仅标准库）：保证 8765 端口上的 Agent 服务常驻可用，且全程后台静默无控制台窗口。

用法：pythonw run_guard.py [--port 8765]（推荐由 run_guard.vbs / start.bat 以静默方式启动）

说明：
- venv 的 pythonw.exe 只是“壳”，它会再拉起带控制台的 python.exe 子进程（Win11 会弹 Windows Terminal）。
  因此本模块统一改用 **base pythonw.exe + __PYVENV_LAUNCHER__ 环境变量** 直接运行，单进程、无窗口；
- 若发现自己仍带控制台窗口（例如被旧方式启动），会自动以静默方式重启自己并退出，窗口随即消失；
- 端口上无服务（健康检查失败）时拉起 `run.py --port <port> --log` 子进程；
- 子进程退出（崩溃 / 被外部终止）后 1.5 秒自动重启；
- 子进程存活但 /api/health 连续 4 次（约 16 秒）无响应，则强制结束后重启；
- 若已有其它实例在服务（例如手动启动的服务），只监控不重复拉起；
- 运行日志：guard.log（看护事件）、server.log（服务输出）。
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD_LOG = os.path.join(ROOT, "guard.log")
SERVER_LOG = os.path.join(ROOT, "server.log")
SELF = os.path.abspath(__file__)


def _log(msg):
    try:
        with open(GUARD_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def _health(port, timeout=1.2):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8", "ignore"))
            return bool(isinstance(d, dict) and d.get("service") == "finmetric-agent")
    except Exception:
        return False


def _has_console_window():
    """当前进程是否挂着一个可见控制台窗口（pythonw 静默进程为 False）。"""
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.kernel32.GetConsoleWindow())
    except Exception:
        return False


def _venv_launcher():
    """定位 venv 的 pythonw.exe（作为 __PYVENV_LAUNCHER__ 让 base pythonw 进入 venv 环境）。"""
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix) and sys.executable.lower().endswith(".exe"):
        return sys.executable
    cands = [os.environ.get("__PYVENV_LAUNCHER__"),
             os.path.join(os.path.dirname(ROOT), ".venv", "Scripts", "pythonw.exe"),
             os.path.join(ROOT, ".venv", "Scripts", "pythonw.exe"),
             os.path.join(os.path.dirname(ROOT), ".venv", "Scripts", "python.exe")]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return sys.executable


def _silent_spec():
    """返回 (可执行文件, 环境变量)：直接用 base pythonw.exe + __PYVENV_LAUNCHER__ 运行，
    避免 venv 的 pythonw 壳再拉起带控制台的 python.exe 子进程（会弹终端窗口）。
    无论当前 guard 是经 venv 启动还是直接由 base pythonw 启动，子进程都会进入 venv 环境。"""
    base = getattr(sys, "_base_executable", "") or sys.executable
    exe = base
    if exe.lower().endswith("python.exe"):
        cand = exe[:-len("python.exe")] + "pythonw.exe"
        if os.path.exists(cand):
            exe = cand
    env = os.environ.copy()
    env["__PYVENV_LAUNCHER__"] = _venv_launcher()
    env["PYTHONIOENCODING"] = "utf-8"
    return exe, env


def _detached_flags():
    if os.name != "nt":
        return 0
    return (getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) |
            getattr(subprocess, "DETACHED_PROCESS", 0))


def _relaunch_silently():
    """发现自己带控制台窗口时：以 base pythonw 静默重启自己，然后让当前窗口随进程退出而关闭。"""
    exe, env = _silent_spec()
    args = [exe, SELF] + sys.argv[1:]
    subprocess.Popen(args, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=_detached_flags(), close_fds=True)


def _spawn(port):
    exe, env = _silent_spec()
    f = open(SERVER_LOG, "a", encoding="utf-8")
    p = subprocess.Popen([exe, os.path.join(ROOT, "run.py"), "--port", str(port), "--log"],
                         cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=f,
                         creationflags=_detached_flags())
    return p


def main():
    port = 8765
    if "--port" in sys.argv:
        try:
            port = int(sys.argv[sys.argv.index("--port") + 1])
        except Exception:
            pass
    if _has_console_window():
        # 被带控制台的方式启动（如旧的 venv pythonw 壳或直接在终端里跑）：切到静默后台
        _log("检测到控制台窗口，转为 base pythonw 静默后台运行")
        try:
            _relaunch_silently()
        except Exception as e:  # noqa: BLE001
            _log(f"静默重启失败：{type(e).__name__}: {e}")
            # 重启失败则继续在当前进程里跑，至少服务不会丢
        else:
            return
    _log(f"guard 启动（port={port}, python={sys.executable}, silent={not _has_console_window()}）")
    child = None
    fails = 0
    while True:
        try:
            if child is not None and child.poll() is not None:
                _log(f"服务子进程退出（pid={child.pid}, exit={child.returncode}），1.5 秒后重启")
                child = None
                fails = 0
                time.sleep(1.5)
                continue
            ok = _health(port)
            if ok:
                fails = 0
                time.sleep(4)
                continue
            if child is not None:
                fails += 1
                if fails >= 4:
                    _log(f"健康检查连续 {fails} 次失败，强制结束子进程 pid={child.pid} 并重启")
                    try:
                        child.kill()
                    except Exception:
                        pass
                    child = None
                    fails = 0
                    time.sleep(1.0)
                else:
                    time.sleep(4)
                continue
            _log("端口无响应，正在启动服务子进程")
            child = _spawn(port)
            time.sleep(2.5)
        except Exception as e:  # noqa: BLE001
            _log(f"guard 循环异常：{type(e).__name__}: {e}")
            time.sleep(2.0)


if __name__ == "__main__":
    main()
