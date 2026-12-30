# -*- coding: utf-8 -*-
"""验证层：对最终提交做结构化校验、数值落地（grounding）、计划完整性与假设检查。

评分不是最终成绩，而是 Agent 自己的「交卷前自检」：
- fail：会触发修复回合（把验证反馈交回模型，让它补工具调用或改答案）；
- warn：不影响提交，但会记录在案，供人工/评分端复核。
"""
import re

from .utils import collect_numbers, extract_numbers, numbers_match, truncate

CAUSAL_KEYWORDS = ["did", "双重差分", "iv", "工具变量", "2sls", "psm", "倾向得分", "因果", "平行趋势",
                   "内生性", "政策效应", "事件研究", "处理效应", "识别"]
COMPUTE_KEYWORDS = ["估计", "回归", "系数", "计算", "描述统计", "描述性统计", "均值", "中位数", "标准差",
                    "样本量", "did", "iv", "psm", "相关", "p值", "标准误", "检验", "合并", "merge",
                    "缩尾", "指标", "统计", "hausman", "固定效应"]
CAVEAT_KEYWORDS = ["平行趋势", "弱工具", "膨胀", "重复", "聚类", "平衡", "smd", "未匹配", "缺失", "共线",
                   "吸收", "vif", "共同支撑", "过度识别", "排除性", "局限", "假设", "谨慎", "无法检验"]
TRIVIAL_NUMBERS = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 20, 25, 30, 50, 60, 70, 80, 90, 95, 99, 100,
                   0.01, 0.05, 0.1, 0.2, 0.25, 0.5, 0.001}


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _num_match_any(value, evidence_numbers, tol_rel=1e-3, abs_tol=1e-4):
    """value 是否与某个工具结果数值匹配（允许模型四舍五入到 0~4 位小数）。"""
    for ev in evidence_numbers:
        if numbers_match(value, ev, rel=tol_rel, abs_tol=abs_tol):
            return True
        for d in range(0, 5):
            try:
                if abs(round(ev, d) - value) < 1e-9:
                    return True
            except Exception:
                pass
    return False


def _parse_step(src):
    if src is None:
        return None
    if isinstance(src, int):
        return src
    m = re.search(r"\d+", str(src))
    return int(m.group(0)) if m else None


def verify_finish(finish_args, question, tool_records, memory):
    checks = []

    def add(cid, name, status, detail, data=None, advisory=False):
        item = {"id": cid, "name": name, "status": status, "detail": detail, "data": data}
        if advisory:
            item["advisory"] = True
        checks.append(item)

    q_low = str(question or "").lower()
    args = finish_args if isinstance(finish_args, dict) else {}
    answer = str(args.get("answer") or "").strip()
    key_results = args.get("key_results") if isinstance(args.get("key_results"), list) else []
    assumptions = [str(x).strip() for x in (args.get("assumptions") or []) if str(x).strip()] \
        if isinstance(args.get("assumptions"), list) else []
    limitations = [str(x).strip() for x in (args.get("limitations") or []) if str(x).strip()] \
        if isinstance(args.get("limitations"), list) else []

    # ---------- 1. 结构完整性 ----------
    if answer:
        add("C1", "最终答案非空", "pass", f"回答长度 {len(answer)} 字")
    else:
        add("C1", "最终答案非空", "fail", "finish.args.answer 为空，缺少最终回答")
    if len(answer) > 0 and len(answer) < 20:
        add("C1b", "答案信息量", "warn", "最终回答少于 20 字，可能没有给出实质结论")

    # ---------- 2. 数值证据索引 ----------
    evidence = []          # (value, step, path)
    by_step = {}
    ok_records = []
    all_warnings = []
    for rec in tool_records or []:
        if rec.get("ok"):
            ok_records.append(rec)
            res_obj = rec.get("result") or {}
            nums = collect_numbers(res_obj.get("data"), path="data")
            # summary 里的数字同样来自工具的 data，纳入索引便于匹配四舍五入后的值
            for v, p in collect_numbers(res_obj.get("summary"), path="summary"):
                nums.append((v, p))
            tool_name = rec.get("tool")
            rd = res_obj.get("data") if isinstance(res_obj.get("data"), dict) else {}
            # run_python 的数值打印在 output/stdout 字符串中；read_text 的证据卡文本也含关键数字
            if tool_name == "run_python":
                for key in ("output", "stdout"):
                    txt = rd.get(key)
                    if isinstance(txt, str) and txt:
                        for n in extract_numbers(txt):
                            nums.append((float(n), f"output.{key}"))
            elif tool_name == "read_text":
                bits = []
                if isinstance(rd.get("content"), str):
                    bits.append(rd["content"])
                for mm in rd.get("matches") or []:
                    if isinstance(mm, dict) and isinstance(mm.get("text"), str):
                        bits.append(mm["text"])
                for n in extract_numbers(" ".join(bits)):
                    nums.append((float(n), "read_text"))
            for v, p in nums:
                evidence.append((v, rec["step"], p))
                by_step.setdefault(rec["step"], []).append(v)
        for w in (rec.get("result") or {}).get("warnings") or []:
            all_warnings.append({"step": rec["step"], "tool": rec.get("tool"), "warning": w})

    # ---------- 3. key_results 数值落地 ----------
    grounded = 0
    ungrounded = []
    source_issues = []
    for i, kr in enumerate(key_results):
        if not isinstance(kr, dict):
            ungrounded.append({"index": i, "reason": "key_results 项不是对象"})
            continue
        val = kr.get("value")
        name = kr.get("name", f"item{i}")
        src_step = _parse_step(kr.get("source"))
        if isinstance(val, str):
            try:
                val = float(val.replace(",", "").strip())
            except Exception:
                # 非数值结论（如"是/否"）不要求数值落地
                grounded += 1
                continue
        if not _is_number(val):
            grounded += 1
            continue
        pool = by_step.get(src_step, []) if src_step is not None else [e[0] for e in evidence]
        if not pool:
            # source 指向不存在/无数据的步骤时，退回到全部证据中搜索
            pool = [e[0] for e in evidence]
        if _num_match_any(float(val), pool):
            grounded += 1
            continue
        # 尝试全部步骤
        if _num_match_any(float(val), [e[0] for e in evidence]):
            grounded += 1
            if src_step is not None:
                actual_steps = sorted({s for v, s, _ in evidence if _num_match_any(float(val), [v])})
                source_issues.append(f"{name}: 数值 {val} 存在，但不在标称的 step {src_step}（实际出现在 step {actual_steps}）")
            continue
        ungrounded.append({"name": name, "value": val, "source": kr.get("source")})

    if key_results:
        if ungrounded:
            add("C2", "关键结果数值落地", "fail",
                f"{len(ungrounded)} 个 key_results 数值未在任何成功工具结果中找到："
                + "；".join(f"{u.get('name')}={u.get('value')}" for u in ungrounded[:5]),
                {"ungrounded": ungrounded})
        else:
            add("C2", "关键结果数值落地", "pass", f"{grounded}/{len(key_results)} 个关键结果可在工具结果中溯源")
        if source_issues:
            add("C2b", "数值来源步骤标注", "warn", "；".join(source_issues[:5]))
    else:
        add("C2", "关键结果数值落地", "warn", "未提供 key_results，无法自动核对关键数字的来源")

    # ---------- 4. 答案数字溯源（提示性） ----------
    all_nums = [e[0] for e in evidence]
    kr_nums = []
    for kr in key_results:
        if isinstance(kr, dict):
            v = kr.get("value")
            if _is_number(v):
                kr_nums.append(float(v))
            elif isinstance(v, str):
                kr_nums.extend(extract_numbers(v))
    unmatched = []
    if answer:
        # 去掉 P25/P75 这类分位数标签与 R² 等符号，避免把标签里的数字误当成结论数字
        scan_text = re.sub(r"\b[Pp](?:25|50|75|90|95|99)\b", "", answer)
        scan_text = re.sub(r"\bR\s*2\b", "", scan_text).replace("R²", "")

        def _match_with_unit(num, is_pct):
            """数值溯源匹配：允许百分比与小数互换（3.19% ↔ 0.0319；0.0319 ↔ 3.19）。"""
            for pool in (all_nums, kr_nums):
                if _num_match_any(num, pool):
                    return True
                if is_pct and _num_match_any(num / 100.0, pool):
                    return True
                if not is_pct and abs(num) < 1 and _num_match_any(num * 100.0, pool):
                    return True
            return False

        for m in re.finditer(r"(-?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?)(\s*%)?", scan_text):
            try:
                num = float(m.group(1).replace(",", ""))
            except ValueError:
                continue
            is_pct = bool(m.group(2))
            if num in TRIVIAL_NUMBERS:
                continue
            if 1900 <= num <= 2100 and float(num).is_integer():
                continue
            if _match_with_unit(num, is_pct):
                continue
            # 纯整数且较小（如"3 步""2 组"）忽略
            if float(num).is_integer() and abs(num) <= 20:
                continue
            unmatched.append(num)
    unmatched = sorted(set(unmatched))[:12]
    if unmatched:
        add("C3", "回答中数字溯源", "warn",
            f"（提示项，不扣分）回答中有 {len(unmatched)} 个数字未能在工具结果中直接匹配"
            f"（可能是合理推算/四舍五入/单位换算/表述数字，需人工复核）：{unmatched}", advisory=True)
    else:
        add("C3", "回答中数字溯源", "pass", "回答中的数字均可在工具结果或关键结果中找到对应来源")

    # ---------- 5. 工具使用 ----------
    if ok_records:
        tools_used = [f"{r['tool']}(step {r['step']})" for r in ok_records]
        add("C4", "工具执行记录", "pass", f"成功执行 {len(ok_records)} 个工具：" + ", ".join(tools_used[:10]))
    else:
        if any(k in q_low for k in COMPUTE_KEYWORDS):
            add("C4", "工具执行记录", "fail",
                "问题涉及数据计算/估计，但没有任何成功的工具调用；不能只凭模型记忆给出数值结论")
        else:
            add("C4", "工具执行记录", "warn", "本题没有调用任何工具（概念性问题可接受）")

    # ---------- 6. 计划完整性 ----------
    plan = (memory.plan if memory is not None else []) or []
    if not plan:
        add("C5", "计划与拆解", "warn", "未记录显式计划（plan 为空）")
    else:
        pending = [f"{p['id']}.{p['step']}" for p in plan if p.get("status") == "pending"]
        done_n = sum(1 for p in plan if p.get("status") == "done")
        dropped_n = sum(1 for p in plan if p.get("status") == "dropped")
        if pending:
            add("C5", "计划与拆解", "warn",
                f"计划共 {len(plan)} 步，完成 {done_n} 步，放弃 {dropped_n} 步，仍有 {len(pending)} 步未完成：{pending[:4]}")
        else:
            add("C5", "计划与拆解", "pass", f"计划 {len(plan)} 步全部闭合（完成 {done_n}，放弃 {dropped_n}）")

    # ---------- 7. 假设与局限 ----------
    is_causal = any(k in q_low for k in CAUSAL_KEYWORDS)
    if is_causal and not assumptions:
        add("C6", "识别假设", "fail", "问题涉及因果/计量识别，但 finish.assumptions 为空；必须写明关键识别假设")
    elif assumptions:
        add("C6", "识别假设", "pass", f"已写明 {len(assumptions)} 条假设：" + "；".join(a[:40] for a in assumptions[:3]))
    else:
        add("C6", "识别假设", "warn", "未显式列出假设（非因果问题可接受，但建议说明口径与前提）")

    if limitations:
        add("C7", "局限性说明", "pass", f"已说明 {len(limitations)} 条局限")
    elif is_causal:
        add("C7", "局限性说明", "warn", "涉及因果解释但未说明数据/方法局限（如无法检验平行趋势、排除性约束不可检验等）")

    # ---------- 8. 工具警告是否被回应 ----------
    if all_warnings:
        ans_low = (answer or "").lower()
        mentioned = any(kw in ans_low for kw in CAVEAT_KEYWORDS)
        top = "；".join(f"step {w['step']} {w['tool']}: {truncate(str(w['warning']), 80)}" for w in all_warnings[:3])
        if mentioned:
            add("C8", "工具警告回应", "pass", f"工具返回 {len(all_warnings)} 条警告，最终回答中提及了相关限制/假设")
        else:
            add("C8", "工具警告回应", "warn",
                f"工具返回 {len(all_warnings)} 条警告，但最终回答未提及相关局限/假设。示例：{top}")
    else:
        add("C8", "工具警告回应", "pass", "工具执行过程无警告")

    # ---------- 汇总 ----------
    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] == "warn"]
    # advisory（如 C3 数字溯源提示）只展示、不计入扣分与状态判断
    scored_warns = [c for c in warns if not c.get("advisory")]
    score = max(0, 100 - 30 * len(fails) - 5 * len(scored_warns))
    status = "fail" if fails else ("warn" if scored_warns else "pass")
    report = {
        "status": status, "score": score,
        "checks": checks,
        "errors": [{"id": c["id"], "name": c["name"], "detail": c["detail"]} for c in fails],
        "warnings": [{"id": c["id"], "name": c["name"], "detail": c["detail"]} for c in scored_warns],
        "evidence": {
            "n_tool_steps_ok": len(ok_records),
            "n_evidence_numbers": len(evidence),
            "n_key_results": len(key_results),
            "grounded_key_results": grounded,
            "unmatched_answer_numbers": unmatched,
            "tool_warnings": all_warnings[:10],
        },
    }
    return report


def feedback_text(report):
    """把验证失败项转成给模型的修复提示。"""
    lines = ["【验证未通过 · 请修正后重新提交 finish】"]
    for e in report.get("errors", []):
        lines.append(f"- [{e['id']}] {e['name']}：{e['detail']}")
    if report.get("warnings"):
        lines.append("另外请注意（警告项）：")
        for w in report["warnings"][:5]:
            lines.append(f"- [{w['id']}] {w['name']}：{w['detail']}")
    lines.append("处理方式：若是数值未落地，请回到工具重新计算或把 key_results 换成工具结果中的真实数值并标注正确 step；"
                 "若是缺少假设/计划，请在 finish.args 中补齐 assumptions/limitations/plan_status；"
                 "不要编造数字。")
    return "\n".join(lines)
