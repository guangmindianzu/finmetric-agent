# -*- coding: utf-8 -*-
"""新增区分性题库（N01–N14）所需工具：双样本对照、严格样本外评估、真实盈余管理 REM。"""
import os

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from ..utils import ensure_dir, safe_relpath, sanitize_name, to_jsonable
from . import Param, ToolError, ToolSpec, register
from .data_tools import load_df, _require_columns


def _num(df, cols):
    for c in cols:
        if c in df.columns and not pd.api.types.is_numeric_dtype(df[c]):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def _norm_firm(s):
    """证券代码统一为 6 位字符串（CSV 读入可能被识别为整数而丢失前导 0）。"""
    return s.astype(str).str.replace(r"\.0$", "", regex=True).str.strip().str.zfill(6)


def _compare_groups(ctx, path, outcome, group_col=None, group=None, split="median",
                    covariates=None, n_round=6):
    df, abs_path = load_df(ctx, path)
    covariates = covariates or []
    need = [outcome] + ([group_col] if group_col else []) + ([group] if group else []) + covariates
    _require_columns(df, [c for c in need if c])
    df = _num(df.copy(), need)
    if group:
        g = df[group].dropna()
        if g.nunique() != 2:
            raise ToolError("data_error", f"分组列 {group} 需要恰有 2 个取值，实际 {g.nunique()} 个",
                            hint="用 build_indicator 先构造 0/1 虚拟变量，或改用 group_col+split")
        vals = sorted(g.unique().tolist())
        df["_grp"] = np.where(df[group] == vals[1], "high", "low")
        cut = None
    elif group_col:
        col = df[group_col]
        cut = float(col.median() if split == "median" else col.mean())
        df["_grp"] = np.where(col > cut, "high", "low")
        # 中位数相等值归入 low，与「> 中位数 vs <= 中位数」口径一致
    else:
        raise ToolError("invalid_args", "需要提供 group（0/1 列）或 group_col（连续分组变量）")
    df = df.dropna(subset=[outcome])
    out = {"cut": None if cut is None else round(cut, 6), "split_rule": "high > cut, low <= cut",
           "groups": {}, "covariate_means": {}}
    for gname in ["high", "low"]:
        sub = df[df["_grp"] == gname]
        s = sub[outcome].dropna().astype(float)
        out["groups"][gname] = {
            "n": int(len(sub)),
            "outcome_n": int(s.count()),
            "mean": round(float(s.mean()), n_round),
            "median": round(float(s.median()), n_round),
            "sd": round(float(s.std(ddof=1)), n_round),
            "mean_minus_median": round(float(s.mean() - s.median()), n_round),
        }
    xh = df.loc[df["_grp"] == "high", outcome].dropna().astype(float).values
    xl = df.loc[df["_grp"] == "low", outcome].dropna().astype(float).values
    if len(xh) < 2 or len(xl) < 2:
        raise ToolError("data_error", "某一组有效观测不足 2 个，无法做差值检验")
    diff = float(xh.mean() - xl.mean())
    wt = stats.ttest_ind(xh, xl, equal_var=False)
    sp = float(np.sqrt(((len(xh) - 1) * xh.var(ddof=1) + (len(xl) - 1) * xl.var(ddof=1)) / (len(xh) + len(xl) - 2)))
    out.update({
        "mean_diff_high_minus_low": round(diff, n_round),
        "welch_t": round(float(wt.statistic), 4), "welch_p": round(float(wt.pvalue), 6),
        "pooled_sd": round(sp, n_round), "smd": round(diff / sp, 4) if sp > 0 else None,
    })
    if covariates:
        for c in covariates:
            mh = df.loc[df["_grp"] == "high", c].mean()
            ml = df.loc[df["_grp"] == "low", c].mean()
            out["covariate_means"][c] = {"high": round(float(mh), 6), "low": round(float(ml), 6),
                                         "diff": round(float(mh - ml), 6)}
    data = {"path": safe_relpath(abs_path, ctx.workspace), "outcome": outcome, **out}
    summary = (f"双样本对照（{outcome} 按 {group or (group_col + ' ' + split)} 分组）："
               f"high n={out['groups']['high']['n']} mean={out['groups']['high']['mean']}，"
               f"low n={out['groups']['low']['n']} mean={out['groups']['low']['mean']}；"
               f"差值 {out['mean_diff_high_minus_low']}，Welch t={out['welch_t']} (p={out['welch_p']})，SMD={out['smd']}")
    return {"ok": True, "data": data, "summary": summary, "warnings": [], "artifacts": []}


def _oos_forecast_eval(ctx, path, y, x, time, min_train_periods=24, use_year_dummies=False):
    df, abs_path = load_df(ctx, path)
    x = [x] if isinstance(x, str) else list(x)
    need = [y, time] + x
    _require_columns(df, need)
    # 仅把 y 与特征列数值化；时间列可能是日期字符串（如 "2018-01-31"），保留原样排序
    df = df.copy()
    num_cols = [y] + x
    for c in num_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=need).sort_values(time).reset_index(drop=True)
    if len(df) < 20:
        raise ToolError("data_error", "有效样本过少，无法做样本外评估")
    X = sm.add_constant(df[x].astype(float))
    full = sm.OLS(df[y].astype(float), X).fit()
    periods = sorted(df[time].dropna().unique().tolist())
    if len(periods) <= min_train_periods:
        raise ToolError("data_error", f"时期数仅 {len(periods)}，不足以留出至少 {min_train_periods} 期训练")
    pred = pd.Series(np.nan, index=df.index, dtype=float)
    pred_mean = pd.Series(np.nan, index=df.index, dtype=float)
    pred_ymean = pd.Series(np.nan, index=df.index, dtype=float)
    test_counts = {}
    for i, p in enumerate(periods):
        if i < min_train_periods:
            continue
        tr = df[time] < p
        te = df[time] == p
        if tr.sum() < len(x) + 2 or te.sum() == 0:
            continue
        Xtr = sm.add_constant(df.loc[tr, x].astype(float))
        m = sm.OLS(df.loc[tr, y].astype(float), Xtr).fit()
        Xte = sm.add_constant(df.loc[te, x].astype(float), has_constant="add")
        pred.loc[te] = m.predict(Xte).values
        pred_mean.loc[te] = float(df.loc[tr, y].mean())
        pred_ymean.loc[te] = float(df.loc[te, y].mean())
        test_counts[str(p)] = int(te.sum())
    mask = pred.notna()
    if mask.sum() == 0:
        raise ToolError("data_error", "没有可评估的样本外时期")
    yv = df.loc[mask, y].astype(float).values
    pv = pred.loc[mask].values
    sse = float(np.sum((yv - pv) ** 2))
    r2_zero = 1 - sse / float(np.sum(yv ** 2))
    r2_mean_train = 1 - sse / float(np.sum((yv - pred_mean.loc[mask].values) ** 2))
    r2_yearmean = 1 - sse / float(np.sum((yv - pred_ymean.loc[mask].values) ** 2))
    r2_mean_oos = 1 - sse / float(np.sum((yv - yv.mean()) ** 2))
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "y": y, "x": x, "time": time,
        "n_full": int(len(df)), "in_sample_r2": round(float(full.rsquared), 6),
        "in_sample_adj_r2": round(float(full.rsquared_adj), 6),
        "coef": {k: round(float(v), 6) for k, v in full.params.items()},
        "n_oos": int(mask.sum()), "oos_periods": len(test_counts), "first_oos_period": str(periods[min_train_periods]),
        "oos_r2_zero_baseline": round(float(r2_zero), 6),
        "oos_r2_train_mean_baseline": round(float(r2_mean_train), 6),
        "oos_r2_sample_mean_baseline": round(float(r2_mean_oos), 6),
        "oos_r2_year_mean_baseline": round(float(r2_yearmean), 6),
        "test_counts": test_counts,
        "note": ("全样本 in-sample R² 属前视拟合；OOS R² 才是预测能力。0 基准=1-SSE/Σy²；"
                 "样本均值基准=1-SSE/Σ(y-ȳ_OOS)²（以全部 OOS 观测均值为基准）；"
                 "训练均值基准=1-SSE/Σ(y-逐月训练期均值)²；同年均值基准=1-SSE/Σ(y-当年实现均值)²"),
    }
    summary = (f"样本外评估（{y} ~ {x}，按 {time} expanding window，最少训练 {min_train_periods} 期）："
               f"全样本 R²={data['in_sample_r2']}；OOS n={data['n_oos']}，"
               f"R²(0基准)={data['oos_r2_zero_baseline']}，R²(样本均值基准)={data['oos_r2_sample_mean_baseline']}，"
               f"R²(训练均值基准)={data['oos_r2_train_mean_baseline']}，"
               f"R²(同年均值基准)={data['oos_r2_year_mean_baseline']}")
    warnings = []
    if data["oos_r2_zero_baseline"] < 0 or data["oos_r2_train_mean_baseline"] < 0:
        warnings.append("样本外 R² 为负：模型没有超越基准的预测能力，全样本高 R² 不能当作预测力证据")
    return {"ok": True, "data": data, "summary": summary, "warnings": warnings, "artifacts": []}


def _real_earnings_management(ctx, path, firm, year, assets, cfo, revenue, cogs, inventory,
                              sell_exp=None, admin_exp=None, rd_exp=None, disx_direct=None,
                              min_obs=200, winsorize=True, output=None, save=True):
    warnings = []
    cols = [firm, year, assets, cfo, revenue, cogs, inventory]
    extra = [c for c in [sell_exp, admin_exp, rd_exp, disx_direct] if c]
    df, abs_path = load_df(ctx, path)
    missing = [c for c in cols + extra if c not in df.columns]
    if missing:
        raise ToolError("invalid_args", f"数据缺少列 {missing}", hint=f"可用列：{list(df.columns)[:40]}")
    df = df.copy()
    df = _num(df, cols + extra)
    if disx_direct:
        df["_disx"] = df[disx_direct]
    else:
        part = [c for c in [sell_exp, admin_exp, rd_exp] if c]
        if not part:
            raise ToolError("invalid_args", "需要提供 disx_direct 或 sell_exp/admin_exp/rd_exp 至少一列作为酌量费用")
        df["_disx"] = df[part].fillna(0).sum(axis=1)
    df = df.dropna(subset=[firm, year, assets, cfo, revenue, cogs, inventory])
    df = df.sort_values([firm, year]).reset_index(drop=True)
    g = df.groupby(firm, sort=False)
    df["_A_lag"] = g[assets].shift(1)
    df["_sales_lag"] = g[revenue].shift(1)
    df["_d_sales"] = df[revenue] - df["_sales_lag"]
    df["_d_sales_lag"] = df.groupby(firm, sort=False)["_d_sales"].shift(1)
    df["_d_inv"] = df[inventory] - g[inventory].shift(1)
    df = df.dropna(subset=["_A_lag", "_d_sales", "_d_sales_lag", "_d_inv"])
    df = df[df["_A_lag"] > 0].copy()
    if len(df) < 50:
        raise ToolError("data_error", f"可用于 REM 估计的观测仅 {len(df)} 行", hint="检查期初资产/存货/营收滞后构造")
    A = df["_A_lag"]
    df["_prod"] = df[cogs] + df["_d_inv"]
    df["cfo_s"] = df[cfo] / A
    df["prod_s"] = df["_prod"] / A
    df["disx_s"] = df["_disx"] / A
    df["invA"] = 1.0 / A
    df["sales_s"] = df[revenue] / A
    df["dsales_s"] = df["_d_sales"] / A
    df["dsales_lag_s"] = df["_d_sales_lag"] / A
    df["sales_prev_s"] = df["_sales_lag"] / A
    scaled = ["cfo_s", "prod_s", "disx_s", "invA", "sales_s", "dsales_s", "dsales_lag_s", "sales_prev_s"]
    if winsorize:
        for c in scaled:
            lo = df.groupby(year)[c].transform(lambda s: s.quantile(0.01))
            hi = df.groupby(year)[c].transform(lambda s: s.quantile(0.99))
            df[c] = df[c].clip(lo, hi)
        warnings.append("已对缩放变量在年度内做 1%/99% 缩尾；无行业列时按年度估计，标准做法建议行业×年度")
    specs = [("cfo_s", ["invA", "sales_s", "dsales_s"], "abCFO"),
             ("prod_s", ["invA", "sales_s", "dsales_s", "dsales_lag_s"], "abPROD"),
             ("disx_s", ["invA", "sales_prev_s"], "abDISX")]
    model_stats = {}
    for dep, xcols, rname in specs:
        resid = pd.Series(np.nan, index=df.index, dtype=float)
        rows = []
        for yr, sub in df.groupby(year, sort=True):
            if len(sub) < max(10, int(min_obs)):
                continue
            X = sm.add_constant(sub[xcols].astype(float))
            if np.linalg.matrix_rank(X.values) < X.shape[1]:
                continue
            fit = sm.OLS(sub[dep].astype(float), X).fit()
            resid.loc[sub.index] = fit.resid.values
            rows.append({"year": to_jsonable(yr), "n": int(len(sub)), "r2": round(float(fit.rsquared), 4)})
        df[rname] = resid
        s = resid.dropna()
        model_stats[rname] = {"n": int(s.count()), "mean": round(float(s.mean()), 6), "median": round(float(s.median()), 6),
                              "sd": round(float(s.std(ddof=1)), 6), "by_year": rows} if len(s) else {"n": 0}
    df["REM"] = df["abPROD"] - df["abCFO"] - df["abDISX"]
    used = df.dropna(subset=["REM"]).copy()
    if used.empty:
        raise ToolError("data_error", "三个模型均无有效残差，无法计算 REM")
    out_rel = None
    if save:
        fname = sanitize_name(output, "rem_result") + ("" if str(output).lower().endswith(".csv") else ".csv")
        ensure_dir(ctx.derived_dir)
        out_abs = os.path.join(ctx.derived_dir, fname)
        used.to_csv(out_abs, index=False, encoding="utf-8-sig")
        out_rel = safe_relpath(out_abs, ctx.workspace)
    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "n": int(len(used)),
        "years": [to_jsonable(used[year].min()), to_jsonable(used[year].max())],
        "models": model_stats,
        "components": {k: {"mean": round(float(used[k].mean()), 6), "median": round(float(used[k].median()), 6),
                            "sd": round(float(used[k].std(ddof=1)), 6)}
                       for k in ["abCFO", "abPROD", "abDISX", "REM"]},
        "rem_positive_share": round(float((used["REM"] > 0).mean()), 4),
        "formula": "REM = abPROD - abCFO - abDISX（越大→向上真实盈余管理越多）",
        "output_path": out_rel,
    }
    summary = (f"Roychowdhury REM（{len(used)} 个公司-年度，{data['years'][0]}–{data['years'][1]}）："
               f"abCFO 均值 {data['components']['abCFO']['mean']}，abPROD {data['components']['abPROD']['mean']}，"
               f"abDISX {data['components']['abDISX']['mean']}，综合 REM 均值 {data['components']['REM']['mean']}、"
               f"中位数 {data['components']['REM']['median']}、REM>0 占比 {data['rem_positive_share']}")
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings,
            "artifacts": [out_rel] if out_rel else []}


register(ToolSpec(
    name="compare_groups",
    description=("双样本对照描述统计：按 0/1 分组列（group）或连续变量中位数/均值（group_col+split）分为高/低两组，"
                 "报告两组 n、均值、中位数、标准差，以及均值差、Welch t/p、合并标准差与标准化均值差 SMD。"
                 "适合「双样本/多样本对照描述统计」题；输出均值-中位数背离供解读右偏。"),
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("outcome", "string", "结果变量列", required=True),
        Param("group", "string", "0/1 分组列（可选）"),
        Param("group_col", "string", "连续分组变量列（可选，与 split 搭配按中位数/均值切分）"),
        Param("split", "string", "median 或 mean", default="median", enum=["median", "mean"]),
        Param("covariates", "array", "需要对比均值的协变量列表（可选）"),
    ],
    handler=_compare_groups,
    tags=["data"],
    output="{groups:{high:{n,mean,median,sd,mean_minus_median},low:{...}},mean_diff_high_minus_low,welch_t,welch_p,pooled_sd,smd,covariate_means}",
))

register(ToolSpec(
    name="oos_forecast_eval",
    description=("严格样本外预测评估（防前视）：先做全样本 OLS 得 in-sample R²，再按时间列做 expanding-window"
                 "（每期只用之前所有期训练、预测当期横截面），计算 OOS R²（0 基准、训练均值基准、同年均值基准）。"
                 "用于「机器学习/指标构建能否避免前视偏差」题；若 OOS R²<0 说明全样本拟合不代表预测能力。"),
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("y", "string", "被预测变量（如 fwd_ret_1m / roa_next）", required=True),
        Param("x", "array", "特征列名数组", required=True),
        Param("time", "string", "时间/期数列（如 year / month）", required=True),
        Param("min_train_periods", "integer", "最少训练期数（此前时期不评估）", default=24),
    ],
    handler=_oos_forecast_eval,
    tags=["econometrics"],
    output="{n_full,in_sample_r2,coef,n_oos,oos_periods,oos_r2_zero_baseline,oos_r2_train_mean_baseline,oos_r2_year_mean_baseline,test_counts}",
))

register(ToolSpec(
    name="real_earnings_management",
    description=("Roychowdhury(2006) 真实盈余管理（REM）：分年度估计三模型残差——异常 CFO（CFO/A_-1 对 1/A_-1、Sales/A_-1、ΔSales/A_-1）、"
                 "异常生产成本（(COGS+ΔInv)/A_-1 对 1/A_-1、Sales/A_-1、ΔSales/A_-1、ΔSales_-1/A_-1）、"
                 "异常酌量费用（(销售+管理+研发费用)/A_-1 对 1/A_-1、上期Sales/A_-1）；综合 REM = abPROD - abCFO - abDISX。"
                 "工具内部自动构造期初资产与滞后项，不要传预先滞后的列。"),
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("firm", "string", "公司标识列", required=True),
        Param("year", "string", "年度列", required=True),
        Param("assets", "string", "期末总资产列", required=True),
        Param("cfo", "string", "经营活动现金流净额列", required=True),
        Param("revenue", "string", "营业收入列", required=True),
        Param("cogs", "string", "营业成本列", required=True),
        Param("inventory", "string", "存货净额列", required=True),
        Param("sell_exp", "string", "销售费用列（可选）"),
        Param("admin_exp", "string", "管理费用列（可选）"),
        Param("rd_exp", "string", "研发费用列（可选）"),
        Param("disx_direct", "string", "酌量费用合计列（若已直接构造，可选，优先于分项相加）"),
        Param("min_obs", "integer", "每个年度组最少观测数", default=200),
        Param("winsorize", "boolean", "是否对年度内缩放变量做 1%/99% 缩尾", default=True),
        Param("output", "string", "输出文件名（可选）"),
        Param("save", "boolean", "是否保存含 abCFO/abPROD/abDISX/REM 的派生数据", default=True),
    ],
    handler=_real_earnings_management,
    tags=["earnings_management"],
    output="{n,years,models:{abCFO,abPROD,abDISX},components:{abCFO,abPROD,abDISX,REM},rem_positive_share,output_path}",
))


# ---------------------------------------------------------------------------
# Amihud (2002) 非流动性指标：月个股回报率/成交额/流通市值 → 年度 ILLIQ + 合并诊断 + 日频稳健性
# ---------------------------------------------------------------------------
def _rd(x, n=4):
    if x is None:
        return None
    try:
        xf = float(x)
    except Exception:
        return None
    if np.isnan(xf) or np.isinf(xf):
        return None
    return round(xf, n)


def _dist_stats(x):
    x = pd.Series(x).dropna().astype(float)
    return {"n": int(x.count()), "mean": _rd(x.mean()), "median": _rd(x.median()),
            "sd": _rd(x.std(ddof=1)), "min": _rd(x.min()), "p25": _rd(x.quantile(0.25)),
            "p75": _rd(x.quantile(0.75)), "p99": _rd(x.quantile(0.99)), "max": _rd(x.max()),
            "skew": _rd(x.skew(), 2), "kurt": _rd(x.kurt(), 2)}


def _amihud_illiq(ctx, path, firm="Stkcd", date="Trdmnt", ret="Mretwd", amount="Mnvaltrd",
                  mcap="Msmvosd", mcap_total="Msmvttl", markettype="Markettype",
                  start_year=2006, end_year=2025, exclude_b=True, require_complete=True,
                  winsor=True, merge_with=None, daily_path=None, output=None, save=True):
    df, abs_path = load_df(ctx, path)
    _require_columns(df, [firm, date, ret, amount], "月度交易数据")
    df = df.copy()
    df[firm] = _norm_firm(df[firm])
    warnings = []
    raw_rows = int(len(df))
    dup_raw = int(df.duplicated(subset=[firm, date]).sum())
    # 年份
    if pd.api.types.is_numeric_dtype(df[date]):
        df["_year"] = df[date].astype(int)
    else:
        df["_year"] = pd.to_numeric(df[date].astype(str).str[:4], errors="coerce")
    df = df.dropna(subset=["_year"])
    df["_year"] = df["_year"].astype(int)
    if exclude_b and markettype in df.columns:
        mt = pd.to_numeric(df[markettype], errors="coerce")
        df = df[~mt.isin([2, 8])]
    df = df[(df["_year"] >= int(start_year)) & (df["_year"] <= int(end_year))]
    for c in [ret, amount, mcap, mcap_total]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.sort_values([firm, "_year", date])
    g = df.groupby([firm, "_year"], sort=False)
    ann = g.agg(nmonth=(date, "nunique"), nret=(ret, "count"), valtrd=(amount, "sum"),
                mnshrtrd=("Mnshrtrd", "sum") if "Mnshrtrd" in df.columns else (amount, "count"),
                mv=(mcap, "last") if mcap in df.columns else (amount, "last"),
                mvttl=(mcap_total, "last") if mcap_total in df.columns else (amount, "last"),
                mtype=(markettype, "last") if markettype in df.columns else (amount, "last")).reset_index()
    ann = ann.rename(columns={"_year": "year"})
    # 年内复利收益（缺失月按 0 处理，nret 记录实际非缺失月数）
    df["_lret"] = np.log1p(df[ret].fillna(0).clip(lower=-0.999999))
    ret_g = df.groupby([firm, "_year"], sort=False)["_lret"].sum().reset_index(drop=True)
    ann["ret"] = np.expm1(ret_g.values)
    if "Mretnd" in df.columns:
        df["_lretnd"] = np.log1p(pd.to_numeric(df["Mretnd"], errors="coerce").fillna(0).clip(lower=-0.999999))
        ann["ret_nd"] = np.expm1(df.groupby([firm, "_year"], sort=False)["_lretnd"].sum().reset_index(drop=True).values)
    del df["_lret"]
    ann = ann.rename(columns={firm: "Stkcd"})
    ann = ann[[c for c in ["Stkcd", "year", "nmonth", "nret", "valtrd", "mv", "mvttl", "mtype", "ret", "ret_nd", "illiq"] if c in ann.columns]]
    ann["illiq"] = ann["ret"].abs() / ann["valtrd"].where(ann["valtrd"] > 0) * 1e8
    sample = ann[ann["valtrd"] > 0].copy()
    if require_complete:
        sample = sample[(sample["nret"] == sample["nmonth"]) & sample["ret"].notna()]
    sample = sample[sample["illiq"].notna()].copy()
    if len(sample) < 10:
        raise ToolError("data_error", f"满足条件的公司-年度仅 {len(sample)} 个，样本不足",
                        hint="检查日期列/收益列/成交额列名，或放宽 require_complete/年份范围")
    raw_stats = _dist_stats(sample["illiq"])
    raw_stats.update({"firms": int(sample["Stkcd"].nunique()),
                      "years": [int(sample["year"].min()), int(sample["year"].max())]})
    if winsor:
        sample["illiq_w"] = sample.groupby("year")["illiq"].transform(
            lambda s: s.clip(s.quantile(0.01), s.quantile(0.99)))
        w_stats = _dist_stats(sample["illiq_w"])
    else:
        w_stats = None
    top5 = sample.nlargest(5, "illiq")[["Stkcd", "year", "nmonth", "ret", "valtrd", "illiq"]].round(4)
    data = {
        "source": safe_relpath(abs_path, ctx.workspace),
        "definition": "年度 ILLIQ_it=|ret_it|/valtrd_it×1e8；ret=年内各月 Mretwd 复利；valtrd=年内 Mnvaltrd 之和（元）",
        "raw_data": {"rows": raw_rows, "firms": int(df[firm].nunique()), "dup_key": dup_raw,
                     "years": [int(df["_year"].min()), int(df["_year"].max())],
                     "month_range": [str(df[date].min()), str(df[date].max())]},
        "sample": {"n": int(len(sample)), "firms": int(sample["Stkcd"].nunique()),
                   "years": [int(sample["year"].min()), int(sample["year"].max())],
                   "rule": ("剔除 B 股(Markettype 2/8)后 " if exclude_b else "")
                           + f"{int(start_year)}–{int(end_year)}、"
                           + ("年内收益无缺失(nret==nmonth)且 valtrd>0" if require_complete else "valtrd>0")},
        "raw": raw_stats,
        "winsor_1_99_by_year": w_stats,
        "extreme_top5": to_jsonable(top5.to_dict(orient="records")),
    }
    if merge_with:
        p2, p2path = load_df(ctx, merge_with)
        _require_columns(p2, [firm, "year"], "待合并财务面板")
        p2 = p2.copy()
        p2[firm] = _norm_firm(p2[firm])
        panel_dup = int(p2.duplicated(subset=[firm, "year"]).sum())
        mm = p2[[firm, "year"]].merge(sample[["Stkcd", "year", "illiq", "ret", "valtrd", "mv", "mvttl"]],
                                      left_on=[firm, "year"], right_on=["Stkcd", "year"], how="left")
        matched = int(mm["illiq"].notna().sum())
        n_s = int(len(sample))
        data["merge_diag"] = {
            "key": f"{firm}+year", "panel_rows": int(len(p2)), "panel_dup": panel_dup,
            "matched_rows": matched,
            "match_rate": _rd(matched / len(p2), 4),
            "match_rate_over_panel": _rd(matched / len(p2), 4),
            "unmatched_rows": int(len(p2) - matched),
            "unmatched_over_panel": int(len(p2) - matched),
            "sample_rows": n_s,
            "match_rate_over_sample": _rd(matched / n_s, 4),
            "unmatched_over_sample": int(n_s - matched),
            "note": ("合并前 must duplicated().sum()==0。两套基准：match_rate_over_panel=matched/财务面板行数"
                     "（未匹配=panel_rows-matched）；match_rate_over_sample=matched/Amihud样本行数"
                     "（未匹配=sample_rows-matched）。报告时必须标明基准并保持 n/匹配/未匹配/匹配率算术自洽。"
                     "未匹配主要因停牌/年内交易不足 12 个月、B 股/退市、财务面板年份覆盖边界等"),
        }
    if daily_path:
        try:
            dly, _ = load_df(ctx, daily_path)
            if "Stkcd" in dly.columns:
                dly = dly.copy()
                dly["Stkcd"] = _norm_firm(dly["Stkcd"])
            need_d = ["Stkcd", "year"]
            if "illiq_daily_mean" in dly.columns and all(c in dly.columns for c in need_d):
                mm = sample[["Stkcd", "year", "illiq"]].merge(
                    dly[["Stkcd", "year", "illiq_daily_mean"]], on=["Stkcd", "year"], how="inner").dropna()
                if len(mm) > 5:
                    data["daily_robustness"] = {
                        "source": "日个股回报率年度面板（ILLIQ_daily=年内 mean(|Dretwd|/Dnvaltrd×1e8)）",
                        "merged_firm_years": int(len(mm)), "firms": int(mm["Stkcd"].nunique()),
                        "daily": {"mean": _rd(mm["illiq_daily_mean"].mean()), "median": _rd(mm["illiq_daily_mean"].median()),
                                  "p99": _rd(mm["illiq_daily_mean"].quantile(0.99)), "max": _rd(mm["illiq_daily_mean"].max())},
                        "monthly_same_years": {"mean": _rd(mm["illiq"].mean()), "median": _rd(mm["illiq"].median()),
                                               "p99": _rd(mm["illiq"].quantile(0.99)), "max": _rd(mm["illiq"].max())},
                        "corr_levels_pearson": _rd(mm["illiq"].corr(mm["illiq_daily_mean"])),
                        "corr_levels_spearman": _rd(mm["illiq"].corr(mm["illiq_daily_mean"], method="spearman")),
                        "corr_logs_pearson": _rd(np.log1p(mm["illiq"]).corr(np.log1p(mm["illiq_daily_mean"]))),
                        "note": "日频口径为日均单日冲击，水平更高但排序与月频年度口径高度相关",
                    }
        except Exception as e:  # noqa: BLE001
            warnings.append(f"日频稳健性未能计算：{e}")
    out_rel = None
    if save:
        fname = sanitize_name(output or "amihud_annual", "amihud_annual")
        if not fname.lower().endswith(".csv"):
            fname += ".csv"
        ensure_dir(ctx.derived_dir)
        out_abs = os.path.join(ctx.derived_dir, fname)
        ann.to_csv(out_abs, index=False, encoding="utf-8-sig")
        out_rel = safe_relpath(out_abs, ctx.workspace)
        if getattr(ctx, "memory", None) is not None:
            ctx.memory.note_dataset(out_rel, ann, source="amihud")
            ctx.memory.note_intermediate("amihud_annual", out_rel, step=getattr(ctx, "current_step", None))
    data["output_path"] = out_rel
    summary = (f"Amihud 年度 ILLIQ（{data['sample']['rule']}）：N={raw_stats['n']}、{raw_stats['firms']} 家，"
               f"原始均值 {raw_stats['mean']}、中位数 {raw_stats['median']}、sd {raw_stats['sd']}、P99 {raw_stats['p99']}、"
               f"max {raw_stats['max']}、偏度 {raw_stats['skew']}"
               + (f"；年度缩尾后均值 {w_stats['mean']}、中位数 {w_stats['median']}、sd {w_stats['sd']}、P99 {w_stats['p99']}、max {w_stats['max']}"
                  if w_stats else ""))
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings,
            "artifacts": [out_rel] if out_rel else []}


register(ToolSpec(
    name="amihud_illiq",
    description=("Amihud(2002) 非流动性指标：用月度个股回报率/成交额/市值数据，按公司与年度聚合——"
                 "ret=年内各月回报率复利、valtrd=年内成交额之和、ILLIQ=|ret|/valtrd×1e8（valtrd 单位为元）。"
                 "自动剔除 B 股、要求年内收益无缺失(nret==nmonth)，报告原始与年度 1%/99% 缩尾后的分布、"
                 "极端值，并可用 merge_with 做与财务面板的键唯一性/匹配率诊断、用 daily_path 做日频口径稳健性对比。"),
    params=[
        Param("path", "string", "月度交易数据路径，如 data/csmar/trd_mnth/TRD_Mnth.csv", required=True),
        Param("firm", "string", "证券代码列", default="Stkcd"),
        Param("date", "string", "交易月份列（如 Trdmnt 2009-01 或日期）", default="Trdmnt"),
        Param("ret", "string", "月回报率列（考虑现金红利再投资）", default="Mretwd"),
        Param("amount", "string", "月成交额列（元）", default="Mnvaltrd"),
        Param("mcap", "string", "月流通市值列（千元）", default="Msmvosd"),
        Param("mcap_total", "string", "月总市值列（千元）", default="Msmvttl"),
        Param("markettype", "string", "市场类型列（剔除 2/8 B 股）", default="Markettype"),
        Param("start_year", "integer", "起始年份", default=2006),
        Param("end_year", "integer", "结束年份", default=2025),
        Param("exclude_b", "boolean", "是否剔除 B 股（Markettype 2/8）", default=True),
        Param("require_complete", "boolean", "是否要求年内收益无缺失（nret==nmonth）", default=True),
        Param("winsor", "boolean", "是否按年度 1%/99% 缩尾", default=True),
        Param("merge_with", "string", "待合并的年度财务面板路径（可选，用于键唯一性与匹配率诊断）"),
        Param("daily_path", "string", "日频年度稳健性面板（可选，含 Stkcd/year/illiq_daily_mean）"),
        Param("output", "string", "输出文件名（可选）"),
        Param("save", "boolean", "是否保存年度交易面板到 derived 目录", default=True),
    ],
    handler=_amihud_illiq,
    tags=["data", "asset_pricing"],
    output="{sample:{n,firms,years,rule},raw:{mean,median,sd,p25,p75,p99,max,skew,kurt},winsor_1_99_by_year,extreme_top5,merge_diag,daily_robustness,output_path}",
))


# ---------------------------------------------------------------------------
# 应计异象检验：十分组组合排序（EW/VW）+ Fama-MacBeth（Newey-West）+ 稳健样本
# ---------------------------------------------------------------------------
def _accrual_anomaly_test(ctx, path, trading_path=None, firm="Stkcd", year="year",
                          future_ret="ret_next", accrual="accr", da="DA", mcap="mv",
                          mcap_total="mvttl", book_equity="equity", past_ret="ret",
                          nmonth_next="nmonth_next", require_full12=True, winsorize=True,
                          min_firms=200, lags=3, output=None, save=True):
    df, abs_path = load_df(ctx, path)
    _require_columns(df, [firm, year, accrual, da], "应计/DA 面板")
    df = df.copy()
    df[firm] = _norm_firm(df[firm])
    warnings = []
    if trading_path:
        tr, _ = load_df(ctx, trading_path)
        _require_columns(tr, [firm, year, future_ret, mcap, mcap_total, past_ret], "年度交易面板")
        tr = tr.copy()
        tr[firm] = _norm_firm(tr[firm])
        take = [firm, year, future_ret, mcap, mcap_total, past_ret]
        if nmonth_next in tr.columns:
            take.append(nmonth_next)
        keep_path = [c for c in df.columns if c not in take or c in (firm, year)]
        df = df[keep_path].merge(tr[take], on=[firm, year], how="inner", suffixes=("", "_tr"))
    need = [future_ret, accrual, da, mcap, mcap_total, past_ret, book_equity]
    _require_columns(df, need, "合并后数据")
    for c in set(need):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["_ret"] = df[future_ret]
    df["_accr"] = df[accrual]
    df["_da"] = df[da]
    df["log_size"] = np.log(df[mcap] * 1000.0)
    df["bm"] = df[book_equity] / (df[mcap_total] * 1000.0)
    df["mom"] = df[past_ret]
    cols = [firm, year, "_ret", "_accr", "_da", mcap, "log_size", "bm", "mom"]
    if nmonth_next in df.columns:
        df[nmonth_next] = pd.to_numeric(df[nmonth_next], errors="coerce")
        cols.append(nmonth_next)
    for c in ["roa_next", "roa", "size", "lev"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=cols)
    df = df[(df["_ret"] > -1) & (df["bm"] > 0)].copy()

    def winsor_year(d, cols_, lo=0.01, hi=0.99):
        d = d.copy()
        for c in cols_:
            d[c] = d.groupby(year)[c].transform(lambda s: s.clip(s.quantile(lo), s.quantile(hi)))
        return d

    wcols = ["_ret", "_accr", "_da", "log_size", "bm", "mom"]
    has_next = nmonth_next in df.columns

    def decile_table(z, vcol):
        rows = []
        for yr, sub in z.groupby(year):
            if len(sub) < int(min_firms):
                continue
            sub = sub.copy()
            sub["_dec"] = pd.qcut(sub[vcol].rank(method="first"), 10, labels=False) + 1
            rec = {"year": int(yr), "n": int(len(sub))}
            for dk in range(1, 11):
                t = sub[sub["_dec"] == dk]
                rec[f"ew{dk}"] = float(t["_ret"].mean())
                w = t[mcap].clip(lower=1e-12)
                rec[f"vw{dk}"] = float(np.average(t["_ret"], weights=w))
            rows.append(rec)
        if len(rows) < 2:
            raise ToolError("data_error", f"有效年度横截面不足 2 年（每年至少 {min_firms} 家）",
                            hint="检查年份列/样本量或降低 min_firms")
        rr = pd.DataFrame(rows)
        ew = rr[[f"ew{d}" for d in range(1, 11)]].mean()
        vw = rr[[f"vw{d}" for d in range(1, 11)]].mean()
        sp = rr["ew10"] - rr["ew1"]
        spv = rr["vw10"] - rr["vw1"]
        return {"years": int(len(rr)), "mean_n": _rd(rr["n"].mean(), 1),
                "ew_deciles": [_rd(v) for v in ew.values], "vw_deciles": [_rd(v) for v in vw.values],
                "ew_spread_D10_D1": _rd(sp.mean()), "ew_t": _rd(sp.mean() / (sp.std(ddof=1) / np.sqrt(len(sp))), 2),
                "vw_spread_D10_D1": _rd(spv.mean()), "vw_t": _rd(spv.mean() / (spv.std(ddof=1) / np.sqrt(len(spv))), 2),
                "spearman_ew": _rd(stats.spearmanr(range(1, 11), ew.values).statistic, 3),
                "yearly_ew_spread": [_rd(v) for v in sp.values], "yearly_vw_spread": [_rd(v) for v in spv.values]}

    def _nw(series, lags_=3):
        y = series.astype(float).values
        m = sm.OLS(y, np.ones((len(y), 1))).fit(cov_type="HAC", cov_kwds={"maxlags": int(lags_)})
        return float(m.params[0]), float(m.tvalues[0]), float(m.pvalues[0])

    def fm_table(z, vcol):
        rows = []
        for yr, sub in z.groupby(year):
            if len(sub) < int(min_firms):
                continue
            Xm = sm.add_constant(sub[[vcol, "log_size", "bm", "mom"]].astype(float))
            fit = sm.OLS(sub["_ret"].astype(float), Xm).fit()
            rows.append({"year": int(yr), "n": int(len(sub)), **{k: float(v) for k, v in fit.params.items()},
                         "r2": float(fit.rsquared)})
        fmd = pd.DataFrame(rows)
        b, t, p = _nw(fmd[vcol])
        return {"years": int(len(fmd)), "mean_n": _rd(fmd["n"].mean(), 1), "coef": _rd(b), "nw_t": _rd(t, 2),
                "nw_p": _rd(p, 4), "mean_r2": _rd(fmd["r2"].mean()),
                "controls": {k: {"mean": _rd(fmd[k].mean()), "nw_t": _rd(_nw(fmd[k])[1], 2),
                                 "nw_p": _rd(_nw(fmd[k])[2], 4)} for k in ["log_size", "bm", "mom"]},
                "yearly": fmd.round(4).to_dict(orient="records")}

    if require_full12 and has_next:
        z = df[df[nmonth_next] == 12].copy()
        zall = df.copy()
    else:
        z = df.copy()
        zall = None
        if require_full12 and not has_next:
            warnings.append("数据中没有 nmonth_next 列，无法筛选 t+1 年完整 12 个月，使用全部可得月份")
    if len(z) < 2 * int(min_firms):
        raise ToolError("data_error", "收益侧样本不足，无法做组合排序/FM",
                        hint="检查 trading_path 与键合并后的匹配率，或放宽 require_full12")
    if winsorize:
        z = winsor_year(z, wcols)
        if zall is not None:
            zall = winsor_year(zall, wcols)
    main = {
        "sample": {"n": int(len(z)), "firms": int(z[firm].nunique()),
                   "years": [int(z[year].min()), int(z[year].max())],
                   "rule": (("t+1 年完整 12 个月收益(nmonth_next==12)；" if (require_full12 and has_next) else "")
                            + ("BM>0；连续变量按年度 1%/99% 缩尾" if winsorize else "BM>0"))},
        "da_sort": decile_table(z, "_da"),
        "accr_sort": decile_table(z, "_accr"),
        "fm_da": fm_table(z, "_da"),
        "fm_accr": fm_table(z, "_accr"),
    }
    data = {"source": safe_relpath(abs_path, ctx.workspace), "trading_path": trading_path,
            "definition": "future_ret=∏(1+Mretwd_{t+1})-1；log_size=ln(Msmvosd_dec×1000)；BM=equity/(Msmvttl_dec×1000)；mom=t 年收益",
            "main": main}
    if zall is not None and has_next:
        data["robust_all_nmonth"] = {
            "sample_n": int(len(zall)), "years": [int(zall[year].min()), int(zall[year].max())],
            "da_sort_ew_spread": _rd(decile_table(zall, "_da")["ew_spread_D10_D1"]),
            "da_sort_ew_t": _rd(decile_table(zall, "_da")["ew_t"], 2),
            "da_sort_vw_spread": _rd(decile_table(zall, "_da")["vw_spread_D10_D1"]),
            "fm_da_coef": _rd(fm_table(zall, "_da")["coef"]), "fm_da_nw_t": _rd(fm_table(zall, "_da")["nw_t"], 2),
            "fm_accr_coef": _rd(fm_table(zall, "_accr")["coef"]), "fm_accr_nw_t": _rd(fm_table(zall, "_accr")["nw_t"], 2),
            "note": "不要求 t+1 年 12 个月完整（至少 1 个月）的稳健样本",
        }
    if all(c in df.columns for c in ["roa_next", "roa", "size", "lev"]):
        sup = df.dropna(subset=["roa_next", "roa", "size", "lev", "_accr"]).copy()
        if len(sup) > 2 * int(min_firms):
            if winsorize:
                sup = winsor_year(sup, ["roa_next", "_accr", "roa", "size", "lev"])
            rows = []
            for yr, sub in sup.groupby(year):
                if len(sub) < 100:
                    continue
                Xm = sm.add_constant(sub[["_accr", "roa", "size", "lev"]].astype(float))
                fit = sm.OLS(sub["roa_next"].astype(float), Xm).fit()
                rows.append({"year": int(yr), **{k: float(v) for k, v in fit.params.items()}})
            fmd = pd.DataFrame(rows)
            if len(fmd) > 2:
                b, t, p = _nw(fmd["_accr"])
                data["supplementary_fm_roa_next"] = {
                    "years": int(len(fmd)), "mean_coef": _rd(b), "nw_t": _rd(t, 2), "nw_p": _rd(p, 4),
                    "mean_roa_coef": _rd(fmd["roa"].mean()),
                    "note": "会计业绩持续性（roa_next 因变量）作为补充对照"}
    out_rel = None
    if save:
        fname = sanitize_name(output or "accrual_anomaly_panel", "accrual_anomaly_panel")
        if not fname.lower().endswith(".csv"):
            fname += ".csv"
        ensure_dir(ctx.derived_dir)
        out_abs = os.path.join(ctx.derived_dir, fname)
        df.to_csv(out_abs, index=False, encoding="utf-8-sig")
        out_rel = safe_relpath(out_abs, ctx.workspace)
        if getattr(ctx, "memory", None) is not None:
            ctx.memory.note_dataset(out_rel, df, source="accrual_anomaly")
            ctx.memory.note_intermediate("accrual_anomaly_panel", out_rel, step=getattr(ctx, "current_step", None))
    data["output_path"] = out_rel
    dsp = main["da_sort"]
    summary = (f"应计异象检验（N={main['sample']['n']}，{main['sample']['years'][0]}–{main['sample']['years'][1]}）："
               f"按 DA 十组 EW 的 D10−D1={dsp['ew_spread_D10_D1']}（t={dsp['ew_t']}），VW={dsp['vw_spread_D10_D1']}（t={dsp['vw_t']}）；"
               f"FM DA 系数={main['fm_da']['coef']}（Newey-West t={main['fm_da']['nw_t']}，p={main['fm_da']['nw_p']}）；"
               f"按总应计 accr 的 EW 价差={main['accr_sort']['ew_spread_D10_D1']}（t={main['accr_sort']['ew_t']}），"
               f"FM accr 系数={main['fm_accr']['coef']}（t={main['fm_accr']['nw_t']}）")
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings,
            "artifacts": [out_rel] if out_rel else []}


register(ToolSpec(
    name="accrual_anomaly_test",
    description=("应计异象检验：输入含 DA 与总应计 accr 的公司-年度面板（如 estimate_discretionary_accruals 的输出），"
                 "若提供 trading_path（如 data/csmar/trd_mnth_annual.csv）则自动按 Stkcd+year 合并 t+1 年收益 ret_next/"
                 "流通市值 mv/总市值 mvttl/当年收益 ret/nmonth_next，并构造 log_size、BM、momentum。"
                 "输出：①按 DA 与 accr 的年度十分组 EW/VW 组合未来收益、D10−D1 价差与 t 值；"
                 "②Fama-MacBeth 年度横截面回归（future_ret ~ DA/accr + log_size + bm + mom），报告系数均值与 Newey-West t；"
                 "③不要求 t+1 年完整 12 个月的稳健样本（若数据含 nmonth_next）。"),
    params=[
        Param("path", "string", "含 DA/accr 的公司-年度面板路径", required=True),
        Param("trading_path", "string", "年度交易面板路径（可选，如 data/csmar/trd_mnth_annual.csv）"),
        Param("firm", "string", "公司代码列", default="Stkcd"),
        Param("year", "string", "年度列", default="year"),
        Param("future_ret", "string", "未来收益列（交易面板中为 ret_next）", default="ret_next"),
        Param("accrual", "string", "总应计列", default="accr"),
        Param("da", "string", "可操控应计列", default="DA"),
        Param("mcap", "string", "流通市值列（千元）", default="mv"),
        Param("mcap_total", "string", "总市值列（千元）", default="mvttl"),
        Param("book_equity", "string", "账面权益列（元）", default="equity"),
        Param("past_ret", "string", "当年收益/动量列", default="ret"),
        Param("nmonth_next", "string", "下一期交易月数列", default="nmonth_next"),
        Param("require_full12", "boolean", "主样本是否要求 t+1 年完整 12 个月", default=True),
        Param("winsorize", "boolean", "是否按年度 1%/99% 缩尾", default=True),
        Param("min_firms", "integer", "每个年度横截面最少公司数", default=200),
        Param("lags", "integer", "Newey-West 滞后阶数", default=3),
        Param("output", "string", "输出文件名（可选）"),
        Param("save", "boolean", "是否保存合并后的分析样本", default=True),
    ],
    handler=_accrual_anomaly_test,
    tags=["econometrics", "earnings_management"],
    output="{sample:{n,firms,years,rule},da_sort:{ew_deciles,vw_deciles,ew_spread_D10_D1,ew_t,vw_spread_D10_D1,vw_t},accr_sort,fm_da:{coef,nw_t,nw_p,controls},fm_accr,robust_all_nmonth,supplementary_fm_roa_next}",
))
