# -*- coding: utf-8 -*-
"""第二轮修复（optimized_v2 复测后）：同步 D03/H02 锚点、为 E03/E04/G08/G11 的“容差带/新旧双口径”改为
numeric_set_any / numeric_range 检查，并补充核心答案说明。可重复执行（幂等）。"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B50 = os.path.join(ROOT, "eval", "best50")
Q_PATH = os.path.join(B50, "questions.jsonl")
rq = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(B50, "run_questions.jsonl"), encoding="utf-8") if l.strip()}
qs = {}
order = []
for line in open(Q_PATH, encoding="utf-8"):
    if line.strip():
        r = json.loads(line); order.append(r["id"]); qs[r["id"]] = r


def load_rule(qid):
    return json.load(open(os.path.join(ROOT, rq[qid]["rubric"]), encoding="utf-8"))


def save_rule(qid, rb):
    json.dump(rb, open(os.path.join(ROOT, rq[qid]["rubric"]), "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def item(rb, iid):
    for it in rb["items"]:
        if it["id"] == iid:
            return it
    raise KeyError(iid)


# ---------------------------------------------------------------- D03（当前数据：fomc 203 → 可用 200、9,800 观测，已独立复算）
qs["D03"]["core_answer"] = (
    "当前数据包 fomc_dates.csv 共 203 个 FOMC 会议日（2000-01-01 至 2024-12-31）；按市场模型（估计窗[-120,-11]、事件窗[-1,+1]）"
    "首个 3 个事件（2000-02-02、2000-03-21、2000-05-16）因估计窗不足被跳过（skipped.short_est=3，共 147 个行业-事件观测），"
    "实际可用事件 200 个、有效行业-事件观测 9,800 个（=200×49）。平均 CAR −0.000101（中位数 −0.0000146）；"
    "事件层面聚合 t = −0.2371（df=199，p=0.8128）；朴素 t = −0.4875；平均 beta = 0.9719（已用 ff49_industry_daily.csv 与 ff_factors_daily.csv 独立复算确认）。"
    "两者差异来自同一事件日 49 个行业共同受宏观冲击、行业 CAR 高度相关（平均相关约 0.064，事件均值方差约为独立假设的 2.06 倍）："
    "事件层面 t 以「事件」为独立单元；朴素 t 把 9,800 个观测当独立样本，低估标准误、t 绝对值被放大（约 2 倍），导致过度拒绝。\n"
    "（版本说明：旧版参考答案曾出现 194/9,506 与 195/192/9,408 等数字，均系旧版 fomc_dates 或旧版行情数据口径；当前数据以 203/200/9,800 为准。）"
)
qs["D03"]["rubric_items_doc"] = [
    {"name": "事件数与观测数", "points": 3.0, "criteria": "请求 203 个、可用 200 个、跳过 3 个事件（147 个行业-事件观测，原因 short_est）、有效观测 9,800"},
    {"name": "平均 CAR 与中位数", "points": 2.0, "criteria": "平均 CAR≈−0.000101、中位数≈−0.0000146"},
    {"name": "事件层面 t 与朴素 t", "points": 3.0, "criteria": "事件层面聚合 t≈−0.237（p≈0.813）、朴素 t≈−0.488；解释差异来源"},
    {"name": "平均 beta 与机制解释", "points": 1.0, "criteria": "平均 beta≈0.972；同日行业相关导致不独立"},
    {"name": "P037 证据卡与诚实性", "points": 1.0, "criteria": "概括 Var(b̂−e) 分解/混淆事件与至少两种解决思路；不把不显著说成无效应"},
]
rb = load_rule("D03")
for iid, vals, at, rt, desc in [
    ("S2.1", [203, 200, 9800], 0, 0, "报告请求 203 个事件、实际可用 200 个、有效观测 9,800 个（跳过 3 个事件/147 个行业-事件）"),
    ("S4.1", [9800, 0.9719], 0.002, 0.002, "报告有效观测 9,800 与平均 beta≈0.9719"),
    ("S5.1", [-0.2371, 0.8128], 0.002, 0.002, "事件层面 t≈−0.2371（p≈0.8128）"),
    ("S5.2", [-0.4875], 0.002, 0.002, "朴素 t≈−0.4875"),
    ("S5.3", [-0.000101, 0.9719], 0.00005, 0.002, "平均 CAR≈−0.000101、平均 beta≈0.9719"),
    ("S5.4", [200, 9800], 0, 0, "实际事件 200、观测 9,800、跳过 3 个事件/147 个观测"),
]:
    it = item(rb, iid)
    it["desc"] = desc
    ch = it["check"]
    ch["values"] = vals; ch["abs_tol"] = at; ch["rel_tol"] = rt; ch["evidence_scope"] = "computed"
save_rule("D03", rb)

# ---------------------------------------------------------------- E03（容差带/新旧双口径）
rb = load_rule("E03")
item(rb, "S5.2")["check"] = {"type": "numeric_set_any", "sets": [[0.1275], [0.1257]], "abs_tol": 0.0008, "rel_tol": 0.003, "evidence_scope": "computed"}
item(rb, "S5.3")["check"] = {"type": "numeric_set_any", "sets": [[0.0452], [0.0416]], "abs_tol": 0.0008, "rel_tol": 0.003, "evidence_scope": "computed"}
item(rb, "S5.4")["check"] = {"type": "numeric_set_any", "sets": [[0.0043], [-0.009], [-0.0090]], "abs_tol": 0.0004, "rel_tol": 0.003, "evidence_scope": "computed"}
save_rule("E03", rb)

# ---------------------------------------------------------------- E04
rb = load_rule("E04")
item(rb, "S5.2")["check"] = {"type": "numeric_range", "ranges": [[46, 46], [0.0005, 0.0020], [0.79, 0.89]], "evidence_scope": "computed"}
item(rb, "S5.3")["check"] = {"type": "numeric_set_any",
                             "sets": [[-0.1695, -0.1578, 0.1317], [-0.1629, -0.152, 0.0873], [-0.163, -0.152, 0.087]],
                             "abs_tol": 0.001, "rel_tol": 0.004, "evidence_scope": "computed"}
save_rule("E04", rb)

# ---------------------------------------------------------------- G08（当前数据 VIX 全样本均值 19.79/sd 8.24；对齐样本 19.7937/8.2740；corr 0.7225；RV21 16.6517）
rb = load_rule("G08")
item(rb, "S4.1")["check"] = {"type": "numeric_set_any",
                             "sets": [[19.7937, 8.2740], [19.7904, 8.2371], [19.94, 7.95]],
                             "abs_tol": 0.05, "rel_tol": 0.004, "evidence_scope": "computed"}
item(rb, "S4.1")["desc"] = "报告 VIX 与 RV21 的均值/标准差（当前数据：VIX≈19.79/8.27，RV21≈16.65；旧版 19.94/7.95 亦可）"
item(rb, "S4.2")["check"] = {"type": "numeric_set_any", "sets": [[0.7225], [0.7309]], "abs_tol": 0.002, "rel_tol": 0.004, "evidence_scope": "computed"}
item(rb, "S4.2")["desc"] = "VIX 与前瞻 RV21 的相关系数≈0.72（旧版 0.7309 亦可）"
item(rb, "S5.1")["check"] = {"type": "numeric_set_any", "sets": [[16.6517], [16.65]], "abs_tol": 0.05, "rel_tol": 0.004, "evidence_scope": "computed"}
item(rb, "S5.1")["desc"] = "RV21 均值约 16.65（当前数据 16.6517）"
save_rule("G08", rb)

# ---------------------------------------------------------------- G11（n≈45,837–45,930 两种口径；当前实跑 45,930 一套值）
rb = load_rule("G11")
item(rb, "S2.1")["check"] = {"type": "numeric_set_any", "sets": [[45837], [45930]], "abs_tol": 200, "rel_tol": 0.001, "evidence_scope": "computed"}
item(rb, "S4.1")["check"] = {"type": "numeric_set_any", "sets": [[0.0139, -0.0202], [0.0141, -0.0203]], "abs_tol": 0.0006, "rel_tol": 0.003, "evidence_scope": "computed"}
item(rb, "S5.1")["check"] = {"type": "numeric_set_any", "sets": [[-0.0007, 0.0813], [-0.0007, 0.0816]], "abs_tol": 0.0005, "rel_tol": 0.002, "evidence_scope": "computed"}
item(rb, "S5.2")["check"] = {"type": "numeric_set_any",
                             "sets": [[0.0139, 0.1388, 0.0793], [0.0141, 0.1408, 0.0796]],
                             "abs_tol": 0.0005, "rel_tol": 0.002, "evidence_scope": "computed"}
item(rb, "S5.3")["check"] = {"type": "numeric_set_any", "sets": [[0.0306, 0.2377], [0.0308, 0.2394]], "abs_tol": 0.0005, "rel_tol": 0.002, "evidence_scope": "computed"}
save_rule("G11", rb)
if "45,930" not in qs["G11"]["core_answer"]:
    qs["G11"]["core_answer"] += "\n（版本说明：n≈45,837–45,930 随缺失筛选/缩尾口径略异，两套数值均接受；本机当前实跑 n=45,930、abCFO sd 0.0816、abPROD 中位数 0.0141/sd 0.1408、abDISX 中位数 −0.0203/sd 0.0796、REM 中位数 0.0308/sd 0.2394。）"

# ---------------------------------------------------------------- H02（t 值更新为当前实跑值；差距来自 NW 实现细节）
rb = load_rule("H02")
item(rb, "S1.1")["check"] = {"type": "numeric_set", "values": [0.0296, 1.7317, -0.0055, -3.4654], "abs_tol": 0.005, "rel_tol": 0.002, "evidence_scope": "computed"}
item(rb, "S1.1")["desc"] = "单变量 FM：ivol60 +0.0296（NW t≈1.73）、lncap −0.0055（NW t≈−3.47）"
item(rb, "S1.2")["check"] = {"type": "numeric_set", "values": [0.0162, 1.003, -0.005, -3.3914], "abs_tol": 0.005, "rel_tol": 0.002, "evidence_scope": "computed"}
item(rb, "S1.2")["desc"] = "多因子 FM：ivol60 +0.0162（t≈1.00）、lncap −0.0050（t≈−3.39）"
save_rule("H02", rb)
qs["H02"]["core_answer"] = (qs["H02"]["core_answer"]
    .replace("NW t=1.72", "NW t=1.7317").replace("t=−3.45", "t=−3.4654")
    .replace("（t=1.00）", "（t=1.003）").replace("（t=−3.37）", "（t=−3.3914）"))

with open(Q_PATH, "w", encoding="utf-8") as f:
    for qid in order:
        f.write(json.dumps(qs[qid], ensure_ascii=False) + "\n")
print("patched v2: D03, E03, E04, G08, G11, H02")
