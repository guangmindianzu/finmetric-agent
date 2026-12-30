# -*- coding: utf-8 -*-
"""自我反思与持续学习：
1) 每次运行结束后生成结构化反思（做得好的点、未做好的点及证据、对应评分维度、改进建议）；
2) 从工具错误/自检警告/反思中提炼「可迁移的经验教训」（不保存具体题目答案数字），写入 agent/lessons.jsonl；
3) 下次回答同类问题时按关键词检索并把相关经验注入系统提示，实现"自主吸收改进"。
"""
import json
import os
import re
import threading
import time

from .config import ROOT
from .llm import chat, parse_json_reply
from .utils import now_iso, truncate

LESSONS_PATH = os.path.join(ROOT, "agent", "lessons.jsonl")
_LESSONS_LOCK = threading.Lock()

DIM_RULES = [
    ("C2", "S5/S8", "关键结果数值必须直接来自工具字段或 stdout，并标注实际出现的 step；key_results 控制在 6–15 条最关键数值（主结果、SE、N、R²、关键诊断），不要把手算/派生数字都列进去。"),
    ("C2b", "S8", "key_results 的 source 必须与该数值实际出现的步骤一致，不要把全部数值都写到最后一个 step。"),
    ("C3", "S5/S7", "最终回答中的数字要与工具输出一致；需要派生数字（如占比、差值、年化）时先在工具中打印/计算，避免手算近似导致无法溯源。"),
    ("C4", "S3", "涉及数据计算/估计的问题必须先调用标准工具，不要直接凭记忆作答；标准工具直接支持的分析不要用 run_python 重写。"),
    ("C5", "S1", "首轮给出 3–6 步计划，并在 finish 的 plan_status 中把所有步骤标为 done 或 dropped（放弃需在 thought 说明原因）。"),
    ("C6", "S1/S7", "涉及因果/计量识别的问题必须在 finish.assumptions 写明关键识别假设（平行趋势、排除性约束、CIA、外生性、连续性等）。"),
    ("C7", "S7", "涉及因果解释时在 finish.limitations 写明数据与方法局限（无法检验的假设、样本期、测量误差、外推边界等）。"),
    ("C8", "S4/S7", "工具返回的 warnings（弱工具、事前趋势、fan-out、SMD>0.1、聚类过少、密度检验、带宽敏感等）必须在最终回答中逐条回应，不能忽略。"),
]


def _load_lessons():
    if not os.path.exists(LESSONS_PATH):
        return []
    out = []
    with open(LESSONS_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except Exception:
                    continue
    return out


def save_lessons(lessons):
    tmp = LESSONS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for item in lessons:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    os.replace(tmp, LESSONS_PATH)


def _norm(text):
    return re.sub(r"[\s，。；、,.;:：()（）\"'“”]+", "", str(text)).lower()


def add_lessons(candidates, run_id="", question=""):
    """把新教训合并进 lessons.jsonl：同主题同内容去重、累加 times_seen；限制总量避免 prompt 膨胀。"""
    with _LESSONS_LOCK:
        return _add_lessons_locked(candidates, run_id, question)


def _add_lessons_locked(candidates, run_id="", question=""):
    existing = _load_lessons()
    by_key = {(_norm(x.get("topic", "")) + "|" + _norm(x.get("lesson", ""))[:60]): x for x in existing}
    added = 0
    for c in candidates:
        lesson = str(c.get("lesson") or "").strip()
        topic = str(c.get("topic") or "通用").strip()[:40]
        if len(lesson) < 8:
            continue
        key = _norm(topic) + "|" + _norm(lesson)[:60]
        if key in by_key:
            by_key[key]["times_seen"] = int(by_key[key].get("times_seen", 1)) + 1
            by_key[key]["confidence"] = min(0.99, float(by_key[key].get("confidence", 0.7)) + 0.05)
            continue
        item = {
            "id": f"L{len(existing) + added + 1:03d}", "topic": topic,
            "keywords": [str(k) for k in (c.get("keywords") or []) if str(k).strip()][:10],
            "lesson": lesson[:500], "confidence": float(c.get("confidence", 0.75) or 0.75),
            "source_run": run_id, "created_at": now_iso(), "times_seen": 1,
        }
        existing.append(item)
        by_key[key] = item
        added += 1
    # 保留最近 200 条（按 confidence*times_seen 与时间排序）
    existing = sorted(existing, key=lambda x: (x.get("created_at", ""), x.get("id", "")), reverse=True)[:200]
    save_lessons(existing)
    return added, len(existing)


def relevant_lessons(question, top_k=6):
    lessons = _load_lessons()
    if not lessons:
        return []
    q = str(question or "").lower()

    def score(item):
        s = float(item.get("confidence", 0.7)) * 0.4 + min(int(item.get("times_seen", 1)), 5) * 0.1
        hit = 0
        for kw in item.get("keywords") or []:
            k = str(kw).lower().strip()
            if k and (k in q or (len(k) >= 2 and k.upper() in q.upper())):
                hit += 1
        for tok in re.findall(r"[A-Za-z]{3,}|[\u4e00-\u9fff]{2,}", str(item.get("topic", "")) + " " + str(item.get("lesson", ""))):
            if tok.lower() in q:
                hit += 0.3
        return s + min(hit, 4) * 0.5

    lessons = sorted(lessons, key=score, reverse=True)
    return lessons[:top_k]


def lessons_prompt(question, top_k=6):
    items = relevant_lessons(question, top_k)
    if not items:
        return ""
    lines = ["## 历史自测反思提炼的经验记忆（来自过往运行，请逐条对照避免重犯）"]
    for it in items:
        lines.append(f"- [{it.get('topic', '通用')}] {it.get('lesson', '')}")
    return "\n".join(lines)


def _deterministic_reflection(question, finish_args, verification, tool_records, memory):
    strengths, weaknesses, candidates = [], [], []
    ver = verification or {}
    checks = ver.get("checks", [])
    ok_tools = [r for r in (tool_records or []) if r.get("ok")]
    bad_tools = [r for r in (tool_records or []) if not r.get("ok")]
    if ok_tools:
        strengths.append(f"完成了 {len(ok_tools)} 个成功工具步骤：" + "、".join(f"{r['tool']}(step {r['step']})" for r in ok_tools[:8]))
    if (ver.get("status") == "pass"):
        strengths.append("验证层自检全部通过：关键结果数值全部可溯源、计划闭合、假设与局限完整。")
    elif ver.get("status") == "warn":
        strengths.append(f"验证层自检通过但有 {len(ver.get('warnings', []))} 条警告，已保留可复核记录。")
    # 未通过/警告项 -> 弱点 + 教训
    for c in checks:
        if c.get("status") in ("warn", "fail") and c.get("id") != "C3":
            weaknesses.append({"dimension": "自检", "issue": f"[{c['id']}] {c.get('name')}：{truncate(c.get('detail', ''), 180)}",
                               "evidence": f"verification.checks[{c['id']}]",
                               "fix": next((rule[2] for rule in DIM_RULES if rule[0] == c.get("id")), "按验证反馈补齐后再提交。")})
    for cid, dim, lesson in DIM_RULES:
        hit = next((c for c in checks if c.get("id") == cid and c.get("status") in ("warn", "fail")), None)
        if hit:
            candidates.append({"topic": "自检-" + cid, "keywords": [cid, "自检"], "lesson": lesson, "confidence": 0.85})
    # 工具失败 -> 教训
    for bt in bad_tools[:3]:
        err = (bt.get("result") or {}).get("error") or {}
        msg = truncate(str(err.get("message", "")), 160)
        hint = truncate(str(err.get("hint", "")), 160)
        weaknesses.append({"dimension": "S3 工具契约", "issue": f"调用 {bt['tool']} 失败：{msg}",
                           "evidence": f"trace tool_result step {bt['step']}", "fix": hint or "阅读工具签名与错误提示，修正参数后重试。"})
        candidates.append({"topic": "工具-" + str(bt.get("tool")), "keywords": [str(bt.get("tool")), str(err.get("type", ""))],
                           "lesson": f"调用 {bt.get('tool')} 时需遵守参数契约：{hint or msg}；不要重复同样的错误参数。", "confidence": 0.8})
    # 工具 warnings 是否在回答中提及
    ans = str((finish_args or {}).get("answer") or "")
    warned = []
    for r in ok_tools:
        for w in (r.get("result") or {}).get("warnings") or []:
            warned.append((r["step"], r["tool"], str(w)))
    if warned:
        caveat = ["局限", "假设", "不显著", "不能", "谨慎", "敏感", "稳健", "注意", "未能", "风险", "操纵", "密度", "不平衡", "弱工具"]
        if not any(k in ans for k in caveat):
            weaknesses.append({"dimension": "S7 解释与边界", "issue": f"工具返回 {len(warned)} 条警告，但最终回答未提及相关局限（例：{truncate(warned[0][2], 100)}）",
                               "evidence": "工具 warnings", "fix": "在最终回答的'诊断与稳健性/边界'段落逐条回应工具警告。"})
            candidates.append({"topic": "工具警告回应", "keywords": ["警告", "局限", "稳健"], "confidence": 0.8,
                               "lesson": "最终回答必须逐条回应工具 warnings（弱工具、事前趋势、SMD、密度、带宽敏感、fan-out 等），否则视为忽略重要诊断。"})
    # 计划完成度
    plan = getattr(memory, "plan", None) or []
    if plan:
        done = sum(1 for p in plan if p.get("status") in ("done", "dropped"))
        if done < len(plan):
            weaknesses.append({"dimension": "S1 计划", "issue": f"计划 {len(plan)} 步中仅 {done} 步闭合",
                               "evidence": "memory.plan", "fix": "finish 时用 plan_status 将所有计划步骤标为 done/dropped。"})
    return {"strengths": strengths, "weaknesses": weaknesses, "lessons": candidates}


def _llm_reflection(question, finish_args, verification, tool_records, memory, cfg):
    """用 LLM 做一次元认知反思（只评估过程/完整性，不重新计算数字；失败不影响主流程）。"""
    if (cfg.get("provider") or "") == "mock":
        return None
    ans = str((finish_args or {}).get("answer") or "")
    tool_lines = []
    for r in (tool_records or []):
        tool_lines.append(f"- step {r['step']} {r['tool']} ok={r['ok']}：{truncate(str((r.get('result') or {}).get('summary', '')), 120)}")
    warn_lines = []
    for r in (tool_records or []):
        for w in (r.get("result") or {}).get("warnings") or []:
            warn_lines.append(f"- step {r['step']} {r['tool']}: {truncate(str(w), 140)}")
    ver = verification or {}
    ver_lines = [f"- [{c.get('id')}][{c.get('status')}] {c.get('name')}：{truncate(c.get('detail', ''), 160)}" for c in ver.get("checks", [])]
    prompt = f"""你是严格但建设性的金融计量阅卷/教练。请对下面这次 Agent 作答做「自测反思」，不要重新编造或计算新数字，只基于给定事实评估过程与完整性。

【题目】
{truncate(question, 3000)}

【Agent 最终回答（截取前 4500 字）】
{truncate(ans, 4500)}

【工具执行摘要】
{chr(10).join(tool_lines) or '（无工具）'}

【工具警告】
{chr(10).join(warn_lines) or '（无）'}

【验证层自检】
验证状态：{ver.get('status')}，分数：{ver.get('score')}
{chr(10).join(ver_lines)}

请只输出一个 JSON 对象：
{{
  "strengths": ["做得好的 2–4 点，具体到证据/步骤"],
  "weaknesses": [
    {{"dimension": "S1–S8 之一或'完整性'", "issue": "具体没做好的地方（如漏答某子问、某诊断未报告、某数值未溯源、某假设未写、某稳健性缺失）", "evidence": "来自回答/工具/自检的证据", "fix": "下次如何具体改进"}}
  ],
  "lessons": [
    {{"topic": "经验主题（简短）", "keywords": ["用于未来题目检索的关键词"], "lesson": "可迁移到同类题目的通用操作规则/检查点/表述方式（不要包含本题的具体数值答案）", "confidence": 0.8}}
  ],
  "self_scores": {{"S1": 0-100, "S2": 0-100, "S3": 0-100, "S4": 0-100, "S5": 0-100, "S6": 0-100, "S7": 0-100, "S8": 0-100}}
}}
要求：weaknesses 至少 1 条，尽量指出确实缺失的评分要点（如：是否逐条回答所有子问、是否报告公式/样本量/标准误/诊断/稳健性/经济含义/局限、是否解释零结果、是否把不显著说成显著），避免空泛；lessons 限 1–3 条，必须是可迁移的经验。"""
    cfg2 = dict(cfg)
    cfg2["max_tokens"] = min(int(cfg.get("max_tokens", 4096) or 4096), 1800)
    cfg2["temperature"] = 0.2
    try:
        res = chat([{"role": "user", "content": prompt}], cfg2, max_retries=2)
        obj, err = parse_json_reply(res.get("content") or "")
        if not obj:
            return None
        out = {
            "strengths": [str(x) for x in (obj.get("strengths") or [])][:5],
            "weaknesses": [w for w in (obj.get("weaknesses") or []) if isinstance(w, dict)][:8],
            "lessons": [l for l in (obj.get("lessons") or []) if isinstance(l, dict)][:3],
            "self_scores": obj.get("self_scores") if isinstance(obj.get("self_scores"), dict) else {},
            "usage": res.get("usage"), "model": res.get("model"),
        }
        return out
    except Exception:
        return None


def reflect_and_learn(question, finish_args, verification, tool_records, memory, cfg, run_id):
    """生成反思报告、写入运行时文件与教训库，返回 reflection dict。"""
    det = _deterministic_reflection(question, finish_args, verification, tool_records, memory)
    llm_part = _llm_reflection(question, finish_args, verification, tool_records, memory, cfg)
    strengths = list(det["strengths"])
    weaknesses = list(det["weaknesses"])
    lessons = list(det["lessons"])
    self_scores = {}
    if llm_part:
        for s in (llm_part.get("strengths") or []):
            if s and s not in strengths:
                strengths.append(s)
        for w in (llm_part.get("weaknesses") or []):
            weaknesses.append({"dimension": w.get("dimension", "完整性"), "issue": str(w.get("issue", "")),
                               "evidence": str(w.get("evidence", "")), "fix": str(w.get("fix", ""))})
        for l in (llm_part.get("lessons") or []):
            lessons.append({"topic": l.get("topic", "通用"), "keywords": l.get("keywords") or [],
                            "lesson": l.get("lesson", ""), "confidence": float(l.get("confidence", 0.75) or 0.75)})
        self_scores = llm_part.get("self_scores") or {}
    # 去重 weaknesses
    seen, w_uniq = set(), []
    for w in weaknesses:
        key = _norm(w.get("issue", ""))[:50]
        if key and key not in seen:
            seen.add(key)
            w_uniq.append(w)
    added, total = add_lessons(lessons, run_id=run_id, question=question)
    reflection = {
        "run_id": run_id, "created_at": now_iso(),
        "verification_status": (verification or {}).get("status"),
        "verification_score": (verification or {}).get("score"),
        "strengths": strengths[:6], "weaknesses": w_uniq[:8],
        "lessons": [{"topic": l.get("topic"), "lesson": l.get("lesson")} for l in lessons[:5]],
        "lessons_added": added, "lessons_total": total,
        "self_scores": self_scores,
        "method": "规则+LLM 反思" if llm_part else "规则反思",
    }
    return reflection


def write_reflection_files(run_dir, reflection):
    with open(os.path.join(run_dir, "reflection.json"), "w", encoding="utf-8") as f:
        json.dump(reflection, f, ensure_ascii=False, indent=2)
    lines = ["# 自测反思与改进反馈", "",
             f"- 自检状态：{reflection.get('verification_status')}（{reflection.get('verification_score')}/100）",
             f"- 反思方式：{reflection.get('method')}",
             f"- 本次新增经验 {reflection.get('lessons_added', 0)} 条，经验库累计 {reflection.get('lessons_total', 0)} 条", "",
             "## 做得好的地方", ""]
    lines += [f"- {s}" for s in reflection.get("strengths", [])] or ["- （无）"]
    lines += ["", "## 待改进的问题与对标反馈", ""]
    if reflection.get("weaknesses"):
        for w in reflection["weaknesses"]:
            lines.append(f"- **[{(w.get('dimension') or '')}]** {w.get('issue', '')}")
            if w.get("evidence"):
                lines.append(f"  - 证据：{w['evidence']}")
            if w.get("fix"):
                lines.append(f"  - 改进：{w['fix']}")
    else:
        lines.append("- 未发现明显短板；保持当前流程并继续关注工具警告与边界表述。")
    lines += ["", "## 已吸收的可迁移经验（下次同类题自动注入）", ""]
    if reflection.get("lessons"):
        for l in reflection["lessons"]:
            lines.append(f"- [{l.get('topic')}] {l.get('lesson')}")
    else:
        lines.append("- 本次无新增经验。")
    with open(os.path.join(run_dir, "reflection.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
