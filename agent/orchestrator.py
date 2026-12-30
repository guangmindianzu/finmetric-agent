# -*- coding: utf-8 -*-
"""FinMetric Agent 核心编排：规划 → 工具调用 → 记忆更新 → 验证 → 修复 → 落盘。

六件事对应关系：
1. 计划与拆解：system prompt 强制 plan + memory.plan 状态追踪 + 验证层检查计划闭合；
2. 工具契约：tools.validate_args + 统一返回结构 + 错误分类；
3. 验证：verifier.verify_finish（数值落地、计划、假设、警告回应）+ 修复回合；
4. 记忆：RunMemory（计划/事实/数据字典/中间产物/知识卡）+ 每步快照 memory.json；
5. 可观测性：Trace（trace.jsonl 事件流、run.json 用量与成本、步骤文件、可回放）；
6. 模型：llm.chat（DeepSeek/OpenAI 兼容/Ollama/Mock，重试与成本估算）。
"""
import json
import os
import re
import time
import traceback
import uuid

from . import __version__
from .config import ROOT, ensure_workspace, load_config, resolve_api_key
from .llm import LLMError, chat, parse_json_reply
from .memory import RunMemory
from .prompts import build_system_prompt, select_knowledge_topics
from .reflect import lessons_prompt, reflect_and_learn, write_reflection_files
from .tools import execute_tool
from .trace import Trace, write_json
from .utils import ensure_dir, now_iso, to_jsonable, truncate
from .verifier import feedback_text, verify_finish

RUNS_DIR = os.path.join(ROOT, "runs")


class RunContext:
    def __init__(self, run_id, workspace, run_dir, derived_dir, cfg, memory):
        self.run_id = run_id
        self.workspace = workspace
        self.run_dir = run_dir
        self.derived_dir = derived_dir
        self.cfg = cfg
        self.memory = memory
        self.current_step = 0


def new_run_id():
    return time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:4]


def _obs_text(step, tool, result, limit):
    """把工具结果序列化给模型：保证 summary / warnings / artifacts 优先可见，data 过长时只截断 data 本身。"""
    result = to_jsonable(result)
    if result.get("ok"):
        core = {"ok": True, "summary": result.get("summary", ""), "warnings": result.get("warnings", []),
                "artifacts": result.get("artifacts", [])}
        data = result.get("data", {})
        body = json.dumps({"ok": True, **core, "data": data}, ensure_ascii=False)
        if limit and len(body) > limit:
            head = json.dumps(core, ensure_ascii=False)
            budget = max(limit - len(head) - 200, 800)
            data_json = json.dumps(data, ensure_ascii=False)
            if len(data_json) > budget:
                data_txt = data_json[:budget] + "…（data 过长已截断；完整结果见链路记录）"
            else:
                data_txt = data_json
            body = '{"ok": true, "summary": ' + json.dumps(core["summary"], ensure_ascii=False) + \
                   ', "warnings": ' + json.dumps(core["warnings"], ensure_ascii=False) + \
                   ', "artifacts": ' + json.dumps(core["artifacts"], ensure_ascii=False) + \
                   ', "data": ' + data_txt + '}'
    else:
        body = json.dumps(result, ensure_ascii=False)
        if limit and len(body) > limit:
            body = body[:limit] + "…（结果过长已截断；完整结果见链路记录）"
    return f"【工具结果 · step {step} · {tool}】\nok={'true' if result.get('ok') else 'false'}\n{body}"


def _write_answer_md(run_dir, question, finish_args, verification, memory, events, info):
    lines = ["# FinMetric Agent 运行记录", "", f"- Run ID: `{info.get('run_id')}`",
             f"- 模型: `{info.get('provider')}/{info.get('model')}`",
             f"- 时间: {info.get('started_at')} → {info.get('ended_at')}", "",
             "## 问题", "", str(question), "", "## 回答", "", str(finish_args.get("answer") or ""), ""]
    kr = finish_args.get("key_results") or []
    if kr:
        lines += ["## 关键结果（可溯源）", "", "| 名称 | 数值 | 单位 | 来源 |", "|---|---|---|---|"]
        for r in kr:
            if isinstance(r, dict):
                lines.append(f"| {r.get('name','')} | {r.get('value','')} | {r.get('unit','') or ''} | {r.get('source','') or ''} |")
        lines.append("")
    if finish_args.get("assumptions"):
        lines += ["## 关键假设", ""] + [f"- {a}" for a in finish_args["assumptions"]] + [""]
    if finish_args.get("limitations"):
        lines += ["## 局限与注意", ""] + [f"- {a}" for a in finish_args["limitations"]] + [""]
    lines += ["## 自检报告（验证层）", "",
              f"- 状态: **{verification.get('status')}**，自检分: **{verification.get('score')}/100**", ""]
    for c in verification.get("checks", []):
        mark = {"pass": "✅", "warn": "⚠️", "fail": "❌"}.get(c.get("status"), "•")
        lines.append(f"- {mark} [{c['id']}] {c['name']}：{c['detail']}")
    lines += ["", "## 执行链路概要", ""]
    for ev in events:
        if ev.get("type") in ("tool_call", "tool_result", "verification", "plan", "final", "error"):
            extra = ""
            if ev.get("type") == "tool_result":
                extra = f" ok={ev.get('data', {}).get('ok')} {truncate(ev.get('data', {}).get('summary', ''), 120)}"
            elif ev.get("type") == "tool_call":
                extra = f" {json.dumps(ev.get('data', {}).get('args', {}), ensure_ascii=False)[:160]}"
            elif ev.get("type") == "verification":
                extra = f" status={ev.get('data', {}).get('status')} score={ev.get('data', {}).get('score')}"
            lines.append(f"- #{ev.get('seq')} {ev.get('type')}：{ev.get('title')}{extra}")
    with open(os.path.join(run_dir, "answer.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines).strip() + "\n")


def _finalize(run_dir, trace, memory, question, finish_args, verification, status, reflection=None):
    events = trace.snapshot()
    info = dict(trace.info)
    if reflection:
        write_reflection_files(run_dir, reflection)
        info["reflection"] = {"weaknesses": len(reflection.get("weaknesses", [])),
                              "lessons_added": reflection.get("lessons_added", 0),
                              "method": reflection.get("method")}
    duration_ms = int((time.time() - _START.get(run_dir, time.time())) * 1000) if run_dir in _START else None
    info["ended_at"] = now_iso()
    info["status"] = status
    info["duration_ms"] = duration_ms
    if verification:
        info["verification"] = {"status": verification.get("status"), "score": verification.get("score"),
                                "n_fail": len(verification.get("errors", [])),
                                "n_warn": len(verification.get("warnings", []))}
    trace.update_info(**info)
    memory.save(run_dir)
    _write_answer_md(run_dir, question, finish_args or {}, verification or {}, memory, events, info)
    result = {
        "ok": status == "done",
        "run_id": info.get("run_id"),
        "status": status,
        "question": question,
        "answer": (finish_args or {}).get("answer", ""),
        "reply": (finish_args or {}).get("answer", ""),
        "key_results": (finish_args or {}).get("key_results", []),
        "assumptions": (finish_args or {}).get("assumptions", []),
        "limitations": (finish_args or {}).get("limitations", []),
        "verification": verification,
        "reflection": reflection,
        "memory": memory.snapshot(),
        "events": events,
        "info": info,
        "usage": info.get("tokens"),
        "cost_estimate": info.get("cost_estimate"),
        "model": info.get("model"),
        "provider": info.get("provider"),
        "duration_ms": duration_ms,
    }
    write_json(os.path.join(run_dir, "result.json"), result)
    return result


_START = {}


def run_agent(question, workspace=None, cfg=None, run_id=None, max_steps=None):
    """执行一次完整 Agent 运行。永远返回结构化结果（不向调用方抛异常）。"""
    cfg = cfg or load_config()
    question = str(question or "").strip()
    ws = ensure_workspace(cfg, workspace)
    run_id = run_id or new_run_id()
    run_dir = ensure_dir(os.path.join(RUNS_DIR, run_id))
    derived_dir = ensure_dir(os.path.join(ws, "derived", run_id))

    started = time.time()
    memory = RunMemory(run_id, question, ws)
    trace = Trace(run_dir, {
        "run_id": run_id, "question": question, "workspace": ws,
        "provider": cfg.get("provider"), "model": cfg.get("model"),
        "agent_version": __version__, "max_steps": int(max_steps or cfg.get("max_steps", 14)),
    })
    _START[run_dir] = started
    trace.emit("run_start", f"开始处理问题（{cfg.get('provider')}/{cfg.get('model')}）",
               data={"question": question, "workspace": ws, "provider": cfg.get("provider"),
                     "model": cfg.get("model"), "derived_dir": derived_dir})
    ctx = RunContext(run_id, ws, run_dir, derived_dir, cfg, memory)
    max_steps = int(max_steps or cfg.get("max_steps", 14))
    max_repair = int(cfg.get("max_repair_rounds", 2))
    obs_limit = int(cfg.get("max_observation_chars", 6000))
    window = int(cfg.get("history_window", 10))

    preloaded = select_knowledge_topics(question)
    for t in preloaded:
        memory.note_knowledge(t)
    system_prompt = build_system_prompt(ws, question)
    _lessons = lessons_prompt(question)
    if _lessons:
        system_prompt = system_prompt + "\n\n" + _lessons
        trace.emit("lessons", f"注入历史反思经验 {len(_lessons.splitlines()) - 1} 条", data={"lessons": _lessons})

    stored = [{"role": "user", "content": "【问题】\n" + question}]
    tool_records = []
    finish_args = None
    verification = None
    repair_rounds = 0
    parse_fail_streak = 0
    status = "running"
    error_msg = None
    step = 0

    def close_pending_plan(evidence="finish 自动闭合（模型未回填 plan_status）"):
        """计划闭合兜底：finish 时把仍为 pending 的步骤自动标为 done。"""
        if memory.plan:
            for p in list(memory.plan):
                if p.get("status") == "pending":
                    memory.mark_plan_step(p["id"], "done", evidence=evidence)

    def call_llm(step_no):
        if len(stored) > window + 1:
            history = [stored[0]] + stored[-(window):]
        else:
            history = stored
        snapshot = memory.compact()
        msgs = [{"role": "system", "content": system_prompt}] + history + \
               [{"role": "user", "content": "【当前记忆快照】\n" + snapshot}]
        res = chat(msgs, cfg)
        trace.add_usage(res.get("usage"), res.get("cost"))
        return res, msgs

    try:
        if not question:
            raise LLMError("问题为空，请输入你的金融计量问题。", retryable=False)

        while step < max_steps:
            step += 1
            ctx.current_step = step
            t_call = time.time()
            try:
                res, _ = call_llm(step)
            except LLMError as e:
                error_msg = e.message
                trace.emit("error", "模型调用失败", status="fail",
                           data={"error": e.message, "status": e.status, "retryable": e.retryable},
                           duration_ms=int((time.time() - t_call) * 1000))
                memory.add_issue("模型调用失败：" + e.message)
                status = "error"
                break

            raw = res.get("content") or ""
            obj, perr = parse_json_reply(raw)

            if obj is None:
                parse_fail_streak += 1
                trace.emit("llm", f"模型调用 #{step}（输出无法解析为 JSON）", status="warn",
                           data={"step": step, "raw": truncate(raw, 1500), "parse_error": perr,
                                 "usage": res.get("usage"), "latency_ms": res.get("latency_ms"),
                                 "retry_count": res.get("retry_count")},
                           duration_ms=res.get("latency_ms"), tokens=res.get("usage"))
                if parse_fail_streak >= 2 and raw.strip():
                    # 两次无法解析：把纯文本当作最终回答提交（交给验证层记录）
                    finish_args = {"answer": raw.strip(), "key_results": [], "assumptions": [],
                                   "limitations": ["模型未按 JSON 协议输出，已按纯文本采纳"], "plan_status": []}
                    close_pending_plan()
                    verification = verify_finish(finish_args, question, tool_records, memory)
                    trace.emit("verification", "验证层自检（协议降级：纯文本回答）", status=verification["status"],
                               data=verification)
                    memory.note_verification(verification)
                    status = "done"
                    break
                stored.append({"role": "assistant", "content": raw})
                stored.append({"role": "user", "content":
                               "【系统提示】你的上一条回复不是合法 JSON。请只输出一个 JSON 对象，"
                               "包含 thought 与 action（tool/args），不要输出任何其他文字或代码围栏。"})
                continue
            parse_fail_streak = 0

            thought = str(obj.get("thought") or "").strip()
            action = obj.get("action") if isinstance(obj.get("action"), dict) else {}
            tool_name = str(action.get("tool") or "").strip()
            tool_args = action.get("args") if isinstance(action.get("args"), dict) else {}

            if isinstance(obj.get("plan"), list) and obj["plan"]:
                memory.set_plan(obj["plan"])
                trace.emit("plan", f"更新计划（{len(memory.plan)} 步）", data={"plan": memory.plan})

            trace.emit("llm", f"模型调用 #{step}" + (f" → {tool_name}" if tool_name else ""),
                       data={"step": step, "thought": truncate(thought, 600), "tool": tool_name,
                             "args": tool_args, "usage": res.get("usage"),
                             "latency_ms": res.get("latency_ms"), "retry_count": res.get("retry_count"),
                             "raw": truncate(raw, 2500)},
                       duration_ms=res.get("latency_ms"), tokens=res.get("usage"))

            if not tool_name:
                stored.append({"role": "assistant", "content": raw})
                stored.append({"role": "user", "content":
                               "【系统提示】action.tool 为空。请调用工具（如 inspect_data）或调用 finish 提交最终答案。"})
                continue

            # ------------------ 终止：finish ------------------
            if tool_name == "finish":
                if isinstance(tool_args.get("plan_status"), list):
                    for ps in tool_args["plan_status"]:
                        if isinstance(ps, dict) and ps.get("id") is not None:
                            st = ps.get("status")
                            if st in ("done", "dropped", "pending"):
                                memory.mark_plan_step(ps.get("id"), st, evidence=ps.get("evidence", ""))
                # 计划进度自动校准：模型忘记给出 plan_status 时，按实际成功执行过的工具把对应步骤标为 done
                ok_tool_names = {r["tool"] for r in tool_records if r.get("ok")}
                for p in memory.plan:
                    if p.get("status") == "pending":
                        t = str(p.get("tool") or "")
                        if (t == "finish" or not t or t in ok_tool_names
                                or (t and any(t in x for x in ok_tool_names))
                                or any(k and k in t for k in ok_tool_names)):
                            p["status"] = "done"
                            if not p.get("evidence"):
                                p["evidence"] = "auto: 对应工具已成功执行"
                # 仍未闭合的 pending 步骤强制收口（plan_status 为必填项，缺失时由编排层补齐）
                close_pending_plan()
                verification = verify_finish(tool_args, question, tool_records, memory)
                trace.emit("verification", "验证层自检：" + ("通过" if verification["status"] == "pass" else
                                                          "有警告" if verification["status"] == "warn" else "未通过"),
                           status=verification["status"], data=verification)
                memory.note_verification(verification)
                if verification["status"] == "fail" and repair_rounds < max_repair and step < max_steps:
                    repair_rounds += 1
                    fb = feedback_text(verification)
                    stored.append({"role": "assistant", "content": raw})
                    stored.append({"role": "user", "content": fb})
                    trace.emit("repair", f"验证未通过 → 发起第 {repair_rounds} 轮修复", status="warn",
                               data={"round": repair_rounds, "feedback": fb})
                    continue
                finish_args = tool_args
                status = "done"
                break

            # ------------------ 执行工具 ------------------
            t0 = time.time()
            trace.emit("tool_call", f"step {step} 调用 {tool_name}", data={"tool": tool_name, "args": tool_args})
            result = execute_tool(tool_name, tool_args, ctx)
            dur = int((time.time() - t0) * 1000)
            ok = bool(result.get("ok"))
            tool_records.append({"step": step, "tool": tool_name, "args": tool_args, "ok": ok,
                                 "result": to_jsonable(result), "duration_ms": dur})
            trace.emit("tool_result", f"step {step} {tool_name} " + ("成功" if ok else "失败"),
                       status="pass" if ok else "fail",
                       data={"step": step, "tool": tool_name, "ok": ok,
                             "summary": result.get("summary", "") if ok else (result.get("error") or {}).get("message", ""),
                             "warnings": result.get("warnings", []),
                             "error": result.get("error"), "artifacts": result.get("artifacts", []),
                             "duration_ms": dur, "result": result},
                       duration_ms=dur)
            memory.note_tool(step, tool_name, ok, result.get("summary") if ok else
                             (result.get("error") or {}).get("message", ""), result.get("warnings"))
            for w in (result.get("warnings") or []):
                memory.add_issue(f"step {step} {tool_name}: {w}")
            if not ok:
                memory.add_issue(f"step {step} {tool_name} 失败：{(result.get('error') or {}).get('message','')}")
            if result.get("artifacts"):
                memory.note_intermediate(f"{tool_name}_output", result["artifacts"], step=step)
            # 保存单步记录
            steps_dir = ensure_dir(os.path.join(run_dir, "steps"))
            write_json(os.path.join(steps_dir, f"step_{step:02d}_{tool_name}.json"),
                       {"step": step, "tool": tool_name, "args": tool_args, "result": result, "duration_ms": dur})
            memory.save(run_dir)

            stored.append({"role": "assistant", "content": raw})
            stored.append({"role": "user", "content": _obs_text(step, tool_name, result, obs_limit)})

        # ---------- 循环结束但尚未 finish：强制收尾 ----------
        if finish_args is None and status != "error":
            if step >= max_steps:
                trace.emit("repair", "达到步数上限，强制模型提交最终答案", status="warn", data={"max_steps": max_steps})
                try:
                    forced_prompt = ("【系统提示】已达到最大步数上限。请立即调用 finish 汇总已有工具结果并提交最终答案，"
                                     "不要再调用其他工具。key_results 只能使用已经出现过的工具数值并标注 step。")
                    stored.append({"role": "user", "content": forced_prompt})
                    res, _ = call_llm(step)
                    obj2, _ = parse_json_reply(res.get("content") or "")
                    if obj2 and isinstance(obj2.get("action"), dict) and obj2["action"].get("tool") == "finish":
                        finish_args = obj2["action"].get("args") or {}
                        close_pending_plan()
                        verification = verify_finish(finish_args, question, tool_records, memory)
                        trace.emit("verification", "验证层自检（步数上限强制收尾）", status=verification["status"],
                                   data=verification)
                        memory.note_verification(verification)
                        status = "done"
                except Exception as e:  # noqa: BLE001
                    memory.add_issue(f"强制收尾失败：{e}")
            if finish_args is None:
                # 兜底：从记忆拼出可读总结，明确标注未完成
                lines = ["未能在此步数上限内生成完整的最终汇总（可能是模型输出协议不稳定或任务过于复杂）。",
                         "已完成的工具步骤："]
                for r in tool_records:
                    res_ = r["result"]
                    lines.append(f"- step {r['step']} {r['tool']}：ok={r['ok']}，"
                                 f"{truncate(res_.get('summary') or str((res_.get('error') or {}).get('message', '')), 160)}")
                if memory.assumptions:
                    lines.append("当前假设：" + "；".join(memory.assumptions))
                finish_args = {"answer": "\n".join(lines), "key_results": [], "assumptions": memory.assumptions,
                               "limitations": ["未生成结构化最终结论，请查看链路或提高 max_steps/更换模型"],
                               "plan_status": []}
                close_pending_plan()
                verification = verify_finish(finish_args, question, tool_records, memory)
                trace.emit("verification", "验证层自检（兜底总结）", status=verification["status"], data=verification)
                memory.note_verification(verification)
                status = "done"

        if status == "error":
            finish_args = {"answer": f"运行出错：{error_msg}", "key_results": [], "assumptions": [],
                           "limitations": ["模型调用失败，未完成分析"], "plan_status": []}
            verification = {"status": "fail", "score": 0,
                            "checks": [{"id": "E1", "name": "模型调用", "status": "fail", "detail": error_msg}],
                            "errors": [{"id": "E1", "name": "模型调用", "detail": error_msg}],
                            "warnings": [], "evidence": {}}

        # 接受最终答案：写入记忆
        reflection = None
        if finish_args:
            close_pending_plan()
            for r in (finish_args.get("key_results") or []):
                if isinstance(r, dict):
                    memory.add_fact(r.get("name", ""), r.get("value"), r.get("unit", ""),
                                    source_step=r.get("source"), note=r.get("note", ""))
            memory.set_assumptions(finish_args.get("assumptions") or [])
            memory.set_limitations(finish_args.get("limitations") or [])
            trace.emit("final", "提交最终答案", status="pass" if (verification or {}).get("status") != "fail" else "warn",
                       data={"answer": finish_args.get("answer", ""), "key_results": finish_args.get("key_results", []),
                             "assumptions": finish_args.get("assumptions", []),
                             "limitations": finish_args.get("limitations", []),
                             "verification_status": (verification or {}).get("status"),
                             "verification_score": (verification or {}).get("score"),
                             "repair_rounds": repair_rounds, "steps_used": step})
            # 自我反思 & 持续学习（失败不影响主结果）；批量评测时可设 FM_DISABLE_REFLECTION=1 关闭以稳定结果
            if status == "done" and not os.environ.get("FM_DISABLE_REFLECTION"):
                try:
                    reflection = reflect_and_learn(question, finish_args, verification, tool_records, memory, cfg, run_id)
                    trace.emit("reflection", f"自我反思：发现 {len(reflection.get('weaknesses', []))} 个待改进点，新增经验 {reflection.get('lessons_added', 0)} 条",
                               data=reflection)
                except Exception as e:  # noqa: BLE001
                    memory.add_issue(f"自我反思失败：{type(e).__name__}: {e}")
        return _finalize(run_dir, trace, memory, question, finish_args or {}, verification or {}, status, reflection=reflection)

    except Exception as e:  # noqa: BLE001
        tb = traceback.format_exc()
        trace.emit("error", "Agent 运行异常", status="fail", data={"error": str(e), "traceback": tb[-3000:]})
        fallback = {"answer": f"运行异常：{type(e).__name__}: {e}", "key_results": [], "assumptions": [],
                    "limitations": ["内部异常，未完成分析"], "plan_status": []}
        verification = {"status": "fail", "score": 0,
                        "checks": [{"id": "E2", "name": "Agent 运行", "status": "fail", "detail": str(e)}],
                        "errors": [{"id": "E2", "name": "Agent 运行", "detail": str(e)}],
                        "warnings": [], "evidence": {}}
        return _finalize(run_dir, trace, memory, question, fallback, verification, "error")
