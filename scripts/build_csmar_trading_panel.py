# -*- coding: utf-8 -*-
"""由 CSMAR 月个股回报率 TRD_Mnth.csv 构造年度交易面板（供 N05 Amihud 与 N14 收益侧检验）。

输入：workspace/data/csmar/trd_mnth/TRD_Mnth.csv（原始月度，17 列，965,204 行，1990-12~2026-11）
输出：
  - workspace/data/csmar/trd_mnth_annual.csv
      Stkcd, year, nmonth, nret, valtrd, mnshrtrd, ret, ret_nd, mv, mvttl, mclsprc, illiq,
      mtype, ret_next, nmonth_next, nret_next
  - workspace/data/csmar/trd_mnth/health.json
口径：
  - 剔除 B 股（Markettype 2/8）；A 股含创业板/科创板/北交所（1/4/16/32/64）
  - ret = 年内各月 Mretwd 复利：(Π(1+Mretwd)-1)；nret 为年内非缺失 Mretwd 月数
  - valtrd = 年内 Mnvaltrd 之和（元）；mv/mvttl = 12 月 Msmvosd/Msmvttl（千元）
  - illiq = |ret| / valtrd × 1e8（Amihud 年度口径；与原始 N05 锚点完全一致）
  - ret_next = t+1 日历年 12 个月的复利收益（至少 1 个月；nmonth_next 记录月数）
"""
import json
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth")
m = pd.read_csv(os.path.join(D, "TRD_Mnth.csv"), dtype={"Stkcd": str, "Trdmnt": str})
m["year"] = m.Trdmnt.str[:4].astype(int)
m["month"] = m.Trdmnt.str[5:7].astype(int)
health = {
    "file": "workspace/data/csmar/trd_mnth/TRD_Mnth.csv", "rows": int(len(m)),
    "firms": int(m.Stkcd.nunique()), "months": [str(m.Trdmnt.min()), str(m.Trdmnt.max())],
    "dup_key": int(m.duplicated(["Stkcd", "Trdmnt"]).sum()),
    "missing_rate": {c: round(float(m[c].isna().mean()), 6) for c in m.columns},
    "markettype_counts": {str(int(k)): int(v) for k, v in m.Markettype.value_counts().items()},
    "units": {"Mnvaltrd": "元", "Mnshrtrd": "股", "Msmvosd": "千元", "Msmvttl": "千元",
              "Mretwd": "小数(月度, 考虑现金红利再投资)"},
}
print("health dup", health["dup_key"], "rows", health["rows"])

m = m[~m.Markettype.isin([2, 8])].copy()
m = m[(m.year >= 2005) & (m.year <= 2025)].copy()
m = m.sort_values(["Stkcd", "year", "month"])
g = m.groupby(["Stkcd", "year"], sort=False)
ann = g.agg(
    nmonth=("Trdmnt", "nunique"),
    nret=("Mretwd", "count"),
    valtrd=("Mnvaltrd", "sum"),
    mnshrtrd=("Mnshrtrd", "sum"),
    mv=("Msmvosd", "last"),
    mvttl=("Msmvttl", "last"),
    mclsprc=("Mclsprc", "last"),
    mtype=("Markettype", "last"),
).reset_index()
ann["ret"] = g["Mretwd"].apply(lambda s: float(np.prod(1 + s.fillna(0).values) - 1)).values
ann["ret_nd"] = g["Mretnd"].apply(lambda s: float(np.prod(1 + s.fillna(0).values) - 1)).values
ann["illiq"] = ann["ret"].abs() / ann["valtrd"].where(ann["valtrd"] > 0) * 1e8

shift = ann[["Stkcd", "year", "ret", "nmonth", "nret"]].copy()
shift["year"] = shift["year"] - 1
shift = shift.rename(columns={"ret": "ret_next", "nmonth": "nmonth_next", "nret": "nret_next"})
ann = ann.merge(shift, on=["Stkcd", "year"], how="left")
ann = ann[["Stkcd", "year", "nmonth", "nret", "valtrd", "mnshrtrd", "ret", "ret_nd", "mv", "mvttl",
           "mclsprc", "illiq", "mtype", "ret_next", "nmonth_next", "nret_next"]]
ann["year"] = ann["year"].astype(int)
out = os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth_annual.csv")
ann.to_csv(out, index=False, encoding="utf-8-sig")
health["annual"] = {"rows": int(len(ann)), "firms": int(ann.Stkcd.nunique()),
                    "years": [int(ann.year.min()), int(ann.year.max())]}
with open(os.path.join(D, "health.json"), "w", encoding="utf-8") as f:
    json.dump(health, f, ensure_ascii=False, indent=2)
print("annual", ann.shape, ann.year.min(), ann.year.max(), "firms", ann.Stkcd.nunique())
print(ann[(ann.year >= 2006) & (ann.year <= 2025)].describe().round(4).to_string())
print("illiq check (2006-2025, nret==nmonth):")
s = ann[(ann.year >= 2006) & (ann.year <= 2025)]
s = s[s.nret == s.nmonth]
x = s.illiq.dropna()
print("n=%d firms=%d mean=%.4f med=%.4f sd=%.4f p99=%.4f max=%.4f" % (len(x), s.Stkcd.nunique(), x.mean(), x.median(), x.std(ddof=1), x.quantile(.99), x.max()))
