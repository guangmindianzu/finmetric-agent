# -*- coding: utf-8 -*-
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth")
m = pd.read_csv(os.path.join(D, "TRD_Mnth.csv"), dtype={"Stkcd": str, "Trdmnt": str})
m["year"] = m.Trdmnt.str[:4].astype(int)
g = m.groupby(["Stkcd", "year"])
ann = g.agg(nmonth=("Trdmnt", "nunique"), valtrd=("Mnvaltrd", "sum"), mv=("Msmvosd", "last"),
            mtype=("Markettype", "last"), sum_abs=("Mretwd", lambda s: s.abs().sum()),
            na=("Mretwd", lambda s: s.isna().sum())).reset_index()
ann["ret"] = g.apply(lambda x: (1 + x["Mretwd"].fillna(0)).prod() - 1).values
ann = ann[ann.valtrd > 0].copy()
ann["illiq"] = ann.ret.abs() / ann.valtrd * 1e8
print("firms total 2006-2025", ann[(ann.year >= 2006) & (ann.year <= 2025)].Stkcd.nunique())


def show(tag, s):
    x = s.illiq.dropna()
    print(tag, "n=%d firms=%d mean=%.4f med=%.4f sd=%.4f p99=%.4f max=%.4f" % (
        len(x), s.Stkcd.nunique(), x.mean(), x.median(), x.std(ddof=1), x.quantile(.99), x.max()))


s = ann[(ann.year >= 2006) & (ann.year <= 2025)]
show("all", s)
show("A only (mtype 1,4,16,32)", s[s.mtype.isin([1, 4, 16, 32])])
show("A only & nmonth==12", s[s.mtype.isin([1, 4, 16, 32]) & (s.nmonth == 12)])
show("A only & nmonth>=10", s[s.mtype.isin([1, 4, 16, 32]) & (s.nmonth >= 10)])
show("A only & na==0", s[s.mtype.isin([1, 4, 16, 32]) & (s.na == 0)])
show("A only & valtrd>1e7", s[s.mtype.isin([1, 4, 16, 32]) & (s.valtrd > 1e7)])
# merge with financial panel
p = pd.read_csv(os.path.join(ROOT, "workspace", "data", "csmar", "china_annual_panel.csv"), dtype={"Stkcd": str})
ann2 = ann.merge(p[["Stkcd", "year"]], on=["Stkcd", "year"], how="inner")
show("merged panel 2009-2024", ann2[(ann2.year >= 2009) & (ann2.year <= 2024)])
# clipped ret? winsorized ret by year 1/99
s2 = s.copy()
s2["ret_w"] = s2.groupby("year")["ret"].transform(lambda x: x.clip(x.quantile(.01), x.quantile(.99)))
s2["illiq_w"] = s2.ret_w.abs() / s2.valtrd * 1e8
show("all ret_w", s2.assign(illiq=s2.illiq_w))
print("yearly rows:\n", s.groupby("year").size().to_string())
