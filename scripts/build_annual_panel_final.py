# -*- coding: utf-8 -*-
"""重建 A 股年度面板《年度面板_最终.csv》（2006–2025）。

数据来源（均为本机已下载的 CSMAR 原始表）：
  workspace/data/csmar/trd_mnth/TRD_Mnth.csv  《月个股回报率文件》
      Stkcd, Trdmnt, Mnshrtrd(月个股交易股数,股), Mnvaltrd(月成交额,元),
      Msmvosd(月流通市值,千元), Msmvttl(月总市值,千元), Mclsprc(月收盘价,元),
      Mretwd(考虑现金红利再投资的月个股回报率)

构造规则：
  1) 样本：2006–2025 年 A 股上市公司-年度，要求当年至少有 10 个有效交易月（nmonth>=10，
     避免 IPO/退市/长期停牌造成的部分年份失真）。
  2) ret      = 年内月度 Mretwd 复利：∏(1+Mretwd)−1
     ret_w    = ret 在**全样本**按 1%/99% 缩尾
     ret_next_w = 同一公司 ret_w 的下一年取值（within-firm lead，2025 年缺失）
  3) size     = ln(年末流通市值 Msmvosd，单位千元)；size_w = 全样本 1%/99% 缩尾
  4) turnover = 年换手率（流通股口径）= Σ_月 (Mnshrtrd / 流通股本)，
     流通股本(股) = Msmvosd(千元) / Mclsprc(元) × 1000；
     turnover_w = 全样本 1%/99% 缩尾
  5) rmrf_w   = 年度市场超额收益（年度层面，同一年所有公司取值相同）
              = Σ_i w_i·ret_i − rf_t
     其中 w_i = 上一年末流通市值（t−1 年 12 月 Msmvosd）占比（剔除上一年末市值缺失者），
     ret_i 用未缩尾的年度原始收益；rf_t 为中国人民银行 1 年期定期存款基准利率年末值。

输出：workspace/data/年度面板_最终.csv（UTF-8-SIG）
附带：workspace/data/csmar/annual_panel_final_spec.json（口径与年度市场收益/无风险利率明细）
"""
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "workspace", "data")
CS = os.path.join(DATA, "csmar")
OUT = os.path.join(DATA, "年度面板_最终.csv")

YEARS = list(range(2006, 2026))
MIN_MONTHS = 10

# 中国人民银行 1 年期定期存款基准利率（年末值，%）
RF_1Y_DEPOSIT = {
    2005: 2.25, 2006: 2.52, 2007: 4.14, 2008: 2.25, 2009: 2.25, 2010: 2.75,
    2011: 3.50, 2012: 3.00, 2013: 3.00, 2014: 2.75, 2015: 1.50, 2016: 1.50,
    2017: 1.50, 2018: 1.50, 2019: 1.50, 2020: 1.50, 2021: 1.50, 2022: 1.50,
    2023: 1.45, 2024: 1.10, 2025: 0.95,
}


def winsor(s, lo=0.01, hi=0.99):
    return s.clip(s.quantile(lo), s.quantile(hi))


def main():
    m = pd.read_csv(
        os.path.join(CS, "trd_mnth", "TRD_Mnth.csv"),
        usecols=["Stkcd", "Trdmnt", "Mnshrtrd", "Mnvaltrd", "Msmvosd", "Msmvttl",
                 "Mclsprc", "Mretwd"],
        low_memory=False,
    )
    m["Stkcd"] = m["Stkcd"].astype(str).str.strip().str.zfill(6)
    m["year"] = m["Trdmnt"].str[:4].astype(int)
    m["month"] = m["Trdmnt"].str[5:7].astype(int)
    m = m[m["year"].between(2005, 2025)].copy()
    for c in ["Mnshrtrd", "Mnvaltrd", "Msmvosd", "Msmvttl", "Mclsprc", "Mretwd"]:
        m[c] = pd.to_numeric(m[c], errors="coerce")
    m["floatshr"] = m["Msmvosd"] / m["Mclsprc"] * 1000.0  # 流通股本（股）
    m["turn_m"] = m["Mnshrtrd"] / m["floatshr"]
    m["gross"] = 1.0 + m["Mretwd"]

    g = m.groupby(["Stkcd", "year"])
    a = g.agg(
        nmonth=("Mretwd", "count"),
        gross=("gross", lambda s: s.prod(min_count=1)),
        turnover=("turn_m", "sum"),
        valtrd=("Mnvaltrd", "sum"),
        mv=("Msmvosd", "last"),
        month_last=("month", "max"),
    ).reset_index()
    a["ret"] = a["gross"] - 1.0
    a["size"] = np.log(a["mv"])

    # ---- 年度市场收益（流通市值加权，权重取上一年末流通市值）----
    dec = a[a["month_last"] == 12][["Stkcd", "year", "mv"]].copy()
    dec["w_year"] = dec["year"] + 1
    dec = dec.rename(columns={"mv": "mv_lag"})
    ann_all = a[(a["nmonth"] >= 1) & a["ret"].notna()][["Stkcd", "year", "ret"]]
    mk = ann_all.merge(dec[["Stkcd", "w_year", "mv_lag"]], left_on=["Stkcd", "year"],
                       right_on=["Stkcd", "w_year"], how="left")
    mk = mk[mk["mv_lag"].notna() & (mk["mv_lag"] > 0) & mk["ret"].notna()]
    mk["w"] = mk["mv_lag"] / mk.groupby("year")["mv_lag"].transform("sum")
    mkt = mk.groupby("year").apply(lambda d: pd.Series({
        "mkt_ret_vw": float((d["w"] * d["ret"]).sum()),
        "n_firm_mkt": int(len(d)),
    })).reset_index()
    mkt["rf"] = mkt["year"].map(lambda y: RF_1Y_DEPOSIT.get(int(y), np.nan) / 100.0)
    mkt["rmrf_w"] = mkt["mkt_ret_vw"] - mkt["rf"]
    rmrf_map = dict(zip(mkt["year"], mkt["rmrf_w"]))

    # ---- 面板样本 ----
    p = a[a["year"].between(2006, 2025) & (a["nmonth"] >= MIN_MONTHS) & a["ret"].notna()].copy()
    p = p.sort_values(["Stkcd", "year"]).reset_index(drop=True)
    p["ret_w"] = winsor(p["ret"])
    p["size_w"] = winsor(p["size"])
    p["turnover_w"] = winsor(p["turnover"])
    p["ret_next_w"] = p.groupby("Stkcd", sort=False)["ret_w"].shift(-1)
    # 仅当下一年确实为 t+1 年时才算下一期（防止跨年缺口的错位）
    nxt_year = p.groupby("Stkcd", sort=False)["year"].shift(-1)
    p.loc[nxt_year != p["year"] + 1, "ret_next_w"] = np.nan
    p["rmrf_w"] = p["year"].map(rmrf_map)
    p["Stkcd"] = p["Stkcd"].str.zfill(6)

    cols = ["Stkcd", "year", "ret_w", "ret_next_w", "size_w", "turnover_w", "rmrf_w",
            "ret", "size", "turnover", "valtrd", "mv", "nmonth"]
    out = p[cols].copy()
    out.to_csv(OUT, index=False, encoding="utf-8-sig")

    spec = {
        "file": "workspace/data/年度面板_最终.csv",
        "built_by": "scripts/build_annual_panel_final.py",
        "source": "CSMAR 月个股回报率文件 TRD_Mnth.csv（1991–2025）",
        "sample": {
            "years": "2006–2025", "filter": f"nmonth>={MIN_MONTHS}（当年至少 {MIN_MONTHS} 个有效交易月）",
            "rows": int(len(out)), "firms": int(out["Stkcd"].nunique()),
            "winsor": "ret/size/turnover 按全样本 1%/99% 缩尾（列名后缀 _w）；ret_next_w 为同公司下一年 ret_w",
        },
        "variables": {
            "ret_w": "年度个股收益率（∏(1+Mretwd)−1），全样本 1%/99% 缩尾",
            "ret_next_w": "下一期（t+1 年）ret_w，2025 年与下一年缺失者为 NaN",
            "size_w": "ln(年末流通市值，千元)，全样本 1%/99% 缩尾",
            "turnover_w": "年换手率（Σ月 成交股数/流通股本），全样本 1%/99% 缩尾",
            "rmrf_w": "年度市场超额收益 = 上一年末流通市值加权市场年收益 − 1年期定存基准利率（年末值）",
        },
        "market_by_year": mkt.assign(
            rf_pct=(mkt["rf"] * 100).round(2), mkt_ret_vw=mkt["mkt_ret_vw"].round(4),
            rmrf_w=mkt["rmrf_w"].round(4))[["year", "mkt_ret_vw", "rf_pct", "rmrf_w", "n_firm_mkt"]].to_dict("records"),
    }
    with open(os.path.join(CS, "annual_panel_final_spec.json"), "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)

    print("saved", OUT, out.shape)
    print("firms", out["Stkcd"].nunique(), "years", out["year"].min(), out["year"].max())
    print(out.groupby("year").size().to_dict())
    print("missing:", out.isna().mean().round(4).to_dict())
    print(mkt[["year", "mkt_ret_vw", "rf", "rmrf_w", "n_firm_mkt"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
