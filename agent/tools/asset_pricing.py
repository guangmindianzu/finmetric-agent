# -*- coding: utf-8 -*-
"""资产定价与事件研究工具：因子回归（CAPM/FF3/FF5/Carhart+HAC）、Fama-MacBeth 两步回归、事件研究(CAR)。"""
import numpy as np
import pandas as pd
from scipy import stats

from ..utils import resolve_input_path, safe_relpath, to_jsonable
from . import Param, ToolError, ToolSpec, register
from .data_tools import load_df

import statsmodels.api as sm


def _to_date(s):
    return pd.to_datetime(s, errors="coerce")


def _fmt_row(r):
    return f"{r['variable']}={r['coef']:.4g}{r.get('stars','')} (se={r['se']:.4g}, p={r['p']:.4g})"


def _stars(p):
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return ""
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""


# ============================================================================
# 1. 因子回归：超额收益对因子暴露 + 截距 alpha
# ============================================================================
def _factor_regression(ctx, path, date, ret, factors, factor_data=None, where=None,
                       start=None, end=None, cov_type="HAC", nw_lags=None, excess=None,
                       annualize=True):
    warnings = []
    df, abs_path = load_df(ctx, path)
    df = df.copy()
    df[date] = _to_date(df[date])
    if df[date].isna().any():
        warnings.append(f"日期列有 {int(df[date].isna().sum())} 行无法解析，已剔除")
    if where:
        try:
            df = df.query(str(where))
        except Exception as e:
            raise ToolError("invalid_args", f"where 条件 `{where}` 无法执行：{e}",
                            hint="使用 pandas query 语法，如 \"portfolio == 'SMALL LoBM'\"")
    if len(df) == 0:
        raise ToolError("data_error", f"where=`{where}` 筛选后没有数据", hint="检查筛选条件与取值")
    need = [ret] + ([c for c in factors if factor_data is None]) + (["rf"] if factor_data is None else [])
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ToolError("invalid_args", f"{path} 中缺少列 {missing}", hint=f"可用列：{list(df.columns)[:40]}")
    df[ret] = pd.to_numeric(df[ret], errors="coerce")

    if factor_data:
        fdf, fpath = load_df(ctx, factor_data)
        fdf = fdf.copy()
        fdf[date] = _to_date(fdf[date])
        miss_f = [c for c in factors if c not in fdf.columns]
        if miss_f:
            raise ToolError("invalid_args", f"{factor_data} 中缺少因子列 {miss_f}", hint=f"可用列：{list(fdf.columns)}")
        keep = [date] + factors + (["rf"] if "rf" in fdf.columns and "rf" not in factors else [])
        fdf = fdf[keep].dropna(subset=[date]).drop_duplicates(subset=[date], keep="last")
        df = df.merge(fdf, on=date, how="left")
        if df[factors].isna().any().any():
            warnings.append("部分日期无法匹配到因子数据，已剔除这些观测")
    for c in factors + (["rf"] if "rf" in df.columns else []):
        if c in df.columns and c not in factors:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        elif c in factors:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=[date, ret] + factors)
    df = df.sort_values(date)
    if start:
        df = df[df[date] >= pd.Timestamp(start)]
    if end:
        df = df[df[date] <= pd.Timestamp(end)]
    if len(df) < len(factors) + 5:
        raise ToolError("data_error", f"有效样本仅 {len(df)} 期，不足以估计 {len(factors)} 个因子",
                        hint="检查 where、起止日期、缺失值或缩短因子列表")

    if excess is None:
        excess = ("rf" in df.columns) and ("rf" not in factors)
    if excess and "rf" not in df.columns:
        raise ToolError("invalid_args", "excess=True 但数据中没有无风险利率列 rf",
                        hint="提供含 rf 的 factor_data，或设 excess=false")
    y = df[ret].astype(float) - (df["rf"].astype(float) if excess else 0.0)
    X = sm.add_constant(df[list(factors)].astype(float), has_constant="add")
    T = len(df)
    # 推断频率
    diffs = df[date].diff().dt.days.dropna()
    med = float(diffs.median()) if len(diffs) else 30.0
    if med <= 4:
        freq_name, periods_per_year = "daily", 252
    elif med <= 10:
        freq_name, periods_per_year = "weekly", 52
    else:
        freq_name, periods_per_year = "monthly", 12
    if cov_type == "HAC":
        lags = int(nw_lags) if nw_lags is not None else int(np.floor(4 * (T / 100.0) ** (2.0 / 9.0)))
        lags = max(lags, 1)
        res = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    elif cov_type == "HC1":
        lags = None
        res = sm.OLS(y, X).fit(cov_type="HC1")
    else:
        lags = None
        res = sm.OLS(y, X).fit()

    ci = res.conf_int()
    table = []
    alpha_ann = None
    for name in res.params.index:
        p = float(res.pvalues[name])
        row = {"variable": "alpha" if name == "const" else str(name),
               "raw_name": str(name), "coef": float(res.params[name]), "se": float(res.bse[name]),
               "t": float(res.tvalues[name]), "p": p,
               "ci_low": float(ci.loc[name, 0]), "ci_high": float(ci.loc[name, 1]), "stars": _stars(p)}
        if name == "const" and annualize:
            alpha_ann = float(res.params[name] * periods_per_year)
            row["coef_annualized"] = alpha_ann
        table.append(to_jsonable(row))
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "ret": ret, "factors": list(factors),
        "factor_data": safe_relpath(resolve_input_path(factor_data, ctx.workspace), ctx.workspace) if factor_data else None,
        "where": where, "n": int(res.nobs), "start": df[date].min().strftime("%Y-%m-%d"),
        "end": df[date].max().strftime("%Y-%m-%d"), "frequency": freq_name,
        "periods_per_year": periods_per_year, "excess_return": bool(excess),
        "cov_type": "HAC(Newey-West)" if cov_type == "HAC" else cov_type, "nw_lags": lags,
        "alpha_per_period": float(res.params.get("const", np.nan)),
        "alpha_annualized": alpha_ann if annualize else None,
        "r2": float(res.rsquared), "adj_r2": float(res.rsquared_adj),
        "aic": float(res.aic), "bic": float(res.bic),
        "mean_excess_return": float(y.mean()), "coef_table": table,
    }
    alpha_row = next((r for r in table if r["variable"] == "alpha"), None)
    summary = (f"因子回归（{ret} 对 {list(factors)}，{'超额收益' if excess else '原始收益'}，"
               f"{freq_name}，N={data['n']}，{data['cov_type']}）：R²={data['r2']:.4f}；"
               + "；".join(_fmt_row(r) for r in table)
               + (f"；年化 alpha={alpha_ann:.4f}" if alpha_ann is not None else ""))
    if data["n"] < 60:
        warnings.append(f"样本期数仅 {data['n']}，渐近标准误与 alpha 检验可靠性有限")
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="factor_regression",
    description=("时间序列因子回归（CAPM/FF3/FF5/Carhart 等）：可合并因子数据、按 where 选择组合、自动扣减无风险利率 rf；"
                 "默认 Newey-West HAC 标准误，返回 alpha（含年化）、因子载荷、t/p、R²、AIC/BIC。"),
    params=[
        Param("path", "string", "收益数据路径（含 date, ret 列；长表可配 where）", required=True),
        Param("date", "string", "日期列名", required=True),
        Param("ret", "string", "收益列名（如 ret）", required=True),
        Param("factors", "array", "因子列名数组，如 [\"mkt_rf\"] 或 [\"mkt_rf\",\"smb\",\"hml\"]", required=True),
        Param("factor_data", "string", "因子数据路径（含 date、因子列；可选；若与收益同文件则不填）"),
        Param("where", "string", "pandas query 筛选条件（如 \"portfolio == 'SMALL LoBM'\"，可选）"),
        Param("start", "string", "起始日期（YYYY-MM-DD，可选）"),
        Param("end", "string", "结束日期（YYYY-MM-DD，可选）"),
        Param("cov_type", "string", "标准误类型：HAC / HC1 / nonrobust", default="HAC", enum=["HAC", "HC1", "nonrobust"]),
        Param("nw_lags", "integer", "Newey-West 滞后阶数（默认自动 4*(T/100)^(2/9)）"),
        Param("excess", "boolean", "是否扣减无风险利率 rf（默认：factor_data 含 rf 时自动扣减）"),
        Param("annualize", "boolean", "是否输出年化 alpha", default=True),
    ],
    handler=_factor_regression,
    tags=["asset_pricing"],
    output="{n,start,end,frequency,alpha_per_period,alpha_annualized,r2,adj_r2,aic,bic,coef_table:[{variable,coef,se,t,p,ci_low,ci_high,stars}],nw_lags}",
))


# ============================================================================
# 2. Fama-MacBeth 两步回归（第二阶段的横截面回归）
# ============================================================================
def _fama_macbeth(ctx, path, date, y, x, nw_lags=None, min_obs=10):
    warnings = []
    x = list(x)
    df, abs_path = load_df(ctx, path)
    df = df.copy()
    df[date] = _to_date(df[date])
    need = [date, y] + x
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ToolError("invalid_args", f"数据缺少列 {missing}", hint=f"可用列：{list(df.columns)[:40]}")
    for c in [y] + x:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=need).sort_values(date)
    if len(df) == 0:
        raise ToolError("data_error", "清洗后没有有效观测")
    lam_rows, rsqs, n_obs = [], [], []
    for d, sub in df.groupby(date, sort=True):
        if len(sub) < max(int(min_obs), len(x) + 2):
            continue
        X = sm.add_constant(sub[x].astype(float), has_constant="add")
        fit = sm.OLS(sub[y].astype(float), X).fit()
        lam_rows.append({"date": d, **{str(k): float(v) for k, v in fit.params.items()}})
        rsqs.append(float(fit.rsquared))
        n_obs.append(int(len(sub)))
    T = len(lam_rows)
    if T < 5:
        raise ToolError("data_error", f"满足每期至少 {min_obs} 个观测的横截面只有 {T} 期，无法做 Fama-MacBeth",
                        hint="降低 min_obs 或扩充样本")
    lam = pd.DataFrame(lam_rows).set_index("date")
    lags = int(nw_lags) if nw_lags is not None else int(np.floor(4 * (T / 100.0) ** (2.0 / 9.0)))
    lags = max(lags, 1)
    table = []
    for col in lam.columns:
        s = lam[col].astype(float).values
        fit = sm.OLS(s, np.ones(T)).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
        mean = float(fit.params[0]); se = float(fit.bse[0]); t = float(fit.tvalues[0]); p = float(fit.pvalues[0])
        table.append(to_jsonable({
            "variable": "const" if col == "const" else str(col), "mean_coef": mean, "se": se, "nw_se": se,
            "t": t, "p": p, "ci_low": float(fit.conf_int()[0][0]), "ci_high": float(fit.conf_int()[0][1]),
            "stars": _stars(p), "std_across_periods": float(np.std(s, ddof=1)),
        }))
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "y": y, "x": x,
        "n_periods": T, "avg_n_obs_per_period": float(np.mean(n_obs)),
        "start": pd.Timestamp(lam.index.min()).strftime("%Y-%m-%d"),
        "end": pd.Timestamp(lam.index.max()).strftime("%Y-%m-%d"),
        "nw_lags": lags, "mean_cross_sectional_r2": float(np.mean(rsqs)),
        "coef_table": table,
        "method": "Fama-MacBeth 两步法：逐期横截面 OLS 得到系数序列；均值为风险溢价/斜率，标准误为系数序列的 Newey-West HAC 标准误",
    }
    summary = (f"Fama-MacBeth（{y} 对 {x}，T={T} 期，平均每期 {data['avg_n_obs_per_period']:.1f} 个资产，NW lags={lags}）："
               + "；".join(f"{r['variable']}={r['mean_coef']:.4g}{r['stars']} (t={r['t']:.3f}, p={r['p']:.4g})"
                          for r in table)
               + f"；平均横截面 R²={data['mean_cross_sectional_r2']:.4f}")
    if T < 30:
        warnings.append(f"时间序列只有 {T} 期，Newey-West 标准误的有限样本性质较差")
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="fama_macbeth",
    description=("Fama-MacBeth 两步回归（第二阶段）：对每个日期做横截面 OLS，汇报系数的时间序列均值与 Newey-West HAC 标准误；"
                 "适用于资产定价检验（beta/特征的风险溢价）。输入需为 date, y, x 列的面板。"),
    params=[
        Param("path", "string", "数据路径（date, y, x 列）", required=True),
        Param("date", "string", "日期列名", required=True),
        Param("y", "string", "被解释变量（通常为超额收益）", required=True),
        Param("x", "array", "横截面解释变量数组（如 beta、log_size、bm）", required=True),
        Param("nw_lags", "integer", "Newey-West 滞后阶数（默认自动）"),
        Param("min_obs", "integer", "每期横截面最少观测数", default=10),
    ],
    handler=_fama_macbeth,
    tags=["asset_pricing"],
    output="{n_periods,avg_n_obs_per_period,nw_lags,mean_cross_sectional_r2,coef_table:[{variable,mean_coef,se,t,p,ci_low,ci_high,stars}]}",
))


# ============================================================================
# 3. 事件研究：市场模型/常均值/FF3 + CAR 与显著性
# ============================================================================
def _event_study(ctx, path, date, ret, event_dates=None, event_col=None, entity=None,
                 factors_data=None, market_ret=None, model="market", est_window=None,
                 event_window=None, min_est_obs=None):
    warnings = []
    if est_window is None:
        est_window = [-120, -11]
    if event_window is None:
        event_window = [-1, 1]
    if len(est_window) != 2 or len(event_window) != 2:
        raise ToolError("invalid_args", "est_window 与 event_window 必须是 [起始, 结束] 两元素数组",
                        hint="例如 est_window=[-120,-11], event_window=[-1,1]")
    est_window = [int(est_window[0]), int(est_window[1])]
    event_window = [int(event_window[0]), int(event_window[1])]
    if min_est_obs is None:
        # 默认要求完整估计窗（如 [-120,-11] 共 110 个交易日）；避免早期事件以不完整窗口进入样本
        min_est_obs = est_window[1] - est_window[0] + 1
    if event_window[0] > event_window[1] or est_window[0] > est_window[1]:
        raise ToolError("invalid_args", "窗口起始必须不大于结束")
    if est_window[1] >= event_window[0]:
        warnings.append(f"估计窗口 {est_window} 与事件窗口 {event_window} 重叠（无 gap），估计系数可能被事件本身污染")
    if event_col and event_dates:
        raise ToolError("invalid_args", "event_dates 与 event_col 只能二选一",
                        hint="共同事件日期用 event_dates；每个个体有各自事件日用 event_col")
    if not event_col and not event_dates:
        raise ToolError("invalid_args", "需要提供 event_dates（共同事件日列表）或 event_col（个体事件日列）")

    df, abs_path = load_df(ctx, path)
    df = df.copy()
    df[date] = _to_date(df[date])
    need = [date, ret] + ([entity] if entity else []) + ([event_col] if event_col else [])
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise ToolError("invalid_args", f"数据缺少列 {miss}", hint=f"可用列：{list(df.columns)[:40]}")
    df[ret] = pd.to_numeric(df[ret], errors="coerce")

    factor_cols = []
    if model == "market":
        if factors_data:
            fdf, fpath = load_df(ctx, factors_data)
            fdf = fdf.copy()
            fdf[date] = _to_date(fdf[date])
            mcol = market_ret or "mkt_rf"
            if mcol not in fdf.columns:
                raise ToolError("invalid_args", f"{factors_data} 缺少市场收益列 {mcol}", hint=f"可用列：{list(fdf.columns)}")
            fdf = fdf[[date, mcol]].rename(columns={mcol: "_mkt"}).dropna(subset=[date]).drop_duplicates(date, keep="last")
            df = df.merge(fdf, on=date, how="left")
            factor_cols = ["_mkt"]
        else:
            mcol = market_ret or "market_ret"
            if mcol not in df.columns:
                raise ToolError("invalid_args", f"缺少市场收益列 {mcol}；请提供 market_ret 或 factors_data",
                                hint="例如 market_ret=\"mkt_ret\"，或用 factors_data 指向因子文件")
            df["_mkt"] = pd.to_numeric(df[mcol], errors="coerce")
            factor_cols = ["_mkt"]
    elif model == "ff3":
        if not factors_data:
            raise ToolError("invalid_args", "model=ff3 需要提供 factors_data（含 mkt_rf, smb, hml）")
        fdf, fpath = load_df(ctx, factors_data)
        fdf = fdf.copy()
        fdf[date] = _to_date(fdf[date])
        need_f = ["mkt_rf", "smb", "hml"]
        miss_f = [c for c in need_f if c not in fdf.columns]
        if miss_f:
            raise ToolError("invalid_args", f"factors_data 缺少 {miss_f}")
        fdf = fdf[[date] + need_f].dropna(subset=[date]).drop_duplicates(date, keep="last")
        df = df.merge(fdf, on=date, how="left")
        factor_cols = need_f
    elif model == "constant_mean":
        factor_cols = []
    else:
        raise ToolError("invalid_args", f"model={model!r} 不支持", hint="model 可选 market / ff3 / constant_mean")

    df = df.dropna(subset=[date, ret]).sort_values(date)
    if event_col:
        if entity is None:
            raise ToolError("invalid_args", "event_col 模式下必须提供 entity 列",
                            hint="每个个体一行事件日，如 firm_id")
        ev_map = df.dropna(subset=[event_col]).groupby(entity)[event_col].first().to_dict()
        # 事件日可能不在该个体数据列中，也可能需要转日期
        ev_map = {k: pd.Timestamp(v) for k, v in ev_map.items() if pd.notna(v)}
        entities = sorted(df[entity].dropna().unique().tolist())
    else:
        ev_map = None
        entities = sorted(df[entity].dropna().unique().tolist()) if entity else ["__ALL__"]

    records = []
    skipped = {"no_obs": 0, "no_event_day": 0, "short_est": 0, "short_event": 0}
    for ent in entities:
        sub = df[df[entity] == ent] if entity else df
        sub = sub.sort_values(date).reset_index(drop=True)
        if len(sub) < 20:
            skipped["no_obs"] += 1
            continue
        dates_arr = sub[date].values.astype("datetime64[ns]")
        if event_col:
            if ent not in ev_map:
                continue
            ev_list = [ev_map[ent]]
        else:
            ev_list = sorted({pd.Timestamp(x) for x in event_dates if pd.notna(pd.Timestamp(x))})
        for ed in ev_list:
            pos = int(np.searchsorted(dates_arr, np.datetime64(ed), side="left"))
            if pos >= len(sub):
                skipped["no_event_day"] += 1
                continue
            matched = pd.Timestamp(dates_arr[pos])
            if (matched - ed).days > 5:
                skipped["no_event_day"] += 1
                continue
            est_idx = [pos + k for k in range(est_window[0], est_window[1] + 1) if 0 <= pos + k < len(sub)]
            ev_idx = [pos + k for k in range(event_window[0], event_window[1] + 1) if 0 <= pos + k < len(sub)]
            if len(est_idx) < max(int(min_est_obs), 10):
                skipped["short_est"] += 1
                continue
            expected_days = event_window[1] - event_window[0] + 1
            if len(ev_idx) < expected_days:
                skipped["short_event"] += 1
                continue
            est = sub.iloc[est_idx]
            evd = sub.iloc[ev_idx]
            if factor_cols and (est[factor_cols].isna().any().any() or evd[factor_cols].isna().any().any()):
                skipped["no_event_day"] += 1
                continue
            y_est = est[ret].astype(float).values
            X_est = sm.add_constant(est[factor_cols].astype(float).values, has_constant="add") if factor_cols \
                else np.ones((len(est), 1))
            beta_hat, *_ = np.linalg.lstsq(X_est, y_est, rcond=None)
            y_ev = evd[ret].astype(float).values
            X_ev = np.column_stack([np.ones(len(evd)), evd[factor_cols].astype(float).values]) if factor_cols \
                else np.ones((len(evd), 1))
            pred = X_ev @ beta_hat
            ar = y_ev - pred
            car = float(np.sum(ar))
            rec = {
                "entity": str(ent), "event_date": matched.strftime("%Y-%m-%d"),
                "car": car, "ar": [float(x) for x in ar], "n_est": int(len(est_idx)),
                "alpha": float(beta_hat[0]), "beta": float(beta_hat[1]) if len(beta_hat) > 1 else None,
            }
            if model == "ff3":
                rec["loadings"] = {"mkt_rf": float(beta_hat[1]), "smb": float(beta_hat[2]), "hml": float(beta_hat[3])}
                rec.pop("beta", None)
            records.append(rec)

    if not records:
        raise ToolError("data_error",
                        f"没有可计算的事件观测（跳过统计：{skipped}）。可能原因：事件日不在交易日序列/估计窗口观测不足/因子缺失",
                        hint="检查 event_dates 是否为交易日、est_window 是否覆盖足够历史、factors_data 是否匹配日期")
    rec_df = pd.DataFrame(records)
    # 事件层面聚合（同一事件多个个体 → 先取事件均值，避免横截面相关夸大 t）
    ev_means = rec_df.groupby("event_date")["car"].agg(["mean", "count"]).reset_index()
    n_events_used = int(len(ev_means))
    n_obs_used = int(len(rec_df))
    if n_events_used >= 2:
        vals = ev_means["mean"].values
        primary_unit = "event"
        mean_car = float(vals.mean())
        sd = float(np.std(vals, ddof=1))
        primary_t = float(mean_car / (sd / np.sqrt(n_events_used))) if sd > 0 else None
        primary_p = float(2 * stats.t.sf(abs(primary_t), n_events_used - 1)) if primary_t is not None else None
    else:
        vals = rec_df["car"].values
        primary_unit = "entity"
        mean_car = float(vals.mean())
        sd = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
        primary_t = float(mean_car / (sd / np.sqrt(len(vals)))) if sd > 0 and len(vals) > 1 else None
        primary_p = float(2 * stats.t.sf(abs(primary_t), len(vals) - 1)) if primary_t is not None else None
    naive_sd = float(np.std(rec_df["car"].values, ddof=1)) if n_obs_used > 1 else 0.0
    naive_t = float(rec_df["car"].mean() / (naive_sd / np.sqrt(n_obs_used))) if naive_sd > 0 else None
    by_event = []
    for _, row in ev_means.iterrows():
        sub = rec_df[rec_df["event_date"] == row["event_date"]]
        by_event.append({"event_date": row["event_date"], "n_entities": int(row["count"]),
                         "mean_car": float(row["mean"]),
                         "t_cross_section": float(row["mean"] / (sub["car"].std(ddof=1) / np.sqrt(len(sub))))
                         if len(sub) > 1 and sub["car"].std(ddof=1) > 0 else None})
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "model": model,
        "window": {"est": est_window, "event": event_window},
        "n_events_requested": len({pd.Timestamp(x).strftime("%Y-%m-%d") for x in event_dates}) if event_dates else None,
        "n_events_used": n_events_used, "n_obs_used": n_obs_used,
        "n_entities": int(rec_df["entity"].nunique()),
        "car_mean": mean_car, "car_median": float(rec_df["car"].median()),
        "car_std_across_obs": naive_sd,
        "primary_t_unit": primary_unit, "t_stat": primary_t, "p_value": primary_p,
        "naive_t": naive_t, "df": (n_events_used - 1) if primary_unit == "event" else (n_obs_used - 1),
        "mean_alpha": float(rec_df["alpha"].mean()),
        "mean_beta": float(rec_df["beta"].mean()) if "beta" in rec_df.columns and rec_df["beta"].notna().any() else None,
        "by_event": by_event[:40], "skipped": skipped,
        "records_preview": records[:12],
    }
    if model == "ff3":
        data["mean_loadings"] = {c: float(rec_df["loadings"].apply(lambda d: d[c]).mean()) for c in ["mkt_rf", "smb", "hml"]}
    # 单一事件多实体（如行业组合）：输出每个实体的 CAR（按 CAR 升序），便于排序/对比问题
    if n_events_used == 1 and n_obs_used > 1:
        er = rec_df[["entity", "car", "alpha", "beta"]].sort_values("car")
        data["entity_results"] = [
            {"entity": str(row.entity), "car": float(row.car),
             "rank_worst": int(i + 1), "beta": float(row.beta) if pd.notna(row.beta) else None}
            for i, row in enumerate(er.itertuples())
        ]
    warnings_extra = []
    if any(v > 0 for v in skipped.values()):
        warnings_extra.append(f"有事件观测被跳过：{ {k: v for k, v in skipped.items() if v > 0} }")
    if n_events_used < 10:
        warnings_extra.append(f"事件数仅 {n_events_used} 个，事件层面 t 检验（自由度 {max(n_events_used - 1, 0)}）功效有限")
    if event_window[1] - event_window[0] >= 2:
        warnings_extra.append("事件窗口较长时 CAR 可能混入其他信息/同期事件，需检查事件日期是否重叠")
    warnings.extend(warnings_extra)
    summary = (f"事件研究（{model}，估计窗 {est_window}，事件窗 {event_window}，"
               f"事件数 {n_events_used}，观测 {n_obs_used}）：平均 CAR={mean_car:.4f}（中位数 {data['car_median']:.4f}），"
               f"主检验 t={primary_t if primary_t is None else round(primary_t, 3)}（按{primary_unit}聚合），"
               f"p={primary_p if primary_p is None else round(primary_p, 4)}；朴素 t={naive_t if naive_t is None else round(naive_t, 3)}"
               + (f"；平均 beta={data['mean_beta']:.3f}" if data["mean_beta"] is not None else ""))
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings}


register(ToolSpec(
    name="event_study",
    description=("事件研究：选择 model=market/ff3/constant_mean，在估计窗口 [-120,-11]（可调）估计正常收益模型，"
                 "计算事件窗口 [-1,1]（可调）的异常收益 AR 与累计异常收益 CAR；支持共同事件日（event_dates）"
                 "或每个个体不同事件日（event_col+entity）。返回平均 CAR、事件层面 t、朴素 t 与分事件结果。"
                 "注意：min_est_obs 默认等于完整估计窗长度（[-120,-11] 共 110 个交易日），早期事件若估计窗不足会被跳过并计入 skipped.short_est；"
                 "不要把它改小，否则早期事件会以不完整窗口进入样本、事件计数偏多（如 194/9506 而非 192/9408）。"),
    params=[
        Param("path", "string", "收益数据路径（date, ret；可选 entity/market_ret/event_col）", required=True),
        Param("date", "string", "日期列名", required=True),
        Param("ret", "string", "收益列名", required=True),
        Param("event_dates", "array", "共同事件日期数组（如 [\"2020-03-15\", ...]）"),
        Param("event_col", "string", "个体事件日列名（与 entity 搭配）"),
        Param("entity", "string", "个体/组合标识列（如 industry；可选）"),
        Param("factors_data", "string", "因子文件路径（含 date, mkt_rf[, smb, hml]；可选）"),
        Param("market_ret", "string", "市场收益列名（未提供 factors_data 时使用；默认 market_ret 或 mkt_rf）"),
        Param("model", "string", "正常收益模型：market / ff3 / constant_mean", default="market",
              enum=["market", "ff3", "constant_mean"]),
        Param("est_window", "array", "估计窗口（交易日相对事件日）", default=[-120, -11]),
        Param("event_window", "array", "事件窗口（交易日相对事件日）", default=[-1, 1]),
        Param("min_est_obs", "integer", "估计窗口最少有效观测数（默认=完整估计窗长度，如 [-120,-11] 为 110；一般不要改小）"),
    ],
    handler=_event_study,
    tags=["asset_pricing"],
    output="{n_events_used,n_obs_used,car_mean,car_median,t_stat,p_value,primary_t_unit,naive_t,mean_alpha,mean_beta,by_event,records_preview}",
))
