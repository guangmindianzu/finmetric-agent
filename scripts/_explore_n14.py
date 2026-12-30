# -*- coding: utf-8 -*-
"""N14 探索：用 TRD_Mnth 构造未来收益/市值，合并修正 Jones DA，做组合排序与 FM。"""
import os
import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "workspace", "data")

# ---- monthly -> annual trading aggregates ----
m = pd.read_csv(os.path.join(DATA, "csmar", "trd_mnth", "TRD_Mnth.csv"), dtype={"Stkcd": str, "Trdmnt": str})
m["year"] = m.Trdmnt.str[:4].astype(int)
m["month"] = m.Trdmnt.str[5:7].astype(int)
m = m[~m.Markettype.isin([2, 8])].copy()  # 剔除 B 股
m = m[(m.year >= 2008) & (m.year <= 2025)].copy()
g = m.groupby(["Stkcd", "year"])
ann = g.agg(nmonth=("Trdmnt", "nunique"), nret=("Mretwd", "count"), valtrd=("Mnvaltrd", "sum"),
            mv=("Msmvosd", "last"), mvttl=("Msmvttl", "last")).reset_index()
ann["ret"] = g["Mretwd"].apply(lambda s: (1 + s.fillna(0)).prod() - 1).values
ann["illiq"] = ann.ret.abs() / ann.valtrd * 1e8
ann = ann.sort_values(["Stkcd", "year"])
# next-year return (calendar year t+1), require complete 12 months
nxt = ann[["Stkcd", "year", "ret", "nmonth", "mv"]].copy()
nxt["year"] = nxt["year"] - 1
nxt = nxt.rename(columns={"ret": "ret_next", "nmonth": "nmonth_next", "mv": "mv_next"})
ann = ann.merge(nxt, on=["Stkcd", "year"], how="left")

# ---- financial panel + corrected Jones DA ----
p = pd.read_csv(os.path.join(DATA, "csmar", "china_annual_panel.csv"), dtype={"Stkcd": str})
d = p.sort_values(["Stkcd", "year"]).copy()
gg = d.groupby("Stkcd", sort=False)
d["d_rev"] = d["revenue"] - gg["revenue"].shift(1)
d["d_rec"] = d["receivables"] - gg["receivables"].shift(1)
d = d.dropna(subset=["assets_lag", "net_income", "cfo", "d_rev", "d_rec", "ppe"])
d = d[d["assets_lag"] > 0].copy()
A = d["assets_lag"]
d["TA_s"] = (d["net_income"] - d["cfo"]) / A
d["invA"] = 1.0 / A
d["dadjrev"] = (d["d_rev"] - d["d_rec"]) / A
d["ppe_s"] = d["ppe"] / A


def winsor_by_year(df, cols, lo=0.01, hi=0.99):
    out = df.copy()
    for c in cols:
        out[c] = out.groupby("year")[c].transform(lambda s: s.clip(s.quantile(lo), s.quantile(hi)))
    return out


d = winsor_by_year(d, ["TA_s", "invA", "dadjrev", "ppe_s"])
da = pd.Series(np.nan, index=d.index)
for yr, sub in d.groupby("year"):
    if len(sub) < 200:
        continue
    X = sm.add_constant(sub[["invA", "dadjrev", "ppe_s"]].astype(float))
    fit = sm.OLS(sub["TA_s"].astype(float), X).fit()
    da.loc[sub.index] = fit.resid.values
d["DA"] = da
d = d.dropna(subset=["DA"])
print("DA sample", len(d), d.year.min(), d.year.max())

x = d.merge(ann, on=["Stkcd", "year"], how="left")
print("merge rate", x["ret"].notna().mean().round(4), "n", len(x))
x["log_size"] = np.log(x["mv"] * 1000.0)          # 流通市值（元）
x["bm"] = x["equity"] / (x["mvttl"] * 1000.0)     # 账面权益 / 总市值
x["mom"] = x["ret"]                                # 当年 12 个月动量
need = ["ret_next", "accr", "mv", "log_size", "bm", "mom", "nmonth_next"]
s = x.dropna(subset=need).copy()
s = s[(s.ret_next > -1) & (s.bm > 0)]
print("base sample", len(s), "years", s.year.min(), s.year.max(), "firms", s.Stkcd.nunique())
print("nmonth_next==12:", (s.nmonth_next == 12).sum())
s12 = s[s.nmonth_next == 12].copy()
print("full12 sample", len(s12))

for tag, dd in [("all_nmonth", s), ("full12", s12)]:
    z = winsor_by_year(dd, ["ret_next", "accr", "DA", "log_size", "bm", "mom"])
    print("=====", tag, "n", len(z))
    # decile sorts
    for var in ["accr", "DA"]:
        rows = []
        for yr, sub in z.groupby("year"):
            if len(sub) < 100:
                continue
            sub = sub.copy()
            sub["dec"] = pd.qcut(sub[var].rank(method="first"), 10, labels=False) + 1
            ew = sub.groupby("dec")["ret_next"].mean()
            vw = sub.groupby("dec").apply(lambda t: np.average(t["ret_next"], weights=t["mv"]))
            rows.append({"year": int(yr), **{f"ew{d}": ew.get(d, np.nan) for d in range(1, 11)},
                         **{f"vw{d}": vw.get(d, np.nan) for d in range(1, 11)}})
        r = pd.DataFrame(rows)
        ew_mean = r[[f"ew{d}" for d in range(1, 11)]].mean()
        vw_mean = r[[f"vw{d}" for d in range(1, 11)]].mean()
        spread = r["ew10"] - r["ew1"]
        msp = spread.mean()
        tt = msp / (spread.std(ddof=1) / np.sqrt(len(spread)))
        spread_vw = r["vw10"] - r["vw1"]
        print(f"[{var}] years={len(r)} EW D1={ew_mean['ew1']:.4f} D10={ew_mean['ew10']:.4f} D10-D1={msp:.4f} t={tt:.2f} | VW D1={vw_mean['vw1']:.4f} D10={vw_mean['vw10']:.4f} D10-D1={spread_vw.mean():.4f}")
        print("   EW deciles:", " ".join(f"{ew_mean[f'ew{d}']:.4f}" for d in range(1, 11)))
        print("   VW deciles:", " ".join(f"{vw_mean[f'vw{d}']:.4f}" for d in range(1, 11)))
    # FM
    for var in ["accr", "DA"]:
        rows = []
        for yr, sub in z.groupby("year"):
            if len(sub) < 100:
                continue
            X = sm.add_constant(sub[[var, "log_size", "bm", "mom"]].astype(float))
            fit = sm.OLS(sub["ret_next"].astype(float), X).fit()
            rows.append({"year": int(yr), **{k: float(v) for k, v in fit.params.items()}, "n": int(len(sub))})
        fmd = pd.DataFrame(rows)
        y = fmd[var].values
        nw = sm.OLS(y, np.ones((len(y), 1))).fit(cov_type="HAC", cov_kwds={"maxlags": 3})
        print(f"[FM {var}] years={len(fmd)} mean_coef={y.mean():.4f} NW_t={nw.tvalues[0]:.2f} p={nw.pvalues[0]:.4f} | size={fmd['log_size'].mean():.4f} bm={fmd['bm'].mean():.4f} mom={fmd['mom'].mean():.4f}")
