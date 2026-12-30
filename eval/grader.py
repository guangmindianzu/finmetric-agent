# -*- coding: utf-8 -*-
"""评分器 v3：按 8 步细分 Rubric 逐项给分，带证据溯源、上游污染（depends_on）与维度汇总。

设计对应「金融计量评分标准框架」：
- 按 S1 识别设计 / S2 数据与样本 / S3 代码与工具 / S4 诊断检验 / S5 核心数值 /
  S6 稳健与深度 / S7 解释与边界 / S8 链条与合规 八个步骤组织；
- 每个得分点是可机器核对的 check（数值容差、关键词、工具字段、链条事件等）；
- depends_on 实现「上游污染原则」：上游步骤失败，下游数值分不给；
- 输出逐项得分、证据位置、维度汇总，写入 grade.json。

v3 客观化口径（防自评虚高）：
1) 数值项双条件：既要「工具计算证据里真的算到」（evidence_scope=computed 的溯源条件不变），
   又要「答案正文或 key_results 真的写对」；只在工具输出里出现过、答案没写或写成相近错值（冲突数值）不算通过；
2) 内容分与过程分拆开：tool_used / min_steps / memory_has / plan_closed / verification / chain_events /
   has_key_results / no_fabrication / artifact_exists 等流水线项计入 process_score，
   `score` 只按内容项（数值/方法/解释，含 keyword/tool_field/answer_*）归一化到 max_score，过程分单列；
3) 关键词项 scope 统一为 answer（不再从 assumptions/limitations 拼接文本里匹配），并移除
   “不能/报告/假设/样本/稳健/检验/回归/系数/聚类/显著/大/小/正/负/影响”等泛化短词。

支持的 check.type：
  numeric / numeric_set / numeric_set_any / numeric_range / answer_numeric_set
  keyword_any / keyword_all / answer_regex
  tool_used / tool_ok / min_steps / has_key_results / tool_field / tool_sequence / artifact_exists
  plan_closed / memory_has / verification / verification_check / chain_events / no_fabrication / manual
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent.trace import load_trace_events, read_json  # noqa: E402
from agent.utils import extract_numbers  # noqa: E402


def _collect(obj, out, path=""):
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return
    if isinstance(obj, (int, float)):
        out.append((float(obj), path))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _collect(v, out, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _collect(v, out, f"{path}[{i}]")


def load_run(run_dir):
    """把一次运行的落盘产物整理成评分证据。"""
    result = read_json(os.path.join(run_dir, "result.json"), {}) or {}
    info = read_json(os.path.join(run_dir, "run.json"), {}) or {}
    memory = read_json(os.path.join(run_dir, "memory.json"), {}) or {}
    events = load_trace_events(run_dir)
    if not events and result.get("events"):
        events = result["events"]

    tool_events = [e for e in events if e.get("type") == "tool_result"]
    ok_tools = [(e.get("data") or {}) for e in tool_events if (e.get("data") or {}).get("ok")]
    all_tools = [(e.get("data") or {}) for e in tool_events]

    # 证据优先级：0=key_results；1=工具计算/汇总结果；2=答案文本。
    # 原始数据预览（inspect 的 head/sample_values、派生表 preview）是输入预览而非计算结果，不计入数值证据。
    evidence_numbers = []   # (value, where, step, priority)
    for d in ok_tools:
        step = d.get("step")
        tool = d.get("tool")
        res = d.get("result") or {}
        vals = []
        _collect(res.get("data"), vals, f"step{step}.{tool}.data")
        _collect(res.get("summary"), vals, f"step{step}.{tool}.summary")
        for v, p in vals:
            if tool in ("inspect_data", "list_files") and any(tag in p for tag in (".head", ".sample_values", ".files")):
                continue
            if any(tag in p for tag in (".preview", ".columns[")) and "coef" not in p and "records" not in p:
                # inspect_data 的列级统计（missing_rate/missing/nunique 等）是计算结果而非原始预览，保留为证据
                if not (tool == "inspect_data" and (".missing_rate" in p or ".missing" in p)):
                    continue
            evidence_numbers.append((v, p, step, 1))
        # run_python 的结果主要打印在 output/stdout 字符串中，需提取其中数字作为计算证据
        if tool == "run_python":
            rd = res.get("data") or {}
            for key in ("output", "stdout"):
                txt = rd.get(key)
                if isinstance(txt, str) and txt:
                    for n in extract_numbers(txt):
                        evidence_numbers.append((float(n), f"step{step}.run_python.{key}", step, 1))
        # read_text 读取的证据卡文本中包含论文数字（概念题可用）
        if tool == "read_text":
            rd = res.get("data") or {}
            bits = []
            if isinstance(rd.get("content"), str):
                bits.append(rd["content"])
            for m in rd.get("matches") or []:
                if isinstance(m, dict) and isinstance(m.get("text"), str):
                    bits.append(m["text"])
            for n in extract_numbers(" ".join(bits)):
                evidence_numbers.append((float(n), f"step{step}.read_text", step, 4))
    key_results = result.get("key_results") or []
    for i, kr in enumerate(key_results):
        if isinstance(kr, dict):
            v = kr.get("value")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                evidence_numbers.append((float(v), f"key_results[{i}]", None, 0))
            elif isinstance(v, str):
                for n in extract_numbers(v):
                    evidence_numbers.append((n, f"key_results[{i}]", None, 0))
    answer = str(result.get("answer") or "")
    for n in extract_numbers(answer):
        evidence_numbers.append((n, "answer", None, 2))

    verification = result.get("verification") or {}
    artifacts = []
    for d in ok_tools:
        artifacts.extend(d.get("artifacts") or [])
        rd = (d.get("result") or {}).get("data") or {}
        if isinstance(rd, dict) and rd.get("output_path"):
            artifacts.append(rd["output_path"])
    return {
        "run_id": info.get("run_id") or os.path.basename(os.path.normpath(run_dir)),
        "run_dir": run_dir,
        "status": info.get("status"),
        "question": info.get("question") or memory.get("question") or "",
        "answer": answer,
        "key_results": key_results,
        "assumptions": result.get("assumptions") or [],
        "limitations": result.get("limitations") or [],
        "verification": verification,
        "memory": memory,
        "events": events,
        "tool_ok": ok_tools,
        "tool_all": all_tools,
        "artifacts": [a for a in artifacts if a],
        "evidence_numbers": evidence_numbers,
        "info": info,
        "result": result,
    }


def _eff_tol(expected, abs_tol, rel_tol):
    """收紧后的容差：相对容差最多 0.2%，绝对容差最多 max(5e-5, 0.2%·|expected|)。
    避免旧版 4%–6% 相对容差 + 0.004~0.006 绝对容差把“另一个系数/CI 端点/另一个模型的 SE”误判为命中。"""
    if expected != 0:
        abs_eff = min(float(abs_tol), max(5e-5, 0.002 * abs(expected)))
        rel_eff = min(float(rel_tol), 0.002)
        return max(abs_eff, rel_eff * abs(expected)), abs_eff
    return min(float(abs_tol), 1e-4), min(float(abs_tol), 1e-4)


def _find_number(expected, evidence_numbers, abs_tol=1e-6, rel_tol=0.0, scope="all", exclude_where=None):
    hits = []
    ex_pats = [re.compile(p) for p in (exclude_where or [])]
    tol, abs_eff = _eff_tol(expected, abs_tol, rel_tol)
    for item in evidence_numbers:
        if len(item) == 4:
            v, where, step, prio = item
        else:
            v, where, step = item
            prio = 1
        if scope == "computed" and prio not in (1, 4):
            continue
        if scope == "key_results" and prio != 0:
            continue
        if scope == "not_answer" and where == "answer":
            continue
        if ex_pats and any(p.search(str(where)) for p in ex_pats):
            continue
        if abs(v - expected) <= tol:
            hits.append({"value": v, "where": where, "step": step, "_prio": prio})
        elif prio < 2:
            for d in range(0, 5):
                if abs(round(v, d) - expected) <= abs_eff:
                    hits.append({"value": v, "where": where, "step": step, "rounded_to": d, "_prio": prio})
                    break
    hits.sort(key=lambda h: h.get("_prio", 1))
    seen, uniq = set(), []
    for h in hits:
        key = (h["where"], h["value"])
        if key not in seen:
            seen.add(key)
            h.pop("_prio", None)
            uniq.append(h)
    return uniq


PROCESS_CHECK_TYPES = {
    "tool_used", "tool_ok", "tool_sequence", "min_steps", "has_key_results", "plan_closed",
    "memory_has", "verification", "verification_check", "chain_events", "no_fabrication",
    "artifact_exists",
}


def _reported_numbers(run):
    """答案正文 + key_results 中出现的数值：期望值必须真正写进交付答案，而不是只在工具输出里出现过。"""
    out = []
    for item in run.get("evidence_numbers", []):
        if len(item) == 4:
            v, where, _step, _prio = item
        else:
            v, where, _step = item
        w = str(where)
        if w.startswith("key_results"):
            out.append(float(v))
    # 答案正文重新抽取：统一 Unicode 负号（−/﹣/－ → -），避免“−0.0089”被当成正数
    ans = str(run.get("answer") or "")
    ans_norm = ans.replace("\u2212", "-").replace("\ufe63", "-").replace("\uff0d", "-")
    out.extend(float(x) for x in extract_numbers(ans_norm))
    return out


def _reported_match(expected, reported, abs_tol, rel_tol):
    """expected 是否在答案/key_results 中被正确写出（支持百分比↔小数互换与四舍五入）。"""
    tol, abs_eff = _eff_tol(expected, abs_tol, rel_tol)
    for a in reported:
        for cand in (a, a / 100.0, a * 100.0):
            if abs(cand - expected) <= tol:
                return True, a
            if expected != 0:
                # 答案按较少小数位四舍五入（如期望 t=1.003、答案写 1.00；期望 −3.3914、答案写 −3.39）
                # 要求答案数字本身小数位不超过 d 位，且严格等于 expected 的 d 位四舍五入值，避免“另一个数恰好接近”的误命中
                for d in range(2, 5):
                    if abs(cand - round(cand, d)) > 1e-9:
                        continue
                    rnd = round(expected, d)
                    if abs(cand - rnd) <= 1e-9 and abs(expected - rnd) <= 0.5 * (10 ** (-d)) + 1e-12:
                        return True, a
    return False, None


def _conflict_values(expected, reported, abs_tol, rel_tol, accepted=None):
    """在答案/key_results 里找出与 expected 相近但明显不符的冲突数值（或符号相反），仅用于失败原因说明。"""
    tol, _ = _eff_tol(expected, abs_tol, rel_tol)
    ok_set = [expected] + [float(x) for x in (accepted or [])]
    near = max(0.05 * abs(expected), 2.0 * tol) if expected != 0 else 2.0 * tol
    bad = []
    for a in reported:
        for cand in (a, a / 100.0, a * 100.0):
            if any(abs(cand - v) <= max(tol, 1e-12) for v in ok_set):
                continue
            if expected != 0 and abs(cand + expected) <= max(tol, 1e-12):
                bad.append(a)
            elif near > 0 and abs(abs(cand) - abs(expected)) <= near:
                bad.append(a)
    return sorted(set(bad))[:4]


def _get_path(obj, path):
    cur = obj
    for tok in str(path).split("."):
        if cur is None:
            return None
        if isinstance(cur, dict):
            if tok in cur:
                cur = cur[tok]
            else:
                return None
        elif isinstance(cur, (list, tuple)):
            try:
                cur = cur[int(tok)]
            except Exception:
                return None
        else:
            return None
    return cur


def _compare(val, op, target):
    try:
        if op in ("<", "<=", ">", ">="):
            val = float(val); target = float(target)
            return {"<": val < target, "<=": val <= target, ">": val > target, ">=": val >= target}[op]
        if op == "==":
            if isinstance(target, (int, float)) and isinstance(val, (int, float)) and not isinstance(val, bool):
                return abs(float(val) - float(target)) <= 1e-9
            return val == target
        if op == "!=":
            return val != target
        if op == "in":
            return val in target
        if op == "abs<=":
            return abs(float(val)) <= float(target)
    except Exception:
        return False
    return False


def _check_tool_field(chk, run):
    tool = chk.get("tool")
    path = chk.get("path")
    op = chk.get("op")
    target = chk.get("value", chk.get("equals"))
    min_count = int(chk.get("min_count", 1))
    matched, seen = [], []
    for d in run["tool_ok"]:
        if tool and d.get("tool") != tool:
            continue
        if chk.get("where_args"):
            args = d.get("args") or {}
            ok_args = all(args.get(k) == v for k, v in chk["where_args"].items())
            if not ok_args:
                continue
        rd = (d.get("result") or {}).get("data")
        val = _get_path(rd, path) if path else rd
        seen.append({"step": d.get("step"), "tool": d.get("tool"), "value": val})
        if chk.get("exists"):
            ok = val is not None
        elif op:
            ok = _compare(val, op, target)
        elif target is not None:
            ok = _compare(val, "==", target)
        else:
            ok = val is not None
        if ok:
            matched.append({"step": d.get("step"), "tool": d.get("tool"), "value": val})
    passed = len(matched) >= min_count
    cond = f"tool={tool}, {path} {op or '=='} {target}" if not chk.get("exists") else f"tool={tool}, {path} 存在"
    reason = (f"命中 {len(matched)} 次（要求≥{min_count}）：{matched[:3]}" if passed
              else f"未满足条件（{cond}）；工具实际返回：{seen[:3] if seen else '未调用该工具'}")
    return passed, reason, {"matched": matched[:5], "seen": seen[:5]}


def _check_item(item, run):
    chk = item.get("check") or {}
    t = chk.get("type", "manual")
    answer = run["answer"]
    low = answer.lower()
    scope = chk.get("evidence_scope", "all")

    if t == "numeric":
        exp = float(chk["expected"])
        abs_tol = float(chk.get("abs_tol", 1e-4)); rel_tol = float(chk.get("rel_tol", 1e-4))
        hits = _find_number(exp, run["evidence_numbers"], abs_tol, rel_tol, scope, chk.get("exclude_where"))
        if not hits:
            return False, f"未在[{scope}]证据中找到 {exp}（容差 abs={abs_tol}, rel={rel_tol}）", {}
        rep_nums = _reported_numbers(run)
        ok_rep, _ = _reported_match(exp, rep_nums, abs_tol, rel_tol)
        if not ok_rep:
            conf = _conflict_values(exp, rep_nums, abs_tol, rel_tol)
            extra = f"；答案中出现相近但冲突的数值 {conf}" if conf else ""
            return False, f"工具计算证据中有 {exp}，但答案正文/key_results 未写出该数值{extra}", {"hits": hits[:5], "reported": False, "conflicts": conf}
        w = hits[0]
        src = f" 来自 {w['where']}" + (f"（step {w['step']}）" if w.get("step") else "")
        return True, f"找到 {exp}（匹配值 {w['value']}{'，四舍五入' if w.get('rounded_to') is not None else ''}）" + src + "；答案已报告", {"hits": hits[:5], "reported": True}

    if t == "numeric_set":
        vals = [float(x) for x in chk["values"]]
        abs_tol = float(chk.get("abs_tol", 1e-4)); rel_tol = float(chk.get("rel_tol", 1e-4))
        rep_nums = _reported_numbers(run)
        missing, unreported, conflicts, found = [], [], {}, []
        for v in vals:
            hits = _find_number(v, run["evidence_numbers"], abs_tol, rel_tol, scope, chk.get("exclude_where"))
            if not hits:
                missing.append(v)
                continue
            ok_rep, _ = _reported_match(v, rep_nums, abs_tol, rel_tol)
            if not ok_rep:
                unreported.append(v)
                c = _conflict_values(v, rep_nums, abs_tol, rel_tol)
                if c:
                    conflicts[str(v)] = c
                continue
            found.append({"expected": v, "where": hits[0]["where"], "value": hits[0]["value"]})
        if not missing and not unreported:
            return True, f"{len(vals)} 个数值全部找到并在答案中报告：{ {str(f['expected']): f['where'] for f in found} }", {"found": found, "reported": True}
        parts = []
        if missing:
            parts.append(f"缺少数值 {missing}（工具证据中未找到）")
        if unreported:
            parts.append(f"答案正文/关键结果未写出 {unreported}" + (f"（出现相近但冲突的数值 {conflicts}）" if conflicts else ""))
        return False, "；".join(parts) + f"；已命中并报告 {[f['expected'] for f in found]}", {"found": found, "missing": missing, "unreported": unreported, "conflicts": conflicts}

    if t == "numeric_set_any":
        # 备选数值组：任一组的全部数值都「计算证据命中 + 答案/key_results 写出」才通过（用于版本/口径不同的等价答案）
        sets = chk.get("sets") or []
        abs_tol = float(chk.get("abs_tol", 1e-4)); rel_tol = float(chk.get("rel_tol", 1e-4))
        all_alt = [float(x) for vals in sets for x in vals]
        rep_nums = _reported_numbers(run)
        best, best_found = None, None
        for vals in sets:
            missing, unreported, conflicts, found = [], [], {}, []
            for v in [float(x) for x in vals]:
                hits = _find_number(v, run["evidence_numbers"], abs_tol, rel_tol, scope, chk.get("exclude_where"))
                if not hits:
                    missing.append(v)
                    continue
                ok_rep, _ = _reported_match(v, rep_nums, abs_tol, rel_tol)
                if not ok_rep:
                    unreported.append(v)
                    c = _conflict_values(v, rep_nums, abs_tol, rel_tol, accepted=all_alt)
                    if c:
                        conflicts[str(v)] = c
                    continue
                found.append({"expected": v, "where": hits[0]["where"], "value": hits[0]["value"]})
            if not missing and not unreported:
                return True, f"备选数值组全部命中并在答案中报告：{found}", {"found": found, "reported": True}
            cand = (missing, unreported, conflicts, found)
            if best is None or (len(missing) + len(unreported)) < (len(best[0]) + len(best[1])):
                best, best_found = cand, found
        missing, unreported, conflicts, found = best
        parts = []
        if missing:
            parts.append(f"缺少数值 {missing}（工具证据中未找到）")
        if unreported:
            parts.append(f"答案正文/关键结果未写出 {unreported}" + (f"（出现相近但冲突的数值 {conflicts}）" if conflicts else ""))
        return False, "各备选组均未完全命中；最接近的一组：" + "；".join(parts) + f"；已命中并报告 {[f['expected'] for f in found]}", {"missing": missing, "unreported": unreported, "conflicts": conflicts, "found": found}

    if t == "numeric_range":
        # 区间命中：每个 [lo, hi] 区间内至少有一个计算证据，且答案/key_results 中也要报告落入该区间的数值
        ranges = chk.get("ranges") or []
        ex_pats = [re.compile(p) for p in (chk.get("exclude_where") or [])]
        rep_nums = _reported_numbers(run)
        missing, unreported, found = [], [], []
        for rg in ranges:
            lo, hi = float(rg[0]), float(rg[1])
            hit = None
            for item in run["evidence_numbers"]:
                if len(item) == 4:
                    v, where, step, prio = item
                else:
                    v, where, step = item; prio = 1
                if scope == "computed" and prio not in (1, 4):
                    continue
                if scope == "key_results" and prio != 0:
                    continue
                if scope == "not_answer" and where == "answer":
                    continue
                if ex_pats and any(p.search(str(where)) for p in ex_pats):
                    continue
                if lo - 1e-12 <= v <= hi + 1e-12:
                    hit = {"value": v, "where": where, "step": step}
                    break
            if not hit:
                missing.append([lo, hi])
                continue
            ok_rep = any(lo - 1e-12 <= cand <= hi + 1e-12 for a in rep_nums for cand in (a, a / 100.0, a * 100.0))
            if not ok_rep:
                unreported.append([lo, hi])
                continue
            found.append({"range": [lo, hi], **hit})
        if not missing and not unreported:
            return True, f"{len(ranges)} 个区间均有证据落入并在答案中报告：{[(f['range'], round(f['value'], 6), f['where']) for f in found]}", {"found": found, "reported": True}
        parts = []
        if missing:
            parts.append(f"缺少区间命中 {missing}")
        if unreported:
            parts.append(f"答案正文/关键结果未报告落入区间 {unreported} 的数值")
        return False, "；".join(parts) + f"；已命中并报告 {[f['range'] for f in found]}", {"found": found, "missing": missing, "unreported": unreported}

    if t == "answer_numeric_set":
        # 要求回答正文中实际列出给定数值（用于检查“完整列出十组结果”这类呈现性要求，不是只从工具结果里核验）
        # 支持百分比/小数互换：回答写 147.28% 等价于 1.4728，写 3.19% 等价于 0.0319
        vals = [float(x) for x in chk.get("values", [])]
        abs_tol = float(chk.get("abs_tol", 1e-4)); rel_tol = float(chk.get("rel_tol", 0.0))

        def _close(a, b):
            tol_b, _ = _eff_tol(b, abs_tol, rel_tol)
            return abs(a - b) <= tol_b

        # 可选：剔除引号内“复述他人/题面”的文字与含指定触发词的整句，避免把引用数字当成自己的计算结果
        ans_text = answer
        if chk.get("strip_quotes"):
            ans_text = re.sub(r"[“\"「『][^”\"」』]*[”\"」』]", " ", ans_text)
        for pat in chk.get("exclude_sentences") or []:
            ans_text = re.sub(r"[^。；\n]*(" + pat + r")[^。；\n]*", " ", ans_text)
        ans_nums = extract_numbers(ans_text)
        hit, missing = [], []
        for v in vals:
            found = any(_close(a, v) or _close(a / 100.0, v) or _close(a * 100.0, v) for a in ans_nums)
            (hit if found else missing).append(v)
        min_count = int(chk.get("min_count", len(vals)))
        kw_missing = []
        for kw in chk.get("require_keywords") or []:
            if not re.search(r"(?<![a-z0-9])" + re.escape(str(kw).lower()) + r"(?![a-z0-9])", low):
                kw_missing.append(kw)
        passed = len(hit) >= min_count and not kw_missing
        reason = (f"回答中命中 {len(hit)}/{len(vals)} 个目标数值（要求≥{min_count}）"
                  + (f"，缺少标签 {kw_missing}" if kw_missing else "")
                  + (f"；未命中数值示例 {missing[:6]}" if missing else ""))
        return passed, reason, {"hits": hit, "missing": missing, "keyword_missing": kw_missing}

    if t in ("keyword_any", "keyword_all"):
        kws = [str(k) for k in chk.get("keywords", [])]
        sc = str(chk.get("scope", "answer"))
        if sc == "all":
            hay = (answer + " " + " ".join(map(str, run.get("assumptions", []))) + " " +
                   " ".join(map(str, run.get("limitations", [])))).lower()
        elif sc == "answer_assumptions":
            hay = (answer + " " + " ".join(map(str, run.get("assumptions", [])))).lower()
        else:
            hay = low
        hits = [k for k in kws if k.lower() in hay]
        ok = bool(hits) if t == "keyword_any" else (len(hits) == len(kws) and len(kws) > 0)
        if ok:
            return True, f"命中关键词 {hits}", {"hits": hits}
        return False, f"未命中关键词（需要{'任一' if t=='keyword_any' else '全部'} {kws}，命中 {hits}）", {"hits": hits}

    if t == "answer_regex":
        pat = str(chk["pattern"])
        flags = re.I if "i" in str(chk.get("flags", "")) else 0
        text = answer + " " + " ".join(map(str, run.get("assumptions", []))) if chk.get("scope") == "all" else answer
        m = re.search(pat, text, flags)
        if m:
            return True, f"正则匹配成功：{m.group(0)[:80]}", {"match": m.group(0)[:120]}
        return False, f"未匹配正则 /{pat}/", {}

    if t in ("tool_used", "tool_ok"):
        tools = [str(x) for x in chk.get("tools", [])]
        min_n = int(chk.get("min", 1))
        used = [d.get("tool") for d in run["tool_ok"]]
        cnt = sum(1 for x in used if x in tools) if tools else len(used)
        ok = cnt >= min_n
        return ok, f"成功调用目标工具 {cnt} 次（要求>={min_n}）：{used}", {"tools_ok": used}

    if t == "tool_sequence":
        seq = [str(x) for x in chk.get("tools", [])]
        used = [d.get("tool") for d in run["tool_ok"]]
        it = iter(used)
        ok = all(any(u == s for u in it) for s in seq)
        return ok, f"目标工具顺序 {seq} {'可按序匹配' if ok else '未能按序匹配'}；实际成功工具序列：{used}", {"tools_ok": used}

    if t == "min_steps":
        n = int(chk.get("n", 1)); cnt = len(run["tool_ok"])
        return cnt >= n, f"成功工具步骤 {cnt}（要求>={n}）", {"steps": cnt}

    if t == "has_key_results":
        n = int(chk.get("n", 1))
        cnt = len([k for k in run["key_results"] if isinstance(k, dict) and k.get("value") is not None])
        return cnt >= n, f"关键结果 {cnt} 条（要求>={n}）", {"n": cnt}

    if t == "tool_field":
        return _check_tool_field(chk, run)

    if t == "artifact_exists":
        arts = run.get("artifacts") or []
        ok = len(arts) >= int(chk.get("min", 1))
        return ok, f"产物 {len(arts)} 个（要求≥{chk.get('min', 1)}）：{arts[:5]}", {"artifacts": arts[:8]}

    if t == "plan_closed":
        plan = (run.get("memory") or {}).get("plan") or []
        if not plan:
            return False, "memory.plan 为空（未记录计划）", {}
        pending = [p.get("id") for p in plan if p.get("status") not in ("done", "dropped")]
        ok = len(pending) == 0 and int(chk.get("min_steps", 1)) <= len(plan)
        return ok, (f"计划 {len(plan)} 步全部闭合（done/dropped）" if ok else f"计划未闭合：pending={pending}，总步数 {len(plan)}"), {"plan": plan}

    if t == "memory_has":
        mem = run.get("memory") or {}
        what = chk.get("what", "facts_min")
        if what == "facts_min":
            n = len(mem.get("facts") or [])
            return n >= int(chk.get("n", 1)), f"memory.facts={n}（要求>={chk.get('n', 1)}）", {"n": n}
        if what == "assumptions_min":
            n = len(mem.get("assumptions") or [])
            return n >= int(chk.get("n", 1)), f"memory.assumptions={n}（要求>={chk.get('n', 1)}）", {"n": n}
        if what == "dataset":
            key = str(chk.get("path", ""))
            ds = mem.get("datasets") or {}
            hit = [k for k in ds if key in k]
            return bool(hit), (f"记忆中含数据字典 {hit[:3]}" if hit else f"记忆数据字典未包含 {key}；已见：{list(ds)[:6]}"), {"datasets": list(ds)[:10]}
        if what == "knowledge":
            topic = str(chk.get("topic", ""))
            ks = mem.get("knowledge_loaded") or []
            return topic in ks, f"已加载知识卡 {ks}", {"knowledge": ks}
        if what == "intermediates":
            n = len(mem.get("intermediates") or {})
            return n >= int(chk.get("n", 1)), f"中间产物记录 {n} 条", {"n": n}
        return False, f"未知 memory_has.what={what}", {}

    if t == "verification":
        allow = chk.get("allow", ["pass", "warn"])
        st = (run.get("verification") or {}).get("status")
        return st in allow, f"Agent 自检状态={st}，允许={allow}", {"status": st}

    if t == "verification_check":
        cid = chk.get("id")
        allow = chk.get("allow", ["pass"])
        checks = (run.get("verification") or {}).get("checks") or []
        hit = next((c for c in checks if c.get("id") == cid), None)
        if hit is None:
            return False, f"自检报告中没有 {cid}", {}
        return hit.get("status") in allow, f"自检项 [{cid}] {hit.get('name')} 状态={hit.get('status')}（允许 {allow}）：{hit.get('detail','')[:120]}", {"status": hit.get("status")}

    if t == "chain_events":
        types = chk.get("types", ["plan", "tool_result", "verification", "final"])
        have = [e.get("type") for e in run["events"]]
        missing = [x for x in types if x not in have]
        min_tools = int(chk.get("min_tool_results", 0))
        n_tools = sum(1 for t_ in have if t_ == "tool_result")
        ok = not missing and n_tools >= min_tools
        return ok, (f"事件类型齐全，tool_result={n_tools}" if ok else f"缺少事件类型 {missing}；tool_result={n_tools}（要求≥{min_tools}）"), {"types": sorted(set(have)), "n_tool_results": n_tools}

    if t == "no_fabrication":
        ev = (run.get("verification") or {}).get("evidence") or {}
        n_kr = int(ev.get("n_key_results", 0) or 0)
        g_kr = int(ev.get("grounded_key_results", 0) or 0)
        vst = (run.get("verification") or {}).get("status")
        ok = (n_kr >= int(chk.get("min_key_results", 1))) and (g_kr == n_kr) and vst in ("pass", "warn")
        return ok, f"key_results 落地 {g_kr}/{n_kr}，自检={vst}（要求全部落地且无捏造）", {"n_key_results": n_kr, "grounded": g_kr}

    if t == "manual":
        return None, "人工评分项（待人工复核）", {}

    return False, f"未知 check.type={t}", {}


def grade(rubric, run):
    items_out = []
    earned_total = 0.0
    max_auto = 0.0
    manual_points = 0.0
    content_earned = content_max = 0.0
    process_earned = process_max = 0.0
    results_by_id = {}
    for item in rubric.get("items", []):
        pts = float(item.get("points", 0))
        chk = item.get("check") or {}
        kind = "process" if chk.get("type") in PROCESS_CHECK_TYPES else "content"
        deps = item.get("depends_on") or []
        if isinstance(deps, str):
            deps = [deps]
        failed_deps = [d for d in deps if results_by_id.get(d) is False or d not in results_by_id]
        if failed_deps:
            passed, reason, data = False, f"上游步骤未通过（上游污染原则）：依赖 {failed_deps} 未通过，本项不得分", {"dependency_failed": failed_deps}
        else:
            passed, reason, data = _check_item(item, run)
        if passed is None:
            earned = None
            manual_points += pts
            if kind == "content":
                content_max += pts
        else:
            max_auto += pts
            earned = pts if passed else 0.0
            earned_total += earned
            if kind == "process":
                process_max += pts
                process_earned += earned
            else:
                content_max += pts
                content_earned += earned
        results_by_id[item.get("id")] = passed
        items_out.append({
            "id": item.get("id"), "step": item.get("step"), "desc": item.get("desc"), "points": pts,
            "kind": kind, "earned": earned, "passed": passed, "reason": reason,
            "check": item.get("check"), "depends_on": deps, "evidence": data,
        })
    steps_meta = rubric.get("steps") or []
    dims = []
    step_ids = [s.get("id") for s in steps_meta] or sorted({i.get("step") for i in items_out if i.get("step")})
    name_map = {s.get("id"): s.get("name", "") for s in steps_meta}
    for sid in step_ids:
        sub = [i for i in items_out if i.get("step") == sid]
        if not sub and not steps_meta:
            continue
        mx = sum(i["points"] for i in sub if i["earned"] is not None)
        got = sum(i["earned"] for i in sub if i["earned"] is not None)
        dims.append({"step": sid, "name": name_map.get(sid, ""), "earned": round(got, 4), "max": round(mx, 4),
                     "n_pass": sum(1 for i in sub if i["passed"] is True), "n_items": len(sub)})
    max_score = float(rubric.get("max_score", sum(float(i.get("points", 0)) for i in rubric.get("items", []))))

    def _norm(earned, mx):
        return round(earned / mx * max_score, 4) if mx > 0 else None

    content_score = _norm(content_earned, content_max)
    process_score = _norm(process_earned, process_max)
    total_score = _norm(earned_total, max_auto) if max_auto > 0 else None
    primary = content_score if content_score is not None else total_score
    content_failed = [i["id"] for i in items_out if i["kind"] == "content" and i["passed"] is False]
    process_failed = [i["id"] for i in items_out if i["kind"] == "process" and i["passed"] is False]

    # ---------- 扣分点 / 待改进 / 对标反馈 ----------
    def _improvement_for(it):
        chk = it.get("check") or {}
        t = chk.get("type", "")
        ev = it.get("evidence") or {}
        desc = it.get("desc") or ""
        if ev.get("dependency_failed"):
            return "上游污染", f"先修复上游依赖项 {ev.get('dependency_failed')}；上游通过后本项才计分。"
        if t in ("numeric", "numeric_set", "numeric_set_any", "numeric_range"):
            if ev.get("conflicts"):
                return "数值冲突", f"答案出现与评分锚点相近但冲突的数值 {ev.get('conflicts')}；核对口径后，在答案正文写出正确锚点（{desc}）。"
            if ev.get("unreported"):
                return "数值未写出", f"工具已算出但答案正文/key_results 未写出 {ev.get('unreported')}；请明确报告（{desc}）。"
            if ev.get("hits") and ev.get("reported") is False:
                return "数值未写出", f"工具已算出 {chk.get('expected')}，但答案正文/key_results 未写出；请按锚点写入答案并说明口径（{desc}）。"
            return "数值未算到", f"用标准工具/代码实际算出并以证据落盘：{desc}；不要只做文字描述或估算。"
        if t == "answer_numeric_set":
            return "数值未列出", f"在答案正文完整列出并标注：{desc}（缺少数值 {ev.get('missing')}，缺标签 {ev.get('keyword_missing')}）。"
        if t in ("keyword_any", "keyword_all"):
            kws = [str(k) for k in (chk.get("keywords") or [])]
            return "要点缺失", f"在答案正文补充该评分点：{desc}（需明确论述；可对照表述：{' / '.join(kws[:6])}）。"
        if t == "tool_field":
            return "工具字段未达标", f"调用工具 {chk.get('tool')} 并检查/报告字段 {chk.get('path')}（要求 {chk.get('op') or '=='} {chk.get('value', '存在')}）：{desc}。"
        if t in ("tool_used", "tool_ok", "tool_sequence"):
            return "工具调用不足", f"按题目要求调用工具 {chk.get('tools') or '（标准工具）'} 并保留成功结果：{desc}。"
        if t in ("min_steps", "has_key_results", "plan_closed", "memory_has", "verification",
                 "verification_check", "chain_events", "no_fabrication", "artifact_exists"):
            return "流程/合规未达标", f"补齐执行链与交付规范：{desc}（{str(it.get('reason') or '')[:80]}）。"
        return "未达标", f"按评分细则补足：{desc}。"

    deductions = []
    for it in items_out:
        if it["passed"] is False:
            cat, act = _improvement_for(it)
            deductions.append({
                "id": it["id"], "step": it.get("step"), "step_name": name_map.get(it.get("step"), ""),
                "kind": it["kind"], "category": cat, "points_lost": round(float(it["points"]), 4),
                "desc": it["desc"], "reason": it["reason"], "improvement": act,
            })
    deductions_sorted = sorted(deductions, key=lambda d: (-d["points_lost"], str(d["id"])))
    improvements = [{"priority": f"P{i + 1}", "id": d["id"], "step": d["step"], "kind": d["kind"],
                     "category": d["category"], "points_lost": d["points_lost"], "improvement": d["improvement"]}
                    for i, d in enumerate(deductions_sorted)]
    content_pct = round(content_earned / content_max * 100, 1) if content_max > 0 else None
    process_pct = round(process_earned / process_max * 100, 1) if process_max > 0 else None
    level = None
    if content_pct is not None:
        level = ("满分" if content_pct >= 99.95 else ("优秀" if content_pct >= 95 else
                 ("良好" if content_pct >= 85 else ("中等" if content_pct >= 70 else "待改进"))))
    dim_fb = []
    for d in dims:
        mx = d["max"] or 0
        got = d["earned"]
        dim_fb.append({"step": d["step"], "name": d["name"], "earned": round(got, 2), "max": round(mx, 2),
                       "pct": round(got / mx * 100, 1) if mx > 0 else None, "lost": round(mx - got, 2)})
    weak_dims = [x for x in sorted(dim_fb, key=lambda x: (-(x["lost"] or 0), str(x["step"]))) if (x["lost"] or 0) > 0]
    benchmark_feedback = {
        "rubric_max": max_score,
        "content": {"earned": round(content_earned, 4), "max": round(content_max, 4), "score": content_score, "pct": content_pct},
        "process": ({"earned": round(process_earned, 4), "max": round(process_max, 4), "score": process_score,
                     "pct": process_pct, "weight": round(process_max / max_auto, 4) if max_auto > 0 else None}
                    if process_max > 0 else None),
        "total": {"earned": round(earned_total, 4), "max": round(max_auto, 4), "score": total_score},
        "level": level,
        "gap_to_full": round(max_score - primary, 4) if primary is not None else None,
        "dimensions": dim_fb,
        "weak_dimensions": weak_dims[:5],
        "failed_count": len(deductions),
        "failed_content_count": len(content_failed),
        "failed_process_count": len(process_failed),
        "anchor_check": [{"id": d["id"], "desc": d["desc"], "reason": d["reason"]}
                         for d in deductions if d["category"] in ("数值未写出", "数值冲突", "数值未算到", "数值未列出")],
    }
    total_lost = round(sum(d["points_lost"] for d in deductions), 2)
    feedback_summary = (
        f"内容 {content_pct if content_pct is not None else '-'}%｜过程 {process_pct if process_pct is not None else '-'}%｜"
        f"对标等级 {level or '-'}｜扣分 {len(deductions)} 项，共失 {total_lost} 分"
        + (f"（内容 {len(content_failed)} 项 / 过程 {len(process_failed)} 项）" if deductions else "")
    )
    v = run.get("verification") or {}
    return {
        "question_id": rubric.get("question_id"), "module": rubric.get("module"),
        "title": rubric.get("title"), "run_id": run["run_id"], "status": run.get("status"),
        "auto_score": round(earned_total, 4), "auto_max": round(max_auto, 4),
        "max_score": max_score, "score": primary,
        "content_score": content_score, "content_earned": round(content_earned, 4), "content_max": round(content_max, 4),
        "process_score": process_score, "process_earned": round(process_earned, 4), "process_max": round(process_max, 4),
        "total_score": total_score,
        "process_weight": round(process_max / max_auto, 4) if max_auto > 0 else None,
        "pending_manual_points": round(manual_points, 4),
        "fully_correct": len(content_failed) == 0,
        "content_failed_ids": content_failed, "process_failed_ids": process_failed,
        "deductions": deductions_sorted,
        "improvements": improvements,
        "benchmark_feedback": benchmark_feedback,
        "feedback_summary": feedback_summary,
        "dimension_scores": dims,
        "items": items_out,
        "chain": {
            "tools_ok": [{"step": d.get("step"), "tool": d.get("tool"), "summary": (d.get("summary") or "")[:200]}
                         for d in run["tool_ok"]],
            "n_tool_steps": len(run["tool_ok"]), "n_events": len(run["events"]),
            "verification_status": v.get("status"), "verification_score": v.get("score"),
            "key_results": run["key_results"], "assumptions": run["assumptions"],
            "limitations": run["limitations"], "artifacts": run.get("artifacts", [])[:10],
            "tokens": (run.get("info") or {}).get("tokens"),
        },
    }


def _fmt_score(v):
    try:
        return f"{float(v):.2f}".rstrip("0").rstrip(".")
    except Exception:
        return str(v)


def format_report(rep):
    lines = [f"题目 {rep.get('question_id')} · {rep.get('title') or ''}   run={rep.get('run_id')}",
             f"内容得分：{rep.get('content_earned')} / {rep.get('content_max')}（折算 {_fmt_score(rep.get('content_score'))} / {_fmt_score(rep.get('max_score'))}）"
             + (f"  待人工 {rep.get('pending_manual_points')} 分" if rep.get("pending_manual_points") else ""),
             (f"过程得分（单列）：{rep.get('process_earned')} / {rep.get('process_max')}（折算 {_fmt_score(rep.get('process_score'))}，权重 {rep.get('process_weight')}）"
              if (rep.get("process_max") or 0) > 0 else "过程得分（单列）：本题无过程项"),
             f"内容+过程合计：{rep.get('auto_score')} / {rep.get('auto_max')}（折算 {_fmt_score(rep.get('total_score'))}）"]
    if rep.get("feedback_summary"):
        lines.append(f"评述：{rep.get('feedback_summary')}")
    # ---- 扣分点 / 待改进 / 对标反馈 ----
    lines.append("")
    lines.append("【扣分点】（内容分/过程分分开计，均为对照评分细则的失分）")
    deds = rep.get("deductions") or []
    if not deds:
        lines.append("  （无：所有可机评项均通过）")
    for d in deds:
        tag = "过程" if d.get("kind") == "process" else "内容"
        lines.append(f"  - [{d.get('id')}][{tag}][{d.get('category')}] {d.get('desc')}（-{d.get('points_lost')} 分）：{d.get('reason')}")
    lines.append("【待改进】（按失分从大到小排序；先修 P1 收益最大）")
    imps = rep.get("improvements") or []
    if not imps:
        lines.append("  （无）")
    for im in imps:
        tag = "过程" if im.get("kind") == "process" else "内容"
        lines.append(f"  {im.get('priority')}（-{im.get('points_lost')} 分）[{im.get('id')}][{tag}] {im.get('improvement')}")
    lines.append("【对标反馈】")
    bm = rep.get("benchmark_feedback") or {}
    if bm:
        c = bm.get("content") or {}; p = bm.get("process") or {}
        lines.append(f"  内容对标：{c.get('earned')}/{c.get('max')} = {c.get('pct')}%｜过程对标：" +
                     (f"{p.get('earned')}/{p.get('max')} = {p.get('pct')}%（权重 {p.get('weight')}）" if p else "无过程项") +
                     f"｜对标等级：{bm.get('level')}｜距满分差 {bm.get('gap_to_full')} 分")
        if bm.get("weak_dimensions"):
            lines.append("  维度短板：" + "；".join(
                f"{w.get('step')} {w.get('name')} {w.get('earned')}/{w.get('max')}（{w.get('pct')}%，-{w.get('lost')}）"
                for w in bm["weak_dimensions"]))
        if bm.get("anchor_check"):
            lines.append("  锚点核对（失败项）：" + "；".join(f"[{a.get('id')}] {a.get('reason')[:90]}" for a in bm["anchor_check"][:4]))
    lines.append("【逐项得分明细】")
    for d in rep.get("dimension_scores", []):
        lines.append(f"  [{d['step']}] {d['name']}：{d['earned']}/{d['max']}（{d['n_pass']}/{d['n_items']} 项通过）")
    for it in rep.get("items", []):
        mark = "✓" if it["passed"] is True else ("✗" if it["passed"] is False else "…")
        e = it["earned"] if it["earned"] is not None else "人工"
        tag = "[过程]" if it.get("kind") == "process" else "[内容]"
        lines.append(f"    {mark} {tag} [{it['id']}] {it['desc']}  ({e}/{it['points']}) — {it['reason']}")
    ch = rep.get("chain", {})
    lines.append(f"  链条：工具步骤 {ch.get('n_tool_steps')}，事件 {ch.get('n_events')}，"
                 f"自检={ch.get('verification_status')}({ch.get('verification_score')})")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="按评分细则给一次运行打分")
    ap.add_argument("--run", required=True, help="运行目录（runs/<run_id>）")
    ap.add_argument("--rubric", required=True, help="评分细则 JSON 文件")
    ap.add_argument("--out", default="", help="评分报告输出路径（默认写入运行目录 grade.json）")
    args = ap.parse_args()
    run = load_run(args.run)
    with open(args.rubric, encoding="utf-8") as f:
        rubric = json.load(f)
    rep = grade(rubric, run)
    out = args.out or os.path.join(args.run, "grade.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    md_out = os.path.splitext(out)[0] + ".md"
    with open(md_out, "w", encoding="utf-8") as f:
        f.write(format_report(rep) + "\n")
    print(format_report(rep))
    print(f"\n评分报告已保存：{out}（可读版：{md_out}）")


if __name__ == "__main__":
    main()
