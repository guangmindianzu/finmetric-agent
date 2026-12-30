# -*- coding: utf-8 -*-
"""用已下载的 CSMAR 三张报表构造中国 A 股年度面板（合并报表 A，2009–2024）。

输出：workspace/data/csmar/china_annual_panel.csv
字段：Stkcd, year, assets, liabilities, equity, revenue, cogs, net_income,
      cfo, receivables, inventory, ppe, cash, cur_assets, cur_liab,
      sell_exp, admin_exp, rd_exp, short_loan, long_loan, capital, undist,
      roa, lev, size, cfo_a, rev_growth, roa_next, accr 等。
"""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "workspace", "data", "csmar")


def load_statement(sub, code, cols):
    keep = set(cols) | {"Stkcd", "Accper", "Typrep"}
    df = pd.read_csv(os.path.join(DATA, sub, code + ".csv"), encoding="utf-8-sig",
                     usecols=lambda c: c in keep, low_memory=False)
    df = df[df["Typrep"].astype(str).str.strip() == "A"].copy()
    df["Accper"] = pd.to_datetime(df["Accper"], errors="coerce")
    df = df[df["Accper"].dt.strftime("%m-%d") == "12-31"].copy()
    df["year"] = df["Accper"].dt.year.astype(int)
    df["Stkcd"] = df["Stkcd"].astype(str).str.strip().str.zfill(6)
    # 完全重复的 Stkcd-year 记录仅保留首条（同日同报表类型通常只有一条）
    df = df.drop_duplicates(subset=["Stkcd", "year"], keep="first")
    return df[["Stkcd", "year"] + cols]


bs_cols = ["A001000000", "A002206000", "A002100000", "A003000000", "A001100000",
           "A001101000", "A001111000", "A001123000", "A001212000",
           "A002101000", "A002108000", "A002201000", "A003101000", "A003105000"]
is_cols = ["B001100000", "B001101000", "B001201000", "B001209000", "B001210000",
           "B001211000", "B001216000", "B002000101", "B002000201"]
cf_cols = ["C001000000", "C002000000", "C003000000"]

bs = load_statement("bs", "FS_Combas", bs_cols)
is_ = load_statement("is", "FS_Comins", is_cols)
cf = load_statement("cf", "FS_Comscfd", cf_cols)

df = bs.merge(is_, on=["Stkcd", "year"], how="inner").merge(cf, on=["Stkcd", "year"], how="inner")
for c in bs_cols + is_cols + cf_cols:
    df[c] = pd.to_numeric(df[c], errors="coerce")

out = pd.DataFrame({"Stkcd": df["Stkcd"], "year": df["year"]})
out["assets"] = df["A001000000"]
out["liabilities"] = df["A001000000"] - df["A003000000"]
out["equity"] = df["A003000000"]
out["cur_assets"] = df["A001100000"]
out["cur_liab"] = df["A002100000"]
out["cash"] = df["A001101000"]
out["receivables"] = df["A001111000"]
out["inventory"] = df["A001123000"]
out["ppe"] = df["A001212000"]
out["short_loan"] = df["A002101000"]
out["long_loan"] = df["A002201000"]
out["capital"] = df["A003101000"]
out["undist"] = df["A003105000"]
out["revenue"] = df["B001101000"]
out["total_revenue"] = df["B001100000"]
out["cogs"] = df["B001201000"]
out["sell_exp"] = df["B001209000"]
out["admin_exp"] = df["B001210000"]
out["fin_exp"] = df["B001211000"]
out["rd_exp"] = df["B001216000"]
out["np_parent"] = df["B002000101"]
out["np_minority"] = df["B002000201"]
out["net_income"] = df["B002000101"].fillna(0) + df["B002000201"].fillna(0)
out["cfo"] = df["C001000000"]
out["cfi"] = df["C002000000"]
out["cff"] = df["C003000000"]

# 基本财务比率
out = out[out["assets"] > 0].copy()
out["roa"] = out["net_income"] / out["assets"]
out["lev"] = out["liabilities"] / out["assets"]
out["size"] = np.log(out["assets"])
out["cfo_a"] = out["cfo"] / out["assets"]
out = out.sort_values(["Stkcd", "year"]).reset_index(drop=True)
g = out.groupby("Stkcd", sort=False)
out["assets_lag"] = g["assets"].shift(1)
out["roa_next"] = g["roa"].shift(-1)
out["rev_lag"] = g["revenue"].shift(1)
out["rev_growth"] = (out["revenue"] - out["rev_lag"]) / out["rev_lag"].abs()
out["accr"] = (out["net_income"] - out["cfo"]) / out["assets_lag"]
out["rev_growth"] = out["rev_growth"].replace([np.inf, -np.inf], np.nan)

out = out[out["year"].between(2009, 2024)].copy()
path = os.path.join(DATA, "china_annual_panel.csv")
out.to_csv(path, index=False, encoding="utf-8-sig")
print("saved", path, out.shape)
print("firms", out.Stkcd.nunique(), "years", out.year.min(), out.year.max())
print(out.groupby("year").size().to_dict())
print("missing rate:", out[["roa", "lev", "size", "rev_growth", "roa_next", "accr"]].isna().mean().round(4).to_dict())
print("dup key:", int(out.duplicated(["Stkcd", "year"]).sum()))
