# -*- coding: utf-8 -*-
"""准实验工具：断点回归（RDD，局部线性/二次 + 带宽敏感性 + 安慰剂 + 密度检验）与合成控制（SC）。"""
import numpy as np
import pandas as pd
from scipy import optimize, stats

from ..utils import resolve_input_path, safe_relpath, to_jsonable
from . import Param, ToolError, ToolSpec, register
from .data_tools import load_df

import statsmodels.api as sm


def _stars(p):
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return ""
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""


# ============================================================================
# 1. RDD（Sharp Regression Discontinuity）
# ============================================================================
def _rdd_fit(x, y, cutoff, h, kernel="triangular", order=1, cluster=None, covariates=None):
    d = x - cutoff
    mask = np.abs(d) <= h
    if mask.sum() < 10:
        return None
    dm, ym = d[mask], y[mask]
    D = (dm >= 0).astype(float)
    cols = [np.ones(len(dm)), D, dm, D * dm]
    names = ["const", "jump", "slope_left", "slope_diff"]
    if int(order) >= 2:
        cols += [dm ** 2, D * (dm ** 2)]
        names += ["quad_left", "quad_diff"]
    if covariates is not None:
        covm = covariates[mask]
        for j in range(covm.shape[1]):
            cols.append(covm[:, j])
            names.append(f"cov_{j}")
    X = np.column_stack(cols)
    u = np.abs(dm) / h
    if kernel == "triangular":
        w = np.maximum(0.0, 1.0 - u)
    elif kernel == "epanechnikov":
        w = 0.75 * np.maximum(0.0, 1.0 - u ** 2)
    else:
        w = np.ones(len(dm))
    if cluster is not None:
        groups = cluster[mask]
        if len(pd.unique(groups)) < 2:
            groups = None
    else:
        groups = None
    Xdf = pd.DataFrame(X, columns=names)
    yser = pd.Series(ym)
    mod = sm.WLS(yser, Xdf, weights=w)
    if groups is not None:
        fit = mod.fit(cov_type="cluster", cov_kwds={"groups": pd.Series(groups)})
    else:
        fit = mod.fit(cov_type="HC1")
    jump = float(fit.params["jump"]); se = float(fit.bse["jump"])
    t = jump / se if se > 0 else np.nan
    p = float(2 * stats.norm.sf(abs(t))) if se > 0 else None
    return {
        "estimate": jump, "se": se, "t": float(t), "p": p,
        "ci_low": jump - 1.96 * se, "ci_high": jump + 1.96 * se, "stars": _stars(p),
        "n_left": int(((dm < 0)).sum()), "n_right": int(((dm >= 0)).sum()), "n": int(len(dm)),
        "bandwidth": float(h), "kernel": kernel, "order": int(order),
        "cutoff": float(cutoff), "cov_type": "cluster" if groups is not None else "HC1",
        "fit": fit, "names": names,
    }


def _rdd_estimate(ctx, path, y, running, cutoff=0.0, bandwidth=None, kernel="triangular",
                  order=1, cluster=None, covariates=None, n_bins=20, placebo=True,
                  density=True):
    covariates = covariates or []
    cols = [y, running] + list(covariates) + ([cluster] if cluster else [])
    df, abs_path = load_df(ctx, path)
    df = df.copy()
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ToolError("invalid_args", f"数据缺少列 {missing}", hint=f"可用列：{list(df.columns)[:40]}")
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=[y, running]).sort_values(running).reset_index(drop=True)
    if len(df) < 30:
        raise ToolError("data_error", f"有效样本仅 {len(df)} 行，RDD 局部估计不可靠", hint="需要更多断点附近观测")
    x = df[running].astype(float).values
    yv = df[y].astype(float).values
    covm = df[covariates].astype(float).values if covariates else None
    cl = df[cluster].values if cluster else None
    if df[running].nunique() < 10:
        warnings = ["running variable 取值很少（离散），RDD 的连续性假设可能不成立"]
    else:
        warnings = []
    n = len(df)
    if bandwidth is None:
        # Silverman 经验带宽 h = 1.84 * sd(x) * n^(-1/5)
        h = 1.84 * float(np.std(x, ddof=1)) * n ** (-0.2)
        bw_rule = "default: 1.84*sd(x)*n^(-1/5)"
    else:
        h = float(bandwidth)
        bw_rule = "user"
    if h <= 0:
        raise ToolError("invalid_args", "bandwidth 必须为正数")
    main = _rdd_fit(x, yv, float(cutoff), h, kernel, order, cl, covm)
    if main is None:
        raise ToolError("data_error", f"带宽 h={h:.4g} 内观测不足（<10），无法估计", hint="增大 bandwidth 或检查 cutoff 是否在数据范围内")
    fit = main.pop("fit")
    names = main.pop("names")
    main["param_table"] = to_jsonable([
        {"variable": nm, "coef": float(fit.params[nm]), "se": float(fit.bse[nm]),
         "t": float(fit.tvalues[nm]), "p": float(fit.pvalues[nm])}
        for nm in names if nm in fit.params.index
    ])
    main["bandwidth_rule"] = bw_rule
    data = {"path": safe_relpath(abs_path, ctx.workspace), "y": y, "running": running, "cutoff": float(cutoff),
            "main": to_jsonable(main), "covariates": covariates, "n_total": int(n),
            "running_min": float(x.min()), "running_max": float(x.max())}

    # 带宽敏感性
    sens = []
    for mult in (0.5, 0.75, 1.25, 1.5):
        f = _rdd_fit(x, yv, float(cutoff), h * mult, kernel, order, cl, covm)
        if f is None:
            continue
        f.pop("fit", None); f.pop("names", None)
        sens.append(to_jsonable({"bandwidth_mult": mult, "bandwidth": h * mult,
                                 "estimate": f["estimate"], "se": f["se"], "p": f["p"],
                                 "n_left": f["n_left"], "n_right": f["n_right"]}))
    data["bandwidth_sensitivity"] = sens
    if sens:
        ests = [s["estimate"] for s in sens]
        if main["estimate"] > 0 and min(ests) < 0 or main["estimate"] < 0 and max(ests) > 0:
            warnings.append("带宽敏感性：改变带宽后估计值符号发生变化，断点结果不稳健")

    # 分箱均值（全部样本 n_bins 个等宽箱）
    try:
        edges = np.linspace(x.min(), x.max(), int(n_bins) + 1)
        bins = pd.cut(x, bins=edges, include_lowest=True)
        g = pd.DataFrame({"bin": bins, "x": x, "y": yv}).groupby("bin", observed=False).agg(
            x_mean=("x", "mean"), y_mean=("y", "mean"), n=("y", "size"))
        data["binned_means"] = to_jsonable([
            {"bin_mid": float(row["x_mean"]), "y_mean": float(row["y_mean"]), "n": int(row["n"])}
            for _, row in g.iterrows() if row["n"] > 0 and np.isfinite(row["x_mean"])])
    except Exception:
        data["binned_means"] = []

    # 安慰剂断点（25% 与 75% 分位）
    if placebo:
        places = []
        for q in (0.25, 0.75):
            c0 = float(np.quantile(x, q))
            if abs(c0 - cutoff) < 0.25 * h:
                continue
            f = _rdd_fit(x, yv, c0, h, kernel, order, cl, covm)
            if f is None:
                continue
            places.append(to_jsonable({"placebo_cutoff": c0, "quantile": q, "estimate": f["estimate"],
                                       "se": f["se"], "p": f["p"], "n_left": f["n_left"], "n_right": f["n_right"]}))
        data["placebo_cutoffs"] = places
        if any(p["p"] is not None and p["p"] < 0.05 for p in places):
            warnings.append("安慰剂断点检验显著：在非政策阈值处也出现跳跃，提示函数形式/非线性或其他断点问题")

    # 断点附近密度检验（简化版：左右相邻窗口样本数对比）
    if density:
        h_d = 0.25 * h
        nl = int(((x >= cutoff - h_d) & (x < cutoff)).sum())
        nr = int(((x >= cutoff) & (x < cutoff + h_d)).sum())
        if nl > 0 and nr > 0:
            theta = float(np.log(nr / nl))
            se_t = float(np.sqrt(1.0 / nr + 1.0 / nl))
            z = theta / se_t
            data["density_test"] = to_jsonable({
                "window_half_width": h_d, "n_left": nl, "n_right": nr, "log_ratio": theta,
                "se": se_t, "z": float(z), "p": float(2 * stats.norm.sf(abs(z))),
                "note": "简化计数法（非完整 McCrary 局部多项式密度检验）；p<0.05 提示断点处密度跳跃/可能存在操纵"})
            if data["density_test"]["p"] < 0.05:
                warnings.append(f"断点附近密度检验 p={data['density_test']['p']:.4f}：左右密度差异显著，"
                                "需警惕 running variable 被操纵（bunching），RDD 识别有效性受威胁")
        else:
            data["density_test"] = None
    summary = (f"RDD（{y} 在 {running}={cutoff} 处，{kernel} 核，order={order}，h={h:.4g}，{main['cov_type']}）："
               f"断点跳跃 = {main['estimate']:.4f}{main['stars']}，se={main['se']:.4f}，t={main['t']:.3f}，p={main['p']:.4g}，"
               f"95%CI=[{main['ci_low']:.4f}, {main['ci_high']:.4f}]；带宽内左 {main['n_left']} / 右 {main['n_right']}；"
               f"总样本 {n}")
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="rdd_estimate",
    description=("断点回归（Sharp RDD）：在 cutoff 两侧用局部多项式（默认局部线性）+ 核加权 WLS 估计断点跳跃，"
                 "返回跳跃估计、稳健标准误、置信区间、带宽敏感性、安慰剂断点与断点附近密度检验（操纵检验）。"),
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("y", "string", "结果变量列", required=True),
        Param("running", "string", "驱动变量（running variable）列", required=True),
        Param("cutoff", "number", "断点阈值", default=0.0),
        Param("bandwidth", "number", "带宽（默认 1.84*sd(x)*n^(-1/5)）"),
        Param("kernel", "string", "核函数：triangular / epanechnikov / uniform", default="triangular",
              enum=["triangular", "epanechnikov", "uniform"]),
        Param("order", "integer", "局部多项式阶数（1 或 2）", default=1),
        Param("cluster", "string", "聚类列名（可选）"),
        Param("covariates", "array", "额外控制变量数组（可选）"),
        Param("n_bins", "integer", "分箱均值箱数", default=20),
        Param("placebo", "boolean", "是否做安慰剂断点", default=True),
        Param("density", "boolean", "是否做断点密度检验", default=True),
    ],
    handler=_rdd_estimate,
    tags=["causal"],
    output="{main:{estimate,se,t,p,ci_low,ci_high,n_left,n_right,bandwidth,param_table},bandwidth_sensitivity,placebo_cutoffs,binned_means,density_test}",
))


# ============================================================================
# 2. 合成控制（Synthetic Control）
# ============================================================================
def _solve_weights(X1, X0, seed=42):
    """在单纯形上最小化 ||X1 - X0 w||^2（SLSQP，多起点）。"""
    J = X0.shape[1]
    if J == 0:
        return None
    scale = np.sqrt((X1 ** 2).mean()) or 1.0
    X1s, X0s = X1 / scale, X0 / scale

    def obj(w):
        r = X1s - X0s @ w
        return float(r @ r)

    def jac(w):
        return -2.0 * (X0s.T @ (X1s - X0s @ w))

    cons = [{"type": "eq", "fun": lambda w: np.sum(w) - 1.0, "jac": lambda w: np.ones_like(w)}]
    bounds = [(0.0, 1.0)] * J
    rng = np.random.default_rng(seed)
    starts = [np.ones(J) / J] + [rng.dirichlet(np.ones(J)) for _ in range(4)]
    best = None
    for w0 in starts:
        try:
            r = optimize.minimize(obj, w0, jac=jac, method="SLSQP", bounds=bounds, constraints=cons,
                                  options={"maxiter": 500, "ftol": 1e-12})
            w = np.clip(r.x, 0, 1)
            w = w / w.sum()
            val = obj(w)
            if best is None or val < best[1]:
                best = (w, val)
        except Exception:
            continue
    return best[0] if best else None


def _sc_fit(Y1_pre, Y0_pre, sd_scale, seed=42):
    X1 = Y1_pre / sd_scale
    X0 = Y0_pre / sd_scale[:, None]
    return _solve_weights(X1, X0, seed=seed)


def _synthetic_control(ctx, path, unit, time, outcome, treated_unit, treat_time,
                       donors=None, predictor_cols=None, pre_start=None, post_end=None,
                       placebo=True, max_placebo=60):
    df, abs_path = load_df(ctx, path)
    df = df.copy()
    need = [unit, time, outcome] + list(predictor_cols or [])
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise ToolError("invalid_args", f"数据缺少列 {miss}", hint=f"可用列：{list(df.columns)[:40]}")
    df[outcome] = pd.to_numeric(df[outcome], errors="coerce")
    for c in predictor_cols or []:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    if df.duplicated(subset=[unit, time]).any():
        raise ToolError("data_error", f"面板主键 ({unit},{time}) 不重复要求未满足：存在重复行",
                        hint="先用 merge_data 的 validate 检查或去重")
    # 时间统一排序：数值年份/数值时间直接用数值；字符串日期再转 datetime
    tnum = pd.to_numeric(df[time], errors="coerce")
    if pd.api.types.is_numeric_dtype(df[time]) or tnum.notna().all():
        df["_t"] = tnum
        try:
            tt = float(treat_time)
        except Exception:
            raise ToolError("invalid_args", f"treat_time={treat_time!r} 无法解析为数值（时间列为数值型）")
    else:
        tser = pd.to_datetime(df[time], errors="coerce")
        if tser.notna().all():
            df["_t"] = tser
            try:
                tt = pd.Timestamp(treat_time)
            except Exception:
                raise ToolError("invalid_args", f"treat_time={treat_time!r} 无法解析为日期")
        else:
            df["_t"] = df[time].astype(str)
            tt = str(treat_time)
    treated_unit_str = df.loc[df[unit].astype(str) == str(treated_unit), unit]
    if treated_unit_str.empty:
        raise ToolError("invalid_args", f"找不到处理单位 {treated_unit!r}", hint=f"可用单位示例：{df[unit].dropna().unique()[:10].tolist()}")
    df["_u"] = df[unit].astype(str)
    treated_key = str(treated_unit)
    if donors:
        donor_keys = [str(x) for x in donors if str(x) != treated_key]
    else:
        donor_keys = [u for u in df["_u"].dropna().unique().tolist() if u != treated_key]
    wide_y = df.pivot_table(index="_t", columns="_u", values=outcome, aggfunc="first").sort_index()
    if treated_key not in wide_y.columns:
        raise ToolError("data_error", "处理单位无结果数据")
    if pre_start is not None:
        ps = pd.Timestamp(pre_start) if isinstance(wide_y.index, pd.DatetimeIndex) else pre_start
        wide_y = wide_y[wide_y.index >= ps]
    if post_end is not None:
        pe = pd.Timestamp(post_end) if isinstance(wide_y.index, pd.DatetimeIndex) else post_end
        wide_y = wide_y[wide_y.index <= pe]
    pre_mask = wide_y.index < tt
    post_mask = wide_y.index >= tt
    if pre_mask.sum() < 4:
        raise ToolError("data_error", f"处理前只有 {int(pre_mask.sum())} 期，合成控制至少需要 4 期以上（建议≥8）",
                        hint="检查 treat_time 与时间范围")
    if post_mask.sum() < 1:
        raise ToolError("data_error", "处理后期没有观测", hint="检查 treat_time")
    # 处理单位必须完整
    if wide_y[treated_key].isna().any():
        raise ToolError("data_error", "处理单位在样本期存在缺失值，无法构造合成控制",
                        hint="先补齐/截断处理单位样本期，或检查 pre_start/post_end")
    donor_y = wide_y[[d for d in donor_keys if d in wide_y.columns]].copy()
    donor_y = donor_y.dropna(axis=1, how="any")
    excluded = [d for d in donor_keys if d not in donor_y.columns]
    if donor_y.shape[1] < 3:
        raise ToolError("data_error", f"可用对照单位仅 {donor_y.shape[1]} 个（需≥3）",
                        hint="放宽 pre_start/post_end 或减少缺失的对照单位")
    Y1 = wide_y[treated_key].astype(float)
    pre = np.asarray(pre_mask, dtype=bool).reshape(-1)
    post = np.asarray(post_mask, dtype=bool).reshape(-1)
    Y1_pre = Y1[pre].values
    Y0_pre = donor_y[pre].values
    sd_scale = np.std(Y0_pre, axis=1, ddof=1)
    sd_scale[sd_scale < 1e-12] = 1.0
    w = _sc_fit(Y1_pre, Y0_pre, sd_scale, seed=42)

    def fit_metrics(wv, y1_pre, y0_pre, y1_post, y0_post, sd_s):
        syn_pre = y0_pre @ wv
        syn_post = y0_post @ wv
        gap_pre = y1_pre - syn_pre
        gap_post = y1_post - syn_post
        pre_mspe = float(np.mean(gap_pre ** 2))
        pre_rmspe = float(np.sqrt(pre_mspe))
        post_rmspe = float(np.sqrt(np.mean(gap_post ** 2)))
        sst = float(np.sum((y1_pre - y1_pre.mean()) ** 2))
        r2 = float(1 - np.sum(gap_pre ** 2) / sst) if sst > 0 else None
        ratio = float(post_rmspe / pre_rmspe) if pre_rmspe > 1e-12 else None
        return {"pre_rmspe": pre_rmspe, "post_rmspe": post_rmspe, "ratio": ratio,
                "pre_r2": r2, "pre_gap": gap_pre, "post_gap": gap_post, "syn_all": np.concatenate([syn_pre, syn_post])}

    met = fit_metrics(w, Y1_pre, Y0_pre, Y1[post].values, donor_y[post].values, sd_scale)
    weights_tbl = sorted([{"unit": d, "weight": float(wv)} for d, wv in zip(donor_y.columns, w)],
                         key=lambda x: -x["weight"])
    gaps_post = met["post_gap"]
    # 处理前：保留最近 8 期；处理后：全部
    pre_idx = np.where(pre)[0]
    pre_show = pre_idx[-8:] if len(pre_idx) > 8 else pre_idx
    syn_full = donor_y.values @ w
    series = []
    for i in list(pre_show) + list(np.where(post)[0]):
        tval = wide_y.index[i]
        tstr = tval.strftime("%Y-%m-%d") if hasattr(tval, "strftime") else str(tval)
        series.append({"time": tstr, "period": "pre" if pre[i] else "post",
                       "actual": float(Y1.iloc[i]), "synthetic": float(syn_full[i]), "gap": float(Y1.iloc[i] - syn_full[i])})

    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "unit": unit, "time": time, "outcome": outcome,
        "treated_unit": treated_key, "treat_time": str(tt), "n_pre": int(pre.sum()), "n_post": int(post.sum()),
        "n_donors": int(donor_y.shape[1]), "excluded_donors_incomplete": excluded[:15],
        "pre_rmspe": met["pre_rmspe"], "post_rmspe": met["post_rmspe"], "ratio_post_pre_rmspe": met["ratio"],
        "pre_r2": met["pre_r2"],
        "post_mean_gap": float(np.mean(gaps_post)), "post_mean_actual": float(np.mean(Y1[post].values)),
        "post_mean_synthetic": float(np.mean(donor_y[post].values @ w)),
        "weights": weights_tbl[:12], "n_positive_weights": int((w > 1e-4).sum()),
        "effective_n_donors": float(1.0 / np.sum(w ** 2)) if np.sum(w ** 2) > 0 else None,
        "series": series,
    }
    warnings = []
    if met["pre_r2"] is not None and met["pre_r2"] < 0.8:
        warnings.append(f"处理前拟合 R²={met['pre_r2']:.3f} 偏低，合成单位未能很好复现处理前路径，事后差异可能反映拟合不足")
    if met["ratio"] is not None and met["ratio"] < 2:
        warnings.append(f"post/pre RMSPE 比仅 {met['ratio']:.2f}，事后偏离相对处理前拟合误差不够突出")
    if wide_y.shape[0] < 15:
        warnings.append(f"总期数仅 {wide_y.shape[0]}，合成控制对处理前时期长度较敏感")
    # 安慰剂：空间安慰剂（对每个对照单位伪处理，重新用其余对照拟合）
    if placebo and donor_y.shape[1] >= 4:
        pool = list(donor_y.columns)
        if len(pool) > int(max_placebo):
            # 优先保留与处理单位处理前相关性高的对照，再截断
            corr = [np.corrcoef(donor_y[d].values[pre], Y1.values[pre])[0, 1] if donor_y[d].values[pre].std() > 0 else -1 for d in pool]
            pool = [d for _, d in sorted(zip(corr, pool), reverse=True)[:int(max_placebo)]]
        ratios = []
        for d in pool:
            others = [o for o in pool if o != d]
            if len(others) < 3:
                continue
            y0p = donor_y[others].values
            try:
                wp = _sc_fit(donor_y[d].values[pre], y0p[pre], sd_scale, seed=7)
                if wp is None:
                    continue
                m = fit_metrics(wp, donor_y[d].values[pre], y0p[pre], donor_y[d].values[post], y0p[post], sd_scale)
                if m["ratio"] is not None and np.isfinite(m["ratio"]):
                    ratios.append(float(m["ratio"]))
            except Exception:
                continue
        if ratios and met["ratio"] is not None:
            better = sum(1 for r in ratios if r >= met["ratio"])
            pval = float(better / len(ratios))
            data["placebo"] = {
                "n_placebos": len(ratios), "treated_ratio": met["ratio"],
                "placebo_ratio_median": float(np.median(ratios)),
                "placebo_ratio_p90": float(np.quantile(ratios, 0.90)),
                "rank": int(better + 1), "p_value": pval,
                "note": "p 值 = 安慰剂中 post/pre RMSPE 比 ≥ 处理单位的比例（越小越显著）",
            }
            if pval > 0.10:
                warnings.append(f"空间安慰剂检验 p={pval:.3f}（{len(ratios)} 个安慰剂）：处理单位的 post/pre RMSPE 比不够突出，"
                                "合成控制效应不显著")
        else:
            data["placebo"] = None
    data["method_note"] = ("在单纯形约束（w>=0, Σw=1）下最小化处理前结果路径的加权均方误差（按各期对照横截面标准差缩放）；"
                           "效应为处理后实际值与合成值之差；推断依赖安慰剂检验而非传统 t 检验")
    summary = (f"合成控制（处理单位={treated_key}，处理时点={tt}，处理前 {int(pre.sum())} 期/处理后 {int(post.sum())} 期，"
               f"对照池 {donor_y.shape[1]}）：处理前 RMSPE={met['pre_rmspe']:.4g}，R²={met['pre_r2']}；"
               f"处理后平均 gap={np.mean(gaps_post):.4g}，post/pre RMSPE 比={met['ratio']}；"
               + (f"安慰剂 p={data['placebo']['p_value']:.3f}（排名 {data['placebo']['rank']}/{data['placebo']['n_placebos']}）"
                  if data.get("placebo") else "未做安慰剂"))
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="synthetic_control",
    description=("合成控制法：用对照单位加权构造处理单位的反事实路径（单纯形约束，最小化处理前结果路径误差），"
                 "返回权重、处理前拟合、处理后平均 gap 与 post/pre RMSPE 比，以及空间安慰剂检验。"),
    params=[
        Param("path", "string", "面板数据路径（unit, time, outcome）", required=True),
        Param("unit", "string", "单位标识列", required=True),
        Param("time", "string", "时间列", required=True),
        Param("outcome", "string", "结果变量列", required=True),
        Param("treated_unit", "string", "处理单位取值", required=True),
        Param("treat_time", "string", "处理期（time 取值；处理前 = time < treat_time）", required=True),
        Param("donors", "array", "对照池单位数组（可选，默认除处理单位外全部）"),
        Param("predictor_cols", "array", "额外预测变量列（可选；当前版本以处理前结果路径为匹配变量）"),
        Param("pre_start", "string", "处理前窗口起点（可选）"),
        Param("post_end", "string", "处理后窗口终点（可选）"),
        Param("placebo", "boolean", "是否做空间安慰剂检验", default=True),
    ],
    handler=_synthetic_control,
    tags=["causal"],
    output="{treated_unit,treat_time,n_pre,n_post,n_donors,pre_rmspe,post_rmspe,ratio_post_pre_rmspe,pre_r2,post_mean_gap,weights,series,placebo}",
))
