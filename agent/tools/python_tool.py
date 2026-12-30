# -*- coding: utf-8 -*-
"""代码执行器：在工作目录中运行模型生成的 Python 代码，保留每一步的源码与完整输出。"""
import os
import subprocess
import sys
import time

from ..utils import ensure_dir, safe_relpath, truncate
from . import Param, ToolError, ToolSpec, register


def _run_python(ctx, code, timeout=None, label=""):
    code = str(code)
    if not code.strip():
        raise ToolError("invalid_args", "code 不能为空", hint="传入一段完整可执行的 Python 代码")
    limit = int(timeout or getattr(ctx.cfg, "get", lambda *a, **k: None)("python_timeout", 120) or 120)
    limit = max(5, min(limit, 600))
    run_dir = getattr(ctx, "run_dir", None) or ctx.workspace
    code_dir = ensure_dir(os.path.join(run_dir, "code"))
    step = getattr(ctx, "current_step", 0) or 0
    code_path = os.path.join(code_dir, f"step_{step:02d}.py")
    with open(code_path, "w", encoding="utf-8") as f:
        f.write(code)
    out_path = os.path.join(code_dir, f"step_{step:02d}.out.txt")

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["MPLBACKEND"] = "Agg"
    env["ARTIFACT_DIR"] = ctx.derived_dir
    ensure_dir(ctx.derived_dir)
    before = set(os.listdir(ctx.derived_dir))

    t0 = time.time()
    flags = 0
    if os.name == "nt":
        # 独立进程组 + 无窗口：避免父进程所在控制台的 Ctrl+C/关闭事件波及用户代码子进程
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.run([sys.executable, code_path], cwd=ctx.workspace, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=limit, env=env,
                           stdin=subprocess.DEVNULL, creationflags=flags)
        stdout, stderr, code_ = p.stdout or "", p.stderr or "", p.returncode
        ok = code_ == 0
    except subprocess.TimeoutExpired as e:
        stdout = (e.stdout or "") if isinstance(e.stdout, str) else ""
        stderr = f"执行超时（>{limit} 秒）"
        code_, ok = -1, False
    if not ok and code_ == 3221225786:
        stderr = ((stderr + "\n") if stderr.strip() else "") + \
            "子进程被外部终止（退出码 3221225786 / 0xC000013A，常见于控制台 Ctrl+C、关闭控制台或安全软件终止）。" \
            "计算本身可能已接近完成，可重试或把计算拆小。"
    elif not ok and code_ in (3221225477, -1073741819, 3221225725):
        stderr = ((stderr + "\n") if stderr.strip() else "") + \
            f"子进程异常崩溃（退出码 {code_}，如内存不足/栈溢出/底层库崩溃）。请减少读入的数据量或分块计算后重试。"
    dur = round((time.time() - t0) * 1000)
    full_out = (stdout + ("\n[stderr]\n" + stderr if stderr.strip() else "")).strip()
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(full_out)
    after = set(os.listdir(ctx.derived_dir))
    new_files = [safe_relpath(os.path.join(ctx.derived_dir, f), ctx.workspace) for f in sorted(after - before)]

    data = {
        "ok": ok, "exit_code": code_, "duration_ms": dur,
        "output": truncate(full_out, 8000) or "(无输出)",
        "stdout": truncate(stdout.strip(), 5000),
        "stderr": truncate(stderr.strip(), 3000),
        "code_path": safe_relpath(code_path, ctx.workspace),
        "output_path": safe_relpath(out_path, ctx.workspace),
        "new_artifacts": new_files,
    }
    warnings = []
    if ok and not full_out:
        warnings.append("代码执行成功但没有 print 任何输出；请用 print 打印关键数字或保存文件并返回路径")
    summary = (f"Python 执行{'成功' if ok else '失败'}（退出码 {code_}，{dur} ms）；输出："
               + truncate(data["output"].replace("\n", " | "), 300))
    if not ok:
        # 用统一契约返回：保留完整输出供模型修正
        return {"ok": False, "data": data, "summary": summary, "warnings": warnings,
                "artifacts": new_files,
                "error": {"type": "python_execution_error",
                          "message": f"代码执行失败（退出码 {code_}）：{truncate(stderr.strip() or stdout.strip(), 600)}",
                          "hint": "阅读 output 中的 traceback，修正列名/类型/语法后重试；只打印必要结果"}}
    return {"ok": True, "data": data, "summary": summary, "warnings": warnings, "artifacts": new_files}


register(ToolSpec(
    name="run_python",
    description=(
        "在工作目录中执行一段 Python 代码并返回 stdout/stderr。适合标准工具不直接覆盖的定制计算"
        "（如滚动回归、Jones 模型、画图、批量处理）。代码里 print 关键结果；"
        "如需保存文件，写入环境变量 ARTIFACT_DIR 指向的目录（os.environ['ARTIFACT_DIR']），不要写工作目录外。"
        "工作目录相对路径（如 demo/did_demo.csv）可直接读取。每次运行有超时限制。"
    ),
    params=[
        Param("code", "string", "完整可执行的 Python 代码", required=True),
        Param("label", "string", "这一步计算目的的简短说明（可选）"),
        Param("timeout", "integer", "超时秒数（默认 120，最大 600）"),
    ],
    handler=_run_python,
    tags=["code"],
    output="{ok, exit_code, duration_ms, output, stdout, stderr, code_path, output_path, new_artifacts}",
))
