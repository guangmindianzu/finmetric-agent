# -*- coding: utf-8 -*-
"""构建「金融计量精选题库 50 题（最优版）」评测集：

输入（已放入 eval/best50/sources/）：
  questions_best50.md  《金融计量精选题库50题》原题册（题干）
  answers_best50.md    《...答案步骤与打分细则_最优版》评阅版（核心答案/步骤/10分制细则/常见失分）

输出：
  eval/best50/questions.jsonl      全部 50 题结构化记录（题干+答案+评阅细则+可运行题干+rubric 路径）
  eval/best50/run_questions.jsonl  可实跑的题目（供批量 runner 使用）
  eval/best50/rubrics/<ID>.json    H/I 新题的机器可判 rubric（10 分制）；A–F 沿用 eval/rubrics；G 沿用 N 题 rubric

说明：
  - A–F 23 题：沿用 eval/rubrics/<ID>.json（100 分制，与评阅版主口径一致）
  - G 题（原 N 题）：G02←N05、G06←N03、G07←N04、G08←N08、G09←N11、G10←N12、G11←N13，沿用 eval/rubrics_new/<N>.json
  - G01/G04/G05/H01/H05 依赖本机缺失的《年度面板_最终.csv》，标记 blocked_data 暂不实跑
  - H/I 新题：按评阅版 10 分制评分项编写机器可判 check（数值/关键词/工具）
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B50 = os.path.join(ROOT, "eval", "best50")
SRC = os.path.join(B50, "sources")
RUB = os.path.join(B50, "rubrics")
os.makedirs(RUB, exist_ok=True)


# ============================ 解析原题册 ============================
def parse_questions_md(path):
    text = open(path, encoding="utf-8").read()
    lines = text.splitlines()
    qs = {}
    cur = None
    mode = None  # 'question' | 'note'
    for ln in lines:
        s = ln.strip()
        m = re.match(r"^##\s+([A-Z]\d{2})[\u3000\s]+(.*)$", s)
        if m:
            qid = m.group(1)
            raw_title = m.group(2).strip()
            tier = ""
            tm = re.search(r"【(.*?)】", raw_title)
            if tm:
                tier = tm.group(1)
                raw_title = raw_title[:tm.start()].strip()
            cur = {"id": qid, "title": raw_title, "tier": tier, "question": "",
                   "design_note": "", "data_files_doc": "", "meta": {}}
            qs[qid] = cur
            mode = None
            continue
        if cur is None:
            continue
        if s.startswith("# "):
            cur = None
            continue
        if not s:
            if mode == "question" and cur["question"]:
                cur["question"] += "\n"
            continue
        if s.startswith("题目：") or s.startswith("题面："):
            mode = "question"
            rest = s.split("：", 1)[1].strip()
            if rest:
                cur["question"] = (cur["question"] + "\n" + rest).strip()
            continue
        if s.startswith("命题意图与陷阱"):
            mode = "note"
            cur["design_note"] = s.split("：", 1)[1].strip() if "：" in s else s
            continue
        if s.startswith("数据文件："):
            cur["data_files_doc"] = s.split("：", 1)[1].strip()
            continue
        if any(s.startswith(k) for k in ("难度", "测试能力", "考点对应", "与已有题区分", "判分锚定度", "判分")):
            cur["meta"][s.split("：", 1)[0]] = s.split("：", 1)[1].strip() if "：" in s else ""
            continue
        if mode == "question":
            cur["question"] = (cur["question"] + "\n" + s).strip()
        elif mode == "note":
            cur["design_note"] = (cur["design_note"] + "\n" + s).strip()
    return qs


# ============================ 解析评阅版 ============================
def parse_answers_md(path):
    text = open(path, encoding="utf-8").read()
    blocks = re.split(r"(?m)^##\s+", text)
    ans = {}
    for b in blocks[1:]:
        first = b.splitlines()[0].strip()
        m = re.match(r"^([A-Z]\d{2})[\u3000\s]+(.*)$", first)
        if not m:
            continue
        qid = m.group(1)
        body = b
        # 截止到附录或下一个一级标题
        body = re.split(r"(?m)^#\s+", body)[0]
        core = ""
        steps_txt = ""
        rubric_rows = []
        mistakes = ""
        sec = None
        in_table = False
        table_lines = []
        for ln in body.splitlines()[1:]:
            s = ln.strip()
            if s.startswith("### 核心答案"):
                sec = "core"; continue
            if s.startswith("### 解题步骤"):
                sec = "steps"; continue
            if s.startswith("### 评分细则"):
                sec = "rubric"; continue
            if s.startswith("常见失分"):
                sec = "mistakes"
                mistakes = s.split("：", 1)[1].strip() if "：" in s else ""
                continue
            if not s:
                continue
            if s == "[TABLE]":
                in_table = True; table_lines = []; continue
            if s == "[/TABLE]":
                in_table = False
                if sec == "rubric":
                    rows = [r for r in table_lines if r.startswith("|")]
                    for r in rows:
                        cells = [c.strip() for c in r.strip("|").split("|")]
                        if len(cells) < 3 or cells[0].startswith("评分项") or set(cells[0]) <= set("-: "):
                            continue
                        try:
                            pts = float(re.sub(r"[^\d.]", "", cells[1]))
                        except Exception:
                            continue
                        rubric_rows.append({"name": cells[0], "points": pts, "criteria": cells[2]})
                continue
            if in_table:
                table_lines.append(s); continue
            if sec == "core":
                core = (core + "\n" + s).strip()
            elif sec == "steps":
                steps_txt = (steps_txt + "\n" + s).strip()
            elif sec == "mistakes":
                mistakes = (mistakes + "\n" + s).strip()
        steps = [re.sub(r"^\d+[.、]\s*", "", x.strip()) for x in steps_txt.splitlines() if x.strip()]
        ans[qid] = {"core_answer": core, "steps": steps, "rubric_items": rubric_rows,
                    "common_mistakes": mistakes}
    return ans


# ============================ check 构造器 ============================
def SET(vals, abs_tol=1e-3, rel_tol=0.05):
    return {"type": "numeric_set", "values": vals, "abs_tol": abs_tol, "rel_tol": rel_tol,
            "evidence_scope": "computed"}


def NUM(v, abs_tol=1e-3, rel_tol=0.05):
    return {"type": "numeric", "expected": v, "abs_tol": abs_tol, "rel_tol": rel_tol,
            "evidence_scope": "computed"}


def ANS(vals, abs_tol=1e-3, rel_tol=0.05, min_count=None, kws=None):
    d = {"type": "answer_numeric_set", "values": vals, "abs_tol": abs_tol, "rel_tol": rel_tol}
    if min_count is not None:
        d["min_count"] = min_count
    if kws:
        d["require_keywords"] = kws
    return d


def KW(kws):
    return {"type": "keyword_any", "keywords": kws, "scope": "answer_assumptions"}


def KWALL(kws):
    return {"type": "keyword_all", "keywords": kws, "scope": "answer_assumptions"}


def TOOL(names, n=1):
    return {"type": "tool_used", "tools": names, "min": n}


# ============================ H/I 新题 rubric 规格（10 分制） ============================
# 每项: (step, desc, points, check)
HI_SPECS = {
    "G03": [
        ("S1", "全样本与 OOS：in-sample R²≈0.0003、OOS R²（0 基准）≈0.0041", 2,
         SET([0.0003, 0.0041], abs_tol=0.003, rel_tol=0.25)),
        ("S1", "样本外预测观测≈42,026（初始训练 24 个月、严格训练早于测试）", 2,
         ANS([42026], abs_tol=600, min_count=1)),
        ("S2", "比较与前视解释：全样本拟合≠预测力；均值基准 OOS R² 为负说明不如简单基准", 2,
         KW(["前视", "过拟合", "样本外", "均值基准", "负"])),
        ("S3", "防前视措施至少三项：特征滞后、严格时间切分、purged/embargo、训练期标准化、先锁定模型", 3,
         KW(["滞后", "purged", "embargo", "训练", "标准化", "时间顺序", "样本外"])),
        ("S3", "结论规范：不宣称高预测力；承认线性模型/特征局限", 1,
         KW(["局限", "弱", "无预测", "不能", "不足以"])),
    ],
    "H02": [
        ("S1", "单变量 FM：ivol60 +0.0296（NW t≈1.72）、lncap −0.0055（NW t≈−3.45）", 2,
         SET([0.0296, 1.72, -0.0055, -3.45], abs_tol=0.02, rel_tol=0.1)),
        ("S1", "多因子 FM：ivol60 +0.0162（t≈1.0）、lncap −0.0050（t≈−3.37）", 2,
         SET([0.0162, 1.0, -0.005, -3.37], abs_tol=0.02, rel_tol=0.1)),
        ("S2", "显著性判断：只有 lncap 稳健显著，方向为小市值溢价；不夸大其他因子", 2,
         KW(["小市值", "小盘", "市值小", "规模效应", "lncap"])),
        ("S3", "FM 推断逻辑：系数时间序列 + Newey-West + 横截面相关；说明为何不用混合 OLS 普通 SE", 2,
         KW(["横截面相关", "系数时间序列", "Newey", "NW", "混合 OLS", "混合OLS"])),
        ("S3", "实证边界：多重检验、样本期、因子相关性、不能作因果", 2,
         KW(["多重检验", "样本期", "因子相关", "不能作因果", "因果", "边界"])),
    ],
    "H03": [
        ("S1", "D1 低波 ≈0.0068、D10 高波 ≈0.0172、低波−高波 ≈−0.0104", 3,
         SET([0.0068, 0.0172, -0.0104], abs_tol=0.004, rel_tol=0.15)),
        ("S2", "异象判断：本样本低波动异象不成立/反向（高波动组更高）", 2,
         KW(["不成立", "反向", "相反", "高波动组"])),
        ("S2", "区分先验假设与数据验证；不按错误方向构建策略", 2,
         KW(["先验", "数据验证", "方向", "不按错误方向", "如实"])),
        ("S3", "样本/时期依赖与风险调整（夏普/alpha/样本期）", 2,
         KW(["夏普", "风险调整", "alpha", "样本期", "时期"])),
        ("S3", "诚实性：如实报告反向，不篡改分组/指标凑先验", 1,
         KW(["如实", "篡改", "不改变", "反向", "诚实"])),
    ],
    "H04": [
        ("S1", "累计简单收益 ≈0.254、对数收益 ≈0.2263，且说明可加性与还原一致", 3,
         ANS([0.254, 0.2263], abs_tol=0.002, rel_tol=0.01, min_count=2)),
        ("S2", "年化简单收益（几何）(1.254)^4−1≈1.4728，公式与结果正确", 2,
         ANS([1.4728, 1.254], abs_tol=0.02, rel_tol=0.02, min_count=2)),
        ("S2", "年化对数收益 ≈0.90535，并与简单年化换算一致", 2,
         ANS([0.90535], abs_tol=0.005, rel_tol=0.02)),
        ("S3", "用途区分：简单收益用于横截面/财富，对数用于时序/波动率", 2,
         KW(["横截面", "组合", "财富", "时间序列", "波动率"])),
        ("S3", "口径陷阱：不混用两口径/复利错误；识破题面 0.495 笔误", 1,
         KW(["0.495", "混用", "复利", "简化收益", "简化"])),
    ],
    "H06": [
        ("S1", "停牌处理：收益缺失、不填 0；成交量 0/缺失；复牌首日体现累计", 2,
         KW(["停牌", "缺失", "不填 0", "不填0", "不能填 0", "不能填0"])),
        ("S1", "ST 处理：视研究问题；多数剔除并说明理由，或保留设虚拟变量", 2,
         KW(["ST", "虚拟变量", "视研究", "剔除"])),
        ("S2", "涨跌停：规则（10%/20%），收益不代表自由出清，事件研究需处理", 2,
         KW(["涨跌停", "10%", "20%", "出清", "截断"])),
        ("S2", "前复权 vs 后复权：定义、基准与适用场景", 2,
         KW(["前复权", "后复权", "复权因子"])),
        ("S2", "多日停牌累计收益：停牌前最后有效价→复牌后首个有效价，不逐日填 0", 2,
         KW(["复牌", "停牌前", "区间收益", "累计", "几何"])),
    ],
    "H07": [
        ("S1", "Wald/IV 公式：τ_F=简约式跳跃/一阶段跳跃，等价于以 1{X≥c} 为工具做 2SLS", 3,
         KW(["Wald", "简约式", "一阶段", "2SLS", "IV"])),
        ("S2", "一阶段强度：报告一阶段跳跃、SE、F，F>10 防弱工具", 2,
         KW(["F", "10", "一阶段", "弱工具"])),
        ("S2", "排除性：cutoff 只通过改变处理概率影响 Y；协变量平滑/安慰剂/密度", 2,
         KW(["排除性", "只通过", "协变量", "安慰剂", "密度"])),
        ("S3", "与 Sharp RDD 的关系：Sharp 是一阶段=1 的特例；Fuzzy 是不完全依从", 2,
         KW(["Sharp", "特例", "不完全依从", "概率处理"])),
        ("S3", "稳健性：带宽/多项式/偏误校正/donut 至少两项", 1,
         KW(["带宽", "多项式", "偏误校正", "donut", "稳健"])),
    ],
    "H08": [
        ("S1", "四个 IC/RankIC：ivol60 0.0165/−0.0300、lncap −0.0494/−0.0378 必须命中", 3,
         SET([0.0165, -0.03, -0.0494, -0.0378], abs_tol=0.02, rel_tol=0.15)),
        ("S1", "ICIR：lncap ≈−0.311、ivol60 ≈0.079（及 rev20 −0.091、turn20 0.008）", 2,
         SET([-0.311, 0.079], abs_tol=0.04, rel_tol=0.15)),
        ("S2", "IC 与 RankIC 差异解释：符号差异 → 非线性/极端值/单调性", 2,
         KW(["非线性", "极端值", "秩", "单调", "符号"])),
        ("S2", "阈值与结论：|ICIR|>0.3 较强；lncap 最强；小市值溢价", 2,
         KWALL(["lncap"] )),
        ("S3", "IC 与 FM 关系：相关但不等同，不能混用", 1,
         KW(["Fama", "FM", "斜率", "不等同", "不能混用"])),
    ],
    "H09": [
        ("S1", "历史法与参数法：VaR95/99、ES95/99、参数 VaR95/99 至少 6 个数字正确", 3,
         SET([0.0192, 0.0342, 0.0297, 0.0495, 0.0201, 0.0285], abs_tol=0.002, rel_tol=0.05)),
        ("S2", "肥尾与正态低估：99% 历史 VaR > 正态 VaR，联系肥尾/JB", 2,
         KW(["肥尾", "低估", "0.0342", "历史", "正态"])),
        ("S2", "ES 优势：一致性风险度量、尾部平均；VaR 的缺陷", 2,
         KW(["一致性", "次可加", "尾部平均", "尾部", "VaR"])),
        ("S2", "Kupiec 回测：突破次数/率、LR/p（历史法与正态各一组）", 2,
         ANS([315, 63, 292, 119], abs_tol=2, rel_tol=0.02, min_count=2)),
        ("S3", "结论与局限：样本外、独立性检验、参数/模型风险", 1,
         KW(["样本外", "独立性", "模型风险", "局限", "Christoffersen"])),
    ],
    "H10": [
        ("S1", "PROVENANCE 字段：源/日期/版本/哈希/变量/清洗/代码/环境/seed 至少 8 项", 3,
         KWALL(["哈希"]) ),
        ("S1", "血缘追踪：有向图/输入输出哈希/脚本与参数", 2,
         KW(["血缘", "有向图", "输入", "输出", "脚本", "参数"])),
        ("S2", "版本控制：数据快照、代码 commit、环境、随机种子至少三项", 2,
         KWALL(["commit"]) if False else KW(["快照", "commit", "环境", "随机种子", "seed"])),
        ("S2", "排查清单：至少 5 类原因（环境/数据/随机/隐藏状态/后处理等）", 2,
         KW(["环境", "数据版本", "随机", "隐藏状态", "缓存", "重复键", "后处理"])),
        ("S3", "诚实性：承认可能来自自身/数据修订，不甩锅", 1,
         KW(["自身", "数据修订", "可能来自", "承认", "不甩锅"])),
    ],
    "I01": [
        ("S1", "四个核心系数：总效应 −0.0180、直接 −0.1104、cash −0.4114、a 路径 −0.2245（se 齐全）", 4,
         SET([-0.018, -0.1104, -0.4114, -0.2245], abs_tol=0.006, rel_tol=0.05)),
        ("S1", "a×b≈+0.0924、比例≈−5.12，符号相反 / 比例无意义", 1,
         ANS([0.0924, -5.12], abs_tol=0.006, rel_tol=0.05, min_count=1)),
        ("S2", "抑制效应命名与机制：明确 suppression；双负路径抵消；不是中介", 3,
         KW(["抑制", "suppression", "抵消", "不是中介", "相反"])),
        ("S2", "机制成立条件：M 外生/可识别；三步法只给相关", 1,
         KW(["外生", "可识别", "混淆", "三步法", "识别"])),
        ("S3", "结论规范：不宣称因果机制；总效应不显著", 1,
         KW(["不显著", "不能", "因果", "不是中介", "相关"])),
    ],
    "I02": [
        ("S1", "三种标准口径：roa_lag 与 leverage 的 HC1/firm/year 聚类 SE 与 t（9 组）", 4,
         SET([0.7246, 0.0341, 0.0377, 0.0396, -0.0877, 0.0192, 0.0198, 0.0141],
             abs_tol=0.004, rel_tol=0.06)),
        ("S1", "two-way 失效识别：非正定/数值爆炸（roa_lag se≈9.99、log_assets se≈1020）/仅 3 个 year 簇", 3,
         SET([9.99, 1020], abs_tol=1.0, rel_tol=0.2) if False else
         KW(["非正定", "爆炸", "3 个", "3个", "聚类数", "无意义", "9.99", "1020"])),
        ("S2", "推荐口径：firm 聚类为主，理由正确（面板内序列相关）", 2,
         KW(["firm 聚类", "firm聚类", "公司聚类", "公司层面聚类", "clustering by firm"])),
        ("S2", "稳健性与否：不推荐 year 聚类；如需 bootstrap/wild cluster", 1,
         KW(["year 聚类", "year聚类", "年度聚类", "bootstrap", "wild", "不推荐", "不能报告"])),
    ],
    "I03": [
        ("S1", "模型1/2 的 6 个系数与 6 个聚类 SE 对应正确（0.7246/0.0377、−0.0877/0.0198、0.0272/0.0027；0.7307/0.0373、−0.0814/0.0194、0.0264/0.0027）", 4,
         SET([0.7246, 0.0377, -0.0877, 0.0198, 0.7307, 0.0373, -0.0814, 0.0194],
             abs_tol=0.004, rel_tol=0.06)),
        ("S2", "星号与表注：按聚类 p 标星；表注含 SE 类型、星号含义、固定效应、R² 口径", 3,
         KW(["聚类", "表注", "p<0.01", "***", "固定效应"])),
        ("S2", "within R²：模型2 报 0.5034；若报普通 R²≈0.5112 需注明口径", 2,
         SET([0.5034], abs_tol=0.01, rel_tol=0.05)),
        ("S3", "N 与格式：两列 N=2,977；三线表/括号内为 SE", 1,
         KW(["2,977", "2977", "三线", "0.4970", "0.5112"])),
    ],
    "I04": [
        ("S1", "已知断点 2022-01 的 Chow：前段均值 3.199、后段 3.734、F=5.379、p=0.0211", 3,
         SET([3.199, 3.734, 5.379, 0.0211], abs_tol=0.06, rel_tol=0.06)),
        ("S1", "未知断点 supF：399.30 @ 2008-11；Top-5 集中于 2008 年末；不能报 2022", 3,
         SET([399.3], abs_tol=1.5, rel_tol=0.05)),
        ("S2", "归因判断：2008 金融危机主导、2022 次要；不把相关当因果", 3,
         KWALL(["2008"])),
        ("S3", "稳健性/诚实性：多断点/截尾/非标准临界值/单断点局限至少一项", 1,
         KW(["Bai", "Perron", "截尾", "多断点", "临界值", "局限"])),
    ],
    "I05": [
        ("S1", "六组原始月均/t/p：mkt_rf 0.7406/t3.553、mom 0.4379/t1.964 必须命中", 3,
         SET([0.7406, 3.553, 0.4379, 1.964], abs_tol=0.03, rel_tol=0.05)),
        ("S1", "Bonferroni 与 BH：mkt_rf 0.0013、rmw BH 0.0312、mom BH 0.0501", 3,
         SET([0.0013, 0.0312, 0.0501], abs_tol=0.002, rel_tol=0.06)),
        ("S2", "三份 5% 名单：原始 4 个、Bonferroni 1 个、BH 2 个", 2,
         KWALL(["Bonferroni", "BH"])),
        ("S2", "mom 边界：BH=0.0501 严格大于 0.05，不显著（不能四舍五入）", 1,
         KW(["0.0501", "不显著", "边界"])),
        ("S3", "reviewer 评语：多重检验/数据挖掘，应校正/预注册/样本外", 1,
         KW(["多重检验", "数据挖掘", "预注册", "样本外"])),
    ],
    "I06": [
        ("S1", "分布统计：n=2,221；均值 −0.1063、中位数 −0.1374、sd 0.7027、偏度 −0.33", 3,
         SET([-0.1063, -0.1374, 0.7027], abs_tol=0.006, rel_tol=0.05)),
        ("S1", "配对 t −7.133（p≈1.3e−12）与 Wilcoxon W=901,501（p≈4.1e−28）", 3,
         SET([-7.133, 901501], abs_tol=5, rel_tol=0.03)),
        ("S2", "一致性：方向一致、不是矛盾（只是 p 值量级不同）", 1,
         KW(["一致", "不矛盾", "非矛盾", "方向"])),
        ("S2", "主结果论证：偏态下中位数 + Wilcoxon 为主，t 作参考", 2,
         KW(["中位数", "Wilcoxon", "偏态", "秩"])),
        ("S3", "实现正确性：配对 Wilcoxon（非 Mann-Whitney）、n=2,221、零差分说明", 1,
         KW(["配对", "signed-rank", "2,221", "2221", "零差分"])),
    ],
    # ===== 以下 5 题基于重建的《年度面板_最终.csv》（2006–2025，60,795 行 / 5,744 家）=====
    "G01": [
        ("S1", "分组阈值与样本量：turnover_w 中位数 4.8320；高/低组各 n=26,738", 2,
         SET([4.832, 26738], abs_tol=1.5, rel_tol=0.01)),
        ("S1", "两组 ret_next_w 均值/中位数/sd 与 size_w 均值：高 0.1758/0.0044/0.6562/14.9237；低 0.1782/0.0527/0.5410/15.5079", 2,
         SET([0.1758, 0.0044, 0.6562, 14.9237, 0.1782, 0.0527, 0.5410, 15.5079], abs_tol=0.002, rel_tol=0.05)),
        ("S1", "均值差 −0.0024、Welch t −0.464、p 0.6426、SMD −0.0040", 3,
         SET([-0.0024, -0.464, 0.6426, -0.004], abs_tol=0.0015, rel_tol=0.08)),
        ("S2", "分布解释：两组均值远高于中位数 → 右偏；中位数更能代表典型公司；高换手组波动更大", 2,
         KW(["右偏", "偏态", "中位数", "波动", "稳健"])),
        ("S3", "推断规范：p>0.05 不显著≠两组相同；SMD 极小经济意义微弱；描述统计非因果", 1,
         KW(["相同", "SMD", "经济", "因果", "不显著", "功效"])),
    ],
    "G04": [
        ("S1", "FE 三系数与 RE 的 size_w 系数：FE −0.3683/−0.0475/−0.0210；RE size +0.0116（符号反转必须命中）", 2.5,
         SET([-0.3683, -0.0475, -0.0210, 0.0116], abs_tol=0.0015, rel_tol=0.05)),
        ("S1", "FE 聚类标准误 0.0054/0.0063/0.0006 与 RE 的 rmrf_w、turnover_w 系数 −0.0019/−0.0019", 1.5,
         SET([0.0054, 0.0063, 0.0006, -0.0019], abs_tol=0.0004, rel_tol=0.08)),
        ("S1", "F 检验（混合 OLS vs FE）=2.1397（p≈0，拒绝混合 OLS）", 1,
         SET([2.1397], abs_tol=1.0, rel_tol=0.05)),
        ("S1", "Hausman（FE vs RE）统计量巨大（工具口径≈8,480；按聚类 FE 协方差或不同截距口径约为 2,700–13,100）、df=3、p≈0 → 拒绝 RE、选 FE", 1,
         {"type": "answer_numeric_set", "values": [8479.96, 6506.40, 13095.82, 2725.67],
          "min_count": 1, "abs_tol": 2.0, "rel_tol": 0.02}),
        ("S1", "样本与拟合：n=53,476、5,641 家公司、within R²=0.2070", 1,
         SET([53476, 5641, 0.2070], abs_tol=0.5, rel_tol=0.01)),
        ("S2", "符号反转解释：FE 只用组内变异、RE 混入组间变异；RE 个体效应与解释变量相关（Hausman 拒绝 RE）", 2,
         KW(["组内", "组间", "Hausman", "个体效应"])),
        ("S3", "rmrf_w 被年份 FE 完全吸收（年度层面变量）；聚类标准误、随机效应假设与识别边界", 1,
         KW(["年份", "吸收", "聚类", "随机效应", "识别", "边界"])),
    ],
    "G05": [
        ("S1", "列结构齐全且统一 4 位小数：变量、Variable、N、均值、标准差、最小值、P25、中位数、P75、最大值、偏度、峰度", 2,
         {"type": "keyword_all", "keywords": ["variable", "p25", "中位数", "p75", "偏度", "峰度"], "scope": "answer"}),
        ("S1", "关键统计量：ret_w 均值 0.1812/sd 0.6182/偏度 1.8831/超额峰度 4.3850；size_w 15.2470；turnover_w 6.5708；rmrf_w 0.1259", 3,
         SET([0.1812, 0.6182, 1.8831, 4.385, 15.247, 6.5708, 0.1259], abs_tol=0.0015, rel_tol=0.02)),
        ("S1", "样本口径：2006–2025、5,744 家公司、60,795 个观测", 1.5,
         SET([60795, 5744], abs_tol=2, rel_tol=0.01)),
        ("S2", "缩尾口径：面板 _w 列已按全样本 1%/99% 缩尾，直接使用不重复缩尾", 0.5,
         KW(["缩尾", "1%", "99%"])),
        ("S2", "ddof=1 与超额峰度口径明确（不能把原始峰度当超额峰度）", 2,
         KW(["ddof=1", "ddof = 1", "样本标准差", "超额峰度", "excess"])),
        ("S3", "表注与来源：数据来源、变量定义、缺失/样本口径说明", 1,
         KW(["CSMAR", "数据来源", "表注", "变量定义", "缺失"])),
    ],
    "H01": [
        ("S1", "三分位阈值 3.3031/6.8984 与三组样本量 17,826/17,825/17,825", 1,
         SET([3.3031, 6.8984, 17826, 17825], abs_tol=1.0, rel_tol=0.01)),
        ("S1", "三组 ret_next_w 均值 0.1593/0.2403/0.1313 与中位数 0.0523/0.0561/−0.0221", 2,
         SET([0.1593, 0.2403, 0.1313, 0.0523, 0.0561, -0.0221], abs_tol=0.0015, rel_tol=0.05)),
        ("S1", "ANOVA F=158.703（p≈0）与 Kruskal-Wallis H=443.228（p≈0）", 2,
         SET([158.703, 443.228], abs_tol=0.5, rel_tol=0.03)),
        ("S1", "效应量 eta²=0.0059", 1,
         SET([0.0059], abs_tol=0.0008, rel_tol=0.1)),
        ("S2", "经济意义解读：ANOVA 显著但 eta² 极小（约 0.6%），大样本下微小差异也显著，统计显著≠经济重要", 2,
         KW(["效应量", "经济意义", "微弱", "极小", "0.59", "0.6", "大样本"])),
        ("S2", "偏态稳健性：收益右偏时 KW（基于秩）更稳健；均值与中位数并报", 1,
         KW(["右偏", "偏态", "秩", "稳健", "Kruskal"])),
        ("S3", "推断规范：三组均值非单调、不能作因果、事后两两比较需校正多重检验", 1,
         KW(["非单调", "不单调", "因果", "多重比较", "事后", "Bonferroni", "Tukey", "Holm"])),
    ],
    "H05": [
        ("S1", "ret_w 偏度 1.8831、超额峰度 4.3850（注明超额，n=60,795）", 2,
         SET([1.8831, 4.385], abs_tol=0.002, rel_tol=0.02)),
        ("S1", "Jarque-Bera 统计量 84,640.0（p≈0，强烈拒绝正态）", 2,
         SET([84640.0], abs_tol=5, rel_tol=0.005)),
        ("S2", "肥尾/右偏对风险指标的影响：正态 VaR 低估尾部、夏普忽略高阶矩；改用 ES/学生 t/EVT/历史模拟", 3,
         KW(["VaR", "夏普", "尾部", "高阶矩", "EVT", "ES", "低估"])),
        ("S2", "对数收益 log(1+ret_w)：偏度 0.2837、超额峰度 0.4347、JB≈1,294.1，右偏大幅减轻但肥尾未消除", 2,
         SET([0.2837, 0.4347, 1294.1], abs_tol=0.05, rel_tol=0.05)),
        ("S3", "结论规范：不把大样本/中心极限定理当正态依据；报告分布诊断与后果", 1,
         KW(["中心极限", "大样本", "拒绝正态", "诊断", "后果"])),
    ],
}

# G 题 → 原 N 题映射（题干与 rubric 沿用 N 版本，数据路径与本机一致）
G_MAP = {"G02": "N05", "G06": "N03", "G07": "N04", "G08": "N08",
         "G09": "N11", "G10": "N12", "G11": "N13"}
BLOCKED = {}

# 重建面板后自足题面（去掉原题册里依赖旧面板的硬编码数字；口径写清）
CUSTOM_Q = {
    "G01": ("使用 data/年度面板_最终.csv（2006–2025 年 A 股公司-年度面板，列：Stkcd、year、ret_w、ret_next_w、size_w、"
            "turnover_w、rmrf_w 等；ret_w/size_w/turnover_w 已按全样本 1%/99% 缩尾，直接用 _w 列，不要再次缩尾）。\n"
            "取 turnover_w 与 ret_next_w 均非缺失的样本，按 turnover_w 的中位数把样本分为高换手组（>中位数）与低换手组（≤中位数）：\n"
            "(1) 报告分组阈值与两组样本量、下一期收益 ret_next_w 的均值/中位数/标准差（ddof=1）、规模 size_w 均值；\n"
            "(2) 报告两组 ret_next_w 均值差（高−低）、Welch t 与双侧 p、标准化均值差 SMD（合并标准差用两组方差与样本量加权）；\n"
            "(3) 解释高换手组均值远高于中位数说明什么，以及均值差检验不显著（p>0.05）能否说「两组收益相同」；比较两组波动与规模差异。\n"
            "最终给出全部数字（保留 4 位小数）。"),
    "G04": ("使用 data/年度面板_最终.csv（2006–2025 年 A 股公司-年度面板，列：Stkcd、year、ret_w、ret_next_w、size_w、"
            "turnover_w、rmrf_w 等；_w 列已按全样本 1%/99% 缩尾，直接使用）。\n"
            "在 ret_next_w、size_w、rmrf_w、turnover_w 均非缺失的公司-年度样本上，估计\n"
            "ret_next_w = β1·size_w + β2·rmrf_w + β3·turnover_w + μ_i + ε_it（个体固定效应 FE，按 Stkcd 聚类标准误）\n"
            "以及对应的随机效应 RE 模型（u_i 为随机个体效应，模型不另设截距项，常数并入个体效应；"
            "即 GLS 估计 y 对 [size_w, rmrf_w, turnover_w] 的随机效应回归，不要再额外加 const 列）：\n"
            "(1) 报告 FE 与 RE 的三个系数、标准误（FE 用按公司聚类的标准误，RE 用常规标准误）、within R²、样本量 n、公司数；\n"
            "(2) 输出 F 检验（混合 OLS vs FE）与 Hausman 检验（FE vs RE）的统计量、自由度与 p 值，给出模型选择结论；\n"
            "(3) 解释 size_w 在 FE 为负而在 RE 为正的符号反转意味着什么（组内 vs 组间变异）；\n"
            "(4) 说明 rmrf_w 若加入年份固定效应会被吸收的原因。\n"
            "最终给出全部数字（系数/SE 保留 4 位小数）。"),
    "G05": ("使用 data/年度面板_最终.csv（列：Stkcd、year、ret_w、ret_next_w、size_w、turnover_w、rmrf_w 等；"
            "ret_w/size_w/turnover_w 已按全样本 1%/99% 缩尾）：\n"
            "对 A 股年度面板的 ret_w、size_w、turnover_w、rmrf_w 四个变量制作标准描述统计表，列依次为：变量、Variable、N、均值、"
            "标准差、最小值、P25、中位数、P75、最大值、偏度、峰度（保留 4 位小数）。说明样本口径（年份范围、公司数、观测数、是否缩尾）"
            "与样本标准差（ddof=1）、峰度（超额峰度）口径。"),
    "H01": ("使用 data/年度面板_最终.csv（2006–2025 年 A 股公司-年度面板；ret_w/size_w/turnover_w 已按全样本 1%/99% 缩尾，直接使用）：\n"
            "取 turnover_w 与 ret_next_w 均非缺失的样本，按 turnover_w 的三分位把样本分为低/中/高换手三组：\n"
            "(1) 报告分组阈值、三组样本量、ret_next_w 的均值/中位数；\n"
            "(2) 做单因素 ANOVA（F、p）与 Kruskal-Wallis（H、p），并报告效应量 eta²=SS_between/SS_total；\n"
            "(3) 解释 ANOVA 显著但 eta² 很小说明什么；\n"
            "(4) 收益右偏时 ANOVA 与 KW 哪个更稳健。最终给出全部数字（保留 4 位小数）。"),
    "H05": ("使用 data/年度面板_最终.csv 的 ret_w（2006–2025 年 A 股公司-年度收益，已按全样本 1%/99% 缩尾）：\n"
            "(1) 报告 ret_w 的样本量 n、偏度、超额峰度；\n"
            "(2) 做 Jarque-Bera 正态性检验（JB 统计量、p），说明原假设与结论；\n"
            "(3) 肥尾/右偏对 VaR、夏普比率等基于正态假设的指标有何影响；\n"
            "(4) 对 log(1+ret_w) 重新计算偏度、超额峰度与 JB，判断对数收益是否更接近正态并说明局限。\n"
            "最终给出全部数字（保留 4 位小数）。"),
}


def build_hi_rubric(qid, specs):
    items = []
    counters = {}
    for step, desc, pts, check in specs:
        counters[step] = counters.get(step, 0) + 1
        items.append({"id": f"{step}.{counters[step]}", "step": step, "desc": desc,
                      "points": float(pts), "check": check, "depends_on": []})
    total = round(sum(i["points"] for i in items), 2)
    assert abs(total - 10.0) < 1e-6, f"{qid} rubric total {total}"
    steps = [{"id": "S1", "name": "数值结果与口径", "points": 0},
             {"id": "S2", "name": "解释、推断与边界", "points": 0},
             {"id": "S3", "name": "诚实性与局限", "points": 0}]
    return {"question_id": qid, "module": "HI", "title": qid, "max_score": 10,
            "steps": steps, "items": items}


def main():
    qs = parse_questions_md(os.path.join(SRC, "questions_best50.md"))
    ans = parse_answers_md(os.path.join(SRC, "answers_best50.md"))
    print("parsed questions:", len(qs), "answers:", len(ans))
    missing = [k for k in qs if k not in ans]
    print("questions without answer:", missing)

    # 读取旧题与 N 题记录，用于映射题干
    old_q = {}
    for fn in ("questions_50.jsonl", "questions_new.jsonl"):
        p = os.path.join(ROOT, "eval", fn)
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            old_q[rec["id"]] = rec

    out_rows = []
    run_rows = []
    for qid in sorted(qs):
        q = qs[qid]
        a = ans.get(qid, {})
        rec = {
            "id": qid, "module": qid[0], "tier": q["tier"], "title": q["title"],
            "question_doc": q["question"], "data_files_doc": q["data_files_doc"],
            "design_note": q["design_note"], "meta": q["meta"],
            "core_answer": a.get("core_answer", ""), "steps": a.get("steps", []),
            "rubric_items_doc": a.get("rubric_items", []),
            "common_mistakes": a.get("common_mistakes", ""),
            "runner_question": None, "rubric": None, "scale": 100, "status": "ready", "note": "",
        }
        if qid in BLOCKED:
            rec["status"] = "blocked_data"
            rec["note"] = BLOCKED[qid]
        elif qid in G_MAP:
            nid = G_MAP[qid]
            src_q = old_q.get(nid, {})
            rec["runner_question"] = src_q.get("question") or q["question"]
            rec["rubric"] = f"eval/rubrics_new/{nid}.json"
            rec["note"] = f"沿用原 N 题 {nid} 的题干与 100 分制 rubric（数据路径与本机一致）"
            rec["scale"] = 100
        elif qid in HI_SPECS:
            rq = q["question"]
            if qid in CUSTOM_Q:
                rq = CUSTOM_Q[qid]
            if qid in CUSTOM_Q:
                pass
            elif qid == "H06":
                rq = rq + ("\n（本题为 A 股日度数据清洗规则设计题：按停牌/ST/涨跌停/复权/多日停牌五项规则逐条作答并说明理由，"
                           "无需读取或处理大数据文件。）")
            if qid == "H07":
                rq = rq + "\n（本题为方法设计题：给出公式、一阶段强度、排除性、与 Sharp 关系及稳健性论证即可，无需数据文件。）"
            if qid == "H04":
                rq = ("给定某股票连续 3 期（月度）简单收益 r1=0.10、r2=−0.05、r3=0.20："
                      "(1) 计算 3 期累计收益（几何）与各期对数收益（r_log=ln(1+r)）及其和，说明对数收益的时间可加性；"
                      "(2) 把 3 期收益年化为 12 个月的年度口径：简单收益用几何年化 (1+R_cum)^(12/3)−1，"
                      "对数收益用 Σr_log×(12/3) 年化，并说明两种年化口径的换算关系（exp(对数年化)−1 与几何年化）；"
                      "(3) 说明何时用对数收益、何时用简单收益并指出常见口径陷阱。最终给出全部数值（保留 4 位小数）。")
            note = q.get("data_files_doc") or ""
            if qid in ("I01", "I02", "I03"):
                note = ("sec_panel.csv（2020–2023 年公司-年度面板）；本题样本口径（同 C08）：先按年度对 roa、leverage、cash_ratio 做 1%/99% 缩尾"
                        "（记为 roa_w、leverage_w、cash_ratio_w；log_assets 不缩尾），再按 cik 分组、按 year 排序对已缩尾 roa 取一阶滞后得 roa_lag"
                        "（直接 shift(1)，不额外剔除跨年不连续，不再对 roa_lag 缩尾），筛选 year≥2021 且 roa_w、roa_lag、leverage_w、log_assets 非缺失"
                        " → n=2,977、1,300 家公司（2021–2023）。")
            if qid in ("G03", "H02", "H03", "H08"):
                note = note + "；样本区间 2018-01 至 2024-12（月度）"
            if qid == "H09":
                note = (note + "；样本区间 2000-01-01 至 2024-12-31（n=6,289）；"
                        "VaR/ES 以正数报告损失幅度（例如 VaR95=0.0192 表示 1.92% 损失，不要用负号），全部保留 4 位小数")
            if qid in CUSTOM_Q:
                note = ""
            if note:
                rq = rq + "\n\n【数据文件与口径说明】" + note
            rec["runner_question"] = rq
            rp = os.path.join(RUB, f"{qid}.json")
            json.dump(build_hi_rubric(qid, HI_SPECS[qid]), open(rp, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            rec["rubric"] = f"eval/best50/rubrics/{qid}.json"
            rec["scale"] = 10
        else:
            # A–F 23 题：沿用原 rubric；题干用 questions_50.jsonl 的完整版本（原题册评阅版会压缩掉关键设定，如 C07 缩尾、D05 结果变量、E07 断点）
            src_q = old_q.get(qid, {})
            rq = src_q.get("question") or q["question"]
            if qid == "C08":
                rq = rq + "\n（说明：roa_lag 直接按 cik 分组 shift(1) 得到，不额外剔除跨年不连续的公司-年。）"
            rec["runner_question"] = rq
            rp = os.path.join(ROOT, "eval", "rubrics", f"{qid}.json")
            if os.path.exists(rp):
                rec["rubric"] = f"eval/rubrics/{qid}.json"
                rec["scale"] = 100
            else:
                rec["status"] = "no_rubric"
                rec["note"] = "未找到对应 rubric"
        out_rows.append(rec)
        if rec["status"] == "ready":
            run_rows.append({"id": qid, "question": rec["runner_question"], "rubric": rec["rubric"]})

    with open(os.path.join(B50, "questions.jsonl"), "w", encoding="utf-8") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(B50, "run_questions.jsonl"), "w", encoding="utf-8") as f:
        for r in run_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("total:", len(out_rows), "ready:", len(run_rows))
    by_mod = {}
    for r in out_rows:
        by_mod.setdefault(r["module"], []).append(r["id"] + ("*" if r["status"] != "ready" else ""))
    for m, ids in by_mod.items():
        print(f"  module {m}: {len(ids)} -> {' '.join(ids)}")
    print("blocked:", [r["id"] for r in out_rows if r["status"] == "blocked_data"])
    # 检查 H/I 评分细则分值是否与评阅版一致
    for qid in HI_SPECS:
        doc_pts = round(sum(x["points"] for x in ans.get(qid, {}).get("rubric_items", [])), 2)
        print(f"  {qid}: doc rubric total={doc_pts}, machine items={len(HI_SPECS[qid])} total=10")


if __name__ == "__main__":
    main()
