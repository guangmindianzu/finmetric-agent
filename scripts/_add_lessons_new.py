# -*- coding: utf-8 -*-
"""把本轮 23 题复算与 N01–N14 新题暴露的经验写入 lessons.jsonl。"""
import json
import os
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.path.join(ROOT, "agent", "lessons.jsonl")
existing = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
max_id = max(int(x["id"][1:]) for x in existing if str(x.get("id", "")).startswith("L"))

new = [
    ("事件研究完整估计窗", ["事件研究", "估计窗", "min_est_obs", "FOMC", "事件层面", "CAR"],
     "事件研究题若要求估计窗 [-120,-11] 的完整 110 个交易日，调用 event_study 必须显式设 min_est_obs=110（或按窗口长度），否则默认 30 会让早期事件以不完整窗口进入样本：本题会从 195 请求/192 可用/9,408 观测（跳过 3 个事件）错成 194 可用/9,506 观测，锚点与两种 t 全部偏离。"),
    ("坏控制/处理后变量", ["坏控制", "控制变量", "处理后", "同期", "中介", "过度控制", "C05"],
     "结果同期/处理后变量（如 fee_share_2023）不能作为控制变量放进主回归：它可能是处理的中介或结果本身，会产生过度控制/碰撞偏误并改变处理系数（当前 FDIC 数据 treat 0.0875→0.0866，旧版曾反转到 -0.0563）。正确做法是主回归只控处理前协变量，把该变量作为独立结果/机制变量单独建模，并明确回归 A 仍是条件相关、不能声称因果。"),
    ("标准描述统计表规范", ["描述统计", "偏度", "峰度", "ddof", "标准表", "N01"],
     "标准描述统计表必须同时报告 N、均值、样本标准差(ddof=1)、min、P25、中位数、P75、max、偏度、峰度（kurtosis 用 pandas.kurt 的超额峰度并注明），按题面保留 4 位小数；并写明年份范围、公司数、观测数与缩尾口径，均值≫中位数要解读为右偏。"),
    ("双样本对照与 SMD", ["双样本", "对照", "Welch", "SMD", "均值差", "不显著", "N02"],
     "双样本对照题一次报两组 n/均值/中位数/标准差、均值差、Welch t 与 p、SMD（均值差/合并标准差）；p>0.05 只能说没有证据拒绝两组均值相同，不能说两组相同，SMD 用于判断经济量级；均值-中位数背离说明右偏或厚尾。"),
    ("FE 与 RE 符号反转", ["FE", "RE", "Hausman", "符号反转", "组内", "组间", "N09"],
     "FE vs RE 题必须同时跑 panel_model(model=fe) 与 model=re，并用 F（混合 vs FE）、BP-LM（混合 vs RE）、Hausman（FE vs RE）三检验串联选择模型；若系数符号反转，要解释 FE 识别公司内变异、RE 混入组间变异且 μ_i 与解释变量相关导致不一致；年度层面变量会被年份 FE 吸收。"),
    ("样本外预测防前视", ["样本外", "前视", "机器学习", "OOS", "expanding", "N07"],
     "全样本 OLS 的 in-sample R² 是前视拟合，不能当作预测能力：必须用 expanding/rolling 窗口严格样本外（用 oos_forecast_eval），报 OOS R²（0 基准与均值基准）；若 OOS R²≤0 或远低于全样本 R²，明确写「无样本外预测力、存在前视/过拟合风险」并列出防前视措施（特征滞后、训练早于测试、purged/embargo CV）。"),
    ("真实盈余管理 REM", ["真实盈余管理", "REM", "Roychowdhury", "abCFO", "abPROD", "abDISX", "N13"],
     "真实盈余管理必须用 Roychowdhury 三模型分年度（最好行业×年度）估计残差：abCFO（负=销售操控）、abPROD（正=过度生产）、abDISX（负=削减酌量费用），综合 REM=abPROD−abCFO−abDISX；不要用应计 DA 工具代替，并说明 REM 改变真实现金流而 DA 只是会计选择、REM 成本更高更隐蔽、模型 R² 低/行业异质等局限。"),
    ("CSMAR 库表变量定位", ["CSMAR", "字段", "库表", "换手率", "研发投入", "实际控制人", "N04"],
     "CSMAR 自然语言找变量必须给出「系列-表-字段代码/名称+数据频率+至少一个口径陷阱」：研发投入区分费用化研发费用（B001216000）与资本化开发支出；月换手率区分流通股本口径与总股本口径且停牌缺失；实际控制人≠控股股东且变更有生效时点；经营现金流用直接法合并报表 C001000000；日收益用考虑现金红利再投资的 Dretwd 并注意停牌与复权。"),
    ("水平回归口径与 HAC", ["HAC", "HC1", "Newey", "水平回归", "ADF", "KPSS", "F04"],
     "时间序列水平回归要严格按题面口径报告（F04：全样本 n=300、HC1 下 0.6178、t=33.11、R²=0.7025；差分 n=299、0.8093、t=16.18、R²=0.5835；HAC 下 t≈11–14 仅作稳健性补充），不要擅自改成对齐样本+HAC 并把锚点换成另一套。ADF 与 KPSS 同时拒绝要解释为低功效/结构变化/边界并保守按 I(1)。"),
    ("地图可视化合规", ["地图", "choropleth", "可视化", "gdp_pc", "N03"],
     "地图描述统计题：右偏/跨数量级变量取 log 后上色；缺失值填灰并单列「无数据」图例；给出可复现 geopandas/plotly 代码；使用标准世界底图并正确标注中国台湾、中国香港、中国澳门为中国领土；报告有值国家数、缺失率与最高/最低地区。"),
    ("合成控制与安慰剂", ["合成控制", "SCM", "安慰剂", "RMSPE", "N12"],
     "合成控制要报告捐赠池、权重（非负且和为 1，列出主要权重国/县）、pre-fit（pre RMSPE/R²）、post gap；推断靠空间安慰剂（对每个捐赠池单位做 SCM，比较 post/pre RMSPE 比与排名）与时间安慰剂（提前处理时点应无效应）；不要忽略同期共同冲击（如 COVID）对 post gap 的污染。"),
    ("高维固定效应与控制变量", ["高维", "交互固定效应", "坏控制", "控制变量", "N10"],
     "高维交互 FE（银行×时间、行业×时间）会吸收对应层面的所有时变冲击：银行层面时不变变量被银行 FE 吸收、行业层面时变变量被行业×时间 FE 吸收；结果同期变量（如违约率）是坏控制；控制变量只选处理前、外生、非中介变量，并注意自由度与聚类层级。"),
    ("应计异象检验", ["应计异象", "Fama-MacBeth", "组合排序", "Newey-West", "N14"],
     "应计异象题：按年度分组组合（高/低应计）比较未来收益；Fama-MacBeth 年度横截面回归未来收益对应计+规模+BM+动量并用 Newey-West 调整序列相关；预期应计系数为负（应计持续性低、市场误判/盈余管理被识破）；若缺乏股票收益数据，明确说明并可用下一年 ROA 等会计业绩做替代检验，不能编造收益结果。"),
]

ts = datetime.now().astimezone().isoformat(timespec="seconds")
with open(path, "a", encoding="utf-8") as f:
    for i, (topic, kws, lesson) in enumerate(new, start=1):
        rec = {"id": f"L{max_id + i}", "topic": topic, "keywords": kws, "lesson": lesson,
               "confidence": 0.9, "source_run": "manual23_audit_20261223", "created_at": ts, "times_seen": 1}
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
print("appended", len(new), "lessons; total", len(existing) + len(new))
