# -*- coding: utf-8 -*-
"""按独立盲评复核结论修复 best50 中 5 道题的题面/参考答案/评分细则（可重复执行、幂等）。

修复内容：
- I03：修正参考答案/评分细则——旧答案键把“仅年份 FE”误标为“双向 FE”；真双向 FE 为 −0.2346/−0.4428/0.2277、within R²≈0.2519（已用 sec_panel.csv 复算）。
- I01：题面明确三组回归均为不加额外控制变量的单变量回归；细化 rubric 并去掉“复述题面数字”即可通过的漏洞。
- B01：更新 core_answer 为新版数据（n=4,537 等）。
- C01：更新三检验统计量为当前样本/题目定义下的实算值（F=6.8512 已独立复算确认）。
- C05：题面加入“旧版本 0.0151→−0.0563 对照”的显式要求。
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B50 = os.path.join(ROOT, "eval", "best50")
Q_PATH = os.path.join(B50, "questions.jsonl")
RQ_PATH = os.path.join(B50, "run_questions.jsonl")

qs = {}
order = []
for line in open(Q_PATH, encoding="utf-8"):
    if line.strip():
        r = json.loads(line); order.append(r["id"]); qs[r["id"]] = r
rq = {}
for line in open(RQ_PATH, encoding="utf-8"):
    if line.strip():
        r = json.loads(line); rq[r["id"]] = r


def sync_run_question(qid):
    """保持 run_questions.jsonl 中的题面与 question_doc 同步（保留其后的【数据文件与口径说明】等附加段）。"""
    if qid not in rq:
        return
    old_q = rq[qid]["question"]
    # 若 run_questions 以旧 question_doc 开头，则替换前缀；否则逐句替换关键新增段落
    if "口径要求：上述三组回归" in old_q or "版本对照要求：" in old_q or "必须同时包含个体与年份固定效应" in old_q:
        return
    new_q = qs[qid]["question_doc"]
    if new_q in old_q:
        return
    # 找出 run_questions 中 question 相对 question_doc 多出来的尾部说明（按【数据文件与口径说明】切分）
    tail = ""
    for marker in ("\n\n【数据文件与口径说明】", "\n【数据文件与口径说明】"):
        if marker in old_q:
            tail = old_q[old_q.index(marker):]
            break
    rq[qid]["question"] = new_q + tail

# ---------------------------------------------------------------- I03
i03 = qs["I03"]
i03["question_doc"] = i03["question_doc"].replace(
    "模型 2：个体 + 年份双向固定效应（firm 聚类 SE）。",
    "模型 2：个体 + 年份双向固定效应（必须同时包含个体与年份固定效应，不能只加年份 FE；firm 聚类 SE）。")
i03["core_answer"] = (
    "样本同I02，n=2,977（1,300家公司，2021–2023）。模型1 Pooled OLS（firm聚类）：roa_lag 0.7246\\*\\*\\*（0.0377）、"
    "leverage_w −0.0877\\*\\*\\*（0.0198）、log_assets 0.0272\\*\\*\\*（0.0027），R²=0.4970，N=2,977。"
    "模型2 个体+年份双向FE（firm聚类）：roa_lag −0.2346\\*\\*\\*（0.0590）、leverage_w −0.4428\\*\\*\\*（0.0912）、"
    "log_assets 0.2277\\*\\*\\*（0.0448），within R²=0.2519（整体/普通 R²≈0.8914，含个体与年份 dummies），N=2,977。\n"
    "表注：括号内为公司层面聚类标准误；\\*\\*\\*p<0.01（按聚类 p 值）；列2含个体与年份固定效应；普通 R² 与 within R² 不可混用。\n"
    "（版本说明：旧版参考答案把“仅年份 FE”的 roa_lag 0.7307(0.0373)、leverage_w −0.0814(0.0194)、log_assets 0.0264(0.0027)、"
    "within R² 0.5034 误标为“双向FE”；仅年份 FE 不是个体+年份双向FE。真正的 firm+year 双向 FE 会产生 Nickell 偏误，"
    "roa_lag 系数约为 −0.2346，与 C08 的 FE 结果一致；已用 sec_panel.csv 独立复算确认。）"
)
i03["rubric_items_doc"] = [
    {"name": "系数与SE", "points": 4.0,
     "criteria": "模型1 0.7246/0.0377、−0.0877/0.0198、0.0272/0.0027；模型2（个体+年份双向FE）−0.2346/0.0590、−0.4428/0.0912、0.2277/0.0448；6个系数+6个SE对应正确"},
    {"name": "星号与表注", "points": 3.0, "criteria": "星号按聚类p；表注含SE类型、星号、FE、R²"},
    {"name": "within R²", "points": 2.0, "criteria": "模型2报within R²≈0.2519；若另报普通R²应≈0.8914并注明口径（把0.2536等当作普通R²扣0.25）"},
    {"name": "N与格式", "points": 1.0, "criteria": "两列N=2,977；三线表/括号SE"},
]
r_i03 = json.load(open(os.path.join(B50, "rubrics", "I03.json"), encoding="utf-8"))
for it in r_i03["items"]:
    if it["id"] == "S1.1":
        it["desc"] = "模型1/2 的 6 个系数与 6 个聚类 SE 对应正确（0.7246/0.0377、−0.0877/0.0198、0.0272/0.0027；−0.2346/0.0590、−0.4428/0.0912、0.2277/0.0448）"
        it["check"] = {"type": "numeric_set", "values": [0.7246, 0.0377, -0.0877, 0.0198, -0.2346, 0.0590, -0.4428, 0.0912, 0.2277, 0.0448],
                       "abs_tol": 0.0006, "rel_tol": 0.002, "evidence_scope": "computed"}
    elif it["id"] == "S2.2":
        it["desc"] = "within R²：模型2（个体+年份双向FE）报 0.2519；若另报普通 R²≈0.8914 需注明口径"
        it["check"] = {"type": "numeric_set", "values": [0.2519], "abs_tol": 0.003, "rel_tol": 0.01, "evidence_scope": "computed"}
    elif it["id"] == "S3.1":
        it["desc"] = "N 与格式：两列 N=2,977；三线表/括号内为 SE"
        it["check"]["keywords"] = ["2,977", "2977", "三线", "0.4970", "0.2519", "0.8914"]
json.dump(r_i03, open(os.path.join(B50, "rubrics", "I03.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
sync_run_question("I03")

# ---------------------------------------------------------------- I01
i01 = qs["I01"]
if "口径要求：上述三组回归" not in i01["question_doc"]:
    i01["question_doc"] = i01["question_doc"].replace(
        "最终数字输出要求：总效应及聚类 SE；加入 cash_ratio 后的杠杆系数及 SE；a 路径系数；对上述说法的逐条评判。",
        "最终数字输出要求：总效应及聚类 SE；加入 cash_ratio 后的杠杆系数及 SE；a 路径系数；对上述说法的逐条评判。\n"
        "口径要求：上述三组回归均为仅含题面指定变量的单变量回归（总效应与 a 路径只含 leverage_w；加入 cash_ratio_w 的直接效应回归只含 leverage_w 与 cash_ratio_w），"
        "不要自行加入 roa_lag、log_assets 等额外控制变量；若另做加控制变量的稳健性，只能作为附注单列并说明其与题面口径不同。"
        "若自算结果与题面引用的数字不一致，先核对样本、缩尾与控制变量口径，不得直接断言题面数字错误。")
i01["rubric_items_doc"][0]["criteria"] = "总效应−0.0180、直接−0.1104、cash−0.4114、a路径−0.2245；se齐全（三组回归均按题面口径，不含额外控制变量）"
i01["rubric_items_doc"][1]["criteria"] = "+0.0924、比例−5.12；符号/无意义（须为本人实算值，不接受仅复述题面数字）"
r_i01 = json.load(open(os.path.join(B50, "rubrics", "I01.json"), encoding="utf-8"))
for it in r_i01["items"]:
    if it["id"] == "S1.1":
        it["check"] = {"type": "numeric_set", "values": [-0.018, -0.1104, -0.4114, -0.2245], "abs_tol": 0.0006, "rel_tol": 0.001,
                       "evidence_scope": "computed", "exclude_where": ["ci_low", "ci_high", "conf_int"]}
    elif it["id"] == "S1.2":
        it["desc"] = "a×b≈+0.0924、比例≈−5.12，符号相反 / 比例无意义（须为本人实算/打印值）"
        it["check"] = {"type": "numeric_set", "values": [0.0924, -5.12], "abs_tol": 0.0006, "rel_tol": 0.01, "evidence_scope": "computed"}
json.dump(r_i01, open(os.path.join(B50, "rubrics", "I01.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
sync_run_question("I01")

# ---------------------------------------------------------------- B01
b01 = qs["B01"]
b01["core_answer"] = (
    "按 TA = net_income − cfo、以上一年度期末总资产缩放，剔除金融（SIC 6000—6999）与公用事业（SIC 4900—4999），"
    "按年度对缩放变量1%/99%缩尾，分年度估计修正 Jones 模型：\n"
    "TA_t/A_{t−1} = α0(1/A_{t−1}) + α1((ΔRevenue−ΔReceivables)/A_{t−1}) + α2(PPE/A_{t−1}) + ε\n"
    "有效样本 n=4,537，参与估计 4个年度（2020–2023），各年样本量 934、1,114、1,268、1,221。"
    "DA 为残差：均值 0.0000、中位数 0.0139、标准差 0.1434、P25 −0.0442、P75 0.0570、mean|DA| 0.0909、DA>0占比 57.70%；"
    "各年均值|DA|约为 0.0867、0.0980、0.0912、0.0873。若不缩尾，DA 的标准差可放大到 315.18。\n"
    "（版本说明：旧版数据包为 n=4,431、各年 934/1,089/1,232/1,176、sd 0.1400、P75 0.0562、mean|DA| 0.0891、DA>0 57.50%，"
    "已随数据更新；旧版数字仅作版本对照，不再作为参考答案。）"
)

# ---------------------------------------------------------------- C01
c01 = qs["C01"]
old_chain = "模型检验链：F（混合OLS vs 个体FE）= 8.2423（p≈0），Breusch–Pagan LM（混合OLS vs RE）= 3,460.01（p≈0），Hausman（FE vs RE）= 1,776.67（df=4，p≈0）；因此拒绝混合模型和RE，选择双向FE。"
new_chain = (
    "模型检验链（按题目定义“混合 OLS vs 个体 FE”）：F = 6.8512（df1=1,559，df2=2,973，p≈0）；"
    "Breusch–Pagan LM（混合OLS vs RE）= 1,283.93（p≈0）；Hausman（FE vs RE）= 334.72（df=4，p≈0）；因此拒绝混合模型和RE，选择双向FE。"
)
c01["core_answer"] = c01["core_answer"].replace(old_chain, new_chain) + (
    "\n（版本说明：旧版参考答案的三检验 8.2423 / 3,460.01 / 1,776.67 与当前样本及题目定义不一致；"
    "F 检验 6.8512 已按当前数据独立复算确认（混合 OLS vs 个体 FE，df1=1,559、df2=2,973），LM/Hausman 随 RE/方差估计实现略异，以本机 panel_model 输出为准。）"
)
c01["rubric_items_doc"][3]["criteria"] = "F（混合OLS vs 个体FE）、LM、Hausman 三个统计量与p齐全，结论为FE"

# ---------------------------------------------------------------- C05
c05 = qs["C05"]
if "版本对照要求：" not in c05["question_doc"]:
    c05["question_doc"] = c05["question_doc"].replace(
        "最终给出 A、B 两个回归的关键数字（系数保留 4 位小数）。",
        "版本对照要求：请同时报告旧版口径（n=4,594）下 treat 系数由 0.0151（p≈0.73）变为 −0.0563 的符号反转结果，"
        "并与新版（n=4,442）0.0875→0.0866 的变化逐项对照，说明差异来源（样本/口径变化），不能只做定性推测。\n"
        "最终给出 A、B 两个回归的关键数字（系数保留 4 位小数）。")
sync_run_question("C05")

# 写回 questions.jsonl 与 run_questions.jsonl（保持原顺序）
with open(Q_PATH, "w", encoding="utf-8") as f:
    for qid in order:
        f.write(json.dumps(qs[qid], ensure_ascii=False) + "\n")
with open(RQ_PATH, "w", encoding="utf-8") as f:
    for line in open(RQ_PATH, encoding="utf-8"):
        pass
with open(RQ_PATH, "w", encoding="utf-8") as f:
    for qid in order:
        if qid in rq:
            f.write(json.dumps(rq[qid], ensure_ascii=False) + "\n")
print("patched: I01, I03, B01, C01, C05")
for qid in ("I01", "I03", "C05"):
    print(qid, "question_doc tail:", qs[qid]["question_doc"][-160:].replace("\n", " | "))
    print(qid, "run_questions synced:", qs[qid]["question_doc"] in rq[qid]["question"])
