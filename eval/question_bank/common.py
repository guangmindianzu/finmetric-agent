# -*- coding: utf-8 -*-
"""题库构建公共工具：评分细则 DSL（8 步 × 100 分）、check 构造器、步骤自动配平。"""

STEP_NAMES = {
    "S1": "问题理解与计量识别",
    "S2": "数据与样本构造",
    "S3": "代码实现与工具调用",
    "S4": "诊断与前提检验",
    "S5": "核心估计结果与数值准确性",
    "S6": "稳健性与深度",
    "S7": "金融经济解释与边界",
    "S8": "全链路轨迹与合规",
}
DEFAULT_WEIGHTS = {"S1": 12, "S2": 14, "S3": 12, "S4": 14, "S5": 22, "S6": 8, "S7": 10, "S8": 8}
CONCEPT_WEIGHTS = {"S1": 18, "S2": 8, "S3": 6, "S4": 16, "S5": 6, "S6": 12, "S7": 22, "S8": 12}

# ---------------- check 构造器 ----------------
def NUM(expected, tol=1e-4, rel=1e-4, scope="computed"):
    return {"type": "numeric", "expected": expected, "abs_tol": tol, "rel_tol": rel, "evidence_scope": scope}

def SET(values, tol=1e-4, rel=1e-4, scope="computed"):
    return {"type": "numeric_set", "values": values, "abs_tol": tol, "rel_tol": rel, "evidence_scope": scope}

def KW(keywords, scope="answer_assumptions"):
    return {"type": "keyword_any", "keywords": keywords, "scope": scope}

def KWA(keywords, scope="answer_assumptions"):
    return {"type": "keyword_all", "keywords": keywords, "scope": scope}

def RE(pattern, flags="i", scope="answer"):
    return {"type": "answer_regex", "pattern": pattern, "flags": flags, "scope": scope}

def TOOL(tools, min_n=1):
    return {"type": "tool_used", "tools": tools, "min": min_n}

def SEQ(tools):
    return {"type": "tool_sequence", "tools": tools}

def TF(tool, path, op=None, value=None, exists=False, min_count=1, where_args=None):
    d = {"type": "tool_field", "tool": tool, "path": path, "min_count": min_count}
    if exists:
        d["exists"] = True
    if op is not None:
        d["op"] = op
        d["value"] = value
    elif value is not None:
        d["value"] = value
    if where_args:
        d["where_args"] = where_args
    return d

def ART(min_n=1):
    return {"type": "artifact_exists", "min": min_n}

def KR(n=1):
    return {"type": "has_key_results", "n": n}

def MINSTEPS(n=2):
    return {"type": "min_steps", "n": n}

def VERIFY(allow=("pass", "warn")):
    return {"type": "verification", "allow": list(allow)}

def VCHECK(cid, allow=("pass",)):
    return {"type": "verification_check", "id": cid, "allow": list(allow)}

def MEM(what="facts_min", n=1, path=None, topic=None):
    d = {"type": "memory_has", "what": what, "n": n}
    if path is not None:
        d["path"] = path
    if topic is not None:
        d["topic"] = topic
    return d

def PLAN_CLOSED(min_steps=2):
    return {"type": "plan_closed", "min_steps": min_steps}

def NOFAB(min_kr=1):
    return {"type": "no_fabrication", "min_key_results": min_kr}

def CHAIN(types=("plan", "tool_result", "verification", "final"), min_tools=2):
    return {"type": "chain_events", "types": list(types), "min_tool_results": min_tools}


S8_STANDARD = [
    ("计划所有步骤闭合（done/dropped），体现计划与拆解", 1, {"type": "plan_closed", "min_steps": 2}),
    ("最终答案通过自检，关键结果全部可溯源（无编造数字）", 1, NOFAB(1)),
    ("完整事件链：plan → tool_result → verification → final", 1, CHAIN(("plan", "tool_result", "verification", "final"), 2)),
    ("关键结果（含诊断统计量）至少 3 条", 1, KR(3)),
    ("记忆层记录了已读取的数据字典", 1, MEM("dataset", path="data")),
    ("记忆层记录了关键事实", 1, MEM("facts_min", n=2)),
    ("Agent 自检状态为 pass 或 warn（未因失败被拒）", 1, VERIFY(("pass", "warn"))),
    ("工具调用成功且形成可复核步骤记录", 1, TOOL([], min_n=2)),
]


def _balance(items, max_points):
    """把相对权重缩放为 max_points，保留 1 位小数并保证总和精确。"""
    rel_sum = sum(i[1] for i in items)
    pts = [round(i[1] / rel_sum * max_points, 1) for i in items]
    diff = round(max_points - sum(pts), 1)
    if diff != 0:
        pts[0] = round(pts[0] + diff, 1)
    return pts


def make_rubric(qid, module, title, specs, weights=None, s5_dep=None, s8_min_tools=2, s8_min_steps=2):
    """specs: {step: [(desc, rel_weight, check, depends_on?)]}；S8 未提供时自动生成标准合规项。"""
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        w.update(weights)
    items = []
    steps = [{"id": k, "name": STEP_NAMES[k], "points": w[k]} for k in ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"]]
    for step in ["S1", "S2", "S3", "S4", "S5", "S6", "S7"]:
        raw = specs.get(step) or []
        if not raw:
            raw = [("完成本步骤要求", 1, KW(["完成"], scope="all"))]
        pts = _balance(raw, w[step])
        for idx, (entry, p) in enumerate(zip(raw, pts), start=1):
            desc, rel, check = entry[0], entry[1], entry[2]
            deps = list(entry[3]) if len(entry) > 3 and entry[3] else []
            if step == "S5" and s5_dep and not deps:
                deps = [s5_dep]
            items.append({"id": f"{step}.{idx}", "step": step, "desc": desc, "points": p, "check": check,
                          "depends_on": deps})
    # S8
    s8_raw = specs.get("S8")
    if not s8_raw:
        s8_raw = []
        for desc, rel, check in S8_STANDARD:
            if check is None:
                check = {"type": "plan_closed", "min_steps": s8_min_steps}
            c = dict(check)
            if c.get("type") == "chain_events":
                c["min_tool_results"] = s8_min_tools
            if c.get("type") == "tool_used":
                c["min"] = s8_min_tools
            if c.get("type") == "plan_closed":
                c["min_steps"] = s8_min_steps
            s8_raw.append((desc, rel, c))
    pts = _balance(s8_raw, w["S8"])
    for idx, (entry, p) in enumerate(zip(s8_raw, pts), start=1):
        desc, rel, check = entry[0], entry[1], entry[2]
        deps = list(entry[3]) if len(entry) > 3 and entry[3] else []
        items.append({"id": f"S8.{idx}", "step": "S8", "desc": desc, "points": p, "check": check, "depends_on": deps})
    total = round(sum(i["points"] for i in items), 2)
    assert abs(total - 100.0) < 0.05, f"{qid} rubric total {total}"
    return {"question_id": qid, "module": module, "title": title, "max_score": 100,
            "steps": steps, "items": items}
