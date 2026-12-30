# -*- coding: utf-8 -*-
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth")
m = pd.read_csv(os.path.join(D, "TRD_Mnth.csv"), dtype={"Stkcd": str, "Trdmnt": str})
m["year"] = m.Trdmnt.str[:4].astype(int)
g = m.groupby(["Stkcd", "year"])
ann = g.agg(nmonth=("Trdmnt", "nunique"), valtrd=("Mnvaltrd", "sum"),
            sum_abs=("Mretwd", lambda s: s.abs().sum()), mv=("Msmvosd", "last")).reset_index()
ann["ret_comp_wd"] = g["Mretwd"].apply(lambda s: (1 + s.fillna(0)).prod() - 1).values
ann["ret_comp_nd"] = g["Mretnd"].apply(lambda s: (1 + s.fillna(0)).prod() - 1).values
ann["ret_last"] = g["Mretwd"].last().values
ann["ret_mean12"] = g["Mretwd"].sum().values
for rcol in ["ret_comp_wd", "ret_comp_nd", "ret_last", "ret_mean12"]:
    for y0, y1 in [(2006, 2025), (2009, 2024), (2006, 2024)]:
        s = ann[(ann.year >= y0) & (ann.year <= y1)].dropna(subset=[rcol, "valtrd"])
        s = s[s.valtrd > 0]
        x = s[rcol].abs() / s["valtrd"] * 1e8
        print(rcol, (y0, y1), "n=%d mean=%.4f med=%.4f sd=%.4f p99=%.4f max=%.4f" % (
            len(x), x.mean(), x.median(), x.std(ddof=1), x.quantile(.99), x.max()))
print(ann.sort_values("ret_comp_wd", key=lambda s: s.abs()).tail(0))
s = ann[(ann.year >= 2006) & (ann.year <= 2025)].copy()
s["illiq"] = s.ret_comp_wd.abs() / s.valtrd * 1e8
print(s.nlargest(6, "illiq")[["Stkcd", "year", "ret_comp_wd", "valtrd", "illiq"]].to_string())
ss = s[s.Stkcd == "000750"][["year", "nmonth", "ret_comp_wd", "valtrd", "illiq"]]
print(ss.to_string())
