# -*- coding: utf-8 -*-
"""构建 50 道题 + 逐题评分细则 + 出题逻辑说明。

输出：
  eval/questions_50.jsonl        每题一行（题面、参考答案、设计逻辑、数据文件、rubric 路径、关键数字）
  eval/rubrics/<ID>.json         逐题 100 分评分细则（8 步细分）
  eval/出题逻辑与评分标准说明.md   自动汇总的设计逻辑与评分体系说明
运行：python -m eval.question_bank.build
"""
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from eval.question_bank import mod_ab, mod_cd, mod_ef  # noqa: E402
from eval.question_bank.common import STEP_NAMES, DEFAULT_WEIGHTS, make_rubric  # noqa: E402

EVAL_DIR = os.path.join(ROOT, "eval")
RUBRIC_DIR = os.path.join(EVAL_DIR, "rubrics")
os.makedirs(RUBRIC_DIR, exist_ok=True)

MODULE_NAMES = {
    "A": "描述统计与数据工程",
    "B": "合并、指标构造与会计应计",
    "C": "面板模型与模型检验",
    "D": "DID、事件研究与动态效应",
    "E": "IV / PSM / 合成控制 / RDD",
    "F": "资产定价、时间序列与论文诊断",
}


def validate_question(q, rubric):
    errs = []
    ids = {it["id"] for it in rubric["items"]}
    for it in rubric["items"]:
        for d in it.get("depends_on") or []:
            if d not in ids:
                errs.append(f"depends_on {d} 不存在")
        t = (it.get("check") or {}).get("type")
        if t not in {"numeric", "numeric_set", "answer_numeric_set", "keyword_any", "keyword_all", "answer_regex",
                     "tool_used", "tool_ok",
                     "tool_sequence", "min_steps", "has_key_results", "tool_field", "artifact_exists", "plan_closed",
                     "memory_has", "verification", "verification_check", "chain_events", "no_fabrication", "manual"}:
            errs.append(f"未知 check type {t}")
    total = sum(it["points"] for it in rubric["items"])
    if abs(total - 100) > 0.05:
        errs.append(f"rubric 总分 {total} != 100")
    for k in ("id", "module", "title", "capability", "design_logic", "data_files", "question", "reference_answer", "specs"):
        if not q.get(k):
            errs.append(f"缺少字段 {k}")
    return errs


def main():
    all_q = mod_ab.QUESTIONS + mod_cd.QUESTIONS + mod_ef.QUESTIONS
    print(f"loaded questions: {len(all_q)}")
    mods = Counter(q["module"] for q in all_q)
    print("modules:", dict(sorted(mods.items())))
    ids = [q["id"] for q in all_q]
    assert len(ids) == len(set(ids)), "重复题号"
    assert len(all_q) == 50, f"题目数量 {len(all_q)} != 50"

    records = []
    problems = []
    for q in all_q:
        title = q["title"]
        rubric = make_rubric(q["id"], q["module"], title, q["specs"], weights=q.get("weights"),
                             s5_dep=q.get("s5_dep"), s8_min_tools=q.get("s8_min_tools", 2),
                             s8_min_steps=q.get("s8_min_steps", 2))
        errs = validate_question(q, rubric)
        if errs:
            problems.append((q["id"], errs))
        rpath = os.path.join(RUBRIC_DIR, f"{q['id']}.json")
        with open(rpath, "w", encoding="utf-8") as f:
            json.dump(rubric, f, ensure_ascii=False, indent=2)
        rec = {
            "id": q["id"], "module": q["module"], "module_name": MODULE_NAMES[q["module"]],
            "task_type": q.get("task_type", ""), "difficulty": q.get("difficulty", ""),
            "papers": q.get("papers", []), "title": title,
            "capability_tested": q["capability"], "design_logic": q["design_logic"],
            "data_files": q["data_files"], "question": q["question"],
            "reference_answer": q["reference_answer"], "key_numbers": q.get("key_numbers", {}),
            "rubric_path": f"eval/rubrics/{q['id']}.json",
        }
        records.append(rec)

    if problems:
        print("VALIDATION PROBLEMS:")
        for pid, errs in problems:
            print(" ", pid, errs)
        raise SystemExit(1)

    qpath = os.path.join(EVAL_DIR, "questions_50.jsonl")
    with open(qpath, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("saved", qpath, "rubrics:", len(os.listdir(RUBRIC_DIR)))

    # ---------------- 出题逻辑与评分标准说明（自动汇总） ----------------
    lines = ["# 50 道评测题：出题逻辑、能力映射与评分标准说明", "",
             "> 生成方式：`python -m eval.question_bank.build`。本文件由题库元数据自动汇总，保证与 `eval/questions_50.jsonl`、`eval/rubrics/*.json` 完全一致。", "",
             "## 一、总体设计逻辑", "",
             "评测目标不是「考模型背没背过计量结论」，而是检验一个金融计量 Agent 能否完成**理论识别 → 数据处理 → 代码/工具实现 → 统计诊断 → 结果解释 → 全链路合规**的复合任务（对应评分框架的六维 + 轨迹维度）。50 道题按两条主线交叉设计：", "",
             "1. **常见测评问题全范围**：描述统计、数据合并、指标构造、Abnormal 收益、OLS/Panel OLS/FE/RE 与模型检验、控制变量、IV、DID、事件研究、PSM、合成控制、RDD、盈余管理、时间序列与资产定价。",
             "2. **顶刊论文实证部分（JF/JFE 2026 共 50 篇提炼）**：把论文中的识别策略/实证陷阱转化为可在真实官方数据上执行的任务（如 P037 的事件研究过度拒绝 → D03/F09；P001 的连续 DiDiD → D04/D05/F10；P018/P007 的银行/应计研究 → A02/B01/C04/E03；P010 的资产门槛 → E06/E07；P015/P033/P048 的利率与波动 → F04–F08）。", "",
             "### 数据来源（全部官方/权威公开渠道，脚本可复现下载）", "",
             "| 数据 | 来源 | 用途 |", "|---|---|---|",
             "| SEC XBRL Frames + sub.txt SIC | 美国证监会（data.sec.gov / sec.gov DERA） | 公司面板、应计、IV、面板 FE |",
             "| FDIC BankFind API | 美国联邦存款保险公司 | 银行描述统计、合并、PSM、DID、RDD、模型选择 |",
             "| U.S. Treasury Daily Par Yield Curve | 美国财政部 | 利率事件研究、单位根、协整、预测回归 |",
             "| CBOE VIX History | 芝加哥期权交易所 | 波动率、VAR/Granger |",
             "| FOMC 日历（历史页/日历页） | 美联储理事会 | 事件研究（D01–D03, D09–D10） |",
             "| Kenneth R. French Data Library | 达特茅斯学院官方学术数据库 | 因子回归、Fama-MacBeth、滚动 Beta、事件研究行业组合 |",
             "| World Bank Open Data API | 世界银行 | 跨国面板、合并、交互项、合成控制 |", "",
             "其中 3 个文件为**校准模拟数据**（固定随机种子、明确标注）：`sim_staggered_did.csv`（交错 DID 异质性效应）、`sim_weak_iv.csv`（弱工具）、`sim_concurrent_policy.csv`（同期完全重合政策）；其余均为真实官方数据或其可复现派生（见 `workspace/data/PROVENANCE.json`、`DERIVED_PROVENANCE.json`）。", "",
             "### 为什么这些题「难」且能区分 Agent", "",
             "- **多步串联**：每题至少 2–4 个工具步骤（体检→筛选/缩尾→构造→估计→诊断→稳健性），不是一次问答能完成。",
             "- **真实数据陷阱**：极端值、缺失非随机、匹配后行数膨胀、NIM 字段是金额、high 虚拟变量被 FE 吸收、门槛处样本稀少、同事件日横截面相关、弱工具、完全共线等。",
             "- **要求诚实结论**：多道题的核心结果是「不显著/不能拒绝/不可识别/不稳健」（D04, D05, D08, E04, E06, E07, E08, F03, F05, F08），奖励正确报告零结果与边界，惩罚把不显著说成显著或强行因果。",
             "- **过程可审计**：评分细则 100 分中 S8（全链路合规）8 分与各步证据要求（数值必须来自工具计算证据、诊断必须由工具字段核对）使「只给一段答案」的通用聊天 Agent 难以拿高分，而具备契约工具、验证层、记忆层与事件流记录的 Harness 能自然拿满。", "",
             "## 二、模块、题号与能力映射", ""]

    for m in ["A", "B", "C", "D", "E", "F"]:
        rs = [r for r in records if r["module"] == m]
        lines.append(f"### 模块 {m}：{MODULE_NAMES[m]}（{len(rs)} 题）")
        lines.append("")
        lines.append("| 题号 | 难度 | 关联论文 | 题目 | 测试能力 |")
        lines.append("|---|---|---|---|---|")
        for r in rs:
            lines.append(f"| {r['id']} | {r['difficulty']} | {', '.join(r['papers'])} | {r['title']} | {r['capability_tested']} |")
        lines.append("")
        for r in rs:
            lines.append(f"**{r['id']} · {r['title']}**  ")
            lines.append(f"- 设计逻辑：{r['design_logic']}")
            lines.append(f"- 数据：{', '.join('`'+d+'`' for d in r['data_files'])}  ")
            lines.append(f"- 判分关键：{', '.join(f'{k}={v}' for k, v in list(r['key_numbers'].items())[:8])}")
            lines.append("")

    lines += ["## 三、评分标准（在既有 6+1 维框架上的完善）", "",
              "### 3.1 八个步骤与默认权重（总分 100）", "",
              "| 步骤 | 名称 | 默认分值 | 语义 |", "|---|---|---|---|"]
    for k in ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"]:
        desc = {"S1": "识别/模型设定/假设/公式", "S2": "读数与样本筛选、指标构造、匹配与口径", "S3": "工具/代码执行与可复现产物",
                "S4": "统计诊断与前提检验（工具字段核对）", "S5": "核心数值容差匹配（必须来自工具计算证据）",
                "S6": "稳健性/深度/对手法敏感性的认识", "S7": "经济含义、量级、不能声称的边界",
                "S8": "计划闭合、自检、数值落地、事件链完整、记忆层证据"}[k]
        lines.append(f"| {k} | {STEP_NAMES[k]} | {DEFAULT_WEIGHTS[k]} | {desc} |")
    lines += ["", "概念型论文诊断题（F09/F10）把权重向 S1 识别、S4 诊断、S7 解释倾斜（18/16/22），并将 S8 设为 12 分，强调证据卡阅读与逐条论证。", "",
              "### 3.2 相比原框架的增强点", "",
              "1. **每道题 25–35 个可机判得分点**：把每个 Step 再拆成 3–15 个 check（数值容差、数值集合、关键词、正则、工具字段、工具序列、产物、记忆、事件链等），实现「像数学题按步骤给分」。",
              "2. **数值证据范围限定**：S5 数值检查默认 `evidence_scope=computed`，只认工具返回的计算结果（`stepN.tool.data/summary`），不认仅在答案里出现的数字或原始数据预览——防止凭记忆写数字。",
              "3. **工具字段核对（tool_field）**：诊断结论必须来自真实工具字段（例如 `did_estimate.pre_trend_test.p`、`iv_2sls.first_stage`、`psm_match.balance`、`rdd_estimate.main.p`、`garch_model.lb_resid2_q10_p`、`panel_model.tests.*`），不能只写在文字里。",
              "4. **上游污染原则（depends_on）**：S5 核心数值默认依赖 S2 的样本/筛选检查项；若样本构造项失败，S5 全部不得分（但 S3 代码结构分仍保留）。",
              "5. **全链路合规（S8）**：计划闭合、自检通过、key_results 全部可溯源（no fabrication）、事件链 plan→tool_result→verification→final 完整、数据字典与关键事实写入记忆、工具步骤 ≥2 且成功——这是本 Harness 的天然优势，也是「别家 Agent 难拿高分」的主要来源。",
              "6. **诚实结论奖励**：多个零结果/不可识别/不稳健题把「正确报告不显著/不能因果」设为 S7 得分点，把「过度宣称」留给人工复核扣分（可扩展 LLM-as-judge 的负分项）。", "",
              "### 3.3 评分器输出", "",
              "`eval/grader.py` 读取运行目录（trace/memory/result/answer）逐项给出：得分、是否通过、证据位置（如 `key_results[0]` 或 `step2.did_estimate.data.estimate`）、依赖失败原因，并输出 `dimension_scores`（S1–S8 分步汇总）。批量运行器 `eval/runner.py` 直接支持 `eval/questions_50.jsonl`。", "",
              "## 四、使用方式", "",
              "```powershell",
              "# 构建题库与细则",
              "..\\.venv\\Scripts\\python.exe -m eval.question_bank.build",
              "# 批量评测（需在 config.json 配置 DeepSeek API Key；先用单题验证）",
              "..\\.venv\\Scripts\\python.exe -m eval.runner --questions eval\\questions_50.jsonl --out eval\\results --limit 5",
              "# 对某次运行按 rubric 打分",
              "..\\.venv\\Scripts\\python.exe -m eval.grader --run runs\\<run_id> --rubric eval\\rubrics\\A01.json",
              "```", ""]
    md_path = os.path.join(EVAL_DIR, "出题逻辑与评分标准说明.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("saved", md_path)
    print("questions per difficulty:", dict(Counter(r["difficulty"] for r in records)))
    print("papers covered:", len({p for r in records for p in r["papers"]}), sorted({p for r in records for p in r["papers"]})[:15], "...")


if __name__ == "__main__":
    main()
