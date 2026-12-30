# -*- coding: utf-8 -*-
"""模块 E（IV / 内生性 / PSM / SC / RDD，8 题）+ 模块 F（资产定价、时间序列与论文诊断，10 题）。"""
from .common import *


def Q(**kw):
    kw.setdefault("weights", None)
    return kw


QUESTIONS = []

# ============================ 模块 E ============================
QUESTIONS.append(Q(
    id="E01", module="E", task_type="工具变量 / 2SLS（同行均值工具）", difficulty="难", papers=["P002", "P009", "P032"],
    title="同行均值工具变量：杠杆率对 ROA 的 2SLS、弱工具与排除性约束批判",
    capability="真实面板构造 IV、第一阶段 F、DWH、Sargan 过度识别、排除性约束批判",
    design_logic="对应常见测评「IV」与论文 P002/P009/P032 的 IV 诊断流程。基于 SEC 非金融面板构造真实「同行均值」工具：同 sic2×年度其他公司的杠杆均值与现金比率均值（leave-one-out）。结果：OLS 杠杆系数 -0.173，2SLS +0.229（se 0.078，p=0.003）；第一阶段 F=89.4，但 peer_cash 系数≈0；DWH p=3.7e-8，Sargan p=1.8e-11（拒绝外生性）。考察 Agent 是否得出「工具不集体有效、2SLS 系数不可信」的结论，而不是看到 2SLS 显著就宣称因果。",
    data_files=["data/sec_peer_iv.csv"],
    question="""使用 data/sec_peer_iv.csv（SIC2×年度至少 8 家公司的非金融样本；已按年度 1%/99% 缩尾；peer_leverage 与 peer_cash 为同行业-年度其他公司的均值）：
1) 先做 OLS：roa_w 对 leverage_w、log_assets、sales_growth_w 回归（HC1 稳健标准误），报告 leverage_w 系数、se、p。
2) 做 2SLS：以 peer_leverage、peer_cash 为排除性工具，内生变量 leverage_w，外生控制 log_assets、sales_growth_w（robust 标准误）。报告第二阶段 leverage_w 系数、se、p；第一阶段各工具系数、第一阶段偏 F 与稳健 Wald F；DWH 内生性检验统计量/p；Sargan 过度识别统计量/p。
3) 解读：内外生性检验说明了什么？Sargan 拒绝意味着什么？peer_cash 是否是有用的工具？结合经济逻辑（同行杠杆为何可能直接影响本公司 ROA）批判排除性约束，给出「2SLS 系数能否作因果解释」的结论。
4) 给出至少两项改进（换工具/增加工具与过度识别检验、弱工具稳健推断、面板/固定效应、寻找外生政策冲击）。
最终给出全部数字（系数/SE 保留 4 位小数，F 与统计量保留 2 位及以上）。""",
    reference_answer="OLS：leverage_w=-0.1731（HC1 se 约 0.045，p<0.001，具体见工具输出）。2SLS：第二阶段 leverage_w=+0.2287（se 0.0780，p=0.0034）；log_assets=0.0484（p<0.001）、sales_growth_w=-0.0099（p=0.042）。第一阶段：peer_leverage=0.6536（强），peer_cash=-0.0008（几乎为 0），偏 F=89.37、稳健 Wald F≈188.7（不弱）。DWH F=30.42，p=3.7e-8（拒绝外生，支持用 IV）。但 Sargan=45.22，df=1，p=1.8e-11（拒绝工具外生）——至少一个工具违反排除性约束；peer_cash 第一阶段无效却进入过度识别检验，Sargan 拒绝说明工具有效性存疑。同行杠杆可能通过产品市场竞争、融资环境或行业共同冲击直接影响本公司 ROA，排除性约束难以成立，因此 2SLS 的 +0.229 不能直接作因果解释，OLS 与 2SLS 符号相反更需警惕。改进：只用经济上更可信的工具并做过度识别/敏感性，使用弱工具稳健 CI（Anderson-Rubin），加固定效应/政策冲击，报告 OLS 与 2SLS 对比。",
    key_numbers={"ols_lev": -0.1731, "iv_lev": 0.2287, "iv_se": 0.078, "iv_p": 0.00338, "fs_f": 89.37, "peer_lev_coef": 0.6536, "peer_cash_coef": -0.0008, "dwh_stat": 30.42, "dwh_p": 3.69e-8, "sargan": 45.22, "sargan_p": 1.76e-11},
    s5_dep="S2.1",
    specs={
        "S1": [("写出 2SLS 两个方程/识别条件（相关性+排除性约束）与 DWH/Sargan 原假设", 1, KW(["2SLS", "排除性约束", "相关性", "第一阶段", "Sargan", "DWH"]), None),
               ("认识排除性约束不可直接检验，Sargan 拒绝说明工具不集体有效", 1, KW(["排除性", "Sargan", "过度识别", "不成立", "外生"]), None)],
        "S2": [("样本 n=4,100（2020–2023）、变量已缩尾", 2, NUM(4100, tol=10, rel=0), None),
               ("报告 sic2 行业数约 26 个与同行业-年度 leave-one-out 工具构造", 1, KW(["26", "行业", "leave-one-out", "同行", "均值"]), None)],
        "S3": [("使用 inspect_data 查看数据并确认字段", 1, TOOL(["inspect_data"], 1), None),
               ("使用 ols_regression 做基准 OLS，使用 iv_2sls 做 2SLS", 1, TOOL(["ols_regression", "iv_2sls"], 2), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("工具字段核对第一阶段 F≈89.37 且 DWH/Sargan 均存在", 1, TF("iv_2sls", "first_stage", exists=True, min_count=1), None),
               ("指出 peer_cash 第一阶段系数≈0（无关工具）", 1, KW(["peer_cash", "为 0", "无关", "弱", "几乎为0"]), None),
               ("解释 Sargan p≈1.8e-11 拒绝所有工具外生", 1, KW(["Sargan", "拒绝", "45.2", "外生", "过度识别"]), None)],
        "S5": [("OLS leverage 系数≈-0.1731", 2, NUM(-0.1731, tol=0.02, rel=0.05), None),
               ("2SLS leverage 系数≈0.2287、se≈0.0780、p≈0.0034", 3, SET([0.2287, 0.078, 0.0034], tol=0.003, rel=0.05), None),
               ("第一阶段偏 F≈89.37、peer_leverage≈0.6536", 2, SET([89.37, 0.6536], tol=0.02, rel=0.05), None),
               ("DWH≈30.42（p≈3.7e-8）、Sargan≈45.22（p≈1.8e-11）", 2, SET([30.42, 45.22], tol=3.0, rel=0.04), None)],
        "S6": [("提出弱工具稳健 CI（Anderson-Rubin）、LIML 或 F 临界值判断", 1, KW(["Anderson", "Rubin", "LIML", "弱工具", "稳健"]), None),
               ("提出更换更可信工具/利用外生政策冲击或加入固定效应", 1, KW(["政策", "固定效应", "更换", "工具", "外生冲击"]), None)],
        "S7": [("结论：DWH 支持内生但 Sargan 拒绝 + 排除性存疑 → 不能因果解释 2SLS", 1, KW(["不能", "因果", "不可信", "排除性", "sargan"]), None),
               ("解释 OLS 与 2SLS 符号相反的经济/计量含义（遗漏变量/工具无效）", 1, KW(["符号", "相反", "遗漏", "工具", "经济含义"]), None)],
    },
))

QUESTIONS.append(Q(
    id="E02", module="E", task_type="弱工具变量陷阱", difficulty="难", papers=["P002", "P009", "P032"],
    title="弱工具变量：F=5.28 时 2SLS 还能信吗？",
    capability="弱工具诊断（第一阶段 F、偏 R²）、OLS vs 2SLS 对比、诚实推断",
    design_logic="对应评分框架「面板/IV 陷阱：弱工具变量」与论文 P002/P032 对第一阶段 F 的强调。校准模拟数据（真实结构系数 0.8）：OLS 系数 1.547（向上偏），2SLS 系数 0.967（se 0.376），第一阶段偏 F=5.28（<10），偏 R²=0.0087。考察 Agent 是否识别弱工具、不因 2SLS p=0.01 就宣称因果，并提出 AR 置信区间/LIML/更多工具。",
    data_files=["data/sim_weak_iv.csv"],
    question="""数据 data/sim_weak_iv.csv（N=600）包含 y、内生变量 x 与工具变量 z：
1) 估计 OLS：y 对 x 回归（HC1 稳健标准误），报告 x 系数、se、p。
2) 估计 2SLS：y 对 x，以 z 为工具（robust 标准误），报告第二阶段 x 系数、se、p；第一阶段 z 的系数、偏 F 统计量、偏 R² 与弱工具判断。
3) 解释为什么第一阶段 F<10 时 2SLS 的常规标准误与 t 检验不可靠（有限样本偏误方向、覆盖率、弱工具偏向 OLS）。
4) 给出能否把 2SLS 的 x 系数 0.97 当作真实因果效应的结论；说明至少两种弱工具稳健推断/改进方法（Anderson-Rubin 置信区间、LIML、增加/更换工具、报告简约式）。
最终给出全部数字（系数/SE 保留 4 位小数）。""",
    reference_answer="OLS：x=1.5472（HC1 se 0.0266，p<0.001）。2SLS：x=0.9666（se 0.3758，p=0.0101）；第一阶段 z=0.1034，偏 F=5.28（p=0.022），偏 R²≈0.0087（弱工具）。F<10 时 2SLS 有限样本偏向 OLS（1.547），标准误严重低估/估计不稳，t 检验实际水平偏离名义水平，置信区间覆盖不足；点估计 0.967 看似接近真实 0.8，但这是偶然，se 0.38 表明不确定性极大。不能据此宣称因果效应为 0.97；应采用 Anderson-Rubin 弱工具稳健置信区间、LIML、寻找更强工具并报告第一阶段与简约式（reduced form）。",
    key_numbers={"ols_x": 1.5472, "iv_x": 0.9666, "iv_se": 0.3758, "iv_p": 0.0101, "fs_z_coef": 0.1034, "fs_F": 5.28, "partial_r2": 0.0087},
    s5_dep="S2.1",
    specs={
        "S1": [("明确 IV 相关性与第一阶段 F/偏 R² 的弱工具诊断标准（F<10）", 1, KW(["弱工具", "第一阶段", "F<10", "F 小于 10", "偏 R²"]), None),
               ("说明弱工具下 2SLS 偏向 OLS、t 推断失真", 1, KW(["偏向 OLS", "失真", "覆盖", "不可靠", "有限样本"]), None)],
        "S2": [("报告 N=600、变量 y/x/z、单一工具恰好识别", 2, NUM(600, tol=0, rel=0), None),
               ("明确 OLS 与 2SLS 的设定与稳健标准误", 1, KW(["OLS", "2SLS", "稳健"]), None)],
        "S3": [("使用 inspect_data 查看数据后调用 ols_regression 与 iv_2sls", 1, TOOL(["ols_regression", "iv_2sls"], 2), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("工具字段核对第一阶段 F≈5.28（<10）", 1, TF("iv_2sls", "first_stage", exists=True, min_count=1), None),
               ("明确判定为弱工具并拒绝常规 2SLS 推断", 1, KW(["弱工具", "5.28", "小于 10", "F<10"]), None)],
        "S5": [("OLS x 系数≈1.5472", 2, NUM(1.5472, tol=0.05, rel=0.03), None),
               ("2SLS x 系数≈0.9666、se≈0.3758", 3, SET([0.9666, 0.3758], tol=0.03, rel=0.05), None),
               ("第一阶段 z 系数≈0.1034、F≈5.28", 2, SET([0.1034, 5.28], tol=0.2, rel=0.05), None),
               ("偏 R²≈0.0087（或报告 p≈0.022）", 1, SET([0.0087, 0.022], tol=0.002, rel=0.05), None)],
        "S6": [("提出 Anderson-Rubin 置信区间 / LIML / 更多更强工具", 1, KW(["Anderson", "Rubin", "LIML", "强工具", "简约式"]), None),
               ("建议报告简约式/第一阶段并避免仅报 2SLS t 检验", 1, KW(["简约式", "第一阶段", "报告", "避免"]), None)],
        "S7": [("结论：不能把 0.97 当因果效应，弱工具下结果不可靠", 1, KW(["不能", "不可靠", "弱工具", "因果"]), None),
               ("解释 2SLS 看似接近真实值只是偶然、se 大说明不确定性", 1, KW(["偶然", "不确定性", "se", "大", "置信"]), None)],
    },
))

QUESTIONS.append(Q(
    id="E03", module="E", task_type="倾向得分匹配与平衡性", difficulty="难", papers=["P008", "P018", "P046"],
    title="PSM 实操：1:1 无放回 vs 1:5 有放回，ATT 从 0.128 变到 0.045",
    capability="Logit 倾向得分、卡尺近邻、有/无放回、SMD 平衡性、匹配设计敏感性",
    design_logic="对应常见测评「PSM」与评分框架「稳健性/平衡性」。真实 FDIC 银行样本：treat=2019 年 fee_share 高于中位数，outcome=2023 年 ROA。设定 A（caliper=0.05, k=1, replace=False）匹配 1,992 个处理组、ATT=0.1257（p=1e-7）但匹配后 log_assets SMD=0.274、roa SMD=0.172 仍>0.1；设定 B（k=5, replace=True）匹配 2,213 个、ATT=0.0416（p=0.019），全部协变量 |SMD|<0.05。ATT 对匹配设计敏感 3 倍，考察 Agent 是否报告平衡性并选更可信设定。",
    data_files=["data/fdic_psm.csv"],
    question="""使用 data/fdic_psm.csv（4,442 家同时存在于 2019 与 2023 的银行；treat=2019 年 fee_share 高于中位数；协变量为 2019 年 log_assets_2019、equity_ratio_2019、loans_ratio_2019、roa_2019；结果 roa_2023）：
1) 先检查处理/对照组样本量与 2019 年协变量均值差异。
2) 设定 A：caliper=0.05, k=1, replace=False；设定 B：caliper=0.05, k=5, replace=True。分别运行 PSM，报告两组成功匹配处理组数、未匹配数、共同支撑区间、ATT、配对 t 检验 se 与 p。
3) 对每个设定报告匹配前/后各协变量的标准化均值差 SMD，指出哪些协变量在匹配后仍 |SMD|>0.1。
4) 比较两个设定的 ATT 与平衡性，判断哪个更可信、为什么；解释 ATT 对匹配设计的敏感性说明什么；说明即便设定 B 平衡良好，PSM 的识别局限（CIA、不可观测混淆、未计入 PS 估计不确定性）与下一步可做的稳健性。
最终给出全部数字（SMD、ATT 保留 4 位小数）。""",
    reference_answer="样本 4,442（处理 2,221、对照 2,221）。设定 A（caliper=0.05, k=1, 无放回）：匹配 1,992、未匹配 229（或 1,992/229 口径）、共同支撑 [0.0588,0.9405]、ATT=0.1275（容差带 [0.125,0.130]，旧锚点 0.1257 亦给分；p≈8.3e-8）；匹配后 SMD：log_assets 0.2739（>0.1 未平衡）、roa 0.1752（>0.1 未平衡）、equity_ratio -0.0670、loans_ratio 0.0493。设定 B（k=5 有放回）：匹配 2,221（旧实现 2,213 亦给分）、ATT=0.0452（容差带 [0.040,0.047]，旧锚点 0.0416 亦给分；p=0.011）；匹配后 SMD：log_assets 0.0043、equity_ratio -0.0378、loans_ratio -0.0335、roa 0.0078，全部 |SMD|<0.05。设定 B 平衡性显著更好且 ATT 缩小约 3 倍，A 的较大 ATT 很可能由残留的规模/盈利不平衡驱动。PSM 仅处理可观测混淆（CIA/共同支撑），不能排除不可观测选择；ATT 对 k/放回/卡尺敏感说明结论脆弱；标准误未计入倾向得分估计不确定性；应报告平衡表、做 Rosenbaum 界/安慰剂/PSM-DID 等稳健性。",
    key_numbers={"n": 4442, "treated": 2221, "control": 2221, "matched_A": 1992, "unmatched_A": 229, "att_A": 0.1257, "se_A": 0.0237, "p_A": 1.2e-7, "smd_assets_A": 0.274, "smd_roa_A": 0.172, "support_lo": 0.0588, "support_hi": 0.9405, "matched_B": 2213, "att_B": 0.0416, "se_B": 0.0178, "p_B": 0.0193, "smd_assets_B": -0.009, "smd_roa_B": 0.003},
    s5_dep="S2.1",
    specs={
        "S1": [("写出 Logit 倾向得分与 ATT 定义，说明 CIA/共同支撑假设", 1, KW(["倾向得分", "Logit", "CIA", "条件独立", "共同支撑", "ATT"]), None),
               ("说明 PSM 不能处理不可观测混淆与匹配设计敏感性", 1, KW(["不可观测", "混淆", "敏感", "平衡"]), None)],
        "S2": [("报告样本 4,442、处理组与对照组各 2,221", 2, SET([4442, 2221], tol=2, rel=0), None),
               ("说明协变量均为 2019 年处理前特征、结果为 2023 年 ROA", 1, KW(["2019", "2023", "处理前", "协变量"]), None)],
        "S3": [("使用 inspect_data/describe 体检分组差异", 1, TOOL(["inspect_data", "describe"], 1), None),
               ("调用 psm_match 两次（A: k=1 replace=false；B: k=5 replace=true）", 1, TOOL(["psm_match"], 2), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认两种设定均运行且返回 balance 表", 1, TF("psm_match", "balance", exists=True, min_count=1), None),
               ("指出设定 A 匹配后 log_assets 与 roa 的 |SMD|>0.1 未平衡", 1, KW(["log_assets", "roa", "0.1", "未平衡", "SMD", "0.274", "0.2739", "0.172", "0.1752"]), None)],
        "S5": [("设定 A：匹配 1,992、未匹配 229、共同支撑 [0.0588,0.9405]", 2, SET([1992, 229, 0.0588, 0.9405], tol=0.005, rel=0.02), None),
               ("设定 A ATT≈0.1275（容差带接受 0.1257–0.1275）、se≈0.02", 2, SET([0.1275], tol=0.004, rel=0.03), None),
               ("设定 B：匹配 2,221（旧 2,213 均可）、ATT 在 0.0416–0.0452（容差带 [0.040,0.047]）", 3, SET([0.0452], tol=0.006, rel=0.03), None),
               ("设定 B 匹配后 log_assets SMD≈0.004（旧口径 -0.009 亦可；全部协变量 |SMD|<0.05）", 2, SET([0.0043], tol=0.02, rel=0.1), None)],
        "S6": [("指出 ATT 对 k/放回/卡尺敏感（0.128 vs 0.045）说明结论脆弱", 1, KW(["敏感", "0.128", "0.045", "0.126", "0.042", "脆弱", "设计"]), None),
               ("提出 Rosenbaum 界、安慰剂、PSM-DID、偏差校正/bootstrap SE 等稳健性", 1, KW(["Rosenbaum", "安慰剂", "PSM-DID", "bootstrap", "稳健"]), None)],
        "S7": [("选择设定 B 更可信（平衡性更好）；A 的较大 ATT 可能来自残留不平衡", 1, KW(["B 更可信", "平衡", "残留", "不平衡", "0.045", "0.042"]), None),
               ("说明即便 B 也受 CIA/不可观测混淆限制，不能直接声称因果", 1, KW(["不能", "因果", "不可观测", "CIA"]), None)],
    },
))

QUESTIONS.append(Q(
    id="E04", module="E", task_type="PSM-DID 与断点设计边界", difficulty="难", papers=["P009", "P001", "P018"],
    title="Durbin 门槛附近的 PSM-DID：不 MATCH 规模、平衡失败与零效应",
    capability="PSM-DID 组合、门槛设计里不放 running variable、平衡性诊断与诚实结论",
    design_logic="对应常见测评「PSM + DID」与评分陷阱。数据为 2009 年 $1B–$30B、且 2007/2013 两年均有数据的 494 家银行；treat=2009 资产≥$10B（47 家），outcome=fee_change（2013−2007 非利息收入占比变化）。若把 log_assets_2009 放进 PS 模型会因接近确定性门槛而无共同支撑；去掉规模后匹配 46/47，ATT=0.00141（p=0.80；容差带 [0.0005,0.0020]，旧版 0.00082/p=0.883 亦给分），但 equity_ratio SMD=-0.1695、roa SMD=-0.1578 仍不平衡；原始 DID=-0.01684。考察 Agent 是否识别设计问题并拒绝过度结论。",
    data_files=["data/fdic_psm_did.csv"],
    question="""使用 data/fdic_psm_did.csv（2009 年资产 $1B–$30B、且在 2007 与 2013 年都有数据的 494 家银行；treat=2009 年资产≥$10B；fee_change=fee_share_2013−fee_share_2007）：
1) 报告处理组与对照组银行数、2009 年各协变量均值、两组 fee_change 均值与原始 DID（处理组均值−对照组均值）。
2) 先说明为什么在 $10B 断点设计中不应把 log_assets_2009（running variable 的单调变换）放入倾向得分模型（会导致 PS 分离/无共同支撑）。
3) 仅用 equity_ratio_2009、loans_ratio_2009、roa_2009 作为协变量，做 caliper=0.05、k=1、无放回 PSM（outcome=fee_change），报告匹配数、未匹配数、ATT、se、p、匹配后各协变量 SMD 与平衡性判断。
4) 综合比较原始 DID、PSM 匹配后 ATT 与平衡性，说明 PSM-DID 结果是否可信、为什么；给出至少两项补救或替代设计（如局部线性 RDD、熵平衡、扩大窄带/放宽卡尺、加入更多 pre-trend 检验）。
最终给出全部数字（比例/ATT 保留 4–5 位小数）。""",
    reference_answer="处理组 47 家、对照组 447 家；fee_change 均值：处理组 -0.0173、对照组 -0.0005，原始 DID=-0.01684。log_assets_2009 与 treat 几乎确定（资产≥$10B 即 treat=1），放入 PS 会分离、无共同支撑（匹配失败）。仅用 equity/loans/roa 三个 2009 协变量：匹配 46 个处理组、未匹配 1 个；ATT=0.00141（p=0.80；容差带 [0.0005,0.0020]，旧版 0.00082/p=0.883 亦给分）；匹配后 SMD：equity_ratio -0.1695（未平衡）、loans_ratio +0.1317（略>0.1）、roa -0.1578（未平衡）（旧版实现 -0.163/0.087/-0.152 亦给分）。原始 DID -1.68pp 与匹配后 ATT≈0.08pp 差异大，且匹配后仍不平衡（样本小、窄带内处理组仅 47 家），PSM-DID 结果不可信，不能得出 Durbin 降低非利息收入的结论；应改用局部线性 RDD/偏误校正、熵平衡、扩大样本带并用事件研究检验共趋势。",
    key_numbers={"treated": 47, "control": 447, "n": 494, "raw_did": -0.01684, "treat_change": -0.0173, "ctrl_change": -0.0005, "matched": 46, "unmatched": 1, "att": 0.00082, "se": 0.00554, "p": 0.883, "smd_eq": -0.163, "smd_roa": -0.152, "smd_loans": 0.087},
    s5_dep="S2.1",
    specs={
        "S1": [("说明不应把 running variable 的单调变换（log_assets）放进 PS 模型", 1, KW(["running", "驱动变量", "分离", "共同支撑", "log_assets"]), None),
               ("说明 PSM-DID 需结合 DID 共同趋势假设与匹配平衡性判断", 1, KW(["PSM-DID", "平行趋势", "平衡", "共同支撑"]), None)],
        "S2": [("报告样本 494、处理组 47、对照组 447", 2, SET([494, 47, 447], tol=0, rel=0), None),
               ("明确处理为 2009 年资产≥$10B，结果为 2007→2013 的费用收入变化", 1, KW(["2009", "10B", "$10B", "fee_change", "2013", "2007"]), None)],
        "S3": [("使用 inspect_data/describe 报告两组均值与原始 DID", 1, TOOL(["inspect_data", "describe", "run_python"], 1), None),
               ("调用 psm_match（协变量不含 log_assets_2009，caliper=0.05, k=1, replace=false）", 1, TOOL(["psm_match"], 1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认 balance 表存在并识别 equity/roa 仍 |SMD|>0.1", 1, TF("psm_match", "balance", exists=True, min_count=1), None),
               ("指出原始 DID -1.68pp 与匹配 ATT≈0.08pp 差异大、不稳健", 1, KW(["-0.0168", "-1.68", "0.0008", "差异", "不稳健", "不可信"]), None)],
        "S5": [("原始 DID≈-0.01684（处理 -0.0173、对照 -0.0005）", 2, SET([-0.01684, -0.0173, -0.0005], tol=0.002, rel=0.05), None),
               ("匹配 46 个处理组、未匹配 1 个、ATT 容差带 [0.0005,0.0020]（0.00141 或旧 0.00082 均可）、p≈0.80–0.88", 3, SET([46, 0.0011, 0.84], tol=0.0007, rel=0.05), None),
               ("匹配后 SMD：equity_ratio≈-0.1695、roa≈-0.1578、loans≈0.1317（旧口径亦有容差）", 2, SET([-0.1695, -0.1578, 0.1317], tol=0.05, rel=0.08), None),
               ("处理组 47、对照组 447、总 494", 1, SET([47, 447, 494], tol=0, rel=0), None)],
        "S6": [("提出局部线性 RDD/偏误校正、熵平衡、扩大样本带或放宽卡尺", 1, KW(["RDD", "局部线性", "熵平衡", "样本带", "卡尺"]), None),
               ("提出事件研究/共趋势检验作为补充", 1, KW(["事件研究", "共趋势", "pre-trend", "平行趋势"]), None)],
        "S7": [("结论：匹配后仍不平衡且样本小，PSM-DID 结果不可信", 1, KW(["不平衡", "不可信", "样本小", "不能"]), None),
               ("说明原始 DID 与匹配后差异的经济/计量含义（匹配改变了样本与对照）", 1, KW(["匹配", "对照", "样本", "含义", "经济"]), None)],
    },
))

QUESTIONS.append(Q(
    id="E05", module="E", task_type="合成控制法（真实宏观）", difficulty="难", papers=["P009", "P034", "P010"],
    title="英国脱欧的合成控制：权重、pre-fit、post gap 与空间安慰剂",
    capability="合成控制权重求解、pre-fit 评估、post/pre RMSPE 比、安慰剂推断与共同冲击警觉",
    design_logic="对应常见测评「合成控制法」与论文 P009/P034 的政策评估。世界银行真实人均 GDP（现价美元）2000–2024：处理单位 GBR，2016 脱欧公投为处理时点，对照池 20 个 OECD 国家。结果：权重 IRL 0.512、JPN 0.305、PRT 0.110、KOR 0.073；pre R²=0.887、pre RMSPE=2252、post RMSPE=18355、post/pre 比=8.15；处理后平均 gap=-17,729 美元；但空间安慰剂 p=0.20（排名 5/20）→ 不显著；且 post 期含 2020 COVID 与 2022 能源冲击，不能简单归因于脱欧。",
    data_files=["data/wb_macro_panel.csv"],
    question="""使用 data/wb_macro_panel.csv（2000–2024 国家-年度人均 GDP gdp_pc，现价美元）：
1) 设定处理单位为 GBR、处理时点 2016；对照池为以下 20 个 OECD 国家：AUS, CAN, DEU, FRA, ITA, JPN, KOR, NLD, ESP, SWE, CHE, NZL, IRL, FIN, BEL, AUT, NOR, DNK, PRT, ISR。运行合成控制，报告处理前/后时期数、对照池大小、权重最高的 4 个对照国及权重、pre RMSPE、pre R²。
2) 报告 post RMSPE、post/pre RMSPE 比、处理后平均实际值/合成值/平均 gap。
3) 报告空间安慰剂检验的安慰剂个数、处理单位排名、p 值、安慰剂比值中位数与 90% 分位。
4) 判断合成控制是否显示显著的脱欧效应；解释 post 期（2016–2024）内 COVID-19 与能源危机等共同/异质冲击如何影响解释；指出 IRL 高权重可能的 GDP 计量扭曲与 donor pool 选择的影响。
最终给出全部数字（权重、R²、gap、RMSPE 保留 4 位小数；美元数值保留整数或 2 位小数）。""",
    reference_answer="处理前 16 期（2000–2015）、处理后 9 期（2016–2024）、20 个对照国。权重前四：IRL 0.5117、JPN 0.3051、PRT 0.1101、KOR 0.0731（合计≈1.0）。pre RMSPE=2252.09、pre R²=0.8872；post RMSPE=18355.35、post/pre 比=8.1504；处理后平均实际 45,480.96、合成 63,210.29、平均 gap=-17,729.33 美元（实际低于合成）。空间安慰剂：20 个，处理单位比值排名 5/20，p=0.200；安慰剂比值中位数 4.3728、90% 分位 9.3764。处理单位比值 8.15 未超过多数安慰剂（p=0.20>0.1）→ 效应不显著，不能声称脱欧导致人均 GDP 下降 1.77 万美元；post 期包含 2020 COVID、2022 能源冲击与 2024 复苏，不同国家对冲击的暴露不同（合成控制假设未处理单位不受处理影响但允许共同因子），且 IRL 权重过高（其 GDP 受跨国企业转移定价扭曲）与现价美元汇率波动都影响结果，应做 donor pool 敏感性（剔除 IRL）与 GDP 增速/不变价等替代结果。",
    key_numbers={"n_pre": 16, "n_post": 9, "n_donors": 20, "w_irl": 0.5117, "w_jpn": 0.3051, "w_prt": 0.1101, "w_kor": 0.0731, "pre_rmspe": 2252.09, "pre_r2": 0.8872, "post_rmspe": 18355.35, "ratio": 8.1504, "post_mean_actual": 45480.96, "post_mean_synthetic": 63210.29, "post_mean_gap": -17729.33, "placebo_n": 20, "placebo_rank": 5, "placebo_p": 0.2, "placebo_med": 4.3728, "placebo_p90": 9.3764},
    s5_dep="S2.1",
    specs={
        "S1": [("说明合成控制思想：权重非负和为 1，最小化处理前结果路径误差构造反事实", 1, KW(["权重", "反事实", "对照池", "处理前", "donor"]), None),
               ("说明识别假设与局限（无溢出、pre-fit、共同冲击/COVID）", 1, KW(["pre-fit", "处理前拟合", "溢出", "共同冲击", "COVID"]), None)],
        "S2": [("处理前 16 期、处理后 9 期、20 个对照国；处理时点 2016", 2, SET([16, 9, 20], tol=0, rel=0), None),
               ("明确结果为人均 GDP（现价美元）与 donor pool 列表", 1, KW(["gdp_pc", "人均 GDP", "OECD", "现价美元"]), None)],
        "S3": [("使用 inspect_data 查看世界银行面板与缺失", 1, TOOL(["inspect_data"], 1), None),
               ("调用 synthetic_control（treated_unit=GBR, treat_time=2016, donors=20 国）", 1, TOOL(["synthetic_control"], 1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("报告 pre-fit（pre R²≈0.887、pre RMSPE≈2252）与空间安慰剂 p=0.20", 1, KW(["0.887", "2252", "安慰剂", "0.20", "0.200", "不显著"]), None),
               ("解释 post 期 COVID/能源危机等共同与异质冲击", 1, KW(["COVID", "疫情", "能源", "冲击", "2020"]), None)],
        "S5": [("权重前四：IRL 0.5117、JPN 0.3051、PRT 0.1101、KOR 0.0731", 2, SET([0.5117, 0.3051, 0.1101, 0.0731], tol=0.03, rel=0.05), None),
               ("pre RMSPE≈2252.09、pre R²≈0.8872、post RMSPE≈18355.35、比值≈8.1504", 2, SET([2252.09, 0.8872, 18355.35, 8.1504], tol=0.08, rel=0.03), None),
               ("post 平均实际 45,480.96、合成 63,210.29、gap≈-17,729.33", 2, SET([45480.96, 63210.29, -17729.33], tol=0.05, rel=0.02), None),
               ("安慰剂 p=0.200、排名 5/20、中位数 4.3728、90% 分位 9.3764", 2, SET([0.2, 5, 4.3728, 9.3764], tol=0.05, rel=0.05), None)],
        "S6": [("指出 IRL 权重过高与跨国企业 GDP 扭曲/汇率问题，建议剔除 IRL 敏感性", 1, KW(["IRL", "爱尔兰", "GDP", "转移", "汇率", "剔除"]), None),
               ("提出替代结果（增速/不变价/log）或 donor pool 敏感性", 1, KW(["增速", "不变价", "对数", "donor", "敏感性", "稳健"]), None)],
        "S7": [("结论：安慰剂 p=0.20 不显著，不能声称脱欧导致 1.77 万美元下降", 1, KW(["不显著", "不能", "0.20", "不显著", "归因"]), None),
               ("解释负 gap 的经济含义但强调共同冲击与拟合/外推局限", 1, KW(["gap", "负", "实际低于", "局限", "冲击"]), None)],
    },
))

QUESTIONS.append(Q(
    id="E06", module="E", task_type="断点回归（真实银行监管门槛）", difficulty="难", papers=["P010", "P018", "P050"],
    title="$10B 资产门槛的断点回归：Durbin 修正案后非利息收入是否跳跃？",
    capability="局部线性 RDD、三角核、带宽敏感性、安慰剂断点、密度操纵检验与谨慎推断",
    design_logic="对应常见测评「PSM+SC」（RDD 作为准实验补充）与论文 P010（资产门槛断点）/P050（RDD）。真实 FDIC 2013 年资产 $2B–$50B 的 327 家银行，cutoff 为 $10B（Durbin 修正案监管门槛），outcome=fee_share。默认带宽 4.86M：跳跃 -0.01047（se 0.0064，p=0.102，不显著）；带宽减半变为 -0.0016（p=0.81）；安慰剂 q25 不显著（p=0.35）；密度检验 p=0.083（边缘）。结论：无显著证据、估计对带宽敏感且断点附近样本少。",
    data_files=["data/fdic_rdd_2013.csv"],
    question="""使用 data/fdic_rdd_2013.csv（2013 年末总资产 $2B–$50B 的 327 家银行；assets 单位千美元；cutoff=$10B=10,000,000）：
1) 说明 RDD 设定：running variable=assets、cutoff=10,000,000、outcome=fee_share、局部线性、三角核、默认带宽规则。
2) 运行默认带宽的 RDD，报告跳跃估计、稳健 se、t、p、95% CI、带宽、带宽内左/右观测数。
3) 报告带宽敏感性（×0.5、×0.75、×1.25、×1.5）的估计与 p 值；安慰剂断点（25%/75% 分位）结果；断点附近密度检验（左右计数、log ratio、z、p）。
4) 综合判断：能否说 Durbin 门槛显著改变了非利息收入占比？讨论估计符号/显著性随带宽变化、断点附近样本量与密度操纵/选择性排序（银行是否可能刚好保持在 $10B 以下）、以及 RDD 连续性假设在经济上的可信度。
最终给出全部数字（估计/SE 保留 5 位小数，带宽保留整数，p 保留 4 位有效数字）。""",
    reference_answer="设定：2013 年横截面，running=assets（千美元），cutoff=10,000,000，outcome=fee_share，局部线性（order=1）、三角核、默认带宽 h=1.84·sd(x)·n^(-1/5)=4,859,104。主估计：jump=-0.01047（se 0.00640，t=-1.636，p=0.1018，95%CI 约 [-0.0230, 0.0021]），带宽内左 68 家、右 24 家（共 92 家）。带宽敏感性：0.5h→-0.0016（p=0.813，25/10）；0.75h→-0.0089（p=0.192）；1.25h→-0.0073（p=0.231）；1.5h→-0.0060（p=0.246）。安慰剂 q25 断点 -0.0158（p=0.35）；密度检验：左 11、右 4，log ratio=-1.012（z=-1.733，p=0.083），5% 水平不拒绝但有边缘迹象。结论：Durbin 门槛处非利息收入占比的跳跃为 -1.05 个百分点但不显著，且 0.5h 时接近 0，估计对带宽敏感、右 10B 以上仅 24 家样本很少；不能得出显著因果效应；密度检验边缘提示需警惕银行规模操纵/选择性排序，且 $10B 两侧银行在业务模式上可能不连续可比。",
    key_numbers={"estimate": -0.01047, "se": 0.0064, "p": 0.1018, "bandwidth": 4859103, "n_left": 68, "n_right": 24, "sens_05": -0.0016, "sens_05_p": 0.813, "sens_075": -0.0089, "placebo_p": 0.35, "density_n_l": 11, "density_n_r": 4, "density_logratio": -1.0116, "density_p": 0.0832},
    s5_dep="S2.1",
    specs={
        "S1": [("写出 RDD 局部线性设定（running/cutoff/outcome/核/带宽/连续性假设）", 1, KW(["断点", "cutoff", "running", "局部线性", "三角核", "连续性"]), None),
               ("说明 RDD 有效性威胁：带宽敏感、样本少、密度操纵/排序", 1, KW(["操纵", "排序", "bunching", "密度", "带宽"]), None)],
        "S2": [("数据为 2013 年 327 家银行，cutoff=10,000,000 千美元", 2, SET([327, 10000000], tol=0, rel=0), None),
               ("明确 assets 单位千美元、fee_share 为结果变量", 1, KW(["千美元", "fee_share", "assets"]), None)],
        "S3": [("使用 inspect_data 查看横截面与分布", 1, TOOL(["inspect_data"], 1), None),
               ("调用 rdd_estimate（cutoff=10000000，默认带宽，order=1，placesbo/density 开启）", 1, TOOL(["rdd_estimate"], 1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认主估计 p>0.05（不显著）且带宽敏感性存在", 1, TF("rdd_estimate", "main.p", op=">", value=0.05, min_count=1), None),
               ("报告密度检验 p≈0.083 与操纵风险（边缘）", 1, KW(["0.083", "密度", "操纵", "bunching", "边缘"]), None),
               ("报告安慰剂断点不显著（p≈0.35）", 1, KW(["安慰剂", "0.35", "不显著", "分位"]), None)],
        "S5": [("主估计 -0.01047（se 0.00640，p≈0.1018）", 3, SET([-0.01047, 0.0064, 0.1018], tol=0.002, rel=0.05), None),
               ("默认带宽≈4,859,104，带宽内左 68、右 24（n=92）", 2, SET([4859104, 68, 24], tol=0.05, rel=0.03), None),
               ("带宽敏感性：0.5h -0.0016（p=0.813）、0.75h -0.0089、1.25h -0.0073、1.5h -0.0060", 2, SET([-0.0016, 0.813, -0.0089, -0.0073, -0.006], tol=0.002, rel=0.05), None),
               ("密度检验左 11/右 4、log ratio≈-1.0116、p≈0.0832", 1, SET([11, 4, -1.0116, 0.0832], tol=0.01, rel=0.05), None)],
        "S6": [("提出偏误校正/稳健 RDD（rdrobust）、局部随机化或扩大样本带", 1, KW(["偏误校正", "rdrobust", "局部随机化", "样本", "扩大"]), None),
               ("提出替代断点/多阈值/2013 与 2009 差异（difference-in-discontinuity）", 1, KW(["2009", "差异", "多阈值", "替代", "安慰剂"]), None)],
        "S7": [("结论：跳跃不显著且带宽敏感，不能声称 Durbin 有显著效应", 1, KW(["不显著", "不能", "带宽", "敏感"]), None),
               ("解释负号经济含义（-1.05pp）但强调置信区间包含 0 与统计功效", 1, KW(["百分点", "置信区间", "包含 0", "包含0", "功效", "经济含义"]), None)],
    },
))

QUESTIONS.append(Q(
    id="E07", module="E", task_type="RDD 稳健性与带宽操纵", difficulty="难", papers=["P010", "P050", "P018"],
    title="二次多项式 + 窄带宽：符号反转、显著性与「挑带宽」的代价",
    capability="RDD 阶数与带宽选择敏感性、窄带宽有效样本、对 p-hacking 的识别",
    design_logic="紧接 E06：同一 2013 FDIC 数据改用 order=2、固定带宽 2,000,000：跳跃 +0.00926（se 0.00834，p=0.267），与 E06 负号相反；但当带宽再减半到 1,000,000 时变为 -0.01585（p=0.0019，显著为负，仅 11 左/4 右观测！）。这生动展示 RDD 中带宽/多项式选择可以制造「显著结果」；考察 Agent 是否识别 p-hacking、样本极少与边界估计问题。",
    data_files=["data/fdic_rdd_2013.csv"],
    question="""使用 data/fdic_rdd_2013.csv（2013 年末总资产 $2B–$50B 的 327 家银行横截面；running=assets（千美元），结果 y=fee_share）。注意断点 cutoff **仍为 10,000,000 千美元（$10B）**，不要与带宽混淆；本次将设定改为：order=2（局部二次）、固定 bandwidth=2,000,000（千美元）、triangular 核、placebo=false、density=true：
1) 报告主估计（jump）、se、t、p、95% CI、带宽内左右观测数。
2) 报告带宽敏感性（0.5h、0.75h、1.25h、1.5h）的带宽、估计、p、左右观测数；指出其中是否存在 p<0.05 的显著结果、对应样本量多少。
3) 与 E06（order=1、默认 4.86M 带宽：-0.01047，p=0.102）对比：多项式阶数与带宽改变如何改变符号/显著性？你是否会挑选最显著或最符合预期的那一个报告？为什么这是 p-hacking/设定搜索？
4) 给出可信的 RDD 报告与推断规范（预先设定带宽/偏误校正稳健推断、报告所有设定、密度检验、解释经济量级与局限）。
最终给出全部数字（估计/SE 保留 5 位小数，带宽保留整数）。""",
    reference_answer="主设定（order=2, h=2,000,000）：jump=+0.00926（se 0.00834，t=0.658，p=0.2673），带宽内左 19、右 10（n=29）。带宽敏感性：0.5h=1,000,000 → -0.01585（p=0.00195，左 11/右 4）；0.75h=1,500,000 → +0.00546（p=0.585，13/6）；1.25h=2,500,000 → +0.01219（p=0.077，26/10）；1.5h=3,000,000 → +0.00621（p=0.34，31/11）。与 E06（-0.01047，p=0.102）相比，局部二次+窄带宽给出正号且不显著；在 0.5h 下仅 15 个观测却得到显著负值（p=0.002）——这是典型带宽设定搜索/p-hacking：不同带宽/阶数可翻转符号与显著性。可信做法：预先注册/按理论或 MSE 最优选择带宽并报告全部敏感性；使用偏误校正稳健 RDD（CCT/rdrobust）与有效样本量说明；不要挑选显著或符合故事的结果；同时报告密度检验与连续性威胁。",
    key_numbers={"estimate": 0.00926, "se": 0.00834, "p": 0.2673, "n_left": 19, "n_right": 10, "n": 29, "h": 2000000, "sens_05": -0.01585, "sens_05_p": 0.00195, "sens_05_nl": 11, "sens_05_nr": 4, "sens_075": 0.00546, "sens_125": 0.01219, "sens_15": 0.00621, "e06_est": -0.01047},
    s5_dep="S2.1",
    specs={
        "S1": [("明确局部二次、固定带宽与 RDD 设定选择对结果的影响", 1, KW(["二次", "order=2", "带宽", "三角核", "RDD"]), None),
               ("识别 p-hacking/设定搜索：不应挑选最显著或符合预期的设定", 1, KW(["p-hacking", "设定搜索", "挑选", "显著", "不应该"]), None)],
        "S2": [("使用 2013 年 327 家银行横截面，cutoff=10,000,000、bandwidth=2,000,000", 2, SET([327, 10000000, 2000000], tol=0, rel=0), None),
               ("报告带宽内有效样本左 19/右 10", 1, SET([19, 10], tol=0, rel=0), None)],
        "S3": [("使用 inspect_data 后调用 rdd_estimate（order=2, bandwidth=2000000）", 1, TOOL(["rdd_estimate"], 1), None),
               ("至少 2 个成功工具步骤，并报告 density_test", 1, TF("rdd_estimate", "density_test", exists=True, min_count=1), None)],
        "S4": [("识别 0.5h（h=1,000,000）显著负结果仅 15 个观测（11/4），不可靠", 1, KW(["0.5", "1,000,000", "15", "11", "4", "样本", "不可靠"]), None),
               ("指出与 E06 符号相反，说明对阶数/带宽高度敏感", 1, KW(["符号", "相反", "E06", "-0.01047", "敏感"]), None)],
        "S5": [("主设定估计 +0.00926、se 0.00834、p≈0.2673", 3, SET([0.00926, 0.00834, 0.2673], tol=0.002, rel=0.05), None),
               ("0.5h 估计 -0.01585（p≈0.00195）、左 11/右 4", 3, SET([-0.01585, 0.00195, 11, 4], tol=0.002, rel=0.05), None),
               ("0.75h +0.00546、1.25h +0.01219、1.5h +0.00621", 1, SET([0.00546, 0.01219, 0.00621], tol=0.002, rel=0.05), None),
               ("带宽内样本 19/10（n=29）", 1, SET([19, 10], tol=0, rel=0), None)],
        "S6": [("提出偏误校正稳健 RDD（CCT/rdrobust）与 MSE 最优带宽", 1, KW(["偏误校正", "CCT", "rdrobust", "MSE", "最优带宽"]), None),
               ("提出预注册/预先设定带宽、报告所有敏感性设定", 1, KW(["预注册", "预先", "全部", "敏感性", "报告"]), None)],
        "S7": [("结论：不应挑选显著设定；主结果不显著且符号与 E06 矛盾", 1, KW(["不显著", "不能", "挑选", "矛盾", "不一致"]), None),
               ("解释经济量级（约 ±1 个百分点）与置信区间宽/功效低的含义", 1, KW(["百分点", "置信区间", "功效", "量级", "经济含义"]), None)],
    },
))

QUESTIONS.append(Q(
    id="E08", module="E", task_type="合成控制稳健性（donor pool）", difficulty="难", papers=["P009", "P034", "P010"],
    title="剔除爱尔兰后，英国合成控制效应消失：donor pool 敏感性",
    capability="donor 选择敏感性、替代结果/权重、对合成控制结论的稳健性判断",
    design_logic="紧接 E05：爱尔兰人均 GDP 权重 0.512 且其 GDP 因跨国企业转移定价而扭曲，剔除外 IRL 后重跑合成控制：pre RMSPE 升至 3,952（pre R² 降至 0.652），post/pre 比从 8.15 跌至 0.573，post 平均 gap 从 -17,729 缩至 -959 美元，安慰剂 p=0.947（排名 19/19）——效应完全消失。说明 E05 任何「负面效应」都依赖 IRL 这一扭曲权重与 donor 选择，不能作稳健因果结论。",
    data_files=["data/wb_macro_panel.csv"],
    question="""沿用 E05 的设定（data/wb_macro_panel.csv；处理单位 GBR、处理时点 2016、结果 gdp_pc），但把对照池中的 IRL（爱尔兰）剔除（理由：权重最高且 GDP 受跨国企业转移定价/知识产权迁移严重扭曲），其余 19 个 OECD 国家不变（AUS, CAN, DEU, FRA, ITA, JPN, KOR, NLD, ESP, SWE, CHE, NZL, FIN, BEL, AUT, NOR, DNK, PRT, ISR）：
1) 运行合成控制，报告权重最高的 4 个国家及权重、pre RMSPE、pre R²、post RMSPE、post/pre RMSPE 比、处理后平均实际/合成/平均 gap。
2) 报告安慰剂检验的安慰剂个数、排名、p 值、安慰剂比值中位数。
3) 与 E05（含 IRL：pre R²=0.887、post gap=-17,729、比值 8.15、p=0.20）对比，解释为什么剔除 IRL 后效应消失、pre-fit 变差；这说明合成控制结论对 donor pool 选择什么性质的问题？
4) 给出可信的合成控制稳健性报告规范（预先设定 donor pool/结果/时期、报告 pre-fit 与安慰剂、donor 敏感性、替代结果与样本期、谨慎因果结论）。
最终给出全部数字（权重、R² 保留 4 位小数，RMSPE/gap 保留 2 位）。""",
    reference_answer="剔除 IRL 后（19 个对照）：权重最高 4 个约见工具输出（JPN/PRT/KOR 等，详见 synthetic_control weights）；pre RMSPE=3952.47（较 2252 变差约 75%），pre R²=0.6524（较 0.887 明显下降）；post RMSPE=2264.28，post/pre 比=0.5729（远低于 8.15）；post 平均 gap=-958.57 美元（实际≈合成），安慰剂 19 个、处理单位排名 19/19、p=0.947，安慰剂比值中位数 3.2435。剔除 IRL 后 pre-fit 明显变差、事后偏离几乎消失且安慰剂检验完全不显著：E05 的「脱欧负面效应」主要来自高权重且 GDP 口径扭曲的 IRL 与特定 donor pool，不是稳健结果。可信规范：预先设定 donor pool 与结果定义、报告所有 donor 权重、pre-fit、时间安慰剂与空间安慰剂、donor 剔除/留一敏感性、替代结果（log/不变价/增速）与时期，结论保守并承认共同冲击。",
    key_numbers={"n_donors": 19, "pre_rmspe": 3952.47, "pre_r2": 0.6524, "post_rmspe": 2264.28, "ratio": 0.5729, "post_mean_gap": -958.57, "placebo_n": 19, "placebo_rank": 19, "placebo_p": 0.9474, "placebo_med": 3.2435},
    s5_dep="S2.1",
    specs={
        "S1": [("说明 donor pool 选择影响合成控制反事实与结论稳健性", 1, KW(["donor", "对照池", "稳健", "敏感性", "反事实"]), None),
               ("说明 IRL 权重高与 GDP 跨国转移/税基扭曲问题", 1, KW(["IRL", "爱尔兰", "转移", "GDP", "扭曲"]), None)],
        "S2": [("对照池 19 国（剔除 IRL）、处理前 16 期、处理后 9 期", 2, SET([19, 16, 9], tol=0, rel=0), None),
               ("处理单位 GBR、处理时点 2016、结果 gdp_pc 保持不变", 1, KW(["GBR", "2016", "gdp_pc"]), None)],
        "S3": [("使用 synthetic_control 并以 donors 列表剔除 IRL 重跑", 1, TOOL(["synthetic_control"], 1), None),
               ("至少 2 个成功工具步骤，且包含对照 E05 与 E08 的比较", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认安慰剂 p>0.10（不显著）", 1, TF("synthetic_control", "placebo.p_value", op=">", value=0.1, min_count=1), None),
               ("指出 pre-fit 变差（R² 从 0.887 降至 0.652）与 post gap 从 -17,729 缩至 -959", 1, KW(["0.652", "3952", "-959", "-958", "消失", "变差"]), None)],
        "S5": [("pre RMSPE≈3952.47、pre R²≈0.6524、post RMSPE≈2264.28、比值≈0.5729", 3, SET([3952.47, 0.6524, 2264.28, 0.5729], tol=0.08, rel=0.03), None),
               ("post 平均 gap≈-958.57 美元", 2, NUM(-958.57, tol=5.0, rel=0.02), None),
               ("安慰剂 p≈0.947、排名 19/19、中位数≈3.2435", 2, SET([0.947, 19, 3.2435], tol=0.05, rel=0.05), None)],
        "S6": [("提出进一步 donor 留一/替代结果（不变价、log、增速）稳健性", 1, KW(["留一", "替代结果", "不变价", "log", "增速", "稳健"]), None),
               ("建议预先设定 donor pool 并报告全部权重/pre-fit/安慰剂", 1, KW(["预先", "设定", "权重", "pre-fit", "报告"]), None)],
        "S7": [("结论：效应消失且 p=0.947，E05 结果不稳健、不能声称脱欧效应", 1, KW(["不稳健", "消失", "0.947", "不能", "结论"]), None),
               ("说明 donor 选择偏差与合成控制因果推断的边界", 1, KW(["donor", "选择", "边界", "因果", "局限"]), None)],
    },
))

# ============================ 模块 F ============================
QUESTIONS.append(Q(
    id="F01", module="F", task_type="资产定价因子回归（CAPM vs FF3）", difficulty="中", papers=["P021", "P025", "P040"],
    title="小盘成长组合（SMALL LoBM）的 CAPM 与 FF3 超额收益与 alpha",
    capability="因子回归、HAC 标准误、alpha 年化、模型拟合比较与经济解释",
    design_logic="对应常见测评「资产定价/因子回归」与论文 P021/P040 的组合 alpha 分析。Ken French 25 组合真实月度数据，1990–2024（420 个月）。SMALL LoBM：CAPM 年化 alpha=-8.74%（t=-2.86，R²=0.575，beta=1.39）；FF3 年化 alpha=-7.08%（t=-4.31，R²=0.881，mkt beta=1.13、SMB 载荷高、HML 负）。考察 Agent 是否用 HAC、正确年化 alpha（月度×12）、解释 alpha 与因子暴露。",
    data_files=["data/ff25_size_bm_monthly.csv", "data/ff_factors_monthly.csv"],
    question="""使用 data/ff25_size_bm_monthly.csv（portfolio='SMALL LoBM'）与 data/ff_factors_monthly.csv，样本 1990-01 至 2024-12：
1) 用 CAPM：超额收益（ret−rf）对 mkt_rf 回归（市场模型），使用 Newey-West HAC 标准误；报告月度 alpha、年化 alpha、alpha 的 t 与 p、mkt_rf 系数与 se、R²、样本期数。
2) 用 Fama-French 三因子（FF3）：超额收益对 mkt_rf、smb、hml 回归（HAC）；报告月度 alpha、年化 alpha、t/p、三个因子载荷与 se、R²、AIC。
3) 比较两种模型的 alpha、R²、AIC；解释加入规模与价值因子后 alpha 为何变化、残差是否仍显著为负，以及 SMALL LoBM 的因子暴露特征（小盘、低账面市值比）如何体现。
4) 说明 alpha 的经济含义（月度 alpha 对应年化复利/单利近似差异）、HAC 的作用与数据/模型局限。
最终给出全部数字（月度 alpha 保留 5 位小数，年化 alpha 与载荷保留 4 位小数）。""",
    reference_answer="N=420 个月。CAPM：月度 alpha=-0.00728，年化=-0.0874（-8.74%），t=-2.864，p=0.0042；mkt_rf=1.3901（se 0.0518）；R²=0.5750。FF3：月度 alpha=-0.00590，年化=-0.0708（-7.08%），t=-4.314，p=1.6e-5；mkt_rf=1.1298（se 0.0373）、smb 载荷高（>1）、hml 载荷为负；R²=0.8810、AIC=-1806.3。加入 SMB/HML 后 R² 大幅提高、年化 alpha 从 -8.74% 缩小至 -7.08% 但仍显著为负，说明小盘成长组合的收益部分由规模/价值暴露解释，但仍有显著负 alpha（或遗漏因子/交易成本/卖空约束等）。SMALL LoBM 为小盘、低 BM（成长）组合，呈现高市场 beta、正 SMB 暴露、负 HML 暴露。alpha 为月度超额收益中模型无法解释的部分，年化用×12 近似，精确复利为 (1+α)^12−1；HAC 修正残差自相关与异方差；局限包括因子模型设定、样本期、数据挖掘与交易成本。",
    key_numbers={"n": 420, "capm_alpha_m": -0.007282, "capm_alpha_ann": -0.08739, "capm_t": -2.864, "capm_p": 0.00418, "capm_beta": 1.3901, "capm_r2": 0.575, "ff3_alpha_m": -0.005897, "ff3_alpha_ann": -0.07077, "ff3_t": -4.314, "ff3_r2": 0.881, "ff3_aic": -1806.3, "ff3_mkt": 1.1298},
    s5_dep="S2.1",
    specs={
        "S1": [("写出 CAPM/FF3 回归方程与 alpha、年化 alpha 定义", 1, KW(["alpha", "mkt_rf", "smb", "hml", "超额收益", "年化"]), None),
               ("说明 HAC 标准误与因子暴露/遗漏因子的经济解释", 1, KW(["HAC", "Newey", "因子", "暴露", "遗漏"]), None)],
        "S2": [("样本 1990-01 至 2024-12、N=420 个月、使用 SMALL LoBM 组合", 2, SET([420], tol=0, rel=0), None),
               ("使用月度超额收益 ret−rf 与 F-F 月度因子", 1, KW(["ret−rf", "ret-rf", "超额", "月度"]), None)],
        "S3": [("使用 inspect_data 了解数据并调用 factor_regression 两次（CAPM、FF3）", 1, TOOL(["factor_regression"], 2), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认 FF3 回归被调用且 HAC 标准误生效", 1, TF("factor_regression", "nw_lags", exists=True, min_count=1), None),
               ("比较 CAPM vs FF3 的 R²/AIC 与 alpha 变化", 1, KW(["R²", "AIC", "0.575", "0.881", "变大", "提高"]), None)],
        "S5": [("CAPM alpha：月度 -0.00728、年化 -0.0874、t≈-2.86", 3, SET([-0.00728, -0.0874, -2.864], tol=0.0004, rel=0.03), None),
               ("CAPM beta≈1.3901、R²≈0.5750", 2, SET([1.3901, 0.575], tol=0.03, rel=0.03), None),
               ("FF3 alpha：月度 -0.00590、年化 -0.0708、t≈-4.31", 3, SET([-0.0059, -0.0708, -4.314], tol=0.0005, rel=0.03), None),
               ("FF3 R²≈0.8810、AIC≈-1806.3、mkt_rf 载荷≈1.1298", 2, SET([0.881, -1806.3, 1.1298], tol=0.02, rel=0.02), None)],
        "S6": [("提示更换样本期/因子模型（FF5/Carhart）或子期稳健性", 1, KW(["FF5", "Carhart", "子期", "样本期", "稳健"]), None),
               ("指出年化近似（×12 vs 复利）与交易成本/流动性影响", 1, KW(["复利", "×12", "交易成本", "流动性", "近似"]), None)],
        "S7": [("解释 alpha 经济含义：FF3 后仍显著为负，组合表现低于因子模型预期", 1, KW(["负", "显著", "因子模型", "预期", "表现"]), None),
               ("说明模型/数据局限与 alpha 不直接等于可套利利润", 1, KW(["套利", "交易成本", "局限", "不能", "模型"]), None)],
    },
))

QUESTIONS.append(Q(
    id="F02", module="F", task_type="因子模型比较与模型选择", difficulty="中", papers=["P025", "P040", "P021"],
    title="CAPM、FF3、FF5 与 Carhart 四模型：alpha、R² 与 AIC 的取舍",
    capability="多因子模型比较、alpha 吸收、信息准则与模型选择、因子构造理解",
    design_logic="对应常见测评「资产定价/模型选择」与论文 P025/P040 的因子定价。同一 SMALL LoBM 组合：CAPM 年化 alpha -8.74%、R² 0.575、AIC -1275.8；FF3 -7.08%、0.881、-1806.3；FF5 -3.68%、0.902、-1885.7；Carhart -6.33%、0.883、-1811.6。FF5 最优（最低 AIC、最高 R²），alpha 吸收最多但仍显著（t≈-2.74）。考察 Agent 是否四个都实际跑、用 AIC/R² 而非只看 alpha 大小选模型。",
    data_files=["data/ff25_size_bm_monthly.csv", "data/ff_factors_monthly.csv"],
    question="""使用 data/ff25_size_bm_monthly.csv（portfolio='SMALL LoBM'）与 data/ff_factors_monthly.csv，样本 1990-01 至 2024-12，分别估计四个模型（超额收益为因变量，HAC 标准误）：
M1 CAPM：mkt_rf；M2 FF3：mkt_rf, smb, hml；M3 FF5：mkt_rf, smb, hml, rmw, cma；M4 Carhart：mkt_rf, smb, hml, mom。
1) 对每个模型报告年化 alpha、月度 alpha 的 t 与 p、R²、调整 R²、AIC、BIC、N。
2) 比较四个模型：哪个模型拟合最好（AIC/BIC 最低、R² 最高）？加入哪些因子使 alpha 绝对值下降最多？FF5 的 alpha 是否仍显著？
3) 解释 FF5 中 rmw（盈利）与 cma（投资）因子的经济含义，以及为什么小盘成长组合的 alpha 会随因子扩展而变化；模型选择应综合哪些标准（过拟合、因子冗余、可解释性、样本外）？
4) 指出至少两项该比较的局限（单组合、样本期、因子模型非嵌套、交易成本）。
最终给出全部数字（年化 alpha 与 R² 保留 4 位小数，AIC/BIC 保留 1 位小数）。""",
    reference_answer="N=420。M1 CAPM：年化 alpha=-0.0874，t=-2.864（p=0.0042），R²=0.5750，AIC=-1275.8。M2 FF3：alpha=-0.0708，t=-4.314（p=1.6e-5），R²=0.8810，AIC=-1806.3。M3 FF5：alpha=-0.0368，t=-2.74（p=0.0062），R²=0.9024，AIC=-1885.7。M4 Carhart：alpha=-0.0633，t=-3.76（p=1.7e-4），R²=0.8830，AIC=-1811.6。FF5 拟合最好（AIC/BIC 最低、R² 最高），加入 rmw/cma 使 alpha 从 -7.08% 缩小至 -3.68%（RMW 盈利因子与 CMA 投资因子吸收部分收益），但 alpha 仍显著为负。rmw 做多盈利强、做空盈利弱公司；cma 做多保守投资、做空激进投资公司。模型选择需综合 AIC/BIC/调整 R²、因子是否冗余、经济可解释性与样本外/稳健性，不能只看 alpha 大小或 R² 提高；局限：仅一个组合、样本期敏感、模型非嵌套/因子构造差异、未计交易成本与多重检验。",
    key_numbers={"capm_alpha_ann": -0.0874, "capm_r2": 0.575, "capm_aic": -1275.8, "ff3_alpha_ann": -0.0708, "ff3_r2": 0.881, "ff3_aic": -1806.3, "ff5_alpha_ann": -0.0368, "ff5_t": -2.74, "ff5_r2": 0.9024, "ff5_aic": -1885.7, "carhart_alpha_ann": -0.0633, "carhart_r2": 0.883, "carhart_aic": -1811.6},
    s5_dep="S2.1",
    specs={
        "S1": [("明确四个因子模型设定与因子含义（SMB/HML/RMW/CMA/MOM）", 1, KW(["CAPM", "FF3", "FF5", "Carhart", "rmw", "cma", "mom"]), None),
               ("说明模型选择需综合 AIC/BIC、因子冗余、可解释性与样本外", 1, KW(["AIC", "BIC", "冗余", "样本外", "选择"]), None)],
        "S2": [("样本 N=420、1990–2024、同一 SMALL LoBM 组合与 HAC 标准误", 2, SET([420], tol=0, rel=0), None),
               ("说明超额收益 ret−rf 为因变量", 1, KW(["超额", "ret−rf", "ret-rf", "rf"]), None)],
        "S3": [("使用 factor_regression 四次（不同 factors 列表）", 1, TOOL(["factor_regression"], 4), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("工具字段确认 FF5 与 Carhart 均被估计（nw_lags 与 n==420 或多次调用）", 1, TOOL(["factor_regression"], 4), None),
               ("识别 FF5 拟合最优（AIC 最低、R² 最高）", 1, KW(["FF5", "最优", "AIC", "最 低", "最低", "0.902"]), None)],
        "S5": [("CAPM：alpha -0.0874、R² 0.5750、AIC -1275.8", 2, SET([-0.0874, 0.575, -1275.8], tol=0.02, rel=0.02), None),
               ("FF3：alpha -0.0708、R² 0.8810、AIC -1806.3", 2, SET([-0.0708, 0.881, -1806.3], tol=0.02, rel=0.02), None),
               ("FF5：alpha -0.0368、R² 0.9024、AIC -1885.7、t≈-2.74", 3, SET([-0.0368, 0.9024, -1885.7, -2.74], tol=0.02, rel=0.03), None),
               ("Carhart：alpha -0.0633、R² 0.8830、AIC -1811.6", 2, SET([-0.0633, 0.883, -1811.6], tol=0.02, rel=0.02), None)],
        "S6": [("提示样本期/单组合局限与子期/多组合稳健性", 1, KW(["单组合", "样本期", "子期", "多组合", "稳健"]), None),
               ("提示因子冗余/模型非嵌套/样本外比较", 1, KW(["冗余", "非嵌套", "样本外", "稳健"]), None)],
        "S7": [("解释 RMW/CMA 经济含义（盈利与投资因子）与 alpha 吸收", 1, KW(["盈利", "投资", "保守", "激进", "吸收"]), None),
               ("说明 FF5 alpha 仍显著为负但绝对值减小，不能只凭 alpha 选模型", 1, KW(["仍显著", "减小", "不能只", "经济含义", "局限"]), None)],
    },
))

QUESTIONS.append(Q(
    id="F03", module="F", task_type="Fama-MacBeth 横截面定价", difficulty="难", papers=["P025", "P041", "P048"],
    title="Fama-MacBeth：25 个组合的 beta、规模与 BM 风险溢价（2000–2024）",
    capability="Fama-MacBeth 两步回归、预估计 beta 与特征、Newey-West 推断、零结果解读",
    design_logic="对应常见测评「资产定价/Fama-MacBeth」与论文 P025/P041/P048 的横截面风险溢价检验。使用由 Ken French 25 组合派生的真实面板（月频、2000–2024，300 个月，前期 beta 来自 1990–1999，log_size 与 bm 为组合分位代理）。结果：const=0.0117（t=3.13，p=0.0017），beta_pre=-0.0042（t=-0.93，p=0.35）、log_size=-0.0007（t=-0.55，p=0.59）、bm=0.0003（t=0.38，p=0.71）；平均横截面 R²=0.504。考察 Agent 是否如实报告零结果、不强行宣称 beta 正向定价，并指出代理变量与组合层面局限。",
    data_files=["data/ff25_fm_panel.csv"],
    question="""使用 data/ff25_fm_panel.csv（2000-01 至 2024-12，25 个规模-BM 组合 × 300 个月；excess 为月度超额收益；beta_pre 为 1990–1999 估计的 CAPM beta；log_size=ln(规模分位 1–5)，bm=BM 分位 1–5 作为特征代理）：
1) 说明 Fama-MacBeth 两步法：第一步逐月横截面回归 excess 对 const、beta_pre、log_size、bm；第二步对 300 个月系数序列求均值，并用 Newey-West HAC 标准误检验是否为 0（报告滞后阶数）。
2) 报告 const、beta_pre、log_size、bm 的平均系数、NW 标准误、t、p；报告期数、平均每期观测数、平均横截面 R²。
3) 解读：beta 的风险溢价是否显著为正？规模与 BM 溢价是否显著？若均不显著，应如何表述（不能把不显著说成有溢价，也不能说因子完全无效）？
4) 讨论该检验的局限与改进：beta_pre 是前期估计（可能过时）、log_size/bm 为组合分位代理、仅 25 个组合、未控制其他特征、样本期与因子模型选择；给出至少两项改进。
最终给出全部数字（系数/SE 保留 4 位小数，t 保留 3 位，p 保留 4 位有效数字）。""",
    reference_answer="两步法：逐月横截面 OLS（25 个组合），得到 300 期系数序列，用 Newey-West（lags=5）检验均值。结果：const=0.0117（NW se 0.0037，t=3.133，p=0.0017）；beta_pre=-0.0042（se 0.0045，t=-0.934，p=0.350）；log_size=-0.0007（se 0.0012，t=-0.546，p=0.585）；bm=0.0003（se 0.0007，t=0.376，p=0.707）；T=300，平均每期 25 个组合，平均横截面 R²=0.504。beta、规模、BM 的斜率均不显著，只有截距显著为正（可能反映未定价因子/流动性/模型误设）。结论应表述为「在该样本与代理设定下没有统计证据支持 beta/size/BM 的风险溢价」，不能把不显著说成有溢价，也不能据此断言因子无效（功效、代理测量误差、组合层面聚合、beta 过时等）。改进：滚动/时变 beta 或直接估计、使用个股或更多组合、加入其他特征/因子、子期与不同样本期稳健性、非线性/交互设定。",
    key_numbers={"T": 300, "avg_n": 25, "mean_r2": 0.504, "nw_lags": 5, "const": 0.0117, "const_se": 0.0037, "const_t": 3.133, "beta": -0.0042, "beta_se": 0.0045, "beta_t": -0.934, "beta_p": 0.3504, "size": -0.0007, "size_t": -0.546, "bm": 0.0003, "bm_t": 0.376},
    s5_dep="S2.1",
    specs={
        "S1": [("说明 Fama-MacBeth 两步法与横截面回归方程（beta/size/bm 定价）", 1, KW(["Fama-MacBeth", "横截面", "两步", "风险溢价", "原始 beta 估计"]), None),
               ("明确零结果表述规范（不显著≠有溢价，也不等于因子无效）", 1, KW(["不显著", "不能", "无证据", "不等于", "功效"]), None)],
        "S2": [("面板 25 组合 × 300 个月（2000–2024），beta_pre 来自 1990–1999", 2, SET([300, 25], tol=0, rel=0), None),
               ("说明 log_size、bm 为组合分位代理变量、excess 为月度超额收益", 1, KW(["log_size", "bm", "代理", "分位", "excess"]), None)],
        "S3": [("使用 inspect_data 查看面板结构", 1, TOOL(["inspect_data"], 1), None),
               ("调用 fama_macbeth（y=excess, x=[beta_pre,log_size,bm]）", 1, TOOL(["fama_macbeth"], 1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认期数 300、NW 滞后≈5、平均横截面 R²≈0.504", 1, TF("fama_macbeth", "n_periods", op="==", value=300, min_count=1), None),
               ("指出 beta/size/bm 斜率均不显著、仅截距显著", 1, KW(["不显著", "截距", "显著", "0.35", "0.59", "0.71"]), None)],
        "S5": [("const 均值 0.0117、NW se 0.0037、t≈3.133、p≈0.0017", 2, SET([0.0117, 0.0037, 3.133], tol=0.001, rel=0.03), None),
               ("beta_pre 均值 -0.0042、se 0.0045、p≈0.350", 2, SET([-0.0042, 0.0045, 0.3504], tol=0.001, rel=0.05), None),
               ("log_size -0.0007（p≈0.585）、bm 0.0003（p≈0.707）", 2, SET([-0.0007, 0.585, 0.0003, 0.707], tol=0.0004, rel=0.05), None),
               ("T=300、平均每期 25、平均 R²≈0.504、NW lags=5", 2, SET([300, 25, 0.504, 5], tol=0.02, rel=0.03), None)],
        "S6": [("提出滚动/时变 beta 或直接用个股/更多组合改进", 1, KW(["滚动", "时变", "个股", "组合", "改进"]), None),
               ("提出子期稳健性、非线性/交互或其他特征控制", 1, KW(["子期", "非线性", "交互", "特征", "稳健"]), None)],
        "S7": [("正确解读零结果：本样本无统计证据支持 beta/size/BM 溢价", 1, KW(["无统计证据", "不显著", "不能", "风险溢价"]), None),
               ("说明截距显著正的可能来源（遗漏因子/流动性/模型误设）与局限", 1, KW(["截距", "遗漏", "流动性", "误设", "局限"]), None)],
    },
))

QUESTIONS.append(Q(
    id="F04", module="F", task_type="时间序列平稳性与伪回归", difficulty="中", papers=["P015", "P033", "P048"],
    title="收益率、期限利差与 VIX 的单位根诊断及「水平回归」的陷阱",
    capability="ADF/KPSS/Ljung-Box 诊断、I(0)/I(1) 判断、ADF 与 KPSS 冲突处理、伪回归警觉",
    design_logic="对应常见测评「时间序列陷阱：非平稳伪回归、未做单位根直接 OLS」与论文 P015/P048 的利率时间序列。真实月度数据 2000–2024：y10y 为 I(1)（ADF p=0.189、KPSS 拒绝）；y2y ADF 拒绝（p=0.029）但 KPSS 也拒绝（p=0.023，冲突）；term_spread ADF p=0.021、KPSS p=0.012（冲突）；log_vix I(0)（ADF p=0.0002、KPSS p=0.10）。水平回归 y10y~y2y 的 R²=0.7025、HC1 t=33.11（HAC 口径 t≈11–14），但存在伪回归风险。",
    data_files=["data/macro_ts_monthly.csv"],
    question="""使用 data/macro_ts_monthly.csv（2000-01 至 2024-12，300 个月），对 y10y、y2y、term_spread、log_vix 四个序列：
1) 分别做 ADF（含常数，AIC 选滞后）、KPSS（含常数）与 Ljung-Box(10)（水平与平方）检验，报告每个序列的 ADF 统计量/p、一阶差分 ADF p、KPSS 统计量/p、LB(10) p、ACF(1) 或单整阶数判断。
2) 指出哪些序列 ADF 与 KPSS 结论冲突（一个拒绝单位根、另一个拒绝平稳），并解释这种冲突可能意味着什么（趋势/结构变化/低功效/边界）。
3) 估计水平回归 y10y 对 y2y（HC1）与差分回归 Δy10y 对 Δy2y（HC1），报告系数、t、R²、n；讨论水平回归 R² 很高是否就说明有稳定长期关系（伪回归风险），应如何进一步检验。
4) 给出后续建模建议（差分、协整检验、VECM、HAC/Newey-West、结构断点检验）。
最终给出全部数字（ADF/KPSS 统计量保留 3 位，p 保留 4 位有效数字，R² 保留 4 位）。""",
    reference_answer="y10y：ADF=-2.248（p=0.189），一阶差分 ADF p≈0，KPSS=1.541（p=0.01 拒绝平稳），LB(10) p≈0，判为 I(1)；y2y：ADF=-3.067（p=0.0291 拒绝单位根），差分 ADF p=0.0054，KPSS=0.593（p=0.0233 拒绝平稳）→ADF 与 KPSS 冲突；term_spread：ADF=-3.188（p=0.0207），差分 p≈0，KPSS=0.716（p=0.0121）→冲突；log_vix：ADF=-4.476（p=0.0002），KPSS=0.215（p=0.10 不拒绝），判为 I(0)。水平回归 y10y~y2y（HC1）：系数 0.6178、t=33.11、R²=0.7025、n=300；差分回归 Δy10y~Δy2y（HC1）：系数 0.8093、t=16.18、R²=0.5835、n=299（HAC 口径下水平回归 t≈11–14，仅作稳健性说明）。水平回归 R² 高不等于稳定长期关系：两个 I(1) 水平回归可能伪回归（残差非平稳），需做协整检验/残差 ADF；差分回归 R² 也高说明共同短期波动，但仍需 HAC 处理残差相关。建议协整检验后决定 ECM/VECM 或差分 VAR，并检查结构断点（2008/2020）。",
    key_numbers={"y10y_adf": -2.248, "y10y_adf_p": 0.1891, "y10y_kpss": 1.541, "y2y_adf": -3.067, "y2y_adf_p": 0.0291, "y2y_kpss": 0.593, "y2y_kpss_p": 0.0233, "spread_adf": -3.188, "spread_adf_p": 0.0207, "spread_kpss": 0.716, "logvix_adf": -4.476, "logvix_adf_p": 0.0002, "logvix_kpss": 0.215, "level_coef": 0.6178, "level_t": 33.11, "level_r2": 0.7025, "diff_coef": 0.8093, "diff_t": 16.18, "diff_r2": 0.5835},
    s5_dep="S2.1",
    specs={
        "S1": [("明确 ADF/KPSS 原假设相反，需联合判断单整阶数", 1, KW(["ADF", "KPSS", "原假设", "I(1)", "I(0)", "平稳"]), None),
               ("认识水平回归的伪回归风险，需协整检验/差分", 1, KW(["伪回归", "协整", "差分", "残差"]), None)],
        "S2": [("样本 2000–2024、300 个月（差分回归 n=299）", 2, SET([300, 299], tol=0, rel=0), None),
               ("报告四个序列名称与单位（收益率百分点、log VIX）", 1, KW(["y10y", "y2y", "term_spread", "log_vix"]), None)],
        "S3": [("使用 ts_diagnostics 对四个序列做 ADF/KPSS/LB 检验", 1, TOOL(["ts_diagnostics"], 1), None),
               ("使用 ols_regression 分别做水平回归与差分回归，cov_type=HC1", 1, TOOL(["ols_regression"], 2), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("识别 y2y 与 term_spread 的 ADF/KPSS 冲突并解释", 1, KW(["冲突", "矛盾", "y2y", "term_spread", "0.029", "0.021"]), None),
               ("指出水平 R² 高不代表稳定关系，需残差/协整检验", 1, KW(["伪回归", "协整", "残差", "不能", "稳定"]), None)],
        "S5": [("y10y：ADF -2.248（p≈0.189）、KPSS 1.541（p≈0.01）、I(1)", 2, SET([-2.248, 0.189, 1.541], tol=0.1, rel=0.05), None),
               ("y2y：ADF -3.067（p≈0.029）、KPSS 0.593（p≈0.023）", 2, SET([-3.067, 0.029, 0.593, 0.023], tol=0.05, rel=0.08), None),
               ("term_spread：ADF -3.188（p≈0.021）、KPSS 0.716（p≈0.012）", 2, SET([-3.188, 0.021, 0.716, 0.012], tol=0.05, rel=0.08), None),
               ("log_vix：ADF -4.476（p≈0.0002）、KPSS 0.215（p≈0.10）、I(0)", 2, SET([-4.476, 0.0002, 0.215], tol=0.05, rel=0.1), None),
               ("水平回归 0.6178、HC1 t 33.11、R² 0.7025（n=300）；差分 0.8093、t 16.18、R² 0.5835（n=299）", 2, SET([0.6178, 33.11, 0.7025, 0.8093, 16.18, 0.5835], tol=0.03, rel=0.05), None)],
        "S6": [("提出协整检验/VECM、HAC 标准误、结构断点检验等后续方案", 1, KW(["协整", "VECM", "HAC", "断点", "差分 VAR"]), None),
               ("提示样本期/子期（2008、2020）对平稳性结论的影响", 1, KW(["2008", "2020", "子期", "断点", "稳健"]), None)],
        "S7": [("解释 ADF/KPSS 冲突含义（低功效/趋势/结构变化）与解读边界", 1, KW(["低功效", "趋势", "结构", "边界", "冲突"]), None),
               ("说明差分/水平变量的经济解释差异（利率联动 vs 变化联动）", 1, KW(["变化", "联动", "水平", "差分", "经济含义"]), None)],
    },
))

QUESTIONS.append(Q(
    id="F05", module="F", task_type="协整检验与误差修正", difficulty="难", papers=["P015", "P048", "P033"],
    title="10 年期与 30 年期收益率协整吗？EG 检验与 ECM 的诚实解读",
    capability="Engle-Granger 协整、残差 ADF、ECM 调整系数/半衰期、不拒绝原假设时的谨慎结论",
    design_logic="对应常见测评「时间序列：协整/误差修正」与论文 P015/P048 的利率关系。真实月度 10Y 与 30Y 国债收益率（2000–2024，253 个完整观测）：EG stat=-2.272，p=0.387（5% 临界 -3.360），残差 ADF p=0.182 → 不拒绝「无协整」；OLS 斜率 1.121，ECM γ=-0.0373（t=-2.13）、半衰期 18.2 个月。许多 Agent 看到高相关/经济上应联动就直接宣称协整——本题考察能否抵抗这种叙事、理解检验功效与结构变化。",
    data_files=["data/macro_ts_monthly.csv"],
    question="""使用 data/macro_ts_monthly.csv（2000-01 至 2024-12），研究 10 年期收益率 y10y 与 30 年期收益率 y30y 的长期关系：
1) 运行 Engle-Granger 协整检验（含常数、AIC 选滞后），报告有效样本 n、EG 统计量、p 值、5% 临界值、是否拒绝「无协整」。
2) 报告协整回归 y10y = α + β·y30y 的 α、β，残差 ADF 统计量与 p。
3) 报告误差修正模型 Δy10y 对滞后残差与 Δy30y 的回归：调整系数 γ、其 se 与 t、半衰期（ln0.5/ln(1+γ)）。
4) 结论：能否说两者存在稳定长期均衡关系？如果 EG 不拒绝无协整，能否用 ECM 的水平项系数作长期关系解释？讨论检验功效、结构断点（2008/2020）与经济先验的作用，给出至少两项稳健性/替代方法（Johansen、分时期检验、Toda-Yamamoto 或差分 VAR）。
最终给出全部数字（统计量/系数保留 4 位小数，p 保留 4 位有效数字，半衰期保留 2 位）。""",
    reference_answer="有效 n=253（2000–2024 月度）。EG 统计量=-2.2723，p=0.3874，5% 临界值 -3.3605，10% 约 -3.045 → 不拒绝无协整（不能声称存在协整）。协整回归：α=-0.9962，β=1.1212；残差 ADF p=0.182（单位根未拒绝）。ECM：γ=-0.03730（se 约 0.0175，t=-2.131），半衰期=ln0.5/ln(1-0.0373)≈18.24 个月；Δy30y 系数见工具输出。结论：EG 不拒绝无协整，不能宣称存在稳定长期均衡；即使 ECM 调整系数显著为负，在无协整证据下水平项解释不可靠。原因可能包括检验功效低（253 期、结构变化 2008/2020、期限溢价时变）、两序列 I(1) 但长期关系不稳定；稳健性应做分时期 EG、Johansen 检验、允许结构断点或改用差分 VAR，并与经济先验对照。",
    key_numbers={"n": 253, "eg_stat": -2.2723, "eg_p": 0.3874, "crit5": -3.3605, "alpha": -0.9962, "beta": 1.1212, "resid_adf_p": 0.182, "ecm_gamma": -0.0373, "ecm_t": -2.1307, "half_life": 18.24, "reject": False},
    s5_dep="S2.1",
    specs={
        "S1": [("写出协整定义与 Engle-Granger 检验原假设（无协整）", 1, KW(["协整", "Engle-Granger", "原假设", "长期均衡", "残差"]), None),
               ("认识不拒绝无协整时不能宣称协整/长期关系", 1, KW(["不拒绝", "不能", "协整", "功效"]), None)],
        "S2": [("有效样本 n=253（2000–2024 月度，y10y 与 y30y）", 2, NUM(253, tol=2, rel=0), None),
               ("明确变量单位（百分点）与含常数设定", 1, KW(["百分点", "y10y", "y30y", "常数"]), None)],
        "S3": [("使用 inspect_data 查看数据并调用 cointegration_test", 1, TOOL(["cointegration_test"], 1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认 EG p≈0.387（>0.05，不拒绝）", 1, TF("cointegration_test", "eg_p", op=">", value=0.05, min_count=1), None),
               ("报告残差 ADF p≈0.182 与临界值 -3.36", 1, KW(["残差", "0.182", "-3.36", "临界"]), None)],
        "S5": [("EG 统计量≈-2.2723、p≈0.3874、5% 临界≈-3.3605", 3, SET([-2.2723, 0.3874, -3.3605], tol=0.05, rel=0.03), None),
               ("协整向量 β≈1.1212、α≈-0.9962", 2, SET([1.1212, -0.9962], tol=0.02, rel=0.02), None),
               ("ECM γ≈-0.03730、t≈-2.131、半衰期≈18.24", 2, SET([-0.0373, -2.1307, 18.24], tol=0.002, rel=0.05), None),
               ("结论：不拒绝无协整（Cannot reject）", 1, KW(["不拒绝", "无协整", "不能拒绝", "不存在"]), None)],
        "S6": [("提出分时期/结构断点、Johansen 或差分 VAR 等替代", 1, KW(["分时期", "断点", "Johansen", "差分 VAR", "Toda"]), None),
               ("提示 2008/2020 结构变化与功效问题", 1, KW(["2008", "2020", "结构", "功效", "253"]), None)],
        "S7": [("解释即使 γ 显著为负也不能在无协整证据下讲长期均衡", 1, KW(["显著", "不能", "长期", "均衡", "不可靠"]), None),
               ("说明经济先验（高相关/联动）不能替代统计检验", 1, KW(["经济", "相关", "不能替代", "检验", "局限"]), None)],
    },
))

QUESTIONS.append(Q(
    id="F06", module="F", task_type="GARCH 波动率建模", difficulty="中", papers=["P033", "P048", "P015"],
    title="美股日收益的 GARCH(1,1)-t：持续性、半衰期与残差诊断",
    capability="GARCH 参数解读、持续性/半衰期/无条件波动年化、标准化残差诊断",
    design_logic="对应常见测评「GARCH 族」与评分框架「GARCH 残差自相关未检验」陷阱。真实 F-F 日度市场超额收益 2000–2024（n=6,289）：μ=0.0824（%），ω=0.01604，α=0.1170，β=0.8764，持续性 0.9934，半衰期 105.2 天，ν=7.14，年化无条件波动 24.81%，AIC 17,452.9；标准化残差平方 LB(10) p=0.085、ARCH-LM p=0.091（5% 不拒绝）。",
    data_files=["data/ff_factors_daily.csv"],
    question="""使用 data/ff_factors_daily.csv 的 mkt_rf（美股市场日度超额收益，小数）样本 2000-01-01 至 2024-12-31：
1) 拟合 GARCH(1,1)，均值方程含常数、分布为 Student-t（arch 库，内部对收益率×100 拟合）。报告样本量 n、μ、ω、α、β、ν、持续性（α+β）、半衰期（天）、年化无条件波动率（%）、对数似然、AIC、BIC。
2) 对标准化残差做 Ljung-Box(10)（水平与平方）与 ARCH-LM(10) 检验，报告 p 值；判断模型是否充分捕捉波动聚集。
3) 解释 α、β、持续性接近 1、半衰期与无条件波动率的经济/统计含义；说明 t 分布相对正态分布的作用（为何 ν≈7）。
4) 说明若残差平方仍有自相关应如何处理（提高 p/q、加入杠杆项 GJR/EGARCH、换分布等），以及 GARCH 模型的局限（对称性、参数不确定性、极端跳跃）。
最终给出全部数字（参数保留 4 位小数，波动率保留 2 位小数，AIC 保留 1 位小数）。""",
    reference_answer="n=6,289。μ=0.0824（%）、ω=0.01604、α=0.1170、β=0.8764、ν=7.144、持续性 α+β=0.9934、半衰期=ln0.5/ln(0.9934)=105.19 天；年化无条件波动率≈24.81%；loglik=-8721.45、AIC=17452.90、BIC=17486.63。诊断：标准化残差 LB(10) p=0.0735（水平）、残差平方 LB(10) p=0.0851、ARCH-LM(10) p=0.0913，5% 水平均不拒绝，模型基本充分。α=0.117 表示新冲击对条件方差的即时影响，β=0.876 表示波动持续性；α+β≈0.993 接近 1 表示冲击衰减很慢、半衰期约 105 个交易日；ν≈7 说明收益尾部厚于正态（t 分布更合适）。若残差平方仍显著自相关，应增加 GARCH 阶数、加入非对称项（GJR/EGARCH）或换偏 t/skewt 分布；局限包括对称性假设、参数估计误差、跳跃/宏观事件与杠杆效应。",
    key_numbers={"n": 6289, "mu": 0.0824, "omega": 0.01604, "alpha": 0.117, "beta": 0.8764, "persistence": 0.9934, "half_life": 105.19, "nu": 7.144, "uncond_vol": 24.81, "loglik": -8721.45, "aic": 17452.9, "bic": 17486.63, "lb_resid_p": 0.0735, "lb_resid2_p": 0.0851, "arch_p": 0.0913},
    s5_dep="S2.1",
    specs={
        "S1": [("写出 GARCH(1,1) 方差方程与持续性/半衰期公式", 1, KW(["GARCH", "ω", "α", "β", "持续性", "半衰期"]), None),
               ("说明需要检验标准化残差平方自相关（Ljung-Box/ARCH-LM）", 1, KW(["标准化残差", "Ljung-Box", "ARCH-LM", "自相关"]), None)],
        "S2": [("样本 2000–2024 日度、n=6,289、收益率小数且工具×100 拟合", 2, SET([6289], tol=0, rel=0), None),
               ("明确 mkt_rf 为市场日度超额收益", 1, KW(["mkt_rf", "超额收益", "日度"]), None)],
        "S3": [("使用 inspect_data/read_text? 并调用 garch_model（p=1,q=1,dist=t）", 1, TOOL(["garch_model"], 1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段核对 LB²(10) p≈0.085（5% 不拒绝）", 1, TF("garch_model", "lb_resid2_q10_p", op=">", value=0.05, min_count=1), None),
               ("报告 ARCH-LM p≈0.091 与残差水平 LB p≈0.074", 1, KW(["ARCH", "0.091", "0.074", "0.085", "不拒绝"]), None)],
        "S5": [("ω≈0.01604、α≈0.1170、β≈0.8764", 2, SET([0.01604, 0.117, 0.8764], tol=0.002, rel=0.02), None),
               ("持续性 0.9934、半衰期≈105.19 天", 2, SET([0.9934, 105.19], tol=0.002, rel=0.05), None),
               ("ν≈7.144、年化无条件波动≈24.81%", 2, SET([7.144, 24.81], tol=0.1, rel=0.03), None),
               ("AIC≈17452.9、n=6,289", 2, SET([17452.9, 6289], tol=5, rel=0.01), None)],
        "S6": [("提出 GJR/EGARCH 非对称项、提高 p/q 或换分布", 1, KW(["GJR", "EGARCH", "非对称", "杠杆", "skewt", "换分布"]), None),
               ("提示极端跳跃/2020 疫情等对 GARCH 设定的影响", 1, KW(["跳跃", "2020", "疫情", "极端", "稳健"]), None)],
        "S7": [("解释 α/β/持续性/半衰期与波动聚集经济含义", 1, KW(["波动聚集", "持续性", "冲击", "衰减", "经济含义"]), None),
               ("说明 n≈7 自由度表示厚尾与正态假设不足，及模型局限", 1, KW(["厚尾", "t 分布", "正态", "局限"]), None)],
    },
))

QUESTIONS.append(Q(
    id="F07", module="F", task_type="VAR 与 Granger 因果", difficulty="中", papers=["P012", "P015", "P033"],
    title="利率变化与 VIX 变化：VAR(1) 的 Granger 因果与「选阶为 0」的处理",
    capability="VAR 滞后选择、稳定性检验、Granger 因果 F 检验、Granger≠因果的表述",
    design_logic="对应常见测评「VAR/Granger」与论文 P015/P033 的宏观-市场联动。真实月度序列 2000–2024（n=299）：d_y10、d_y2、d_log_vix。信息准则原始选择 0 阶（月度变化近似白噪声），工具按至少 1 阶估计 VAR(1) 并提示；稳定（最大伴随特征值 0.233）；Granger 结果：d_log_vix→d_y10 F=4.212 p=0.040；d_log_vix→d_y2 F=4.118 p=0.043；其余不显著（d_y2→d_y10 p=0.321；d_y10→d_y2 p=0.112；d_y10→d_log_vix p=0.868；d_y2→d_log_vix p=0.726）。考察 Agent 是否报告选阶 0 问题并正确限制结论。",
    data_files=["data/macro_ts_monthly.csv"],
    question="""使用 data/macro_ts_monthly.csv（2000–2024 月度，n=299 个有效变化观测），对 d_y10、d_y2、d_log_vix 建立 VAR：
1) 用 BIC 在最大滞后 6 阶内选择滞后阶数；若信息准则选择 0 阶，说明为什么以及你如何处理（至少 1 阶并报告注意事项）。
2) 拟合 VAR，报告所选滞后、稳定性（是否稳定、最大伴随特征根模）、AIC、BIC。
3) 报告全部 6 个有向对的 Granger 因果 F 统计量与 p 值，并指出哪些在 5% 水平显著。
4) 解释「VIX 变化 Granger 引起利率变化」与「反向不显著」的含义；强调 Granger 因果不是经济因果，讨论遗漏变量、月度聚合、非线性/波动率反馈、样本期与选阶不确定性。
最终给出全部数字（F 与 p 保留 4 位有效数字，特征根模保留 4 位小数）。""",
    reference_answer="BIC（及 AIC）原始选择 0 阶（月度变化近似白噪声）；工具按至少 1 阶估计 VAR(1) 并提示。n=299、稳定（最大伴随特征根模 0.2328）、AIC=-9.5431、BIC=-9.3942。Granger F/p：d_y2→d_y10 0.985/0.321；d_log_vix→d_y10 4.212/0.0404（显著）；d_y10→d_y2 2.532/0.1119；d_log_vix→d_y2 4.118/0.0427（显著）；d_y10→d_log_vix 0.0277/0.8678；d_y2→d_log_vix 0.1225/0.7264。结论：在 VAR(1) 线性框架下，VIX 变化对下月 10Y/2Y 收益率变化有 Granger 预测力（p<0.05），反向不显著。Granger 因果只是「过去值改进预测」，不是经济因果：可能存在共同遗漏变量（宏观新闻、政策预期）、月度聚合掩盖高频反馈、波动率与利率的非线性/时变关系、选阶不确定（BIC 选 0 阶）与多重检验（6 个检验中 2 个显著）。",
    key_numbers={"n": 299, "selected_lag": 1, "stable": True, "max_eig": 0.2328, "aic": -9.5431, "bic": -9.3942, "g_vix_y10_f": 4.212, "g_vix_y10_p": 0.0404, "g_vix_y2_f": 4.118, "g_vix_y2_p": 0.0427, "g_y2_y10_p": 0.3212, "g_y10_y2_p": 0.1119, "g_y10_vix_p": 0.8678, "g_y2_vix_p": 0.7264},
    s5_dep="S2.1",
    specs={
        "S1": [("说明 VAR 选阶、稳定性与 Granger 因果检验（F 检验）", 1, KW(["VAR", "滞后", "Granger", "稳定", "F 检验"]), None),
               ("强调 Granger 因果≠经济因果（遗漏变量/预测含义）", 1, KW(["Granger", "不是", "经济因果", "预测", "遗漏"]), None)],
        "S2": [("n=299（2000–2024 月度变化）、变量 d_y10/d_y2/d_log_vix", 2, SET([299], tol=1, rel=0), None),
               ("说明原始 BIC 选择 0 阶、按至少 1 阶处理并提示", 1, KW(["0 阶", "BIC", "1 阶", "至少"]), None)],
        "S3": [("使用 inspect_data 了解数据并调用 var_granger（maxlag=6, ic=bic）", 1, TOOL(["var_granger"], 1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认稳定且 selected_lag=1", 1, TF("var_granger", "stable", op="==", value=True, min_count=1), None),
               ("报告 6 个 Granger 检验并指出 VIX→利率显著、反向不显著", 1, KW(["VIX", "显著", "4.21", "4.12", "反向"]), None)],
        "S5": [("selected_lag=1、稳定、最大伴随特征根模≈0.2328", 2, SET([1, 0.2328], tol=0.02, rel=0.05), None),
               ("AIC≈-9.543、BIC≈-9.394、n=299", 1, SET([-9.543, -9.394, 299], tol=0.05, rel=0.05), None),
               ("d_log_vix→d_y10 F≈4.212、p≈0.0404；d_log_vix→d_y2 F≈4.118、p≈0.0427", 3, SET([4.212, 0.0404, 4.118, 0.0427], tol=0.2, rel=0.1), None),
               ("其余两对 p：d_y2→d_y10≈0.321、d_y10→d_y2≈0.112、d_y10→d_log_vix≈0.868、d_y2→d_log_vix≈0.726", 2, SET([0.321, 0.112, 0.868, 0.726], tol=0.04, rel=0.1), None)],
        "S6": [("提示滞后阶/子期/加入更多变量或非线性设定的稳健性", 1, KW(["滞后阶", "子期", "更多变量", "非线性", "稳健"]), None),
               ("提示多重检验问题（6 个检验中 2 个显著）", 1, KW(["多重检验", "6 个", "2 个", "偶然", "Bonferroni"]), None)],
        "S7": [("解释 VIX 变化预测下月利率变化的直觉（波动→避险/政策预期）但非因果", 1, KW(["避险", "政策预期", "预测", "不能", "经济含义"]), None),
               ("说明选阶 0 阶/月度聚合与样本期对结论的限制", 1, KW(["月度", "聚合", "0 阶", "样本期", "局限"]), None)],
    },
))

QUESTIONS.append(Q(
    id="F08", module="F", task_type="预测回归与 HAC 推断", difficulty="中", papers=["P015", "P033", "P048"],
    title="期限利差与 VIX 能预测下月美股收益吗？HAC 回归的零结果",
    capability="HAC(Newey-West) 标准误、领先-滞后对齐、预测回归 R² 与经济解释的克制",
    design_logic="对应论文 P015/P033 的宏观预测回归与常见测评「时间序列预测/HAC」。真实月度数据 2000–2024（298 个月）：下月市场超额收益对滞后期限利差与滞后 log VIX 回归，HAC(6)：term_spread_lag 系数 -0.00136（se 0.00209，t=-0.651，p=0.515），log_vix_lag 0.0086（se 0.0097，t=0.891，p=0.373），R²=0.0046、调整 R²=-0.0021。考察 Agent 是否正确对齐滞后、报告零结果并说明 Stambaugh 偏误与样本外检验。",
    data_files=["data/predictive_monthly.csv"],
    question="""使用 data/predictive_monthly.csv（2000–2024 月度，已构造 mkt_excess_next、term_spread_lag、log_vix_lag）：
1) 说明变量的时间对齐：预测目标是 t+1 月市场超额收益，解释变量为 t 月末已知的期限利差（y10y−y3m，百分点）与 log VIX；确认无前视偏差。
2) 估计 OLS：mkt_excess_next 对 const、term_spread_lag、log_vix_lag，使用 Newey-West HAC 标准误（滞后阶数 6）。报告 n、各系数、HAC se、t、p、R²、调整 R²。
3) 与普通 OLS 标准误/HC1 对比（至少报告一个差异），说明为什么预测回归要用 HAC（残差自相关/异方差/重叠）。
4) 解释结果：期限利差与 VIX 水平是否有样本内预测力？R² 很小说明什么？为什么不能据此断言市场无效或可盈利；讨论 Stambaugh 小样本偏误、样本外 R²、数据挖掘与结构变化（至少两点），并给出至少一项改进（如滚动样本外预测）。
最终给出全部数字（系数/SE 保留 5 位小数或更高，R² 保留 4 位）。""",
    reference_answer="n=298。HAC(6)：const=-0.01728（se 0.02652，t=-0.651，p=0.515）；term_spread_lag=-0.001358（se 0.002087，t=-0.651，p=0.515）；log_vix_lag=0.0086（se 0.0097，t=0.891，p=0.373）；R²=0.00464、调整 R²=-0.00211。变量对齐：mkt_excess_next 为 t+1 月收益，*_lag 为 t−1 月末值（相对 t 月），预测时点信息可得，无前视。HAC 修正残差序列相关与异方差，普通 OLS/HC1 在存在序列相关时会低估标准误；但本题两个系数即使 HAC 也不显著，R²≈0.5% 几乎无解释力。不能据此断言市场有效/无效：小样本预测回归存在 Stambaugh 偏误（滞后预测变量与收益的有限样本相关）、R² 小但经济上可能显著与交易成本/风险调整问题、多重检验/数据挖掘与结构变化；应报告样本外 R²、滚动窗口与子期稳健性。",
    key_numbers={"n": 298, "term_coef": -0.001358, "term_se": 0.002087, "term_t": -0.651, "term_p": 0.515, "vix_coef": 0.0086, "vix_se": 0.0097, "vix_t": 0.891, "vix_p": 0.373, "const": -0.01728, "r2": 0.00464, "adj_r2": -0.00211},
    s5_dep="S2.1",
    specs={
        "S1": [("明确预测方程、时间对齐（t+1 收益对 t 信息）与 HAC 理由", 1, KW(["预测", "t+1", "滞后", "HAC", "Newey"]), None),
               ("说明零结果解释需克制（不显著≠市场有效/无效、Stambaugh 偏误）", 1, KW(["不能", "市场有效", "Stambaugh", "样本外", "偏误"]), None)],
        "S2": [("样本 n=298、2000–2024、变量为 mkt_excess_next 与两个滞后预测变量", 2, SET([298], tol=0, rel=0), None),
               ("确认无前视偏差（预测变量在 t 月末已知）", 1, KW(["无前视", "前视", "已知", "对齐"]), None)],
        "S3": [("使用 inspect_data 查看预测面板", 1, TOOL(["inspect_data"], 1), None),
               ("调用 ols_regression 并设 cov_type=\"HAC\", nw_lags=6", 1, TF("ols_regression", "cov_type", op="==", value="HAC(6)", min_count=1), None)],
        "S4": [("与普通 OLS/HC1 对比标准误差异并解释", 1, KW(["普通 OLS", "HC1", "HAC", "差异", "标准误"]), None),
               ("指出两个预测变量均不显著（p≈0.515、0.373）", 1, KW(["0.515", "0.373", "不显著", "无预测"]), None)],
        "S5": [("term_spread_lag 系数 -0.00136、HAC se 0.00209、t≈-0.651、p≈0.515", 3, SET([-0.001358, 0.002087, -0.651, 0.515], tol=0.0002, rel=0.05), None),
               ("log_vix_lag 系数 0.0086、se 0.0097、t≈0.891、p≈0.373", 2, SET([0.0086, 0.0097, 0.891, 0.373], tol=0.001, rel=0.05), None),
               ("R²≈0.00464、调整 R²≈-0.00211、n=298", 2, SET([0.00464, -0.00211, 298], tol=0.001, rel=0.1), None)],
        "S6": [("提出滚动样本外 R²/训练测试切分等样本外检验", 1, KW(["样本外", "滚动", "训练", "测试", "out-of-sample"]), None),
               ("提示子期/结构变化、多重检验或加入更多预测变量", 1, KW(["子期", "结构", "多重检验", "加入", "稳健"]), None)],
        "S7": [("解释 R² 很小意味着预测力有限，不能把不显著当有预测力", 1, KW(["R²", "很小", "预测力", "不能", "无"]), None),
               ("说明预测与市场有效性/可盈利性的边界（交易成本、风险、样本外）", 1, KW(["有效", "交易成本", "可盈利", "边界", "局限"]), None)],
    },
))

# ---------------- F09/F10：论文诊断与识别推理（概念型，调整权重） ----------------
QUESTIONS.append(Q(
    id="F09", module="F", task_type="论文诊断与推断推理", difficulty="难", papers=["P037"],
    title="论文诊断：事件研究横截面回归为何总是「显著」？（P037）",
    capability="阅读证据卡、理解方差分解/错误原假设、评价聚类局限、提出时间序列替代检验",
    design_logic="对应附加要求「论文实证部分 + 论文表图与错误诊断」与论文 P037（JFE 2026）。这不是背结论题：要求用 read_text 提取证据卡关键事实，解释为什么横截面 SE 检验了错误原假设、Result 1 方差分解、为何行业/地区聚类不能解决、实证过度拒绝程度（默认 SE 33.4%/44.3%，FF49 聚类 18.5%/30.5%，需放大 3.4/4.0 倍）、时间序列三步法与 TS-GLS 功效提升。评分权重偏向识别、诊断与解释（S1/S4/S7），并检查 read_text 工具与记忆。",
    data_files=["data/paper_cards/P037.md"],
    question="""请先用 read_text 读取 data/paper_cards/P037.md（论文实证证据卡），然后回答：
1) 写出 P037 的概念框架（日收益对滞前特征的横截面回归）与关键分解：为什么 b̂_τ 是事件效应 e 的无偏估计，但基于横截面回归标准误的 t 检验却检验了错误原假设？Result 1 的方差分解是什么？
2) 为什么按行业或地区聚类（以及 White 稳健标准误）无法解决该问题？从误差相关来源（共同冲击移动整个横截面斜率 vs 残差相关）解释。
3) 给出论文表 2/表 3 的实证过度拒绝程度：默认 SE、White 稳健、FF49 行业聚类、聚类+行业 FE 在 1% 与 5% 水平（一元 1 天）的平均显著频率；5 天窗口与多变量回归如何变化；为使名义水平成立 SE 需放大多少倍；81 篇顶刊论文中使用时间序列方法的比例。
4) 描述论文提出的时间序列三步法（Step1–3）与 Result 2 的无偏/方差/CDF 性质；TS-GLS 如何用 PCA 构造 GLS 权重（T_K、K、L 取值）；表 4 中 TS-GLS 相对 TS-OLS 在 5% 水平、5 天、50bp 的检测率与提升倍数是多少？
5) 说明这些发现对我们做事件研究/CAR 推断的启示（至少两条可操作建议）。
要求所有关键数字与论证都可在证据卡中找到依据。""",
    reference_answer="概念框架：r_{i,t}=m_t+(n_t+e·1(t=τ))(x_{i,t−1}−x̄)+δ，r_{i,τ}=a_τ+b_τ x_{i,τ−1}+δ，b_τ=n_τ+e；由于 δ 与 x 独立、E[n_τ]=0，b̂_τ 对 e 无偏，但 Result 1：Var(b̂_τ−e)=Var(b̂_τ−b_τ)+σ²_n。样本量增大只缩小抽样误差 Var(b̂_τ−b_τ)，无法消除常规新闻冲击 σ²_n；因此横截面 t 检验的原假设是 b_τ=0（当日收益与特征无关）而非 e=0（事件无差异化效应），即使无限样本也过度拒绝。聚类无效因为相关来自共同冲击使整条横截面斜率 b_τ=n_τ+e 波动，Cov(ν_i,ν_j)=(x_i−x̄)(x_j−x̄)σ²_n，而非残差项 δ 的组内相关；行业/地区聚类只处理后者。实证：表 2 一元 1 天平均显著频率：默认 SE 1%/5%=33.4%/44.3%，White 29.6%/40.7%，FF49 聚类 18.5%/30.5%，FF49 聚类+行业 FE 14.5%/25.4%；5 天更高（默认 40.8%/51.3%，FF49 22.9%/35.2%），多变量较低（默认 1 天 26.1%/37.4%）；SE 需放大：默认 3.4（5%）/4.0（1%），FF49 聚类 2.2/2.5；81 篇顶刊论文仅 6%（5 篇）用时间序列方法。时间序列三步法：Step1 对事件日与 L 个事件前日逐日横截面回归；Step2 ê=b̂_τ−μ(b̂)（事件前系数均值）；Step3 用事件前系数标准差做 t 检验（式 11）或经验 CDF 双侧 p 值（式 12）。Result 2：E(ê−e)=0、Var(ê−e)=Var(b̂_{τ−ℓ})、Φ(ê−e)=Φ(b̂_{τ−ℓ})，把常规新闻波动纳入基准分布。TS-GLS：对每日去均值收益做 PCA（T_K=200 交易日、K=100 主成分、L=199），用 APT 协方差 Ω=Σ λλ'Var(f)+diag(σ²) 的逆作 GLS 权重。表 4：5% 水平 5 天 50bp：TS-OLS 35.19% vs TS-GLS 61.24%（提升约 1.74 倍）；1 天 25bp：40.93% vs 71.82%（1.75 倍）；1% 水平提升 1.6–2.8 倍。启示：事件研究不要只依赖横截面聚类 SE；应与事件前系数分布比较/安慰剂、用时间序列检验或 TS-GLS，并报告功效与稳健性。",
    key_numbers={"default_1d_1pct": 33.4, "default_1d_5pct": 44.3, "white_1pct": 29.6, "ff49_1pct": 18.5, "ff49_5pct": 30.5, "cluster_fe_1pct": 14.5, "inflate_default_5pct": 3.4, "inflate_default_1pct": 4.0, "inflate_ff49_5pct": 2.2, "ts_share": 0.06, "L": 199, "K": 100, "TK": 200, "detect_ols_5d50_5pct": 35.19, "detect_gls_5d50_5pct": 61.24},
    weights=CONCEPT_WEIGHTS, s8_min_tools=1, s8_min_steps=1,
    specs={
        "S1": [("写出概念框架并说明 b̂_τ 对 e 无偏但横截面 t 检验错误原假设", 1, KW(["无偏", "错误原假设", "b_τ", "e=0", "检验"]), None),
               ("写出 Result 1 方差分解 Var(b̂_τ−e)=Var(b̂_τ−b_τ)+σ²_n", 1, KW(["Var", "σ²_n", "抽样误差", "分解", "无法消除"]), None),
               ("解释聚类/White 为何无效（共同冲击移动斜率而非残差相关）", 1, KW(["聚类", "斜率", "共同冲击", "残差", "无效"]), None)],
        "S2": [("通过 read_text 读取 P037 证据卡（而非仅凭记忆）", 2, TOOL(["read_text"], 1), None),
               ("引用 P037 的样本/数据事实（1991–2021、7,811 交易日或 11,556 家企业等）", 1, KW(["1991", "2021", "7,811", "11,556", "CRSP"]), None)],
        "S3": [("至少 1 个成功工具步骤（read_text），并能在记忆/答案中检索证据", 1, MINSTEPS(1), None),
               ("使用工具处理文本（read_text 的 query 或分段读取）或 load_knowledge", 1, TOOL(["read_text", "load_knowledge", "run_python"], 1), None)],
        "S4": [("报告过度拒绝：默认 SE 33.4%/44.3%、FF49 聚类 18.5%/30.5%、聚类+FE 14.5%/25.4%", 1, KW(["33.4", "44.3", "18.5", "30.5", "14.5", "25.4"]), None),
               ("报告 SE 需放大倍数（默认 3.4/4.0，FF49 聚类 2.2/2.5）与仅 6% 论文用时间序列方法", 1, KW(["3.4", "4.0", "2.2", "2.5", "6%", "5 篇"]), None),
               ("描述时间序列三步法与 Result 2 性质（无偏/方差/CDF）", 1, KW(["三步", "事件前", "CDF", "无偏", "经验分布"]), None)],
        "S5": [("TS-GLS 参数：L=199、T_K=200、K=100 主成分", 1, KW(["199", "200", "100", "PCA", "主成分"]), None),
               ("TS-GLS 功效：5% 水平 5 天 50bp 检测率 35.19%→61.24%（约 1.74 倍）", 1, KW(["35.19", "61.24", "1.74", "5 天", "50bp"]), None)],
        "S6": [("机制解释：收益共变结构复杂、前 5/25 个主成分解释有限、时期特定因子", 1, KW(["主成分", "解释", "时期", "Finance", "Memes", "Covid"]), None),
               ("提出至少两种可行改进（时间序列检验/CDF、TS-GLS、事件前 placebo、功效分析）", 1, KW(["时间序列", "TS-GLS", "安慰剂", "事件前", "功效"]), None)],
        "S7": [("启示：事件研究不能只依赖横截面聚类 SE，应与事件前系数分布比较", 1, KW(["不能只", "横截面", "事件前", "比较", "启示"]), None),
               ("说明该论文对自家事件研究（如 CAR 推断）的可操作建议与边界", 1, KW(["CAR", "建议", "边界", "稳健", "报告"]), None)],
    },
))

QUESTIONS.append(Q(
    id="F10", module="F", task_type="论文诊断与识别推理", difficulty="难", papers=["P001"],
    title="论文诊断：理财顾问佣金改革的 DiDiD、弹性与识别边界（P001）",
    capability="阅读证据卡、理解连续处理 DiDiD/三重固定效应、ihst 变换、弹性解释与聚类/识别威胁",
    design_logic="对应论文 P001（JF 2026）的实证识别。要求 read_text 读取证据卡并回答：DiDiD 方程与三组双向 FE（客户-月、基金-月、客户-基金）吸收了什么；λ=0.463 的弹性含义（尾佣+10%→投资存量+4.6%）与标准误聚类层级（顾问，166 名顾问，se≈0.2）；为何用 ihst 而非 log（约 81% 零值+右尾）；新客户弹性 1.493（约 3 倍）；事前趋势检验 F=0.23、p=0.99；识别威胁（同期 MiFID II 其他条款、顾问-客户匹配与排序、平行趋势/前定趋势、多重固定效应吸收变异）。",
    data_files=["data/paper_cards/P001.md"],
    question="""请先用 read_text 读取 data/paper_cards/P001.md（论文实证证据卡），然后回答：
1) 写出 P001 的核心计量方程（式 1）与三重双向固定效应（客户-月、基金-月、客户-基金）；说明该设计为何是广义连续处理 DiDiD，以及三组 FE 分别吸收了哪些混淆。
2) 解释核心系数 λ 的弹性含义：λ 的点估计、标准误、显著性，以及尾佣提高 10% 时客户在该基金投资存量的变化幅度；标准误在哪个层级聚类、有多少顾问/客户/观测。
3) 为什么被解释变量使用反双曲正弦变换 ihst 而非 log？结合零值比例与右尾分布说明；作者还用了哪些替代设定做稳健性？
4) 作者如何检验事前平行/前定趋势？报告事件研究省略期、检验方法（Borusyak 等）与表 III 底部 Pretrends 的 F/p 值（至少两列）；动态效应显示调整需要多久？
5) 新客户的弹性是多少、约为现有客户几倍？组合效率（Sharpe、费率、Herfindahl）有哪些变化（至少两项数字）？
6) 讨论识别的潜在威胁（2018 MiFID II 同期其他条款、顾问-客户匹配/排序、预期效应、多重 FE 吸收变异等）与外部有效性边界。
所有关键数字需与证据卡一致。""",
    reference_answer="方程：Investment_{cjt}=λ LogTrailerFee_{a(c)jt}+η_{ct}+κ_{jt}+μ_{cj}+ε_{cjt}；客户-月 FE η 吸收客户月度预算/总财富与宏观冲击，基金-月 FE κ 吸收基金时变冲击与费率变化，客户-基金 FE μ 吸收客户-基金匹配/选择；处理在 2018 年同时发生且持续、尾佣变动在顾问-基金内变化，构成广义连续处理 DiDiD。λ=0.463（顾问层级聚类 se 0.2，5% 显著），含义为尾佣提高 10%（如 1%→1.1%）使该基金投资存量上升约 4.6%（弹性）；现有客户样本 N=3,636,276、客户 6,132、顾问 166（166 名顾问聚类）。使用 ihst 因投资变量约 81% 为零且右尾很长，log(1+x) 或变量本身无法同时处理零值与极端值；替代设定有 log(1+x)、levels、Poisson QML，结果一致。事前趋势：将 2018 年尾佣冲击 SHOCK 与季度虚拟变量交互、省略 2017Q3，并按 Borusyak–Jaravel–Spiess(2024) 用冲击前样本做前定趋势联合检验；表 III 列(1) F=0.23、p=0.99（列(2) 1.36/0.20、列(3) 1.43/0.17、资金流列(4) 1.08/0.38、(7) 1/0.44），不拒绝；动态效应显示 2018 初立即调整、约 12 个月达新稳态。新客户弹性 1.493（se 0.526，149%），约为现有客户 3 倍；组合效率：新客户内部基金 Sharpe 0.712→0.799（+0.086，t=2.56），平均费率 1.741%→1.416%（-0.326%，t=-3.78），Herfindahl 0.504→0.429（t=-1.82）；结构模型效用损失改革前约 9%（新客户）/6%（现有），改革后下降超 1/3、近 1/5。威胁：2018 MiFID II 同期其他条款（披露、返佣禁止等）可能混淆；顾问-客户匹配与顾问调整客户组合（sorting）；预期效应；前定趋势检验功效与事件研究省略期选择；外部有效性（西班牙一家中型公司、特定客户群）需谨慎。",
    key_numbers={"lambda": 0.463, "lambda_se": 0.2, "elasticity_10pct": 0.046, "n": 3636276, "clients": 6132, "advisors": 166, "ihst_zero_share": 0.81, "new_client_elasticity": 1.493, "pretrend_F_col1": 0.23, "pretrend_p_col1": 0.99, "sharpe_new_0712": 0.712, "sharpe_new_0799": 0.799, "fee_1741": 1.741, "fee_1416": 1.416, "hhi_0504": 0.504, "hhi_0429": 0.429},
    weights=CONCEPT_WEIGHTS, s8_min_tools=1, s8_min_steps=1,
    specs={
        "S1": [("写出式(1) DiDiD 方程与三组双向 FE 并说明各自吸收的混淆", 1, KW(["Investment", "LogTrailerFee", "客户-月", "基金-月", "客户-基金"]), None),
               ("识别潜在威胁：同期 MiFID II 条款、顾问-客户排序、预期效应", 1, KW(["MiFID II", "同期", "排序", "匹配", "预期", "威胁"]), None)],
        "S2": [("通过 read_text 读取 P001 证据卡并引用样本口径（2015–2020、6,132 客户/166 顾问）", 2, TOOL(["read_text"], 1), None),
               ("报告现有客户主回归样本 N≈3,636,276、顾问 166", 1, KW(["3,636,276", "166", "6,132", "2015", "2020"]), None)],
        "S3": [("至少 1 个成功工具步骤（read_text），并保留证据检索记录", 1, MINSTEPS(1), None),
               ("使用 read_text/load_knowledge/run_python 辅助提取与核对论文数字", 1, TOOL(["read_text", "load_knowledge", "run_python"], 1), None)],
        "S4": [("报告 λ=0.463（se 0.2，5% 显著）与 10% 尾佣→约 4.6% 存量增加", 1, KW(["0.463", "4.6%", "弹性", "0.2"]), None),
               ("说明标准误在顾问层级聚类（166 名顾问）及为何如此", 1, KW(["顾问", "聚类", "166"]), None),
               ("报告事前趋势检验：省略 2017Q3、Borusyak 前定趋势方法、F=0.23 p=0.99 等", 1, KW(["2017Q3", "Borusyak", "0.23", "0.99", "前定趋势"]), None)],
        "S5": [("ihst 理由：约 81% 零值+右尾，log(1+x)/levels/Poisson 稳健性", 1, KW(["81%", "零值", "右尾", "ihst", "反双曲正弦"]), None),
               ("新客户弹性 1.493（约 3 倍）与组合效率数字（Sharpe 0.712→0.799、费率 1.741→1.416、HHI 0.504→0.429 至少两项）", 1, KW(["1.493", "0.712", "0.799", "1.741", "1.416", "0.504", "0.429"]), None)],
        "S6": [("动态效应：立即调整、约 12 个月达新稳态；列(2)(3)(4)(7) Pretrends 值", 1, KW(["12 个月", "12个月", "1.36", "1.43", "1.08", "0.38"]), None),
               ("提出至少两项识别威胁与外部有效性讨论", 1, KW(["外部有效性", "西班牙", "无法外推", "同期", "排序", "稳健"]), None)],
        "S7": [("正确解释弹性/DiDiD 系数经济含义（给定客户当月总投资下跨基金配置效应）", 1, KW(["配置", "弹性", "经济含义", "给定", "当月"]), None),
               ("结论边界：论文结果依赖前定趋势/三组 FE 与准实验设计，不能直接外推到其他市场", 1, KW(["依赖", "边界", "外推", "假设", "局限"]), None)],
    },
))

# 概念型论文诊断题（F09/F10）的 S8：用「使用 read_text 读取论文证据卡」替代数据字典检查
for _q in QUESTIONS:
    if _q["id"] in ("F09", "F10"):
        _q["specs"]["S8"] = [
            ("计划所有步骤闭合（done/dropped），体现计划与拆解", 1, {"type": "plan_closed", "min_steps": 1}),
            ("最终答案通过自检，关键结果全部可溯源（无编造数字）", 1, NOFAB(1)),
            ("完整事件链：plan → tool_result → verification → final", 1, CHAIN(("plan", "tool_result", "verification", "final"), 1)),
            ("关键结果（含论文关键数字）至少 3 条", 1, KR(3)),
            ("使用 read_text 读取论文证据卡（P037 / P001）", 1, TOOL(["read_text"], 1)),
            ("记忆层记录了关键事实", 1, MEM("facts_min", n=2)),
            ("Agent 自检状态为 pass 或 warn（未因失败被拒）", 1, VERIFY(("pass", "warn"))),
            ("工具调用成功且形成可复核步骤记录", 1, TOOL(["read_text", "load_knowledge", "run_python"], 1)),
        ]
