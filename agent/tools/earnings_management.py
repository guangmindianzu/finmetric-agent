# -*- coding: utf-8 -*-
"""盈余管理工具：应计盈余管理（Jones / 修正 Jones 模型）与可操控应计（DA）估计。"""
import os

import numpy as np
import pandas as pd

from ..utils import ensure_dir, safe_relpath, sanitize_name, to_jsonable
from . import Param, ToolError, ToolSpec, register
from .data_tools import load_df

import statsmodels.api as sm


def _discretionary_accruals(ctx, path, firm, year, industry, assets, net_income, cfo,
                            revenue, receivables, ppe, variant="modified_jones",
                            use_lagged_assets=True, min_obs=8, output=None, save=True,
                            filters=None, winsorize=False):
    warnings = []
    cols = [firm, year, assets, net_income, cfo, revenue, receivables, ppe] + ([industry] if industry else [])
    df, abs_path = load_df(ctx, path)
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ToolError("invalid_args", f"数据中缺少列 {missing}", hint=f"可用列：{list(df.columns)}")
    df = df.copy()
    if filters:
        try:
            n0 = len(df)
            df = df.query(str(filters))
            if len(df) == 0:
                raise ToolError("data_error", f"filters=`{filters}` 后没有剩余样本", hint="检查筛选条件与列名")
            if len(df) < n0:
                warnings.append(f"filters 筛除 {n0 - len(df)} 行，剩余 {len(df)} 行")
        except ToolError:
            raise
        except Exception as e:  # noqa: BLE001
            raise ToolError("invalid_args", f"filters 条件 `{filters}` 无法执行：{e}",
                            hint="使用 pandas query 语法，如 \"sic.notna() and sic < 6000\"")
    for c in [year, assets, net_income, cfo, revenue, receivables, ppe]:
        if not pd.api.types.is_numeric_dtype(df[c]):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    before = len(df)
    df = df.dropna(subset=cols)
    if before - len(df):
        warnings.append(f"关键变量缺失剔除 {before - len(df)} 行，剩余 {len(df)} 行")
    dup = df.duplicated(subset=[firm, year], keep=False)
    if dup.any():
        raise ToolError("data_error", f"公司-年度键 ({firm},{year}) 有 {int(dup.sum())} 行重复",
                        hint="盈余管理回归要求每个公司每年度一行；先检查重复记录")
    df = df.sort_values([firm, year]).reset_index(drop=True)
    g = df.groupby(firm, sort=False)
    # 期初总资产：同一公司上一年度期末总资产
    if use_lagged_assets:
        df["_A_lag"] = g[assets].shift(1)
    else:
        df["_A_lag"] = df[assets]
    df["_dRev"] = g[revenue].diff()
    df["_dRec"] = g[receivables].diff()
    df = df.dropna(subset=["_A_lag", "_dRev", "_dRec"])
    df = df[df["_A_lag"] > 0]
    if len(df) < 20:
        raise ToolError("data_error", f"可用于估计的观测仅 {len(df)} 行，样本不足",
                        hint="至少需要若干行业-年度组且每组有足够公司；检查缺失值与期初资产构造")
    A = df["_A_lag"]
    df["_TA_scaled"] = (df[net_income] - df[cfo]) / A
    df["_inv_A"] = 1.0 / A
    df["_dRev_scaled"] = df["_dRev"] / A
    df["_dAdjRev_scaled"] = (df["_dRev"] - df["_dRec"]) / A
    df["_ppe_scaled"] = df[ppe] / A

    if winsorize:
        for c in ["_TA_scaled", "_inv_A", "_dRev_scaled", "_dAdjRev_scaled", "_ppe_scaled"]:
            ql = df.groupby(year)[c].transform(lambda s: s.quantile(0.01))
            qh = df.groupby(year)[c].transform(lambda s: s.quantile(0.99))
            df[c] = df[c].clip(ql, qh)
        warnings.append("已对缩放后的应计与解释变量在年度内做 1%/99% 缩尾（winsorize=true）")

    group_cols = ([industry, year] if industry else [year])
    da = pd.Series(np.nan, index=df.index, dtype=float)
    group_rows = []
    excluded_groups = []
    for keys, sub in df.groupby(group_cols, sort=True):
        if len(sub) < min_obs:
            excluded_groups.append({"group": to_jsonable(keys if not isinstance(keys, tuple) else list(keys)),
                                    "n": int(len(sub)), "reason": f"样本数<{min_obs}"})
            continue
        if variant == "jones":
            X = sub[["_inv_A", "_dRev_scaled", "_ppe_scaled"]].astype(float)
        else:
            X = sub[["_inv_A", "_dAdjRev_scaled", "_ppe_scaled"]].astype(float)
        X = sm.add_constant(X, has_constant="add")
        y = sub["_TA_scaled"].astype(float)
        if np.linalg.matrix_rank(X.values) < X.shape[1]:
            excluded_groups.append({"group": to_jsonable(keys if not isinstance(keys, tuple) else list(keys)),
                                    "n": int(len(sub)), "reason": "解释变量共线"})
            continue
        fit = sm.OLS(y, X).fit()
        da.loc[sub.index] = fit.resid.values
        group_rows.append({
            "group": to_jsonable(keys if not isinstance(keys, tuple) else list(keys)),
            "n": int(len(sub)), "r2": float(fit.rsquared),
            **{f"coef_{c}": float(v) for c, v in fit.params.items()},
        })
    df["DA"] = da
    used = df.dropna(subset=["DA"]).copy()
    if used.empty:
        raise ToolError("data_error", "所有行业-年度组都因样本不足或共线被剔除，无法估计 DA",
                        hint=f"降低 min_obs（当前 {min_obs}）或检查行业/年度划分")
    if excluded_groups:
        warnings.append(f"{len(excluded_groups)} 个行业-年度组未参与估计（样本不足或共线），涉及 "
                        f"{int(sum(x['n'] for x in excluded_groups))} 行观测")
    used["absDA"] = used["DA"].abs()
    da_s = used["DA"]
    da_summary = {
        "n": int(len(used)), "mean": float(da_s.mean()), "median": float(da_s.median()),
        "sd": float(da_s.std(ddof=1)) if len(used) > 1 else None,
        "p25": float(da_s.quantile(0.25)), "p75": float(da_s.quantile(0.75)),
        "min": float(da_s.min()), "max": float(da_s.max()),
        "n_positive": int((da_s > 0).sum()), "n_negative": int((da_s < 0).sum()),
        "mean_absDA": float(used["absDA"].mean()),
    }
    by_year = []
    for yv, sub in used.groupby(year, sort=True):
        by_year.append({"year": to_jsonable(yv), "n": int(len(sub)), "mean_DA": float(sub["DA"].mean()),
                        "median_DA": float(sub["DA"].median()), "mean_absDA": float(sub["absDA"].mean())})

    out_rel = None
    if save:
        fname = sanitize_name(output or "discretionary_accruals", "discretionary_accruals")
        if not fname.lower().endswith(".csv"):
            fname += ".csv"
        ensure_dir(ctx.derived_dir)
        out_abs = os.path.join(ctx.derived_dir, fname)
        cols_out = [c for c in used.columns if not c.startswith("_")] + ["DA", "absDA"]
        used[cols_out].to_csv(out_abs, index=False, encoding="utf-8-sig")
        out_rel = safe_relpath(out_abs, ctx.workspace)
        if getattr(ctx, "memory", None) is not None:
            ctx.memory.note_dataset(out_rel, used[cols_out], source="jones")
            ctx.memory.note_intermediate("discretionary_accruals", out_rel, step=getattr(ctx, "current_step", None))

    data = {
        "path": safe_relpath(abs_path, ctx.workspace), "variant": variant,
        "total_accruals_definition": "TA = 净利润 - 经营活动现金流；按公司上一年度期末总资产缩放",
        "group_cols": group_cols, "min_obs": min_obs,
        "n_input": int(before), "n_used": int(len(used)), "n_excluded_rows": int(before - len(used)),
        "n_groups_used": len(group_rows), "n_groups_excluded": len(excluded_groups),
        "excluded_groups": excluded_groups[:10],
        "da_summary": to_jsonable(da_summary), "by_year": to_jsonable(by_year),
        "group_coef_summary": to_jsonable(group_rows[:30]),
        "median_group_r2": float(np.median([g["r2"] for g in group_rows])) if group_rows else None,
        "output_path": out_rel,
    }
    summary = (f"{variant} 可操控应计估计（分组 {group_cols}，每组>= {min_obs} 家）：N={len(used)}，"
               f"有效组 {len(group_rows)}；DA 均值 {da_summary['mean']:.4f}，中位数 {da_summary['median']:.4f}，"
               f"|DA| 均值 {da_summary['mean_absDA']:.4f}"
               + (f"；结果保存到 {out_rel}" if out_rel else ""))
    return {"ok": True, "data": to_jsonable(data), "summary": summary, "warnings": warnings,
            "artifacts": [out_rel] if out_rel else []}


register(ToolSpec(
    name="estimate_discretionary_accruals",
    description=("应计盈余管理估计：总应计 TA = 净利润 - 经营现金流，按上年度总资产缩放（工具内部自动构造滞后，不要传入已滞后的 assets_lag 或预先做滞后）；"
                 "在行业×年度（或仅年度）内估计 Jones / 修正 Jones 模型，残差即可操控应计 DA。"
                 "返回 DA 分布、分年度统计与分组回归系数，并保存含 DA/absDA 的派生数据。"),
    params=[
        Param("path", "string", "数据文件路径", required=True),
        Param("firm", "string", "公司标识列", required=True),
        Param("year", "string", "年度列", required=True),
        Param("industry", "string", "行业列（可选；提供则按行业×年度分组回归，否则按年度）"),
        Param("assets", "string", "期末总资产列", required=True),
        Param("net_income", "string", "净利润列", required=True),
        Param("cfo", "string", "经营活动现金流净额列", required=True),
        Param("revenue", "string", "营业收入列", required=True),
        Param("receivables", "string", "应收账款列", required=True),
        Param("ppe", "string", "固定资产净额列", required=True),
        Param("variant", "string", "jones 或 modified_jones（默认修正 Jones）", default="modified_jones",
              enum=["jones", "modified_jones"]),
        Param("use_lagged_assets", "boolean", "是否使用上一年度期末总资产作为缩放因子（默认是）", default=True),
        Param("min_obs", "integer", "每个行业-年度组最少观测数", default=8),
        Param("output", "string", "输出文件名（可选）"),
        Param("save", "boolean", "是否保存含 DA 的派生数据", default=True),
        Param("filters", "string", "样本筛选条件（pandas query 语法，可选，如剔除金融业）"),
        Param("winsorize", "boolean", "是否对年度内缩放后的应计/解释变量做 1%/99% 缩尾", default=False),
    ],
    handler=_discretionary_accruals,
    tags=["econometrics"],
    output="{variant,n_used,n_groups_used,da_summary:{n,mean,median,sd,p25,p75,mean_absDA},by_year,group_coef_summary,output_path}",
))
