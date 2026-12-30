# -*- coding: utf-8 -*-
"""在官方原始数据基础上构造题目直接使用的分析数据集（全部可复现），并生成论文证据卡。

派生数据集：
  sec_panel.csv             SEC XBRL 面板（有 SIC、剔除非金融/公用事业后的公司-年度，含原始比率与滞后项）
  sec_peer_iv.csv           同行业-年度同伴均值工具变量面板（核心变量按年度 1%/99% 缩尾）
  ff25_fm_panel.csv         25 规模-BM 组合的 Fama-MacBeth 面板（前期 beta + 规模/BV 代理）
  predictive_monthly.csv    月度预测回归面板（下月市场超额收益 + 滞后期限利差/VIX）
  macro_ts_monthly.csv      月度宏观-市场时间序列（国债收益率、VIX、市场收益）
  fdic_durbin_panel.csv     FDIC 银行 2005–2019 面板 + Durbin 修正案处理组（2009 年资产≥$10B）
  fdic_psm.csv              2019 银行横截面（费用收入型银行处理 + 2023 ROA 结果，PSM 用）
  fdic_psm_did.csv          2007–2013 费用收入变化（PSM-DID / 带宽 DID 用）
  sim_staggered_did.csv     校准模拟：异质性动态效应的交错 DID
  sim_weak_iv.csv           校准模拟：弱工具变量
  sim_concurrent_policy.csv 校准模拟：两项完全重合的同时政策
  paper_cards/P001.md, P037.md  论文实证证据卡（来自课程提供的论文提炼表）

运行：python scripts/build_derived_datasets.py
"""
import io
import json
import os
import sys
import zipfile

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "workspace", "data")
DER = D
os.makedirs(os.path.join(DER, "paper_cards"), exist_ok=True)
PROV = []


def log(name, df, source, notes):
    PROV.append({"file": f"data/{name}", "source": source, "rows": int(len(df)), "cols": int(df.shape[1]),
                 "columns": [str(c) for c in df.columns], "built_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
                 "notes": notes})
    print(f"[derived] {name}: {df.shape}  {notes}")


def winsor_by_year(df, col, lower=0.01, upper=0.99):
    s = df[col].astype(float)
    lo = s.groupby(df["year"]).transform(lambda x: x.quantile(lower))
    hi = s.groupby(df["year"]).transform(lambda x: x.quantile(upper))
    return s.clip(lo, hi)


# ============================================================================
def build_sec():
    ind = pd.read_csv(os.path.join(D, "sec_fundamentals_industry.csv"))
    d = ind.dropna(subset=["sic", "sic2"]).copy()
    d["sic"] = d["sic"].astype(int); d["sic2"] = d["sic2"].astype(int)
    # 剔除金融（SIC 6000-6999）与公用事业（4900-4999）
    d = d[~d["sic"].between(6000, 6999) & ~d["sic"].between(4900, 4999)].copy()
    d = d.sort_values(["cik", "year"]).reset_index(drop=True)
    g = d.groupby("cik", sort=False)
    for c in ["assets", "revenue", "receivables", "assets_current", "cash", "liabilities_current"]:
        d["lag_" + c] = g[c].shift(1)
    d["log_assets"] = np.log(d["assets"])
    d["leverage"] = d["liabilities"] / d["assets"]
    d["cash_ratio"] = d["cash"] / d["assets"]
    d["roa"] = d["net_income"] / d["assets"]
    d["sales_growth"] = (d["revenue"] - d["lag_revenue"]) / d["lag_revenue"]
    d["ta_scale"] = (d["net_income"] - d["cfo"]) / d["lag_assets"]
    d["drev_scale"] = (d["revenue"] - d["lag_revenue"]) / d["lag_assets"]
    d["drec_scale"] = (d["receivables"] - d["lag_receivables"]) / d["lag_assets"]
    d["ppe_scale"] = d["ppe"] / d["lag_assets"]
    d["inv_a"] = 1.0 / d["lag_assets"]
    d["wc_accr"] = ((d["assets_current"] - d["lag_assets_current"]) - (d["cash"] - d["lag_cash"]) -
                    (d["liabilities_current"] - d["lag_liabilities_current"])) / d["lag_assets"]
    d = d.replace([np.inf, -np.inf], np.nan)
    d = d.dropna(subset=["lag_assets", "lag_revenue", "lag_receivables", "lag_assets_current", "lag_cash",
                         "lag_liabilities_current", "sales_growth", "ta_scale", "drev_scale", "drec_scale",
                         "ppe_scale", "wc_accr"])
    d = d[d["lag_assets"] > 0].copy()
    keep = ["cik", "name", "year", "sic", "sic2", "industry", "assets", "liabilities", "equity",
            "assets_current", "liabilities_current", "cash", "receivables", "ppe", "net_income", "cfo", "revenue",
            "log_assets", "leverage", "cash_ratio", "roa", "sales_growth", "lag_assets", "lag_revenue",
            "lag_receivables", "ta_scale", "drev_scale", "drec_scale", "ppe_scale", "inv_a", "wc_accr"]
    d = d[keep].sort_values(["cik", "year"]).reset_index(drop=True)
    d.to_csv(os.path.join(DER, "sec_panel.csv"), index=False)
    log("sec_panel.csv", d, "SEC XBRL Frames + SEC sub.txt SIC（衍生）",
        "有 SIC 且剔除金融(6000-6999)/公用事业(4900-4999)的公司-年度面板；原始比率未缩尾（实证前按需年度 1%/99% 缩尾）；"
        "含滞后项构造的总应计 ta_scale、修正 Jones 变量、营运资本应计 wc_accr 等；2020–2023 可计算")

    # ---- 同伴工具变量面板 ----
    w = d.copy()
    for c in ["roa", "leverage", "cash_ratio", "sales_growth"]:
        w[c + "_w"] = winsor_by_year(w, c)
    cnt = w.groupby(["sic2", "year"])["cik"].transform("size")
    w = w[cnt >= 8].copy()
    grp = w.groupby(["sic2", "year"])
    w["ind_n"] = grp["cik"].transform("size")
    for c, short in [("leverage_w", "peer_leverage"), ("cash_ratio_w", "peer_cash")]:
        tot = grp[c].transform("sum")
        w[short] = (tot - w[c]) / (w["ind_n"] - 1)
    w = w.dropna(subset=["peer_leverage", "peer_cash", "roa_w", "leverage_w", "sales_growth_w", "log_assets"])
    out = w[["cik", "name", "year", "sic2", "industry", "roa_w", "leverage_w", "cash_ratio_w", "log_assets",
             "sales_growth_w", "peer_leverage", "peer_cash", "ind_n"]].sort_values(["cik", "year"]).reset_index(drop=True)
    out.to_csv(os.path.join(DER, "sec_peer_iv.csv"), index=False)
    log("sec_peer_iv.csv", out, "SEC XBRL Frames + SIC（衍生）",
        "行业(SIC2)×年度 内至少 8 家公司的样本；roa_w/leverage_w/cash_ratio_w/sales_growth_w 为年度 1%/99% 缩尾；"
        "peer_leverage/peer_cash 为同行业-年度其他公司的均值（leave-one-out）")


# ============================================================================
def build_ff25_fm():
    p = pd.read_csv(os.path.join(D, "ff25_size_bm_monthly.csv"))
    f = pd.read_csv(os.path.join(D, "ff_factors_monthly.csv"))
    p["date"] = pd.to_datetime(p["date"]); f["date"] = pd.to_datetime(f["date"])
    p = p[(p["date"] >= "1990-01-01") & (p["date"] <= "2024-12-31")].copy()
    f = f[(f["date"] >= "1990-01-01") & (f["date"] <= "2024-12-31")].copy()

    def parse_port(name):
        name = str(name).strip()
        if name.startswith("SMALL"):
            sz = 1
        elif name.startswith("BIG"):
            sz = 5
        else:
            sz = int(name.split()[0].replace("ME", ""))
        if "LoBM" in name:
            bm = 1
        elif "HiBM" in name:
            bm = 5
        else:
            bm = int(name.split()[1].replace("BM", ""))
        return sz, bm

    parsed = p["portfolio"].apply(parse_port)
    p["size_idx"] = [x[0] for x in parsed]
    p["bm_idx"] = [x[1] for x in parsed]
    p = p.merge(f[["date", "mkt_rf", "rf", "smb", "hml", "mom", "rmw", "cma"]], on="date", how="inner")
    p["excess"] = p["ret"] - p["rf"]
    # 前期 beta（1990-1999 CAPM，超额收益对 mkt_rf）
    pre = p[(p["date"] >= "1990-01-01") & (p["date"] <= "1999-12-31")]
    betas = {}
    for port, sub in pre.groupby("portfolio"):
        X = np.column_stack([np.ones(len(sub)), sub["mkt_rf"].values])
        b = np.linalg.lstsq(X, sub["excess"].values, rcond=None)[0]
        betas[port] = float(b[1])
    p["beta_pre"] = p["portfolio"].map(betas)
    p["log_size"] = np.log(p["size_idx"].astype(float))
    p["bm"] = p["bm_idx"].astype(float)
    fm = p[(p["date"] >= "2000-01-01") & (p["date"] <= "2024-12-31")].copy()
    keep = ["date", "portfolio", "ret", "rf", "excess", "mkt_rf", "smb", "hml", "mom", "rmw", "cma",
            "size_idx", "bm_idx", "log_size", "bm", "beta_pre"]
    fm = fm[keep].sort_values(["date", "portfolio"]).reset_index(drop=True)
    fm.to_csv(os.path.join(DER, "ff25_fm_panel.csv"), index=False)
    log("ff25_fm_panel.csv", fm, "Kenneth R. French 25 Portfolios 5x5 + F-F 月度因子（衍生）",
        "2000-01–2024-12 月度面板（25 组合 × 300 月）；beta_pre 为 1990–1999 CAPM beta；log_size=ln(规模分位 1-5)，"
        "bm=BM 分位 1-5（代理变量，来自组合命名）；excess = ret - rf（小数）")
    print("  beta_pre range:", min(betas.values()), max(betas.values()))


# ============================================================================
def build_predictive_and_macro():
    ty = pd.read_csv(os.path.join(D, "treasury_yields.csv"))
    ty["date"] = pd.to_datetime(ty["date"]); ty = ty.sort_values("date")
    ty = ty[(ty["date"] >= "2000-01-01") & (ty["date"] <= "2024-12-31")]
    vix = pd.read_csv(os.path.join(D, "vix_daily.csv"))
    vix["date"] = pd.to_datetime(vix["date"]); vix = vix.sort_values("date")
    vix = vix[(vix["date"] >= "2000-01-01") & (vix["date"] <= "2024-12-31")]
    ffm = pd.read_csv(os.path.join(D, "ff_factors_monthly.csv"))
    ffm["date"] = pd.to_datetime(ffm["date"]); ffm = ffm.sort_values("date")
    ffm = ffm[(ffm["date"] >= "2000-01-01") & (ffm["date"] <= "2024-12-31")]
    ffm["ym"] = ffm["date"].dt.to_period("M")
    ty["ym"] = ty["date"].dt.to_period("M")
    vix["ym"] = vix["date"].dt.to_period("M")
    ty_m = ty.groupby("ym").last().reset_index()
    vix_m = vix.groupby("ym").last().reset_index()
    for x_ in (ty_m, vix_m):
        x_["ym"] = pd.PeriodIndex(x_["ym"], freq="M")
    m = ffm.merge(ty_m[["ym", "y10y", "y2y", "y3m", "y30y"]], on="ym", how="left").merge(vix_m[["ym", "close"]].rename(columns={"close": "vix"}), on="ym", how="left")
    m = m.sort_values("ym").reset_index(drop=True)
    m["term_spread"] = m["y10y"] - m["y3m"]
    m["log_vix"] = np.log(m["vix"])
    m["d_y10"] = m["y10y"].diff()
    m["d_y2"] = m["y2y"].diff()
    m["d_log_vix"] = m["log_vix"].diff()
    m["mkt_excess_next"] = m["mkt_rf"].shift(-1)
    m["term_spread_lag"] = m["term_spread"].shift(1)
    m["log_vix_lag"] = m["log_vix"].shift(1)
    out = m[["ym", "mkt_rf", "rf", "mkt_excess_next", "y10y", "y2y", "y3m", "y30y", "term_spread", "vix", "log_vix",
             "d_y10", "d_y2", "d_log_vix", "term_spread_lag", "log_vix_lag"]].copy()
    out["date"] = out["ym"].dt.to_timestamp("M") + pd.offsets.MonthEnd(0)
    out = out.drop(columns=["ym"])
    out.to_csv(os.path.join(DER, "macro_ts_monthly.csv"), index=False)
    log("macro_ts_monthly.csv", out, "U.S. Treasury + CBOE VIX + F-F 因子（衍生，月度月末对齐）",
        "2000-01–2024-12 月度序列：y10y/y2y/y3m/y30y 为月末最后交易日收益率(%)；term_spread=y10y-y3m；log_vix=ln(VIX)；"
        "d_y10/d_y2 为月度一阶差分；mkt_rf/rf 为 F-F 月度因子（小数）；mkt_excess_next 为下月 mkt_rf；*_lag 为滞后一期")
    pred = out.dropna(subset=["mkt_excess_next", "term_spread_lag", "log_vix_lag"]).copy()
    pred[["date", "mkt_excess_next", "term_spread_lag", "log_vix_lag", "mkt_rf", "rf"]].to_csv(
        os.path.join(DER, "predictive_monthly.csv"), index=False)
    log("predictive_monthly.csv", pred, "同上（衍生）",
        "月度预测回归样本：date, mkt_excess_next（下月市场超额收益，小数）, term_spread_lag（上月期限利差，百分点）, log_vix_lag（上月 ln VIX）")


# ============================================================================
def build_fdic():
    fp_path = os.path.join(D, "fdic_bank_panel.csv")
    if not os.path.exists(fp_path):
        print("FDIC panel not found, skip FDIC derived")
        return
    fp = pd.read_csv(fp_path)
    fp["date"] = pd.to_datetime(fp["date"])
    fp["year"] = fp["date"].dt.year
    fp["month"] = fp["date"].dt.month
    fp["assets"] = pd.to_numeric(fp["assets"], errors="coerce")
    # 统一用 12/31 年报（年末）构造年度面板 2005–2023
    ann = fp[(fp["month"] == 12) & (fp["year"].between(2005, 2023))].copy()
    for c in ["equity", "deposits", "net_loans", "roa", "roe", "nim",
              "noninterest_income", "interest_income", "net_income", "liabilities"]:
        ann[c] = pd.to_numeric(ann[c], errors="coerce")
    ann["equity_ratio"] = ann["equity"] / ann["assets"]
    ann["loans_ratio"] = ann["net_loans"] / ann["assets"]
    ann["fee_share"] = ann["noninterest_income"] / ann["assets"]
    ann["nim_margin"] = ann["nim"] / ann["assets"]  # FDIC 的 NIM 字段实际为净利息收入（千美元），此处构造净息差比率
    ann["nonii_share_income"] = ann["noninterest_income"] / (ann["interest_income"] + ann["noninterest_income"])
    ann["log_assets"] = np.log(ann["assets"].where(ann["assets"] > 0))
    ann = ann.replace([np.inf, -np.inf], np.nan)

    # 2009 年截面作为处理分配（Durbin 修正案，2010 年生效；2010 年 10 月生效，故 post=2011 起）
    c09 = ann[ann["year"] == 2009][["cert", "assets", "equity_ratio", "loans_ratio", "roa", "log_assets", "fee_share", "state"]].copy()
    c09 = c09.rename(columns={c: c + "_2009" for c in ["assets", "equity_ratio", "loans_ratio", "roa", "log_assets", "fee_share", "state"]})
    durbin = ann.merge(c09, on="cert", how="inner")
    durbin = durbin[durbin["year"] <= 2019].copy()
    durbin["treat"] = (durbin["assets_2009"] >= 10_000_000).astype(int)
    durbin["post"] = (durbin["year"] >= 2011).astype(int)
    durbin["event_time"] = np.where(durbin["treat"] == 1, durbin["year"] - 2010, np.nan)
    keep = ["cert", "name", "state", "year", "assets", "equity", "deposits", "net_loans", "roa", "roe", "nim", "nim_margin",
            "noninterest_income", "interest_income", "net_income", "equity_ratio", "loans_ratio",
            "fee_share", "nonii_share_income", "log_assets", "assets_2009", "equity_ratio_2009", "loans_ratio_2009",
            "roa_2009", "fee_share_2009", "treat", "post", "event_time"]
    durbin = durbin[keep].sort_values(["cert", "year"]).reset_index(drop=True)
    durbin.to_csv(os.path.join(DER, "fdic_durbin_panel.csv"), index=False)
    log("fdic_durbin_panel.csv", durbin, "FDIC BankFind API（衍生）",
        "2005–2019 年末银行面板，保留 2009 年存在的银行；treat=2009 年末总资产≥$10B(10,000,000 千美元)；post=year≥2011；"
        "event_time=year-2010（仅 treat=1，对照为空）；fee_share=非利息收入/总资产；nim 为净利息收入(千美元)，nim_margin=nim/assets；金额单位为千美元")

    # ---- PSM（2019 费用收入型银行 → 2023 ROA）----
    x19 = ann[ann["year"] == 2019][["cert", "name", "state", "assets", "log_assets", "equity_ratio", "loans_ratio",
                                    "roa", "fee_share", "noninterest_income"]].copy()
    x23 = ann[ann["year"] == 2023][["cert", "roa", "fee_share", "log_assets", "equity_ratio"]].rename(
        columns={"roa": "roa_2023", "fee_share": "fee_share_2023", "log_assets": "log_assets_2023", "equity_ratio": "equity_ratio_2023"})
    psm = x19.merge(x23, on="cert", how="inner").dropna(subset=["roa", "fee_share", "log_assets", "equity_ratio", "loans_ratio", "roa_2023"])
    # 常规数据清洗：剔除极端比率与过小银行（避免 Logit 分离与离群值驱动匹配）
    psm = psm[(psm["assets"] >= 10_000) & psm["equity_ratio"].between(0.01, 1.0) & psm["loans_ratio"].between(0, 1.0) &
              psm["roa"].between(-5, 5) & psm["roa_2023"].between(-5, 5) & psm["fee_share"].between(0, 1.0)].copy()
    med = psm["fee_share"].median()
    psm["treat"] = (psm["fee_share"] > med).astype(int)
    psm_out = psm.rename(columns={"roa": "roa_2019", "fee_share": "fee_share_2019", "log_assets": "log_assets_2019",
                                  "equity_ratio": "equity_ratio_2019", "loans_ratio": "loans_ratio_2019"})
    psm_out["fee_share_median_2019"] = med
    psm_out.to_csv(os.path.join(DER, "fdic_psm.csv"), index=False)
    log("fdic_psm.csv", psm_out, "FDIC BankFind API（衍生）",
        f"2019→2023 银行横截面（同时存在于两年的银行）；treat=1 若 2019 年 fee_share>中位数（{med:.6f}）；"
        "协变量为 2019 年 log_assets_2019、equity_ratio_2019、loans_ratio_2019、roa_2019；结果 roa_2023")

    # ---- PSM-DID：2009 年窄带银行（$1B–$30B）的费用收入变化 ----
    f07 = ann[ann["year"] == 2007][["cert", "fee_share"]].rename(columns={"fee_share": "fee_share_2007"})
    f13 = ann[ann["year"] == 2013][["cert", "fee_share", "roa"]].rename(columns={"fee_share": "fee_share_2013", "roa": "roa_2013"})
    band = c09[(c09["assets_2009"] >= 1_000_000) & (c09["assets_2009"] <= 30_000_000)].merge(f07, on="cert", how="inner").merge(f13, on="cert", how="inner")
    band["treat"] = (band["assets_2009"] >= 10_000_000).astype(int)
    band["fee_change"] = band["fee_share_2013"] - band["fee_share_2007"]
    band = band.dropna(subset=["fee_share_2007", "fee_share_2013", "equity_ratio_2009", "loans_ratio_2009", "roa_2009", "log_assets_2009", "fee_change"])
    band.to_csv(os.path.join(DER, "fdic_psm_did.csv"), index=False)
    log("fdic_psm_did.csv", band, "FDIC BankFind API（衍生）",
        "2009 年总资产 $1B–$30B、且在 2007/2013 年都有数据的银行；treat=2009 资产≥$10B；"
        "fee_change = fee_share_2013 - fee_share_2007；协变量为 2009 年值；用于 PSM-DID 与带宽稳健性")

    # ---- 全部银行年度面板（2005–2023，供 C04 等使用）----
    annual_cols = ["cert", "name", "state", "year", "assets", "deposits", "equity", "net_loans", "roa", "roe",
                   "fee_share", "nim_margin", "equity_ratio", "loans_ratio", "log_assets", "noninterest_income",
                   "interest_income", "net_income"]
    ann[annual_cols].sort_values(["cert", "year"]).to_csv(os.path.join(DER, "fdic_bank_panel_annual.csv"), index=False)
    log("fdic_bank_panel_annual.csv", ann, "FDIC BankFind API（衍生）",
        "2005–2023 各年 12-31 银行年度面板（未按 2009 存在性筛选）；含比率与 log_assets；用于银行面板 FE 与模型选择题")

    # ---- 2023 年横截面 & 2023 上下半年（描述统计 / 合并题）----
    y23 = ann[ann["year"] == 2023].copy()
    cols23 = ["cert", "name", "state", "year", "assets", "deposits", "net_loans", "equity", "roa", "roe",
              "fee_share", "nim_margin", "equity_ratio", "loans_ratio", "log_assets", "noninterest_income",
              "interest_income", "net_income"]
    y23[cols23].sort_values("assets").to_csv(os.path.join(DER, "fdic_2023_cross.csv"), index=False)
    log("fdic_2023_cross.csv", y23, "FDIC BankFind API（衍生）",
        "2023-12-31 全部 FDIC 承保银行横截面；fee_share=非利息收入/总资产；nim_margin=nim/assets；equity_ratio=权益/总资产；loans_ratio=净贷款/总资产；assets 千美元")
    h1 = fp[(fp["year"] == 2023) & (fp["month"] == 6)].copy()
    for c in ["assets", "deposits", "equity", "net_loans", "roa", "roe", "noninterest_income"]:
        h1[c] = pd.to_numeric(h1[c], errors="coerce")
    h1["fee_share"] = h1["noninterest_income"] / h1["assets"]
    h1["equity_ratio"] = h1["equity"] / h1["assets"]
    h1["loans_ratio"] = h1["net_loans"] / h1["assets"]
    h2 = ann[(ann["year"] == 2023) & (ann["month"] == 12)].copy()
    for h, fn, dt in [(h1, "fdic_2023h1.csv", "2023-06-30"), (h2, "fdic_2023h2.csv", "2023-12-31")]:
        h[["cert", "name", "state", "assets", "deposits", "equity", "net_loans", "roa", "roe", "fee_share",
           "equity_ratio", "loans_ratio"]].sort_values("cert").to_csv(os.path.join(DER, fn), index=False)
        log(fn, h, "FDIC BankFind API（衍生）", f"{dt} FDIC 银行横截面（用于跨期合并与样本存活分析）")

    # ---- RDD 横截面（2009 与 2013，资产 $2B–$50B）----
    for yr in (2009, 2013):
        sub = ann[(ann["year"] == yr) & (ann["assets"] >= 2_000_000) & (ann["assets"] <= 50_000_000)].copy()
        sub["treat"] = (sub["assets"] >= 10_000_000).astype(int)
        cols = ["cert", "name", "state", "year", "assets", "fee_share", "nim_margin", "equity_ratio", "loans_ratio", "roa", "treat"]
        sub = sub[cols].sort_values("assets").reset_index(drop=True)
        fn = f"fdic_rdd_{yr}.csv"
        sub.to_csv(os.path.join(DER, fn), index=False)
        log(fn, sub, "FDIC BankFind API（衍生）",
            f"{yr} 年末总资产 $2B–$50B 的银行横截面；running=assets（千美元），cutoff=$10B=10,000,000；"
            "treat=assets≥$10B；outcome 可用 fee_share / nim_margin / equity_ratio；用于断点回归")


# ============================================================================
def build_sims():
    # 交错 DID
    rng = np.random.default_rng(202601)
    cohorts = {2013: 40, 2015: 40, 2017: 40, 0: 60}
    rows = []
    fe = {}
    u = 0
    for cohort, n in cohorts.items():
        for _ in range(n):
            u += 1
            fe[u] = rng.normal(0, 0.8)
            for t in range(2010, 2020):
                treat = 1 if cohort > 0 else 0
                post = 1 if (cohort > 0 and t >= cohort) else 0
                # 异质性动态效应：早期队列效应强且逐年增长；晚期队列效应小而平
                if cohort == 2013 and t >= 2013:
                    tau = 0.5 + 1.2 * (t - 2013)
                elif cohort == 2015 and t >= 2015:
                    tau = 0.8 + 0.3 * (t - 2015)
                elif cohort == 2017 and t >= 2017:
                    tau = 0.3
                else:
                    tau = 0.0
                y = 5 + fe[u] + 0.15 * (t - 2010) + tau + rng.normal(0, 0.5)
                rows.append({"unit_id": f"U{u:03d}", "year": t, "y": round(y, 5), "first_treat": cohort,
                             "treat": treat, "post": post,
                             "event_time": (t - cohort) if cohort > 0 else np.nan})
    sim = pd.DataFrame(rows)
    sim.to_csv(os.path.join(DER, "sim_staggered_did.csv"), index=False)
    log("sim_staggered_did.csv", sim, "校准模拟数据（固定种子）",
        "180 个单位 × 2010–2019；队列 2013(40)/2015(40)/2017(40)/从未处理(60)；"
        "真实动态效应：2013 队列 0.5+1.2*(t-2013)、2015 队列 0.8+0.3*(t-2015)、2017 队列 0.3；用于展示 TWFE 异质性处理效应偏误")

    # 弱工具变量
    rng = np.random.default_rng(202602)
    n = 600
    z = rng.normal(0, 1, n); uu = rng.normal(0, 1, n)
    x = 0.10 * z + 0.85 * uu + rng.normal(0, 0.6, n)
    y = 1.0 + 0.8 * x + 1.0 * uu + rng.normal(0, 0.5, n)
    iv = pd.DataFrame({"id": [f"I{i:03d}" for i in range(1, n + 1)], "y": y.round(5), "x": x.round(5), "z": z.round(5)})
    iv.to_csv(os.path.join(DER, "sim_weak_iv.csv"), index=False)
    log("sim_weak_iv.csv", iv, "校准模拟数据（固定种子）",
        "N=600；z 为弱工具（第一阶段系数约 0.10），x 与误差项相关；真实结构系数 0.8；用于弱工具诊断与诚实推断")

    # 同时政策（完全共线）
    rng = np.random.default_rng(202603)
    rows = []
    for i in range(1, 301):
        tr = 1 if i <= 150 else 0
        for t in range(2010, 2018):
            post = 1 if t >= 2015 else 0
            A = tr * post
            B = tr * post
            y = 10 + 2.0 * tr + 0.5 * post + 1.0 * A + 1.5 * B + rng.normal(0, 0.6)
            rows.append({"firm_id": f"F{i:03d}", "year": t, "y": round(y, 5), "treat": tr, "post": post,
                         "policy_A": A, "policy_B": B})
    sc = pd.DataFrame(rows)
    sc.to_csv(os.path.join(DER, "sim_concurrent_policy.csv"), index=False)
    log("sim_concurrent_policy.csv", sc, "校准模拟数据（固定种子）",
        "300 家公司 × 2010–2017；2015 年起同批 150 家公司同时受到政策 A（真实效应 1.0）与政策 B（真实效应 1.5）；"
        "policy_A 与 policy_B 在样本中完全相同（相关系数 1），用于识别不可分离的陷阱题")


# ============================================================================
def build_paper_cards():
    src = os.path.join(ROOT, "scripts", "papers50.json")
    if not os.path.exists(src):
        # 如临时文件不存在则跳过（论文卡也可从附件重新生成）
        print("papers50.json not found, skip paper cards")
        return
    papers = json.load(open(src, encoding="utf-8"))
    by_id = {p["序号"]: p for p in papers}
    for pid in ["P001", "P037", "P009", "P004"]:
        p = by_id[pid]
        text = f"""# 论文实证证据卡 {pid}

- **期刊/年份**：{p['期刊']} {p['年份']}
- **英文标题**：{p['英文标题']}
- **中文标题**：{p['中文标题']}
- **研究主题**：{p['研究主题']}

## 样本与数据口径
{p['样本与数据口径']}

## 核心变量构造
{p['核心变量构造']}

## 实证方法与识别策略
{p['实证方法与识别策略']}

## 描述性统计（论文报告）
{p['描述性统计']}

## 主回归结果
{p['主回归结果']}

## 稳健性与异质性
{p['稳健性与异质性']}

## 其他关键数据
{p['其他关键数据']}

## 论文原始问题与参考答案（课程提炼）
**问题**：{p['金融计量问题']}

**参考答案**：{p['参考答案']}
"""
        with open(os.path.join(DER, "paper_cards", pid + ".md"), "w", encoding="utf-8") as f:
            f.write(text)
        print("[paper card]", pid)


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    steps = [("sec", build_sec), ("ff", build_ff25_fm), ("ts", build_predictive_and_macro),
             ("fdic", build_fdic), ("sim", build_sims), ("cards", build_paper_cards)]
    for key, fn in steps:
        if only and key not in only.split(","):
            continue
        print(f"\n=== {key} ===")
        fn()
    # 写派生数据 provenance
    pv_path = os.path.join(DER, "DERIVED_PROVENANCE.json")
    old = []
    if os.path.exists(pv_path):
        try:
            old = json.load(open(pv_path, encoding="utf-8"))
        except Exception:
            old = []
    names = {p["file"] for p in PROV}
    merged = [p for p in old if p.get("file") not in names] + PROV
    json.dump(merged, open(pv_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("\n完成，派生 provenance：", pv_path)


if __name__ == "__main__":
    main()
