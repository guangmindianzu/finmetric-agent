# -*- coding: utf-8 -*-
"""导出中文文件名交付文档：金融计量题（50 题）与 测评标准（100 分 8 步评分细则 + 参考答案）。
输出到项目根目录：金融计量题.md / 金融计量题.docx / 测评标准.md / 测评标准.docx
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUESTIONS = os.path.join(ROOT, "eval", "questions_50.jsonl")
RUBRIC_DIR = os.path.join(ROOT, "eval", "rubrics")

STEP_NAMES = {"S1": "问题理解与计量识别", "S2": "数据与样本构造", "S3": "代码实现与工具调用", "S4": "诊断与前提检验",
              "S5": "核心估计结果与数值准确性", "S6": "稳健性与深度", "S7": "金融经济解释与边界", "S8": "全链路轨迹与合规"}
STEP_DESC = {
    "S1": "写出模型方程/识别策略/假设条件/预期符号或检验思路",
    "S2": "读数、样本筛选、指标口径、键唯一性/匹配率、缩尾与对数等处理",
    "S3": "按契约调用相应工具/代码，形成可复现的派生数据或步骤记录",
    "S4": "统计诊断与前提检验（工具字段核对，不只看文字结论）",
    "S5": "核心数值在容差内命中，且必须来自工具计算证据",
    "S6": "稳健性/深度/对方法与设定敏感性的认识",
    "S7": "经济含义、量级、局限与不能声称的边界",
    "S8": "计划闭合、自检、数值可溯源无捏造、事件链完整、记忆落盘",
}


def load_questions():
    rows = []
    with open(QUESTIONS, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_rubric(qid):
    with open(os.path.join(RUBRIC_DIR, qid + ".json"), encoding="utf-8") as f:
        return json.load(f)


def fmt_num(v):
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v)


def describe_check(chk):
    c = chk or {}
    t = c.get("type")
    if t == "numeric":
        return f"数值匹配 {c.get('expected')}（绝对容差 {c.get('abs_tol')}，相对容差 {c.get('rel_tol')}；证据范围 {c.get('evidence_scope', 'all')}）"
    if t == "numeric_set":
        return f"数值集合全部命中 {c.get('values')}（绝对容差 {c.get('abs_tol')}，相对容差 {c.get('rel_tol')}）"
    if t == "keyword_any":
        return f"答案/假设中出现任一关键词：{c.get('keywords')}（范围 {c.get('scope', 'answer')}）"
    if t == "keyword_all":
        return f"答案/假设中同时出现全部关键词：{c.get('keywords')}"
    if t == "answer_regex":
        return f"答案匹配正则：{c.get('pattern')}"
    if t == "tool_used":
        return f"成功调用工具 {c.get('tools') or '任意工具'} 至少 {c.get('min', 1)} 次"
    if t == "tool_field":
        cond = "字段存在且非空" if c.get("exists") else f"满足 {c.get('op', '==')} {c.get('value')}"
        return f"工具 {c.get('tool')} 返回字段 {c.get('path')} {cond}（至少 {c.get('min_count', 1)} 次）"
    if t == "plan_closed":
        return f"memory.plan 至少 {c.get('min_steps', 1)} 步且全部为 done/dropped"
    if t == "memory_has":
        w = c.get("what")
        if w == "dataset":
            return f"记忆层数据字典包含 {c.get('path')}"
        if w == "facts_min":
            return f"记忆层关键事实 ≥ {c.get('n', 1)} 条"
        if w == "assumptions_min":
            return f"记忆层假设 ≥ {c.get('n', 1)} 条"
        return f"memory_has {w}"
    if t == "verification":
        return f"Agent 自检状态属于 {c.get('allow')}"
    if t == "verification_check":
        return f"Agent 自检项 [{c.get('id')}] 状态属于 {c.get('allow', ['pass'])}"
    if t == "chain_events":
        return f"事件链包含 {c.get('types')}，tool_result ≥ {c.get('min_tool_results', 0)}"
    if t == "no_fabrication":
        return "关键结果全部可在工具结果中溯源（grounded=key_results），且自检为 pass/warn（无捏造数字）"
    if t == "has_key_results":
        return f"key_results 至少 {c.get('n', 1)} 条"
    if t == "artifact_exists":
        return f"产生派生文件/产物至少 {c.get('min', 1)} 个"
    if t == "min_steps":
        return f"成功工具步骤 ≥ {c.get('n', 1)}"
    if t == "tool_sequence":
        return f"成功工具按序出现：{c.get('tools')}"
    if t == "manual":
        return "人工评分项"
    return str(c)


# ============================================================================
# Markdown 导出
# ============================================================================
def export_md(rows):
    # ---------- 金融计量题.md ----------
    L = ["# 金融计量题（50 道）", "",
         "> 配套：金融计量agent（FinMetric Agent）｜评分标准见《测评标准》｜数据与代码见 `workspace/`、`eval/`", "",
         "## 使用说明", "",
         "- 本文件包含 50 道题的完整题面、设计逻辑测试能力与数据文件；参考答案与逐项评分细则见《测评标准》。",
         "- 题型覆盖：描述统计与数据工程（6）、合并/指标与会计应计（8）、面板模型与模型检验（8）、DID/事件研究与动态效应（10）、IV/PSM/合成控制/RDD（8）、资产定价/时间序列/论文诊断（10）。",
         "- 数据来源为 SEC EDGAR、FDIC、美国财政部、美联储、CBOE、Ken French Data Library、世界银行等官方/权威公开数据（下载与派生脚本见 `scripts/`，留痕见 `workspace/data/PROVENANCE.json`、`DERIVED_PROVENANCE.json`）。其中 3 个文件为固定种子校准模拟数据（交错 DID、弱工具、同时政策），题面已注明。",
         "- 所有问题均要求先给出识别/模型设定与数据口径，再给出数值结果、诊断与稳健性、经济解释与边界；数值需来自工具计算证据。", ""]
    cur_mod = None
    for r in rows:
        if r["module"] != cur_mod:
            cur_mod = r["module"]
            L += [f"## 模块 {cur_mod}：{r['module_name']}", ""]
        L += [f"### {r['id']}　{r['title']}", "",
              f"- **难度**：{r['difficulty']}　**类型**：{r['task_type']}　**关联论文**：{', '.join(r['papers'])}",
              f"- **测试能力**：{r['capability_tested']}",
              f"- **设计逻辑**：{r['design_logic']}",
              f"- **数据文件**：{', '.join('`' + d + '`' for d in r['data_files'])}", "",
              "**题目**：", "", r["question"].strip(), ""]
    with open(os.path.join(ROOT, "金融计量题.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))

    # ---------- 测评标准.md ----------
    S = ["# 测评标准（金融计量 Agent · 100 分 8 步评分细则）", "",
         "> 配套：金融计量题（50 道）。本文件给出总体评分框架、计分规则与每一道题的参考答案、关键数字、逐得分点评分细则。", "",
         "## 一、总体评分框架", "",
         "| 步骤 | 名称 | 默认分值 | 概念题分值（F09/F10） | 考察内容 |", "|---|---|---|---|---|"]
    for k in ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"]:
        default = {"S1": 12, "S2": 14, "S3": 12, "S4": 14, "S5": 22, "S6": 8, "S7": 10, "S8": 8}[k]
        concept = {"S1": 18, "S2": 8, "S3": 6, "S4": 16, "S5": 6, "S6": 12, "S7": 22, "S8": 12}[k]
        S.append(f"| {k} | {STEP_NAMES[k]} | {default} | {concept} | {STEP_DESC[k]} |")
    S += ["", "### 计分与判定规则", "",
          "1. **步骤独立分**：每个步骤内部独立完成即可得分；不因某一步全错而全部归零。",
          "2. **数值证据限定**：S5 核心数值默认只认真实工具返回的计算结果（`evidence_scope=computed`，含 `run_python` 打印数字与 `read_text` 证据卡数字），不接受只在最终答案里出现的数字或原始数据预览；小数值（如 p 值）容差按 0.25×期望值封顶，避免误匹配无关数字。",
          "3. **工具字段核对**：诊断项必须能在工具返回字段中找到对应结果（如 `did_estimate.pre_trend_test.p`、`iv_2sls.first_stage`、`psm_match.balance`、`rdd_estimate.main.p`、`garch_model.lb_resid2_q10_p`、`panel_model.tests.*`）。",
          "4. **上游污染原则**：S5 数值项默认依赖 S2 的样本/筛选得分点；若上游样本构造错误，则 S5 数值分不得分（S3 代码结构分仍保留）。",
          "5. **全链路合规（S8）**：计划闭合、最终自检通过、关键结果全部可溯源（无捏造）、事件链 plan→tool_result→verification→final 完整、数据字典与关键事实写入记忆、成功工具步骤 ≥2。",
          "6. **诚实结论**：对零结果/不显著/不可识别/不稳健的题，正确报告「不显著、不能因果、结论不稳健」得分；把不显著说成显著或强行因果，人工复核可扣分。",
          "7. **分值配平**：每题总分精确为 100 分；关键数字为保证可复现，均保留足够有效数字，评分按题面给定容差判定。", "",
          "### 判定方式中文速查", "",
          "- 数值匹配：期望值与工具/关键结果中的数字在容差内相等（允许四舍五入到 0~4 位小数）。",
          "- 数值集合：列出的多个数值都在证据中找到。",
          "- 关键词：答案/假设/局限中出现规定关键词（中文同义表述已尽量列全）。",
          "- 工具字段：某个成功工具返回的 JSON 字段满足比较条件。",
          "- 事件链/计划/记忆：读取运行目录的 trace.jsonl、memory.json、result.json 核对。", "",
          "## 二、逐题评分细则与参考答案", ""]
    for r in rows:
        rb = load_rubric(r["id"])
        S += [f"### {r['id']}　{r['title']}", "",
              f"- **模块**：{r['module']} {r['module_name']}　**难度**：{r['difficulty']}　**关联论文**：{', '.join(r['papers'])}",
              f"- **数据文件**：{', '.join('`' + d + '`' for d in r['data_files'])}",
              f"- **测试能力**：{r['capability_tested']}",
              f"- **设计逻辑**：{r['design_logic']}", "",
              "#### 参考答案", "", r["reference_answer"].strip(), ""]
        if r.get("key_numbers"):
            S += ["**关键数字**：" + "；".join(f"{k}={fmt_num(v)}" for k, v in r["key_numbers"].items()), ""]
        S += ["#### 评分细则（总分 100）", "",
              "| 步骤 | 得分点 | 描述 | 分值 | 判定方式（中文） | 依赖 |", "|---|---|---|---|---|---|"]
        for it in rb["items"]:
            deps = "、".join(it.get("depends_on") or []) or "—"
            desc = str(it["desc"]).replace("|", "\\|")
            chk = describe_check(it["check"]).replace("|", "\\|")
            S.append(f"| {it['step']} {STEP_NAMES.get(it['step'], '')} | {it['id']} | {desc} | {it['points']} | {chk} | {deps} |")
        S += ["", f"**本题步骤分值**：" + "；".join(f"{s['id']} {s['name']} {s['points']}分" for s in rb["steps"]) + "。", ""]
    with open(os.path.join(ROOT, "测评标准.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(S))


# ============================================================================
# Word 导出（python-docx）
# ============================================================================
def add_md_table(doc, headers, rows):
    from docx.shared import Pt
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = h
        for p in hdr[i].paragraphs:
            for run in p.runs:
                run.bold = True
                run.font.size = Pt(9)
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = str(val)
            for p in cells[i].paragraphs:
                for run in p.runs:
                    run.font.size = Pt(8.5)


def add_lines(doc, text, style=None, bold=False):
    for line in str(text).split("\n"):
        line = line.rstrip()
        if not line:
            continue
        p = doc.add_paragraph(style=style) if style else doc.add_paragraph()
        p.add_run(line).bold = bold


def export_docx(rows):
    from docx import Document
    from docx.shared import Pt
    from docx.oxml.ns import qn

    def setup_font(doc):
        style = doc.styles["Normal"]
        style.font.name = "Microsoft YaHei"
        style.font.size = Pt(10)
        style.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        for s in ["Title", "Heading 1", "Heading 2", "Heading 3"]:
            try:
                st = doc.styles[s]
                st.font.name = "Microsoft YaHei"
                st.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
            except Exception:
                pass

    # ----- 金融计量题.docx -----
    doc = Document()
    setup_font(doc)
    doc.add_heading("金融计量题（50 道）", 0)
    add_lines(doc, "配套：金融计量agent（FinMetric Agent）｜评分标准见《测评标准》｜数据、代码与运行记录见项目目录。")
    doc.add_heading("使用说明", 1)
    for t in [
        "1. 本文件包含 50 道题完整题面、设计逻辑（测试什么能力/陷阱在哪）与数据文件；参考答案与逐项评分细则见《测评标准》。",
        "2. 模块分布：描述统计与数据工程 6 题；合并、指标与会计应计 8 题；面板模型与模型检验 8 题；DID/事件研究与动态效应 10 题；IV/PSM/合成控制/RDD 8 题；资产定价、时间序列与论文诊断 10 题。",
        "3. 数据来源为 SEC EDGAR、FDIC、美国财政部、美联储、CBOE、Ken French Data Library、世界银行等官方/权威公开数据，下载与派生脚本在 scripts/，来源与校验见 workspace/data/PROVENANCE.json 与 DERIVED_PROVENANCE.json。3 个校准模拟文件（交错 DID、弱工具、同时政策）已在题面注明。",
        "4. 作答要求：先写研究设计/模型设定与数据口径，再给数值结果、诊断与稳健性、经济解释与边界；关键数值必须来自工具计算并可溯源。",
    ]:
        add_lines(doc, t)
    cur = None
    for r in rows:
        if r["module"] != cur:
            cur = r["module"]
            doc.add_heading(f"模块 {cur}：{r['module_name']}", 1)
        doc.add_heading(f"{r['id']}　{r['title']}", 2)
        for label, val in [("难度 / 类型 / 关联论文", f"{r['difficulty']} / {r['task_type']} / {', '.join(r['papers'])}"),
                           ("测试能力", r["capability_tested"]),
                           ("设计逻辑", r["design_logic"]),
                           ("数据文件", "、".join(r["data_files"]))]:
            p = doc.add_paragraph()
            p.add_run(f"{label}：").bold = True
            p.add_run(val)
        p = doc.add_paragraph()
        p.add_run("题目：").bold = True
        add_lines(doc, r["question"].strip())
        doc.add_paragraph()
    doc.save(os.path.join(ROOT, "金融计量题.docx"))

    # ----- 测评标准.docx -----
    doc = Document()
    setup_font(doc)
    doc.add_heading("测评标准（金融计量 Agent · 100 分 8 步评分细则）", 0)
    add_lines(doc, "配套：金融计量题（50 道）。本文件包含总体评分框架、计分规则，以及每道题的参考答案、关键数字与逐得分点评分细则。")
    doc.add_heading("一、总体评分框架", 1)
    heads = ["步骤", "名称", "默认分值", "概念题分值(F09/F10)", "考察内容"]
    table_rows = []
    for k in ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"]:
        default = {"S1": 12, "S2": 14, "S3": 12, "S4": 14, "S5": 22, "S6": 8, "S7": 10, "S8": 8}[k]
        concept = {"S1": 18, "S2": 8, "S3": 6, "S4": 16, "S5": 6, "S6": 12, "S7": 22, "S8": 12}[k]
        table_rows.append([k, STEP_NAMES[k], default, concept, STEP_DESC[k]])
    add_md_table(doc, heads, table_rows)
    doc.add_heading("计分与判定规则", 2)
    for t in [
        "1. 步骤独立分：每个步骤内部独立完成即可得分；不因某一步全错而全部归零。",
        "2. 数值证据限定：S5 核心数值默认只认真实工具返回的计算结果（evidence_scope=computed，含 run_python 输出数字与 read_text 证据卡数字），不认只在最终答案里出现的数字或原始数据预览；小数值容差按 0.25×期望值封顶，避免误匹配。",
        "3. 工具字段核对：诊断项必须能在工具返回字段中找到对应结果（如 did_estimate.pre_trend_test.p、iv_2sls.first_stage、psm_match.balance、rdd_estimate.main.p、garch_model.lb_resid2_q10_p、panel_model.tests.*）。",
        "4. 上游污染原则：S5 数值项默认依赖 S2 样本/筛选得分点；S2 未通过则 S5 数值分不得分（S3 代码结构分保留）。",
        "5. 全链路合规（S8）：计划闭合、自检通过、关键结果全部可溯源（无捏造）、事件链 plan→tool_result→verification→final 完整、数据字典与关键事实入记忆、成功工具步骤≥2。",
        "6. 诚实结论：零结果/不显著/不可识别/不稳健的题，正确报告「不显著、不能因果、不稳健」得分；过度宣称人工复核可扣分。",
        "7. 分值配平：每题总分精确为 100 分；数值按题面给定容差判定。",
    ]:
        add_lines(doc, t)
    doc.add_heading("二、逐题评分细则与参考答案", 1)
    for r in rows:
        rb = load_rubric(r["id"])
        doc.add_heading(f"{r['id']}　{r['title']}", 2)
        for label, val in [("模块 / 难度 / 关联论文", f"{r['module']} {r['module_name']} / {r['difficulty']} / {', '.join(r['papers'])}"),
                           ("数据文件", "、".join(r["data_files"])),
                           ("测试能力", r["capability_tested"]),
                           ("设计逻辑", r["design_logic"])]:
            p = doc.add_paragraph(); p.add_run(f"{label}：").bold = True; p.add_run(val)
        doc.add_heading("参考答案", 3)
        add_lines(doc, r["reference_answer"].strip())
        if r.get("key_numbers"):
            p = doc.add_paragraph(); p.add_run("关键数字：").bold = True
            p.add_run("；".join(f"{k}={fmt_num(v)}" for k, v in r["key_numbers"].items()))
        doc.add_heading("评分细则（总分 100）", 3)
        trs = []
        for it in rb["items"]:
            deps = "、".join(it.get("depends_on") or []) or "—"
            trs.append([it["step"], it["id"], it["desc"], it["points"], describe_check(it["check"]), deps])
        add_md_table(doc, ["步骤", "得分点", "描述", "分值", "判定方式（中文）", "依赖"], trs)
        add_lines(doc, "本题步骤分值：" + "；".join(f"{s['id']} {s['name']} {s['points']}分" for s in rb["steps"]) + "。")
        doc.add_paragraph()
    doc.save(os.path.join(ROOT, "测评标准.docx"))


def main():
    rows = load_questions()
    assert len(rows) == 50, len(rows)
    export_md(rows)
    export_docx(rows)
    for fn in ["金融计量题.md", "金融计量题.docx", "测评标准.md", "测评标准.docx"]:
        p = os.path.join(ROOT, fn)
        print(fn, round(os.path.getsize(p) / 1024, 1), "KB")


if __name__ == "__main__":
    main()
