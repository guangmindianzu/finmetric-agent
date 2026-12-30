# -*- coding: utf-8 -*-
import os
import numpy as np
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
m = pd.read_csv(os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth", "TRD_Mnth.csv"), dtype={"Stkcd": str, "Trdmnt": str})
m["year"] = m.Trdmnt.str[:4].astype(int)
g = m.groupby(["Stkcd", "year"])
ann = g.agg(nmonth=("Trdmnt", "nunique"), valtrd=("Mnvaltrd", "sum"), mtype=("Markettype", "last"), na=("Mretwd", lambda s: s.isna().sum())).reset_index()
ann["ret"] = g.apply(lambda x: (1 + x["Mretwd"].fillna(0)).prod() - 1).values
ann = ann[(ann.year >= 2006) & (ann.year <= 2025) & (ann.valtrd > 0)].copy()
ann["illiq"] = ann.ret.abs() / ann.valtrd * 1e8
for tag, s in [
    ("mtype!=2,8 & na==0", ann[~ann.mtype.isin([2, 8]) & (ann.na == 0)]),
    ("mtype!=2,8 & nmonth==12", ann[~ann.mtype.isin([2, 8]) & (ann.nmonth == 12)]),
    ("mtype!=2,8", ann[~ann.mtype.isin([2, 8])]),
    ("mtype in 1,4,16,32,64 & na==0", ann[ann.mtype.isin([1, 4, 16, 32, 64]) & (ann.na == 0)]),
]:
    x = s.illiq
    print(tag, "n=%d firms=%d mean=%.4f med=%.4f sd=%.4f p99=%.4f max=%.4f" % (len(x), s.Stkcd.nunique(), x.mean(), x.median(), x.std(ddof=1), x.quantile(.99), x.max()))
print(ann[ann.mtype.isin([2, 8])].shape, ann[ann.mtype == 64].shape)
