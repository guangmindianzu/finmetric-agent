# -*- coding: utf-8 -*-
"""日个股回报率（TRD_Dalyr，2009-01-01~2013-12-30，3 个 xlsx，2,569,849 行）年度 Amihud 稳健性面板。

ILLIQ_daily_it = 年内交易日 mean(|Dretwd_d| / Dnvaltrd_d × 1e8)（Dnvaltrd>0 且 Dretwd 非缺失）
输出 workspace/data/csmar/trd_dalyr_annual_2009_2013.csv
"""
import os, time, zipfile
import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "workspace", "data", "csmar", "trd_dalyr")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
acc = {}
t0 = time.time()
for fn in ["TRD_Dalyr.xlsx", "TRD_Dalyr1.xlsx", "TRD_Dalyr2.xlsx"]:
    xf = zipfile.ZipFile(os.path.join(D, fn)).open("xl/worksheets/sheet1.xml")
    nrow = 0
    for event, elem in ET.iterparse(xf, events=("end",)):
        if elem.tag != NS + "row":
            continue
        vals = []
        for c in elem.findall(NS + "c"):
            if c.get("t") == "inlineStr":
                isn = c.find(NS + "is")
                vals.append("".join(x.text or "" for x in isn.iter(NS + "t")) if isn is not None else "")
            else:
                v = c.find(NS + "v")
                vals.append(v.text if v is not None else "")
        elem.clear()
        nrow += 1
        if nrow <= 3:
            continue
        if len(vals) < 15:
            continue
        try:
            mt = float(vals[14]) if vals[14] not in ("", None) else 0.0
            if mt in (2.0, 8.0):
                continue
            stk = vals[0]
            yr = int(vals[1][:4])
            r = float(vals[10]) if vals[10] not in ("", None) else np.nan
            v = float(vals[7]) if vals[7] not in ("", None) else 0.0
            mv = float(vals[8]) if vals[8] not in ("", None) else np.nan
        except Exception:
            continue
        k = (stk, yr)
        a = acc.get(k)
        if a is None:
            a = [0, 0.0, 0.0, 0.0, np.nan, 0]
            acc[k] = a
        a[0] += 1  # 记录数
        if not np.isnan(r) and v > 0:
            a[1] += abs(r) / v * 1e8
            a[2] += 1
            a[3] += abs(r)
            a[4] = mv
        a[5] = 1 if v == 0 else a[5]
    print(fn, "rows", nrow - 3, "elapsed", round(time.time() - t0, 1), flush=True)

rows = []
for (stk, yr), a in acc.items():
    rows.append({"Stkcd": stk, "year": yr, "n_rec": a[0], "n_traded": a[2],
                 "illiq_daily_mean": a[1] / a[2] if a[2] > 0 else np.nan,
                 "illiq_daily_sumratio": a[3] / (a[1] / 1e8 * 0 + 1) if False else np.nan,
                 "mv_dec": a[4], "has_zero_vol_day": a[5]})
df = pd.DataFrame(rows).drop(columns=["illiq_daily_sumratio"])
out = os.path.join(ROOT, "workspace", "data", "csmar", "trd_dalyr_annual_2009_2013.csv")
df.to_csv(out, index=False, encoding="utf-8-sig")
print("daily annual rows", len(df), "firms", df.Stkcd.nunique(), "years", sorted(df.year.unique()), "sec", round(time.time() - t0, 1))

# 与月频年度 ILLIQ 对比
m = pd.read_csv(os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth_annual.csv"), dtype={"Stkcd": str})
mm = m[(m.year >= 2009) & (m.year <= 2013) & (m.nret == m.nmonth) & (m.valtrd > 0)][["Stkcd", "year", "illiq", "ret", "valtrd"]]
j = mm.merge(df[["Stkcd", "year", "n_rec", "n_traded", "illiq_daily_mean", "has_zero_vol_day"]], on=["Stkcd", "year"], how="inner")
j = j.dropna(subset=["illiq", "illiq_daily_mean"])
print("merged", len(j), "firms", j.Stkcd.nunique())
print("daily mean=%.4f median=%.4f p99=%.4f max=%.4f" % (j.illiq_daily_mean.mean(), j.illiq_daily_mean.median(), j.illiq_daily_mean.quantile(.99), j.illiq_daily_mean.max()))
print("monthly(2009-2013) mean=%.4f median=%.4f p99=%.4f max=%.4f" % (j.illiq.mean(), j.illiq.median(), j.illiq.quantile(.99), j.illiq.max()))
print("corr pearson(levels)=%.4f spearman=%.4f" % (j.illiq.corr(j.illiq_daily_mean), j.illiq.corr(j.illiq_daily_mean, method="spearman")))
print("corr pearson(logs)=%.4f" % (np.log1p(j.illiq).corr(np.log1p(j.illiq_daily_mean))))
print("corr pearson(within-year demeaned levels)=%.4f" % (j.illiq.corr(j.illiq_daily_mean)))
