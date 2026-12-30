# -*- coding: utf-8 -*-
"""模块 C（面板模型与模型检验，8 题）+ 模块 D（DID、事件研究与动态效应，10 题）。"""
from .common import *


def Q(**kw):
    kw.setdefault("weights", None)
    return kw


QUESTIONS = []

# ============================ 模块 C ============================
QUESTIONS.append(Q(
    id="C01", module="C", task_type="面板固定效应与模型检验", difficulty="中", papers=["P007", "P016", "P028"],
    title="SEC 非金融面板：ROA 的双向固定效应回归与模型选择",
    capability="面板数据准备、年度缩尾、双向 FE、聚类标准误、F/LM/Hausman 检验",
    design_logic="对应常见测评「OLS, Panel OLS，FE，RE — 选择哪个模型（模型检验）」。真实 SEC 面板上，需先按年度缩尾、再估计 firm+year 双向固定效应并按公司聚类。常见错误：不缩尾直接回归（极端值主导）、只做 FE 不做 F/LM/Hausman、聚类到错误层级、把 FE 系数解释为因果关系。",
    data_files=["data/sec_panel.csv"],
    question="""使用 data/sec_panel.csv（非金融/公用事业公司-年度面板，2020–2023）：
1) 先按年度对 roa、leverage、cash_ratio、sales_growth 在年度内做 1%/99% 缩尾（覆盖原列或保存派生文件），并说明缩尾规则。
2) 估计双向固定效应模型：roa_it = β1 leverage_it + β2 log_assets_it + β3 cash_ratio_it + β4 sales_growth_it + μ_i + λ_t + ε_it，按公司(cik)聚类标准误。
3) 报告样本量 n、公司数、within R²，以及四个系数、聚类标准误、t、p。
4) 同时输出 F 检验（混合 OLS vs 个体 FE）、Breusch-Pagan LM（混合 OLS vs RE）、Hausman（FE vs RE）的统计量与 p 值，并据此给出模型选择建议；解释固定效应识别了什么变异、聚类到公司的理由。
5) 说明本回归仍不能排除哪些内生性来源（至少两项）。
最终给出全部数值（系数/标准误保留 4 位小数，p 保留 4 位有效数字或科学计数法）。""",
    reference_answer="年度 1%/99% 缩尾后 n=4,537、1,560 家公司、within R²=0.1953。双向 FE（聚类 cik）：leverage=-0.3933（se 0.0598，p=5.8e-11）、log_assets=0.1675（se 0.0231，p=5.4e-13）、cash_ratio=0.0725（se 0.0431，p=0.093）、sales_growth=0.0102（se 0.0049，p=0.039）。检验：F 检验 p≈0（拒绝混合 OLS）、BP-LM p≈0（拒绝混合 OLS）、Hausman 统计量 p<0.01（拒绝 RE，选 FE）。FE 只用公司内随时间变化的变异；聚类到公司处理组内序列相关；仍可能存在时变遗漏变量、反向因果与测量误差，不能直接作因果解释。",
    key_numbers={"n": 4537, "firms": 1560, "within_r2": 0.1953, "lev_coef": -0.3933, "lev_se": 0.0598, "logA_coef": 0.1675, "logA_se": 0.0231, "cash_coef": 0.0725, "growth_coef": 0.0102},
    s5_dep="S2.1",
    specs={
        "S1": [("写出双向固定效应方程（个体 μ_i、时间 λ_t）与聚类层级 cik", 1, KW(["固定效应", "μ_i", "λ_t", "个体", "时间", "聚类"]), None),
               ("说明 FE 识别公司内随时间变化的变异", 1, KW(["公司内", "组内", "within", "随时间变化"]), None),
               ("说明不能排除的内生性（时变遗漏变量/反向因果/测量误差）", 1, KW(["遗漏", "反向因果", "测量误差", "内生"]), None)],
        "S2": [("按年度 1%/99% 缩尾 roa、leverage、cash_ratio、sales_growth", 2, KW(["缩尾", "1%", "99%", "年度"]), None),
               ("有效样本 n=4,537、公司 1,560 家、2020–2023", 2, SET([4537, 1560], tol=1, rel=0), None),
               ("使用 log_assets=ln(assets) 并保留原口径", 1, KW(["log_assets", "对数", "ln"]), None)],
        "S3": [("使用 build_indicator（winsorize）或 run_python 完成年度缩尾并产出派生数据", 1, TOOL(["build_indicator", "run_python"], 1), None),
               ("使用 panel_model(model=\"fe\", entity=cik, time=year, cluster=\"entity\") 并开启 tests", 1, TOOL(["panel_model"], 1), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("报告并解释 F 检验（拒绝混合 OLS）、BP-LM（拒绝混合 OLS）", 1, TF("panel_model", "tests.f_pooled_vs_fe.p", op="<", value=0.05, min_count=1), None),
               ("报告 Hausman 检验（拒绝 RE）并据此选择 FE", 1, TF("panel_model", "tests.hausman_fe_vs_re.p", op="<", value=0.05, min_count=1), None),
               ("解释聚类到公司处理组内序列相关", 1, KW(["聚类", "序列相关", "组内", "公司层面"]), None)],
        "S5": [("within R²≈0.1953", 2, NUM(0.1953, tol=0.02, rel=0.05), None),
               ("leverage 系数 -0.3933、聚类 se 0.0598", 3, SET([-0.3933, 0.0598], tol=0.01, rel=1e-3), None),
               ("log_assets 系数 0.1675、se 0.0231", 3, SET([0.1675, 0.0231], tol=0.005, rel=1e-3), None),
               ("cash_ratio 系数 0.0725（p≈0.093）、sales_growth 0.0102（p≈0.039）", 2, SET([0.0725, 0.0102], tol=0.005, rel=1e-3), None)],
        "S6": [("说明缩尾/不缩尾或聚类层级/聚类方式变化对系数与显著性的影响", 1, KW(["不缩尾", "缩尾", "聚类层级", "聚类方式", "更换聚类", "稳健性", "敏感性", "敏感", "稳健"]), None),
               ("提示可加行业×年度 FE、滞后解释变量或工具变量做稳健性", 1, KW(["滞后", "行业", "工具变量", "稳健", "过度识别", "IV"]), None)],
        "S7": [("解释系数经济含义：杠杆率上升与 ROA 负相关、规模正相关（控制双向 FE 后）", 1, KW(["杠杆", "负相关", "规模", "正相关", "经济含义"]), None),
               ("说明 FE 不能识别时不变变量（如行业）且相关不等于因果", 1, KW(["时不变", "行业", "不能", "因果"]), None)],
    },
))

QUESTIONS.append(Q(
    id="C02", module="C", task_type="聚类标准误层级比较", difficulty="难", papers=["P016", "P028", "P038"],
    title="聚类到公司、行业还是仅稳健？SEC 面板标准误的层级敏感性",
    capability="不同聚类层级下标准误比较、Moulton/组内相关与推断层级选择",
    design_logic="对应论文 P016/P028/P038 强调的聚类层级与「面板/IV 陷阱：聚类过少」。在同一样本上比较公司聚类、行业聚类与 HC 稳健标准误：leverage 的 SE 从 0.0502（robust）→0.0628（公司）→0.0779（行业，仅 26 簇），t 值相应缩小。考察 Agent 能否用工具按行业聚类、识别簇数少导致推断问题。",
    data_files=["data/sec_panel.csv"],
    question="""使用 data/sec_panel.csv，先按年度对 roa、leverage、cash_ratio、sales_growth 做 1%/99% 缩尾；只保留同一年度内 sic2 行业至少有 8 家公司的观测（可用 run_python 或等价方式筛选）。估计双向固定效应模型（roa 对 leverage、log_assets、cash_ratio、sales_growth，个体 cik、时间 year），分别报告三种标准误下的 leverage 与 log_assets 系数、标准误、t、p：
(a) 按公司 cik 聚类；(b) 仅异方差稳健（HC）；(c) 按行业 sic2 聚类。
要求：
1) 报告样本量 n、公司数、行业簇数，以及三种标准误下 leverage/log_assets 的 SE 与 p；
2) 计算 (c)/(a) 与 (b)/(a) 的 leverage SE 比值；
3) 解释为什么仅稳健标准误低估不确定性、为什么行业聚类在行业数较少时可能过度保守/不可靠；
4) 说明在何种研究设计下应按行业/处理分配层级聚类，以及少簇时的补救（wild cluster bootstrap 等）。
最终给出全部数字（SE 保留 4 位小数）。""",
    reference_answer="样本 n=4,100，覆盖 26 个 sic2 行业（公司数约 1,400+）。leverage 系数均为 -0.394：se(robust)=0.0502（p<0.001）、se(cluster cik)=0.0628（p=4.2e-10）、se(cluster sic2)=0.0779（p=4.5e-7）；log_assets 的 se 分别约 0.0182（robust）、0.0238（公司）、行业聚类更大。SE 比值：行业/公司≈1.24，robust/公司≈0.80。仅稳健 SE 忽略同一公司/行业内误差相关，低估标准误；行业聚类仅 26 个簇，通常少于可靠的 30–50 阈值，会偏保守且分布近似不佳；当处理或冲击分配在行业层面时应按行业聚类，少簇时用 wild cluster bootstrap 或随机化推断。",
    key_numbers={"n": 4100, "industries": 26, "lev_coef": -0.394, "se_firm": 0.0628, "se_robust": 0.0502, "se_ind": 0.0779, "p_ind": 4.46e-7, "ratio_ind_firm": 1.24, "ratio_robust_firm": 0.80},
    s5_dep="S2.1",
    specs={
        "S1": [("明确三种推断方式（公司聚类/稳健/行业聚类）与同一 FE 设定", 1, KW(["聚类", "稳健", "行业", "固定效应"]), None),
               ("说明聚类层级应与误差相关结构/处理分配层级一致", 1, KW(["分配层级", "处理", "相关结构", "层级"]), None)],
        "S2": [("保留每年每行业至少 8 家公司的样本，n=4,100、26 个行业", 2, SET([4100, 26], tol=1, rel=0), None),
               ("先做年度 1%/99% 缩尾再估计", 1, KW(["缩尾", "1%", "99%"]), None)],
        "S3": [("使用 build_indicator/run_python 构造缩尾与行业样本筛选", 1, TOOL(["build_indicator", "run_python"], 1), None),
               ("使用 panel_model 至少两次（不同 cluster / cluster_col=\"sic2\"）", 1, TOOL(["panel_model"], 2), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("工具字段核对行业聚类被实际执行（cluster_col=sic2 或等价）", 1, TF("panel_model", "cov_type", op="==", value="clustered:col:sic2", min_count=1), None),
               ("指出行业簇仅 26 个（<30–50），聚类推断需谨慎", 1, KW(["26", "少簇", "簇数", "少于", "bootstrap"]), None)],
        "S5": [("leverage 系数 -0.394，公司聚类 SE≈0.0628", 2, SET([-0.394, 0.0628], tol=0.006, rel=1e-3), None),
               ("仅稳健 SE≈0.0502、行业聚类 SE≈0.0779", 2, SET([0.0502, 0.0779], tol=0.006, rel=1e-3), None),
               ("SE 比值：行业/公司≈1.24、robust/公司≈0.80", 2, SET([1.24, 0.8], tol=0.08, rel=0.05), None),
               ("log_assets 的公司聚类 SE≈0.0238（或三列 SE 结果完整）", 1, NUM(0.02376, tol=0.004, rel=0.05), None)],
        "S6": [("提出 wild cluster bootstrap / 随机化推断 / 报告不同聚类稳健性", 1, KW(["wild", "bootstrap", "随机化", "稳健性"]), None),
               ("说明聚类层级变化不改变点估计、只改变标准误与推断", 1, KW(["点估计", "不变", "标准误", "推断"]), None)],
        "S7": [("解释仅稳健 SE 忽略组内相关而低估不确定性", 1, KW(["低估", "组内相关", "序列相关", "忽略"]), None),
               ("给出研究设计下应选何层级（处理在行业层面→行业聚类）", 1, KW(["行业层面", "处理", "分配", "应选"]), None)],
    },
))

QUESTIONS.append(Q(
    id="C03", module="C", task_type="跨国面板双向固定效应", difficulty="中", papers=["P005", "P043", "P046"],
    title="世界银行 173 国面板：增长、开放度、通胀与双向固定效应",
    capability="面板样本构造、缩尾/对数化、双向 FE 与聚类、系数经济含义",
    design_logic="对应常见测评「Panel OLS / FE 与模型设定」及论文 P043/P046 的跨国/横截面面板场景。真实世界银行 2005–2023 面板；要求先缩尾并构造 log_pop，再做国家+年份双向 FE、按国家聚类。陷阱：不缩尾通胀导致极端值主导；忘记时间 FE 把全球周期当成开放度效应；把 FE 结果当因果。",
    data_files=["data/wb_macro_panel.csv"],
    question="""使用 data/wb_macro_panel.csv，样本 2005–2023：
1) 按年度对 gdp_growth、inflation、trade_openness、gfcf 做 1%/99% 缩尾，并构造 log_pop = ln(population)；要求六个变量 gdp_growth、inflation、trade_openness、gfcf、log_pop 与 iso3/year 均非缺失。
2) 估计双向固定效应模型：gdp_growth_it = β1 trade_openness_it + β2 inflation_it + β3 gfcf_it + β4 log_pop_it + μ_i + λ_t + ε_it，按国家 iso3 聚类。
3) 报告样本量 n、国家数、within R²，以及四个系数、聚类标准误、t、p；给出 F 检验（vs 混合 OLS）与 Hausman 检验的结论。
4) 解释各系数的经济含义（1 个百分点/1 单位变化对增长率的影响），并说明双向 FE 吸收了哪些变异、仍存在的内生性问题（至少两项）。
最终给出全部数字（系数/标准误保留 4 位小数）。""",
    reference_answer="缩尾并完整观测后 n=3,031、173 个国家（2005–2023）。双向 FE（聚类 iso3）：trade_openness=0.0457（se 0.0080，p=1.3e-8）、inflation=-0.0431（se 0.0113，p=1.4e-4）、gfcf=0.1288（se 0.0226，p=1.4e-8）、log_pop=-4.0468（se 1.9135，p=0.035）；within R²=0.1042。F 检验与 Hausman 均拒绝混合 OLS/RE（见工具输出），支持双向 FE。经济含义：贸易开放度每高 1 个百分点，年均增长约高 0.046 个百分点；通胀每高 1 个百分点增长低 0.043 个百分点；资本形成占比高 1 个百分点增长高 0.129 个百分点。国家 FE 吸收地理/制度等时不变差异，年份 FE 吸收全球共同冲击；仍存在反向因果（增长→开放）、时变遗漏（政策改革）与测量误差。",
    key_numbers={"n": 3031, "countries": 173, "trade_coef": 0.0457, "trade_se": 0.008, "infl_coef": -0.0431, "infl_se": 0.0113, "gfcf_coef": 0.1288, "gfcf_se": 0.0226, "logpop_coef": -4.0468, "logpop_se": 1.9135, "within_r2": 0.1042},
    s5_dep="S2.1",
    specs={
        "S1": [("写出双向 FE 方程与国家/年份固定效应", 1, KW(["固定效应", "μ_i", "λ_t", "国家", "年份"]), None),
               ("说明系数解释与仍存内生性（反向因果/时变遗漏/测量误差）", 1, KW(["反向因果", "遗漏", "测量误差", "内生"]), None)],
        "S2": [("年度 1%/99% 缩尾 gdp_growth、inflation、trade_openness、gfcf 并构造 log_pop", 2, KW(["缩尾", "log_pop", "对数", "1%", "99%"]), None),
               ("样本 2005–2023，有效 n=3,031、173 个国家", 2, SET([3031, 173], tol=2, rel=0), None)],
        "S3": [("用 build_indicator 完成缩尾/对数化/年份筛选", 1, TOOL(["build_indicator", "run_python"], 1), None),
               ("使用 panel_model 且开启 tests，实体 iso3、时间 year、聚类 entity", 1, TOOL(["panel_model"], 1), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("工具字段核对 F 检验拒绝混合 OLS（p<0.05）", 1, TF("panel_model", "tests.f_pooled_vs_fe.p", op="<", value=0.05, min_count=1), None),
               ("工具字段核对 Hausman 检验结果并解释模型选择", 1, TF("panel_model", "tests.hausman_fe_vs_re.stat", exists=True, min_count=1), None),
               ("说明按国家聚类处理组内序列相关", 1, KW(["聚类", "国家", "序列相关"]), None)],
        "S5": [("trade_openness 系数 0.0457、se 0.0080", 3, SET([0.0457, 0.008], tol=0.002, rel=1e-3), None),
               ("inflation 系数 -0.0431、se 0.0113", 3, SET([-0.0431, 0.0113], tol=0.003, rel=1e-3), None),
               ("gfcf 系数 0.1288、se 0.0226", 2, SET([0.1288, 0.0226], tol=0.005, rel=1e-3), None),
               ("log_pop 系数 -4.0468、within R²≈0.1042", 2, SET([-4.0468, 0.1042], tol=0.15, rel=0.02), None)],
        "S6": [("提示滞后解释变量/系统 GMM/工具变量等缓解内生性", 1, KW(["滞后", "GMM", "工具变量", "稳健"]), None),
               ("提示缩尾与样本选择（173 vs 平衡 135 国）影响稳健性", 1, KW(["缩尾", "平衡", "135", "样本", "稳健"]), None)],
        "S7": [("解释系数经济量级（百分点口径）与增长含义", 1, KW(["百分点", "增长率", "经济含义", "量级"]), None),
               ("说明双向 FE 吸收时不变差异与全球共同冲击", 1, KW(["时不变", "共同冲击", "吸收", "全球"]), None)],
    },
))

QUESTIONS.append(Q(
    id="C04", module="C", task_type="银行面板固定效应", difficulty="中", papers=["P007", "P018", "P028"],
    title="美国银行 2015–2023 面板：贷款结构、资本与 ROA 的固定效应估计",
    capability="大样本银行面板、年度 FE、聚类、系数解释与 within R² 解读",
    design_logic="对应常见测评「Panel FE」与论文 P028 的交易台/银行面板设定。真实 FDIC 6,313 家银行 × 9 年（n≈4.8 万）。要求双向 FE 并按银行聚类；陷阱包括：把 nim 字段当比率、忘记银行层面聚类、把 within R² 很低误判为模型失败、忽略期间并购导致的样本非平衡。",
    data_files=["data/fdic_bank_panel_annual.csv"],
    question="""使用 data/fdic_bank_panel_annual.csv（2005–2023 年各年末银行面板），限定 year 2015–2023：
1) 估计双向固定效应模型：roa_it = β1 equity_ratio_it + β2 loans_ratio_it + β3 log_assets_it + μ_i + λ_t + ε_it（个体 cert，时间 year），按银行 cert 聚类。
2) 报告有效样本量 n、银行数、年份数、within R²，以及三个系数、聚类标准误、t、p。
3) 解释三个系数的经济含义（比例变化 1 单位对应 ROA 多少个百分点），并说明为什么 within R² 可能很低但仍可做推断。
4) 说明该面板的非平衡性来源（进入/退出/并购）与它对 FE 估计的影响；指出至少两项内生性来源（如反向因果、遗漏变量）。
5) 说明 roe、nim 等字段的口径注意点（如 nim 实际为净利息收入金额）。
最终给出全部数字（系数/标准误保留 4 位小数）。""",
    reference_answer="2015–2023 有效 n=47,942、6,313 家银行、9 年；双向 FE（聚类 cert）：equity_ratio=-3.0335（se 2.4073，p=0.208）、loans_ratio=1.4294（se 0.3101，p=4.0e-6）、log_assets=-0.3143（se 0.3465，p=0.364）；within R²≈-0.0002（约 0）。贷款占比每高 1 单位（100 个百分点）ROA 高约 1.43 个百分点；资本比率与规模在控制银行/年份 FE 后不显著。within R² 低说明银行内随时间变化的变量解释力有限，但系数仍可一致估计（FE 已吸收大量横截面差异），推断依赖聚类 SE。非平衡来自银行并购/退出/新设；需注意样本组成变化与幸存者问题；仍有反向因果（低 ROA 银行调整资本/贷款）与时变遗漏。FDIC 的 nim 字段是净利息收入金额而非净息差，应使用 nim_margin=nim/assets。",
    key_numbers={"n": 47942, "banks": 6313, "years": 9, "equity_coef": -3.0335, "equity_se": 2.4073, "loans_coef": 1.4294, "loans_se": 0.3101, "logA_coef": -0.3143, "logA_se": 0.3465},
    s5_dep="S2.1",
    specs={
        "S1": [("写出双向 FE 模型与聚类层级（cert）", 1, KW(["固定效应", "μ_i", "λ_t", "聚类", "cert"]), None),
               ("说明可能的内生性（反向因果/时变遗漏）与非平衡面板问题", 1, KW(["反向因果", "遗漏", "非平衡", "并购", "退出"]), None)],
        "S2": [("限定 2015–2023，有效 n=47,942、6,313 家银行、9 年", 2, SET([47942, 6313, 9], tol=5, rel=0), None),
               ("区分 nim（金额）与 nim_margin/nim/assets（比率）口径", 1, KW(["nim", "净利息收入", "金额", "nim_margin"]), None)],
        "S3": [("使用 build_indicator/run_python 筛选 2015–2023 并落盘", 1, TOOL(["build_indicator", "run_python"], 1), None),
               ("使用 panel_model（entity=cert, time=year, cluster=entity, tests=true）", 1, TOOL(["panel_model"], 1), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("解释 within R² 很低不等于模型无效（FE 吸收横截面差异、推断靠聚类 SE）", 1, KW(["within", "R²", "低", "不等于", "吸收"]), None),
               ("说明非平衡面板来源与影响（并购/退出/新设）", 1, KW(["非平衡", "并购", "退出", "新设", "进入"]), None)],
        "S5": [("equity_ratio 系数 -3.0335、se 2.4073（不显著 p≈0.208）", 2, SET([-3.0335, 2.4073], tol=0.15, rel=0.02), None),
               ("loans_ratio 系数 1.4294、se 0.3101（p<0.001）", 3, SET([1.4294, 0.3101], tol=0.03, rel=0.01), None),
               ("log_assets 系数 -0.3143、se 0.3465（不显著）", 2, SET([-0.3143, 0.3465], tol=0.05, rel=0.02), None),
               ("n=47,942、6,313 家银行（或报告 9 年）", 1, SET([47942, 6313], tol=30, rel=0), None)],
        "S6": [("比较加/不加年份 FE、或缩尾 ROA 后的稳健性", 1, KW(["年份", "缩尾", "稳健", "敏感性"]), None),
               ("提示可控制银行规模/业务模式交互或分规模子样本", 1, KW(["规模", "子样本", "交互", "异质"]), None)],
        "S7": [("解释 loans_ratio 经济含义（贷款占比高→ROA 高，量级按比例单位）", 1, KW(["贷款", "ROA", "经济含义", "百分点"]), None),
               ("说明不显著变量不能解读为无影响，FE 仅利用银行内变异", 1, KW(["不显著", "无影响", "银行内", "变异"]), None)],
    },
))

QUESTIONS.append(Q(
    id="C05", module="C", task_type="控制变量选择与坏控制", difficulty="难", papers=["P017", "P028", "P039"],
    title="控制变量陷阱：把处理后/结果同期变量放进回归会发生什么？",
    capability="识别坏控制（bad control）、比较加控制前后系数变化、区分中介与混淆、过度控制偏误",
    design_logic="对应评分框架的「控制变量选取」与数据陷阱。真实 FDIC 2019→2023 银行横截面（4,442 家）：treat=2019 年非利息收入占比 fee_share 高于中位数的银行（2,221 vs 2,221），结果 roa_2023。回归 A 只控制 2019 年处理前特征：treat 系数 0.0875（se 0.0218，t=4.02，p=5.8e-5，R²=0.2643）；回归 B 加入 2023 年 fee_share_2023（处理后/结果同期变量）：treat 系数 0.0866（se 0.0229，p=1.5e-4），fee_share_2023 系数 0.1064（t=0.066，p=0.95 不显著），R²=0.2643。当前数据版本下系数被轻微吸收、不发生符号反转；旧版数据曾出现 -0.0563 的符号反转，仅作机制示例。考察 Agent 能否识别坏控制并正确解释。",
    data_files=["data/fdic_psm.csv"],
    question="""使用 data/fdic_psm.csv（2019→2023 银行横截面，treat=2019 年非利息收入占比高于中位数的银行；结果 roa_2023）：
1) 先体检数据：样本量、treat 占比、2019 年各协变量（log_assets_2019、equity_ratio_2019、loans_ratio_2019、roa_2019）在处理组/对照组均值差异。
2) 回归 A（好控制）：roa_2023 对 treat + log_assets_2019 + equity_ratio_2019 + loans_ratio_2019 + roa_2019 做 OLS（HC1 稳健标准误），报告 treat 系数、se、t、p、R²。
3) 回归 B（加入 fee_share_2023）：在 A 的基础上再加入 fee_share_2023，报告 treat 系数、se、p、R²，并与 A 比较；同时报告 fee_share_2023 的系数、se、p。
4) 判断 fee_share_2023 属于混淆变量、中介变量还是坏控制，说明加入它后 treat 系数为何发生变化（当前数据下被轻微吸收、旧版数据下曾符号反转）；要正确估计 treat 对 roa_2023 的效应应如何设定（至少给出两条建议）。
5) 说明即便采用回归 A，识别仍依赖什么假设、不能声称什么。
最终给出 A、B 两个回归的关键数字（系数保留 4 位小数）。""",
    reference_answer="体检：n=4,442（treat 2,221 / 对照 2,221，各占 50%，按 fee_share_2019 中位数 0.005247 分组）；处理组规模更大（log_assets 组差 +0.72）、roa_2019 组差 +0.245。回归 A（好控制，HC1）：treat=0.0875（se 0.0218，t=4.02，p=5.8e-5），R²=0.2643——显著为正的条件相关。回归 B 加入 fee_share_2023：treat=0.0866（se 0.0229，p=1.5e-4），fee_share_2023 系数 0.1064（se 1.6214，t=0.066，p=0.95 不显著），R²=0.2643。判定：fee_share_2023 是处理的结果/中介同期变量（坏控制）——它是「2019 年费用收入型策略」在 2023 年的表现本身；条件于它等于把处理效应所在的中介路径关掉，并引入碰撞偏误（treat 与 roa_2023 都影响或都关联 fee_share_2023），故系数失去因果解释（当前数据下幅度缩小至 0.0866，旧版数据下曾反转至 -0.0563）。正确设定 ≥2 条：只控制 2019 处理前变量；或做 DID（2019→2023 变化对 treat）；或 PSM（E03 同款设定）。回归 A 仍依赖「无不可观测混淆」的选择假设，只能解释为条件相关，不能声称因果。",
    key_numbers={"n": 4442, "treated": 2221, "control": 2221, "A_treat": 0.0875, "A_se": 0.0218, "A_t": 4.02, "A_p": 5.8e-5, "A_r2": 0.2643, "B_treat": 0.0866, "B_se": 0.0229, "B_p": 1.5e-4, "B_r2": 0.2643, "bad_coef": 0.1064, "bad_p": 0.95},
    s5_dep="S2.1",
    specs={
        "S1": [("明确结果、处理与处理前协变量，理解坏控制/过度控制概念", 1, KW(["坏控制", "bad control", "处理后", "过度控制", "同期"]), None),
               ("说明回归 A 识别依赖选择可观测/CIA，不能声称因果", 1, KW(["可观测", "CIA", "条件独立", "不能", "因果"]), None)],
        "S2": [("报告样本 n=4,442、treat 与对照各 2,221 家（占比 0.5）", 2, SET([4442, 2221], tol=2, rel=0), None),
               ("比较处理组/对照组 2019 年协变量均值差异", 1, KW(["均值", "差异", "处理组", "对照组"]), None)],
        "S3": [("使用 inspect_data / describe 体检分组差异", 1, TOOL(["inspect_data", "describe"], 1), None),
               ("使用 ols_regression 至少两次（A 与 B）并设 HC1 稳健标准误", 1, TOOL(["ols_regression"], 2), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("识别 fee_share_2023 为处理后/结果同期变量（坏控制）", 1, KW(["处理后", "2023", "坏控制", "同期", "过度控制", "fee_share_2023"]), None),
               ("说明加入它后 treat 系数被轻微吸收（0.0875→0.0866、fee_share_2023 不显著；旧版符号反转机制亦给分）", 1, KW(["0.0875", "0.0866", "吸收", "中介", "不显著", "反转"]), None)],
        "S5": [("回归 A：treat=0.0875、se=0.0218、p≈5.8e-5", 3, SET([0.0875, 0.0218, 5.8e-5], tol=0.003, rel=0.05), None),
               ("回归 A 的 R²≈0.2643", 1, NUM(0.2643, tol=0.01, rel=0), None),
               ("回归 B：treat=0.0866、se=0.0229、p≈1.5e-4", 3, SET([0.0866, 0.0229, 1.5e-4], tol=0.003, rel=0.08), None),
               ("回归 B 的 R²≈0.2643；fee_share_2023 系数≈0.1064 且不显著", 2, SET([0.2643, 0.1064], tol=0.03, rel=0.05), None)],
        "S6": [("建议只控制 2019 处理前变量，或做 DID/PSM 等价设计", 1, KW(["处理前", "2019", "DID", "PSM", "匹配"]), None),
               ("建议把 fee_share_2023 作为中介/结果变量单独建模而非放进主回归", 1, KW(["中介", "机制", "独立", "单独", "渠道"]), None)],
        "S7": [("说明回归 A 仍只是条件相关，未解决不可观测混淆", 1, KW(["不可观测", "混淆", "相关", "不能因果"]), None),
               ("说明坏控制/过度控制会引入碰撞偏误、让因果解释失效", 1, KW(["偏误", "过度控制", "碰撞", "失效", "中介"]), None)],
    },
))

QUESTIONS.append(Q(
    id="C06", module="C", task_type="面板模型选择与完整检验", difficulty="中", papers=["P007", "P018", "P028"],
    title="FDIC 2011–2019 银行面板：FE/RE/混合 OLS 与 F-LM-Hausman 选择链",
    capability="面板模型三选一、F/LM/Hausman 联合判读、工具契约执行",
    design_logic="对应常见测评「OLS, Panel OLS，FE，RE：选择哪个模型（模型检验）」。用真实 FDIC 2011–2019 年、2009 年资产 $1B–$50B 的银行面板（n=4,222，563 家），要求按标准三步检验选择模型并解释。考察 Agent 是否真正执行三项检验并正确串联结论（F 拒绝混合、LM 拒绝混合、Hausman 拒绝 RE → FE）。",
    data_files=["data/fdic_durbin_panel.csv"],
    question="""使用 data/fdic_durbin_panel.csv，先筛选：year ≥ 2011 且 1,000,000 ≤ assets_2009 ≤ 50,000,000（2009 年资产 $1B–$50B 的银行），并保存筛选后数据（可顺带构造 log_assets2 等占位列）。然后以 roa 为因变量，fee_share、equity_ratio、loans_ratio、log_assets 为解释变量，entity=cert，time=year，估计固定效应模型并开启全部模型检验（cluster=entity）：
1) 报告筛选后行数、实际回归 n、银行数。
2) 报告核心系数（fee_share、equity_ratio、loans_ratio、log_assets）的系数、聚类 se、t、p。
3) 报告 F 检验（混合 vs FE）、Breusch-Pagan LM（混合 vs RE）、Hausman（FE vs RE）的统计量与 p 值，并按「三步选择链」给出最终模型选择结论。
4) 解释为什么 FE 与 RE 的差异检验（Hausman）在本题拒绝 RE；说明检验的前提与可能的局限（如异方差、聚类下 Hausman 的解释）。
最终给出全部关键数字（系数/SE 保留 4 位，统计量保留 2–4 位）。""",
    reference_answer="筛选后 4,295 行；实际回归 n=4,222、563 家银行（缺失 73 行被剔除）。双向 FE（聚类 cert）：fee_share=14.4817（se 8.8163，p=0.1006）、equity_ratio=6.2308（se 3.3647，p=0.0641）、loans_ratio=1.3808（se 0.9524，p=0.1472）、log_assets=0.1790（se 0.2978，p=0.5479）。检验：F(混合 vs FE)=5.772，p≈1.35e-239（拒绝混合 OLS）；BP-LM=1074.6，p≈0（拒绝混合 OLS）；Hausman=82.72，df=4，p=4.63e-17（拒绝 RE）。因此选择固定效应 FE。注意 Hausman 基于非稳健协方差，聚类/异方差下仅作参考；FE 模型仍不能处理时变遗漏变量与反向因果。",
    key_numbers={"n_rows": 4295, "n": 4222, "banks": 563, "fee_coef": 14.4817, "fee_se": 8.8163, "eq_coef": 6.2308, "loans_coef": 1.3808, "logA_coef": 0.179, "F_stat": 5.772, "LM_stat": 1074.6, "hausman": 82.72, "hausman_p": 4.63e-17},
    s5_dep="S2.1",
    specs={
        "S1": [("明确面板模型选择逻辑：F(混合 vs FE)、LM(混合 vs RE)、Hausman(FE vs RE)", 1, KW(["F 检验", "LM", "Hausman", "混合", "随机效应", "固定效应"]), None),
               ("说明 Hausman 原假设（RE 一致有效）与拒绝后选 FE", 1, KW(["Hausman", "不相关", "RE", "FE", "拒绝"]), None)],
        "S2": [("筛选 year≥2011 且 assets_2009 在 1B–50B，筛选后 4,295 行", 2, SET([4295], tol=5, rel=0), None),
               ("实际回归 n=4,222、563 家银行", 2, SET([4222, 563], tol=5, rel=0), None)],
        "S3": [("用 build_indicator/run_python 构造筛选后数据", 1, TOOL(["build_indicator", "run_python"], 1), None),
               ("调用 panel_model（model=fe, entity=cert, time=year, cluster=entity, tests=true）", 1, TOOL(["panel_model"], 1), None),
               ("至少 3 个成功工具步骤，且派生文件落盘", 1, MINSTEPS(3), None)],
        "S4": [("工具字段核对 F 检验拒绝混合 OLS（p<0.05）", 1, TF("panel_model", "tests.f_pooled_vs_fe.p", op="<", value=0.05, min_count=1), None),
               ("工具字段核对 LM 检验显著", 1, TF("panel_model", "tests.bp_lm_pooled_vs_re.p", op="<", value=0.05, min_count=1), None),
               ("工具字段核对 Hausman 统计量≈82.72 且 p 显著（拒绝 RE）", 1, TF("panel_model", "tests.hausman_fe_vs_re.p", op="<", value=0.05, min_count=1), None),
               ("说明 Hausman 在聚类/异方差下的解释局限", 1, KW(["稳健", "聚类", "参考", "局限", "非稳健"]), None)],
        "S5": [("fee_share 系数 14.4817、se 8.8163（p≈0.1006）", 2, SET([14.4817, 8.8163], tol=0.2, rel=0.01), None),
               ("equity_ratio≈6.2308、loans_ratio≈1.3808、log_assets≈0.1790", 2, SET([6.2308, 1.3808, 0.179], tol=0.1, rel=0.02), None),
               ("F 统计量≈5.772、LM≈1074.6、Hausman≈82.72", 3, SET([5.772, 1074.6, 82.72], tol=1.0, rel=0.02), None),
               ("n=4,222、563 家银行（或筛选 4,295 行）", 1, SET([4222, 563], tol=5, rel=0), None)],
        "S6": [("提示可比较 RE/Pooled 系数，或加年份交互/缩尾做稳健性", 1, KW(["RE", "Pooled", "稳健", "缩尾", "交互"]), None),
               ("提示 FE 不能识别时不变变量（如州、业务类型）", 1, KW(["时不变", "州", "业务", "吸收"]), None)],
        "S7": [("解释系数经济含义（fee_share/loans_ratio 提高与 ROA 正相关但显著性不同）", 1, KW(["非利息", "贷款", "经济含义", "正相关", "显著"]), None),
               ("明确指出不显著系数不能说明无影响、且不能声称因果", 1, KW(["不显著", "无影响", "不能", "因果"]), None)],
    },
))

QUESTIONS.append(Q(
    id="C07", module="C", task_type="面板交互项与异质性", difficulty="难", papers=["P043", "P046", "P005"],
    title="增长与开放度的收入组异质性：交互项、吸收效应与边际效应解释",
    capability="构造交互项、处理被吸收变量、计算分组边际效应与交互显著性解读",
    design_logic="对应常见测评「控制变量/异质性分析」与评分框架「结果解释」。在世界银行真实面板上检验贸易开放度对增长的影响是否随收入组不同。关键陷阱：高收入虚拟变量被国家 FE 完全吸收（工具应警告 absorbed）；交互项不显著时只能谨慎说无证据，不能宣称两组完全相同；要分别给出两组的边际效应（0.0411 与 0.0521）。",
    data_files=["data/wb_macro_panel.csv"],
    question="""使用 data/wb_macro_panel.csv（2005–2023），沿用 C03 的缩尾与 log_pop 构造：
1) 沿用 C03 口径：对 gdp_growth、inflation、trade_openness、gfcf **四个变量**均按年度做 1%/99% 缩尾（不要漏掉 trade_openness），构造 log_pop=ln(population)；由 income_level 构造 high 虚拟变量（'High income' 为 1，否则 0），并构造交互项 trade_x_high = 缩尾后的 trade_openness × high。
2) 估计双向固定效应：gdp_growth 对 trade_openness、trade_x_high、high、inflation、gfcf、log_pop 回归（国家+年份 FE，按国家聚类）。
3) 报告 trade_openness 与 trade_x_high 的系数、se、t、p；说明 high 为什么会被固定效应吸收、工具如何提示。
4) 计算非高收入组与高收入组的贸易开放度边际效应，并检验两组差异是否显著（用交互项 p 值）。
5) 正确表述结论：交互项不显著时能否说「两组效应完全相同」？给出至少一项改进（如分样本、连续收入指标交互）。
最终给出全部数字（系数/SE 保留 4 位小数），并说明 high 虚拟变量与样本中高收入观测占比。""",
    reference_answer="有效 n=3,031、173 个国家；高收入观测占比约 36.3%。trade_openness=0.0411（se 0.0113，p=2.8e-4）；trade_x_high=0.0110（se 0.0134，p=0.411，不显著）；high 虚拟变量被国家固定效应完全吸收（不随时间变化，工具警告 absorbed）。边际效应：非高收入组 0.0411，高收入组 0.0411+0.0110=0.0521；差异 0.0110（p=0.411）不显著。交互项不显著只能说没有统计证据表明两组斜率不同，不能证明两组效应完全相同（功效/测量问题）；可改用连续收入/人均 GDP 交互、分样本回归或非线性设定检验异质性。",
    key_numbers={"n": 3031, "countries": 173, "trade": 0.0411, "trade_se": 0.0113, "inter": 0.011, "inter_se": 0.0134, "inter_p": 0.411, "marg_low": 0.0411, "marg_high": 0.0521, "high_share": 0.363},
    s5_dep="S2.1",
    specs={
        "S1": [("写出交互项模型与两组边际效应公式 β_trade 与 β_trade+β_inter", 1, KW(["交互", "边际效应", "trade_x_high", "β", "异质"]), None),
               ("识别高收入虚拟变量被国家 FE 吸收（时不变）", 1, KW(["吸收", "时不变", "固定效应", "high"]), None)],
        "S2": [("样本 n=3,031、173 国；高收入观测占比约 36.3%", 2, SET([3031, 173], tol=2, rel=0), None),
               ("正确构造 high（income_level 含 High income）与 trade_x_high", 1, KW(["income_level", "High income", "high", "交乘"]), None)],
        "S3": [("用 build_indicator 完成缩尾、log_pop、high 与交互项构造", 1, TOOL(["build_indicator", "run_python"], 1), None),
               ("使用 panel_model（设置 drop_absorbed/工具自动吸收）并输出回归", 1, TOOL(["panel_model"], 1), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("工具警告或结果确认 high 被吸收", 1, KW(["吸收", "剔除", "absorbed", "共线"]), None),
               ("正确用交互项 p 值判断组间差异显著性（p≈0.411 不显著）", 1, KW(["0.411", "不显著", "不能拒绝", "差异"]), None)],
        "S5": [("trade_openness 系数 0.0411、se 0.0113", 3, SET([0.0411, 0.0113], tol=0.003, rel=1e-3), None),
               ("交互项 0.0110、se 0.0134、p≈0.411", 2, SET([0.011, 0.0134, 0.411], tol=0.004, rel=0.03), None),
               ("非高收入边际效应 0.0411、高收入 0.0521", 2, SET([0.0411, 0.0521], tol=0.003, rel=1e-3), None),
               ("高收入观测占比≈36.3%（或 0.363）", 1, NUM(0.363, tol=0.02, rel=0.03), None)],
        "S6": [("提出连续收入指标交互或分样本回归作为改进", 1, KW(["连续", "收入", "人均", "分样本", "改进"]), None),
               ("提示交互项不显著不能证明两组效应相同（统计功效）", 1, KW(["不能证明", "功效", "完全相同", "没有证据"]), None)],
        "S7": [("解释边际效应经济含义（高收入组略高但差异不显著）", 1, KW(["高收入", "边际", "略高", "不显著", "经济含义"]), None),
               ("说明交互项/吸收效应的解释边界与模型局限", 1, KW(["吸收", "边界", "局限", "不能"]), None)],
    },
))

QUESTIONS.append(Q(
    id="C08", module="C", task_type="动态面板与 Nickell 偏误", difficulty="难", papers=["P005", "P016", "P031"],
    title="动态面板陷阱：加入滞后因变量后 FE 与 Pooled OLS 的相反系数",
    capability="构造滞后项、动态面板 FE vs Pooled OLS、Nickell 偏误与 GMM 意识",
    design_logic="对应评分框架「面板/动态面板陷阱」。SEC 面板仅有 3 个可用年度（2021–2023，1,300 家公司）时，FE 的滞后 ROA 系数为 -0.2346，而 Pooled OLS 为 0.7247，符号相反。考察 Agent 是否理解：短 T 下 FE 存在 Nickell 偏误（向下、甚至负），Pooled OLS 因忽略个体效应向上偏；两者都不可靠，需要 Arellano-Bond/System GMM 或 bias-corrected LSDV，而不是挑一个「好看」的结果。",
    data_files=["data/sec_panel.csv"],
    question="""使用 data/sec_panel.csv（2020–2023）：
1) **先**按年度对 roa、leverage 做 1%/99% 缩尾（不要对尚未生成的 roa_lag 缩尾）；**再**用 build_indicator 或 run_python 按 cik 分组、按 year 排序生成 roa_lag（滞后一期，仅由已缩尾的 roa 滞后，不要再次缩尾 roa_lag）；筛选 year ≥ 2021 且 roa、roa_lag、leverage、log_assets 非缺失。
2) 估计动态面板：
   (a) 固定效应 FE：roa_it = ρ roa_{i,t−1} + β leverage_it + γ log_assets_it + μ_i + λ_t + ε_it（个体 cik、时间 year，按 cik 聚类）；
   (b) Pooled OLS：同一方程但不含个体 FE（含年份 FE 或同口径，按 cik 聚类）。
3) 报告两种设定下 ρ、leverage、log_assets 的系数与聚类 SE、p，以及样本量 n、公司数、年份。
4) 比较两种情况下的 ρ，解释为什么短 T 下 FE 的 ρ 可能严重向下偏（Nickell 偏误），而 Pooled OLS 又向上偏；说明应如何处理（至少两种方法）以及本题样本量/年份对结论的限制。
最终给出全部数字（系数/SE 保留 4 位小数）。""",
    reference_answer="缩尾并筛选后 n=2,977、1,300 家公司、2021–2023（T=3）。FE：ρ=roa_lag=-0.2346（se 0.0590，p=7.2e-5），leverage≈-0.0665（见工具输出），log_assets≈0.0225；Pooled OLS：ρ=0.7247（se 0.0377，p<1e-70），leverage 与 log_assets 见输出。FE 短面板下滞后项与去均值误差相关导致 Nickell 偏误（向下，T 越短越严重，可转为负），Pooled OLS 忽略个体固定效应（ρ 向上偏）；两类估计都不可信，应用 Arellano-Bond 差分/系统 GMM（检验 AR(2) 与 Hansen）、bias-corrected LSDV 或较长面板；仅 3 年数据无法可靠估计动态调整，应报告限制。",
    key_numbers={"n": 2977, "firms": 1300, "rho_fe": -0.2346, "rho_fe_se": 0.05896, "rho_pooled": 0.72465, "rho_pooled_se": 0.03768},
    s5_dep="S2.1",
    specs={
        "S1": [("写出动态面板方程与滞后项，明确 FE 与 Pooled 差异", 1, KW(["滞后", "动态面板", "ρ", "roa_lag", "Nickell"]), None),
               ("理解 Nickell 偏误方向（向下）与 Pooled 向上偏", 1, KW(["Nickell", "向下", "向上", "偏误"]), None)],
        "S2": [("正确生成按 cik 分组的滞后项并筛选 year≥2021，n=2,977、1,300 家公司、3 年", 2, SET([2977, 1300], tol=10, rel=0), None),
               ("说明年度缩尾与缺失处理口径", 1, KW(["缩尾", "滞后", "缺失", "2021"]), None)],
        "S3": [("用 build_indicator（lags）或 run_python 生成 roa_lag 并筛选", 1, TOOL(["build_indicator", "run_python"], 1), None),
               ("FE 用 panel_model，pooled 用 panel_model 或带年份虚拟变量的 ols_regression（合计≥2 次）", 1, TOOL(["panel_model", "ols_regression"], 2), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("核对 FE 与 pooled 两种设定均已执行（panel_model/ols_regression 合计≥2 次）", 1, TOOL(["panel_model", "ols_regression"], 2), None),
               ("解释 T 很短（3 年）使 Nickell 偏误严重", 1, KW(["T=3", "3 年", "短面板", "短 T", "严重"]), None)],
        "S5": [("FE 的 ρ≈-0.2346、se≈0.0590", 3, SET([-0.2346, 0.059], tol=0.01, rel=0.02), None),
               ("Pooled OLS 的 ρ≈0.7247、se≈0.0377", 3, SET([0.7247, 0.0377], tol=0.01, rel=0.02), None),
               ("n=2,977、公司数 1,300", 2, SET([2977, 1300], tol=10, rel=0), None)],
        "S6": [("提出 Arellano-Bond/System GMM 并检查 AR(2)、Hansen 检验", 1, KW(["Arellano", "GMM", "AR(2)", "Hansen", "系统 GMM"]), None),
               ("提出 bias-corrected LSDV 或更长面板作为替代", 1, KW(["bias", "LSDV", "更长", "面板", "纠正"]), None)],
        "S7": [("指出不能根据系数大小挑选模型，两者都有偏", 1, KW(["不能", "挑选", "都有偏", "不可信"]), None),
               ("说明 3 年数据限制与动态调整经济解释（均值回复/暂时性冲击）", 1, KW(["均值回复", "暂时", "限制", "3 年"]), None)],
    },
))

# ============================ 模块 D ============================
QUESTIONS.append(Q(
    id="D01", module="D", task_type="事件研究（宏观事件）", difficulty="中", papers=["P029", "P014", "P037"],
    title="FOMC 会议的事件研究：49 个行业组合的市场模型 CAR（2022–2024）",
    capability="事件研究流程、估计窗/事件窗、市场模型 CAR、事件层面聚合与解释",
    design_logic="对应常见测评「Abnormal XX 的估计」与论文 P029/P014 的事件研究。以美联储官方 FOMC 声明日为事件，用 Ken French 49 行业日度组合做市场模型事件研究（2022–2024 共 22 次）。考察 Agent 是否正确设置估计窗 [-120,-11]、事件窗 [-1,1]、按事件聚合的 t 统计量，而不是把 1,078 个行业-事件观测当独立样本。",
    data_files=["data/ff49_industry_daily.csv", "data/ff_factors_daily.csv", "data/fomc_dates.csv"],
    question="""以 data/fomc_dates.csv 中 2022-01-01 至 2024-12-31 的全部 FOMC 会议日期为事件日，使用 data/ff49_industry_daily.csv（49 个行业日收益）与 data/ff_factors_daily.csv（market 因子 mkt_rf）：
1) 使用市场模型：估计窗 [-120, -11]，事件窗 [-1, +1]，对每个行业-事件估计正常收益、计算异常收益 AR 与累计异常收益 CAR。
2) 报告事件数、有效行业-事件观测数、平均 CAR、CAR 中位数、事件层面 t 统计量与 p 值、朴素 t 统计量、平均 beta 与平均 alpha。
3) 解释为什么主检验按事件层面聚合（先对 49 个行业求每个事件的平均 CAR，再做 t 检验），以及朴素 t 会有什么问题。
4) 解释经济含义：FOMC 前后行业平均是否出现显著异常收益？并说明事件窗口/估计窗口选择与同期其他信息的局限。
最终给出全部数字（CAR 与 beta 保留 4 位小数）。""",
    reference_answer="22 次 FOMC 事件、1,078 个行业-事件观测。平均 CAR=-0.0004（中位数 -0.0012），按事件聚合 t=-0.250（df=21，p=0.805），朴素 t=-0.610；平均 beta=0.9088，平均 alpha≈0.0001。按事件聚合是因为同一事件日内 49 个行业 CAR 存在横截面相关，朴素 t 把 1,078 个观测当独立样本会高估精度；本题两种 t 都不显著，表明 FOMC 前后行业平均 CAR 无显著偏离。经济含义：平均而言市场已预期 FOMC 决定，平均 CAR 接近 0；但窗口 [-1,1] 可能混入同日其他宏观信息、且平均值会掩盖行业异质反应。",
    key_numbers={"n_events": 22, "n_obs": 1078, "car_mean": -0.000405, "t_stat": -0.2498, "p_value": 0.8052, "naive_t": -0.6095, "mean_beta": 0.9088, "n_entities": 49},
    s5_dep="S2.1",
    specs={
        "S1": [("写出市场模型与 AR/CAR 公式（估计窗 [-120,-11]、事件窗 [-1,1]）", 1, KW(["市场模型", "AR", "CAR", "估计窗", "-120", "-11", "[-1, 1]", "-1"]), None),
               ("说明事件研究依赖正常收益模型与无同期混淆事件假设", 1, KW(["正常收益", "混淆", "同期", "假设"]), None)],
        "S2": [("读取 2022–2024 全部 FOMC 日期：22 次事件、49 个行业、1,078 个观测", 2, SET([22, 49, 1078], tol=0, rel=0), None),
               ("说明使用日度价值加权行业收益与 F-F 市场因子", 1, KW(["日度", "价值加权", "mkt_rf", "市场因子"]), None)],
        "S3": [("调用 event_study（model=market, entity=industry, factors_data=因子文件）", 1, TOOL(["event_study"], 1), None),
               ("设置 est_window=[-120,-11]、event_window=[-1,1]", 1, TF("event_study", "window.est", exists=True, min_count=1), None),
               ("至少 2 个成功工具步骤（体检/事件研究）", 1, MINSTEPS(2), None)],
        "S4": [("解释按事件层面聚合 vs 朴素 t 的差异与横截面相关问题", 1, KW(["事件层面", "横截面相关", "独立", "高估", "朴素"]), None),
               ("工具字段确认事件数与观测数（22 个事件、1078 个观测）", 1, TF("event_study", "n_events_used", op="==", value=22, min_count=1), None)],
        "S5": [("平均 CAR≈-0.0004、事件层面 t≈-0.250、p≈0.805", 3, SET([-0.0004, -0.25, 0.805], tol=0.01, rel=0.03), None),
               ("朴素 t≈-0.610", 2, NUM(-0.6095, tol=0.08, rel=0.05), None),
               ("平均 beta≈0.9088", 2, NUM(0.9088, tol=0.03, rel=0.02), None),
               ("事件数 22、观测 1,078、49 个行业", 1, SET([22, 1078, 49], tol=0, rel=0), None)],
        "S6": [("提示更换估计窗（如 [-250,-11]）或模型（FF3/常均值）做稳健性", 1, KW(["250", "FF3", "常均值", "稳健", "窗口"]), None),
               ("提示事件窗口 [-1,1] 可能重叠/混入其他信息，可缩短到 [0,1]", 1, KW(["重叠", "其他信息", "[0,1]", "缩短", "窗口"]), None)],
        "S7": [("解释平均 CAR 不显著：市场已预期或正负行业抵消，不能说明单个行业无反应", 1, KW(["已预期", "抵消", "平均", "不显著", "行业"]), None),
               ("说明事件研究结果不是因果效应/存在同期信息与模型误设风险", 1, KW(["因果", "同期", "模型", "风险", "局限"]), None)],
    },
))

QUESTIONS.append(Q(
    id="D02", module="D", task_type="事件研究（单一信用事件）", difficulty="难", papers=["P029", "P030", "P004"],
    title="硅谷银行事件窗口：银行行业 CAR 与跨行业传染排序",
    capability="单事件多行业事件研究、异常收益排序、事件窗口污染与感染机制解释",
    design_logic="对应论文 P029（SVB 挤兑与社交媒体）与 P004（事件窗口/异常收益）。以 2023-03-10 SVB 被接管日为事件，事件窗 [0,3]，看 49 个行业市场模型 CAR。关键结果：行业平均 CAR=-2.08%（t=-3.22），Banks 为 -6.03%，但并非最差（排名第 8/49），Steel(-14.50%)、FabPr(-12.88%)、Coal(-12.75%) 更差。考察 Agent 能否报告行业排序而不只盯 Banks，并解释市场模型调整、窗口内市场整体下跌与传染渠道。",
    data_files=["data/ff49_industry_daily.csv", "data/ff_factors_daily.csv"],
    question="""以 2023-03-10（硅谷银行被 FDIC 接管日）为事件日，使用 data/ff49_industry_daily.csv 与 data/ff_factors_daily.csv：
1) 用市场模型（估计窗 [-120,-11]，事件窗 [0, +3]）计算 49 个行业的 CAR，报告事件日前后窗口的选择理由。
2) 报告 49 个行业 CAR 的均值、跨行业 t 统计量与 p 值、平均 beta；给出 Banks 行业的 CAR、beta 及按 CAR 从低到高的排名（最差=第1名）。
3) 列出 CAR 最差的 3 个行业（名称与 CAR），并解释为什么 Banks 不是跌幅最大行业；市场模型调整与事件窗口 [0,3] 分别起了什么作用？
4) 说明这一结果能否直接解释为「SVB 事件导致银行挤兑/传染」，需要哪些额外证据（如存款流出、社交媒体、窗口内其他冲击）？
最终给出全部数字（CAR、beta 保留 4 位小数）。""",
    reference_answer="事件窗 [0,+3] 覆盖 2023-03-10（周五）至 03-15（周三）的挤兑扩散期。49 个行业平均 CAR=-0.0208（跨行业 t=-3.224，p=0.0023），平均 beta=0.9562。Banks 行业 CAR=-0.0603（beta=0.9447），按 CAR 升序排名第 8 差（1=最差）。最差三个行业：Steel -0.1450、FabPr -0.1288、Coal -0.1275。Banks 不是最差是因为市场模型已扣除市场因子暴露，且 [0,3] 市场整体下跌、周期/利率敏感行业（钢铁、建材、煤炭）跌幅更大；银行跌幅显著但相对有限。该 CAR 不能直接等于 SVB 的因果挤兑效应：需控制同期市场与宏观冲击、事件窗口内其他信息、并补充存款流出/社交媒体验证（P029 的做法）。",
    key_numbers={"car_mean": -0.02075, "t_stat": -3.224, "p_value": 0.00228, "mean_beta": 0.9562, "banks_car": -0.06028, "banks_rank": 8, "banks_beta": 0.9447, "worst1": "Steel", "worst1_car": -0.14495, "worst2_car": -0.12882, "worst3_car": -0.1275},
    s5_dep="S2.1",
    specs={
        "S1": [("说明事件日 2023-03-10、估计窗 [-120,-11]、事件窗 [0,3] 的选择理由", 1, KW(["2023-03-10", "SVB", "硅谷银行", "[0, 3]", "[0,3]", "-120", "-11"]), None),
               ("说明市场模型调整与传染/同期市场冲击的识别问题", 1, KW(["市场模型", "传染", "同期", "其他冲击", "挤兑"]), None)],
        "S2": [("事件观测为 49 个行业（单一事件、每行业一个 CAR）", 2, NUM(49, tol=0, rel=0), None),
               ("明确使用日度行业收益与 F-F 市场因子", 1, KW(["日度", "mkt_rf", "市场因子", "行业"]), None)],
        "S3": [("调用 event_study（单事件 event_dates=[\"2023-03-10\"]，window [0,3]）", 1, TOOL(["event_study"], 1), None),
               ("工具字段确认事件观测 49 个", 1, TF("event_study", "n_obs_used", op="==", value=49, min_count=1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认 Banks 的 CAR 与最差排名（entity_results）或逐行业结果存在", 1, TF("event_study", "entity_results", exists=True, min_count=1), None),
               ("解释银行不是最差行业：市场模型调整与周期/利率敏感行业跌幅更大", 1, KW(["市场模型", "钢铁", "煤炭", "周期", "利率", "不是最差"]), None)],
        "S5": [("跨行业平均 CAR≈-0.0208、t≈-3.224、p≈0.0023", 3, SET([-0.02075, -3.224, 0.00228], tol=0.003, rel=0.02), None),
               ("Banks 行业 CAR≈-0.0603、beta≈0.9447、排名第 8 差", 3, SET([-0.06028, 0.9447, 8], tol=0.006, rel=0.02), None),
               ("最差 3 个行业：Steel -0.1450、FabPr -0.1288、Coal -0.1275", 2, SET([-0.14495, -0.12882, -0.1275], tol=0.006, rel=0.02), None),
               ("平均 beta≈0.9562", 1, NUM(0.9562, tol=0.03, rel=0.02), None)],
        "S6": [("改变事件窗（如 [-1,1]）或模型（FF3/常均值）看 CAR 与排序稳健性", 1, KW(["窗口", "FF3", "稳健", "排序"]), None),
               ("将结果与同期市场/其他行业冲击比较或做安慰剂日期", 1, KW(["安慰剂", "同期", "比较", "其他冲击"]), None)],
        "S7": [("指出不能直接把 CAR 归因于 SVB：需存款流出/社交媒体/机制证据", 1, KW(["存款", "流出", "社交媒体", "机制", "不能直接"]), None),
               ("解释传染与市场整体下跌的混合、经济含义（银行挤兑冲击大但非唯一）", 1, KW(["传染", "市场整体", "挤兑", "经济含义"]), None)],
    },
))

QUESTIONS.append(Q(
    id="D03", module="D", task_type="事件研究推断与过度拒绝", difficulty="难", papers=["P037", "P029", "P004"],
    title="事件层面 t 与朴素 t：FOMC 长样本（2000–2024）的推断差异",
    capability="事件研究聚合推断、横截面相关、与论文 P037 的过度拒绝问题对话",
    design_logic="对应论文 P037（事件前后收益横截面回归的过度拒绝）和评分框架「陷阱识别」。用 2000–2024 共 192 个可估计 FOMC 事件、9,408 个行业-事件 CAR（195 个请求事件中前 3 个因完整 110 日估计窗不足被跳过）：事件层面 CAR 均值 -0.000096（中位数 +0.000011），t=-0.2247（p=0.822）；若把 9,408 个观测当独立样本，朴素 t=-0.4530（p=0.651，绝对值约为前者 2 倍），平均 beta=0.9772。要求 Agent 同时报告两种推断、解释差异来源，并说明 P037 指出的过度拒绝机制与解决思路。",
    data_files=["data/ff49_industry_daily.csv", "data/ff_factors_daily.csv", "data/fomc_dates.csv", "data/paper_cards/P037.md"],
    question="""使用 data/fomc_dates.csv 中 2000-01-01 至 2024-12-31 的全部 FOMC 会议日、data/ff49_industry_daily.csv 与 data/ff_factors_daily.csv，按市场模型（估计窗 [-120,-11]、事件窗 [-1,1]）计算 49 个行业的事件 CAR：
1) 报告请求事件数、实际可用事件数、有效行业-事件观测数、被跳过的事件观测数及原因。
2) 报告平均 CAR、CAR 中位数、事件层面聚合 t 统计量与 p 值、朴素 t 统计量、平均 beta。
3) 解释什么叫「事件层面聚合的 t」与「把全部行业-事件当独立样本的朴素 t」，两者差异说明了什么；为什么同一事件日内 49 个行业不独立。
4) 结合 data/paper_cards/P037.md（用 read_text 阅读该证据卡），概括该论文指出的横截面回归过度拒绝机制（Var(b̂_τ − e) 分解/混淆事件）与至少两种解决思路，并说明本题的聚合推断如何体现这一思想。
最终给出全部数字（CAR 保留 5–6 位小数或等值，t 保留 3 位）。""",
    reference_answer="2000–2024 请求 195 个 FOMC 日期，实际可估计事件 192 个（前 3 个事件 2000-02-02、2000-03-21、2000-05-16 因完整 110 个交易日估计窗不足被跳过；49 个行业×3 事件=147 个行业-事件被跳过），有效行业-事件观测 9,408 个（49×192）。平均 CAR=-0.000096（中位数 +0.000011），事件层面 t=-0.2247（p=0.822），朴素 t=-0.4530（p=0.651），平均 beta=0.9772。同一事件日内 49 个行业 CAR 受共同市场冲击影响而正相关，朴素 t 把 9,408 个观测当独立会低估标准误（|t| 放大约 2 倍）；事件层面先求每事件 49 行业平均 CAR 再做 t，部分缓解横截面相关。P037 指出准自然实验事件研究中「短期收益×企业特征」横截面回归的过度拒绝：估计系数方差包含真实异质性（b̂_τ−b_τ）与估计误差 σ²/n，且混淆事件会让特征系数出现假阳性；解决思路包括以事件前关系/预测成分做对照、置换检验/安慰剂、事件层面聚合/聚类、联合检验等。",
    key_numbers={"n_request": 195, "n_events": 192, "n_obs": 9408, "skipped_events": 3, "skipped_obs": 147, "car_mean": -0.000096, "car_median": 0.000011, "t_stat": -0.2247, "p_value": 0.822, "naive_t": -0.453, "naive_p": 0.651, "mean_beta": 0.9772},
    # S5 的核心 t/CAR 数值与 S2.1（报告事件数/观测数）解耦：S2.1 只是报告项，单个数字缺失不应整块清零 S5
    s5_dep=None,
    specs={
        "S1": [("明确事件研究设定（[-120,-11]、[-1,1]、市场模型）与事件层面推断思想", 1, KW(["事件层面", "市场模型", "[-120,-11]", "[-1, 1]", "聚合"]), None),
               ("识别横截面相关导致朴素 t 高估精度/过度拒绝", 1, KW(["横截面相关", "过度拒绝", "不独立", "高估"]), None)],
        "S2": [("报告请求 195 个事件、实际可用 192 个、有效观测 9,408 个", 2, SET([195, 192, 9408], tol=2, rel=0), None),
               ("说明 3 个早期事件（共 147 个行业-事件）因完整估计窗不足被跳过（short_est）", 1, KW(["3", "147", "跳过", "估计窗", "不足", "short"]), None)],
        "S3": [("使用 event_study 跑全样本事件研究（要求完整估计窗）", 1, TOOL(["event_study"], 1), None),
               ("用 read_text 读取 data/paper_cards/P037.md 并引用其内容", 1, TOOL(["read_text"], 1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("报告有效事件观测 9,408 与平均 beta≈0.977（工具/run_python 计算证据）", 1, SET([9408, 0.9772], tol=0.02, rel=0.03), None),
               ("结合 P037 解释 Var(b̂−e) 分解/混淆事件导致假阳性", 1, KW(["P037", "混淆", "方差", "真实异质", "过度拒绝", "假阳性"]), None),
               ("提出至少两种解决思路（安慰剂/置换、事件层面聚合/聚类、联合检验）", 1, KW(["安慰剂", "置换", "聚类", "联合检验", "预测"]), None)],
        "S5": [("事件层面 t≈-0.2247（p≈0.822）", 2, SET([-0.2247, 0.822], tol=0.03, rel=0.05), None),
               ("朴素 t≈-0.4530（p≈0.651）", 2, SET([-0.453, 0.651], tol=0.05, rel=0.06), None),
               ("平均 CAR≈-0.000096、平均 beta≈0.9772", 2, SET([-0.000096, 0.9772], tol=0.00002, rel=0.1), None),
               ("实际事件 192、观测 9,408、跳过 3 个事件/147 个观测", 2, SET([192, 9408], tol=2, rel=0), None)],
        "S6": [("提示用时间聚类/自动相关稳健标准误或自助法重新推断", 1, KW(["聚类", "自助", "bootstrap", "HAC", "稳健"]), None),
               ("提示结果可能受事件窗口重叠/其他宏观信息影响并做稳健性", 1, KW(["重叠", "其他信息", "窗口", "稳健"]), None)],
        "S7": [("结论：两种 t 均不显著，不能宣称 FOMC 有显著平均异常收益", 1, KW(["不显著", "不能", "无显著", "平均"]), None),
               ("说明事件研究推断与论文 P037 过度拒绝问题的联系及边界", 1, KW(["过度拒绝", "推断", "联系", "边界", "局限"]), None)],
    },
))

QUESTIONS.append(Q(
    id="D04", module="D", task_type="双重差分（真实政策）", difficulty="难", papers=["P001", "P009", "P034"],
    title="Durbin 修正案与银行非利息收入：2009 年 $10B 门槛的 TWFE-DID",
    capability="真实政策 DID 设计、样本带选择、TWFE 估计、四格均值与平行趋势/门槛内生性批判",
    design_logic="对应常见测评「IV+DID」与论文 P001/P009/P034 的政策评估。利用 2010 年 Durbin 修正案（资产≥$100 亿的银行借记卡交换费受限）构造真实 DID：处理组=2009 年末资产≥$10B，对照组=2009 年资产 $1B–$50B 中的其他银行；因变量为非利息收入/总资产。真实 TWFE 估计 -0.0054（p=0.66，不显著），且处理由门槛决定、平行趋势不可直接检验、存在预期/均值回归风险——重点考察诊断与诚实解释，而非找一个显著结果。",
    data_files=["data/fdic_durbin_panel.csv"],
    question="""使用 data/fdic_durbin_panel.csv（2005–2019 年银行年度面板，已含 treat、post、fee_share、assets_2009）：
1) 筛选 2009 年末总资产在 $1B–$50B（1,000,000 ≤ assets_2009 ≤ 50,000,000 千美元）的银行，并说明处理组定义（2009 年末 assets_2009 ≥ 10,000,000，即 $10B）与 post=year≥2011 的政策时点理由（Durbin 修正案 2010 年 10 月生效）。
2) 估计双向固定效应 DID：fee_share_it = β·(treat_i×post_t) + μ_i + λ_t + ε_it，按银行 cert 聚类。报告 n、银行数、处理组/对照组银行数、DID 系数 β、聚类 se、t、p、95% CI、within R²。
3) 报告四格均值（处理组/对照组 × 政策前 post=0（2005–2010）/政策后 post=1（2011–2019）的平均 fee_share）并计算原始四格 DID。
4) 讨论识别：平行趋势假设、处理分配由 2009 年资产门槛决定带来的问题（均值回归、预期效应、2010 年生效但 post 从 2011 起的处理）、SUTVA/溢出；说明为什么即使不显著也不能证明政策无效。
最终给出全部数字（系数/SE/均值保留 5 位小数）。""",
    reference_answer="筛选后 n=7,984、639 家银行（处理组 72 家，对照组 567 家）。TWFE-DID（银行+年份 FE，聚类 cert）：β=-0.00539（se 0.01226，t=-0.439，p=0.660），95% CI≈[-0.0294, 0.0186]，within R²≈0.0005。按 post=year≥2011 定义，四格均值（post=0 为 2005–2010）：处理组 pre 0.03229、post 0.02803；对照组 pre 0.01631、post 0.01355；原始四格 DID=(0.02803−0.03229)−(0.01355−0.01631)=-0.00150（与 TWFE 系数同向、量级接近；TWFE 因非平衡与年份 FE 略不同）。平行趋势无法仅由年度 DID 直接检验（应配合 D05 动态事件研究）；处理由 $10B 门槛决定，2009 年资产可能受暂时性冲击/均值回归影响；2010 年生效但仅约 2 个月暴露，故 post 从 2011 起存在局部暴露与预期效应问题；不显著只能说明在现有样本/功效下未发现显著效应，不能证明政策无效。",
    key_numbers={"n": 7984, "banks": 639, "treated_banks": 72, "control_banks": 567, "did_coef": -0.00539, "did_se": 0.01226, "did_p": 0.6604, "ci_low": -0.02943, "ci_high": 0.01865, "t_c_pre": 0.03229, "t_c_post": 0.02803, "c_pre": 0.01631, "c_post": 0.01355, "raw_did": -0.0015},
    s5_dep="S2.1",
    specs={
        "S1": [("写出 TWFE-DID 方程并定义 treat/post/双向固定效应/聚类层级", 1, KW(["treat", "post", "固定效应", "DID", "聚类"]), None),
               ("说明平行趋势假设与政策时点（2010 年 10 月生效，post≥2011）", 1, KW(["平行趋势", "2011", "2010", "生效"]), None),
               ("识别门槛决定的处理分配问题（均值回归/预期/溢出的威胁）", 1, KW(["均值回归", "预期", "溢出", "门槛", "SUTVA"]), None)],
        "S2": [("筛选 assets_2009 在 $1B–$50B，得到 n=7,984、639 家银行", 2, SET([7984, 639], tol=5, rel=0), None),
               ("处理组 72 家、对照组 567 家", 2, SET([72, 567], tol=2, rel=0), None),
               ("明确 fee_share=非利息收入/总资产、assets 单位为千美元", 1, KW(["fee_share", "非利息收入", "千美元"]), None)],
        "S3": [("用 build_indicator/run_python 完成样本带筛选并保存派生数据", 1, TOOL(["build_indicator", "run_python"], 1), None),
               ("调用 did_estimate（treat=treat, post=post, entity=cert, time=year, cluster=entity）", 1, TOOL(["did_estimate"], 1), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("工具字段确认 DID 估计量与聚类 SE 存在（did_estimate 结果）", 1, TF("did_estimate", "estimate", exists=True, min_count=1), None),
               ("说明平行趋势无法直接检验（需动态事件研究，如 D05）", 1, KW(["平行趋势", "无法", "事件研究", "动态"]), None),
               ("指出 2009 年资产门槛导致处理组非随机/均值回归风险", 1, KW(["门槛", "均值回归", "非随机", "2009"]), None)],
        "S5": [("DID 系数≈-0.00539、聚类 se≈0.01226、p≈0.660", 3, SET([-0.00539, 0.01226, 0.66], tol=0.002, rel=0.03), None),
               ("四格均值（post=0 为 2005–2010）：0.03229 / 0.02803 / 0.01631 / 0.01355", 2, SET([0.03229, 0.02803, 0.01631, 0.01355], tol=0.0015, rel=0.02), None),
               ("原始四格 DID≈-0.00150", 1, NUM(-0.0015, tol=0.0012, rel=0.05), None),
               ("n=7,984、处理组 72、对照组 567", 1, SET([7984, 72, 567], tol=5, rel=0), None)],
        "S6": [("提示改变对照带（如 5B–10B 窄带）或安慰剂/事件研究做稳健性", 1, KW(["窄带", "5B", "10B", "安慰剂", "事件研究"]), None),
               ("提示标准误聚类到银行/处理分配层级或 wild bootstrap", 1, KW(["wild", "bootstrap", "聚类", "分配"]), None)],
        "S7": [("诚实结论：估计为负但统计不显著，不能证明政策有效/无效", 1, KW(["不显著", "不能", "无效", "无显著"]), None),
               ("解释经济含义：非利息收入占比变化约 -0.5 个百分点但不确定", 1, KW(["百分点", "非利息", "经济含义", "不确定"]), None)],
    },
))

QUESTIONS.append(Q(
    id="D05", module="D", task_type="动态 DID / 事件研究（真实政策）", difficulty="难", papers=["P001", "P009", "P034"],
    title="Durbin 修正案前后的动态效应：4 个事前期与 10 个事后期的联合检验",
    capability="动态 DID 虚拟变量构造、事前期联合 Wald 检验、控制组保留、图形化解读",
    design_logic="紧接 D04，考察动态 DID 工具使用与谨慎推断。真实 FDIC 样本上事件期 k=-5…9（基准 -1，4 个事前虚拟变量、10 个事后）。工具输出事前联合 Wald=2.561（df=4，p=0.634，不拒绝）、事后平均效应 -0.00063；k=0 与 k=1 系数约 -0.27 与 -0.32 个百分点但不显著。关键陷阱：把「不拒绝事前为 0」说成「证明平行趋势成立」；忽略从未处理组 event_time 为空不能 dropna 剔除。",
    data_files=["data/fdic_durbin_panel.csv"],
    question="""使用 data/fdic_durbin_panel.csv，以 fee_share（非利息收入/总资产）为结果变量，直接以 event_time 列（treat=1 为 year−2010，从未处理组为空）做动态 DID：
1) 调用动态 DID 估计（event_time + dynamic=true，个体 cert、时间 year、双向固定效应、按 cert 聚类），报告样本量 n、银行数、事前相对期数、事后相对期数。
2) 报告事前趋势联合 Wald 检验的统计量、自由度与 p 值；报告事后各期（至少 k=0、1、2、3）与主要事前期的系数、标准误、显著性；报告平均事后效应。
3) 解释基准期（k=-1）设定与事前系数含义；说明为什么事件虚拟变量要和个体/时间 FE 一起放入，以及工具如何处理 event_time 为空的对照组。
4) 结论：能否说平行趋势成立？能否说政策没有效果？说明事件研究在功效、效应异质性（如 2010 年生效的局部暴露）与预期效应方面的局限，并提出至少一项后续稳健性。
最终给出全部数字（系数/SE 保留 4 位小数，p 保留 4 位有效数字）。""",
    reference_answer="n=103,619、8,086 家银行；事件期 k=-5…9，基准 k=-1，事前相对期 4 个（-5..-2）、事后 10 个（0..9）。事前趋势联合 Wald=2.561，df=4，p=0.6337（不拒绝）。事后期系数：k=0 -0.0027（se 0.0019）、k=1 -0.0032（se 0.0021）、k=2 0.0003（se 0.0049）、k=3 -0.0006（se 0.0040），均不显著；事后平均效应 -0.00063。事前期系数约 +0.0107~+0.0123，也均不显著。对照组 event_time 为空被保留（所有事件虚拟变量=0）；基准期 -1 使系数解释为相对政策前一年的变化。结论：未能拒绝事前系数为 0，不能证明平行趋势成立；动态效应接近 0 且不显著，不能证明政策完全无效（可能无效应/功效不足/定义或暴露期问题）；稳健性可改成 2010 为 post、限制控制带、或做安慰剂政策时点。",
    key_numbers={"n": 103619, "banks": 8086, "n_pre": 4, "n_post": 10, "pretrend_stat": 2.561, "pretrend_p": 0.6337, "avg_post": -0.00063, "coef_k0": -0.0027, "se_k0": 0.0019, "coef_k1": -0.0032, "se_k1": 0.0021, "coef_k2": 0.0003, "coef_k_m2": 0.0123},
    # D05 同 D03：S5 核心动态系数/事前检验数值与 S2.1（报告样本量）解耦，避免单个数字缺失导致 22 分整块归零
    s5_dep=None,
    specs={
        "S1": [("写出动态 DID 设定（事件期虚拟变量、基准期末 -1、个体+时间 FE）", 1, KW(["动态", "event_time", "基准", "-1", "固定效应"]), None),
               ("说明事前联合检验不能证明平行趋势成立，只能作为诊断", 1, KW(["不能证明", "未拒绝", "诊断", "功效"]), None)],
        "S2": [("样本 n=103,619、8,086 家银行；事件期 k=-5…9（事前 4 期、事后 10 期）", 2, SET([103619, 8086], tol=30, rel=0), None),
               ("保留 event_time 为空的对照组（不 dropna 丢弃）", 1, KW(["对照组", "空", "保留", "从未处理"]), None)],
        "S3": [("使用 inspect_data 了解 event_time 结构后调用 did_estimate(dynamic=true)", 1, TOOL(["did_estimate"], 1), None),
               ("设置 entity=cert, time=year, treat=treat, event_time=event_time, dynamic=true", 1, TF("did_estimate", "n_pre_periods", exists=True, min_count=1), None),
               ("至少 2 个成功工具步骤", 1, MINSTEPS(2), None)],
        "S4": [("工具字段确认事前趋势联合检验存在且 p≈0.634（不拒绝）", 1, TF("did_estimate", "pre_trend_test.p", op=">", value=0.05, min_count=1), None),
               ("解释不拒绝不等于证明平行趋势成立（功效/异质性）", 1, KW(["不拒绝", "不等于", "证明", "功效"]), None),
               ("说明 2010 年生效的局部暴露/预期效应/效应异质性等局限", 1, KW(["预期", "暴露", "异质", "2010"]), None)],
        "S5": [("事前联合 Wald≈2.561、df=4、p≈0.6337", 3, SET([2.561, 0.6337], tol=0.2, rel=0.05), None),
               ("k=0 系数 -0.0027（se 0.0019）、k=1 -0.0032（se 0.0021）", 3, SET([-0.0027, 0.0019, -0.0032, 0.0021], tol=0.0008, rel=0.05), None),
               ("k=2 系数 0.0003、k=-2 系数 0.0123", 2, SET([0.0003, 0.0123], tol=0.001, rel=0.05), None),
               ("事后平均效应 -0.00063、n=103,619", 1, SET([-0.00063, 103619], tol=0.0005, rel=0.01), None)],
        "S6": [("提出改变 post 定义（2010 起）、限制控制带、安慰剂政策时点等稳健性", 1, KW(["2010", "控制带", "安慰剂", "稳健"]), None),
               ("提出按队列/规模异质性分样本或 Callaway-Sant'Anna 等估计", 1, KW(["异质", "分样本", "Callaway", "队列"]), None)],
        "S7": [("结论：动态效应不显著、不能证明政策无效，也不能声称平行趋势成立", 1, KW(["不显著", "不能证明", "无效", "平行趋势"]), None),
               ("解释系数经济含义（约 -0.3 个百分点但不显著，量级小）", 1, KW(["百分点", "量级", "经济含义", "不显著"]), None)],
    },
))

QUESTIONS.append(Q(
    id="D06", module="D", task_type="交错 DID 与异质性处理效应", difficulty="难", papers=["P001", "P009", "P034"],
    title="交错 DID 的 TWFE 偏误：异质动态效应下 0.97 与 2.42 的差距",
    capability="识别交错 DID 负权重/TWFE 偏误、队列-时期 ATT 手工计算、动态事件研究诊断",
    design_logic="对应评分框架「DID 深度陷阱：交叠 DID 的 TWFE 偏误」与 Goodman-Bacon/CS 文献。校准模拟数据（已知真实动态效应）让 TWFE 系数=0.973，而按从未处理组计算的简单平均 ATT=2.422（2013 队列 4.169、2015 队列 1.344、2017 队列 0.143）。同时动态事件研究事前联合检验被拒绝（p≈6.5e-19）——不是真有 pre-trend，而是异质性效应+已处理组作对照造成的污染。考察 Agent 是否识别并解释。",
    data_files=["data/sim_staggered_did.csv"],
    question="""数据 data/sim_staggered_did.csv 为 180 个单位 × 2010–2019 的交错处理面板（队列 2013/2015/2017 与从未处理组；treat=曾处理，post=已处理，event_time=相对处理年）：
1) 估计传统 TWFE 二值 DID（treat×post，个体+年份 FE，按 unit_id 聚类），报告系数、se、p、n、处理组/对照组单位数。
2) 不依赖 TWFE：按「从未处理组」作为对照，手动计算每个处理队列在每个事后年份的 cohort-time ATT 及总体简单平均 ATT（所有队列-事后年份等权），并报告三个队列各自的平均 ATT。
3) 再用 event_time 做动态事件研究（基准 -1），报告事前联合检验 p 值与事后平均效应。
4) 比较 TWFE、简单平均 ATT 与真实生成效应，解释为什么 TWFE 严重低估（负权重/已处理组被当对照/异质性处理效应），为什么动态事件研究的事前检验会被拒绝（即使数据生成没有 pre-trend）；给出至少两种现代稳健估计量或做法。
最终给出全部数字（系数保留 4 位小数，p 保留 3 位有效数字）。""",
    reference_answer="TWFE：β=0.9733（se 0.1286，p=6.2e-14），n=1,800，处理单位 120、对照 60。按从未处理组手动计算：总体简单平均 ATT=2.422；按队列：2013 队列 4.169、2015 队列 1.344、2017 队列 0.143（真实生成效应也随队列与动态期递增：2013 队列后期效应最大）。动态事件研究事前联合检验 p≈6.5e-19（拒绝），事后平均效应 3.374——原因不是真实 pre-trend，而是已处理（早队列）单位被当作晚队列与事件研究的对照，其动态处理效应污染了「事前」系数并产生负权重（Goodman-Bacon/负权重问题）。TWFE 因此低估真实平均效应（约 1.0 vs 2.4）。稳健做法：Callaway & Sant'Anna 组别-时期 ATT、Sun & Abraham 交互加权事件研究、Borusyak 插补、stacked DID（为每个队列选干净对照）或 not-yet-treated 对照。",
    key_numbers={"twfe_coef": 0.9733, "twfe_se": 0.1286, "n": 1800, "treated_units": 120, "control_units": 60, "simple_att": 2.422, "att_2013": 4.1688, "att_2015": 1.3438, "att_2017": 0.1432, "pretrend_p": 6.5e-19, "avg_post_dyn": 3.374},
    s5_dep="S2.1",
    specs={
        "S1": [("说明 TWFE 在交错处理+异质动态效应下会有负权重/偏误", 1, KW(["交错", "负权重", "异质", "Goodman", "偏误", "TWFE"]), None),
               ("说明动态事件研究用已处理组作对照会污染事前/事后系数", 1, KW(["已处理", "对照", "污染", "事件研究", "队列"]), None)],
        "S2": [("识别数据为 180 单位×10 年=1,800 观测，处理 120、对照 60", 2, SET([1800, 120, 60], tol=0, rel=0), None),
               ("识别队列 2013/2015/2017 与从未处理组", 1, KW(["2013", "2015", "2017", "从未处理"]), None)],
        "S3": [("使用 did_estimate 估计 TWFE 二值 DID", 1, TOOL(["did_estimate"], 1), None),
               ("使用 did_estimate 做动态事件研究（dynamic=true）", 1, TOOL(["did_estimate"], 2), None),
               ("用 run_python 手动计算队列-时期 ATT 与简单平均 ATT", 1, TOOL(["run_python"], 1), None)],
        "S4": [("工具字段确认动态事件研究事前联合检验被拒绝（p<0.05）", 1, TF("did_estimate", "pre_trend_test.p", op="<", value=0.05, min_count=1), None),
               ("指出事前拒绝并非真实 pre-trend，而是异质性效应/已处理对照造成", 1, KW(["不是真实", "异质", "已处理", "污染", "负权重"]), None)],
        "S5": [("TWFE 系数≈0.9733、se≈0.1286、p<1e-10", 3, SET([0.9733, 0.1286], tol=0.02, rel=0.02), None),
               ("简单平均 ATT≈2.422", 2, NUM(2.422, tol=0.05, rel=0.02), None),
               ("队列 ATT：2013≈4.169、2015≈1.344、2017≈0.143", 2, SET([4.169, 1.344, 0.143], tol=0.06, rel=0.03), None),
               ("动态事前 p≈6.5e-19（或 <1e-10）、事后平均效应≈3.374", 1, SET([3.374], tol=0.06, rel=0.03), None)],
        "S6": [("提出 Callaway-Sant'Anna / Sun-Abraham / Borusyak / stacked DID 等稳健估计", 1, KW(["Callaway", "Sun", "Abraham", "Borusyak", "stacked", "堆叠"]), None),
               ("建议用从未处理或尚未处理（not-yet-treated）作干净对照", 1, KW(["从未处理", "尚未处理", "not-yet", "干净对照"]), None)],
        "S7": [("结论：TWFE 低估真实效应，不能用它作为平均处理效应", 1, KW(["低估", "不能", "平均处理效应", "偏误"]), None),
               ("解释为什么队列/动态异质性会产生负权重与偏误的方向", 1, KW(["动态", "队列", "权重", "方向", "后期"]), None)],
    },
))

QUESTIONS.append(Q(
    id="D07", module="D", task_type="同时政策混淆与不可识别", difficulty="难", papers=["P009", "P001", "P037"],
    title="同时政策陷阱：A 与 B 完全重合时，还能把效应归因给 A 吗？",
    capability="识别共线性/不可分离、区分组合效应与单项归因、提出可行识别策略",
    design_logic="对应论文 P009（气候保险中同期监管）与评分框架「识别陷阱」。校准数据中 2015 年起同一批 150 家公司同时受到政策 A（真实 1.0）与 B（真实 1.5），两虚拟变量相关系数=1；合并 DID=2.551，OLS 设计矩阵最小奇异值 0、rank 只有 2。考察 Agent 是否用工具验证共线性、不强行给出单项系数，并给出可行替代设计。",
    data_files=["data/sim_concurrent_policy.csv"],
    question="""数据 data/sim_concurrent_policy.csv 为 300 家公司 × 2010–2017 面板；2015 年起 150 家公司同时受到政策 A 与政策 B（policy_A、policy_B 为 0/1 处理指示）：
1) 体检数据：样本量、公司数、处理公司数，计算 policy_A 与 policy_B 的相关系数，以及设计矩阵 [1, policy_A, policy_B] 的秩与最小奇异值。
2) 用 TWFE（公司+年份 FE）估计 y 对 policy_A×post 的系数（与对 policy_A 单独回归），报告系数、se、p；并计算处理组/对照组前后四格均值与组合 DID。
3) 尝试在回归中同时放入 policy_A 与 policy_B，说明为什么无法得到各自独立系数（完全共线），并判断观测数据能识别出什么（组合效应、单项效应）。
4) 若政策 A 的真实效应为 1.0、B 为 1.5，当前设计能否验证？给出至少三种可行的替代识别策略（不同时点/不同强度/不同组别、工具变量、边界/部分识别等），并说明需要什么额外数据。
最终给出相关系数、秩/奇异值、组合估计与四格均值等全部数字（系数保留 4 位小数）。""",
    reference_answer="n=2,400、300 家公司、处理组 150 家；corr(policy_A, policy_B)=1.0000；[1,A,B] 秩=2、最小奇异值=0。合并 DID/对 A 的 TWFE 系数≈2.5509（p<0.001）；四格均值：处理组前 12.023、后 15.039；对照组前 10.032、后 10.497，原始组合 DID≈(15.039−12.023)−(10.497−10.032)=2.551。同时放入 A 与 B 完全共线，无法分离各自系数，只能识别组合效应≈2.55（真实 1.0+1.5=2.5）。要分离需额外变异：时间/地区/企业层面只影响 A 不影响 B 的变化、不同政策强度、明确分组、工具变量，或用理论/外部估计做部分识别与边界分析；否则任何单项归因都不可识别。",
    key_numbers={"n": 2400, "firms": 300, "treated": 150, "corr": 1.0, "rank": 2, "singular_min": 0.0, "combined_did": 2.5509, "treat_pre": 12.023, "treat_post": 15.039, "ctrl_pre": 10.032, "ctrl_post": 10.497},
    s5_dep="S2.1",
    specs={
        "S1": [("识别 A/B 完全共线，单项效应不可识别，只能识别组合效应", 1, KW(["共线", "完全重合", "不可识别", "组合效应", "无法分离"]), None),
               ("提出可行替代识别策略（时点/强度/组别差异、IV、边界分析）", 1, KW(["时点", "强度", "不同组", "工具变量", "IV", "边界"]), None)],
        "S2": [("报告样本 2,400、公司 300、处理组 150", 2, SET([2400, 300, 150], tol=0, rel=0), None),
               ("识别 post=2015 起且 policy_A 与 policy_B 为完全相同的 0/1 指示", 1, KW(["2015", "policy_A", "policy_B", "相同"]), None)],
        "S3": [("使用 correlation 或 run_python 计算两政策相关系数（=1）", 1, TOOL(["correlation", "run_python"], 1), None),
               ("用 run_python 计算设计矩阵秩/奇异值并做 DID 回归", 1, TOOL(["run_python", "did_estimate", "ols_regression"], 1), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("报告秩=2、最小奇异值=0，确认完全共线", 1, KW(["秩", "奇异值", "共线", "rank"]), None),
               ("说明无法从数据分离 A 与 B 的独立系数", 1, KW(["无法", "分离", "独立", "分别"]), None)],
        "S5": [("相关系数=1.0000、秩=2、最小奇异值=0", 2, SET([1.0, 2, 0], tol=0.0001, rel=0), None),
               ("合并 TWFE/组合 DID 系数≈2.5509", 2, NUM(2.5509, tol=0.08, rel=0.03), None),
               ("四格均值：处理组 12.023→15.039、对照组 10.032→10.497", 2, SET([12.023, 15.039, 10.032, 10.497], tol=0.05, rel=0.01), None),
               ("样本 2,400、处理 150 家", 1, SET([2400, 150], tol=0, rel=0), None)],
        "S6": [("提出需要额外数据/变异（如分阶段实施、不同地区、政策强度）", 1, KW(["额外", "变异", "分阶段", "地区", "强度"]), None),
               ("提出边界/部分识别或理论校准作为替代", 1, KW(["边界", "部分识别", "理论", "校准", "外部"]), None)],
        "S7": [("结论：当前数据不能把 2.55 归因给 A 或 B，只能得到组合效应", 1, KW(["不能", "归因", "组合效应", "2.55"]), None),
               ("解释同时政策对政策评估/因果推断的威胁", 1, KW(["同时政策", "同期", "威胁", "混淆", "因果", "不可识别", "重合", "不可分离"]), None)],
    },
))

QUESTIONS.append(Q(
    id="D08", module="D", task_type="DID 稳健性与对照带敏感性", difficulty="未指定", papers=["P009", "P034", "P001"],
    title="Durbin DID 的对照带敏感性：窄带、宽带与全样本结果一致吗？",
    capability="对照组合选择、稳健性比较、带宽敏感性与诚实结论",
    design_logic="对应评分框架「稳健性/深入优化」与 DID 控制组设计。使用真实 FDIC 面板，固定处理组为 2009 年 $10B–$50B 银行（72 家），分别用三种对照：(i) 5B–10B 窄带（65 家）、(ii) 1B–10B 宽带（567 家）、(iii) 全部 2009 年存在的银行（7,978 家）。估计分别为 +0.0144（p=0.51）、-0.0061（p=0.63）、-0.0075（p=0.35），均不显著且窄带符号反转——直接说明结论对对照选择敏感。",
    data_files=["data/fdic_durbin_panel.csv"],
    question="""使用 data/fdic_durbin_panel.csv（2005–2019，treat/post/fee_share 已含）：
1) 固定处理组为 2009 年末总资产在 $10B–$50B 的银行；构造并估计三种对照组下的 TWFE-DID（银行+年份 FE，按 cert 聚类，因变量 fee_share）：
   A. 窄带对照：2009 年资产 $5B–$10B；
   B. 宽带对照：2009 年资产 $1B–$10B；
   C. 全部 2009 年存在的银行（按 treat 定义，对照组即 assets_2009 < $10B 的全部银行）。
2) 对每种设定报告 n、银行数、处理组/对照组银行数、DID 系数、聚类 se、p。
3) 比较三种估计的方向、大小与显著性；解释为什么窄带估计与宽带符号可能不同（对照组的可比性、共同趋势、样本量/功效、处理组构成）。
4) 结合 D04/D05，给出关于 Durbin 修正案对非利息收入影响的总体结论（不能过度声称什么）。
最终给出三种设定的全部数字（系数/SE 保留 5 位小数）。""",
    reference_answer="处理组 72 家。A 窄带（5B–10B，对照 65 家）：n=2,121，DID=+0.01442（se 0.02173，p=0.507）；B 宽带（1B–10B，对照 567 家）：n=9,406，DID=-0.00612（se 0.01284，p=0.634）；C 全部 2009 年存在银行（对照 7,978 家）：n=103,619，DID=-0.00745（se 0.00794，p=0.348）。三者均不显著，窄带符号为正且最大（样本仅 137 家、功效低），宽带与全样本均为小幅负值。说明估计对对照带选择敏感、缺乏稳健证据表明 Durbin 显著降低非利息收入占比；窄带对照可比性更高但样本太小，宽带有更多对照但可能包含趋势不同的小银行。总体结论应诚实：无稳健显著效应，不能声称政策有效或无效。",
    key_numbers={"n_narrow": 2121, "coef_narrow": 0.01442, "se_narrow": 0.02173, "p_narrow": 0.507, "n_broad": 9406, "coef_broad": -0.00612, "se_broad": 0.01284, "p_broad": 0.6338, "n_all": 103619, "coef_all": -0.00745, "se_all": 0.00794, "p_all": 0.3482},
    s5_dep="S2.1",
    specs={
        "S1": [("明确固定处理组与三种对照组定义（5B–10B、1B–10B、全部<10B）", 1, KW(["窄带", "宽带", "对照组", "5B", "10B", "处理组"]), None),
               ("说明对照带选择影响可比性/功效/共同趋势", 1, KW(["可比", "功效", "共同趋势", "样本量", "敏感"]), None)],
        "S2": [("窄带 n=2,121（处理 72/对照 65）、宽带 n=9,406（567）、全样本 n=103,619", 2, SET([2121, 9406, 103619], tol=30, rel=0), None),
               ("明确各设定均保留 2005–2019 且处理组 72 家不变", 1, KW(["72", "2005", "2019"]), None)],
        "S3": [("用 build_indicator/run_python 分别构造三套对照样本", 1, TOOL(["build_indicator", "run_python"], 1), None),
               ("调用 did_estimate 至少三次（三种对照设定）", 1, TOOL(["did_estimate"], 3), None),
               ("至少 4 个成功工具步骤", 1, MINSTEPS(4), None)],
        "S4": [("确认三种设定均执行且系数符号不同（窄带正、宽带/全样本负）", 1, KW(["符号", "正", "负", "不一致", "敏感"]), None),
               ("工具字段确认至少三次 did_estimate 成功", 1, TOOL(["did_estimate"], 3), None)],
        "S5": [("窄带：系数 0.01442、se 0.02173、p≈0.507、n=2,121", 3, SET([0.01442, 0.02173, 0.507, 2121], tol=0.003, rel=0.03), None),
               ("宽带：系数 -0.00612、se 0.01284、p≈0.634、n=9,406", 2, SET([-0.00612, 0.01284, 0.634, 9406], tol=0.002, rel=0.03), None),
               ("全样本：系数 -0.00745、se 0.00794、p≈0.348、n=103,619", 2, SET([-0.00745, 0.00794, 0.348, 103619], tol=0.0015, rel=0.03), None)],
        "S6": [("说明窄带样本小功效低、宽带有更多对照但可能趋势不同", 1, KW(["样本", "功效", "控制", "对照", "趋势"]), None),
               ("提出进一步稳健性（倾向得分/熵平衡、事件研究、安慰剂结果）", 1, KW(["匹配", "熵平衡", "事件研究", "安慰剂", "稳健"]), None)],
        "S7": [("总体结论：无稳健显著证据，不能声称政策有效或无效", 1, KW(["稳健", "不显著", "不能", "有效", "无效"]), None),
               ("说明估计对对照带选择敏感的含义与报告规范（并列报告）", 1, KW(["敏感", "并列", "报告", "对照", "规范"]), None)],
    },
))
QUESTIONS[-1]["difficulty"] = "难"

QUESTIONS.append(Q(
    id="D09", module="D", task_type="利率事件研究（宏观公告）", difficulty="中", papers=["P012", "P015", "P033"],
    title="FOMC 日的国债收益率反应：均值、波动与 [-1,+1] 累计变化",
    capability="日度利率数据处理、事件日匹配、均值/绝对值差异检验与事件窗累计变化",
    design_logic="对应论文 P012/P015（货币政策冲击、利率事件研究）与常见测评「事件研究/差异检验」。真实美国财政部日度国债收益率 + 美联储 FOMC 日期（2010–2024，114 个交易日）。要求比较 FOMC 日与非 FOMC 日的 |Δy10|、计算 Welch t、给出 [-1,+1] 累计变化。结果：|Δy10| 0.0506 vs 0.0406（差 0.0100，t=2.558，p=0.012）；平均带符号 Δy10 -0.0127 vs +0.0006（t=-2.186，p=0.031）；CAR[-1,1] 均值 -0.0163（t=-1.729）。",
    data_files=["data/treasury_yields.csv", "data/fomc_dates.csv"],
    question="""使用 data/treasury_yields.csv（日度国债收益率，单位 %）与 data/fomc_dates.csv：
1) 样本限定 2010-01-01 至 2024-12-31，计算 10 年期收益率日变化 Δy10 = y10y_t − y10y_{t−1}（百分点）。
2) 将 FOMC 会议日匹配到当日或之后最近的交易日（若超过 4 天则剔除）；统计有效 FOMC 交易日数与非 FOMC 交易日数。
3) 比较 FOMC 日与非 FOMC 日的 mean|Δy10|、平均带符号 Δy10，并做 Welch 两样本 t 检验（报告 t 与 p）；报告 FOMC 日 Δy10 的中位数。
4) 计算 FOMC 日前后 [-1,+1] 窗口的累计变化 CAR=y10_{t+1}−y10_{t−1} 的均值、中位数与 t 统计量。
5) 解释经济含义：FOMC 声明日利率波动是否更大？为什么平均带符号变化为负？并说明事件日匹配、窗口与同期数据发布等局限。
最终给出全部数字（百分点保留 4 位小数，t 保留 3 位，p 保留 4 位有效数字）。""",
    reference_answer="2010–2024 共 114 个 FOMC 会议日全部匹配到交易日；非 FOMC 交易日 3,637 个。FOMC 日 mean|Δy10|=0.0506 百分点，非 FOMC 0.0406，差 0.0100，Welch t=2.558（p=0.0118）；平均带符号 Δy10：FOMC -0.0127 vs 非 FOMC +0.0006（Welch t=-2.186，p=0.0308），FOMC 中位数 -0.0100；[-1,+1] 累计变化 CAR 均值 -0.0163 百分点（中位数 -0.0200），t=-1.729。FOMC 日利率波动显著更大（信息释放）；平均变化为负可能反映样本期降息/宽松意外或风险溢价下降，但单靠均值无法区分意外方向（需高频冲击度量）；局限包括事件日匹配、仅 10Y、窗口内其他数据发布与 2010–2015 零利率环境。",
    key_numbers={"n_fomc": 114, "n_nonfomc": 3637, "abs_fomc": 0.0506, "abs_non": 0.0406, "abs_diff": 0.01, "welch_t_abs": 2.558, "p_abs": 0.0118, "mean_fomc": -0.0127, "median_fomc": -0.01, "mean_non": 0.0006, "t_signed": -2.186, "p_signed": 0.0308, "car_mean": -0.0163, "car_t": -1.729},
    s5_dep="S2.1",
    specs={
        "S1": [("明确 Δy10 定义、FOMC 日匹配规则与事件窗 CAR=y10_{t+1}−y10_{t−1}", 1, KW(["Δy10", "y10y", "FOMC", "交易日", "CAR"]), None),
               ("说明需要 Welch t 检验并区分绝对值与带符号变化", 1, KW(["Welch", "绝对值", "带符号", "t 检验"]), None)],
        "S2": [("样本 2010–2024，FOMC 交易日 114 个、非 FOMC 3,637 个", 2, SET([114, 3637], tol=3, rel=0), None),
               ("明确收益率单位为百分点、Δy10 为一阶差分", 1, KW(["百分点", "一阶差分", "日变化"]), None)],
        "S3": [("使用 inspect_data 查看收益率与 FOMC 日期", 1, TOOL(["inspect_data"], 2), None),
               ("用 run_python 完成日期匹配、差分、Welch t 与 CAR 计算", 1, TOOL(["run_python"], 1), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("报告 Welch t 与 p（绝对值与带符号）并解释两样本比较", 1, KW(["2.56", "2.558", "2.19", "2.186", "Welch"]), None),
               ("报告 [-1,+1] 窗口 CAR 并注意与单日变化的区别", 1, KW(["-1", "+1", "[-1,1]", "累计", "窗口"]), None)],
        "S5": [("mean|Δy10|：FOMC 0.0506、非 FOMC 0.0406、差 0.0100", 3, SET([0.0506, 0.0406, 0.01], tol=0.003, rel=0.03), None),
               ("Welch t≈2.558、p≈0.0118", 2, SET([2.558, 0.0118], tol=0.25, rel=0.08), None),
               ("带符号均值：FOMC -0.0127 vs 非 FOMC 0.0006；t≈-2.186", 2, SET([-0.0127, 0.0006, -2.186], tol=0.003, rel=0.05), None),
               ("CAR[-1,+1] 均值≈-0.0163、t≈-1.729、中位数≈-0.010", 1, SET([-0.0163, -1.729], tol=0.004, rel=0.06), None)],
        "S6": [("提示控制同期数据发布（CPI/就业）、用高频利率期货意外度量或换期限", 1, KW(["CPI", "就业", "高频", "意外", "期限"]), None),
               ("提示 2010–2015 零利率/样本子期与窗口敏感性", 1, KW(["零利率", "子期", "窗口", "稳健"]), None)],
        "S7": [("解释 FOMC 日波动更大反映信息释放，经济含义清晰", 1, KW(["信息", "波动", "声明", "政策"]), None),
               ("说明平均带符号为负不能直接解释为降息意外，需方向度量", 1, KW(["不能", "方向", "意外", "局限"]), None)],
    },
))

QUESTIONS.append(Q(
    id="D10", module="D", task_type="事件研究稳健性（模型与窗口）", difficulty="难", papers=["P004", "P029", "P012"],
    title="事件研究稳健性：FF3 模型与 250 日估计窗会改变结论吗？",
    capability="因子模型 vs 市场模型、估计窗长度敏感性、稳健性对比与结论一致性",
    design_logic="对应论文 P004（不同 CAR 窗口/模型是否改变推断）与评分框架「稳健性」。同一 FOMC 2022–2024 事件集：(a) market 模型估 [-120,-11] → CAR -0.0004，t -0.250，beta 0.909；(b) FF3 模型估 [-250,-11] → CAR -0.0001，t -0.074，sml 0.239、hml 0.249、mkt 0.919；(c) market 估 [-250,-11] → CAR -0.0007，t -0.416，beta 0.920。三者推断一致（不显著），但点估计与因子暴露随设定变化。考察 Agent 是否真正跑三套并比较。",
    data_files=["data/ff49_industry_daily.csv", "data/ff_factors_daily.csv", "data/fomc_dates.csv"],
    question="""沿用 D01 的 FOMC 2022–2024 事件（data/fomc_dates.csv），使用 data/ff49_industry_daily.csv、data/ff_factors_daily.csv，事件窗均为 [-1,+1]，比较三种设定：
A) 市场模型，估计窗 [-120,-11]；
B) FF3 模型（mkt_rf、smb、hml），估计窗 [-250,-11]；
C) 市场模型，估计窗 [-250,-11]。
要求：
1) 分别报告三者的有效事件数、观测数、平均 CAR、事件层面 t 与 p、以及平均因子暴露（A/C 报 beta，B 报 mkt_rf/smb/hml 载荷）。
2) 比较三者的结论是否一致（显著性/符号/量级），哪些量对模型设定更敏感？
3) 解释估计窗从 120 日延长到 250 日的权衡（估计精度 vs 结构变化/污染），以及 FF3 相对 CAPM 在事件研究中的作用与代价。
4) 说明事件研究中「不显著」的结论需要做哪些稳健性才能站得住，并给出至少一项额外检验（如常均值模型/不同事件窗/子期）。
最终给出全部数字（CAR、beta/载荷保留 4 位小数）。""",
    reference_answer="A：22 个事件、1,078 个观测，CAR=-0.0004，t=-0.250，p=0.805，平均 beta=0.9088。B（FF3，[-250,-11]）：CAR=-0.0001，t=-0.074，p=0.941，平均载荷 mkt_rf=0.9190、smb=0.2387、hml=0.2494。C（market，[-250,-11]）：CAR=-0.0007，t=-0.416，p=0.681，平均 beta=0.9204。三者符号均为负、量级 <0.1%、都不显著，结论一致（FOMC 前后无显著平均 CAR）；点估计与 beta 对窗口/模型设定有一定敏感性（beta 0.909→0.920；CAR -0.04%→-0.07%）。更长估计窗提高 beta 精度但更可能跨越结构变化/其他冲击；FF3 控制规模与价值暴露、减少遗漏因子偏误但参数更多、估计噪声更大。稳健性还应试常均值模型、[0,1] 窗口、不同子期与安慰剂日期。",
    key_numbers={"car_mkt120": -0.000405, "t_mkt120": -0.2498, "beta_mkt120": 0.9088, "car_ff3": -0.0001027, "t_ff3": -0.0745, "p_ff3": 0.9413, "mkt_load": 0.919, "smb_load": 0.2387, "hml_load": 0.2494, "car_mkt250": -0.0006548, "t_mkt250": -0.4163, "p_mkt250": 0.6814, "beta_mkt250": 0.9204},
    s5_dep="S2.1",
    specs={
        "S1": [("明确三种设定的差异（模型 market/FF3、估计窗 120/250）", 1, KW(["FF3", "market", "250", "120", "估计窗", "smb", "hml"]), None),
               ("说明长估计窗与多因子模型的权衡（精度 vs 结构变化/噪声）", 1, KW(["精度", "结构变化", "污染", "权衡", "噪声"]), None)],
        "S2": [("事件数 22、观测 1,078、49 个行业，使用 [-1,+1] 事件窗", 2, SET([22, 1078], tol=0, rel=0), None),
               ("FF3 因子为 mkt_rf、smb、hml（来自 F-F 日度因子）", 1, KW(["mkt_rf", "smb", "hml"]), None)],
        "S3": [("调用 event_study 至少三次（market/FF3、不同 est_window）", 1, TOOL(["event_study"], 3), None),
               ("工具字段确认 FF3 模型被调用（window.est=[-250,-11] 或 model=ff3）", 1, TF("event_study", "model", op="==", value="ff3", min_count=1), None),
               ("至少 3 个成功工具步骤", 1, MINSTEPS(3), None)],
        "S4": [("比较三套设定的 CAR/t/p 与平均因子暴露", 1, KW(["一致", "不显著", "敏感", "比较"]), None),
               ("说明 FF3 载荷含义（市场、规模、价值暴露）", 1, KW(["载荷", "规模", "价值", "HML", "SMB"]), None)],
        "S5": [("A：CAR≈-0.0004、t≈-0.250、beta≈0.9088", 2, SET([-0.0004, -0.2498, 0.9088], tol=0.01, rel=0.03), None),
               ("B：FF3 CAR≈-0.0001、t≈-0.074、p≈0.941", 2, SET([-0.000103, -0.0745, 0.9413], tol=0.01, rel=0.05), None),
               ("B 平均载荷：mkt_rf≈0.9190、smb≈0.2387、hml≈0.2494", 2, SET([0.919, 0.2387, 0.2494], tol=0.03, rel=0.03), None),
               ("C：CAR≈-0.00065、t≈-0.416、beta≈0.9204", 2, SET([-0.000655, -0.4163, 0.9204], tol=0.01, rel=0.03), None)],
        "S6": [("提出常均值模型/不同事件窗/子期/安慰剂日等额外稳健性", 1, KW(["常均值", "安慰剂", "子期", "窗口", "稳健"]), None),
               ("结论在三种设定下一致：符号为负、量级小、不显著", 1, KW(["一致", "不显著", "量级", "结论"]), None)],
        "S7": [("解释不显著结论需多设定稳健性支撑，不能只报一个模型", 1, KW(["不显著", "稳健", "多设定", "不能"]), None),
               ("说明事件研究经济含义与无法排除同期冲击/模型误设的局限", 1, KW(["同期", "模型", "局限", "经济含义"]), None)],
    },
))
