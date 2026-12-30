# -*- coding: utf-8 -*-
"""生成《CSMAR 初始数据包下载清单》Word/Markdown。"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ROWS = [
    ("P0", "公司研究系列 → 财务报表", "资产负债表、利润表、现金流量表（直接法/间接法）", "Stkcd、Accper（会计期间）、Typrep（报表类型，选合并报表 A）、Fina_Sign、报表类型；资产总计、负债合计、所有者权益、营业收入、净利润、经营活动现金流净额、应收账款净额、固定资产净额、流动资产/流动负债合计", "2009-12-31 至 2024-12-31（全 A 股，含已退市公司；保留原始未缩尾值）", "修正 Jones 应计、ROA/杠杆/现金/成长、面板 FE、动态面板、PSM 协变量"),
    ("P0", "公司研究系列 → 上市公司基本信息", "公司基本信息 / 公司简介", "Stkcd、公司名称、上市日期、退市日期、证券状态、证监会 2012 行业代码/申万行业、注册地址、办公地址、所属省份/城市、成立日期、产权性质、是否 ST/*ST", "全历史；至少覆盖 2005–2024 上市公司（务必含已退市/ST）", "行业中性化、样本筛选（剔金融/公用事业）、地区政策合并、幸存者偏差检查"),
    ("P0", "股票市场系列 → 股票市场交易", "日个股回报率（TRD_Dalyr）、月个股回报率（TRD_Mnth）", "Stkcd、Trddt/Trdmnt、考虑现金红利再投资的日/月收益率、收盘价、总市值、流通市值、流通股数、换手率、交易状态", "2010-01-01 至 2024-12-31（日度）；2000–2024（月度，用于滚动 beta）", "事件研究 CAR、因子回归、滚动 Beta、Fama-MacBeth、GARCH"),
    ("P0", "股票市场系列 → 股票市场交易/指数与因子", "综合市场回报率、无风险利率、中国股票市场三因子/五因子（或可自行用日/月收益构造）", "交易日期、市场回报率（流通市值加权/等权）、无风险利率（一年期定存/国债）；MKT、SMB、HML、RMW、CMA、UMD", "日度/月度 2000–2024", "CAPM/FF3/FF5 因子回归、异常收益 AR、日历效应"),
    ("P0", "股票市场系列 → 交易日历 / 停复牌", "交易日历、停复牌信息", "日期、是否交易日；停牌起止日期、停牌原因、复牌日期", "2005–2024", "事件日对齐、窗口构造、停牌样本筛选"),
    ("P0", "债券研究系列 / 宏观系列", "国债收益率曲线（或中债国债到期收益率）、货币市场利率", "日期、1Y、2Y、3Y、10Y、30Y 到期收益率；Shibor 隔夜/1周/3月、LPR、质押回购利率", "2005-01 至 2024-12（日/月）", "单位根/协整/ECM、期限利差、GARCH、VAR/Granger"),
    ("P0", "宏观研究系列 → 中国宏观经济", "月度宏观、季度/年度 GDP", "月份/季度；GDP 同比、工业增加值同比、CPI、PPI、M2 同比、社融存量同比、进出口总额、人民币汇率、固定资产投资、社会消费品零售总额、财政收支、商品房销售", "2005–2024", "VAR、GARCH、宏观控制变量、事件研究对照"),
    ("P1", "公司研究系列 → 财务指标 / 审计", "财务指标分析、审计意见、审计费用", "Stkcd、年度；ROA（总资产净利润率）、ROE、资产负债率、营业收入增长率、总资产周转率、是否四大审计、审计意见类型、审计师名称、审计费用、年报披露日期", "2009–2024", "财务特征控制、审计质量/盈余管理、年报事件日"),
    ("P1", "公司研究系列 → 公司治理", "治理结构、股权结构、股权集中度、实际控制人", "Stkcd、年度；董事会规模、独立董事比例、两职合一、第一大股东持股比例、前五大股东持股、股权制衡度、机构投资者持股比例（基金/QFII/保险）、国有/民营、是否 QFII、管理层持股", "2009–2024", "PSM 匹配协变量、治理控制变量、工具变量/同行业均值"),
    ("P1", "公司研究系列 → 分析师预测", "分析师盈利预测、分析师排名/跟踪", "Stkcd、年度/预测年度；分析师覆盖人数、EPS 预测均值/中位数/标准差、预测调整、分析师所在机构", "2009–2024", "信息环境、PSM 协变量、IV（分析师覆盖同群均值）、异质预期"),
    ("P1", "银行研究系列", "商业银行财务数据、银行基本信息、银行分机构/分支机构", "银行名称/代码、年度；总资产、总负债、资本充足率、核心一级资本充足率、不良贷款率、拨备覆盖率、净息差、净利润、ROA、ROE、手续费及佣金净收入、贷款损失准备、机构类型（国有/股份/城商/农商）、注册地城市", "2007–2024", "中国版 Durbin/银行 DID、RDD（资产门槛）、PSM、面板 FE、动态面板"),
    ("P1", "债券 / 上市公司公告", "上市公司重大事项、财务管理/违规处罚、分红送配、增发配股、业绩预告", "Stkcd、公告日期、事项类型（违规处罚、问询函、业绩预告、分红预案、并购重组、增发、回购、股权激励）、金额、事件结果", "2010–2024", "事件研究（单事件/多公司事件日）、DID 处理定义、安慰剂事件"),
    ("P1", "股票市场系列 → 并购重组", "并购重组事件库", "并购方/标的、首次公告日、完成日、交易金额、支付方式、是否重大资产重组、是否关联交易", "2010–2024", "并购事件研究、PSM-DID、事件窗口 CAR"),
    ("P2", "区域经济系列 → 省级/城市宏观", "省级、地级市年度经济与社会指标", "省份/城市代码、年度；GDP、人均 GDP、常住人口、财政一般预算收入/支出、固定资产投资、社会消费品零售总额、进出口、贷款余额、存款余额、产业结构、城镇化率", "2005–2024", "城市/省份政策 DID（低碳城市、宽带中国、绿色金融等）、合成控制、区域控制变量"),
    ("P2", "公司研究系列 → 注册地/办公 IP 关联", "上市公司注册地经纬度、所属园区", "Stkcd、注册地址、注册城市、区县、经纬度、是否高新区/开发区", "最新与历史变更", "RDD/地理边界、政策暴露匹配、空间权重"),
    ("P2", "基金/机构研究系列", "基金持仓、机构调研、投资者调研", "基金代码、股票代码、报告期、持股数量/比例；调研日期、调研机构数", "2010–2024", "机构持股 IV、基金流量、事件研究"),
]

NOTES = [
    "下载范围：优先下载**沪深北 A 股全部上市公司**（不要只选沪深300/中证500），务必勾选**包含已退市、ST/*ST 公司**，避免幸存者偏差；时间至少从 2009-12-31 开始（这样 2010 年起可计算滞后项与年度差分），能下载 2005 起更好。",
    "报表类型：财务三表选**合并报表**（Typrep=A 或 CSMAR 对应合并口径）；保留原始字段（资产总计、负债合计等），不要只下 CSMAR 已算好的比率；同时保留原始未缩尾数据，缩尾由 Agent 在年度内完成。",
    "键与频率：每个表至少保留证券代码（Stkcd）+ 日期/年度（Accper/Trddt/Trdmnt）；公告类事件表必须有公告日期与事件类型；银行表保留银行名称/代码 + 年度。",
    "导出格式：CSV（UTF-8 或 GBK 均可，Agent 读取时会自动尝试编码）或 Excel；建议一个主题一个文件，例如 fin_bs.csv、fin_is.csv、fin_cf.csv、stock_daily.csv、stock_monthly.csv、firm_info.csv、governance.csv、audit.csv、analyst.csv、bank_fin.csv、macro_monthly.csv、bond_yield.csv、region_city.csv、events.csv。",
    "一并下载字段说明书（CSMAR 的 Codebook/字段说明）或把字段中文名保留在表头第二行/单独 txt，便于审计口径；若只能导英文表头，请保留原始变量名。",
    "最小可用包（P0 六组）：财务三表 + 上市公司基本信息 + 日/月个股收益与市场因子/无风险利率 + 交易日历/停复牌 + 国债收益率/Shibor + 月度宏观。只下这些就能覆盖 Agent 绝大多数面板/应计/DID/事件/时间序列题。",
    "完整性优先于数量：若时间紧张，先把 P0 全部下完并核对行数/主键唯一性；P1 是 PSM/IV/银行/治理题的增强；P2 用于区域政策、合成控制、RDD 等扩展题。",
]


def main():
    md = ["# CSMAR 初始数据包下载清单", "",
          "> 用途：为金融计量 Agent 配备中国真实初始数据包。按优先级 P0 → P1 → P2 下载；P0 六组为最小可用包。", "",
          "## 下载总规范", ""]
    md += [f"{i+1}. {n}" for i, n in enumerate(NOTES)]
    md += ["", "## 数据清单", "",
           "| 优先级 | CSMAR 库/菜单 | 数据表 | 关键字段 | 时间范围 | Agent 用途 |",
           "|---|---|---|---|---|---|"]
    for r in ROWS:
        md.append("| " + " | ".join(r) + " |")
    with open(os.path.join(ROOT, "CSMAR初始数据包下载清单.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    from docx import Document
    from docx.shared import Pt
    from docx.oxml.ns import qn
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Microsoft YaHei"
    st.font.size = Pt(9.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    for s in ["Title", "Heading 1", "Heading 2"]:
        try:
            t = doc.styles[s]
            t.font.name = "Microsoft YaHei"
            t.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        except Exception:
            pass
    doc.add_heading("CSMAR 初始数据包下载清单", 0)
    doc.add_paragraph("用途：为金融计量 Agent 配备中国真实初始数据包。按优先级 P0 → P1 → P2 下载；P0 六组为最小可用包。")
    doc.add_heading("一、下载总规范", 1)
    for i, n in enumerate(NOTES):
        doc.add_paragraph(f"{i+1}. {n}", style="List Number" if False else None)
    doc.add_heading("二、数据清单", 1)
    heads = ["优先级", "CSMAR 库/菜单", "数据表", "关键字段", "时间范围", "Agent 用途"]
    tb = doc.add_table(rows=1, cols=len(heads))
    tb.style = "Table Grid"
    for i, h in enumerate(heads):
        c = tb.rows[0].cells[i]
        c.text = h
        for p in c.paragraphs:
            for run in p.runs:
                run.bold = True
                run.font.size = Pt(8.5)
    for r in ROWS:
        cells = tb.add_row().cells
        for i, val in enumerate(r):
            cells[i].text = val
            for p in cells[i].paragraphs:
                for run in p.runs:
                    run.font.size = Pt(8)
    doc.save(os.path.join(ROOT, "CSMAR初始数据包下载清单.docx"))
    for fn in ["CSMAR初始数据包下载清单.md", "CSMAR初始数据包下载清单.docx"]:
        print(fn, round(os.path.getsize(os.path.join(ROOT, fn)) / 1024, 1), "KB")


if __name__ == "__main__":
    main()
