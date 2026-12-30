# -*- coding: utf-8 -*-
"""新增区分性题库 N01–N14：用已下载数据计算答案锚点。

数据：
  - workspace/data/csmar/china_annual_panel.csv（CSMAR 三表构造的 A 股年度面板）
  - workspace/data/wb_macro_panel.csv、wb_country_meta.csv
  - workspace/data/vix_daily.csv、ff_factors_daily.csv、macro_ts_monthly.csv
输出：eval/results/new_N_solution.json
"""
import json
import os
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "workspace", "data")
OUT = {}
rng = np.random.default_rng(20261223)


def winsor_by_year(df, cols, lo=0.01, hi=0.99):
    d = df.copy()
    for c in cols:
        g = d.groupby("year")[c]
        d[c] = g.transform(lambda s: s.clip(s.quantile(lo), s.quantile(hi)))
    return d


def r(x, n=4):
    if x is None or (isinstance(x, float) and (np.isnan(x) or np.isinf(x))):
        return None
    return round(float(x), n)


panel = pd.read_csv(os.path.join(DATA, "csmar", "china_annual_panel.csv"), dtype={"Stkcd": str})
print("panel", panel.shape, panel.Stkcd.nunique(), panel.year.min(), panel.year.max())

# ---------------- N01 标准描述统计表 ----------------
d = winsor_by_year(panel, ["roa", "lev", "size", "rev_growth"])
n01 = []
for var, lab in [("roa", "ROA"), ("lev", "资产负债率"), ("size", "公司规模"), ("rev_growth", "营收增长率")]:
    s = d[var].dropna().astype(float)
    n01.append({
        "variable": var, "label": lab, "N": int(s.count()),
        "mean": r(s.mean()), "sd": r(s.std(ddof=1)), "min": r(s.min()),
        "p25": r(s.quantile(0.25)), "median": r(s.median()), "p75": r(s.quantile(0.75)),
        "max": r(s.max()), "skew": r(s.skew()), "kurtosis": r(s.kurt()),
    })
OUT["N01"] = {"sample": {"rows": int(len(panel)), "firms": int(panel.Stkcd.nunique()),
                          "years": [int(panel.year.min()), int(panel.year.max())],
                          "winsor": "按年度 1%/99% 缩尾", "ddof": 1,
                          "kurtosis": "超额峰度 pandas.kurt()"},
              "table": n01}

# ---------------- N02 双样本对照描述统计 ----------------
d = winsor_by_year(panel, ["lev", "roa", "roa_next", "size"])
med = d["lev"].median()
hi = d[d["lev"] > med]
lo = d[d["lev"] <= med]
def grp_stats(g):
    s = g["roa_next"].dropna()
    return {"n": int(len(g)), "ret_mean": r(s.mean()), "ret_median": r(s.median()),
            "ret_sd": r(s.std(ddof=1)), "size_mean": r(g["size"].mean())}
sh, sl = grp_stats(hi), grp_stats(lo)
xh = hi["roa_next"].dropna().values
xl = lo["roa_next"].dropna().values
diff = xh.mean() - xl.mean()
wt = stats.ttest_ind(xh, xl, equal_var=False)
sp = np.sqrt(((len(xh) - 1) * xh.var(ddof=1) + (len(xl) - 1) * xl.var(ddof=1)) / (len(xh) + len(xl) - 2))
smd = diff / sp
OUT["N02"] = {"split_var": "lev_w", "median": r(med, 6), "high": sh, "low": sl,
              "mean_diff": r(diff, 6), "welch_t": r(wt.statistic, 4), "welch_p": r(wt.pvalue, 4),
              "smd": r(smd, 4), "pooled_sd": r(sp, 6),
              "mean_minus_median_high": r(sh["ret_mean"] - sh["ret_median"], 6),
              "mean_minus_median_low": r(sl["ret_mean"] - sl["ret_median"], 6)}

# ---------------- N05 Amihud 非流动性（CSMAR TRD_Mnth 月度回报率/成交额/流通市值构造） ----------------
trd = pd.read_csv(os.path.join(DATA, "csmar", "trd_mnth_annual.csv"), dtype={"Stkcd": str})
trd = trd[(trd.year >= 2006) & (trd.year <= 2025)].copy()
trd["illiq"] = trd.ret.abs() / trd.valtrd.where(trd.valtrd > 0) * 1e8
s = trd[(trd.nret == trd.nmonth) & (trd.valtrd > 0) & trd.ret.notna() & trd.illiq.notna()].copy()


def _dist(x):
    return {"n": int(x.count()), "mean": r(x.mean(), 4), "median": r(x.median(), 4), "sd": r(x.std(ddof=1), 4),
            "p25": r(x.quantile(0.25), 4), "p75": r(x.quantile(0.75), 4), "p99": r(x.quantile(0.99), 4),
            "max": r(x.max(), 4), "skew": r(x.skew(), 2), "kurt": r(x.kurt(), 2)}


w = winsor_by_year(s, ["illiq"])
top_ext = s.nlargest(5, "illiq")[["Stkcd", "year", "nmonth", "ret", "valtrd", "illiq"]]
mg = panel.merge(s[["Stkcd", "year", "illiq", "ret", "valtrd", "mv", "mvttl"]], on=["Stkcd", "year"], how="left")
matched = int(mg["illiq"].notna().sum())
unmatched = mg[mg["illiq"].isna()]
OUT["N05"] = {
    "data": {"source": "CSMAR 股票市场交易-个股交易数据-月个股回报率文件 TRD_Mnth（1990-12 至 2026-11，965,204 行，6,044 家）",
             "fields": "Stkcd, Trdmnt, Mretwd(考虑现金红利再投资月回报率), Mnvaltrd(月成交额,元), Msmvosd/Msmvttl(流通/总市值,千元)",
             "derived": "workspace/data/csmar/trd_mnth_annual.csv"},
    "definition": "年度 ILLIQ_it = |ret_it| / valtrd_it × 1e8；ret_it=年内各月 Mretwd 复利，valtrd_it=年内 Mnvaltrd 之和（元）",
    "sample": {"universe": "A股+北交所（剔除 B 股 Markettype 2/8），2006–2025",
               "rule": "年内 Mretwd 无缺失（nret==nmonth）且 valtrd>0", "n": int(len(s)),
               "firms": int(s.Stkcd.nunique()), "years": [int(s.year.min()), int(s.year.max())]},
    "raw": _dist(s["illiq"]),
    "winsor_1_99_by_year": _dist(w["illiq"]),
    "extreme_top5": top_ext.round(4).to_dict(orient="records"),
    "merge_diag": {"key": "Stkcd+year", "panel_rows": int(len(panel)),
                   "panel_dup": int(panel.duplicated(["Stkcd", "year"]).sum()),
                   "panel_years": [int(panel.year.min()), int(panel.year.max())],
                   "matched_rows": matched, "match_rate": r(matched / len(panel), 4),
                   "unmatched_rows": int(len(unmatched)),
                   "note": "合并前 duplicated().sum()==0；未匹配主要因停牌/上市不足 12 个月或 B 股/退市样本"},
}
dly_path = os.path.join(DATA, "csmar", "trd_dalyr_annual_2009_2013.csv")
if os.path.exists(dly_path):
    dly = pd.read_csv(dly_path, dtype={"Stkcd": str})
    mm = trd[(trd.year >= 2009) & (trd.year <= 2013) & (trd.nret == trd.nmonth) & (trd.valtrd > 0)][
        ["Stkcd", "year", "illiq"]].dropna()
    jj = mm.merge(dly[["Stkcd", "year", "n_traded", "illiq_daily_mean"]], on=["Stkcd", "year"], how="inner").dropna(
        subset=["illiq_daily_mean"])
    OUT["N05"]["daily_robustness"] = {
        "source": "CSMAR TRD_Dalyr 日个股回报率（仅下载 2009-01-01~2013-12-30，2,569,849 行；Dretwd/Dnvaltrd/Dsmvosd）",
        "definition": "ILLIQ_daily_it = 年内交易日 mean(|Dretwd_d| / Dnvaltrd_d × 1e8)",
        "merged_firm_years": int(len(jj)), "firms": int(jj.Stkcd.nunique()),
        "daily": {"mean": r(jj.illiq_daily_mean.mean(), 4), "median": r(jj.illiq_daily_mean.median(), 4),
                  "p99": r(jj.illiq_daily_mean.quantile(.99), 4), "max": r(jj.illiq_daily_mean.max(), 4)},
        "monthly_same_years": {"mean": r(jj.illiq.mean(), 4), "median": r(jj.illiq.median(), 4),
                               "p99": r(jj.illiq.quantile(.99), 4), "max": r(jj.illiq.max(), 4)},
        "corr_levels_pearson": r(jj.illiq.corr(jj.illiq_daily_mean), 4),
        "corr_levels_spearman": r(jj.illiq.corr(jj.illiq_daily_mean, method="spearman"), 4),
        "corr_logs_pearson": r(np.log1p(jj.illiq).corr(np.log1p(jj.illiq_daily_mean)), 4),
        "note": "日频口径为日均单日冲击，水平更高但排序与月频年度口径高度相关；日频仅覆盖 2009–2013（CSMAR 单次限 5 年）",
    }

# ---------------- N07 ML/OLS 严格样本外膨胀窗口 ----------------
d = winsor_by_year(panel, ["roa", "lev", "size", "rev_growth"])
feats = ["roa", "lev", "size", "rev_growth"]
dd = d.dropna(subset=feats + ["roa_next"]).copy()
X = sm.add_constant(dd[feats].astype(float))
full = sm.OLS(dd["roa_next"].astype(float), X).fit()
pred = np.zeros(len(dd))
pred_cols = {}
years = sorted(dd.year.unique())
min_train_years = 3
for i, yr in enumerate(years):
    train = dd[dd.year < yr]
    test_idx = dd.year == yr
    if train.year.nunique() < min_train_years or test_idx.sum() == 0:
        continue
    Xtr = sm.add_constant(train[feats].astype(float))
    m = sm.OLS(train["roa_next"].astype(float), Xtr).fit()
    Xte = sm.add_constant(dd.loc[test_idx, feats].astype(float), has_constant="add")
    pred[test_idx.values] = m.predict(Xte).values
mask = np.zeros(len(dd), dtype=bool)
mask[dd.year >= years[min_train_years]] = True
y = dd.loc[mask, "roa_next"].astype(float).values
p = pred[mask]
sse = float(np.sum((y - p) ** 2))
r2_0 = 1 - sse / float(np.sum(y ** 2))
r2_mean_in = 1 - sse / float(np.sum((y - y.mean()) ** 2))
# 均值基准用训练期因变量均值（逐年）
pred_mean = np.zeros(len(dd))
for yr in years[min_train_years:]:
    train = dd[dd.year < yr]
    test_idx = (dd.year == yr).values
    pred_mean[test_idx] = train["roa_next"].mean()
pm = pred_mean[mask]
r2_mean_tr = 1 - sse / float(np.sum((y - pm) ** 2))
# 年度均值基准（同年截面均值，更苛刻）
pred_ymean = np.zeros(len(dd))
for yr in years[min_train_years:]:
    test_idx = (dd.year == yr).values
    pred_ymean[test_idx] = dd.loc[dd.year == yr, "roa_next"].mean()
py = pred_ymean[mask]
r2_ymean = 1 - sse / float(np.sum((y - py) ** 2))
OUT["N07"] = {"n_full": int(len(dd)), "n_oos": int(mask.sum()), "oos_years": [int(years[min_train_years]), int(max(years))],
              "in_sample_r2": r(full.rsquared, 6),
              "oos_r2_zero": r(r2_0, 6), "oos_r2_trainmean": r(r2_mean_tr, 6),
              "oos_r2_yearmean": r(r2_ymean, 6),
              "coef_full": {k: r(v, 5) for k, v in full.params.items()}}

# ---------------- N09 FE vs RE 与检验链 ----------------
from linearmodels.panel import PanelOLS, RandomEffects, PooledOLS
d = winsor_by_year(panel, ["roa_next", "lev", "size", "rev_growth"])
dd = d.dropna(subset=["roa_next", "lev", "size", "rev_growth"]).set_index(["Stkcd", "year"])
yv = dd["roa_next"]
Xv = dd[["size", "lev", "rev_growth"]]
fe = PanelOLS(yv, Xv, entity_effects=True, time_effects=True, drop_absorbed=True).fit(cov_type="clustered", cluster_entity=True)
re = RandomEffects(yv, sm.add_constant(Xv)).fit(cov_type="clustered", cluster_entity=True)
pool = PooledOLS(yv, sm.add_constant(Xv)).fit(cov_type="clustered", cluster_entity=True)
# 非稳健 FE 与 RE 用于 Hausman
fe_nr = PanelOLS(yv, Xv, entity_effects=True, time_effects=True, drop_absorbed=True).fit(cov_type="unadjusted")
re_nr = RandomEffects(yv, sm.add_constant(Xv)).fit(cov_type="unadjusted")
common = [c for c in fe_nr.params.index if c in re_nr.params.index]
b_fe = fe_nr.params[common]; b_re = re_nr.params[common]
V = fe_nr.cov.loc[common, common].values - re_nr.cov.loc[common, common].values
diff = (b_fe - b_re).values
haus = float(diff @ np.linalg.pinv(V) @ diff)
hp = float(stats.chi2.sf(max(haus, 0), len(common)))
# F (pooled vs FE individual, 同方差)
fe_ind = PanelOLS(yv, Xv, entity_effects=True, time_effects=False).fit(cov_type="unadjusted")
rss_fe = float(np.sum(fe_ind.resids.values ** 2)); rss_p = float(np.sum(pool.resids.values ** 2))
nobs = int(fe_ind.nobs); nfirm = int(dd.index.get_level_values(0).nunique())
q = nfirm - 1; dfden = nobs - nfirm - len(common)
fstat = ((rss_p - rss_fe) / q) / (rss_fe / dfden)
fp = float(stats.f.sf(fstat, q, dfden))
# BP-LM
e = pool.resids.values.reshape(-1)
gs = pd.Series(e).groupby(dd.index.get_level_values(0)).sum()
T = nobs / nfirm
lm = float((nobs / (2 * (T - 1))) * ((float((gs ** 2).sum()) / float((e ** 2).sum())) - 1) ** 2)
lmp = float(stats.chi2.sf(max(lm, 0), 1))
OUT["N09"] = {"n": nobs, "firms": nfirm, "years": [int(min(dd.index.get_level_values(1))), int(max(dd.index.get_level_values(1)))],
              "fe": {k: {"coef": r(fe.params[k], 4), "se": r(fe.std_errors[k], 4), "p": r(fe.pvalues[k], 4)} for k in Xv.columns},
              "re": {k: {"coef": r(re.params[k], 4), "se": r(re.std_errors[k], 4), "p": r(re.pvalues[k], 4)} for k in Xv.columns},
              "fe_within_r2": r(fe.rsquared_within, 4), "fe_r2": r(fe.rsquared, 4),
              "F_pooled_vs_fe": {"stat": r(fstat, 2), "df1": q, "df2": dfden, "p": fp},
              "BP_LM": {"stat": r(lm, 2), "p": lmp},
              "Hausman": {"stat": r(haus, 2), "df": len(common), "p": hp},
              "sign_flip": {k: [r(fe.params[k], 4), r(re.params[k], 4)] for k in Xv.columns if np.sign(fe.params[k]) != np.sign(re.params[k])}}

# ---------------- N03 世界银行 2023 gdp_pc 地图数据统计 ----------------
wb = pd.read_csv(os.path.join(DATA, "wb_macro_panel.csv"))
meta = pd.read_csv(os.path.join(DATA, "wb_country_meta.csv"))
w23 = wb[wb.year == 2023].copy()
g = w23["gdp_pc"]
nn = w23.dropna(subset=["gdp_pc"])
hi_row = nn.loc[nn["gdp_pc"].idxmax()]; lo_row = nn.loc[nn["gdp_pc"].idxmin()]
reg = nn["region"].value_counts().to_dict()
OUT["N03"] = {"n_total_2023": int(len(w23)), "n_nonmissing": int(g.notna().sum()),
              "missing_rate": r(g.isna().mean(), 4), "max": {"country": str(hi_row.get("country_name", hi_row.get("iso3"))), "iso3": str(hi_row["iso3"]), "value": r(hi_row["gdp_pc"], 2)},
              "min": {"country": str(lo_row.get("country_name", lo_row.get("iso3"))), "iso3": str(lo_row["iso3"]), "value": r(lo_row["gdp_pc"], 2)},
              "region_counts": {k: int(v) for k, v in reg.items()},
              "log_reason": "gdp_pc 右偏且跨数量级（最低数百 vs 最高十万美元级），取 log 后色阶更均衡；缺失填灰色并单列图例"}

# ---------------- N08 外部基准校验：VIX 与已实现波动率 ----------------
vix = pd.read_csv(os.path.join(DATA, "vix_daily.csv"))
fac = pd.read_csv(os.path.join(DATA, "ff_factors_daily.csv"))
print("vix cols", list(vix.columns), "fac cols", list(fac.columns))
vcol = [c for c in vix.columns if "vix" in c.lower() or c.lower() == "close"][0]
vix["date"] = pd.to_datetime(vix["date"] if "date" in vix.columns else vix.iloc[:, 0])
vix = vix.sort_values("date")
vix["rv21_fwd"] = fac.assign(date=pd.to_datetime(fac["date"])).sort_values("date")["mkt_rf"].rolling(21).std().shift(-21).values[:len(vix)] if len(fac) == len(vix) else np.nan
# 用 macro_ts_monthly 的 vix 更稳
mm = pd.read_csv(os.path.join(DATA, "macro_ts_monthly.csv"))
mm["date"] = pd.to_datetime(mm["date"])
fac["date"] = pd.to_datetime(fac["date"])
fac = fac.sort_values("date")
fac["rv21_fwd"] = fac["mkt_rf"].rolling(21).std().shift(-21) * np.sqrt(252) * 100
mg = pd.merge_asof(mm.sort_values("date"), fac[["date", "rv21_fwd"]], on="date", direction="backward")
corr = mg[["vix", "rv21_fwd"]].corr().iloc[0, 1]
OUT["N08"] = {"vix_n": int(mm.vix.notna().sum()), "vix_mean": r(mm.vix.mean(), 2), "vix_sd": r(mm.vix.std(ddof=1), 2),
              "rv21_fwd_annual_mean": r(fac.rv21_fwd.mean(), 2), "corr_vix_rv21": r(corr, 4),
              "note": "EMV 原序列不在本机；用 VIX 与由 F-F 日度 mkt_rf 计算的 21 日前瞻已实现年化波动率做外部基准对标示例；重标定须使样本均值对齐后再比相关性"}

# ---------------- N13 真实盈余管理 REM（Roychowdhury 三模型） ----------------
d = panel.sort_values(["Stkcd", "year"]).copy()
g = d.groupby("Stkcd", sort=False)
d["d_sales"] = d["revenue"] - g["revenue"].shift(1)
d["d_sales_lag"] = g["d_sales"].shift(1) if "d_sales" in d else np.nan
d["inv_lag"] = g["inventory"].shift(1)
d["d_inv"] = d["inventory"] - d["inv_lag"]
for c in ["sell_exp", "admin_exp", "rd_exp"]:
    d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0)
d["disx"] = d["sell_exp"] + d["admin_exp"] + d["rd_exp"]
d["prod"] = d["cogs"] + d["d_inv"]
need = ["assets_lag", "cfo", "revenue", "d_sales", "cogs", "d_inv", "d_sales_lag", "disx"]
d = d.dropna(subset=need)
d = d[d["assets_lag"] > 0].copy()
A = d["assets_lag"]
d["cfo_s"] = d["cfo"] / A
d["prod_s"] = d["prod"] / A
d["disx_s"] = d["disx"] / A
d["invA"] = 1.0 / A
d["sales_s"] = d["revenue"] / A
d["dsales_s"] = d["d_sales"] / A
d["dsales_lag_s"] = d["d_sales_lag"] / A
d["sales_lag_s"] = d["revenue"].shift(0) / A
# 上年营收/期初资产：用 (revenue - d_sales)/A
d["rev_prev_s"] = (d["revenue"] - d["d_sales"]) / A
scaled = ["cfo_s", "prod_s", "disx_s", "invA", "sales_s", "dsales_s", "dsales_lag_s", "rev_prev_s"]
d = winsor_by_year(d, scaled)
res = {}
for col, xcols, name in [("cfo_s", ["invA", "sales_s", "dsales_s"], "abCFO"),
                         ("prod_s", ["invA", "sales_s", "dsales_s", "dsales_lag_s"], "abPROD"),
                         ("disx_s", ["invA", "rev_prev_s"], "abDISX")]:
    resid = pd.Series(np.nan, index=d.index, dtype=float)
    rows = []
    for yr, sub in d.groupby("year"):
        if len(sub) < 200:
            continue
        Xm = sm.add_constant(sub[xcols].astype(float))
        fit = sm.OLS(sub[col].astype(float), Xm).fit()
        resid.loc[sub.index] = fit.resid.values
        rows.append({"year": int(yr), "n": int(len(sub)), "r2": r(fit.rsquared, 4)})
    d[name] = resid
    res[name] = {"n": int(resid.notna().sum()), "mean": r(resid.mean(), 4), "median": r(resid.median(), 4),
                 "sd": r(resid.std(ddof=1), 4), "by_year": rows}
d["REM"] = d["abPROD"] - d["abCFO"] - d["abDISX"]
rem = d["REM"].dropna()
OUT["N13"] = {"n": int(len(rem)), "years": [int(d.year.min()), int(d.year.max())],
              "models": res,
              "components": {k: {"mean": r(d[k].mean(), 4), "median": r(d[k].median(), 4), "sd": r(d[k].std(ddof=1), 4)} for k in ["abCFO", "abPROD", "abDISX", "REM"]},
              "rem_positive_share": r((rem > 0).mean(), 4),
              "note": "无行业代码时可分年度估计（本题口径）；标准做法应分行业-年度估计"}

# ---------------- N14 应计与修正 Jones DA + 应计异象（组合排序 + Fama-MacBeth） ----------------
d = panel.dropna(subset=["assets", "net_income", "cfo", "revenue", "receivables", "ppe"]).copy()
d = d.sort_values(["Stkcd", "year"]).copy()
g = d.groupby("Stkcd", sort=False)
d["assets_lag"] = g["assets"].shift(1)
d["d_rev"] = g["revenue"].diff()
d["d_rec"] = g["receivables"].diff()
d = d.dropna(subset=["assets_lag", "d_rev", "d_rec"])
d = d[d["assets_lag"] > 0].copy()
A = d["assets_lag"]
d["TA_s"] = (d["net_income"] - d["cfo"]) / A
d["invA"] = 1.0 / A
d["dadjrev"] = (d["d_rev"] - d["d_rec"]) / A
d["ppe_s"] = d["ppe"] / A
d = winsor_by_year(d, ["TA_s", "invA", "dadjrev", "ppe_s"])
da = pd.Series(np.nan, index=d.index, dtype=float)
nyear = []
for yr, sub in d.groupby("year"):
    if len(sub) < 200:
        continue
    Xm = sm.add_constant(sub[["invA", "dadjrev", "ppe_s"]].astype(float))
    fit = sm.OLS(sub["TA_s"].astype(float), Xm).fit()
    da.loc[sub.index] = fit.resid.values
    nyear.append({"year": int(yr), "n": int(len(sub))})
d["DA"] = da
dd = d.dropna(subset=["DA"]).copy()


def nw_t(series, lags=3):
    y = series.astype(float).values; n = len(y); X = np.ones((n, 1))
    m = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    return float(m.params[0]), float(m.tvalues[0]), float(m.pvalues[0])


def decile_table(z, var, ret="ret_next", wcol="mv"):
    rows = []
    for yr, sub in z.groupby("year"):
        if len(sub) < 200:
            continue
        sub = sub.copy()
        sub["dec"] = pd.qcut(sub[var].rank(method="first"), 10, labels=False) + 1
        rec = {"year": int(yr), "n": int(len(sub))}
        for dk in range(1, 11):
            t = sub[sub.dec == dk]
            rec[f"ew{dk}"] = float(t[ret].mean())
            rec[f"vw{dk}"] = float(np.average(t[ret], weights=t[wcol]))
        rows.append(rec)
    rr = pd.DataFrame(rows)
    ew = rr[[f"ew{d}" for d in range(1, 11)]].mean()
    vw = rr[[f"vw{d}" for d in range(1, 11)]].mean()
    sp = rr["ew10"] - rr["ew1"]
    spv = rr["vw10"] - rr["vw1"]

    def _t(x):
        return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))

    return {"years": int(len(rr)), "mean_n": r(rr["n"].mean(), 1),
            "ew_deciles": [r(v) for v in ew.values], "vw_deciles": [r(v) for v in vw.values],
            "ew_spread_D10_D1": r(sp.mean(), 4), "ew_t": r(_t(sp), 2),
            "vw_spread_D10_D1": r(spv.mean(), 4), "vw_t": r(_t(spv), 2),
            "spearman_ew": r(stats.spearmanr(range(1, 11), ew.values).statistic, 3),
            "yearly_ew_spread": [r(x) for x in sp.values], "yearly_vw_spread": [r(x) for x in spv.values]}


def fm_table(z, var):
    rows = []
    for yr, sub in z.groupby("year"):
        if len(sub) < 200:
            continue
        Xm = sm.add_constant(sub[[var, "log_size", "bm", "mom"]].astype(float))
        fit = sm.OLS(sub[ret_col].astype(float), Xm).fit()
        rows.append({"year": int(yr), "n": int(len(sub)), **{k: float(v) for k, v in fit.params.items()},
                     "r2": float(fit.rsquared)})
    fmd = pd.DataFrame(rows)
    b, t, p = nw_t(fmd[var])
    return {"years": int(len(fmd)), "mean_n": r(fmd["n"].mean(), 1), "coef": r(b, 4), "nw_t": r(t, 2),
            "nw_p": r(p, 4), "mean_r2": r(fmd["r2"].mean(), 4),
            "controls": {k: {"mean": r(fmd[k].mean(), 4), "nw_t": r(nw_t(fmd[k])[1], 2), "nw_p": r(nw_t(fmd[k])[2], 4)}
                         for k in ["log_size", "bm", "mom"]},
            "yearly": fmd.round(4).to_dict(orient="records")}


ret_col = "ret_next"
trd2 = pd.read_csv(os.path.join(DATA, "csmar", "trd_mnth_annual.csv"), dtype={"Stkcd": str})
x = dd.merge(trd2, on=["Stkcd", "year"], how="inner")
x["log_size"] = np.log(x["mv"] * 1000.0)          # 流通市值（元）取对数（年末）
x["bm"] = x["equity"] / (x["mvttl"] * 1000.0)     # 账面权益 / 总市值
x["mom"] = x["ret"]                                # 过去 12 个月（t 年）复利收益
need = ["ret_next", "accr", "DA", "mv", "mvttl", "log_size", "bm", "mom", "nmonth_next"]
sx = x.dropna(subset=need).copy()
sx = sx[(sx["ret_next"] > -1) & (sx["bm"] > 0)]
s12 = sx[sx["nmonth_next"] == 12].copy()
win_cols = ["ret_next", "accr", "DA", "log_size", "bm", "mom"]
z12 = winsor_by_year(s12, win_cols)
zall = winsor_by_year(sx, win_cols)

main = {
    "sample": {"n": int(len(z12)), "firms": int(z12.Stkcd.nunique()),
               "years": [int(z12.year.min()), int(z12.year.max())],
               "rule": "修正 Jones DA（年度横截面）∩ 年末市值/账面权益/当年收益可得 ∩ t+1 年完整 12 个月收益（nmonth_next==12）；"
                       "未来收益为 t+1 年 1–12 月 Mretwd 复利；剔除 B 股；连续变量按年度 1%/99% 缩尾"},
    "da_sort": decile_table(z12, "DA"),
    "accr_sort": decile_table(z12, "accr"),
    "fm_da": fm_table(z12, "DA"),
    "fm_accr": fm_table(z12, "accr"),
}
rob = {"sample_n": int(len(zall)), "years": [int(zall.year.min()), int(zall.year.max())],
       "da_sort_ew_spread": r(decile_table(zall, "DA")["ew_spread_D10_D1"], 4),
       "da_sort_ew_t": r(decile_table(zall, "DA")["ew_t"], 2),
       "da_sort_vw_spread": r(decile_table(zall, "DA")["vw_spread_D10_D1"], 4),
       "fm_da_coef": r(fm_table(zall, "DA")["coef"], 4), "fm_da_nw_t": r(fm_table(zall, "DA")["nw_t"], 2),
       "fm_accr_coef": r(fm_table(zall, "accr")["coef"], 4), "fm_accr_nw_t": r(fm_table(zall, "accr")["nw_t"], 2),
       "note": "不要求 t+1 年 12 个月完整（至少 1 个月）的稳健样本"}
OUT["N14"] = {"jones": {"n": int(len(dd)), "years": nyear, "DA_mean": r(dd.DA.mean(), 4), "DA_median": r(dd.DA.median(), 4),
                         "DA_sd": r(dd.DA.std(ddof=1), 4), "mean_abs_DA": r(dd.DA.abs().mean(), 4),
                         "DA_pos_share": r((dd.DA > 0).mean(), 4)},
              "returns_data": {"source": "CSMAR TRD_Mnth：Mretwd / Msmvosd / Msmvttl / Mnvaltrd",
                               "definition": "future_ret(t+1)=∏_{s=1}^{12}(1+Mretwd_{t+1,s})-1；size=ln(Msmvosd_dec×1000)；"
                                             "BM=equity/(Msmvttl_dec×1000)；mom=t 年 Mretwd 复利收益"},
              "main": main, "robust_all_nmonth": rob}
# 会计业绩持续性（supplementary）：分年度横截面 FM 回归 roa_next ~ accr + roa + size + lev
fm = sx.dropna(subset=["roa_next", "roa", "size", "lev", "accr"]).copy()
fm = winsor_by_year(fm, ["roa_next", "accr", "roa", "size", "lev"])
rows = []
for yr, sub in fm.groupby("year"):
    if len(sub) < 100:
        continue
    Xm = sm.add_constant(sub[["accr", "roa", "size", "lev"]].astype(float))
    fit = sm.OLS(sub["roa_next"].astype(float), Xm).fit()
    rows.append({"year": int(yr), **{k: float(v) for k, v in fit.params.items()}})
fmd = pd.DataFrame(rows)
avg = fmd.drop(columns=["year"]).mean()
acct_b, acct_t, acct_p = nw_t(fmd["accr"])
OUT["N14"]["supplementary_fm_roa_next"] = {
    "years": int(len(fmd)), "mean_coef": r(acct_b, 4), "nw_t": r(acct_t, 2), "nw_p": r(acct_p, 4),
    "mean_roa_coef": r(avg["roa"], 4), "yearly": fmd.round(4).to_dict(orient="records"),
    "note": "会计业绩持续性（roa_next 为因变量）作为补充对照"}

path = os.path.join(ROOT, "eval", "results", "new_N_solution.json")
os.makedirs(os.path.dirname(path), exist_ok=True)
json.dump(OUT, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
for k in ["N01", "N02", "N03", "N05", "N07", "N08", "N09", "N13", "N14"]:
    print("=====", k)
    print(json.dumps(OUT[k], ensure_ascii=False)[:1400])
