# -*- coding: utf-8 -*-
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth")
m = pd.read_csv(os.path.join(D, "TRD_Mnth.csv"), dtype={"Stkcd": str, "Trdmnt": str})
m["year"] = m.Trdmnt.str[:4].astype(int)
m = m[(m.year >= 2009) & (m.year <= 2024)].copy()
m["illiq_m"] = m.Mretwd.abs() / m.Mnvaltrd * 1e8
m["illiq_m"] = m["illiq_m"].replace([np.inf, -np.inf], np.nan)
print("monthly rows", len(m), "firm-years", m.groupby(["Stkcd", "year"]).ngroups)
print("monthly illiq desc:\n", m.illiq_m.describe(percentiles=[.5, .99]).to_string())

# annual aggregate: sum |ret| / sum valtrd? compound ret
g = m.groupby(["Stkcd", "year"])
ann = g.agg(nmonth=("Trdmnt", "nunique"), valtrd=("Mnvaltrd", "sum"),
            sum_abs_ret=("Mretwd", lambda s: s.abs().sum()),
            mean_illiq=("illiq_m", "mean"), med_illiq=("illiq_m", "median"),
            mv=("Msmvosd", "last"), mvttl=("Msmvttl", "last"), mret=("Mretwd", "last")).reset_index()
ann["ret_comp"] = g["Mretwd"].apply(lambda s: (1 + s.fillna(0)).prod() - 1).values
ann["illiq_sumratio"] = ann.sum_abs_ret / ann.valtrd * 1e8
ann["illiq_ret_ratio"] = ann.ret_comp.abs() / ann.valtrd * 1e8
for col in ["mean_illiq", "med_illiq", "illiq_sumratio", "illiq_ret_ratio"]:
    s = ann[col].replace([np.inf, -np.inf], np.nan).dropna()
    print(col, "n", len(s), "mean %.4f median %.4f sd %.4f p99 %.4f max %.4f" % (
        s.mean(), s.median(), s.std(ddof=1), s.quantile(.99), s.max()))
print(ann.sort_values("illiq_ret_ratio", ascending=False).head(5)[["Stkcd", "year", "ret_comp", "valtrd", "illiq_ret_ratio"]].to_string())
print(ann.head(3).to_string())
