# -*- coding: utf-8 -*-
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth")
df = pd.read_csv(os.path.join(D, "TRD_Mnth.csv"), dtype={"Stkcd": str, "Trdmnt": str}, encoding="utf-8")
print("shape", df.shape)
print(df.dtypes)
print(df.head(3).to_string())
print("Stkcd len", df.Stkcd.str.len().value_counts().to_dict(), "n firms", df.Stkcd.nunique())
print("months", df.Trdmnt.min(), df.Trdmnt.max(), "n months", df.Trdmnt.nunique())
print("dup key", df.duplicated(["Stkcd", "Trdmnt"]).sum())
print("missing:\n", df.isna().mean().round(4).to_string())
print("Markettype:", df.Markettype.value_counts().to_dict())
df["year"] = df.Trdmnt.str[:4].astype(int)
print("rows by year 2008-2025:\n", df[(df.year >= 2008) & (df.year <= 2025)].groupby("year").size().to_string())
s = df[(df.Stkcd == "000001") & (df.Trdmnt.isin(["2020-12", "2021-01"]))][["Stkcd", "Trdmnt", "Mclsprc", "Mnshrtrd", "Mnvaltrd", "Msmvosd", "Msmvttl", "Mretwd", "Mretnd", "Markettype"]]
print(s.to_string())
print("desc:\n", df[["Mnshrtrd", "Mnvaltrd", "Msmvosd", "Msmvttl", "Mretwd", "Mretnd"]].describe(percentiles=[.01, .5, .99]).to_string())
