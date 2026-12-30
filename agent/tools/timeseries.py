# -*- coding: utf-8 -*-
"""时间序列工具：平稳性/自相关诊断、协整与误差修正、VAR/Granger 因果、GARCH 波动率建模。"""
import warnings as _warnings

import numpy as np
import pandas as pd
from scipy import stats

from ..utils import resolve_input_path, safe_relpath, to_jsonable
from . import Param, ToolError, ToolSpec, register
from .data_tools import load_df

with _warnings.catch_warnings():
    _warnings.simplefilter("ignore")
    import statsmodels.api as sm
    from statsmodels.tsa.stattools import adfuller, kpss, coint, acf, pacf
    from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch
    from statsmodels.tsa.api import VAR


def _load_ts(ctx, path, date, columns):
    df, abs_path = load_df(ctx, path)
    df = df.copy()
    missing = [c for c in [date] + list(columns) if c not in df.columns]
    if missing:
        raise ToolError("invalid_args", f"数据缺少列 {missing}", hint=f"可用列：{list(df.columns)[:40]}")
    df[date] = pd.to_datetime(df[date], errors="coerce")
    for c in columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=[date]).sort_values(date).reset_index(drop=True)
    return df, abs_path


def _ljungbox_p(x, lag=10):
    x = pd.Series(x).dropna().astype(float)
    if len(x) <= lag + 5:
        return None, None
    try:
        with _warnings.catch_warnings():
            _warnings.simplefilter("ignore")
            r = acorr_ljungbox(x, lags=[lag], return_df=True)
            return float(r["lb_stat"].iloc[0]), float(r["lb_pvalue"].iloc[0])
    except Exception:
        return None, None


# ============================================================================
# 1. 平稳性与自相关诊断
# ============================================================================
def _ts_diagnostics(ctx, path, date, columns, tests=None, maxlag=None, regression="c"):
    tests = tests or ["adf", "kpss", "ljungbox"]
    df, abs_path = _load_ts(ctx, path, date, columns)
    records = []
    warnings = []
    for col in columns:
        s = df[col].dropna().astype(float)
        n = int(len(s))
        if n < 30:
            warnings.append(f"列 {col} 有效样本仅 {n}，单位根检验功效很低")
            if n < 12:
                continue
        rec = {"variable": col, "n": n, "start": df[date].min().strftime("%Y-%m-%d"),
               "end": df[date].max().strftime("%Y-%m-%d"), "mean": float(s.mean()), "sd": float(s.std(ddof=1))}
        if "adf" in tests:
            try:
                with _warnings.catch_warnings():
                    _warnings.simplefilter("ignore")
                    a = adfuller(s, maxlag=maxlag, regression=regression, autolag="AIC")
                    ad = adfuller(s.diff().dropna(), maxlag=maxlag, regression=regression, autolag="AIC")
                rec["adf_stat"] = float(a[0]); rec["adf_p"] = float(a[1]); rec["adf_lags"] = int(a[2])
                rec["adf_diff_stat"] = float(ad[0]); rec["adf_diff_p"] = float(ad[1])
                if rec["adf_p"] <= 0.05:
                    rec["integration_order"] = 0
                elif rec["adf_diff_p"] <= 0.05:
                    rec["integration_order"] = 1
                else:
                    rec["integration_order"] = 2
            except Exception as e:  # noqa: BLE001
                rec["adf_error"] = str(e)
        if "kpss" in tests:
            try:
                with _warnings.catch_warnings():
                    _warnings.simplefilter("ignore")
                    k = kpss(s, regression="c", nlags="auto")
                rec["kpss_stat"] = float(k[0]); rec["kpss_p"] = float(k[1]); rec["kpss_lags"] = int(k[2])
                rec["kpss_reject_5pct"] = bool(k[1] < 0.05)
            except Exception as e:  # noqa: BLE001
                rec["kpss_error"] = str(e)
        if "ljungbox" in tests:
            q10, p10 = _ljungbox_p(s, 10)
            q2, p2 = _ljungbox_p(s ** 2, 10)
            rec["lb_q10_stat"] = q10; rec["lb_q10_p"] = p10
            rec["lb2_q10_stat"] = q2; rec["lb2_q10_p"] = p2
            try:
                with _warnings.catch_warnings():
                    _warnings.simplefilter("ignore")
                    ac = acf(s, nlags=5, fft=False)
                rec["acf_1_5"] = [float(x) for x in ac[1:6]]
            except Exception:
                pass
        records.append(to_jsonable(rec))
    if not records:
        raise ToolError("data_error", "没有可诊断的序列（样本不足）")
    data = {"path": safe_relpath(abs_path, ctx.workspace), "regression": regression,
            "tests": tests, "records": records}
    parts = []
    for r in records:
        bits = [f"{r['variable']} (n={r['n']})"]
        if "adf_p" in r:
            bits.append(f"ADF={r['adf_stat']:.3f} (p={r['adf_p']:.4g})")
        if "adf_diff_p" in r:
            bits.append(f"ΔADF p={r['adf_diff_p']:.4g}")
        if "kpss_p" in r:
            bits.append(f"KPSS={r['kpss_stat']:.3f} (p={r['kpss_p']:.4g})")
        if "lb_q10_p" in r:
            bits.append(f"LB(10) p={r['lb_q10_p']:.4g}; LB² p={r['lb2_q10_p']}")
        bits.append(f"阶数≈I({r.get('integration_order', '?')})")
        parts.append("，".join(bits))
    return {"ok": True, "data": to_jsonable(data), "summary": "；".join(parts), "warnings": warnings}


register(ToolSpec(
    name="ts_diagnostics",
    description="时间序列诊断：ADF 单位根（含一阶差分）、KPSS 平稳性、Ljung-Box 自相关（水平与平方）、ACF，判断单整阶数。",
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("date", "string", "日期列名", required=True),
        Param("columns", "array", "待检验的序列列名数组", required=True),
        Param("tests", "array", "检验集合：adf / kpss / ljungbox", default=["adf", "kpss", "ljungbox"]),
        Param("maxlag", "integer", "ADF 最大滞后（默认 AIC 自动选择，可选）"),
        Param("regression", "string", "ADF/KPSS 设定：c（带常数）或 ct（带趋势）或 n", default="c", enum=["c", "ct", "n"]),
    ],
    handler=_ts_diagnostics,
    tags=["timeseries"],
    output="{records:[{variable,n,adf_stat,adf_p,adf_diff_p,kpss_stat,kpss_p,lb_q10_p,lb2_q10_p,integration_order,acf_1_5}]}",
))


# ============================================================================
# 2. 协整与误差修正（Engle-Granger）
# ============================================================================
def _cointegration_test(ctx, path, date, y, x, trend="c", maxlag=None, ecm=True):
    df, abs_path = _load_ts(ctx, path, date, [y, x])
    d = df.dropna(subset=[y, x]).sort_values(date).reset_index(drop=True)
    if len(d) < 40:
        raise ToolError("data_error", f"有效样本仅 {len(d)} 期，协整检验功效不足", hint="至少需要约 40 期以上")
    yv = d[y].astype(float).values
    xv = d[x].astype(float).values
    with _warnings.catch_warnings():
        _warnings.simplefilter("ignore")
        stat, p, crit = coint(yv, xv, trend=trend, maxlag=maxlag, autolag="aic")
    crit_vals = [float(x) for x in np.asarray(crit).reshape(-1)]
    X = sm.add_constant(xv)
    ols = sm.OLS(yv, X).fit()
    alpha, beta = float(ols.params[0]), float(ols.params[1])
    resid = yv - (alpha + beta * xv)
    with _warnings.catch_warnings():
        _warnings.simplefilter("ignore")
        adu = adfuller(resid, regression="c", autolag="AIC")
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "y": y, "x": x, "n": int(len(d)),
        "start": d[date].min().strftime("%Y-%m-%d"), "end": d[date].max().strftime("%Y-%m-%d"),
        "cointegrating_alpha": alpha, "cointegrating_beta": beta,
        "eg_stat": float(stat), "eg_p": float(p),
        "crit_1pct": crit_vals[0], "crit_5pct": crit_vals[1] if len(crit_vals) > 1 else None,
        "crit_10pct": crit_vals[2] if len(crit_vals) > 2 else None,
        "resid_adf_stat": float(adu[0]), "resid_adf_p": float(adu[1]), "resid_adf_lags": int(adu[2]),
        "reject_no_cointegration_5pct": bool(p < 0.05),
    }
    if ecm:
        dy = np.diff(yv); dx = np.diff(xv); lag_resid = resid[:-1]
        Xe = sm.add_constant(np.column_stack([lag_resid, dx]))
        ecm_fit = sm.OLS(dy, Xe).fit()
        gamma = float(ecm_fit.params[1])
        data["ecm_gamma"] = gamma
        data["ecm_gamma_se"] = float(ecm_fit.bse[1])
        data["ecm_gamma_t"] = float(ecm_fit.tvalues[1])
        data["ecm_gamma_p"] = float(ecm_fit.pvalues[1])
        data["ecm_dx_coef"] = float(ecm_fit.params[2])
        data["half_life"] = float(np.log(0.5) / np.log(1 + gamma)) if -2 < gamma < 0 else None
    warnings = []
    if 0 < data["eg_p"] < 0.10:
        warnings.append("协整检验 p 值位于 0.05–0.10 边缘区间，结论对样本期/滞后阶数敏感，应报告稳健性")
    summary = (f"Engle-Granger 协整检验（{y} 对 {x}，N={data['n']}）：EG stat={data['eg_stat']:.3f}，p={data['eg_p']:.4f}；"
               f"协整向量 y = {alpha:.4f} + {beta:.4f}·{x}；残差 ADF p={data['resid_adf_p']:.4g}；"
               + (f"ECM 调整系数 γ={data['ecm_gamma']:.4f} (t={data['ecm_gamma_t']:.3f})，半衰期≈{data['half_life']:.2f} 期"
                  if data.get("ecm_gamma") is not None else ""))
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="cointegration_test",
    description="Engle-Granger 协整检验（两变量），返回 EG 统计量/p 值/临界值、OLS 协整向量、残差 ADF、误差修正模型调整系数 γ 与半衰期。",
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("date", "string", "日期列名", required=True),
        Param("y", "string", "被解释变量（I(1) 序列）", required=True),
        Param("x", "string", "解释变量（I(1) 序列）", required=True),
        Param("trend", "string", "确定性趋势设定：c / ct / n", default="c", enum=["c", "ct", "n"]),
        Param("maxlag", "integer", "ADF 最大滞后（默认自动）"),
        Param("ecm", "boolean", "是否估计误差修正模型", default=True),
    ],
    handler=_cointegration_test,
    tags=["timeseries"],
    output="{n,cointegrating_alpha,cointegrating_beta,eg_stat,eg_p,crit_5pct,resid_adf_p,ecm_gamma,ecm_gamma_t,half_life}",
))


# ============================================================================
# 3. VAR 与 Granger 因果
# ============================================================================
def _var_granger(ctx, path, date, columns, maxlag=8, ic="aic"):
    columns = list(columns)
    if len(columns) < 2:
        raise ToolError("invalid_args", "VAR 至少需要 2 个序列", hint="例如 columns=[\"d_y10\",\"d_y2\",\"d_vix\"]")
    df, abs_path = _load_ts(ctx, path, date, columns)
    d = df.dropna(subset=columns).sort_values(date).reset_index(drop=True)
    T = len(d)
    if T < 40:
        raise ToolError("data_error", f"有效样本仅 {T} 期，VAR 估计不可靠", hint="至少需要约 40 期以上")
    ml = max(1, min(int(maxlag), max(1, T // 10)))
    model = VAR(d[columns].astype(float))
    try:
        sel = model.select_order(maxlags=ml)
        val = sel.aic if ic == "aic" else sel.bic
        if np.ndim(val) == 0:
            p_raw = int(val)  # 新版 statsmodels 直接返回所选阶数
        else:
            p_raw = int(np.nanargmin(np.asarray(val, dtype=float)))
        p_opt = max(p_raw, 1)
    except Exception:
        p_raw, p_opt = None, 1
    data_lag_note = f"{ic} 准则原始选择阶数={p_raw}；回归至少使用 1 阶" if p_raw == 0 else ""
    res = model.fit(p_opt)
    rows = []
    for caused in columns:
        for causing in columns:
            if caused == causing:
                continue
            try:
                wt = res.test_causality(caused=caused, causing=[causing], kind="f")
                stat = float(getattr(wt, "test_statistic", np.nan))
                pv = float(getattr(wt, "pvalue", np.nan))
                df1 = getattr(wt, "df", None)
                dfd = getattr(wt, "df_denom", None)
                rows.append(to_jsonable({
                    "caused": caused, "causing": causing, "f_stat": stat, "p": pv,
                    "df_num": int(df1) if df1 is not None and np.isscalar(df1) else None,
                    "df_denom": float(dfd) if dfd is not None and np.isscalar(dfd) else None,
                    "reject_5pct": bool(pv < 0.05),
                }))
            except Exception as e:  # noqa: BLE001
                rows.append({"caused": caused, "causing": causing, "error": str(e)})
    # 伴随矩阵特征值（模 < 1 表示稳定）；比 statsmodels 的 roots 更不易误读
    try:
        k = len(columns)
        comp = np.zeros((k * p_opt, k * p_opt))
        comp[:k, :] = np.hstack([np.asarray(res.coefs[i]) for i in range(p_opt)])
        if p_opt > 1:
            comp[k:, :-k] = np.eye(k * (p_opt - 1))
        eigs = np.linalg.eigvals(comp)
        max_eig = float(np.max(np.abs(eigs)))
    except Exception:
        max_eig = None
    stable = bool(res.is_stable(verbose=False))
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "columns": columns, "n": T,
        "start": d[date].min().strftime("%Y-%m-%d"), "end": d[date].max().strftime("%Y-%m-%d"),
        "maxlag": ml, "selected_lag": p_opt, "ic": ic, "lag_selection_note": data_lag_note,
        "aic": float(res.aic), "bic": float(res.bic),
        "stable": stable, "max_companion_eigenvalue": max_eig,
        "granger_tests": rows,
    }
    sig = [f"{r['causing']}→{r['caused']} F={r['f_stat']:.3f}, p={r['p']:.4g}" for r in rows if r.get("reject_5pct")]
    summary = (f"VAR({p_opt})（{columns}，T={T}，{ic} 选阶）：稳定={stable}，最大伴随特征值模={max_eig}；"
               f"5% 显著的 Granger 因果关系：" + ("；".join(sig) if sig else "无"))
    warnings = []
    if not stable:
        warnings.append("VAR 特征根存在单位圆上/外（不稳定），Granger 因果检验的常规推断可能失效；考虑差分或协整 VECM")
    if max_eig is not None and max_eig > 0.98:
        warnings.append(f"最大伴随特征值模 {max_eig:.4f} 接近 1，系统持续性很强")
    if p_raw == 0:
        warnings.append("信息准则选择滞后 0 阶（变量月度变化近似白噪声），本工具按至少 1 阶估计 VAR(1)")
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="var_granger",
    description="VAR 模型：按 AIC/BIC 选择滞后阶数并拟合，输出稳定性（特征根）、AIC/BIC 与所有变量两两的 Granger 因果 F 检验。",
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("date", "string", "日期列名", required=True),
        Param("columns", "array", "VAR 变量数组（>=2 个）", required=True),
        Param("maxlag", "integer", "最大候选滞后阶数", default=8),
        Param("ic", "string", "滞后选择准则：aic / bic", default="aic", enum=["aic", "bic"]),
    ],
    handler=_var_granger,
    tags=["timeseries"],
    output="{selected_lag,stable,max_root_modulus,aic,bic,granger_tests:[{caused,causing,f_stat,p,reject_5pct}]}",
))


# ============================================================================
# 4. GARCH 波动率模型
# ============================================================================
def _garch_model(ctx, path, date, ret, p=1, q=1, mean="constant", dist="t",
                 start=None, end=None, scale=100.0):
    df, abs_path = _load_ts(ctx, path, date, [ret])
    d = df.dropna(subset=[ret]).sort_values(date)
    if start:
        d = d[d[date] >= pd.Timestamp(start)]
    if end:
        d = d[d[date] <= pd.Timestamp(end)]
    y = d[ret].astype(float) * float(scale)
    if len(y) < 100:
        raise ToolError("data_error", f"有效样本仅 {len(y)} 期，GARCH 估计不可靠", hint="至少需要约 100 期以上")
    try:
        from arch import arch_model
    except Exception as e:  # noqa: BLE001
        raise ToolError("dependency_missing", f"缺少 arch 库：{e}", hint="pip install arch")
    with _warnings.catch_warnings():
        _warnings.simplefilter("ignore")
        am = arch_model(y.values, mean=mean, vol="Garch", p=int(p), q=int(q), dist=dist, rescale=False)
        res = am.fit(disp="off", show_warning=False)
    params = {str(k): float(v) for k, v in res.params.items()}
    alpha_sum = sum(v for k, v in params.items() if k.startswith("alpha["))
    beta_sum = sum(v for k, v in params.items() if k.startswith("beta["))
    persistence = float(alpha_sum + beta_sum)
    omega = params.get("omega")
    uncond_var_scaled = omega / (1 - persistence) if (omega is not None and persistence < 1) else None
    # scaled 方差（scale^2 倍）→ 还原为小数收益方差
    uncond_var_dec = uncond_var_scaled / (scale ** 2) if uncond_var_scaled is not None else None
    uncond_vol_ann_pct = float(np.sqrt(uncond_var_dec * 252) * 100) if uncond_var_dec else None
    resid = pd.Series(res.std_resid).dropna()
    _, lb_resid_p = _ljungbox_p(resid, 10)
    _, lb_resid2_p = _ljungbox_p(resid ** 2, 10)
    try:
        with _warnings.catch_warnings():
            _warnings.simplefilter("ignore")
            arch_stat, arch_p, _, _ = het_arch(resid.values, nlags=10)
    except Exception:
        arch_stat, arch_p = None, None
    freq_note = "scale=100：模型对 100×收益率拟合，omega 单位为 (%^2)；alpha/beta/persistence 与量纲无关"
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "ret": ret, "model": f"GARCH({p},{q})-{dist}",
        "mean": mean, "n": int(len(y)), "scale": float(scale),
        "start": d[date].min().strftime("%Y-%m-%d"), "end": d[date].max().strftime("%Y-%m-%d"),
        "mu": params.get("mu", params.get("Constant")), "omega": omega,
        "alpha": [params.get(f"alpha[{i}]") for i in range(1, int(p) + 1)],
        "beta": [params.get(f"beta[{i}]") for i in range(1, int(q) + 1)],
        "alpha_sum": alpha_sum, "beta_sum": beta_sum, "persistence": persistence,
        "half_life_days": float(np.log(0.5) / np.log(persistence)) if 0 < persistence < 1 else None,
        "nu": params.get("nu"),
        "unconditional_annualized_vol_pct": uncond_vol_ann_pct,
        "loglik": float(res.loglikelihood), "aic": float(res.aic), "bic": float(res.bic),
        "lb_resid_q10_p": lb_resid_p, "lb_resid2_q10_p": lb_resid2_p,
        "arch_lm_stat": float(arch_stat) if arch_stat is not None else None,
        "arch_lm_p": float(arch_p) if arch_p is not None else None,
        "params": params, "notes": freq_note,
    }
    warnings = []
    if persistence >= 1:
        warnings.append("alpha+beta ≥ 1：波动率过程非平稳（IGARCH 边界），长期方差不存在，需谨慎解释持续性")
    if lb_resid2_p is not None and lb_resid2_p < 0.05:
        warnings.append(f"标准化残差平方仍存在显著自相关（Ljung-Box p={lb_resid2_p:.4f}），GARCH 设定可能不足")
    if dist == "t" and data.get("nu") is not None and data["nu"] <= 4:
        warnings.append(f"t 分布自由度 ν={data['nu']:.2f} ≤ 4，尾部极厚")
    summary = (f"{data['model']}（N={data['n']}）：omega={omega:.4f}，alpha={alpha_sum:.4f}，beta={beta_sum:.4f}，"
               f"persistence={persistence:.4f}，半衰期≈{data['half_life_days']} 天；"
               f"年化无条件波动≈{uncond_vol_ann_pct:.2f}%；对数似然={data['loglik']:.2f}，AIC={data['aic']:.2f}；"
               f"LB²(10) p={lb_resid2_p}")
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="garch_model",
    description="GARCH(p,q) 波动率模型（arch 库）：支持正态/t 分布，返回 omega、alpha、beta、持续性、半衰期、年化无条件波动、AIC/BIC、标准化残差与残差平方的 Ljung-Box 与 ARCH-LM 检验。",
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("date", "string", "日期列名", required=True),
        Param("ret", "string", "收益率列名（小数收益，如 0.01 表示 1%）", required=True),
        Param("p", "integer", "ARCH 阶数", default=1),
        Param("q", "integer", "GARCH 阶数", default=1),
        Param("mean", "string", "均值方程：constant / zero / AR", default="constant", enum=["constant", "zero", "AR"]),
        Param("dist", "string", "分布：normal / t / skewt", default="t", enum=["normal", "t", "skewt"]),
        Param("start", "string", "起始日期（可选）"),
        Param("end", "string", "结束日期（可选）"),
    ],
    handler=_garch_model,
    tags=["timeseries"],
    output="{model,n,mu,omega,alpha,beta,persistence,half_life_days,unconditional_annualized_vol_pct,loglik,aic,bic,lb_resid2_q10_p,arch_lm_p}",
))
