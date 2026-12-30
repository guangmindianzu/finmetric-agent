# -*- coding: utf-8 -*-
"""G01/G04/G05/H01/H05 参考答案锚点计算（基于重建的《年度面板_最终.csv》）。"""
import os
import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "workspace", "data", "年度面板_最终.csv")
df = pd.read_csv(P, dtype={"Stkcd": str})
print("panel:", df.shape, "firms", df.Stkcd.nunique(), "years", df.year.min(), df.year.max())

# ---------------- G05 描述统计表 ----------------
print("\n=== G05 ===")
rows = []
for cn, v in [("ret_w", "ret_w"), ("size_w", "size_w"), ("turnover_w", "turnover_w"), ("rmrf_w", "rmrf_w")]:
    s = df[v]
    rows.append([v, len(s), s.mean(), s.std(ddof=1), s.min(), s.quantile(.25), s.median(),
                 s.quantile(.75), s.max(), s.skew(), s.kurt()])
tab = pd.DataFrame(rows, columns=["var", "N", "mean", "sd", "min", "p25", "median", "p75", "max", "skew", "kurt_excess"])
print(tab.round(4).to_string(index=False))

# ---------------- H05 分布诊断 ----------------
print("\n=== H05 ===")
r = df["ret_w"].dropna()
n = len(r); s = r.skew(); k = r.kurt()
jb = n / 6 * (s ** 2 + k ** 2 / 4)
p = stats.chi2.sf(jb, 2)
print(f"n={n} skew={s:.4f} exkurt={k:.4f} JB={jb:.2f} p={p:.3g}")
lr = np.log1p(r)
sl, kl = lr.skew(), lr.kurt()
jbl = n / 6 * (sl ** 2 + kl ** 2 / 4)
print(f"log(1+ret_w): skew={sl:.4f} exkurt={kl:.4f} JB={jbl:.2f} p={stats.chi2.sf(jbl,2):.3g}")

# ---------------- G01 双样本对照 ----------------
print("\n=== G01 ===")
d = df.dropna(subset=["turnover_w", "ret_next_w"]).copy()
med_cut = d["turnover_w"].median()
print(f"complete n={len(d)} median(turnover_w)={med_cut:.4f}")
hi = d[d.turnover_w > med_cut]; lo = d[d.turnover_w <= med_cut]
for nm, g in [("high", hi), ("low", lo)]:
    x = g.ret_next_w
    print(f"{nm}: n={len(g)} mean={x.mean():.4f} median={x.median():.4f} sd={x.std(ddof=1):.4f} size_mean={g.size_w.mean():.4f}")
diff = hi.ret_next_w.mean() - lo.ret_next_w.mean()
t, pv = stats.ttest_ind(hi.ret_next_w, lo.ret_next_w, equal_var=False)
n1, n2 = len(hi), len(lo); s1, s2 = hi.ret_next_w.std(ddof=1), lo.ret_next_w.std(ddof=1)
sp = np.sqrt(((n1 - 1) * s1 ** 2 + (n2 - 1) * s2 ** 2) / (n1 + n2 - 2))
print(f"diff={diff:.4f} Welch t={t:.4f} p={pv:.4f} SMD={diff/sp:.4f} pooled_sd={sp:.4f}")

# ---------------- H01 三组 ANOVA / KW ----------------
print("\n=== H01 ===")
d2 = df.dropna(subset=["turnover_w", "ret_next_w"]).copy()
d2["grp"] = pd.qcut(d2["turnover_w"], 3, labels=["low", "mid", "high"])
for gname, g in d2.groupby("grp", observed=True):
    print(f"{gname}: n={len(g)} mean={g.ret_next_w.mean():.4f} median={g.ret_next_w.median():.4f} turn_upper={g.turnover_w.max():.4f}")
groups = [g.ret_next_w.values for _, g in d2.groupby("grp", observed=True)]
F, pf = stats.f_oneway(*groups)
H, ph = stats.kruskal(*groups)
grand = d2.ret_next_w.mean()
ssb = sum(len(g) * (g.mean() - grand) ** 2 for g in groups)
sst = ((d2.ret_next_w - grand) ** 2).sum()
eta2 = ssb / sst
print(f"ANOVA F={F:.4f} p={pf:.4g} | KW H={H:.4f} p={ph:.4g} | eta2={eta2:.4f}")

# 分组阈值（三分位）
print("tertile cut values:", d2["turnover_w"].quantile([1 / 3, 2 / 3]).round(4).to_dict())

# ---------------- G04 FE / RE ----------------
print("\n=== G04 ===")
try:
    from linearmodels.panel import PanelOLS, RandomEffects
    d3 = df.dropna(subset=["ret_next_w", "size_w", "rmrf_w", "turnover_w"]).copy()
    d3 = d3.set_index(["Stkcd", "year"])
    y = d3["ret_next_w"]; X = d3[["size_w", "rmrf_w", "turnover_w"]]
    fe = PanelOLS(y, X, entity_effects=True).fit(cov_type="clustered", cluster_entity=True)
    re = RandomEffects(y, X).fit()
    print(f"n={int(fe.nobs)} firms={d3.index.get_level_values(0).nunique()}")
    print("FE:\n", fe.params.round(4).to_dict(), "\nse:", fe.std_errors.round(4).to_dict(),
          "\nwithin R2:", round(fe.rsquared_within, 4), "t:", fe.tstats.round(4).to_dict())
    print("RE:\n", re.params.round(4).to_dict(), "\nse:", re.std_errors.round(4).to_dict(), "\nR2:", round(re.rsquared, 4))
    # F: pooled OLS vs FE
    pooled = PanelOLS(y, X, entity_effects=False).fit(cov_type="clustered", cluster_entity=True)
    f_stat = fe.f_pooled
    print("F(pooled vs FE):", round(float(f_stat.stat), 4), "p:", float(f_stat.pval), "df:", f_stat.df, f_stat.df_denom)
    # Hausman
    b_fe = fe.params.values; b_re = re.params.values
    v_fe = fe.cov.values; v_re = re.cov.values
    diff = b_fe - b_re
    dv = v_fe - v_re
    hs = float(diff @ np.linalg.pinv(dv) @ diff)
    hp = float(stats.chi2.sf(hs, len(diff)))
    print(f"Hausman={hs:.2f} df={len(diff)} p={hp:.3g}")
    # 年份 FE 吸收 rmrf_w 的说明验证：rmrf_w 仅随 year 变化
    print("rmrf_w unique per year:", d3.reset_index().groupby('year')['rmrf_w'].nunique().max())
except Exception as e:
    print("linearmodels FE/RE failed:", repr(e))
